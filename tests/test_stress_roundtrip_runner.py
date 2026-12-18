# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

import os
import unittest

from gobbo.core.gobbo import HAS_DEPS
from tests.stress_roundtrip_runner import run_stress


class TestGobboStressRoundTripRunner(unittest.TestCase):
    @unittest.skipUnless(HAS_DEPS, "Stress conformance requires geospatial dependencies.")
    def test_quick_stress_profile_has_zero_failures(self):
        summary = run_stress(mode=os.getenv("GOBBO_STRESS_MODE", "quick"))
        stats = summary["stats"]
        self.assertTrue(summary["has_deps"])
        self.assertEqual(stats.get("failures", 0), 0)
        self.assertEqual(
            stats.get("roundtrip_lla_identity_ok", 0), stats.get("total_points", 0)
        )
        self.assertEqual(
            stats.get("roundtrip_ecef_identity_ok", 0), stats.get("total_points", 0)
        )
        self.assertEqual(
            stats.get("quantization_bound_ok", 0), stats.get("total_points", 0)
        )


if __name__ == "__main__":
    unittest.main()
