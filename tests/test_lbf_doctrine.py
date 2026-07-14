"""LBF lattice doctrine conformance (identity epoch v2) — Python port.

Normative section: docs/spec/GOBBO_DATUM_V2_EXACT_TRANSFORM.md,
"LBF lattice doctrine". Every referenced point in the system is an LBF
lattice point:
 (a) a voxel's canonical anchor is its own LBF at depth d (2TD convention);
 (b) a voxel's CENTER is the LBF of child octant 7
     (child_path = path·8 + 7, child_depth = depth + 1) — an exact integer
     lattice point, never a float (min+max)/2;
 (c) only centers (half a cell from every parent face) may be converted to
     LLA and re-encoded; corner points travel as voxel identities.

The round-trip test is the (c) guarantee: center → LLA → re-encode at the
SAME depth returns the ORIGINAL voxel, exactly.

Stdlib only; runs under plain ``python3 -m unittest``.
"""

from __future__ import annotations

import random
import unittest

from gobbo.core.gobbo import (
    gobbo_center_ecef_pm,
    gobbo_ecef_to_lla,
    gobbo_from_lla,
    gobbo_min_max_pm,
    gobbo_to_ecef_meters,
)
from gobbo.core.gobbo_exact import GOBBO_OFFSET_PM

FIXED_POINTS = [
    ("pentagon", 38.870996167380284, -77.05597707092063, 0.0),
    ("equator-prime-meridian", 0.0, 0.0, 0.0),
    ("sydney", -33.865, 151.209, 100.0),
    ("svalbard", 78.22, 15.63, 50.0),
    ("north-pole", 90.0, 0.0, 0.0),
    ("midwest-cruise", 38.5, -90.2, 10668.0),
]


class TestLbfDoctrine(unittest.TestCase):
    def test_center_is_child7_lbf_lattice_point_inside_cell(self):
        rng = random.Random(0x1BF)
        for _ in range(300):
            lat = -90 + 180 * rng.random()
            lon = -180 + 360 * rng.random()
            alt = -400 + 40_000 * rng.random()
            depth = rng.randint(5, 55)
            path_int, _ = gobbo_from_lla(lat, lon, alt, depth)
            if path_int == 0:
                continue
            center = gobbo_center_ecef_pm(path_int, depth)
            mins, maxs = gobbo_min_max_pm(path_int, depth)
            for a in range(3):
                center_g = center[a] + GOBBO_OFFSET_PM
                # Lattice point strictly inside the half-open cell.
                self.assertTrue(mins[a] <= center_g < maxs[a], f"axis {a} depth {depth}")
                # Within 2 pm of the true dyadic midpoint (exact through depth 20).
                diff = abs(2 * center_g - (mins[a] + maxs[a]))
                if depth <= 20:
                    self.assertEqual(diff, 0, f"axis {a} depth {depth}")
                else:
                    self.assertLessEqual(diff, 2, f"axis {a} depth {depth}")

    def test_center_round_trip_returns_original_voxel(self):
        rng = random.Random(0xC37)
        for _ in range(500):
            lat = -90 + 180 * rng.random()
            lon = -180 + 360 * rng.random()
            alt = -400 + 40_000 * rng.random()
            depth = rng.randint(5, 55)
            path_int, _ = gobbo_from_lla(lat, lon, alt, depth)
            center_km, _, _ = gobbo_to_ecef_meters(path_int, depth)  # meters (name legacy)
            c_lat, c_lon, c_alt = gobbo_ecef_to_lla(
                center_km[0] / 1000.0, center_km[1] / 1000.0, center_km[2] / 1000.0
            )
            path_int2, _ = gobbo_from_lla(c_lat, c_lon, c_alt, depth)
            self.assertEqual(path_int2, path_int, f"{lat},{lon},{alt} depth={depth}")

    def test_fixed_points_round_trip_all_depths(self):
        for name, lat, lon, alt in FIXED_POINTS:
            for depth in range(5, 56, 5):
                path_int, _ = gobbo_from_lla(lat, lon, alt, depth)
                center_m, _, _ = gobbo_to_ecef_meters(path_int, depth)
                c_lat, c_lon, c_alt = gobbo_ecef_to_lla(
                    center_m[0] / 1000.0, center_m[1] / 1000.0, center_m[2] / 1000.0
                )
                path_int2, _ = gobbo_from_lla(c_lat, c_lon, c_alt, depth)
                self.assertEqual(path_int2, path_int, f"{name} depth={depth}")


if __name__ == "__main__":
    unittest.main()
