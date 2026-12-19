# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.
"""The size line against the shared pack (spec/STAMP_LINE_4.md)."""
import json
import os
import struct

import pytest

from gobbo.core import line3
from gobbo.core import line4 as L

PACK = json.load(open(os.path.join(os.path.dirname(__file__), "..", "conformance", "stamp-line-4-vectors.json"),
                      encoding="utf-8"))


def num(h):
    return None if h is None else struct.unpack(">d", bytes.fromhex(h))[0]


def bits(x):
    return None if x is None else struct.pack(">d", x).hex()


def test_version_lines():
    assert (L.STAMP_LINE_4, L.FACT_LINE_2, L.VECTOR_LINE_2) == (PACK["versionLine"], PACK["factLine"], PACK["vectorLine"])


def test_decimal():
    assert len(PACK["decimal"]) > 500
    for c in PACK["decimal"]:
        if c.get("refused"):
            with pytest.raises(L.Line4Error):
                L.decimal_fx(c["text"])
        else:
            fx = L.decimal_fx(c["text"])
            assert (str(fx), bits(L.float64_from_fx(fx))) == (c["fx"], c["float"]), c


def test_size():
    for c in PACK["size"]:
        assert L.size_depth(int(c["rPm"])) == c["depth"], c


def test_voxel_from_numbers():
    for c in PACK["voxelNumbers"]:
        args = (num(c["lat"]), num(c["lon"]), num(c["alt"]), num(c["error"]))
        if c.get("refused"):
            with pytest.raises(L.Line4Error):
                L.voxel_for_error(*args)
        else:
            assert L.voxel_for_error(*args) == (int(c["pathInt"]), c["depth"]), c


def test_voxel_from_letters():
    for c in PACK["voxelText"]:
        args = (c["lat"], c["lon"], c["alt"], c["error"])
        if c.get("refused"):
            with pytest.raises(L.Line4Error):
                L.voxel_for_text(*args)
        else:
            assert L.voxel_for_text(*args) == (int(c["pathInt"]), c["depth"]), c


def test_time():
    for c in PACK["time"]:
        if c.get("refused"):
            with pytest.raises(L.Line4Error):
                L.time_cell(c["text"])
        else:
            t = L.time_cell(c["text"])
            assert (t.text, t.level, str(t.start_fs), str(t.end_fs)) == (c["canonical"], c["level"], c["startFs"], c["endFs"])
    for c in PACK["unix"]:
        if c.get("refused"):
            with pytest.raises(L.Line4Error):
                L.time_cell_from_unix(int(c["count"]), c["unit"])
        else:
            assert L.time_cell_from_unix(int(c["count"]), c["unit"]).text == c["text"], c
    for c in PACK["timeContains"]:
        assert L.time_contains(c["a"], c["b"]) is c["contains"], c


def stamp_of(i):
    return L.Stamp4(
        path_int=int(i["pathInt"]), depth=i["depth"], temporal=i["temporal"], assignment=i["assignment"],
        metric=i["metric"], point=i["point"], source=i["source"], created_at_ms=int(i["createdAtMs"]),
        fact_kind=i["factKind"], position_error=num(i["positionError"]), point_value=i["pointValue"],
        lat=num(i["lat"]), lon=num(i["lon"]), alt=num(i["alt"]), lat_text=i["latText"], lon_text=i["lonText"],
        alt_text=i["altText"], point_error=num(i["pointError"]))


def test_stamps():
    for c in PACK["stamps"]:
        s = stamp_of(c["input"])
        if c.get("refused"):
            with pytest.raises(L.Line4Error):
                L.stamp_id(s)
            with pytest.raises(L.Line4Error):
                L.vector(s)
        else:
            assert L.canonical_string(s) == c["canonical"]
            assert L.stamp_id(s) == c["stampId"]
            assert L.fact_canonical_string(s) == c["factCanonical"]
            assert L.fact_id(s) == c["factId"]
            assert L.vector_sha256(L.vector(s)) == c["vectorSha256"]


def record_of(i):
    return L.make_record(
        time=i["time"], assignment=i["assignment"], metric=i["metric"], point=i["point"], source=i["source"],
        created_at_ms=int(i["createdAtMs"]), fact_kind=i["factKind"], lat=num(i["lat"]), lon=num(i["lon"]),
        alt=num(i["alt"]), lat_text=i["latText"], lon_text=i["lonText"], alt_text=i["altText"],
        position_error=num(i["positionError"]), position_error_text=i["positionErrorText"],
        point_error=num(i["pointError"]), point_value=i["pointValue"])


def test_records():
    for c in PACK["records"]:
        if c.get("refused"):
            with pytest.raises(L.Line4Error):
                record_of(c["input"])
            continue
        r, want = record_of(c["input"]), c["record"]
        s = r.stamp
        got = {"pathInt": str(s.path_int), "depth": s.depth, "temporal": s.temporal, "lat": bits(s.lat),
               "lon": bits(s.lon), "alt": bits(s.alt), "positionError": bits(s.position_error), "stampId": r.stamp_id,
               "factId": r.fact_id, "address": r.address, "vectorSha256": L.vector_sha256(L.vector(s))}
        assert got == want, c


def test_compare():
    for c in PACK["compare"]:
        got = L.compare_voxels(int(c["pathA"]), c["depthA"], int(c["pathB"]), c["depthB"])
        assert (got.relation, str(got.centre_pm), str(got.edge_a_pm), str(got.edge_b_pm)) == (
            c["relation"], c["centrePm"], c["edgeAPm"], c["edgeBPm"]), c


def test_tables():
    for c in PACK["tables"]:
        kw = dict(lat=c["lat"], lon=c["lon"], time=c["time"], assignment=c["assignment"], height=c["height"],
                  error=c["error"], metrics=c["metrics"], source=c["source"], created_at_ms=int(c["createdAtMs"]),
                  fact_kind=c["factKind"])
        if c.get("refused"):
            with pytest.raises(L.Line4Error):
                L.records_from_table(c["header"], c["rows"], **kw)
            continue
        t = L.records_from_table(c["header"], c["rows"], **kw)
        assert [r.stamp_id for r in t.records] == c["stampIds"]
        assert [r.fact_id for r in t.records] == c["factIds"]
        assert [r.address for r in t.records] == c["addresses"]
        assert [i for i, _ in t.refused] == c["refusedRows"]


# ---- the rules of the line, said directly ----

BASE = dict(time="2026-12-19", assignment="guam-1", metric="code", source="sheet.csv", created_at_ms=1797638400000,
            fact_kind="label", lat_text="13.4443", lon_text="144.7937")


def test_letters_are_kept_as_written():
    ids = {L.make_record(**BASE, point=p).stamp_id for p in ("007", "7", "07", "7.0", "+7", " 7", "7e0")}
    facts = {L.make_record(**BASE, point=p).fact_id for p in ("007", "7", "07", "7.0", "+7", " 7", "7e0")}
    assert len(ids) == 7 and len(facts) == 7
    assert L.make_record(**BASE, point="007").stamp.point == "007"
    # a whole number is written as its digits, never through a float
    assert L.make_record(**BASE, point=9007199254740993).stamp.point == "9007199254740993"
    # nothing is normalised: one letter and letter plus mark are different letters
    assert L.make_record(**BASE, point="caf\u00e9").fact_id != L.make_record(**BASE, point="cafe\u0301").fact_id


def test_text_that_is_not_well_formed_is_refused():
    with pytest.raises(L.Line4Error):
        L.make_record(**BASE, point="\ud800")
    with pytest.raises(L.Line4Error):
        L.make_record(**BASE, point="a\x00b")


def test_same_error_same_size_everywhere():
    depths = {L.voxel_for_error(lat, lon, 0.0, 5.0)[1] for lat in (0.0, 13.4443, 45.0, 90.0, -90.0)
              for lon in (0.0, 10.0, 90.0, 180.0, -180.0)}
    assert depths == {26}
    assert L.voxel_for_error(13.4443, 144.7937, 85.0, None)[1] == 60


def test_two_phones_on_the_equator_are_apart():
    a = L.voxel_for_error(0.0, 10.0, 0.0, 5.0)
    b = L.voxel_for_error(0.0, 20.0, 0.0, 5.0)
    c = L.compare_voxels(*a, *b)
    assert c.relation == L.APART and abs(c.centre_pm - 1_111_782_500_000_000_000) < 20 * 10**12
    assert c.edge_a_pm == c.edge_b_pm == 10**21 >> 26
    same = L.compare_voxels(*a, *a)
    assert (same.relation, same.centre_pm) == (L.SAME, 0)


def test_the_stated_position_is_inside_its_voxel():
    for lat, lon in ((0.0, 0.0), (13.4443, 144.7937), (-45.0, -90.0), (89.9, 179.9)):
        g = L.grid_pm(lat, lon, 12.0)
        path, depth = L.voxel_for_error(lat, lon, 12.0, 5.0)
        assert line3.path_int_at(*g, depth) == path


def test_height_not_stated_is_the_ellipsoid_point():
    with_zero = L.make_record(**BASE, point="x", alt_text="0")
    without = L.make_record(**BASE, point="x")
    assert without.address == with_zero.address
    assert without.stamp.alt is None and "alt" not in without.to_dict()
    assert without.stamp_id != with_zero.stamp_id


def test_a_year_is_the_whole_year():
    y, d = L.time_cell("2026"), L.time_cell("2026-12-19")
    assert (y.level, d.level) == (1, 3)
    assert L.time_contains("2026", "2026-12-19") and not L.time_contains("2026-12-19", "2026")
    assert y.end_fs - y.start_fs == 365 * 86400 * 10**15


def test_the_earlier_lines_are_unchanged():
    s = line3.Stamp3(path_int=0, depth=0, temporal_ms=0, assignment="a", metric="m", point="cafe\u0301", source="s",
                     created_at_ms=0, fact_kind="label")
    t = line3.Stamp3(path_int=0, depth=0, temporal_ms=0, assignment="a", metric="m", point="caf\u00e9", source="s",
                     created_at_ms=0, fact_kind="label")
    assert line3.stamp_id_3(s) == line3.stamp_id_3(t)
    assert line3.vector_3(s) == line3.vector_3(t)
