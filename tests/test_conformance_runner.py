# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

import json
import unittest
from pathlib import Path

from gobbo.core.gobbo import (
    HAS_DEPS,
    gobbo_from_lla_path_oct,
    gobbo_from_mgrs,
    gobbo_from_utm,
    gobbo_path_oct,
    gobbo_to_ecef,
    gobbo_to_lla,
    path_int_to_path_oct,
    path_oct_to_path_int,
)


class TestGobboConformanceRunner(unittest.TestCase):
    def _load_vectors(self):
        vectors = []
        base = Path(__file__).parent / "conformance_vectors"
        for json_file in sorted(base.glob("*.json")):
            rows = json.loads(json_file.read_text(encoding="utf-8"))
            self.assertIsInstance(rows, list, f"{json_file} must contain a JSON array")
            vectors.extend(rows)
        self.assertGreater(len(vectors), 0, "No conformance vectors found")
        return vectors

    def test_vectors(self):
        vectors = self._load_vectors()
        for vector in vectors:
            with self.subTest(id=vector.get("id", "unknown")):
                kind = vector["kind"]
                if kind == "path_encoding":
                    self._assert_path_encoding(vector)
                elif kind == "forward":
                    self._assert_forward(vector)
                elif kind == "reverse":
                    self._assert_reverse(vector)
                else:
                    self.fail(f"Unknown conformance vector kind: {kind}")

    def _assert_path_encoding(self, vector):
        path_oct = vector["path_oct"]
        depth = vector["depth"]
        expected_path_int = vector["path_int"]
        self.assertEqual(path_oct_to_path_int(path_oct), expected_path_int)
        self.assertEqual(path_int_to_path_oct(expected_path_int, depth), path_oct)

    def _assert_forward(self, vector):
        system = vector["system"]
        depth = vector["depth"]
        expected_block = vector.get("expected_precise") if HAS_DEPS and vector.get("expected_precise") else vector["expected"]
        expected_oct = expected_block["path_oct"]
        expected_int = expected_block["path_int"]
        payload = vector["input"]

        if system == "ecef":
            path_oct, observed_depth = gobbo_path_oct(
                payload["x_km"], payload["y_km"], payload["z_km"], depth
            )
        elif system == "lla":
            path_oct, observed_depth = gobbo_from_lla_path_oct(
                payload["lat_deg"], payload["lon_deg"], payload["alt_m"], depth
            )
        elif system == "utm":
            if not HAS_DEPS:
                self.skipTest("pyproj not installed; UTM/MGRS require exact inverse projection")
            path_int, observed_depth = gobbo_from_utm(
                payload["zone"],
                payload["easting_m"],
                payload["northing_m"],
                payload["hemisphere"],
                payload["alt_m"],
                depth,
            )
            path_oct = path_int_to_path_oct(path_int, observed_depth)
        elif system == "mgrs":
            if not HAS_DEPS:
                self.skipTest("pyproj not installed; UTM/MGRS require exact inverse projection")
            path_int, observed_depth = gobbo_from_mgrs(
                payload["mgrs"], payload["alt_m"], depth
            )
            path_oct = path_int_to_path_oct(path_int, observed_depth)
        else:
            self.fail(f"Unsupported forward system: {system}")
            return

        self.assertEqual(observed_depth, depth)
        self.assertEqual(path_oct, expected_oct)
        self.assertEqual(path_oct_to_path_int(path_oct), expected_int)

    def _assert_reverse(self, vector):
        path_int = vector["path_int"]
        depth = vector["depth"]
        center, _, _ = gobbo_to_ecef(path_int, depth)
        lat, lon, alt = gobbo_to_lla(path_int, depth)

        expected_center = vector["expected"]["center_ecef_km"]
        expected_lla = vector["expected"]["lla"]
        tol = vector["tolerances"]

        for observed, expected in zip(center, expected_center):
            self.assertAlmostEqual(observed, expected, delta=tol["ecef_km_abs"])
        self.assertAlmostEqual(lat, expected_lla[0], delta=tol["lat_deg_abs"])
        self.assertAlmostEqual(lon, expected_lla[1], delta=tol["lon_deg_abs"])
        self.assertAlmostEqual(alt, expected_lla[2], delta=tol["alt_m_abs"])


if __name__ == "__main__":
    unittest.main()
