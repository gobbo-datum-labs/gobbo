# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.
"""The exactitude line against the shared pack (spec/STAMP_LINE_3.md)."""
import json
import os
import struct

import pytest

from gobbo.core import line3 as L

PACK = json.load(open(os.path.join(os.path.dirname(__file__), "..", "conformance", "stamp-line-3-vectors.json"),
                      encoding="utf-8"))


def num(h):
    return None if h is None else struct.unpack(">d", bytes.fromhex(h))[0]


def test_containment():
    assert len(PACK["containment"]) > 1000
    for c in PACK["containment"]:
        args = (num(c["lat"]), num(c["lon"]), num(c["alt"]), num(c["error"]))
        if c.get("refused"):
            with pytest.raises(L.Line3Error):
                L.voxel_for_error(*args)
        else:
            assert L.voxel_for_error(*args) == (int(c["pathInt"]), c["depth"]), c


def test_time():
    for c in PACK["time"]:
        if c.get("refused"):
            with pytest.raises(L.Line3Error):
                L.time_ms_from_text(c["text"])
        else:
            assert L.time_ms_from_text(c["text"]) == int(c["ms"])


def stamp_of(i):
    return L.Stamp3(
        path_int=int(i["pathInt"]), depth=i["depth"], temporal_ms=int(i["temporalMs"]),
        assignment=i["assignment"], metric=i["metric"], point=i["point"], source=i["source"],
        created_at_ms=int(i["createdAtMs"]), fact_kind=i["factKind"], position_error=num(i["positionError"]),
        point_value=i["pointValue"], lat=num(i["lat"]), lon=num(i["lon"]), alt=num(i["alt"]),
        lat_text=i["latText"], lon_text=i["lonText"], alt_text=i["altText"], point_error=num(i["pointError"]))


def test_stamps():
    for c in PACK["stamps"]:
        s = stamp_of(c["input"])
        if c.get("refused"):
            with pytest.raises(L.Line3Error):
                L.stamp_id_3(s)
        else:
            assert L.canonical_string_3(s) == c["canonical"]
            assert L.stamp_id_3(s) == c["stampId"]
            assert L.fact_canonical_string(s) == c["factCanonical"]
            assert L.fact_id(s) == c["factId"]
            assert L.vector_sha256(L.vector_3(s)) == c["vectorSha256"]


def test_addresses():
    for c in PACK["addresses"]["valid"]:
        assert L.format_address(int(c["pathInt"]), c["depth"]) == c["text"]
        assert L.parse_address(c["text"]) == (int(c["pathInt"]), c["depth"])
    for text in PACK["addresses"]["invalid"]:
        with pytest.raises(L.Line3Error):
            L.parse_address(text)


def test_contains():
    for c in PACK["contains"]:
        assert L.voxel_contains(int(c["pathA"]), c["depthA"], int(c["pathB"]), c["depthB"]) is c["contains"]


def test_same_fact_two_producers_share_the_fact_id_only():
    a = L.Stamp3(5, 3, 1797640000000, "callsign:GDL1", "ground_speed_kt", "100", "adsb", 1, "raw_measurement", 5.0)
    b = L.Stamp3(5, 3, 1797640000000, "callsign:GDL1", "ground_speed_kt", "100", "other", 999, "raw_measurement", 5.0)
    assert L.fact_id(a) == L.fact_id(b)
    assert L.stamp_id_3(a) != L.stamp_id_3(b)


def test_factor_one_is_never_shallower_than_the_frozen_factor():
    from gobbo.core.gobbo_exact import choose_depth_for_precision_pm
    for c in PACK["containment"]:
        if c.get("refused") or c["error"] is None:
            continue
        e = num(c["error"])
        if e < 0.001:
            continue  # the frozen line raises a smaller error to 1 mm
        g = L.grid_pm(num(c["lat"]), num(c["lon"]), num(c["alt"]))
        assert c["depth"] >= choose_depth_for_precision_pm(*g, e)


def test_make_record_invents_nothing():
    stated = L.make_record(45.0, 135.0, 100.0, time_ms=1797640000000, assignment="a", metric="speed_kt", point=100,
                           source="s", created_at_ms=1797640000001, fact_kind="raw_measurement", position_error=5.0)
    silent = L.make_record(45.0, 135.0, 100.0, time_ms=1797640000000, assignment="a", metric="speed_kt", point=100,
                           source="s", created_at_ms=1797640000001, fact_kind="raw_measurement")
    assert stated.stamp.depth < 60 and silent.stamp.depth == 60
    assert silent.to_dict()["positionError"] == "not stated" and stated.to_dict()["positionError"] == 5.0
    assert L.voxel_contains(stated.stamp.path_int, stated.stamp.depth, silent.stamp.path_int, 60)
    assert L.parse_address(stated.address) == (stated.stamp.path_int, stated.stamp.depth)
    assert stated.stamp.point == "100" and stated.stamp_id != silent.stamp_id
    for bad in (0.0, -1.0, float("nan"), float("inf")):
        with pytest.raises(L.Line3Error):
            L.make_record(45.0, 135.0, 100.0, time_ms=1, assignment="a", metric="m", point=1, source="s",
                          created_at_ms=1, fact_kind="raw_measurement", position_error=bad)
