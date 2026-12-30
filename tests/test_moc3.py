# SPDX-FileCopyrightText: 2026 Tianyu (Sky) Lu
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

from bridge.moc3 import compare


def identifier(name: str) -> bytes:
    return name.encode().ljust(64, b'\0')


def ints(*values: int) -> bytes:
    return struct.pack(f'<{len(values)}i', *values)


def floats(*values: float) -> bytes:
    return struct.pack(f'<{len(values)}f', *values)


def model(keys=(0.0, 1.0), opacities=(0.0, 1.0), mesh_x=0.25, extra_part=False, mesh_part=0) -> bytes:
    """One parameter, one part (or a second one), one warp keyed on the parameter and one ArtMesh inside it."""
    parts = 1 + extra_part
    keyforms = len(keys)
    grid = [0.0, 0.0, 1.0, 0.0, 0.0, 1.0, 1.0, 1.0]
    warp_positions = [value + 0.1 * index for index in range(keyforms) for value in grid]
    mesh_positions = [mesh_x, 0.25, 0.75, 0.25, 0.5, 0.75]
    sections = {
        1: struct.pack('<5fB', 100.0, 50.0, 50.0, 100.0, 100.0, 0),
        3: identifier('Part1') + identifier('Part2') * extra_part, 4: ints(0) * parts, 5: ints(0) * parts, 6: ints(1) * parts,
        7: ints(1) * parts, 8: ints(1) * parts, 9: ints(-1) * parts,
        11: identifier('Warp1'), 12: ints(1), 13: ints(1), 14: ints(1), 15: ints(0), 16: ints(-1), 17: ints(0), 18: ints(0),
        19: ints(1), 20: ints(0), 21: ints(keyforms), 22: ints(4), 23: ints(1), 24: ints(1),
        33: identifier('ArtMesh1'), 34: ints(0), 35: ints(0), 36: ints(1), 37: ints(1), 38: ints(1), 39: ints(mesh_part), 40: ints(0),
        41: ints(0), 42: bytes([0]), 43: ints(3), 44: ints(0), 45: ints(0), 46: ints(3), 47: ints(0), 48: ints(0),
        50: identifier('Param1'), 51: floats(1.0), 52: floats(0.0), 53: floats(0.0), 54: ints(0), 55: ints(1),
        56: ints(0), 57: ints(1),
        58: floats(500.0),
        59: floats(*opacities), 60: ints(*[8 * index for index in range(keyforms)]),
        68: floats(1.0), 69: floats(500.0), 70: ints(8 * keyforms),
        71: floats(*warp_positions, *mesh_positions),
        # Binding 0 has no parameter (the part and the ArtMesh); binding 1 is the warp's, on parameter binding 0.
        72: ints(0), 73: ints(0, 0), 74: ints(0, 1), 75: ints(0), 76: ints(keyforms), 77: floats(*keys),
        78: floats(0.1, 0.1, 0.9, 0.1, 0.5, 0.9), 79: struct.pack('<3H', 0, 1, 2),
        86: ints(0), 87: ints(0),
    }
    counts = [parts, 1, 1, 0, 1, 1, 1, keyforms, 0, 1, len(warp_positions) + len(mesh_positions), 1, 2, 1, keyforms,
              6, 3, 0, 1, 1, 0, 0, 0]
    sections[0] = struct.pack('<23I', *counts)
    header = bytearray(b'MOC3' + bytes([3]) + bytes(59))
    body, offsets = bytearray(), []
    start = 64 + 160 * 4
    for index in range(160):
        offsets.append(start + len(body))
        body += sections.get(index, b'')
        body += bytes(-len(body) % 4)
    return bytes(header) + struct.pack('<160I', *offsets) + bytes(body)


class CompareTest(unittest.TestCase):
    def compare(self, old: bytes, new: bytes) -> dict:
        with TemporaryDirectory() as directory:
            first, second = Path(directory) / 'old.moc3', Path(directory) / 'new.moc3'
            first.write_bytes(old)
            second.write_bytes(new)
            return compare(first, second)

    def test_identical_models(self):
        report = self.compare(model(), model())
        self.assertTrue(report['identical_except_changed_keys'])
        self.assertEqual(report['deformers']['identical'], 1)
        self.assertEqual(report['meshes']['identical'], 1)
        self.assertEqual(report['deformers']['keys_changed'], [])

    def test_added_key_is_reported_with_the_shared_keyforms_checked(self):
        # The shape at key 1 moves with the keyform's index in model(), so give the old model the new one's shape.
        old, new = model(), model(keys=(0.0, 0.01, 1.0), opacities=(0.0, 1.0, 1.0))
        report = self.compare(old, new)
        change = report['deformers']['keys_changed'][0]
        self.assertEqual(change['id'], 'Warp1')
        self.assertEqual(change['new_keys'], [[0.0, 0.01, 1.0]])
        self.assertFalse(change['shared_keyforms_identical'])
        self.assertFalse(report['identical_except_changed_keys'])
        self.assertEqual(change['new_opacities'], {'(0.0,)': 0.0, '(0.01,)': 1.0, '(1.0,)': 1.0})

    def test_moved_vertex_is_a_difference(self):
        report = self.compare(model(), model(mesh_x=0.3))
        self.assertEqual(report['meshes']['different_count'], 1)
        self.assertEqual(report['meshes']['different'][0]['id'], 'ArtMesh1')
        self.assertFalse(report['identical_except_changed_keys'])

    def test_changed_opacity_is_a_difference(self):
        report = self.compare(model(), model(opacities=(0.0, 0.5)))
        self.assertEqual(report['deformers']['different_count'], 1)
        self.assertIn('opacity', report['deformers']['different'][0]['differences'][0])

    def test_empty_part_is_listed_and_no_difference(self):
        report = self.compare(model(), model(extra_part=True))
        self.assertEqual(report['parts']['empty_only_in_new'], ['Part2'])
        self.assertEqual(report['parts']['only_in_new'], [])
        self.assertTrue(report['identical_except_changed_keys'])

    def test_added_part_that_holds_a_mesh_is_a_difference(self):
        report = self.compare(model(), model(extra_part=True, mesh_part=1))
        self.assertEqual(report['parts']['only_in_new'], ['Part2'])
        self.assertFalse(report['identical_except_changed_keys'])


if __name__ == '__main__':
    unittest.main()
