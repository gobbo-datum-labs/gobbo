# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

import unittest

from gobbo.core.gobbo import (
    gobbo_center_ecef_pm,
    gobbo_from_lla,
    gobbo_min_max_pm,
    gobbo_path_oct,
    gobbo_to_ecef,
)


class TestGobboLevelMath(unittest.TestCase):
    def test_level0_root_voxel_is_1_million_km(self):
        center, min_bounds, max_bounds = gobbo_to_ecef(0, 0)
        self.assertEqual(center, (0.0, 0.0, 0.0))

        edge_x = max_bounds[0] - min_bounds[0]
        edge_y = max_bounds[1] - min_bounds[1]
        edge_z = max_bounds[2] - min_bounds[2]

        self.assertAlmostEqual(edge_x, 1_000_000.0, places=6)
        self.assertAlmostEqual(edge_y, 1_000_000.0, places=6)
        self.assertAlmostEqual(edge_z, 1_000_000.0, places=6)
        self.assertEqual(min_bounds, (-500_000.0, -500_000.0, -500_000.0))
        self.assertEqual(max_bounds, (500_000.0, 500_000.0, 500_000.0))

    def test_level1_uses_octal_labels_0_to_7(self):
        # Label mapping in gobbo.py:
        # label = (x_bit << 2) | (y_bit << 1) | z_bit
        # with x_bit/y_bit/z_bit set when coordinate is >= 0 in ECEF km.
        for x_bit in (0, 1):
            for y_bit in (0, 1):
                for z_bit in (0, 1):
                    x = 250_000.0 if x_bit else -250_000.0
                    y = 250_000.0 if y_bit else -250_000.0
                    z = 250_000.0 if z_bit else -250_000.0
                    expected = str((x_bit << 2) | (y_bit << 1) | z_bit)

                    path_oct, depth = gobbo_path_oct(x, y, z, depth=1)
                    self.assertEqual(depth, 1)
                    self.assertEqual(path_oct, expected)

    def test_level2_is_one_eighth_of_level1_volume(self):
        # Edge lengths must halve per level: L1=500,000 km, L2=250,000 km.
        for path_l1, path_l2 in ((7, 63), (0, 0)):
            with self.subTest(path_l1=path_l1, path_l2=path_l2):
                _, min_l1, max_l1 = gobbo_to_ecef(path_l1, 1)
                _, min_l2, max_l2 = gobbo_to_ecef(path_l2, 2)

                edge_l1 = max_l1[0] - min_l1[0]
                edge_l2 = max_l2[0] - min_l2[0]
                self.assertAlmostEqual(edge_l1, 500_000.0, places=6)
                self.assertAlmostEqual(edge_l2, 250_000.0, places=6)
                self.assertAlmostEqual(edge_l2, edge_l1 / 2.0, places=6)

    def test_path_int_zero_at_depth_above_zero_is_the_all_zeros_cell(self):
        # Identity is (pathInt, depth): pathInt 0 at depth 1 is octant "0"
        # (the -X/-Y/-Z cell), NOT the root. Root is depth <= 0 only.
        center, min_b, max_b = gobbo_to_ecef(0, 1)
        self.assertEqual(min_b, (-500_000.0, -500_000.0, -500_000.0))
        self.assertEqual(max_b, (0.0, 0.0, 0.0))
        self.assertEqual(center, (-250_000.0, -250_000.0, -250_000.0))

        mins, maxs = gobbo_min_max_pm(0, 1)
        self.assertEqual(mins, (0, 0, 0))
        self.assertEqual(maxs, (5 * 10**20, 5 * 10**20, 5 * 10**20))
        # Centre = seam point where all eight children meet, at depth 2 -> -2.5e8 m per axis.
        self.assertEqual(gobbo_center_ecef_pm(0, 1), (-25 * 10**19,) * 3)

        # Deeper: cell "000" at depth 3 has edge 1.25e5 km.
        _, min_3, max_3 = gobbo_to_ecef(0, 3)
        self.assertAlmostEqual(max_3[0] - min_3[0], 125_000.0, places=6)
        self.assertEqual(min_3, (-500_000.0, -500_000.0, -500_000.0))

    def test_earth_locked_inside_root_voxel(self):
        # Earth center (LLA 0,0,0 converted through ECEF) always resolves within root.
        path_int, depth = gobbo_from_lla(0.0, 0.0, 0.0, depth=1)
        self.assertEqual(depth, 1)
        self.assertTrue(0 <= path_int <= 7)


if __name__ == "__main__":
    unittest.main()
