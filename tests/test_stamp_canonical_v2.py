"""Cross-platform conformance for STAMP canonical serialization v2.

Asserts the Python port reproduces the shared fixture generated from the
reference TypeScript implementation
(scripts/generate-stamp-canonical-v2-vectors.ts): canonical bytes + SHA-256
stamp_id, NFC/NFD equivalence, control-character rejection, and the frozen
ECMAScript number-formatting vectors.

Skipped outside the monorepo (the fixture lives at
lib/__tests__/fixtures/stamp-canonical-v2-vectors.json).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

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

_REPO_ROOT = Path(__file__).resolve().parents[4]
_FIXTURE = _REPO_ROOT / "lib" / "__tests__" / "fixtures" / "stamp-canonical-v2-vectors.json"

pytestmark = pytest.mark.skipif(not _FIXTURE.exists(), reason="monorepo v2 fixture not available")


@pytest.fixture(scope="module")
def fixture():
    data = json.loads(_FIXTURE.read_text(encoding="utf-8"))
    assert data["versionLine"] == CANONICAL_V2_VERSION_LINE == "stampv:2"
    return data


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


def test_canonical_bytes_and_stamp_id_match_reference(fixture):
    assert fixture["cases"], "fixture has no cases"
    for case in fixture["cases"]:
        inp = _input_from(case["input"])
        assert to_canonical_string_v2(inp) == case["canonical"], case["name"]
        assert compute_stamp_id_v2(inp) == case["stampId"], case["name"]


def test_nfc_and_nfd_inputs_hash_identically(fixture):
    assert fixture["nfcPairs"], "fixture has no NFC pairs"
    for pair in fixture["nfcPairs"]:
        nfc = _input_from(pair["inputNfc"])
        nfd = _input_from(pair["inputNfd"])
        # The fixture really carries two different code point sequences.
        assert pair["inputNfc"]["assignment"] != pair["inputNfd"]["assignment"]
        assert to_canonical_string_v2(nfc) == pair["canonical"], pair["name"]
        assert to_canonical_string_v2(nfd) == pair["canonical"], pair["name"]
        assert compute_stamp_id_v2(nfd) == pair["stampId"], pair["name"]


def test_control_character_inputs_are_rejected(fixture):
    assert fixture["rejected"], "fixture has no rejected cases"
    for case in fixture["rejected"]:
        with pytest.raises(StampCanonicalV2Error):
            to_canonical_string_v2(_input_from(case["input"]))


def test_js_number_string_matches_every_frozen_vector(fixture):
    assert len(fixture["jsNumberString"]) >= 10
    for vec in fixture["jsNumberString"]:
        assert js_number_string(float(vec["valueRepr"])) == vec["expected"], vec["valueRepr"]


def test_js_number_string_mission_cases():
    assert js_number_string(100.0) == "100"
    assert js_number_string(0.5) == "0.5"
    assert js_number_string(1e21) == "1e+21"
    assert js_number_string(1.5e-7) == "1.5e-7"
    assert js_number_string(-0.0) == "0"
    # Python-vs-JS rendering divergence cases the port must fix up:
    assert js_number_string(1e16) == "10000000000000000"  # repr gives '1e+16'
    assert js_number_string(0.00001) == "0.00001"  # repr gives '1e-05'
    with pytest.raises(StampCanonicalV2Error):
        js_number_string(float("nan"))
    with pytest.raises(StampCanonicalV2Error):
        js_number_string(float("inf"))


def test_temporal_ms_floors_to_milliseconds():
    assert temporal_ms_from_temporal("1752444000000") == 1752444000000  # ms
    assert temporal_ms_from_temporal("1752444000") == 1752444000000  # s
    assert temporal_ms_from_temporal("1752444000000999") == 1752444000000  # µs floor
    assert temporal_ms_from_temporal("1752444000000999999999999") == 1752444000000  # fs floor
    assert temporal_ms_from_temporal("not-a-time") is None
    assert temporal_ms_from_temporal("-5") is None


def test_length_prefix_kills_the_newline_collision_even_without_validation():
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
    assert a != b
    assert compute_stamp_id(a) != compute_stamp_id(b)

    # And the conformant path raises before hashing anything.
    with pytest.raises(StampCanonicalV2Error):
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
