# SPDX-FileCopyrightText: 2026 Tianyu (Sky) Lu
# SPDX-License-Identifier: Apache-2.0
import hmac
import json
import os
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch

from bridge import client


class FakeBridge:
    """A bridge that leaves its first `silent` connections without a greeting, then answers one request."""

    def __init__(self, token: str, silent: int):
        self.token, self.silent, self.connections = token.encode('utf8'), silent, 0
        self.server = socket.create_server(('127.0.0.1', 0))
        self.port = self.server.getsockname()[1]
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self):
        held = []
        try:
            while True:
                connection, _ = self.server.accept()
                self.connections += 1
                if self.connections <= self.silent:
                    held.append(connection)  # keep it open and say nothing, as a busy editor does
                    continue
                with connection, connection.makefile('rb') as lines:
                    protocol, nonce = lines.readline().split()
                    server_nonce = b'ab' * 32
                    proof = hmac.digest(self.token, b' '.join((protocol, b'server', nonce, server_nonce)), 'sha256')
                    connection.sendall(b' '.join((protocol, server_nonce, proof.hex().encode('ascii'))) + b'\n')
                    lines.readline()
                    lines.readline()
                    connection.sendall(json.dumps({'ok': True, 'result': {'answered': True}}).encode('utf8') + b'\n')
        except OSError:
            pass
        finally:
            for connection in held:
                connection.close()

    def close(self):
        self.server.close()


class GreetingRetryTest(unittest.TestCase):
    def call(self, silent: int, retry_seconds: float):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            bridge = FakeBridge('token', silent)
            try:
                (root / 'config.json').write_text(json.dumps(
                    {'port': bridge.port, 'token': 'token', 'workspace': str(root)}), encoding='utf8')
                environment = {'CUBISM53_BRIDGE_STATE': str(root), 'CUBISM53_WORKSPACE': str(root),
                               'CUBISM53_BRIDGE_PORT': str(bridge.port)}
                with patch.dict(os.environ, environment), patch.object(client, 'GREETING_TIMEOUT', 0.2), \
                        patch.object(client, 'GREETING_RETRY_SECONDS', retry_seconds):
                    return client.call('status'), bridge.connections
            finally:
                bridge.close()

    def test_greets_again_when_the_editor_is_too_busy_to_greet(self):
        result, connections = self.call(silent=2, retry_seconds=30)
        self.assertEqual(result, {'answered': True})
        self.assertEqual(connections, 3)

    def test_gives_up_when_no_greeting_comes_in_time(self):
        with self.assertRaises(TimeoutError):
            self.call(silent=1000, retry_seconds=0.5)


if __name__ == '__main__':
    unittest.main()
