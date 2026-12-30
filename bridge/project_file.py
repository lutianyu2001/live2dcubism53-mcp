# SPDX-FileCopyrightText: 2026 Tianyu (Sky) Lu
# SPDX-License-Identifier: Apache-2.0
"""Write a copy of a model file (.cmo3) that records another editor version.

A .cmo3 is an archive: a header, a table of entries, the entries and two closing bytes. One entry, main.xml,
holds the model as XML in a zip stream, and the fileFormatVersion attribute of its root element is the number of
the build that saved the file. An editor compares that number with its own and warns when it is higher. Only that
number is changed here, so main.xml is compressed again and every other byte is copied; the offsets stored after
main.xml and in the header follow its new size.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import struct
from typing import Any, BinaryIO, Iterator, NamedTuple
import zlib

from .editor_versions import BUILDS, CLASS_VERSIONS, EditorBuild

CHUNK = 1 << 20
HEADER = 58  # up to and including the number of entries
KEY, PREVIEW_START, ENTRY_COUNT = 14, 34, 54
CLOSING_BYTES = b'bc'
ZIP_LEVELS = {33: 1, 37: 5}  # the editor's compression options FAST and SMALL
LOCAL_HEADER, DESCRIPTOR = b'PK\x03\x04', b'PK\x07\x08'
HEAD_LIMIT = 16 << 20  # the version and import lists before the root element take a few kilobytes
SETTING_OVERLAP = 512

ROOT = re.compile(rb'<root\b[^>]*?\sfileFormatVersion="(\d+)"[^>]*>')
CLASS_VERSION = re.compile(rb'<\?version\s+([^\s:?]+):(-?\d+)\s*\?>')


class Entry(NamedTuple):
    name: str
    tag: str
    offset: int
    size: int
    obfuscated: bool
    compression: int
    offset_at: int  # where the table stores the offset; the size follows it


class Archive:
    """The entry table of an open .cmo3 file."""

    def __init__(self, stream: BinaryIO):
        self.stream = stream
        self.length = stream.seek(0, os.SEEK_END)
        header = self.read(0, HEADER)
        if header[:4] != b'CAFF':
            raise ValueError('Not a Cubism model file: it does not start with CAFF')
        if self.read(self.length - 2, 2) != CLOSING_BYTES:
            raise ValueError('The model file is incomplete: its closing bytes are missing')
        self.key = struct.unpack_from('>I', header, KEY)[0]
        self.unmask = bytes(value ^ self.key & 255 for value in range(256))
        self.preview_start = struct.unpack_from('>q', header, PREVIEW_START)[0]
        count = struct.unpack_from('>I', header, ENTRY_COUNT)[0] ^ self.key
        stream.seek(HEADER)
        self.entries = [self._entry() for _ in range(count)]
        self.table_end = stream.tell()
        for entry in self.entries:
            if entry.offset < self.table_end or entry.size < 0 or entry.offset + entry.size > self.length - 2:
                raise ValueError(f'The model file is damaged: {entry.name} lies outside it')
        main = [entry for entry in self.entries if entry.name == 'main.xml']
        if len(main) != 1:
            raise ValueError('The model file has no main.xml')
        self.main = main[0]

    def read(self, offset: int, size: int) -> bytes:
        self.stream.seek(max(offset, 0))
        return self._take(size)

    def _take(self, size: int) -> bytes:
        data = self.stream.read(size)
        if len(data) != size:
            raise ValueError('The model file is incomplete')
        return data

    def _text(self) -> str:
        length = 0
        while True:
            value = self._take(1)[0] ^ self.key & 255
            length = length << 7 | value & 127
            if value < 128:
                return self._take(length).translate(self.unmask).decode()

    def _entry(self) -> Entry:
        name, tag, offset_at = self._text(), self._text(), self.stream.tell()
        offset, size, obfuscated, compression = struct.unpack('>QIBB', self._take(22)[:14])
        return Entry(name, tag, offset ^ self.long_key, size ^ self.key, bool(obfuscated ^ self.key & 255),
                     compression ^ self.key & 255, offset_at)

    @property
    def long_key(self) -> int:
        # The key is a signed int in the editor: its sign fills the upper half when that is negative.
        return (self.key << 32 | self.key) if self.key < 1 << 31 else 0xFFFFFFFF << 32 | self.key

    def chunks(self, offset: int, size: int) -> Iterator[bytes]:
        while size:
            data = self.read(offset, min(size, CHUNK))
            offset, size = offset + len(data), size - len(data)
            yield data

    def main_chunks(self) -> Iterator[bytes]:
        """The stored bytes of main.xml without the obfuscation."""
        for data in self.chunks(self.main.offset, self.main.size):
            yield data.translate(self.unmask) if self.main.obfuscated else data

    def zip_header(self) -> bytes:
        head = next(self.main_chunks(), b'')
        if self.main.compression not in ZIP_LEVELS or head[:4] != LOCAL_HEADER or len(head) < 30:
            raise ValueError('main.xml is not stored the way the editor stores it')
        flags, method = struct.unpack_from('<HH', head, 6)
        if not flags & 8 or method != 8:
            raise ValueError('main.xml is not stored the way the editor stores it')
        return head[:30 + sum(struct.unpack_from('<HH', head, 26))]

    def main_xml(self) -> Iterator[bytes]:
        """main.xml itself, in pieces; its checksum is verified at the end."""
        skip, inflate, checksum, size = len(self.zip_header()), zlib.decompressobj(-15), 0, 0
        rest = b''
        for data in self.main_chunks():
            data, skip = data[skip:], max(skip - len(data), 0)
            while data and not inflate.eof:
                text = inflate.decompress(data, CHUNK)
                data = inflate.unconsumed_tail
                checksum, size = zlib.crc32(text, checksum), size + len(text)
                if text:
                    yield text
                if inflate.eof:
                    data = inflate.unused_data
            rest += data
        if not inflate.eof or rest[:4] != DESCRIPTOR or struct.unpack_from('<I', rest, 4)[0] != checksum:
            raise ValueError('main.xml is damaged: its checksum does not match')


class MainXml:
    """main.xml split around the recorded version, the rest still to be read."""

    def __init__(self, archive: Archive):
        self.pieces = archive.main_xml()
        head = b''
        for piece in self.pieces:
            head += piece
            root = ROOT.search(head)
            if root or len(head) > HEAD_LIMIT:
                break
        else:
            root = None
        if root is None:
            raise ValueError('main.xml records no editor version')
        self.version = int(root[1])
        self.before, self.after = head[:root.start(1)], head[root.end(1):]
        self.class_versions = {name.decode(): int(value) for name, value in CLASS_VERSION.findall(self.before)}

    def content(self) -> Iterator[bytes]:
        """Everything but the number."""
        yield self.before
        yield self.after
        yield from self.pieces


def check_readable(main: MainXml, target: EditorBuild) -> None:
    """Refuse a file that holds what the target build cannot read."""
    if main.version > target.file_version and main.version not in {build.file_version for build in BUILDS}:
        raise ValueError(f'The file was saved by build {main.version}, which is not one of the supported editors: '
                         f'what {target.version} cannot read in it is unknown')
    unreadable = [f'{name} version {value} (known: {CLASS_VERSIONS.get(name, "none")})'
                  for name, value in main.class_versions.items() if value > CLASS_VERSIONS.get(name, -1)]
    if unreadable:
        raise ValueError(f'Cubism Editor {target.version} cannot read this file: ' + ', '.join(unreadable))


class SettingScan:
    """Finds settings by name in XML that comes in pieces."""

    def __init__(self, names: list[str]):
        self.pattern = names and re.compile(rb'\sxs\.n="(' + b'|'.join(re.escape(name.encode()) for name in names)
                                            + rb')"[^<>]*>([^<]{0,64})<')
        self.tail = b''
        self.found: list[dict[str, str]] = []

    def feed(self, text: bytes) -> None:
        if self.pattern:
            text = self.tail + text
            for match in self.pattern.finditer(text):
                if match.end() > len(self.tail):
                    self.found.append({'setting': match[1].decode(), 'value': match[2].decode()})
            self.tail = text[-SETTING_OVERLAP:]


def write_main_xml(output: BinaryIO, archive: Archive, main: MainXml, version: int, scan: SettingScan) -> bytes:
    """Write main.xml with the new version as the editor stores it; return the digest of all but the number."""
    deflate = zlib.compressobj(ZIP_LEVELS[archive.main.compression], zlib.DEFLATED, -15)
    digest, checksum, size, packed = hashlib.sha256(), 0, 0, 0

    def store(data: bytes) -> None:
        output.write(data.translate(archive.unmask) if archive.main.obfuscated else data)

    def add(text: bytes) -> None:
        nonlocal checksum, size, packed
        checksum, size = zlib.crc32(text, checksum), size + len(text)
        data = deflate.compress(text)
        packed += len(data)
        store(data)

    store(archive.zip_header())
    for index, text in enumerate(main.content()):
        if index == 1:
            add(str(version).encode())
        digest.update(text)
        scan.feed(text)
        add(text)
    data = deflate.flush()
    store(data)
    store(DESCRIPTOR + struct.pack('<III', checksum, packed + len(data), size))
    return digest.digest()


def write_copy(source: Archive, output: BinaryIO, main: MainXml, version: int, scan: SettingScan) -> bytes:
    start, end = source.main.offset, source.main.offset + source.main.size
    for data in source.chunks(0, start):
        output.write(data)
    digest = write_main_xml(output, source, main, version, scan)
    size = output.tell() - start
    for data in source.chunks(end, source.length - end):
        output.write(data)
    moved = size - source.main.size
    output.seek(source.main.offset_at + 8)
    output.write(struct.pack('>I', size ^ source.key))
    for entry in source.entries:
        if entry.offset >= end:
            output.seek(entry.offset_at)
            output.write(struct.pack('>Q', entry.offset + moved ^ source.long_key))
    if source.preview_start >= end:
        output.seek(PREVIEW_START)
        output.write(struct.pack('>q', source.preview_start + moved))
    return digest


def verify_copy(source: Archive, copy: Archive, version: int, digest: bytes) -> None:
    """Read the written file back: every entry equals the source's, main.xml apart from the number."""
    same = len(source.entries) == len(copy.entries)
    for old, new in zip(source.entries, copy.entries):
        same = same and old._replace(offset=0, size=0) == new._replace(offset=0, size=0)
        if same and old != source.main:
            same = old.size == new.size and all(
                a == b for a, b in zip(source.chunks(old.offset, old.size), copy.chunks(new.offset, new.size)))
        if not same:
            raise RuntimeError(f'The written file differs from the source in {old.name}')
    main, check = MainXml(copy), hashlib.sha256()
    for text in main.content():
        check.update(text)
    if not same or main.version != version or check.digest() != digest:
        raise RuntimeError('The written file differs from the source in main.xml')


def set_file_version(source: Path, destination: Path, target_version: str) -> dict[str, Any]:
    target = next((build for build in BUILDS if build.version == target_version), None)
    if target is None:
        raise ValueError(f'Unsupported editor version: {target_version}')
    if destination.exists():
        raise ValueError(f'The destination exists already: {destination}')
    temporary = destination.with_name(f'.{destination.name}.{os.getpid()}.tmp')
    with source.open('rb') as stream:
        archive = Archive(stream)
        main = MainXml(archive)
        if main.version == target.file_version:
            raise ValueError(f'The file records {target.version} already')
        check_readable(main, target)
        scan = SettingScan([name for build in BUILDS if build.file_version > target.file_version
                            for name in build.added_settings])
        try:
            with temporary.open('xb') as output:
                digest = write_copy(archive, output, main, target.file_version, scan)
            with temporary.open('rb') as written:
                verify_copy(archive, Archive(written), target.file_version, digest)
            # Creating the name first makes the move fail, not overwrite, when another program took it meanwhile.
            destination.open('xb').close()
            try:
                os.replace(temporary, destination)
            except OSError:
                destination.unlink()
                raise
        finally:
            temporary.unlink(missing_ok=True)
        versions = {build.file_version: build.version for build in BUILDS}
        return {'source': str(source), 'destination': str(destination),
                'old_version': {'editor': versions.get(main.version), 'number': main.version},
                'new_version': {'editor': target.version, 'number': target.file_version},
                'source_bytes': archive.length, 'destination_bytes': destination.stat().st_size,
                'entries': len(archive.entries), 'ignored_by_target': scan.found}
