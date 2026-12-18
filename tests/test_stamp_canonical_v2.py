# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""Cross-platform conformance for STAMP canonical serialization v2.

Asserts the Python port reproduces the shared fixture generated from the
reference TypeScript implementation: canonical bytes + SHA-256
stamp_id, NFC/NFD equivalence, control-character rejection, and the frozen
ECMAScript number-formatting vectors.

Stdlib only: runs under plain ``python3 -m unittest`` (pytest also collects
it). The fixture is the shared conformance pack:
conformance/stamp-canonical-v2-vectors.json.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from gobbo.core.stamp_canonical import (
    CANONICAL_V2_VERSION_LINE,
    CanonicalStampInputV2,
    StampCanonicalV2Error,
    compute_stamp_id,
    compute_stamp_id_v2,
    js_number_string,
    temporal_ms_from_temporal,
    to_canonical_string_v2,
)

#: Shared conformance pack (every language tests against these same files).
_FIXTURE = Path(__file__).resolve().parents[1] / "conformance" / "stamp-canonical-v2-vectors.json"


def _input_from(raw: dict) -> CanonicalStampInputV2:
    return CanonicalStampInputV2(
        path_oct=raw.get("pathOct"),
        path_int=raw["pathInt"],
        depth=raw["depth"],
        temporal_ms=raw["temporalMs"],
        assignment=raw["assignment"],
        metric=raw["metric"],
        point=raw["point"],
        point_value=raw.get("pointValue"),
        lat=raw.get("lat"),
        lon=raw.get("lon"),
        alt=raw.get("alt"),
        source=raw["source"],
        created_at_ms=raw["createdAtMs"],
    )


@unittest.skipUnless(_FIXTURE.exists(), "conformance pack not present")
class TestStampCanonicalV2Fixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = json.loads(_FIXTURE.read_text(encoding="utf-8"))
        assert cls.fixture["versionLine"] == CANONICAL_V2_VERSION_LINE == "stampv:2"

    def test_canonical_bytes_and_stamp_id_match_reference(self):
        self.assertTrue(self.fixture["cases"], "fixture has no cases")
        for case in self.fixture["cases"]:
            inp = _input_from(case["input"])
            self.assertEqual(to_canonical_string_v2(inp), case["canonical"], case["name"])
            self.assertEqual(compute_stamp_id_v2(inp), case["stampId"], case["name"])

    def test_nfc_and_nfd_inputs_hash_identically(self):
        self.assertTrue(self.fixture["nfcPairs"], "fixture has no NFC pairs")
        for pair in self.fixture["nfcPairs"]:
            nfc = _input_from(pair["inputNfc"])
            nfd = _input_from(pair["inputNfd"])
            # The fixture really carries two different code point sequences.
            self.assertNotEqual(pair["inputNfc"]["assignment"], pair["inputNfd"]["assignment"])
            self.assertEqual(to_canonical_string_v2(nfc), pair["canonical"], pair["name"])
            self.assertEqual(to_canonical_string_v2(nfd), pair["canonical"], pair["name"])
            self.assertEqual(compute_stamp_id_v2(nfd), pair["stampId"], pair["name"])

    def test_control_character_inputs_are_rejected(self):
        self.assertTrue(self.fixture["rejected"], "fixture has no rejected cases")
        for case in self.fixture["rejected"]:
            with self.assertRaises(StampCanonicalV2Error, msg=case.get("name")):
                to_canonical_string_v2(_input_from(case["input"]))

    def test_js_number_string_matches_every_frozen_vector(self):
        self.assertGreaterEqual(len(self.fixture["jsNumberString"]), 10)
        for vec in self.fixture["jsNumberString"]:
            self.assertEqual(
                js_number_string(float(vec["valueRepr"])), vec["expected"], vec["valueRepr"]
            )


class TestStampCanonicalV2Standalone(unittest.TestCase):
    def test_js_number_string_mission_cases(self):
        self.assertEqual(js_number_string(100.0), "100")
        self.assertEqual(js_number_string(0.5), "0.5")
        self.assertEqual(js_number_string(1e21), "1e+21")
        self.assertEqual(js_number_string(1.5e-7), "1.5e-7")
        self.assertEqual(js_number_string(-0.0), "0")
        # Python-vs-JS rendering divergence cases the port must fix up:
        self.assertEqual(js_number_string(1e16), "10000000000000000")  # repr gives '1e+16'
        self.assertEqual(js_number_string(0.00001), "0.00001")  # repr gives '1e-05'
        with self.assertRaises(StampCanonicalV2Error):
            js_number_string(float("nan"))
        with self.assertRaises(StampCanonicalV2Error):
            js_number_string(float("inf"))

    def test_temporal_ms_floors_to_milliseconds(self):
        self.assertEqual(temporal_ms_from_temporal("1752444000000"), 1752444000000)  # ms
        self.assertEqual(temporal_ms_from_temporal("1752444000"), 1752444000000)  # s
        self.assertEqual(temporal_ms_from_temporal("1752444000000999"), 1752444000000)  # µs floor
        self.assertEqual(
            temporal_ms_from_temporal("1752444000000999999999999"), 1752444000000
        )  # fs floor
        self.assertIsNone(temporal_ms_from_temporal("not-a-time"))
        self.assertIsNone(temporal_ms_from_temporal("-5"))

    def test_length_prefix_kills_the_newline_collision_even_without_validation(self):
        """The v1 collision pair, serialized with raw length-prefixed lines
        (validation bypassed), must produce DIFFERENT bytes and hashes."""

        def line(key: str, value: str) -> str:
            return f"{key}:{len(value.encode('utf-8'))}:{value}"

        def v2_bytes(temporal: str, assignment: str) -> str:
            return "\n".join(
                [
                    "stampv:2",
                    line("datumId", "gobbo:v1"),
                    line("pathOct", ""),
                    line("pathInt", "0"),
                    line("depth", "0"),
                    line("temporal", temporal),
                    line("assignment", assignment),
                    line("metric", "m"),
                    line("point", "1"),
                    line("pointValue", ""),
                    line("lat", ""),
                    line("lon", ""),
                    line("alt", ""),
                    line("source", "s"),
                    line("createdAt", "1"),
                ]
            )

        a = v2_bytes("1000", "X\nassignment:Y")
        b = v2_bytes("1000\nassignment:X", "Y")
        self.assertNotEqual(a, b)
        self.assertNotEqual(compute_stamp_id(a), compute_stamp_id(b))

        # And the conformant path raises before hashing anything.
        with self.assertRaises(StampCanonicalV2Error):
            to_canonical_string_v2(
                CanonicalStampInputV2(
                    path_int="0",
                    depth=0,
                    temporal_ms=1000,
                    assignment="X\nassignment:Y",
                    metric="m",
                    point="1",
                    source="s",
                    created_at_ms=1,
                )
            )


if __name__ == "__main__":
    unittest.main()
