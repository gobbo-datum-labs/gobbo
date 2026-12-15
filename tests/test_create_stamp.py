"""Tests for gobbo.create_stamp — one-call mint (voxel + stampv:2 id + sentence)."""

import unittest

import gobbo
from gobbo.core.create_stamp import DEFAULT_DEPTH

KW = dict(
    lat=40.6413,
    lon=-73.7781,
    alt=4.0,
    depth=30,
    temporal=1752444000,
    assignment="sensor:jfk-roof-1",
    metric="temperature_c",
    point=22.5,
    source="tests",
    created_at=1752444000123,
)


class TestCreateStamp(unittest.TestCase):
    def test_deterministic_stamp_id(self):
        a = gobbo.create_stamp(**KW)
        b = gobbo.create_stamp(**KW)
        self.assertEqual(a.stamp_id, b.stamp_id)
        self.assertEqual(len(a.stamp_id), 64)

    def test_any_field_change_changes_id(self):
        base = gobbo.create_stamp(**KW)
        for key, value in [
            ("point", 22.6),
            ("metric", "temperature_f"),
            ("assignment", "sensor:jfk-roof-2"),
            ("temporal", 1752444001),
            ("lat", 40.6414),
        ]:
            changed = gobbo.create_stamp(**{**KW, key: value})
            self.assertNotEqual(base.stamp_id, changed.stamp_id, key)

    def test_stamp_id_matches_canonical_input(self):
        s = gobbo.create_stamp(**KW)
        expected = gobbo.compute_stamp_id_v2(
            gobbo.CanonicalStampInputV2(
                path_int=s.path_int,
                depth=s.depth,
                temporal_ms=1752444000000,
                assignment=KW["assignment"],
                metric=KW["metric"],
                point="22.5",
                source="tests",
                created_at_ms=1752444000123,
                path_oct=s.path_oct,
                point_value="22.5",
                lat=KW["lat"],
                lon=KW["lon"],
                alt=KW["alt"],
            )
        )
        self.assertEqual(s.stamp_id, expected)

    def test_voxel_matches_gobbo_from_lla(self):
        s = gobbo.create_stamp(**KW)
        path_int, depth = gobbo.gobbo_from_lla(KW["lat"], KW["lon"], KW["alt"], depth=30)
        self.assertEqual(s.path_int, str(path_int))
        self.assertEqual(s.depth, depth)
        self.assertEqual(s.path_oct, gobbo.path_int_to_path_oct(path_int, depth))

    def test_frozen_sentence_template(self):
        s = gobbo.create_stamp(**KW)
        self.assertEqual(
            s.sentence,
            f"At {s.path_oct}@30 at 2025-07-13T22:00:00.000Z, "
            "sensor:jfk-roof-1's temperature_c of 22.5.",
        )

    def test_point_uses_js_number_rule(self):
        s = gobbo.create_stamp(**{**KW, "point": 100.0})
        self.assertEqual(s.point, "100")  # never "100.0"

    def test_precision_m_uses_sphere_in_cube(self):
        kw = {k: v for k, v in KW.items() if k != "depth"}
        fine = gobbo.create_stamp(precision_m=0.02, **kw)
        coarse = gobbo.create_stamp(precision_m=50.0, **kw)
        self.assertGreater(fine.depth, coarse.depth)
        expected = gobbo.gobbo_depth_for_precision_lla(KW["lat"], KW["lon"], KW["alt"], 50.0)
        self.assertEqual(coarse.depth, expected)

    def test_default_depth(self):
        kw = {k: v for k, v in KW.items() if k != "depth"}
        s = gobbo.create_stamp(**kw)
        self.assertEqual(s.depth, DEFAULT_DEPTH)

    def test_depth_and_precision_conflict(self):
        with self.assertRaises(ValueError):
            gobbo.create_stamp(precision_m=5.0, **KW)

    def test_rejects_bad_fact_kind(self):
        with self.assertRaises(ValueError):
            gobbo.create_stamp(**{**KW, "fact_kind": "opinion"})

    def test_rejects_control_characters(self):
        with self.assertRaises(gobbo.StampCanonicalV2Error):
            gobbo.create_stamp(**{**KW, "assignment": "evil\nassignment"})

    def test_correction_fact_kind(self):
        s = gobbo.create_stamp(**{**KW, "fact_kind": "correction"})
        self.assertEqual(s.fact_kind, "correction")


if __name__ == "__main__":
    unittest.main()
