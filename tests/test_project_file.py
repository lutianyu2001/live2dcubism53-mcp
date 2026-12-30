# SPDX-FileCopyrightText: 2026 Tianyu (Sky) Lu
# SPDX-License-Identifier: Apache-2.0
"""Record another editor version in small archives laid out as the editor writes them."""
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest import mock
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bridge import project_file

NEW, OLD = 503050001, 503030001
KEYS = 0x7218995B, 0xD218995B  # a positive and a negative key
ZIP_HEADER = bytes.fromhex('504b030414000808080000000000') + bytes(12) + bytes.fromhex('08000000') + b'contents'
SETTING = '<b xs.n="exportArtMeshNameOnDisplayInfo">true</b>'


def xml(version=NEW, classes=('CModelSource:15', 'CLabelColor:0', 'SerializeFormatVersion:2'), body=SETTING):
    marks = ''.join(f'<?version {mark}?>\r\n' for mark in classes)
    return (f'<?xml version="1.0" encoding="UTF-8"?>\r\n{marks}<?import com.live2d.type.CFloatColor?>\r\n'
            f'<root fileFormatVersion="{version}">\r\n<s note="fileFormatVersion=&quot;{version}">眼</s>{body}</root>'
            ).encode()


def zipped(text, level=1):
    deflate = zlib.compressobj(level, zlib.DEFLATED, -15)
    packed = deflate.compress(text) + deflate.flush()
    return ZIP_HEADER + packed + b'PK\x07\x08' + struct.pack('<III', zlib.crc32(text), len(packed), len(text))


def archive(entries, key=KEYS[1]):
    """entries: name, tag, stored bytes, obfuscated, compression."""
    low, long_key = key & 255, (key if key < 1 << 31 else key - (1 << 32)) & (1 << 64) - 1 | key << 32
    mask = lambda data: bytes(value ^ low for value in data)
    text = lambda value: mask(bytes([len(value)]) + value) if len(value) < 128 else mask(
        bytes([len(value) >> 7 | 128, len(value) & 127]) + value)
    names = [(text(name.encode()), text(tag.encode())) for name, tag, *_ in entries]
    position = 58 + sum(len(name) + len(tag) + 22 for name, tag in names)
    table, data, preview = b'', b'', 0
    for (name, tag), (path, _, stored, obfuscated, compression) in zip(names, entries):
        if path == 'previewImage.png':
            preview = position + len(data)
        table += name + tag + struct.pack('>QIBB', position + len(data) ^ long_key, len(stored) ^ key,
                                          obfuscated ^ low, compression ^ low) + bytes(8)
        data += mask(stored) if obfuscated else stored
    header = (b'CAFF' + bytes(3) + b'----' + bytes(3) + struct.pack('>I', key) + bytes(8)
              + (b'\1\1' if preview else b'\x7f\x7f') + bytes(6) + struct.pack('>qi', preview, 0) + bytes(8))
    return header + struct.pack('>I', len(entries) ^ key) + table + data + b'bc'


def contents(path):
    with path.open('rb') as stream:
        opened = project_file.Archive(stream)
        read = lambda entry: opened.read(entry.offset, entry.size)
        return ({entry.name: read(entry) for entry in opened.entries if entry != opened.main},
                b''.join(opened.main_xml()), opened.preview_start, opened.entries)


class ProjectFileTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.source, self.copy = self.folder / 'model.cmo3', self.folder / 'copy.cmo3'

    def write(self, text, key=KEYS[1], level=1, compression=33):
        self.source.write_bytes(archive([
            ('image' * 30 + '.png', '', bytes(range(256)) * 40, True, 16),
            ('main.xml', 'main_xml', zipped(text, level), True, compression),
            ('previewImage.png', '', b'\x89PNG preview', False, 16), ('empty.png', '', b'', True, 16)], key))
        return self.source.read_bytes()

    def assertRefused(self, message, version='5.3.03'):
        with self.assertRaisesRegex(ValueError, message):
            project_file.set_file_version(self.source, self.copy, version)
        self.assertEqual(sorted(path.name for path in self.folder.iterdir()), ['model.cmo3'])

    def test_only_the_number_changes(self):
        for key, (level, compression) in zip(KEYS, ((1, 33), (5, 37))):
            with self.subTest(key=key):
                # Large enough to be read in several pieces, and hard to compress, so that the size changes.
                body = SETTING + ''.join(f'<f>{value * 7919 % 100003}</f>' for value in range(200_000))
                before = self.write(xml(body=body), key, level, compression)
                result = project_file.set_file_version(self.source, self.copy, '5.3.03')
                self.assertEqual(self.source.read_bytes(), before)
                self.assertEqual((result['old_version'], result['new_version']),
                                 ({'editor': '5.3.05', 'number': NEW}, {'editor': '5.3.03', 'number': OLD}))
                self.assertEqual(result['ignored_by_target'],
                                 [{'setting': 'exportArtMeshNameOnDisplayInfo', 'value': 'true'}])
                old, new = contents(self.source), contents(self.copy)
                self.assertEqual(old[0], new[0])
                self.assertEqual(new[1], xml(OLD, body=body).replace(
                    f'&quot;{OLD}'.encode(), f'&quot;{NEW}'.encode()))
                self.assertEqual(new[2], next(entry.offset for entry in new[3] if entry.name == 'previewImage.png'))
                self.assertEqual(self.copy.stat().st_size, result['destination_bytes'])
                self.copy.unlink()

    def test_there_and_back_gives_the_same_file(self):
        before = self.write(xml(OLD, body=''))
        up = project_file.set_file_version(self.source, self.copy, '5.3.05')
        self.assertEqual(up['ignored_by_target'], [])
        back = self.folder / 'back.cmo3'
        project_file.set_file_version(self.copy, back, '5.3.03')
        self.assertEqual(back.read_bytes(), before)

    def test_what_the_target_cannot_read_is_named(self):
        for classes, message in ((('CModelSource:16',), r'CModelSource version 16 \(known: 15\)'),
                                 (('CNewThing:1',), r'CNewThing version 1 \(known: none\)')):
            self.write(xml(classes=classes))
            self.assertRefused('cannot read this file: ' + message)
        self.write(xml(503060001))
        self.assertRefused('build 503060001, which is not one of the supported editors')

    def test_nothing_is_overwritten_or_left_behind(self):
        self.write(xml())
        self.assertRefused('records 5.3.05 already', '5.3.05')
        with mock.patch.object(project_file, 'verify_copy', side_effect=ValueError('differs')):
            self.assertRefused('differs')
        self.copy.write_bytes(b'mine')
        with self.assertRaisesRegex(ValueError, 'exists already'):
            project_file.set_file_version(self.source, self.copy, '5.3.03')
        self.assertEqual(self.copy.read_bytes(), b'mine')

    def test_damaged_files_are_refused(self):
        whole = self.write(xml())
        for data, message in ((b'PK\3\4' + bytes(80), 'does not start with CAFF'), (whole[:-9], 'closing bytes'),
                              (whole[:58] + b'bc', 'incomplete')):
            self.source.write_bytes(data)
            self.assertRefused(message)
        broken = bytearray(zipped(xml()))
        broken[-12] ^= 1
        self.source.write_bytes(archive([('main.xml', 'main_xml', bytes(broken), True, 33)]))
        self.assertRefused('checksum does not match')
        no_version = zipped(b'<root>' + b' ' * 40 + b'</root>')
        self.source.write_bytes(archive([('main.xml', 'main_xml', no_version, True, 33)]))
        self.assertRefused('records no editor version')

    def test_a_changed_copy_is_noticed(self):
        self.write(xml())
        project_file.set_file_version(self.source, self.copy, '5.3.03')
        data = bytearray(self.copy.read_bytes())
        data[-4] ^= 1  # inside the preview image
        self.copy.write_bytes(data)
        with self.source.open('rb') as source, self.copy.open('rb') as copy:
            with self.assertRaisesRegex(RuntimeError, 'previewImage.png'):
                project_file.verify_copy(project_file.Archive(source), project_file.Archive(copy), OLD, b'')


if __name__ == '__main__':
    unittest.main()
