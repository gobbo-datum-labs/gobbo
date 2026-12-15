"""Pydantic response models (requires pydantic; CI installs it for this test)."""

import unittest

from gobbo.stamp_http_models import (
    ByVoxelOk,
    PopularOk,
    StampApiError,
    StampPushOk,
    parse_by_voxel_response,
    parse_popular_response,
    parse_stamp_push_response,
)


class TestStampHttpModels(unittest.TestCase):
    def test_by_voxel_ok(self) -> None:
        r = parse_by_voxel_response(
            {"ok": True, "path_int": "1", "depth": 10, "count": 0, "stamps": []}
        )
        self.assertIsInstance(r, ByVoxelOk)
        self.assertEqual(r.path_int, "1")

    def test_by_voxel_error(self) -> None:
        r = parse_by_voxel_response({"ok": False, "error": "x"})
        self.assertIsInstance(r, StampApiError)

    def test_push_and_popular(self) -> None:
        p = parse_stamp_push_response({"ok": True, "saved": 2, "jobId": "j"})
        self.assertIsInstance(p, StampPushOk)
        self.assertEqual(p.saved, 2)
        pop = parse_popular_response(
            {"ok": True, "depth": 20, "count": 3, "isPopular": False}
        )
        self.assertIsInstance(pop, PopularOk)
        self.assertEqual(pop.count, 3)


if __name__ == "__main__":
    unittest.main()
