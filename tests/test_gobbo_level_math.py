import unittest

from gobbo.core.gobbo import (
    gobbo_from_lla,
    gobbo_path_oct,
    gobbo_to_ecef,
)


class TestGobboLevelMath(unittest.TestCase):
    def test_level0_root_cube_is_1_million_km(self):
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
        # Uses octant 7 ("7" / "77") because path_int 0 decodes to the ROOT
        # bounds (frozen quirk shared with the TS reference decodePathInt).
        _, min_l1, max_l1 = gobbo_to_ecef(7, 1)
        _, min_l2, max_l2 = gobbo_to_ecef(63, 2)

        edge_l1 = max_l1[0] - min_l1[0]
        edge_l2 = max_l2[0] - min_l2[0]
        self.assertAlmostEqual(edge_l1, 500_000.0, places=6)
        self.assertAlmostEqual(edge_l2, 250_000.0, places=6)
        self.assertAlmostEqual(edge_l2, edge_l1 / 2.0, places=6)

    def test_earth_locked_inside_root_cube(self):
        # Earth center (LLA 0,0,0 converted through ECEF) always resolves within root.
        path_int, depth = gobbo_from_lla(0.0, 0.0, 0.0, depth=1)
        self.assertEqual(depth, 1)
        self.assertTrue(0 <= path_int <= 7)


if __name__ == "__main__":
    unittest.main()
