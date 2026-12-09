# SPDX-FileCopyrightText: Copyright (c) 2026 OranImp
# SPDX-FileCopyrightText: 2026 Tianyu (Sky) Lu
# SPDX-License-Identifier: MIT AND Apache-2.0
# Modified by Tianyu (Sky) Lu in 2026: add the macOS and Wine paths, locks and executable names
"""Paths and ports for one standalone bridge configuration."""
from __future__ import annotations

from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[1]
IS_WINDOWS = os.name == 'nt'
IS_MACOS = sys.platform == 'darwin'
# On Linux the editor is the Windows build under Wine: this side runs natively, the editor's JVM sees Windows paths.
IS_WINE = sys.platform.startswith('linux')


def wine_command() -> str:
    return os.environ.get('CUBISM53_WINE', 'wine')


@lru_cache(maxsize=None)
def _windows_path(path: str) -> str:
    result = subprocess.run([wine_command(), 'winepath', '-w', path], check=True, capture_output=True,
                            text=True, timeout=60)
    return result.stdout.strip().splitlines()[-1]


def editor_path(path) -> str:
    """A local path as the editor's JVM names it."""
    return _windows_path(str(path)) if IS_WINE else str(path)


def executable(name: str) -> str:
    return name + '.exe' if IS_WINDOWS else name


def local_data() -> Path:
    """Per-user folder for bridge state: LOCALAPPDATA, or its counterpart on other systems."""
    if IS_WINDOWS:
        return Path(os.environ['LOCALAPPDATA'])
    if IS_MACOS:
        return Path.home() / 'Library/Application Support'
    return Path(os.environ.get('XDG_STATE_HOME') or Path.home() / '.local/state')


def editor_app(home: Path) -> Path:
    """The macOS application bundle inside the installation folder."""
    bundles = sorted(home.glob('Live2D Cubism Editor*.app'))
    if not bundles:
        raise FileNotFoundError(f'No Live2D Cubism Editor application in {home}')
    return bundles[-1]


def editor_libraries(home: Path) -> Path:
    """Folder that holds Live2D_Cubism.jar and the libraries on its class path."""
    return editor_app(home) / 'Contents/app' if IS_MACOS else home / 'app/lib'


def editor_jar(home: Path) -> Path:
    return editor_libraries(home) / 'Live2D_Cubism.jar'


def try_lock(stream) -> None:
    """Take an exclusive lock on an open file without waiting; OSError when it is held."""
    if IS_WINDOWS:
        import msvcrt
        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def unlock(stream) -> None:
    if IS_WINDOWS:
        import msvcrt
        msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def workspace() -> Path:
    path = Path(os.environ.get('CUBISM53_WORKSPACE', ROOT)).resolve(strict=True)
    if not path.is_dir():
        raise NotADirectoryError(path)
    return path


def state_directory() -> Path:
    configured = os.environ.get('CUBISM53_BRIDGE_STATE')
    if configured is not None:
        return Path(configured).resolve()
    source_key = hashlib.sha256(os.path.normcase(str(ROOT)).encode('utf8')).hexdigest()[:16]
    return (local_data() / 'Cubism53MCP' / 'source-state' / source_key).resolve()


def port_from_env(name: str, default: int) -> int:
    port = int(os.environ.get(name, default))
    if not 1 <= port <= 65535:
        raise ValueError(f'{name} must be between 1 and 65535')
    return port


def bridge_port() -> int:
    return port_from_env('CUBISM53_BRIDGE_PORT', 22055)


def editor_home() -> Path:
    configured = os.environ.get('CUBISM53_EDITOR_HOME')
    prefix = Path(os.environ.get('WINEPREFIX') or Path.home() / '.wine') / 'drive_c'
    folders = (('/Applications', str(Path.home() / 'Applications')) if IS_MACOS
               else (str(prefix / 'Program Files'),) if IS_WINE
               else (os.environ.get('ProgramFiles'), os.environ.get('ProgramW6432')))
    candidates = [Path(configured)] if configured else [
        Path(directory) / name
        for directory in folders
        if directory
        for name in ('Live2D Cubism 5.3', 'Live2D Cubism')
    ]
    for candidate in candidates:
        try:
            found = editor_jar(candidate).is_file()
        except FileNotFoundError:
            found = False
        if found:
            return candidate.resolve()
    raise FileNotFoundError('Set CUBISM53_EDITOR_HOME to a supported Cubism installation directory')


def windows_powershell() -> str:
    system = Path(os.environ.get('SystemRoot', 'C:/Windows'))
    executable = system / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    return str(executable) if executable.is_file() else 'powershell.exe'


def write_text_atomic(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = NamedTemporaryFile(dir=path.parent, encoding='utf8', mode='w', delete=False)
    pending = Path(stream.name)
    try:
        with stream:
            stream.write(value)
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


def write_json(path: Path, value: dict) -> None:
    write_text_atomic(path, json.dumps(value, ensure_ascii=False, indent=2))
