# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""The STAMP vector (spec/STAMP_VECTOR.md) against the shared conformance pack."""

import json
import struct
from pathlib import Path

import pytest

from gobbo import (
    STAMP_VECTOR_LENGTH,
    STAMP_VECTOR_VERSION,
    StampVectorError,
    build_stamp_vector,
    compare_stamp_vectors,
    create_estamp,
    create_stamp,
    stamp_vector,
)

PACK = json.loads(
    (Path(__file__).resolve().parent.parent / "conformance" / "stamp-vector-vectors.json").read_text(
        encoding="utf-8"
    )
)
KEYS = {
    "pathInt": "path_int",
    "createdAt": "created_at_ms",
    "pointValue": "point_value",
    "pointUnit": "point_unit",
    "pointError": "point_error",
    "positionErrorM": "position_error_m",
    "factKind": "fact_kind",
}


def _vector(record):
    return build_stamp_vector(**{KEYS.get(k, k): v for k, v in record.items()})


def _bits(vector):
    return struct.pack(f">{len(vector)}d", *vector)


def test_pack_header():
    assert PACK["version"] == STAMP_VECTOR_VERSION == "stampvec:1"
    assert PACK["length"] == STAMP_VECTOR_LENGTH == 512
    assert len(PACK["cases"]) >= 40


@pytest.mark.parametrize("case", PACK["cases"], ids=lambda c: c["name"])
def test_case_is_identical_bit_for_bit(case):
    got = _vector(case["input"])
    assert len(got) == STAMP_VECTOR_LENGTH
    assert _bits(got) == _bits([float(x) for x in case["vector"]])


@pytest.mark.parametrize("pair", PACK["nfcPairs"], ids=lambda c: c["name"])
def test_nfc_and_nfd_give_one_vector(pair):
    expected = _bits([float(x) for x in pair["vector"]])
    assert _bits(_vector(pair["inputNfc"])) == expected
    assert _bits(_vector(pair["inputNfd"])) == expected


@pytest.mark.parametrize("case", PACK["rejected"], ids=lambda c: c["name"])
def test_rejected(case):
    with pytest.raises(StampVectorError):
        _vector(case["input"])


def _stamp(**changes):
    fields = dict(
        lat=29.98, lon=-95.34, alt=30, depth=22, temporal=1752444000000,
        assignment="callsign:GDL1", metric="ground_speed", point=452, point_unit="kt",
        point_error=3, source="adsb.lol", created_at=1752444000123,
    )
    fields.update(changes)
    return create_stamp(**fields)


def test_two_developers_get_the_same_vector():
    a, b = _stamp(), _stamp()
    assert a.vector == b.vector == stamp_vector(a)
    assert compare_stamp_vectors(a.vector, b.vector)["identical"] is True


@pytest.mark.parametrize(
    "change",
    [
        {"lat": 29.99}, {"temporal": 1752444000001}, {"assignment": "callsign:GDL2"},
        {"metric": "air_speed"}, {"point": 453}, {"point_unit": "m/s"}, {"point_error": 4},
        {"source": "other"}, {"created_at": 1752444000124}, {"fact_kind": "correction"},
        {"alt": 31}, {"depth": 23}, {"point_value": "452.00"},
    ],
    ids=lambda c: next(iter(c)),
)
def test_every_part_of_the_stamp_changes_the_vector(change):
    assert _stamp().vector != _stamp(**change).vector


def test_position_error_is_in_the_vector():
    a = _stamp(depth=None, precision_m=50)
    assert a.vector[14:16] == [1.0, 50.0]


def test_estamp_has_its_own_place():
    e = create_estamp(
        lat=29.98, lon=-95.34, alt=30, depth=22, valid_at=1797562800000, issued_at=1797559200000,
        assignment="callsign:GDL1", metric="ground_speed", point=450, point_unit="kt", source="gdl.forecast",
    )
    assert e.vector[22:27] == [0.0, 0.0, 1.0, 0.0, 0.0]
    assert e.vector[9] == 1797559200000.0


def test_compare_reads_distance_time_and_likeness():
    a = _stamp()
    b = _stamp(lat=29.99, alt=3000, temporal=1752444060000, assignment="callsign:GDL2", point=455)
    got = compare_stamp_vectors(a.vector, b.vector)
    assert got["identical"] is False
    assert 3000 < got["distance_m"] < 3300
    assert got["delta_t_s"] == 60.0
    assert got["delta_point"] == 3.0
    assert got["metric_similarity"] == pytest.approx(1.0)
    assert 0.0 < got["assignment_similarity"] < 1.0
    assert got["unit_similarity"] == pytest.approx(1.0)
