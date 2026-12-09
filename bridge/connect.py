# SPDX-FileCopyrightText: Copyright (c) 2026 OranImp
# SPDX-FileCopyrightText: 2026 Tianyu (Sky) Lu
# SPDX-License-Identifier: MIT AND Apache-2.0
# Modified by Tianyu (Sky) Lu in 2026: find and attach to the editor on macOS, and connect to an editor started under Wine
"""Find and connect to an already-running, verified Cubism Editor process."""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory

from .build import PROTOCOL_VERSION, adapter_sources, build, build_lock, jdk_bin
from .client import call
from .editor_versions import EditorBuild, file_digest, verify_editor
from .settings import (IS_MACOS, IS_WINDOWS, IS_WINE, ROOT, bridge_port, editor_app, editor_home, editor_jar, executable,
                       local_data, state_directory, windows_powershell, workspace, write_json)

PROCESS_QUERY = r"""
$ErrorActionPreference = 'Stop'
$javaPaths = @(
    (Join-Path $env:CUBISM53_EDITOR_HOME 'app\jre\bin\java.exe'),
    (Join-Path $env:CUBISM53_EDITOR_HOME 'app\jre\bin\javaw.exe')
)
$matches = @(Get-CimInstance Win32_Process -Filter "Name = 'java.exe' OR Name = 'javaw.exe'" |
    Where-Object { $_.ExecutablePath -in $javaPaths -and
        $_.CommandLine -cmatch '(?:^|\s)com\.live2d\.cubism\.CECubismEditorApp(?:\s|$)' } |
    Select-Object -ExpandProperty ProcessId)
ConvertTo-Json -InputObject $matches -Compress
"""


def requested_pid() -> int | None:
    selected = os.environ.get('CUBISM53_EDITOR_PID')
    if selected is None:
        return None
    pid = int(selected)
    if pid <= 0:
        raise ValueError('CUBISM53_EDITOR_PID must be a positive process ID')
    return pid


def running_editors(home: Path) -> list[int]:
    if IS_WINDOWS:
        result = subprocess.run([windows_powershell(), '-NoProfile', '-Command', PROCESS_QUERY],
                                check=True, capture_output=True, text=True, timeout=15,
                                env={**os.environ, 'CUBISM53_EDITOR_HOME': str(home)})
        return json.loads(result.stdout)
    if not IS_MACOS:
        raise RuntimeError('Finding a running Cubism Editor is supported on Windows and macOS only')
    # On macOS the application's own launcher hosts the JVM, so the process is the bundle's executable.
    launcher = str((editor_app(home) / 'Contents/MacOS/CubismEditor').resolve())
    result = subprocess.run(['/bin/ps', '-axww', '-o', 'pid=,comm='],
                            check=True, capture_output=True, text=True, timeout=15)
    pids = []
    for line in result.stdout.splitlines():
        pid, _, command = line.strip().partition(' ')
        if command.strip() == launcher:
            pids.append(int(pid))
    return pids


def editor_pid(home: Path, selected: int | None) -> int:
    pids = running_editors(home)
    if selected is not None:
        if selected not in pids:
            raise RuntimeError(f'PID {selected} does not match the configured Cubism Editor')
        return selected
    if len(pids) != 1:
        detail = 'Open Cubism Editor first.' if not pids else 'Set CUBISM53_EDITOR_PID to the intended editor PID.'
        raise RuntimeError(f'Expected one running Cubism editor from the selected installation; found {len(pids)}. {detail}')
    return pids[0]


def attach(pid: int, agent: Path, bin_path: Path, config: dict) -> None:
    # Windows Attach passes its option through a narrow-character channel.
    directory = Path(os.environ.get('CUBISM53_ATTACH_DIR') or local_data()).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='Cubism53MCP-', dir=directory) as temporary:
        options = Path(temporary) / 'config.json'
        write_json(options, config)
        encoded = base64.urlsafe_b64encode(str(options).encode("utf8")).decode('ascii')
        subprocess.run([str(bin_path / executable('java')), '--add-modules', 'jdk.attach', '-cp', str(agent),
                        'cubism53.mcp.Attach', str(pid), str(agent), 'b64:' + encoded],
                       check=True, stdout=sys.stderr, timeout=25)


def packaged_adapter(editor: EditorBuild) -> dict | None:
    metadata = ROOT / 'portable.json'
    if not metadata.is_file():
        return None
    manifest = json.loads(metadata.read_text(encoding='utf8'))
    adapter = manifest['adapters'].get(editor.sha256)
    if adapter is None or adapter['version'] != editor.version or not adapter.get('build_id'):
        raise RuntimeError(f'Portable bundle is missing the verified Cubism {editor.version} adapter')
    return adapter


def portable_runtime(editor: EditorBuild) -> tuple[Path, Path] | None:
    adapter = packaged_adapter(editor)
    if adapter is None:
        return None
    agent = ROOT / 'adapters' / f'{editor.version}.jar'
    if file_digest(agent) != adapter['sha256']:
        raise RuntimeError('Portable bridge JAR checksum mismatch; unpack the release again')
    bin_path = ROOT.parent / 'runtime/java/bin'
    if not (bin_path / executable('java')).is_file():
        raise FileNotFoundError('Portable Java Attach runtime is missing; unpack the release again')
    return bin_path, agent


def bridge_identity(editor: EditorBuild, pid: int | None, *, timeout: float = 5) -> dict:
    try:
        status = call('bridge_info', response_timeout=timeout)
    except RuntimeError as error:
        if ('Unsupported operation: bridge_info' in str(error)
                or 'Explicit document_uid required' in str(error)):
            raise RuntimeError('Older bridge is running. Use stop from the old package, then reconnect.') from error
        raise
    if pid is not None and status.get('editor_pid') != pid:
        raise RuntimeError(f'Bridge belongs to editor PID {status.get("editor_pid")}, expected {pid}')
    if status.get('editor_sha256') != editor.sha256:
        raise RuntimeError('Bridge uses a different Cubism editor build')
    adapter = packaged_adapter(editor)
    expected = adapter['build_id'] if adapter is not None else adapter_sources(editor)[1]
    if status.get('bridge_protocol') != PROTOCOL_VERSION or status.get('adapter_build_id') != expected:
        raise RuntimeError('Bridge adapter build differs. Use stop from the old package, then reconnect.')
    return status


def connect_editor() -> dict:
    selected = requested_pid()
    home = editor_home()
    editor = verify_editor(home)
    if IS_WINE:
        # Under Wine the adapter is loaded when the editor starts (bridge.wine), not attached afterwards.
        try:
            bridge_identity(editor, None)
        except (FileNotFoundError, ConnectionRefusedError) as error:
            raise RuntimeError('No bridge in a running editor. Start Cubism Editor with '
                               '"python -m bridge.wine" so that the adapter is loaded with it.') from error
        return {'connected': True, 'already_connected': True, **call('status')}
    with build_lock():
        pid = editor_pid(home, selected)
        try:
            bridge_identity(editor, pid)
        except (FileNotFoundError, ConnectionRefusedError):
            pass
        else:
            return {'connected': True, 'already_connected': True, **call('status')}
        port = bridge_port()
        with socket.socket() as check:
            if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
                check.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                # Without it a port just released by a stopped bridge stays refused while its
                # last connections linger; a port still listened on is refused all the same.
                check.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                check.bind(('127.0.0.1', port))
            except OSError as error:
                raise RuntimeError(f'Loopback port {port} is unavailable. Set a separate CUBISM53_BRIDGE_PORT.') from error
        packaged = portable_runtime(editor)
        if packaged is None:
            bin_path = jdk_bin()
            agent = build(home, bin_path, editor)
        else:
            bin_path, agent = packaged
        config = {'workspace': str(workspace()), 'editor_jar': str(editor_jar(home)),
                  'port': port, 'token': secrets.token_urlsafe(32), 'adapter_jar': str(agent)}
        write_json(state_directory() / 'config.json', config)
        attach(pid, agent, bin_path, config)
        bridge_identity(editor, pid)
        return {'connected': True, 'attached_pid': pid, **call('status')}


if __name__ == '__main__':
    print(json.dumps(connect_editor(), ensure_ascii=True, indent=2))
