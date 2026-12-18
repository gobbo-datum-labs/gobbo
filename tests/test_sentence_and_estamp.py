# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""The full STAMP sentence (value ± error, unit, source) and E-STAMP future tense + scoring."""

import json
import unittest
from pathlib import Path

import gobbo
from gobbo.core.stamp_models import StampFact, StampSpatial
from gobbo.core.stamp_sentence import build_stamp_sentence

PLACE = dict(lat=13.4834, lon=144.7967, alt=10668.0, depth=22)
VALID_MS = 1797562800000  # 2026-12-18T03:00:00Z
ISSUED_MS = VALID_MS - 3_600_000


class TestFullSentence(unittest.TestCase):
    def test_base_template_unchanged(self):
        s = build_stamp_sentence(
            depth=10, time="2026-04-12T10:11:12Z", assignment="sensor.alpha",
            metric="temperature_c", point="23.5", path_oct="0173",
        )
        self.assertEqual(s, "At 0173@10 at 2026-04-12T10:11:12.000Z, sensor.alpha's temperature_c of 23.5.")

    def test_value_error_unit_source(self):
        s = build_stamp_sentence(
            depth=22, time=VALID_MS, assignment="callsign:GDL1", metric="ground_speed",
            point="452", point_unit="kt", point_error=3, source="adsb.lol", path_oct="52",
        )
        self.assertEqual(
            s,
            "At 52@22 at 2026-12-18T03:00:00.000Z, callsign:GDL1's ground_speed of 452 kt ±3, per adsb.lol.",
        )

    def test_error_uses_frozen_number_rule(self):
        s = build_stamp_sentence(depth=1, time=0, assignment="a", metric="m", point="1",
                                 point_error=0.5000, path_oct="7")
        self.assertIn("of 1 ±0.5.", s)
        s = build_stamp_sentence(depth=1, time=0, assignment="a", metric="m", point="1",
                                 point_error=2.0, path_oct="7")
        self.assertIn("of 1 ±2.", s)

    def test_rejects_negative_or_nan_error(self):
        for bad in (-1.0, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                build_stamp_sentence(depth=1, time=0, assignment="a", metric="m", point="1",
                                     point_error=bad, path_oct="7")

    def test_stampfact_carries_units_and_error(self):
        fact = StampFact(
            spatial=StampSpatial(path_int=1, depth=1, path_oct="1"),
            temporal=str(VALID_MS), assignment="nexrad:KTLX", metric="reflectivity",
            point=45.0, point_unit="dBZ", point_error=1.5, source="noaa.nexrad",
        )
        self.assertEqual(
            gobbo.build_gobbo_sentence(fact),
            "At 1@1 at 2026-12-18T03:00:00.000Z, nexrad:KTLX's reflectivity of 45 dBZ ±1.5, per noaa.nexrad.",
        )

    def test_create_stamp_record_and_sentence(self):
        s = gobbo.create_stamp(temporal=VALID_MS, assignment="callsign:GDL1", metric="ground_speed",
                               point=452, point_unit="kt", point_error=3, source="adsb.lol",
                               created_at=VALID_MS + 5, **PLACE)
        self.assertEqual(s.point_unit, "kt")
        self.assertEqual(s.point_error, 3.0)
        self.assertTrue(s.sentence.endswith("ground_speed of 452 kt ±3, per adsb.lol."))

    def test_unit_and_error_are_not_hashed(self):
        kw = dict(temporal=VALID_MS, assignment="a", metric="m", point=1, source="s",
                  created_at=VALID_MS, **PLACE)
        self.assertEqual(
            gobbo.create_stamp(**kw).stamp_id,
            gobbo.create_stamp(point_unit="kt", point_error=2, **kw).stamp_id,
        )

    def test_unit_rejects_control_characters(self):
        with self.assertRaises(gobbo.StampCanonicalV2Error):
            gobbo.create_stamp(temporal=VALID_MS, assignment="a", metric="m", point=1,
                               point_unit="k\nt", **PLACE)


class TestSentenceConformancePack(unittest.TestCase):
    """conformance/stamp-sentence-vectors.json: the same file every language runs."""

    FIXTURE = Path(__file__).resolve().parents[1] / "conformance" / "stamp-sentence-vectors.json"

    @staticmethod
    def render(i):
        return build_stamp_sentence(
            depth=i["depth"], time=i["time"], assignment=i["assignment"], metric=i["metric"],
            point=i["point"], path_oct=i.get("pathOct"), path_int=i.get("pathInt"),
            point_unit=i.get("pointUnit"), point_error=i.get("pointError"),
            source=i.get("source"), tense=i.get("tense", "present"), issued_at=i.get("issuedAt"),
        )

    def test_every_case(self):
        doc = json.loads(self.FIXTURE.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(doc["cases"]), 18)
        for case in doc["cases"]:
            with self.subTest(case["name"]):
                self.assertEqual(self.render(case["input"]), case["sentence"])
        for case in doc["rejected"]:
            with self.subTest(case["name"]):
                with self.assertRaises(ValueError):
                    self.render(case["input"])


class TestScoreConformancePack(unittest.TestCase):
    """conformance/estamp-score-vectors.json: the same file every language runs."""

    FIXTURE = Path(__file__).resolve().parents[1] / "conformance" / "estamp-score-vectors.json"

    @staticmethod
    def record(d):
        return gobbo.GobboStampRecord(
            path_oct="", path_int=d["pathInt"], depth=d["depth"], temporal=str(d["temporalMs"]),
            temporal_ms=d["temporalMs"], assignment=d["assignment"], metric=d["metric"],
            point=d["point"], point_value=None, lat=0.0, lon=0.0, alt=0.0, source=d["source"],
            created_at_ms=d["createdAtMs"], fact_kind=d["factKind"], datum_id="gobbo:v1",
            stamp_id=d["stampId"], sentence="", point_unit=d["pointUnit"],
            point_error=d["pointError"],
        )

    def test_every_case(self):
        doc = json.loads(self.FIXTURE.read_text(encoding="utf-8"))
        num = lambda x: None if x is None else gobbo.js_number_string(x)
        for case in doc["cases"]:
            with self.subTest(case["name"]):
                s = gobbo.score_estamp(self.record(case["estamp"]), self.record(case["observed"]),
                                       time_tolerance_ms=case["timeToleranceMs"])
                got = {
                    "error": num(s.error), "absError": num(s.abs_error),
                    "leadTimeS": num(s.lead_time_s), "combinedSigma": num(s.combined_sigma),
                    "z": num(s.z), "withinError": s.within_error,
                    "commonPathInt": s.common_path_int, "commonDepth": s.common_depth,
                    "sentence": s.sentence,
                }
                self.assertEqual(got, case["expected"])
        for case in doc["rejected"]:
            with self.subTest(case["name"]):
                with self.assertRaises(gobbo.EStampError):
                    gobbo.score_estamp(self.record(case["estamp"]), self.record(case["observed"]),
                                       time_tolerance_ms=case["timeToleranceMs"])


class TestEStamp(unittest.TestCase):
    def forecast(self, **over):
        kw = dict(valid_at=VALID_MS, issued_at=ISSUED_MS, assignment="callsign:GDL1",
                  metric="ground_speed", point=450, point_error=5, point_unit="kt",
                  source="gdl.forecast", **PLACE)
        kw.update(over)
        return gobbo.create_estamp(**kw)

    def observed(self, point=452, error=3, **over):
        kw = dict(temporal=VALID_MS, assignment="callsign:GDL1", metric="ground_speed",
                  point=point, point_error=error, point_unit="kt", source="adsb.lol",
                  created_at=VALID_MS + 1000, **PLACE)
        kw.update(over)
        return gobbo.create_stamp(**kw)

    def test_future_tense_sentence(self):
        e = self.forecast()
        self.assertEqual(e.fact_kind, "estimate")
        self.assertEqual(e.created_at_ms, ISSUED_MS)
        self.assertEqual(e.issued_at_ms, ISSUED_MS)
        self.assertTrue(e.sentence.startswith(f"At {e.path_oct}@22 at 2026-12-18T03:00:00.000Z, "))
        self.assertTrue(e.sentence.endswith(
            "callsign:GDL1's ground_speed will be 450 kt ±5, per gdl.forecast, "
            "issued 2026-12-18T02:00:00.000Z."
        ))

    def test_same_shape_as_the_stamp_it_predicts(self):
        e, o = self.forecast(), self.observed()
        for f in ("path_int", "depth", "temporal_ms", "assignment", "metric", "point_unit"):
            self.assertEqual(getattr(e, f), getattr(o, f), f)
        self.assertNotEqual(e.stamp_id, o.stamp_id)

    def test_must_be_issued_before_valid_time(self):
        with self.assertRaises(gobbo.EStampError):
            self.forecast(issued_at=VALID_MS)

    def test_score_within_error(self):
        sc = gobbo.score_estamp(self.forecast(), self.observed())
        self.assertEqual(sc.error, 2.0)
        self.assertAlmostEqual(sc.combined_sigma, (25 + 9) ** 0.5)
        self.assertTrue(sc.within_error)
        self.assertEqual(sc.lead_time_s, 3600.0)
        self.assertEqual(
            sc.sentence,
            "gdl.forecast's forecast of callsign:GDL1's ground_speed was 450 kt; adsb.lol observed "
            "452 kt, an error of 2 kt, within its ±, 3600 s ahead.",
        )

    def test_score_outside_error(self):
        sc = gobbo.score_estamp(self.forecast(), self.observed(point=470))
        self.assertFalse(sc.within_error)
        self.assertGreater(sc.z, 1)

    def test_score_across_depths_uses_the_containing_voxel(self):
        coarse = self.forecast(depth=18)
        sc = gobbo.score_estamp(coarse, self.observed())
        self.assertEqual(sc.common_depth, 18)
        self.assertEqual(sc.common_path_int, coarse.path_int)

    def test_score_rejects_mismatches(self):
        e = self.forecast()
        with self.assertRaises(gobbo.EStampError):
            gobbo.score_estamp(e, self.observed(metric="altitude"))
        with self.assertRaises(gobbo.EStampError):
            gobbo.score_estamp(e, self.observed(point_unit="km/h"))
        with self.assertRaises(gobbo.EStampError):
            gobbo.score_estamp(e, self.observed(temporal=VALID_MS + 60_000))
        with self.assertRaises(gobbo.EStampError):
            gobbo.score_estamp(e, self.observed(lat=-33.865, lon=151.209))
        with self.assertRaises(gobbo.EStampError):
            gobbo.score_estamp(self.observed(), e)

    def test_time_tolerance(self):
        sc = gobbo.score_estamp(self.forecast(), self.observed(temporal=VALID_MS + 500),
                                time_tolerance_ms=1000)
        self.assertEqual(sc.error, 2.0)


if __name__ == "__main__":
    unittest.main()
