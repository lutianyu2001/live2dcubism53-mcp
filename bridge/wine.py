# SPDX-FileCopyrightText: 2026 Tianyu (Sky) Lu
# SPDX-License-Identifier: Apache-2.0
"""Start the Windows Cubism Editor under Wine with the adapter loaded.

Attaching to a running JVM is not relied on under Wine: the adapter is given to the editor's JVM as a
Java agent when it starts, through JAVA_TOOL_OPTIONS.
"""
from __future__ import annotations

import argparse
import base64
import os
import secrets
import socket
import sys

from .build import build, build_lock, jdk_bin
from .editor_versions import verify_editor
from .settings import bridge_port, editor_home, editor_jar, editor_path, state_directory, wine_command, workspace, write_json


def prepare() -> dict:
    """Build the adapter, write both configurations, and return the environment the editor starts with."""
    home = editor_home()
    editor = verify_editor(home)
    port = bridge_port()
    with socket.socket() as check:
        check.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            check.bind(('127.0.0.1', port))
        except OSError as error:
            raise RuntimeError(f'Loopback port {port} is unavailable: an editor with a bridge may be running already. '
                               'Set a separate CUBISM53_BRIDGE_PORT for another one.') from error
    with build_lock():
        agent = build(home, jdk_bin(), editor)
    state = state_directory()
    token = secrets.token_urlsafe(32)
    # This side keeps local paths; the adapter inside the editor gets the same settings in its JVM's paths.
    write_json(state / 'config.json', {'workspace': str(workspace()), 'editor_jar': str(editor_jar(home)),
                                       'port': port, 'token': token, 'adapter_jar': str(agent)})
    adapter_config = state / 'adapter-config.json'
    write_json(adapter_config, {'workspace': editor_path(workspace()), 'editor_jar': editor_path(editor_jar(home)),
                                'port': port, 'token': token, 'adapter_jar': editor_path(agent)})
    option = 'b64:' + base64.urlsafe_b64encode(editor_path(adapter_config).encode('utf8')).decode('ascii')
    agent_option = f'"-javaagent:{editor_path(agent)}={option}"'
    inherited = os.environ.get('JAVA_TOOL_OPTIONS')
    return {'home': home, 'env': {**os.environ, 'JAVA_TOOL_OPTIONS': f'{inherited} {agent_option}' if inherited else agent_option}}


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    prepared = prepare()
    launcher = prepared['home'] / 'CubismEditor5.exe'
    if not launcher.is_file():
        raise FileNotFoundError(launcher)
    sys.stdout.flush()
    os.execvpe(wine_command(), [wine_command(), str(launcher)], prepared['env'])


if __name__ == '__main__':
    main()
