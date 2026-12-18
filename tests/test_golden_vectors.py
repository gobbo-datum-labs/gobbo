# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""Cross-platform golden-vector parity for the Gobbo 9D Voxel Datum
(gobbo:v1, identity epoch 2 — exact fixed-point transform + picometer core).

Asserts the Python SDK reproduces the shared fixture generated from the
reference TypeScript implementation EXACTLY:

- exact LLA -> ECEF integer picometers (bit-identical)
- the full fixed-point intermediate trace (fxTrace) for the trace points
- pathInt/pathOct encode at depths 22/30/40/50/60 from BOTH the LLA input
  and the exact ECEF-pm input (bit-identical)
- pm-exact half-open voxel bounds and the centre-doctrine centre
  (seam point where all eight children meet, ECEF pm — bit-identical)
- float decode bounds at millimeter precision
- Sphere-in-Voxel depth selection (1.15 margin)
- 2TD (Gobbo Azimuth / Gobbo Tilt / distance) for the ECEF displacement pairs

Stdlib only: runs under plain ``python3 -m unittest`` (pytest also collects it).
The fixture is the shared conformance pack: conformance/gobbo-golden-vectors.json.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from gobbo.core import gobbo_exact
from gobbo.core.constants import CENTER_METERS
from gobbo.core.gobbo import (
    gobbo_center_ecef_pm,
    gobbo_depth_for_precision_lla,
    gobbo_from_ecef_pm,
    gobbo_from_lla,
    gobbo_from_lla_path_oct,
    gobbo_ghn_basis_from_ecef,
    gobbo_min_max_pm,
    gobbo_to_ecef_meters,
    lla_to_ecef_display_m,
)
from gobbo.core.pairwise_stamp import (
    ecef_delta_from_gobbo_az_tilt_distance,
    ecef_offset_to_traverse_tilt_distance,
    gobbo_azimuth_deg,
    gobbo_azimuth_tilt_distance_m,
    gobbo_tilt_deg,
)

#: Shared conformance pack (every language tests against these same files).
_GOLDEN = Path(__file__).resolve().parents[1] / "conformance" / "gobbo-golden-vectors.json"

_FX_TRACE_KEYS = (
    "phiFx",
    "lambdaFx",
    "sinPhiFx",
    "cosPhiFx",
    "sinLambdaFx",
    "cosLambdaFx",
    "wFx",
    "nFx",
    "nReducedFx",
    "xFx",
    "yFx",
    "zFx",
)


@unittest.skipUnless(_GOLDEN.exists(), "conformance pack not present")
class TestGoldenVectors(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = json.loads(_GOLDEN.read_text(encoding="utf-8"))
        assert cls.fixture["datumId"] == "gobbo:v1"
        assert cls.fixture["identityEpoch"] == 2

    def test_exact_ecef_picometers_bit_identical(self):
        for p in self.fixture["points"]:
            x_pm, y_pm, z_pm = gobbo_exact.lla_to_ecef_pm(p["lat"], p["lon"], p["alt"])
            self.assertEqual(str(x_pm), p["ecefPm"]["x"], p["name"])
            self.assertEqual(str(y_pm), p["ecefPm"]["y"], p["name"])
            self.assertEqual(str(z_pm), p["ecefPm"]["z"], p["name"])

    def test_fixed_point_trace_bit_identical(self):
        for p in self.fixture["points"]:
            trace = p.get("fxTrace")
            if not trace:
                continue
            lat_fx = gobbo_exact.float64_to_fx(p["lat"])
            lon_fx = gobbo_exact.float64_to_fx(p["lon"])
            alt_fx = gobbo_exact.float64_to_fx(p["alt"])
            self.assertEqual(str(lat_fx), trace["latFx"], p["name"])
            self.assertEqual(str(lon_fx), trace["lonFx"], p["name"])
            self.assertEqual(str(alt_fx), trace["altFx"], p["name"])
            t = gobbo_exact.lla_to_ecef_fx_trace(lat_fx, lon_fx, alt_fx)
            for key in _FX_TRACE_KEYS:
                self.assertEqual(str(t[key]), trace[key], f"{p['name']} {key}")

    def test_path_int_and_path_oct_bit_identical_from_lla(self):
        for p in self.fixture["points"]:
            for v in p["voxels"]:
                path_int, depth = gobbo_from_lla(p["lat"], p["lon"], p["alt"], v["depth"])
                self.assertEqual(depth, v["depth"])
                self.assertEqual(str(path_int), v["pathInt"], f"{p['name']} depth={v['depth']}")
                path_oct, _ = gobbo_from_lla_path_oct(p["lat"], p["lon"], p["alt"], v["depth"])
                self.assertEqual(path_oct, v["pathOct"], f"{p['name']} depth={v['depth']}")

    def test_path_int_bit_identical_from_ecef_pm(self):
        for p in self.fixture["points"]:
            x_pm = int(p["ecefPm"]["x"])
            y_pm = int(p["ecefPm"]["y"])
            z_pm = int(p["ecefPm"]["z"])
            for v in p["voxels"]:
                path_int, depth = gobbo_from_ecef_pm(x_pm, y_pm, z_pm, v["depth"])
                self.assertEqual(depth, v["depth"])
                self.assertEqual(str(path_int), v["pathInt"], f"{p['name']} depth={v['depth']}")

    def test_pm_bounds_and_center_bit_identical(self):
        for p in self.fixture["points"]:
            for v in p["voxels"]:
                path_int = int(v["pathInt"])
                depth = v["depth"]
                mins, maxs = gobbo_min_max_pm(path_int, depth)
                for i, axis in enumerate(("x", "y", "z")):
                    self.assertEqual(str(mins[i]), v["minGPm"][axis], f"{p['name']} d={depth} min{axis}")
                    self.assertEqual(str(maxs[i]), v["maxGPm"][axis], f"{p['name']} d={depth} max{axis}")
                center = gobbo_center_ecef_pm(path_int, depth)
                for i, axis in enumerate(("x", "y", "z")):
                    self.assertEqual(
                        str(center[i]), v["centerEcefPm"][axis], f"{p['name']} d={depth} center{axis}"
                    )

    def test_decode_bounds_millimeter_precision(self):
        for p in self.fixture["points"]:
            path_int_by_depth = {v["depth"]: int(v["pathInt"]) for v in p["voxels"]}
            for b in p["boundsX"]:
                depth = b["depth"]
                _, min_m, max_m = gobbo_to_ecef_meters(path_int_by_depth[depth], depth)
                # Fixture bounds are Gobbo meters (ECEF + 5e8 offset) at mm precision.
                self.assertEqual(f"{min_m[0] + CENTER_METERS:.3f}", b["minGx"], f"{p['name']} depth={depth}")
                self.assertEqual(f"{max_m[0] + CENTER_METERS:.3f}", b["maxGx"], f"{p['name']} depth={depth}")

    def test_sphere_in_voxel_depth_selection(self):
        for p in self.fixture["points"]:
            for case in p["sphereInVoxel"]:
                depth = gobbo_depth_for_precision_lla(p["lat"], p["lon"], p["alt"], case["radiusM"])
                self.assertEqual(depth, case["depth"], f"{p['name']} r={case['radiusM']}")

    def test_two_td_vectors(self):
        for t in self.fixture["twoTd"]:
            az, tilt, dist = ecef_offset_to_traverse_tilt_distance(t["dx"], t["dy"], t["dz"])
            self.assertEqual(f"{az:.9f}", t["traverseDeg"], str(t))
            self.assertEqual(f"{tilt:.9f}", t["tiltDeg"], str(t))
            self.assertEqual(f"{dist:.6f}", t["distanceM"], str(t))
            # The public wrappers are the same function (no second convention).
            self.assertEqual(gobbo_azimuth_tilt_distance_m(t["dx"], t["dy"], t["dz"]), (az, tilt, dist))
            self.assertEqual(gobbo_azimuth_deg(t["dx"], t["dy"]), az)
            self.assertEqual(gobbo_tilt_deg(t["dx"], t["dy"], t["dz"]), tilt)
            # Forward/inverse round trip.
            if dist > 0:
                dx, dy, dz = ecef_delta_from_gobbo_az_tilt_distance(az, tilt, dist)
                self.assertAlmostEqual(dx, t["dx"], delta=1e-6 * max(1.0, dist))
                self.assertAlmostEqual(dy, t["dy"], delta=1e-6 * max(1.0, dist))
                self.assertAlmostEqual(dz, t["dz"], delta=1e-6 * max(1.0, dist))

    def test_ghn_basis_matches_fixture_including_pole_fallback(self):
        """GHN (N-Line, East, G-Line down) at each fixture point, 12 decimals,
        including the north-pole +Y fallback point."""
        names = set()
        for p in self.fixture["points"]:
            ghn = p.get("ghn")
            if not ghn:
                continue
            names.add(p["name"])
            x, y, z = lla_to_ecef_display_m(p["lat"], p["lon"], p["alt"])
            north, east, down = gobbo_ghn_basis_from_ecef(x, y, z)
            for vec, key in ((north, "north"), (east, "east"), (down, "down")):
                for i, axis in enumerate(("x", "y", "z")):
                    self.assertAlmostEqual(
                        vec[i], float(ghn[key][axis]), delta=5e-13, msg=f"{p['name']} {key}.{axis}"
                    )
            # east is on the H-Plane with no Z component off the poles (C4).
            self.assertAlmostEqual(east[2], 0.0, delta=1e-12, msg=p["name"])
        self.assertIn("north-pole-ghn-fallback", names)


if __name__ == "__main__":
    unittest.main()
