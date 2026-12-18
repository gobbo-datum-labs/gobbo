# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

import json
import unittest
from pathlib import Path

from gobbo.core.gobbo import HAS_DEPS, gobbo_from_lla_path_oct, path_oct_to_path_int


@unittest.skipUnless(HAS_DEPS, "Requires geospatial dependencies (pip install -e '.[geospatial]') for pyproj/mgrs parity")
class TestPythonTsCompatibility(unittest.TestCase):
    def test_voxel_fixtures_match_typescript(self):
        fixture_path = Path(__file__).parent / "fixtures" / "python_ts_voxel_compatibility.json"
        rows = json.loads(fixture_path.read_text(encoding="utf-8"))

        for row in rows:
            with self.subTest(row=row):
                path_oct, depth = gobbo_from_lla_path_oct(
                    row["lat"], row["lon"], row["alt"], row["depth"]
                )
                self.assertEqual(depth, row["depth"])
                self.assertEqual(path_oct, row["path_oct"])
                self.assertEqual(str(path_oct_to_path_int(path_oct)), row["path_int"])


if __name__ == "__main__":
    unittest.main()
