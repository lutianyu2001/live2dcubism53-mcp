# SPDX-FileCopyrightText: 2026 Tianyu (Sky) Lu
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Open, read, edit, undo, save and export a copy of a model in a running editor that has no open documents.

The baseline is an export of the same .cmo3 file made with another editor build. Everything is written to a new folder
inside CUBISM53_WORKSPACE; the model given is only copied.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
import shutil
import sys
from uuid import uuid4

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from bridge.editor_versions import file_digest, verify_editor
from bridge.moc3 import Moc3, compare
from bridge.settings import editor_home


def display_names(folder: Path) -> dict:
    """The names in the .cdi3.json by list and ID, whatever their order."""
    data = json.loads(next(folder.glob('*.cdi3.json')).read_text(encoding='utf8'))
    return {key: {row.get('Id', str(row)): row for row in rows} for key, rows in data.items() if isinstance(rows, list)
            and all(isinstance(row, dict) for row in rows)}


def largest_shift(before: dict, after: dict) -> float:
    return max((abs(a - b) for old, new in zip(before['forms'], after['forms'], strict=True)
                for a, b in zip(old['positions'], new['positions'], strict=True)), default=0)


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', type=Path, required=True, help='the .cmo3 file to copy')
    parser.add_argument('--baseline', type=Path, required=True, help='.model3.json of its export from the other build')
    options = parser.parse_args()
    workspace = Path(os.environ['CUBISM53_WORKSPACE']).resolve(strict=True)
    folder = workspace / f'live-{uuid4().hex[:8]}'
    folder.mkdir()
    relative = lambda name: (folder / name).relative_to(workspace).as_posix()
    copy = Path(shutil.copyfile(options.model, folder / 'model.cmo3'))
    digest = file_digest(copy)
    print(f'editor {verify_editor(editor_home()).version}, results in {folder}', flush=True)
    env = {key: value for key, value in os.environ.items() if key.startswith('CUBISM53_') or key in ('JAVA_HOME', 'LOCALAPPDATA')}
    server = StdioServerParameters(command=sys.executable, args=[str(ROOT / 'server.py')], env=env)
    async with stdio_client(server) as (reader, writer), ClientSession(reader, writer) as session:
        await session.initialize()

        async def invoke(operation, **arguments):
            result = await session.call_tool('cubism_native_' + operation, arguments)
            if result.isError:
                raise RuntimeError(f'{operation}: {result.content[0].text}')
            return result.structuredContent

        async def open_model(name):
            await invoke('open_project', path=relative(name))
            for _ in range(300):
                if documents := (await invoke('status', lightweight=True))['documents']:
                    return documents[0]['document_uid']
                await asyncio.sleep(1)
            raise RuntimeError(f'{name} did not open; look for a dialog in the editor window')

        assert not (await invoke('connect'))['documents'], 'Start with no open documents'
        uid = await open_model('model.cmo3')
        listing = await invoke('objects', document_uid=uid)
        print(f'opened: {len(listing["objects"])} objects, {len(listing["parameters"])} parameters', flush=True)
        await invoke('render_png', document_uid=uid, path=relative('opened.png'))

        async def read(guid):
            return await invoke('object', document_uid=uid, object_guid=guid)

        for item in listing['objects']:
            if item['type'] != 'CArtMeshSource' or not item['visible_in_hierarchy'] or item['keyform_count'] < 2:
                continue
            guid = item['guid']
            mesh = await read(guid)
            shape = {'positions': mesh['source_positions'], 'indices': mesh['indices']}
            try:
                links = await invoke('set_mesh_topology', document_uid=uid, object_guid=guid, preflight=True, **shape)
            except RuntimeError:
                continue
            if not links['glue_guids'] and not links['art_path_bindings']:
                break
        else:
            raise RuntimeError('The model has no visible ArtMesh with keyforms and without glue')
        form = mesh['forms'][0]
        for operation, arguments in (
                ('set_form_properties', {'form_guid': form['guid'], 'properties': {'opacity': .5 if form['opacity'] != .5 else .25}}),
                ('set_mesh_topology', shape), ('reparent', {'parent_guid': None})):
            before = await invoke('document', document_uid=uid)
            await invoke(operation, document_uid=uid, object_guid=guid, **arguments)
            edited = await read(guid)
            if operation == 'set_form_properties':
                assert edited['forms'][0]['opacity'] == arguments['properties']['opacity']
            elif operation == 'set_mesh_topology':
                assert edited['indices'] == mesh['indices'] and largest_shift(mesh, edited) < .01, largest_shift(mesh, edited)
            await invoke('undo', document_uid=uid)
            assert await read(guid) == mesh, f'{operation}: undo left the mesh changed'
            assert (await invoke('document', document_uid=uid))['undo_position'] == before['undo_position']
            print(f'{operation} on {mesh["id"]} and undo: ok', flush=True)

        await invoke('save_as_new', document_uid=uid, path=relative('saved.cmo3'))
        assert file_digest(copy) == digest, 'The opened file was changed'
        assert (await invoke('close_saved', document_uid=uid, wait_seconds=30))['closed']
        uid = await open_model('saved.cmo3')
        assert await invoke('objects', document_uid=uid) == listing, 'The saved model differs from the one opened'
        assert await read(guid) == mesh
        await invoke('render_png', document_uid=uid, path=relative('reopened.png'))
        assert (folder / 'opened.png').read_bytes() == (folder / 'reopened.png').read_bytes(), 'The saved model looks different'
        print('saved, closed and opened again: ok', flush=True)

        target = '5.3' if Moc3(next(options.baseline.parent.glob('*.moc3'))).version >= 6 else '5.0'
        job = await invoke('export_runtime_model', document_uid=uid, directory=relative('export'), execution='job',
                           request_id=uuid4().hex, target_version=target,
                           name=options.baseline.name.removesuffix('.model3.json'))
        while (status := await invoke('job_status', job_id=job['job_id']))['state'] not in ('succeeded', 'failed'):
            await asyncio.sleep(2)
        if status['state'] == 'failed':
            raise RuntimeError(f'export: {status["error"]}')
        print(f'exported for {target}: {status["result"].get("settings")}', flush=True)
        await invoke('close_saved', document_uid=uid, wait_seconds=30)
    report = compare(options.baseline, next((folder / 'export').glob('*.model3.json')))
    (folder / 'comparison.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    old, new = display_names(options.baseline.parent), display_names(folder / 'export')
    print('JSON files identical:', report['json_files_identical'])
    print('.cdi3.json rows that differ:', {key: sorted(name for name in {**old.get(key, {}), **new.get(key, {})}
                                            if old.get(key, {}).get(name) != new.get(key, {}).get(name)) for key in {**old, **new}})
    print('textures:', report.get('textures'))
    assert report['identical_except_changed_keys'], f'The export differs from the baseline: {folder / "comparison.json"}'
    print('LIVE_MODEL_CHECK_OK')


if __name__ == '__main__':
    asyncio.run(main())
