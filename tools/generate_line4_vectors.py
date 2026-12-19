#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.
"""Generate conformance/stamp-line-4-vectors.json from the Python reference.

Usage: python tools/generate_line4_vectors.py

Every float64 is written as 16 hexadecimal digits of its bits, so no reader
can change a number by parsing it. Whole numbers that may exceed 2^53 are
written as text. The run is deterministic.
"""
import json
import math
import os
import random
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from gobbo.core import line4 as L  # noqa: E402

R = random.Random(4)
NAN = float("nan")
INF = float("inf")


def bits(x):
    return None if x is None else struct.pack(">d", float(x)).hex()


def random_place():
    return math.degrees(math.asin(R.uniform(-1, 1))), R.uniform(-180, 180)


def decimal_text(x, places=None):
    """A float as plain decimal letters (never an exponent form)."""
    if places is None:
        places = R.randint(0, 12)
    return f"{x:.{places}f}"


# ---- decimal text ----

def decimal_case(text):
    case = {"text": text}
    try:
        fx = L.decimal_fx(text)
        case["fx"], case["float"] = str(fx), bits(L.float64_from_fx(fx))
    except L.Line4Error:
        case["refused"] = True
    return case


def decimals():
    texts = [
        "0", "-0", "+0", "0.0", "7", "007", "7.0", "+7", "7e0", " 7", "7 ", "  7  ", "1e5", "1E5", "1e+5", "1e-5",
        ".5", "5.", "-.5", "+.5", "0.1", "0.2", "0.3", "13.4443", "144.7937", "-33.8688", "1e22", "1e23",
        "9007199254740992", "9007199254740993", "9007199254740994", "9007199254740995", "18014398509481985",
        "0.30000000000000004", "1.7976931348623157e99", "123456789012345678901234567890.123456789012345678901234567890",
        "0.000000000000000000000000000001", "0.0000000000000000000000000000005", "-0.0000000000000000000000000000005",
        "0.00000000000000000000000000000049", "0.0000000000000000000000000000015", "1e-30", "1e-31", "5e-31",
        "4.9e-31", "1e-99", "9e99", "1e99", "0e99", "0e-99", "1e0000000000000000005", "2.5", "3.5", "0.5",
        "2.50000000000000000000000000000000000000000000000000000000000001", "1" * 64, "0." + "3" * 62,
        "4.35", "4.349999999999999645", "1.00000000000000011102230246251565404236316680908203125",
        "1.00000000000000011102230246251565404236316680908203124", "5e-324",
        # refused
        "", " ", "   ", ".", "+", "-", "e5", "1e", "1e+", "5e", "--5", "+-5", "1..2", "1.2.3", "1,5", "1 000", "1_000",
        "1'000", "0x10", "1e100", "1e-100", "NaN", "nan", "Infinity", "inf", "-inf", "12\t", "\t12", "12\n", "\n12",
        "\ufeff12", "\u0661\u0662\u0663", "\uff11\uff12", "12\u00a0", "\u00a012", "1" * 65, "1e5.0", "1.5e1.5", "13.4443N",
        "N13.4443", "13\u00b026'", "$5", "5%", "5m", "(5)", "1/2", "\u22125", "5-", "5+", "1e 5", "1 e5", "0b1", "1d5", "1f",
    ]
    out = [decimal_case(t) for t in texts]
    for _ in range(400):
        whole = "".join(R.choice("0123456789") for _ in range(R.randint(0, 20)))
        frac = "".join(R.choice("0123456789") for _ in range(R.randint(0, 36)))
        if not whole and not frac:
            whole = "0"
        text = R.choice(["", "", "-", "+"]) + whole + ("." + frac if frac or R.random() < 0.1 else "")
        if R.random() < 0.3:
            text += R.choice("eE") + R.choice(["", "+", "-"]) + str(R.randint(0, 40))
        out.append(decimal_case(text[:64]))
    # halfway between two float64: the digits of an odd multiple of half an ulp
    for _ in range(60):
        m = R.randrange(1 << 52, 1 << 53)
        e = R.randint(-60, 30)
        num = (2 * m + 1) * (1 << (e + 60)) if e + 60 >= 0 else 0
        # value = (2m+1) * 2^(e-1); written exactly with up to 61 decimals
        scaled = (2 * m + 1) * 10 ** 61 * (1 << max(e - 1, 0)) // (1 << max(1 - e, 0))
        digits = str(scaled).rjust(62, "0")
        text = (digits[:-61] + "." + digits[-61:]).rstrip("0").rstrip(".")
        if len(text) <= 64 and num:
            out.append(decimal_case(text))
    return out


# ---- size ----

def sizes():
    out = []
    seen = set()
    for depth in range(0, 61):
        t = 10 ** 21 // (2 << depth)
        for r in (t - 1, t, t + 1):
            if r >= 1 and r not in seen:
                seen.add(r)
                out.append({"rPm": str(r), "depth": L.size_depth(r)})
    for r in (1, 2, 433, 434, 10 ** 12, 5 * 10 ** 12, 10 ** 20, 5 * 10 ** 20, 5 * 10 ** 20 + 1, 10 ** 21, 10 ** 40):
        if r not in seen:
            out.append({"rPm": str(r), "depth": L.size_depth(r)})
    return out


# ---- Gobbo Voxel from numbers and from letters ----

def numbers_case(lat, lon, alt, err):
    case = {"lat": bits(lat), "lon": bits(lon), "alt": bits(alt), "error": bits(err)}
    try:
        path, depth = L.voxel_for_error(lat, lon, alt, err)
        case["pathInt"], case["depth"] = str(path), depth
    except L.Line4Error:
        case["refused"] = True
    return case


def voxel_numbers():
    out = []
    special_lat = [0.0, -0.0, 90.0, -90.0, 45.0, 1e-9, -1e-9, 89.999999999, 13.4443, 5e-324]
    special_lon = [0.0, -0.0, 90.0, -90.0, 180.0, -180.0, 135.0, 1e-9, -1e-9, 144.7937, 179.999999999]
    errors = [None, 0.001, 0.01, 0.5, 1.0, 5.0, 31.0, 100.0, 1852.0, 1e4, 1e5, 1e6, 1e9, 1e12, 1e-6, 1e-9, 1e-12,
              4.9e-13, 5e-324, 1e300]
    for lat in special_lat:
        for lon in special_lon:
            out.append(numbers_case(lat, lon, R.choice([None, 0.0, 100.0, -50.0, 11000.0]), R.choice(errors)))
    for err in errors:
        out.append(numbers_case(0.0, 10.0, None, err))
        out.append(numbers_case(0.0, 20.0, 0.0, err))
    for _ in range(500):
        lat, lon = random_place()
        err = None if R.random() < 0.15 else 10 ** R.uniform(-6, 6)
        alt = None if R.random() < 0.2 else R.uniform(-500, 500000)
        out.append(numbers_case(lat, lon, alt, err))
    for lat, lon, alt, err in [
        (90.0000001, 0.0, 0.0, 5.0), (-90.5, 0.0, None, 5.0), (0.0, 180.0000001, 0.0, 5.0), (0.0, -181.0, 0.0, None),
        (NAN, 0.0, 0.0, 5.0), (0.0, INF, 0.0, 5.0), (0.0, 0.0, -INF, None), (0.0, 0.0, NAN, 5.0),
        (10.0, 10.0, 0.0, 0.0), (10.0, 10.0, None, -0.0), (10.0, 10.0, 0.0, -1.0), (10.0, 10.0, 0.0, NAN),
        (10.0, 10.0, 0.0, INF), (10.0, 10.0, 6e8, 5.0), (10.0, 10.0, -6e9, None), (10.0, 10.0, 1e300, 5.0),
    ]:
        out.append(numbers_case(lat, lon, alt, err))
    return out


def text_case(lat, lon, alt, err):
    case = {"lat": lat, "lon": lon, "alt": alt, "error": err}
    try:
        path, depth = L.voxel_for_text(lat, lon, alt, err)
        case["pathInt"], case["depth"] = str(path), depth
    except L.Line4Error:
        case["refused"] = True
    return case


def voxel_text():
    out = []
    error_texts = [None, "5", "5.0", "0.5e1", "+5", " 5 ", "0.001", "1e-3", "100", "1852", "1e6", "1e12", "1e99",
                   "0.000000000001", "0.00000000000049", "31"]
    for lat in ["0", "-0", "90", "-90", "45", "13.4443", "+13.4443", "1.34443e1", " 13.4443 ", "013.4443",
                "13.44430", "0.000000001", "-0.000000001", "89.999999999999999999999999999999",
                "13.444300000000000000000000000000000001"]:
        for lon in ["0", "180", "-180", "144.7937", "1.447937E2", "-90", "135", "179.999999999999999999999999999999"]:
            out.append(text_case(lat, lon, R.choice([None, "0", "85", "85.0", "-50", "11000", "1.1e4"]),
                                 R.choice(error_texts)))
    for err in error_texts:
        out.append(text_case("0", "10", None, err))
        out.append(text_case("0", "20", "0", err))
    for _ in range(400):
        lat, lon = random_place()
        err = None if R.random() < 0.15 else decimal_text(10 ** R.uniform(-4, 5), R.randint(0, 6))
        if err is not None and float(err) == 0:
            err = "0.001"
        alt = None if R.random() < 0.2 else decimal_text(R.uniform(-500, 500000), R.randint(0, 4))
        out.append(text_case(decimal_text(lat, R.randint(0, 34)), decimal_text(lon, R.randint(0, 34)), alt, err))
    for lat, lon, alt, err in [
        ("90.0000001", "0", "0", "5"), ("-90.000000000000000000000000000001", "0", None, "5"),
        ("0", "180.0000001", "0", "5"), ("0", "-181", "0", None), ("13,4443", "144.7937", None, None),
        ("13.4443N", "144.7937", None, None), ("", "144.7937", None, None), ("13.4443", "", None, None),
        ("NaN", "0", None, None), ("13.4443", "144.7937", "", None), ("13.4443", "144.7937", "85m", None),
        ("13.4443", "144.7937", "85", ""), ("13.4443", "144.7937", "85", "0"), ("13.4443", "144.7937", "85", "-5"),
        ("13.4443", "144.7937", "85", "1e-99"), ("13.4443", "144.7937", "85", "0.0"),
        ("13.4443", "144.7937", "6e8", "5"), ("13.4443", "144.7937", "-6e9", None), ("13.4443", "144.7937", "9e99", "5"),
        ("\u0661\u0663", "144.7937", None, None), ("13.4443", "144.7937", "85", "five"),
    ]:
        out.append(text_case(lat, lon, alt, err))
    return out


# ---- time ----

def time_case(text):
    case = {"text": text}
    try:
        c = L.time_cell(text)
        case.update(canonical=c.text, level=c.level, startFs=str(c.start_fs), endFs=str(c.end_fs))
    except L.Line4Error:
        case["refused"] = True
    return case


def random_time_text(level=None):
    y, mo = R.randint(0, 9999), R.randint(1, 12)
    d = R.randint(1, L._days_in_month(y, mo))
    parts = ["%04d" % y, "-%02d" % mo, "-%02d" % d, "T%02d" % R.randint(0, 23), ":%02d" % R.randint(0, 59),
             ":%02d" % R.randint(0, 59)]
    level = level or R.randint(1, 21)
    text = "".join(parts[:min(level, 6)])
    if level > 6:
        text += "." + "".join(R.choice("0123456789") for _ in range(level - 6))
    return text


def times():
    texts = [
        "2026", "2026-12", "2026-12-19", "2026-12-19T07", "2026-12-19T07:52", "2026-12-19T07:52:11",
        "2026-12-19T07:52:11.1", "2026-12-19T07:52:11.123", "2026-12-19T07:52:11.123456789012345",
        "2026-12-19 07", "2026-12-19 07:52", "2026-12-19 07:52:11", "2026-12-19T07Z", "2026-12-19T07:52Z",
        "2026-12-19T07:52:11Z", "2026-12-19T07:52:11.5Z", "2026-12-19 07:52:11.000Z", "0000", "0000-01-01T00:00:00",
        "0000-02-29", "9999", "9999-12", "9999-12-31T23:59:59.999999999999999", "1970", "1970-01-01T00:00:00",
        "1969-12-31T23:59:59", "1969-12-31T23:59:59.999", "1900-02-28", "2000-02-29", "2024-02-29", "2100-02-28",
        "2026-12-19T00", "2026-12-19T23:59", "2026-12-19T10:00", "2026-12-19T10:00:00", "2026-12-19T10:00:00.000",
        "0001-01-01", "1582-10-10", "2026-01", "2026-12-31",
        # refused
        "", " ", "2026 ", " 2026", "26", "202", "20261", "2026-1", "2026-1-1", "2026-00", "2026-13", "2026-12-00",
        "2026-12-32", "2026-02-29", "2023-02-29", "1900-02-29", "2100-02-29", "2026-04-31", "2026-12-19T", "2026-12-19T7",
        "2026-12-19T24", "2026-12-19T07:60", "2026-12-19T07:52:60", "2026-12-19T07:52:11.", "2026-12-19T07:52:11.1234567890123456",
        "2026-12-19Z", "2026-12Z", "2026Z", "2026-12-19T07:52:11+10:00", "2026-12-19T07:52:11-00:00", "2026-12-19T07:52:11 Z",
        "2026-12-19t07:52", "2026-12-19  07:52", "2026-12-19T07:52:11z", "20261219", "2026-12-19T0752", "2026/12/19",
        "12/19/2026", "19.12.2026", "2026-W51", "2026-353", "1797640000", "1797640000000", "+2026", "-2026", "02026",
        "10000", "2026-12-19\n", "\n2026", "2026-12-19T07:52:11,5", "\u0662\u0660\u0662\u0666", "\uff12\uff10\uff12\uff16",
        "2026-12-19T07:52:11.5 ", "2026-12-19T07.5", "2026-12-19T07:52.5", "today", "now",
    ]
    out = [time_case(t) for t in texts]
    for level in range(1, 22):
        for _ in range(8):
            out.append(time_case(random_time_text(level)))
    return out


def unix_case(count, unit):
    case = {"count": str(count), "unit": unit}
    try:
        case["text"] = L.time_cell_from_unix(count, unit).text
    except L.Line4Error:
        case["refused"] = True
    return case


def unix():
    out = []
    for count, unit in [
        (0, "s"), (0, "ms"), (0, "us"), (0, "ns"), (0, "fs"), (1797640000, "s"), (1797640000000, "ms"),
        (1797640000000123, "us"), (1797640000000123456, "ns"), (1797640000000123456789012, "fs"), (-1, "s"),
        (-1, "ms"), (-1, "fs"), (-62167219200, "s"), (-62167219201, "s"), (253402300799, "s"), (253402300800, "s"),
        (253402300799999, "ms"), (253402300800000, "ms"), (-62167219200000, "ms"), (-62167219200001, "ms"),
        (951782400, "s"), (951868800, "s"), (-86400, "s"), (-86401, "s"), (59, "s"), (60, "s"), (3599999, "ms"),
        (1797640000, ""), (1797640000, "sec"), (1797640000, "S"), (1797640000, "m"), (1797640000, "min"),
        (1797640000, "ps"), (1797640000, " s"),
    ]:
        out.append(unix_case(count, unit))
    for _ in range(120):
        unit = R.choice(["s", "ms", "us", "ns", "fs"])
        scale = 10 ** {"s": 0, "ms": 3, "us": 6, "ns": 9, "fs": 15}[unit]
        out.append(unix_case(R.randrange(-62167219200 * scale, 253402300800 * scale), unit))
    return out


def time_contains():
    out = []
    pairs = [("2026", "2026-12"), ("2026", "2026"), ("2026-12", "2026"), ("2026-12-19", "2026-12-19T23:59:59.999"),
             ("2026-12-19", "2026-12-20T00"), ("2026-12-19T10:00", "2026-12-19T10:00:00"),
             ("2026-12-19T10:00:00", "2026-12-19T10:00"), ("2026", "2027-01-01"), ("2026-02", "2026-02-28T23:59"),
             ("2026-02", "2026-03-01"), ("0000", "0000-12-31T23:59:59.999999999999999"), ("2026-12-19 10", "2026-12-19T10:30Z")]
    for a, b in pairs:
        out.append({"a": a, "b": b, "contains": L.time_contains(a, b)})
    for _ in range(100):
        b = random_time_text()
        if R.random() < 0.6:
            cb = L.time_cell(b)
            a = cb.text[:R.choice([n for n in (4, 7, 10, 13, 16, 19, len(cb.text)) if n <= len(cb.text)])]
        else:
            a = random_time_text()
        out.append({"a": a, "b": b, "contains": L.time_contains(a, b)})
    return out


# ---- records by members: stampv:4, factv:2, stampvec:2 ----

TEXTS = ["station:guam-1", "callsign:GDL1", "United 77", "CEO", "employee name", "air_temperature_celsius",
         "ground_speed_kt", "Metric1", "Temp ", " padded ", "caf\u00e9", "cafe\u0301", "\u5317\u4eac", "\U00016d67\U00016d67",
         "a\u200bb", "\ufeffx", "x", "0", "007", "7", "7.0", "+7", " 7", "1e5", "20.0", "-12.5", "Adam", "100000",
         "9007199254740993", "true", "", "N/A", "\u00e5", "a\u030a", "\u212b", "\U0001f600"]
KINDS = ["raw_measurement", "derived_measurement", "estimate", "label", "correction"]


def stamp_input(s):
    return {
        "pathInt": str(s.path_int), "depth": s.depth, "temporal": s.temporal, "assignment": s.assignment,
        "metric": s.metric, "point": s.point, "pointValue": s.point_value, "lat": bits(s.lat), "lon": bits(s.lon),
        "alt": bits(s.alt), "latText": s.lat_text, "lonText": s.lon_text, "altText": s.alt_text,
        "positionError": bits(s.position_error), "pointError": bits(s.point_error), "factKind": s.fact_kind,
        "source": s.source, "createdAtMs": str(s.created_at_ms),
    }


def stamp_case(s):
    case = {"input": stamp_input(s)}
    try:
        case.update(canonical=L.canonical_string(s), stampId=L.stamp_id(s), factCanonical=L.fact_canonical_string(s),
                    factId=L.fact_id(s), vectorSha256=L.vector_sha256(L.vector(s)))
    except L.Line4Error:
        case["refused"] = True
    return case


def nonempty():
    return R.choice([t for t in TEXTS if t])


def stamps():
    out = []
    for _ in range(300):
        depth = R.randint(0, 60)
        lat, lon = random_place()
        with_pos = R.random() < 0.7
        letters = with_pos and R.random() < 0.5
        out.append(stamp_case(L.Stamp4(
            path_int=R.randrange(0, 8 ** depth) if depth else 0, depth=depth, temporal=random_time_text(),
            assignment=nonempty(), metric=nonempty(), point=R.choice(TEXTS), source=nonempty(),
            created_at_ms=R.randint(0, L.MAX_TIME_MS), fact_kind=R.choice(KINDS),
            position_error=None if R.random() < 0.3 else 10 ** R.uniform(-6, 6),
            point_value=R.choice([None, None, "overcast", "caf\u00e9", "cafe\u0301"]),
            lat=lat if with_pos else None, lon=lon if with_pos else None,
            alt=R.uniform(-500, 50000) if with_pos and R.random() < 0.7 else None,
            lat_text=decimal_text(lat) if letters else None, lon_text=decimal_text(lon) if letters else None,
            alt_text=R.choice([None, "85", " 85.0"]) if letters else None,
            point_error=R.choice([None, None, 0.0, 0.5, 10 ** R.uniform(-6, 6)]),
        )))
    base = dict(path_int=2108199525433293288803, depth=24, temporal="2026-12-19T07:52:11", assignment="callsign:GDL1",
                metric="ground_speed_kt", point="100", source="gobbo-python-sdk", created_at_ms=1797640000500,
                fact_kind="raw_measurement", position_error=5.0, lat=45.0, lon=135.0, alt=0.0)
    out.append(stamp_case(L.Stamp4(**base)))
    for change in [
        dict(temporal="2026"), dict(temporal="2026-12"), dict(temporal="2026-12-19"), dict(temporal="2026-12-19 07:52:11Z"),
        dict(temporal="2026-12-19T07:52:11.000"), dict(temporal="0000"), dict(temporal="1969-12-31T23:59:59.999999999999999"),
        dict(position_error=None, depth=60, path_int=8 ** 60 - 1), dict(alt=None), dict(point="007"), dict(point="7"),
        dict(point=" 7"), dict(point="+7"), dict(point=""), dict(metric="ground_speed_km_h"),
        dict(source="another producer", created_at_ms=1797640999999), dict(assignment="caf\u00e9"),
        dict(assignment="cafe\u0301"), dict(lat=-194585816994577.125, alt=80849552334773792.0),
    ]:
        out.append(stamp_case(L.Stamp4(**dict(base, **change))))
    for change in [
        dict(depth=61), dict(depth=-1), dict(depth=24, path_int=8 ** 24), dict(path_int=-1), dict(temporal=""),
        dict(temporal="1797640000000"), dict(temporal="2026-12-19T07:52:11+10:00"), dict(temporal="2026-02-30"),
        dict(created_at_ms=-1), dict(created_at_ms=L.MAX_TIME_MS + 1), dict(fact_kind=""), dict(fact_kind="measurement"),
        dict(fact_kind="Raw_measurement"), dict(position_error=0.0), dict(position_error=-5.0), dict(position_error=NAN),
        dict(position_error=INF), dict(point_error=-1.0), dict(point_error=NAN), dict(lat=NAN), dict(lon=INF),
        dict(alt=-INF), dict(assignment="X\nassignment:Y"), dict(metric="a\tb"), dict(point="1\u0000"),
        dict(source="s\u007f"), dict(lat_text="45\r"), dict(point_value="\u001f"),
    ]:
        out.append(stamp_case(L.Stamp4(**dict(base, **change))))
    return out


# ---- making a record from stated input ----

def record_case(**kw):
    inp = {
        "time": kw["time"], "assignment": kw["assignment"], "metric": kw["metric"], "point": kw["point"],
        "source": kw["source"], "createdAtMs": str(kw["created_at_ms"]), "factKind": kw["fact_kind"],
        "lat": bits(kw.get("lat")), "lon": bits(kw.get("lon")), "alt": bits(kw.get("alt")),
        "latText": kw.get("lat_text"), "lonText": kw.get("lon_text"), "altText": kw.get("alt_text"),
        "positionError": bits(kw.get("position_error")), "positionErrorText": kw.get("position_error_text"),
        "pointError": bits(kw.get("point_error")), "pointValue": kw.get("point_value"),
    }
    case = {"input": inp}
    try:
        r = L.make_record(**kw)
        s = r.stamp
        case["record"] = {
            "pathInt": str(s.path_int), "depth": s.depth, "temporal": s.temporal, "lat": bits(s.lat), "lon": bits(s.lon),
            "alt": bits(s.alt), "positionError": bits(s.position_error), "stampId": r.stamp_id, "factId": r.fact_id,
            "address": r.address, "vectorSha256": L.vector_sha256(L.vector(s)),
        }
    except L.Line4Error:
        case["refused"] = True
    return case


def records():
    out = []
    common = dict(time="2026-12-19", assignment="station:guam-1", metric="air_temperature_celsius", point="29.5",
                  source="release-check", created_at_ms=1797653100000, fact_kind="raw_measurement")
    out.append(record_case(**common, lat=13.4443, lon=144.7937, alt=85.0, position_error=5.0))
    out.append(record_case(**common, lat_text="13.4443", lon_text="144.7937", alt_text="85", position_error_text="5"))
    out.append(record_case(**common, lat_text="13.4443", lon_text="144.7937"))
    out.append(record_case(**common, lat=13.4443, lon=144.7937))
    out.append(record_case(**common, lat_text=" 13.44430", lon_text="+144.7937", alt_text="85.0", position_error=5.0))
    out.append(record_case(**common, lat=0.0, lon=10.0, alt=0.0, position_error=5.0))
    out.append(record_case(**common, lat=0.0, lon=20.0, alt=0.0, position_error=5.0))
    out.append(record_case(**common, lat_text="0", lon_text="0", position_error_text="1e12"))
    for _ in range(150):
        lat, lon = random_place()
        kw = dict(time=random_time_text(), assignment=nonempty(), metric=nonempty(), point=R.choice(TEXTS),
                  source=nonempty(), created_at_ms=R.randint(0, L.MAX_TIME_MS), fact_kind=R.choice(KINDS))
        if R.random() < 0.5:
            kw.update(lat=lat, lon=lon)
            if R.random() < 0.7:
                kw["alt"] = R.uniform(-500, 50000)
        else:
            kw.update(lat_text=decimal_text(lat, R.randint(0, 20)), lon_text=decimal_text(lon, R.randint(0, 20)))
            if R.random() < 0.7:
                kw["alt_text"] = decimal_text(R.uniform(-500, 50000), R.randint(0, 5))
        roll = R.random()
        if roll < 0.4:
            kw["position_error"] = 10 ** R.uniform(-5, 6)
        elif roll < 0.8:
            kw["position_error_text"] = R.choice(["5", "5.0", "0.01", "100", "1852", "1e3", "0.5", "31", "12.5"])
        if R.random() < 0.2:
            kw["point_error"] = R.choice([0.0, 0.5, 2.0])
        if R.random() < 0.2:
            kw["point_value"] = R.choice(["overcast", "caf\u00e9"])
        out.append(record_case(**kw))
    for kw in [
        dict(common), dict(common, lat=13.4443), dict(common, lon=144.7937), dict(common, lat_text="13.4443"),
        dict(common, alt=85.0), dict(common, alt_text="85"), dict(common, lat=13.4443, lon=144.7937, lat_text="13.4443"),
        dict(common, lat=13.4443, lon=144.7937, alt_text="85"),
        dict(common, lat=13.4443, lon=144.7937, position_error=5.0, position_error_text="5"),
        dict(common, lat=13.4443, lon=144.7937, position_error=0.0),
        dict(common, lat_text="13.4443", lon_text="144.7937", position_error_text="0"),
        dict(common, lat_text="13.4443", lon_text="144.7937", position_error_text=""),
        dict(common, lat_text="13,4443", lon_text="144.7937"), dict(common, lat_text="95", lon_text="144.7937"),
        dict(common, lat_text="13.4443", lon_text="190"), dict(common, lat=95.0, lon=144.7937),
        dict(common, lat=13.4443, lon=144.7937, time="12/19/2026"), dict(common, lat=13.4443, lon=144.7937, time="1797653000000"),
        dict(common, lat=13.4443, lon=144.7937, fact_kind="measurement"),
        dict(common, lat=13.4443, lon=144.7937, point="a\nb"), dict(common, lat=13.4443, lon=144.7937, metric="a\tb"),
        dict(common, lat=13.4443, lon=144.7937, point_error=-1.0),
        dict(common, lat=13.4443, lon=144.7937, created_at_ms=-1),
    ]:
        out.append(record_case(**kw))
    return out


# ---- comparing ----

def compare_case(pa, da, pb, db):
    c = L.compare_voxels(pa, da, pb, db)
    return {"pathA": str(pa), "depthA": da, "pathB": str(pb), "depthB": db, "relation": c.relation,
            "centrePm": str(c.centre_pm), "edgeAPm": str(c.edge_a_pm), "edgeBPm": str(c.edge_b_pm)}


def compares():
    out = [compare_case(0, 0, 0, 0), compare_case(0, 0, 7, 1), compare_case(7, 1, 0, 0), compare_case(0, 1, 7, 1),
           compare_case(0, 60, 1, 60), compare_case(0, 60, 8 ** 60 - 1, 60), compare_case(0, 0, 8 ** 60 - 1, 60)]
    a = L.voxel_for_error(0.0, 10.0, 0.0, 5.0)
    b = L.voxel_for_error(0.0, 20.0, 0.0, 5.0)
    out.append(compare_case(*a, *b))
    out.append(compare_case(*a, *a))
    for _ in range(300):
        db = R.randint(0, 60)
        pb = R.randrange(0, 8 ** db) if db else 0
        roll = R.random()
        if roll < 0.25:
            da = R.randint(0, db)
            pa = pb >> (3 * (db - da))
        elif roll < 0.5 and db:
            da = db
            pa = pb ^ R.choice([1, 2, 4, 7])
        else:
            da = R.randint(0, 60)
            pa = R.randrange(0, 8 ** da) if da else 0
        if R.random() < 0.5:
            pa, da, pb, db = pb, db, pa, da
        out.append(compare_case(pa, da, pb, db))
    return out


# ---- tables ----

def table_case(header, rows, **kw):
    case = {"header": header, "rows": rows, "lat": kw["lat"], "lon": kw["lon"], "time": kw["time"],
            "assignment": kw["assignment"], "height": kw.get("height"), "error": kw.get("error"),
            "metrics": kw.get("metrics"), "source": kw["source"], "createdAtMs": str(kw["created_at_ms"]),
            "factKind": kw["fact_kind"]}
    try:
        t = L.records_from_table(header, rows, **kw)
        case["stampIds"] = [r.stamp_id for r in t.records]
        case["factIds"] = [r.fact_id for r in t.records]
        case["addresses"] = [r.address for r in t.records]
        case["refusedRows"] = [i for i, _ in t.refused]
    except L.Line4Error:
        case["refused"] = True
    return case


def tables():
    kw = dict(lat="Latitude", lon="Longitude", time="Time", assignment="Assignment", source="sheet.csv",
              created_at_ms=1797638400000, fact_kind="raw_measurement")
    header = ["Latitude", "Longitude", "Elevation", "Time", "Assignment", "Metric1", "Metric2", "Metric3"]
    rows = [
        ["13.4443", "144.7937", "85", "2026-12-19", "guam-1", "007", "20.0", ""],
        ["13.4443", "144.7937", "", "2026", "phone", "1e5", " padded ", "x"],
        ["95", "144.7937", "85", "2026-12-19", "guam-1", "1", "2", "3"],
        ["13.4443", "144.7937", "85", "2026-12-19", "guam-1", "1", "2"],
        ["13.4443", "144.7937", "85", "12/19/2026", "guam-1", "1", "2", "3"],
        ["", "144.7937", "85", "2026-12-19", "guam-1", "1", "2", "3"],
        ["13.4443", "144.7937", "85", "2026-12-19", "", "1", "2", "3"],
        ["13.4443", "144.7937", "85m", "2026-12-19", "guam-1", "1", "2", "3"],
        ["13.4443", "144.7937", "85", "2026-12-19T10:00Z", "guam-1", "9007199254740993", "caf\u00e9", "cafe\u0301"],
        ["0", "10", "0", "2026-12-19 07:52", "phone a", "1", "", ""],
        ["0", "20", "0", "2026-12-19 07:52", "phone b", "1", "", ""],
        ["13.4443", "144.7937", "85", "2026-12-19", "guam-1", "a\tb", "2", "3"],
    ]
    out = [
        table_case(header, rows, **kw, height="Elevation"),
        table_case(header, rows, **kw),
        table_case(header, rows, **kw, height="Elevation", metrics=["Metric2"]),
        table_case(header, rows, **kw, height="Elevation", metrics=[]),
        table_case(header, [], **kw, height="Elevation"),
        table_case(["Latitude", "Longitude", "Time", "Assignment", "Error", "Temp ", "Wind"],
                   [["13.4443", "144.7937", "2026-12-19T07", "guam-1", "5", "29.5", "12"],
                    ["13.4443", "144.7937", "2026-12-19T08", "guam-1", "", "29.9", ""],
                    ["13.4443", "144.7937", "2026-12-19T09", "guam-1", "0", "30.1", "9"],
                    ["13.4443", "144.7937", "2026-12-19T10", "guam-1", "5.0", "30.1", "9"]],
                   **kw, error="Error"),
        # the whole table is refused
        table_case(header + ["Metric1"], rows, **kw),
        table_case(header, rows, **dict(kw, lat="Lat")),
        table_case(header, rows, **dict(kw, lat="latitude")),
        table_case(header, rows, **dict(kw, lon="Latitude")),
        table_case(header, rows, **kw, height="Height"),
        table_case(header, rows, **kw, metrics=["Metric9"]),
        table_case(header, rows, **kw, metrics=["Metric1", "Metric1"]),
        table_case(header, rows, **kw, metrics=["Latitude"]),
        table_case(["\ufeffLatitude", "Longitude", "Time", "Assignment", "M"], [["1", "2", "2026", "a", "b"]], **kw),
    ]
    return out


def main():
    pack = {
        "_readme": "Conformance vectors for the size line (spec/STAMP_LINE_4.md): identity epoch 4, stampv:4, "
                   "factv:2 and stampvec:2. Generated by tools/generate_line4_vectors.py from the Python reference. "
                   "Every float64 is 16 hexadecimal digits of its bits (null when absent; a null error means "
                   "'not stated', a null height means 'height not stated'). A case with \"refused\": true must be "
                   "refused. Every implementation must reproduce every answer and refuse every refusal.",
        "versionLine": L.STAMP_LINE_4,
        "factLine": L.FACT_LINE_2,
        "vectorLine": L.VECTOR_LINE_2,
        "decimal": decimals(),
        "size": sizes(),
        "voxelNumbers": voxel_numbers(),
        "voxelText": voxel_text(),
        "time": times(),
        "unix": unix(),
        "timeContains": time_contains(),
        "stamps": stamps(),
        "records": records(),
        "compare": compares(),
        "tables": tables(),
    }
    path = os.path.join(os.path.dirname(__file__), "..", "conformance", "stamp-line-4-vectors.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(pack, f, ensure_ascii=True, indent=1)
        f.write("\n")
    counts = {k: len(v) for k, v in pack.items() if isinstance(v, list)}
    refused = {k: sum(1 for c in v if c.get("refused")) for k, v in pack.items() if isinstance(v, list)}
    print(counts)
    print("refused:", {k: n for k, n in refused.items() if n})


if __name__ == "__main__":
    main()
