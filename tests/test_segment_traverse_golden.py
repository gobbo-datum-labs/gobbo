# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""P1.10: segment traversal path_int sequence matches TS golden JSON.

Stdlib only: runs under plain ``python3 -m unittest`` (pytest also collects
it). The fixture is the shared conformance pack:
conformance/segment-traverse-golden.json.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from gobbo.core.gobbo import gobbo_from_ecef
from gobbo.core.voxel_traverse import traverse_voxels_between_ecef

#: Shared conformance pack (every language tests against these same files).
_GOLDEN = Path(__file__).resolve().parents[1] / "conformance" / "segment-traverse-golden.json"

_CASE_IDS = ("degenerate-bixby", "coast-coast-d10", "ok-multi-d18")


@unittest.skipUnless(_GOLDEN.is_file(), "conformance pack not present")
class TestSegmentTraverseGolden(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = json.loads(_GOLDEN.read_text(encoding="utf-8"))
        assert data.get("version") == 1
        cls.cases = {c["id"]: c for c in data["cases"]}

    def test_segment_traverse_matches_ts_golden(self):
        for case_id in _CASE_IDS:
            with self.subTest(case_id=case_id):
                case = self.cases[case_id]
                depth = case["depth"]
                sx, sy, sz = case["start"]
                ex, ey, ez = case["end"]
                steps = traverse_voxels_between_ecef((sx, sy, sz), (ex, ey, ez), depth)
                self.assertEqual([str(s.path_int) for s in steps], case["path_ints"])

    def test_first_step_is_the_exact_encoder_voxel_of_the_start_point(self):
        """The seed cell comes from the exact pm encoder, so the first voxel of
        every traversal is the voxel ``gobbo_from_ecef`` names for the start."""
        for case_id in _CASE_IDS:
            with self.subTest(case_id=case_id):
                case = self.cases[case_id]
                depth = case["depth"]
                sx, sy, sz = case["start"]
                ex, ey, ez = case["end"]
                steps = traverse_voxels_between_ecef((sx, sy, sz), (ex, ey, ez), depth)
                expected, _ = gobbo_from_ecef(sx / 1000.0, sy / 1000.0, sz / 1000.0, depth)
                self.assertEqual(steps[0].path_int, expected)

    def test_max_voxels_cap(self):
        case = self.cases["ok-multi-d18"]
        depth = case["depth"]
        sx, sy, sz = case["start"]
        ex, ey, ez = case["end"]
        steps = traverse_voxels_between_ecef((sx, sy, sz), (ex, ey, ez), depth, max_voxels=3)
        self.assertEqual(len(steps), 3)
        self.assertEqual([str(s.path_int) for s in steps], case["path_ints"][:3])


if __name__ == "__main__":
    unittest.main()
