# SPDX-FileCopyrightText: 2026 Tianyu (Sky) Lu
# SPDX-License-Identifier: Apache-2.0
"""Compare two exported runtime models object by object.

Reads the MOC3 files directly, so no editor is needed. Objects are matched by ID: parts, parameters,
deformers, ArtMeshes and glues are compared in everything the runtime uses (hierarchy, keys, keyform
shapes, opacities, draw orders, colors, masks, triangles), and with textures=True the atlas pixels each
ArtMesh samples are compared as well, also when a material was moved on the atlas.

    python -m bridge.moc3 <OLD.model3.json> <NEW.model3.json> [--no-textures]
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import struct
import sys
from typing import Any

import numpy as np

# Indices into the section offset table of a MOC3 file (format versions 3.0 to 5.x).
COUNTS = ('parts deformers warps rotations meshes parameters part_keyforms warp_keyforms rotation_keyforms '
          'mesh_keyforms keyform_positions binding_indices keyform_bindings parameter_bindings keys uvs '
          'position_indices masks draw_order_groups draw_order_objects glues glue_infos glue_keyforms').split()
POSITION_TOLERANCE = 1e-4
LISTED = 50


class Moc3:
    def __init__(self, path: Path):
        self.path = path
        self.data = path.read_bytes()
        if self.data[:4] != b'MOC3':
            raise ValueError(f'Not a MOC3 file: {path}')
        self.version = self.data[4]
        self.offsets = struct.unpack_from('<160I', self.data, 0x40)
        self.counts = dict(zip(COUNTS, struct.unpack_from('<23I', self.data, self.offsets[0])))
        pixels_per_unit, origin_x, origin_y, width, height, flags = struct.unpack_from('<5fB', self.data, self.offsets[1])
        self.canvas = {'pixels_per_unit': pixels_per_unit, 'origin_x': origin_x, 'origin_y': origin_y,
                       'width': width, 'height': height, 'flags': flags}
        self._read()

    def array(self, section: int, count: int, kind: str = '<i4') -> np.ndarray:
        return np.frombuffer(self.data, kind, count, self.offsets[section])

    def ids(self, section: int, count: int) -> list[str]:
        start = self.offsets[section]
        return [self.data[start + 64 * i:start + 64 * i + 64].split(b'\0')[0].decode() for i in range(count)]

    def _read(self) -> None:
        count = self.counts
        parts, deformers, warps, rotations = count['parts'], count['deformers'], count['warps'], count['rotations']
        meshes, parameters = count['meshes'], count['parameters']
        part_ids, deformer_ids = self.ids(3, parts), self.ids(11, deformers)
        mesh_ids, parameter_ids = self.ids(33, meshes), self.ids(50, parameters)
        self.order = {'parts': part_ids, 'deformers': deformer_ids, 'meshes': mesh_ids, 'parameters': parameter_ids}

        binding_indices = self.array(72, count['binding_indices'])
        binding_begin, binding_count = self.array(73, count['keyform_bindings']), self.array(74, count['keyform_bindings'])
        keys_begin, keys_count = self.array(75, count['parameter_bindings']), self.array(76, count['parameter_bindings'])
        keys = self.array(77, count['keys'], '<f4')
        owner = {}
        for index, (begin, size) in enumerate(zip(self.array(56, parameters), self.array(57, parameters))):
            for binding in range(begin, begin + size):
                owner[binding] = parameter_ids[index]

        def bindings(index: int) -> tuple:
            """The parameters an object is keyed on, the fastest-varying first, each with its keys."""
            return tuple((owner[int(binding)], tuple(round(float(key), 5) for key in
                                                     keys[keys_begin[binding]:keys_begin[binding] + keys_count[binding]]))
                         for binding in binding_indices[binding_begin[index]:binding_begin[index] + binding_count[index]])

        positions = self.array(71, count['keyform_positions'], '<f4')
        has_colors = self.version >= 4 and self.offsets[113] > self.offsets[108] > 0
        if has_colors:
            color_count = (self.offsets[109] - self.offsets[108]) // 4
            channels = [self.array(section, color_count, '<f4') for section in range(108, 114)]

        def colors(multiply_section: int, screen_section: int, size: int):
            if not has_colors or not self.offsets[multiply_section]:
                return lambda keyform: ()
            multiply, screen = self.array(multiply_section, size), self.array(screen_section, size)
            return lambda keyform: tuple(round(float(channels[channel][index]), 5)
                                         for index, group in ((multiply[keyform], (0, 1, 2)), (screen[keyform], (3, 4, 5)))
                                         for channel in group)

        part = lambda index: part_ids[index] if index >= 0 else None
        deformer = lambda index: deformer_ids[index] if index >= 0 else None

        binding, begin, size = self.array(4, parts), self.array(5, parts), self.array(6, parts)
        draw_orders = self.array(58, count['part_keyforms'], '<f4')
        visible, enabled, parent = self.array(7, parts), self.array(8, parts), self.array(9, parts)
        self.parts = {part_ids[i]: {
            'bindings': bindings(binding[i]), 'visible': int(visible[i]), 'enabled': int(enabled[i]),
            'parent_part': part(parent[i]),
            'keyforms': [{'draw_order': float(value)} for value in draw_orders[begin[i]:begin[i] + size[i]]],
        } for i in range(parts)}

        binding, visible, enabled = self.array(12, deformers), self.array(13, deformers), self.array(14, deformers)
        parent_part, parent_deformer = self.array(15, deformers), self.array(16, deformers)
        kinds, specific = self.array(17, deformers), self.array(18, deformers)
        warp_begin, warp_size, warp_vertices = self.array(20, warps), self.array(21, warps), self.array(22, warps)
        warp_rows, warp_columns = self.array(23, warps), self.array(24, warps)
        warp_opacity = self.array(59, count['warp_keyforms'], '<f4')
        warp_position = self.array(60, count['warp_keyforms'])
        warp_colors = colors(137, 138, count['warp_keyforms'])
        rotation_begin, rotation_size = self.array(26, rotations), self.array(27, rotations)
        base_angles = self.array(28, rotations, '<f4')
        rotation_values = [self.array(section, count['rotation_keyforms'], '<f4') for section in (61, 62, 63, 64, 65)]
        reflect_x, reflect_y = self.array(66, count['rotation_keyforms']), self.array(67, count['rotation_keyforms'])
        rotation_colors = colors(139, 140, count['rotation_keyforms'])
        self.deformers = {}
        for i in range(deformers):
            item: dict[str, Any] = {'bindings': bindings(binding[i]), 'visible': int(visible[i]), 'enabled': int(enabled[i]),
                                    'parent_part': part(parent_part[i]), 'parent_deformer': deformer(parent_deformer[i])}
            index = specific[i]
            if kinds[i] == 0:
                vertices = int(warp_vertices[index])
                item.update(type='warp', rows=int(warp_rows[index]), columns=int(warp_columns[index]), keyforms=[{
                    'opacity': float(warp_opacity[k]), 'colors': warp_colors(k),
                    'positions': positions[warp_position[k]:warp_position[k] + 2 * vertices],
                } for k in range(warp_begin[index], warp_begin[index] + warp_size[index])])
            else:
                item.update(type='rotation', base_angle=float(base_angles[index]), keyforms=[{
                    'opacity': float(rotation_values[0][k]), 'colors': rotation_colors(k),
                    'positions': np.array([rotation_values[1][k], rotation_values[2][k], rotation_values[3][k],
                                           rotation_values[4][k], reflect_x[k], reflect_y[k]], '<f4'),
                } for k in range(rotation_begin[index], rotation_begin[index] + rotation_size[index])])
            self.deformers[deformer_ids[i]] = item

        binding, begin, size = self.array(34, meshes), self.array(35, meshes), self.array(36, meshes)
        visible, enabled = self.array(37, meshes), self.array(38, meshes)
        parent_part, parent_deformer = self.array(39, meshes), self.array(40, meshes)
        textures, flags, vertices = self.array(41, meshes), self.array(42, meshes, 'u1'), self.array(43, meshes)
        uv_begin, index_begin, index_size = self.array(44, meshes), self.array(45, meshes), self.array(46, meshes)
        mask_begin, mask_size = self.array(47, meshes), self.array(48, meshes)
        opacity = self.array(68, count['mesh_keyforms'], '<f4')
        draw_order = self.array(69, count['mesh_keyforms'], '<f4')
        position = self.array(70, count['mesh_keyforms'])
        uvs = self.array(78, count['uvs'], '<f4')
        indices = self.array(79, count['position_indices'], '<u2')
        masks = self.array(80, count['masks'])
        mesh_colors = colors(141, 142, count['mesh_keyforms'])
        self.meshes = {}
        for i in range(meshes):
            n = int(vertices[i])
            self.meshes[mesh_ids[i]] = {
                'bindings': bindings(binding[i]), 'visible': int(visible[i]), 'enabled': int(enabled[i]),
                'parent_part': part(parent_part[i]), 'parent_deformer': deformer(parent_deformer[i]),
                'flags': int(flags[i]), 'vertices': n, 'texture': int(textures[i]),
                'masks': sorted(mesh_ids[j] for j in masks[mask_begin[i]:mask_begin[i] + mask_size[i]]),
                'uvs': uvs[uv_begin[i]:uv_begin[i] + 2 * n].reshape(-1, 2),
                'triangles': indices[index_begin[i]:index_begin[i] + index_size[i]],
                'keyforms': [{'opacity': float(opacity[k]), 'draw_order': float(draw_order[k]), 'colors': mesh_colors(k),
                              'positions': positions[position[k]:position[k] + 2 * n]}
                             for k in range(begin[i], begin[i] + size[i])],
            }

        values = [self.array(section, parameters, '<f4') for section in (51, 52, 53)]
        repeat, decimals = self.array(54, parameters), self.array(55, parameters)
        self.parameters = {parameter_ids[i]: {
            'maximum': float(values[0][i]), 'minimum': float(values[1][i]), 'default': float(values[2][i]),
            'repeat': int(repeat[i]), 'decimal_places': int(decimals[i]),
        } for i in range(parameters)}

        objects = count['draw_order_objects']
        kinds, targets = self.array(86, objects), self.array(87, objects)
        self.draw_order_objects = [('mesh', mesh_ids[target]) if kind == 0 else ('part', part_ids[target])
                                   for kind, target in zip(kinds, targets)]

        glues = count['glues']
        first, second = self.array(94, glues), self.array(95, glues)
        rest = tuple(self.data[self.offsets[section]:self.offsets[section + 1]] for section in (90, 91, 92, 93, 96, 97, 98, 99, 100))
        self.glues = ([(mesh_ids[a], mesh_ids[b]) for a, b in zip(first, second)], rest)


def _keyform_grid(item: dict) -> dict[tuple, dict]:
    """Keyforms by the key of each bound parameter; the first binding varies fastest."""
    sizes = [len(keys) for _, keys in item['bindings']]
    grid = {}
    for index, keyform in enumerate(item['keyforms']):
        combination, rest = [], index
        for (_, keys), size in zip(item['bindings'], sizes):
            combination.append(keys[rest % size])
            rest //= size
        grid[tuple(combination)] = keyform
    return grid


def _keyform_differences(old: dict, new: dict) -> tuple[list[str], float]:
    found, largest = [], 0.0
    for name in ('opacity', 'draw_order'):
        if name in old and abs(old[name] - new[name]) > POSITION_TOLERANCE:
            found.append(f'{name} {old[name]:g} -> {new[name]:g}')
    if old.get('colors', ()) != new.get('colors', ()):
        found.append('colors')
    if 'positions' in old:
        if len(old['positions']) != len(new['positions']):
            found.append('vertex count')
        elif len(old['positions']):
            largest = float(np.abs(old['positions'] - new['positions']).max())
            if largest > POSITION_TOLERANCE:
                found.append(f'positions differ by up to {largest:g}')
    return found, largest


def _compare_objects(kind: str, old: dict[str, dict], new: dict[str, dict]) -> dict:
    report: dict[str, Any] = {'old': len(old), 'new': len(new), 'only_in_old': sorted(set(old) - set(new)),
                              'only_in_new': sorted(set(new) - set(old)), 'different': [], 'keys_changed': []}
    largest = 0.0
    for name, a in old.items():
        b = new.get(name)
        if b is None:
            continue
        found = [f'{field} {a[field]!r} -> {b[field]!r}' for field in a
                 if field not in ('bindings', 'keyforms', 'uvs', 'triangles', 'texture') and a[field] != b.get(field)]
        if 'triangles' in a and not np.array_equal(a['triangles'], b['triangles']):
            found.append('triangles')
        if 'keyforms' not in a:
            if a.get('bindings') != b.get('bindings'):
                found.append('bindings')
        elif a['bindings'] == b['bindings']:
            for index, (x, y) in enumerate(zip(a['keyforms'], b['keyforms'])):
                differences, size = _keyform_differences(x, y)
                largest = max(largest, size)
                found.extend(f'keyform {index}: {text}' for text in differences)
        elif [parameter for parameter, _ in a['bindings']] != [parameter for parameter, _ in b['bindings']]:
            found.append(f'bound parameters {[p for p, _ in a["bindings"]]} -> {[p for p, _ in b["bindings"]]}')
        else:
            # The same parameters with other keys: compare the keyforms at the keys both have.
            old_grid, new_grid = _keyform_grid(a), _keyform_grid(b)
            shared = [combination for combination in old_grid if combination in new_grid]
            at_shared = []
            for combination in shared:
                differences, size = _keyform_differences(old_grid[combination], new_grid[combination])
                largest = max(largest, size)
                at_shared.extend(f'at {combination}: {text}' for text in differences)
            parameters = [parameter for parameter, _ in b['bindings']]
            report['keys_changed'].append({
                'id': name, 'parameters': parameters,
                'old_keys': [list(keys) for _, keys in a['bindings']], 'new_keys': [list(keys) for _, keys in b['bindings']],
                'shared_keyforms_identical': not at_shared and len(shared) == len(old_grid),
                'differences_at_shared_keys': at_shared[:LISTED],
                'new_opacities': {str(combination): keyform['opacity'] for combination, keyform in new_grid.items()
                                  if 'opacity' in keyform},
            })
        if found:
            report['different'].append({'id': name, 'differences': found[:LISTED]})
    report['identical'] = len(set(old) & set(new)) - len(report['different']) - len(report['keys_changed'])
    report['largest_position_difference'] = largest
    report['different_count'] = len(report['different'])
    report['different'] = report['different'][:LISTED]
    return report


def _model(path: Path) -> tuple[Moc3, list[Path], dict]:
    if path.suffix == '.moc3':
        return Moc3(path), [], {}
    root = json.loads(path.read_text(encoding='utf8'))
    references = root['FileReferences']
    return (Moc3(path.parent / references['Moc']), [path.parent / texture for texture in references.get('Textures', [])],
            {name: path.parent / references[name] for name in ('Physics', 'DisplayInfo') if references.get(name)})


def _compare_textures(old: Moc3, new: Moc3, old_pages: list[Path], new_pages: list[Path]) -> dict:
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        raise RuntimeError('Comparing textures needs Pillow: pip install pillow') from None
    Image.MAX_IMAGE_PIXELS = None
    cache: dict[Path, np.ndarray] = {}

    def page(path: Path) -> np.ndarray:
        if path not in cache:
            cache[path] = np.asarray(Image.open(path).convert('RGBA'))
        return cache[path]

    same_place, moved, pixels_compared = 0, [], 0
    for name, a in old.meshes.items():
        b = new.meshes.get(name)
        if b is None or not len(a['uvs']) or len(a['uvs']) != len(b['uvs']):
            continue
        in_place = a['texture'] == b['texture'] and float(np.abs(a['uvs'] - b['uvs']).max()) < 1e-6
        source, target = page(old_pages[a['texture']]), page(new_pages[b['texture']])
        from_pixels = a['uvs'].astype(np.float64) * (source.shape[1], source.shape[0])
        to_pixels = b['uvs'].astype(np.float64) * (target.shape[1], target.shape[0])
        # The move of the material on the atlas, from where the vertices were to where they are.
        system = np.hstack([from_pixels, np.ones((len(from_pixels), 1))])
        move = np.linalg.lstsq(system, to_pixels, rcond=None)[0]
        fit = float(np.abs(system @ move - to_pixels).max())
        linear = move[:2].T
        rigid = float(np.abs(linear @ linear.T - np.eye(2)).max())
        left, top = np.maximum(np.floor(from_pixels.min(0)).astype(int), 0)
        right, bottom = np.minimum(np.ceil(from_pixels.max(0)).astype(int), (source.shape[1] - 1, source.shape[0] - 1))
        if right < left or bottom < top:
            continue
        mask = Image.new('1', (int(right - left + 1), int(bottom - top + 1)))
        draw = ImageDraw.Draw(mask)
        for triangle in a['triangles'].reshape(-1, 3):
            draw.polygon([tuple(from_pixels[vertex] - (left, top)) for vertex in triangle], fill=1)
        rows, columns = np.nonzero(np.asarray(mask))
        if not len(rows):
            continue
        mapped = np.stack([columns + left + 0.5, rows + top + 0.5, np.ones(len(rows))], 1) @ move
        x = np.clip(np.floor(mapped[:, 0]).astype(int), 0, target.shape[1] - 1)
        y = np.clip(np.floor(mapped[:, 1]).astype(int), 0, target.shape[0] - 1)
        before = source[rows + top, columns + left].astype(np.int32)
        after = target[y, x].astype(np.int32)
        # Premultiplied, so that a color under zero alpha does not count.
        difference = np.maximum(np.abs(before[:, :3] * before[:, 3:] - after[:, :3] * after[:, 3:]).max(1) / 255.0,
                                np.abs(before[:, 3] - after[:, 3]))
        pixels_compared += len(difference)
        entry = {'id': name, 'pixels': int(len(difference)), 'differing_pixels': int((difference > 0).sum()),
                 'pixels_differing_by_more_than_8': int((difference > 8).sum()), 'largest_difference': float(difference.max())}
        if in_place:
            same_place += 1
            if entry['differing_pixels']:
                moved.append({**entry, 'moved': False})
        else:
            moved.append({**entry, 'moved': True, 'old_texture': a['texture'], 'new_texture': b['texture'],
                          'vertex_fit_error_pixels': fit, 'deviation_from_rigid_move': rigid})
    return {'meshes_with_identical_texture_coordinates': same_place, 'pixels_compared': pixels_compared,
            'meshes_moved_or_with_differing_pixels': moved[:LISTED], 'moved_or_differing_count': len(moved),
            'largest_difference_scale': '0-255, premultiplied color or alpha'}


def _empty_parts(model: Moc3) -> set[str]:
    """The parts that hold no mesh and no deformer, not even in a part below them."""
    used = set()
    for item in (*model.meshes.values(), *model.deformers.values()):
        part = item['parent_part']
        while part is not None and part not in used:
            used.add(part)
            part = model.parts[part]['parent_part']
    return set(model.parts) - used


def compare(old_path: Path, new_path: Path, textures: bool = True) -> dict:
    """Compare two runtime models given as .model3.json files, or two .moc3 files (then without textures)."""
    old, old_pages, old_files = _model(Path(old_path))
    new, new_pages, new_files = _model(Path(new_path))
    report: dict[str, Any] = {
        'old': str(old.path), 'new': str(new.path), 'moc_versions': [old.version, new.version],
        'canvas': {'identical': old.canvas == new.canvas, 'old': old.canvas, 'new': new.canvas},
        'parameters': {'old': len(old.parameters), 'new': len(new.parameters),
                       'only_in_old': sorted(set(old.parameters) - set(new.parameters)),
                       'only_in_new': sorted(set(new.parameters) - set(old.parameters)),
                       'different': [name for name in old.parameters
                                     if name in new.parameters and old.parameters[name] != new.parameters[name]]},
        'parts': _compare_objects('part', old.parts, new.parts),
        'deformers': _compare_objects('deformer', old.deformers, new.deformers),
        'meshes': _compare_objects('mesh', old.meshes, new.meshes),
        'glues': {'same_mesh_pairs': old.glues[0] == new.glues[0], 'other_data_identical': old.glues[1] == new.glues[1]},
        'draw_order_objects': {'same_set': sorted(old.draw_order_objects) == sorted(new.draw_order_objects),
                               'same_order': old.draw_order_objects == new.draw_order_objects},
        'same_id_order': {kind: old.order[kind] == new.order[kind] for kind in old.order},
    }
    # Cubism 5.3.05 exports some empty parts that 5.3.03 leaves out: they are listed apart and count as no difference.
    for side, model in (('only_in_old', old), ('only_in_new', new)):
        empty, names = _empty_parts(model), report['parts'][side]
        report['parts']['empty_' + side] = [name for name in names if name in empty]
        report['parts'][side] = [name for name in names if name not in empty]
    files = {}
    for name in sorted(set(old_files) | set(new_files)):
        if name in old_files and name in new_files:
            files[name] = json.loads(old_files[name].read_text(encoding='utf8')) == json.loads(new_files[name].read_text(encoding='utf8'))
        else:
            files[name] = 'only in old' if name in old_files else 'only in new'
    if files:
        report['json_files_identical'] = files
    if textures and old_pages and new_pages:
        report['texture_pages'] = [len(old_pages), len(new_pages)]
        report['textures'] = _compare_textures(old, new, old_pages, new_pages)
    geometry = [report[kind] for kind in ('parts', 'deformers', 'meshes')]
    report['identical_except_changed_keys'] = (
        report['canvas']['identical'] and not report['parameters']['different']
        and not report['parameters']['only_in_old'] and not report['parameters']['only_in_new']
        and all(not item['different_count'] and not item['only_in_old'] and not item['only_in_new'] for item in geometry)
        and all(change['shared_keyforms_identical'] for item in geometry for change in item['keys_changed'])
        and all(report['glues'].values()) and report['draw_order_objects']['same_set'])
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description='Compare two exported runtime models object by object.')
    parser.add_argument('old', type=Path, help='the reference .model3.json (or .moc3)')
    parser.add_argument('new', type=Path, help='the .model3.json (or .moc3) to check against it')
    parser.add_argument('--no-textures', action='store_true', help='skip the comparison of sampled atlas pixels')
    arguments = parser.parse_args()
    json.dump(compare(arguments.old, arguments.new, not arguments.no_textures), sys.stdout, ensure_ascii=False, indent=1)
    print()


if __name__ == '__main__':
    main()
