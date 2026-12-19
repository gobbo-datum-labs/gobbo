#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.
"""Generate conformance/stamp-line-3-vectors.json from the Python reference.

Usage: python tools/generate_line3_vectors.py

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
from gobbo.core import line3 as L  # noqa: E402

R = random.Random(3)
NAN = float("nan")
INF = float("inf")


def bits(x):
    return None if x is None else struct.pack(">d", float(x)).hex()


def containment_case(lat, lon, alt, err):
    case = {"lat": bits(lat), "lon": bits(lon), "alt": bits(alt), "error": bits(err)}
    try:
        path, depth = L.voxel_for_error(lat, lon, alt, err)
        case["pathInt"], case["depth"] = str(path), depth
    except L.Line3Error:
        case["refused"] = True
    return case


def containment():
    out = []
    special_lat = [0.0, -0.0, 90.0, -90.0, 45.0, 1e-9, -1e-9, 89.999999999, 13.4443, 5e-324]
    special_lon = [0.0, -0.0, 90.0, -90.0, 180.0, -180.0, 135.0, 1e-9, -1e-9, 144.7937, 179.999999999]
    errors = [None, 0.001, 0.01, 0.5, 1.0, 5.0, 31.0, 100.0, 1852.0, 1e4, 1e5, 1e6, 1e-6, 1e-9, 1e-12, 4.9e-13, 5e-324]
    for lat in special_lat:
        for lon in special_lon:
            out.append(containment_case(lat, lon, R.choice([0.0, 100.0, -50.0, 11000.0]), R.choice(errors)))
    for err in errors:
        out.append(containment_case(45.0, 135.0, 0.0, err))
        out.append(containment_case(0.0, 0.0, 0.0, err))
    # every depth: an error sized to the voxel edge of that depth, at random places
    for depth in range(0, 61):
        edge_m = 1e9 / 2 ** depth
        for frac in (0.49, 0.26, 0.11):
            z = R.uniform(-1, 1)
            out.append(containment_case(math.degrees(math.asin(z)), R.uniform(-180, 180),
                                        R.uniform(-400, 40000), edge_m * frac))
    for _ in range(900):
        z = R.uniform(-1, 1)
        err = None if R.random() < 0.15 else 10 ** R.uniform(-6, 5)
        out.append(containment_case(math.degrees(math.asin(z)), R.uniform(-180, 180), R.uniform(-500, 500000), err))
    # must be refused
    for lat, lon, alt, err in [
        (90.0000001, 0.0, 0.0, 5.0), (-90.5, 0.0, 0.0, 5.0), (0.0, 180.0000001, 0.0, 5.0), (0.0, -181.0, 0.0, None),
        (NAN, 0.0, 0.0, 5.0), (0.0, INF, 0.0, 5.0), (0.0, 0.0, -INF, None), (0.0, 0.0, NAN, 5.0),
        (10.0, 10.0, 0.0, 0.0), (10.0, 10.0, 0.0, -0.0), (10.0, 10.0, 0.0, -1.0), (10.0, 10.0, 0.0, NAN),
        (10.0, 10.0, 0.0, INF), (10.0, 10.0, 0.0, 1e9), (10.0, 10.0, 0.0, 4.94e8), (10.0, 10.0, 6e8, 5.0),
        (10.0, 10.0, 4.9e8, 1e7),
    ]:
        out.append(containment_case(lat, lon, alt, err))
    return out


def times():
    texts = ["0", "1", "1797640000", "915148800000", "63072000000", "1797640000000", "1797640000000123",
             "1797640000000123456", "1797640000000123456789012", "253402300799", "253402300800",
             "253402300799999", "253402300800000", "99999999999", "100000000000", "99999999999999",
             "999999999999999", "9" * 16, "9" * 17, "9" * 21, "9" * 22, "9" * 31, "9" * 32, "1" + "0" * 30,
             "", " 1797640000", "1797640000 ", "1797640000\n", "+1797640000", "-1", "1797640000.5", "1e9",
             "\uff11\uff12\uff13", "\u0661\u0662\u0663", "17976x0000", "0x10", "00000000001", "000000000000",
             "0" * 31, "1_000"]
    for _ in range(160):
        n = R.randint(1, 31)
        texts.append("".join(R.choice("0123456789") for _ in range(n)))
    out = []
    for t in texts:
        case = {"text": t}
        try:
            case["ms"] = str(L.time_ms_from_text(t))
        except L.Line3Error:
            case["refused"] = True
        out.append(case)
    return out


SUBJECTS = ["callsign:GDL1", "station:PGUM", "caf\u00e9:crew", "cafe\u0301:crew", "buoy 52200", "  padded  ",
            "\u200bzero-width", "\ufeffbom", "nbsp\u00a0end\u00a0", "\u6771\u4eac", "a", "", "model:surface_gfs"]
METRICS = ["ground_speed_kt", "ground_speed_km_h", "temperature_c", "pressure_hpa", "wave_height_m", "count", ""]
POINTS = ["100", "0.42", "-12.5", "1e+21", "0", "overcast", "100 knots", "1.7976931348623157e+308"]
SOURCES = ["adsb", "noaa:gfs", "sensor 7", "", "gobbo-python-sdk"]


def stamp_case(s):
    inp = {
        "pathInt": str(s.path_int) if not isinstance(s.path_int, str) else s.path_int,
        "depth": s.depth, "temporalMs": str(s.temporal_ms), "assignment": s.assignment, "metric": s.metric,
        "point": s.point, "pointValue": s.point_value, "lat": bits(s.lat), "lon": bits(s.lon), "alt": bits(s.alt),
        "latText": s.lat_text, "lonText": s.lon_text, "altText": s.alt_text,
        "positionError": bits(s.position_error), "pointError": bits(s.point_error),
        "factKind": s.fact_kind, "source": s.source, "createdAtMs": str(s.created_at_ms),
    }
    case = {"input": inp}
    try:
        case["canonical"] = L.canonical_string_3(s)
        case["stampId"] = L.stamp_id_3(s)
        case["factCanonical"] = L.fact_canonical_string(s)
        case["factId"] = L.fact_id(s)
        case["vectorSha256"] = L.vector_sha256(L.vector_3(s))
    except L.Line3Error:
        case["refused"] = True
    return case


def random_stamp():
    depth = R.randint(0, 60)
    path = R.randrange(0, 8 ** depth) if depth else 0
    has_pos = R.random() < 0.7
    lat = R.uniform(-90, 90) if has_pos else None
    lon = R.uniform(-180, 180) if has_pos else None
    alt = R.choice([0.0, 100.5, -3.25, R.uniform(-500, 40000)]) if has_pos else None
    as_text = has_pos and R.random() < 0.5
    return L.Stamp3(
        path_int=path, depth=depth, temporal_ms=R.randint(0, L.MAX_TIME_MS), assignment=R.choice(SUBJECTS),
        metric=R.choice(METRICS), point=R.choice(POINTS), source=R.choice(SOURCES),
        created_at_ms=R.randint(0, L.MAX_TIME_MS), fact_kind=R.choice(L.FACT_KINDS),
        position_error=None if R.random() < 0.3 else R.choice([5.0, 0.001, 31.0, 1852.0, 10 ** R.uniform(-9, 6)]),
        point_value=R.choice([None, "", "100", "overcast"]), lat=lat, lon=lon, alt=alt,
        lat_text=R.choice(["45", "45.000000", "45\u00b000'00\" N", repr(lat)]) if as_text else None,
        lon_text=R.choice(["135", "135.0", "135\u00b000'00\" E", repr(lon)]) if as_text else None,
        alt_text=R.choice([None, "0", "100 m"]) if as_text else None,
        point_error=R.choice([None, None, 0.0, 3.0, 0.5, 10 ** R.uniform(-6, 3)]),
    )


def stamps():
    out = [stamp_case(random_stamp()) for _ in range(400)]
    base = dict(path_int=2108199525433293288803, depth=24, temporal_ms=1797640000000, assignment="callsign:GDL1",
                metric="ground_speed_kt", point="100", source="adsb", created_at_ms=1797640000001,
                fact_kind="raw_measurement", position_error=5.0, lat=45.0, lon=135.0, alt=0.0)
    out.append(stamp_case(L.Stamp3(**base)))
    out.append(stamp_case(L.Stamp3(**dict(base, position_error=None, depth=60, path_int=8 ** 60 - 1))))
    out.append(stamp_case(L.Stamp3(**dict(base, metric="ground_speed_km_h"))))
    out.append(stamp_case(L.Stamp3(**dict(base, source="another producer", created_at_ms=1797640999999))))
    out.append(stamp_case(L.Stamp3(**dict(base, lat=-194585816994577.125, alt=80849552334773792.0))))
    for change in [
        dict(depth=61), dict(depth=-1), dict(depth=24, path_int=8 ** 24), dict(path_int=-1),
        dict(temporal_ms=-1), dict(temporal_ms=L.MAX_TIME_MS + 1), dict(created_at_ms=L.MAX_TIME_MS + 1),
        dict(fact_kind=""), dict(fact_kind="measurement"), dict(fact_kind="Raw_measurement"),
        dict(position_error=0.0), dict(position_error=-5.0), dict(position_error=NAN), dict(position_error=INF),
        dict(point_error=-1.0), dict(point_error=NAN), dict(lat=NAN), dict(lon=INF),
        dict(assignment="X\nassignment:Y"), dict(metric="a\tb"), dict(point="1\u0000"), dict(source="s\u007f"),
        dict(lat_text="45\r"), dict(point_value="\u001f"),
    ]:
        out.append(stamp_case(L.Stamp3(**dict(base, **change))))
    return out


def addresses():
    valid = []
    for depth in range(0, 61):
        for path in {0, 8 ** depth - 1, R.randrange(0, 8 ** depth) if depth else 0, R.randrange(0, 8 ** depth) if depth else 0}:
            valid.append({"pathInt": str(path), "depth": depth, "text": L.format_address(path, depth)})
    valid.append({"pathInt": "123456789", "depth": 26, "text": L.format_address(123456789, 26)})
    invalid = ["", "gv1", "gv1:26:123456789", "gv1:26:123456789:4", "gv1:26:123456789:045", "GV1:26:123456789:45",
               "gv2:26:123456789:45", "gv1:026:123456789:45", "gv1:26:0123456789:45", "gv1:61:0:00",
               "gv1:0:1:" + f"{98 - (int('001') * 100) % 97:02d}", "gv1:1:8:" + f"{98 - (int('018') * 100) % 97:02d}",
               " gv1:26:123456789:45", "gv1:26:123456789:45 ", "gv1:26:123456789:45\n", "gv1:26:-1:45",
               "gv1:26:1234567x9:45", "gv1:\uff12\uff16:123456789:45", "gv1:26:123456789:\uff14\uff15"]
    for item in R.sample(valid, 60):
        text = item["text"]
        head, check = text[:-3], text[-2:]
        digits = [i for i, ch in enumerate(head) if ch.isdigit() and i > 3]
        i = R.choice(digits)
        wrong = head[:i] + R.choice([d for d in "0123456789" if d != head[i]]) + head[i + 1:] + ":" + check
        try:
            L.parse_address(wrong)
        except L.Line3Error:
            invalid.append(wrong)
        else:
            raise SystemExit(f"a single wrong digit was not caught: {wrong}")
    return {"valid": valid, "invalid": invalid}


def contains():
    out = []
    for _ in range(200):
        db = R.randint(0, 60)
        pb = R.randrange(0, 8 ** db) if db else 0
        da = R.randint(0, 60)
        if R.random() < 0.5 and da <= db:
            pa = pb >> (3 * (db - da))
        else:
            pa = R.randrange(0, 8 ** da) if da else 0
        out.append({"pathA": str(pa), "depthA": da, "pathB": str(pb), "depthB": db,
                    "contains": L.voxel_contains(pa, da, pb, db)})
    return out


def main():
    pack = {
        "_readme": "Conformance vectors for the exactitude line (spec/STAMP_LINE_3.md): identity epoch 3, "
                   "stampv:3, factv:1 and the written address gv1. Generated by tools/generate_line3_vectors.py "
                   "from the Python reference. Every float64 is 16 hexadecimal digits of its bits (null when "
                   "absent; a null error means 'not stated'). A case with \"refused\": true must be refused. "
                   "Every implementation must reproduce every answer and refuse every refusal.",
        "versionLine": L.STAMP_LINE_3,
        "factLine": L.FACT_LINE_1,
        "containment": containment(),
        "time": times(),
        "stamps": stamps(),
        "addresses": addresses(),
        "contains": contains(),
    }
    path = os.path.join(os.path.dirname(__file__), "..", "conformance", "stamp-line-3-vectors.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(pack, f, ensure_ascii=True, indent=1)
        f.write("\n")
    counts = {k: (len(v) if isinstance(v, list) else sum(len(x) for x in v.values()))
              for k, v in pack.items() if isinstance(v, (list, dict))}
    print(counts, "refused:", sum(1 for k in ("containment", "time", "stamps") for c in pack[k] if c.get("refused")))


if __name__ == "__main__":
    main()
