# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

import json
import os
import subprocess
import sys
import unittest


class TestCliStampSubcommands(unittest.TestCase):
    def _run_cli(self, args):
        # sys.executable (not "python3") so the test works against an
        # installed wheel in any venv, not just a source checkout.
        cmd = [sys.executable, "-m", "gobbo.core.cli"] + args
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=True,
            env={**os.environ, "PYTHONPATH": "."},
        )

    def test_stamp_sentence_subcommand(self):
        result = self._run_cli(
            [
                "stamp-sentence",
                "--path-int",
                "123",
                "--depth",
                "10",
                "--path-oct",
                "0173",
                "--temporal",
                "2026-04-12T10:11:12Z",
                "--assignment",
                "sensor.alpha",
                "--metric",
                "temperature_c",
                "--point",
                "23.5",
            ]
        )
        self.assertEqual(
            result.stdout.strip(),
            "At 0173@10 at 2026-04-12T10:11:12.000Z, sensor.alpha's temperature_c of 23.5.",
        )

    def test_stamp_interaction_subcommand(self):
        result = self._run_cli(
            [
                "stamp-interaction",
                "--anchor-path-int",
                "1",
                "--anchor-depth",
                "10",
                "--anchor-time",
                "2026-04-12T10:00:00Z",
                "--anchor-assignment",
                "sensor.a",
                "--anchor-metric",
                "temperature_c",
                "--anchor-point",
                "10",
                "--anchor-ecef-m",
                "0",
                "0",
                "0",
                "--neighbor-path-int",
                "2",
                "--neighbor-depth",
                "10",
                "--neighbor-time",
                "2026-04-12T10:00:10Z",
                "--neighbor-assignment",
                "sensor.b",
                "--neighbor-metric",
                "temperature_c",
                "--neighbor-point",
                "30",
                "--neighbor-ecef-m",
                "0",
                "100",
                "0",
            ]
        )
        payload = json.loads(result.stdout.strip())
        self.assertAlmostEqual(payload["distance_m"], 100.0, places=6)
        self.assertAlmostEqual(payload["delta_t_s"], 10.0, places=6)
        self.assertAlmostEqual(payload["lead_lag_s"], 10.0, places=6)
        self.assertAlmostEqual(payload["delta_v"], 20.0, places=6)
        self.assertAlmostEqual(payload["dvalue_dtime"], 2.0, places=6)


if __name__ == "__main__":
    unittest.main()
