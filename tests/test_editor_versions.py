# SPDX-FileCopyrightText: Copyright (c) 2026 OranImp
# SPDX-FileCopyrightText: 2026 Tianyu (Sky) Lu
# SPDX-License-Identifier: MIT AND Apache-2.0
# Modified by Tianyu (Sky) Lu in 2026: make the tests independent of the platform and cover the declared build
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from bridge.build import PROTOCOL_VERSION, adapter_sources
from bridge.connect import bridge_identity, portable_runtime
from bridge.editor_versions import BUILDS, file_digest, verify_editor
from bridge.settings import executable


class EditorVersionsTest(unittest.TestCase):
    def setUp(self):
        for patcher in (patch('bridge.editor_versions.editor_jar', return_value=Path('editor.jar')),
                        patch.dict(os.environ, {}, clear=True)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_identifies_supported_hashes_and_rejects_unknown(self):
        for build in BUILDS:
            with self.subTest(build=build.version), patch('bridge.editor_versions.file_digest', return_value=build.sha256):
                self.assertEqual(verify_editor(Path('editor')), build)
        with patch('bridge.editor_versions.file_digest', return_value='0' * 64):
            with self.assertRaisesRegex(RuntimeError, 'Unsupported Cubism editor JAR'):
                verify_editor(Path('editor'))

    def test_adapter_sources_name_the_classes_of_each_build(self):
        symbols = ('evaluation_options', 'mesh_editor', 'model_exporter', 'export_result')
        for build in BUILDS:
            text = '\n'.join(adapter_sources(build)[0].values())
            for symbol in symbols:
                with self.subTest(build=build.version, symbol=symbol):
                    name = getattr(build, symbol)
                    found = set(re.findall(re.escape(name.rpartition('.')[0]) + r'\.\w+', text))
                    self.assertIn(name, found)
                    others = {getattr(other, symbol) for other in BUILDS} - {getattr(build, item) for item in symbols}
                    self.assertFalse(found & others)

    def test_unlisted_jar_is_accepted_only_as_a_declared_build(self):
        with patch('bridge.editor_versions.file_digest', return_value='0' * 64):
            with patch.dict(os.environ, {'CUBISM53_EDITOR_BUILD': BUILDS[0].version}):
                build = verify_editor(Path('editor'))
                self.assertEqual((build.version, build.sha256), (BUILDS[0].version, '0' * 64))
            with patch.dict(os.environ, {'CUBISM53_EDITOR_BUILD': '9.9.99'}):
                with self.assertRaisesRegex(RuntimeError, 'Unsupported Cubism editor JAR'):
                    verify_editor(Path('editor'))

    def test_portable_runtime_selects_and_checks_the_requested_adapter(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            app = root / 'app'
            (app / 'adapters').mkdir(parents=True)
            java = root / 'runtime/java/bin'
            java.mkdir(parents=True)
            (java / executable('java')).touch()
            adapters = {}
            for build in BUILDS:
                agent = app / 'adapters' / f'{build.version}.jar'
                agent.write_bytes(build.version.encode('ascii'))
                adapters[build.sha256] = {'version': build.version, 'sha256': file_digest(agent), 'build_id': build.sha256}
            (app / 'portable.json').write_text(json.dumps({'adapters': adapters}), encoding='utf8')
            with patch('bridge.connect.ROOT', app):
                for build in BUILDS:
                    binary, agent = portable_runtime(build)
                    self.assertEqual(binary, java)
                    self.assertEqual(agent.name, f'{build.version}.jar')
                agent.write_bytes(b'unexpected adapter bytes')
                with self.assertRaisesRegex(RuntimeError, 'JAR checksum mismatch'):
                    portable_runtime(build)

    def test_bridge_identity_requires_pid_protocol_and_adapter(self):
        editor = BUILDS[0]
        status = {'editor_pid': 42, 'editor_sha256': editor.sha256, 'bridge_protocol': PROTOCOL_VERSION,
                  'adapter_build_id': 'verified-id'}
        with patch('bridge.connect.packaged_adapter', return_value={'build_id': 'verified-id'}), \
                patch('bridge.connect.call', return_value=status) as client:
            self.assertEqual(bridge_identity(editor, 42), status)
            with self.assertRaisesRegex(RuntimeError, 'expected 43'):
                bridge_identity(editor, 43)
            for mismatch in ({'bridge_protocol': 1}, {'adapter_build_id': 'old'}):
                client.return_value = {**status, **mismatch}
                with self.assertRaisesRegex(RuntimeError, 'adapter build differs'):
                    bridge_identity(editor, 42)
            client.side_effect = RuntimeError('Explicit document_uid required')
            with self.assertRaisesRegex(RuntimeError, 'Older bridge is running'):
                bridge_identity(editor, 42)
