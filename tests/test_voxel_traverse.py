# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""Tests for gobbo.core.voxel_traverse (TS parity). Stdlib unittest (no pytest required)."""

import math
import unittest

from gobbo.core.voxel_traverse import (
    ROOT_METERS,
    ecef_to_gobbo,
    path_int_from_grid_cell,
    traverse_voxels_between_ecef,
    VoxelTraverseError,
)


def _lla_to_ecef_simple(lat: float, lon: float, alt: float = 0.0):
    a = 6378137.0
    e2 = 6.69437999014e-3
    lat_r = math.radians(lat)
    lon_r = math.radians(lon)
    sin_lat = math.sin(lat_r)
    n = a / math.sqrt(1 - e2 * sin_lat * sin_lat)
    x = (n + alt) * math.cos(lat_r) * math.cos(lon_r)
    y = (n + alt) * math.cos(lat_r) * math.sin(lon_r)
    z = (n * (1 - e2) + alt) * sin_lat
    return x, y, z


class TestVoxelTraverse(unittest.TestCase):
    def test_ecef_to_gobbo_inside(self):
        x, y, z = _lla_to_ecef_simple(35.0, -97.0, 150.0)
        gx, gy, gz = ecef_to_gobbo(x, y, z)
        self.assertGreaterEqual(gx, 0)
        self.assertLess(gx, ROOT_METERS)
        self.assertGreaterEqual(gy, 0)
        self.assertLess(gy, ROOT_METERS)
        self.assertGreaterEqual(gz, 0)
        self.assertLess(gz, ROOT_METERS)

    def test_same_point_one_voxel(self):
        p = _lla_to_ecef_simple(35.0, -97.0, 150.0)
        steps = traverse_voxels_between_ecef(p, p, 14)
        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0].t0, 0.0)
        self.assertEqual(steps[0].t1, 1.0)

    def test_path_int_grid_roundtrip_small_depth(self):
        depth = 8
        ix, iy, iz = 3, 5, 2
        pi = path_int_from_grid_cell(ix, iy, iz, depth)
        self.assertGreaterEqual(pi, 0)
        steps = traverse_voxels_between_ecef((0.0, 0.0, 0.0), (1000.0, 500.0, 200.0), 12)
        ids = [s.path_int for s in steps]
        self.assertEqual(len(ids), len(set(ids)))

    def test_outside_root_voxel_raises(self):
        with self.assertRaises(VoxelTraverseError):
            ecef_to_gobbo(2e9, 0.0, 0.0)

    def test_long_segment_many_steps(self):
        a = _lla_to_ecef_simple(40.7, -74.0, 10.0)
        b = _lla_to_ecef_simple(34.0, -118.2, 100.0)
        steps = traverse_voxels_between_ecef(a, b, 10)
        self.assertGreater(len(steps), 2)


if __name__ == "__main__":
    unittest.main()
