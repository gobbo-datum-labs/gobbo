# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

import unittest

from gobbo.core.stamp_interactions import build_interaction_row, compute_interaction_metrics
from gobbo.core.stamp_models import StampFact, StampSpatial
from gobbo.core.stamp_sentence import build_gobbo_sentence


class TestStampSdkPhase2(unittest.TestCase):
    def test_sentence_builder_is_deterministic(self):
        stamp = StampFact(
            spatial=StampSpatial(path_int=123, depth=10, path_oct="0173"),
            temporal="2026-04-12T10:11:12Z",
            assignment="sensor.alpha",
            metric="temperature_c",
            point=23.5,
        )
        sentence = build_gobbo_sentence(stamp)
        self.assertEqual(
            sentence,
            "At 0173@10 at 2026-04-12T10:11:12.000Z, sensor.alpha's temperature_c of 23.5.",
        )

    def test_interaction_calculators(self):
        metrics = compute_interaction_metrics(
            anchor_ecef_m=(0.0, 0.0, 0.0),
            neighbor_ecef_m=(0.0, 100.0, 0.0),
            anchor_temporal="2026-04-12T10:00:00Z",
            neighbor_temporal="2026-04-12T10:00:10Z",
            anchor_point=10.0,
            neighbor_point=30.0,
        )
        self.assertAlmostEqual(metrics["distance_m"], 100.0, places=6)
        self.assertAlmostEqual(metrics["delta_t_s"], 10.0, places=6)
        self.assertAlmostEqual(metrics["lead_lag_s"], 10.0, places=6)
        self.assertAlmostEqual(metrics["delta_v"], 20.0, places=6)
        self.assertAlmostEqual(metrics["dvalue_dtime"], 2.0, places=6)
        self.assertAlmostEqual(metrics["dvalue_ddistance"], 0.2, places=6)
        self.assertAlmostEqual(metrics["ddistance_dtime"], 10.0, places=6)

    def test_build_interaction_row(self):
        a = StampFact(
            spatial=StampSpatial(path_int=1, depth=10),
            temporal="2026-04-12T10:00:00Z",
            assignment="a",
            metric="metric",
            point=1.0,
            stamp_id="s1",
        )
        b = StampFact(
            spatial=StampSpatial(path_int=2, depth=10),
            temporal="2026-04-12T10:00:20Z",
            assignment="b",
            metric="metric",
            point=5.0,
            stamp_id="s2",
        )
        row = build_interaction_row(a, b, (0.0, 0.0, 0.0), (3.0, 4.0, 0.0))
        self.assertEqual(row.anchor_stamp_id, "s1")
        self.assertEqual(row.neighbor_stamp_id, "s2")
        self.assertAlmostEqual(row.distance_m, 5.0, places=6)
        self.assertAlmostEqual(row.delta_t_s, 20.0, places=6)
        self.assertAlmostEqual(row.delta_v, 4.0, places=6)


if __name__ == "__main__":
    unittest.main()
