#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.
"""Generate conformance/direction-vectors.json from the Python reference.

Usage: python tools/generate_direction_vectors.py

Every whole number is written as text, because most are larger than 2^53.
Every float64 is written as 16 hexadecimal digits of its bits, so no reader
can change a number by parsing it. The run is deterministic.
"""
import json
import math
import os
import random
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from gobbo.core import directions as D  # noqa: E402
from gobbo.core import line4 as L  # noqa: E402
from gobbo.core.gobbo_exact import FX, WGS84_E2_FX  # noqa: E402

R = random.Random(41)
DEG = D.DEGREE
A_PM = 6378137 * 10 ** 12
B_PM = 6356752314245 * 10 ** 6
#: Where straight down stops having one answer on the plane of the equator.
EDGE_PM = A_PM * (WGS84_E2_FX + 1) // FX
KINDS = [D.GOBBO, D.DRONE]


def bits(x):
    return None if x is None else struct.pack(">d", float(x)).hex()


def texts(v):
    return [str(c) for c in v]


def attempt(case, fn):
    """Add the answer of ``fn`` to the case, or mark the case refused."""
    try:
        case.update(fn())
    except D.DirectionError:
        case["refused"] = True
    return case


def random_place():
    return math.degrees(math.asin(R.uniform(-1, 1))), R.uniform(-180, 180)


def near_earth():
    lat, lon = random_place()
    alt = R.choice([None, 0.0, R.uniform(-11000, 9000), R.uniform(0, 120), R.uniform(1e5, 4e7)])
    return D.point_of_position(lat, lon, alt)


def anywhere():
    k = R.random()
    if k < 0.5:
        s = D.MAX_POINT_PM
    elif k < 0.8:
        s = A_PM
    else:
        s = 10 ** R.randint(0, 20)
    return tuple(R.randint(-s, s) for _ in range(3))


NAMED = [
    # the record of docs/PHONES.md, then Sydney, Los Angeles and Dubai airports
    (13.4443, 144.7937, 85.0), (-33.9461, 151.1772, 6.0), (33.9425, -118.4081, 38.0), (25.2532, 55.3657, 19.0),
    (0.0, 0.0, 0.0), (0.0, 90.0, 0.0), (0.0, 180.0, 0.0), (0.0, -90.0, 0.0), (45.0, 45.0, 0.0), (-45.0, -135.0, 0.0),
    (90.0, 0.0, 0.0), (-90.0, 0.0, 0.0), (89.999999, 12.0, 0.0), (-89.999999, -77.0, 2800.0), (51.4778, 0.0, 46.0),
    (0.0, 10.0, None), (0.0, 20.0, None), (35.0, 139.0, None), (64.0, -21.0, 35786000.0), (-10.0, 30.0, -10000.0),
]

SPECIAL = [
    (0, 0, 0), (0, 0, 1), (0, 0, -1), (0, 0, B_PM), (0, 0, -B_PM), (0, 0, D.MAX_POINT_PM), (0, 0, -D.MAX_POINT_PM),
    (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (1, 0, 1), (0, 1, -1), (1, 1, 1), (-1, -1, -1), (1, 0, B_PM),
    (0, -1, -B_PM), (3, -4, 5), (A_PM, 0, 0), (-A_PM, 0, 0), (0, A_PM, 0), (0, -A_PM, 0), (A_PM, A_PM, 0),
    (EDGE_PM, 0, 0), (EDGE_PM - 1, 0, 0), (EDGE_PM + 1, 0, 0), (0, -EDGE_PM, 0), (0, EDGE_PM - 1, 0),
    (EDGE_PM - 1, 0, 1), (EDGE_PM - 1, 0, -1), (EDGE_PM, 0, 1), (EDGE_PM - 10 ** 6, 0, 1), (EDGE_PM // 2, 0, 3),
    (EDGE_PM * 3 // 5, EDGE_PM * 4 // 5, 0), (EDGE_PM * 3 // 5, EDGE_PM * 4 // 5, 2), (10 ** 15, 10 ** 15, 1),
    (10 ** 12, 0, 10 ** 12), (7, 0, 10 ** 18), (10 ** 18, 0, 7),
    (D.MAX_POINT_PM, D.MAX_POINT_PM, D.MAX_POINT_PM), (-D.MAX_POINT_PM, D.MAX_POINT_PM, -D.MAX_POINT_PM),
    (D.MAX_POINT_PM, 0, 0), (0, -D.MAX_POINT_PM, 1), (D.MAX_POINT_PM, 1, -1),
]

OUTSIDE = [
    (D.MAX_POINT_PM + 1, 0, 0), (0, -D.MAX_POINT_PM - 1, 0), (0, 0, D.MAX_POINT_PM + 1), (10 ** 30, 1, 1),
    (1, -(10 ** 40), 1),
]


def points(n):
    out = [D.point_of_position(*p) for p in NAMED] + list(SPECIAL)
    while len(out) < n:
        out.append(near_earth() if R.random() < 0.7 else anywhere())
    return out


# ---- places ----

def voxel_points():
    cases = []
    for lat, lon, alt in NAMED:
        for error in (None, 0.001, 5.0, 100.0, 40000.0):
            cases.append(L.voxel_for_error(lat, lon, alt, error))
    cases += [(0, 0), (0, 1), (7, 1), (8 ** 60 - 1, 60), (0, 60), (8 ** 30 // 2, 30)]
    for _ in range(120):
        depth = R.randint(0, 60)
        cases.append((R.randrange(8 ** depth), depth))
    cases += [(1, 0), (8, 1), (-1, 3), (8 ** 60, 60), (0, -1), (0, 61), (5, 61)]
    out = []
    for path, depth in cases:
        case = {"pathInt": str(path), "depth": depth}
        out.append(attempt(case, lambda: {"point": texts(D.point_of_voxel(path, depth))}))
    return out


def position_points():
    cases = list(NAMED)
    for _ in range(160):
        lat, lon = random_place()
        cases.append((lat, lon, R.choice([None, 0.0, R.uniform(-11000, 9000), R.uniform(1e5, 4e8)])))
    cases += [
        (90.0, 180.0, None), (-90.0, -180.0, 0.0), (0.0, 180.0, 4.9e8), (5e-324, -5e-324, 5e-324), (-0.0, -0.0, -0.0),
        (90.00000000000001, 0.0, 0.0), (-91.0, 0.0, None), (0.0, 180.00000000000003, 0.0), (0.0, -190.0, None),
        (float("nan"), 0.0, 0.0), (0.0, float("inf"), 0.0), (0.0, 0.0, float("nan")), (0.0, 0.0, float("-inf")),
        (10.0, 10.0, 1e30), (10.0, 10.0, -1e30), (0.0, 0.0, 4.94e8), (0.0, 0.0, -7e8),
    ]
    out = []
    for lat, lon, alt in cases:
        case = {"lat": bits(lat), "lon": bits(lon), "alt": bits(alt)}
        out.append(attempt(case, lambda: {"point": texts(D.point_of_position(lat, lon, alt))}))
    return out


# ---- the frames ----

def k_cases():
    out = []
    for p in points(260) + OUTSIDE:
        out.append(attempt({"point": texts(p)}, lambda: {"k": str(D.ellipsoid_k(*p))}))
    return out


def frame_cases():
    out = []
    for p in points(220) + OUTSIDE:
        for kind in KINDS:
            def run():
                f = D.frame(*p, kind)
                return {"north": texts(f.north), "east": texts(f.east), "down": texts(f.down)}
            out.append(attempt({"point": texts(p), "kind": kind}, run))
    for kind in ["", "ned", "Gobbo", "DRONE", "gobbo ", "geodetic"]:
        out.append(attempt({"point": texts(NAMED_POINT), "kind": kind}, lambda: {"north": D.frame(*NAMED_POINT, kind)}))
    return out


def displacement():
    k = R.random()
    if k < 0.15:
        return R.choice([
            (0, 0, 0), (1, 0, 0), (0, -1, 0), (0, 0, 1), (10 ** 12, 0, 0), (0, 10 ** 15, 0), (0, 0, -(10 ** 15)),
            (10 ** 15, 10 ** 15, 10 ** 15), (-3, 4, 0), (2 * 10 ** 21, 0, 0), (0, 0, -2 * 10 ** 21),
            (10 ** 21, 10 ** 21, 10 ** 21),
        ])
    s = 10 ** R.randint(0, 21)
    return tuple(R.randint(-s, s) for _ in range(3))


TOO_LONG = [
    (2 * 10 ** 21 + 1, 0, 0), (0, -2 * 10 ** 21 - 1, 0), (2 * 10 ** 21, 1, 0), (2 * 10 ** 21, 0, -1),
    (12 * 10 ** 20, 12 * 10 ** 20, 12 * 10 ** 20), (10 ** 30, 0, 0),
]


def ned_cases(name_in, name_out, fn):
    out = []
    pts = points(90)
    for i in range(330):
        p = pts[i % len(pts)]
        kind = KINDS[(i // len(pts) + i) % 2]
        v = displacement()
        out.append(attempt({"point": texts(p), "kind": kind, name_in: texts(v)},
                           lambda: {name_out: texts(fn(*p, *v, kind))}))
    for v in TOO_LONG:
        out.append(attempt({"point": texts(NAMED_POINT), "kind": D.DRONE, name_in: texts(v)},
                           lambda: {name_out: texts(fn(*NAMED_POINT, *v, D.DRONE))}))
    out.append(attempt({"point": texts(OUTSIDE[0]), "kind": D.GOBBO, name_in: ["1", "2", "3"]},
                       lambda: {name_out: texts(fn(*OUTSIDE[0], 1, 2, 3, D.GOBBO))}))
    out.append(attempt({"point": texts(NAMED_POINT), "kind": "ned", name_in: ["1", "2", "3"]},
                       lambda: {name_out: texts(fn(*NAMED_POINT, 1, 2, 3, "ned"))}))
    return out


# ---- angles ----

AXES = [
    (-1, 0, 0), (0, 1, 0), (1, 0, 0), (0, -1, 0), (0, 0, -1), (0, 0, 1), (-1, 1, 0), (1, 1, 0), (1, -1, 0), (-1, -1, 0),
    (-1, 0, -1), (-1, 0, 1), (1, 0, 1), (0, 1, -1), (1, 1, 1), (-1, -1, -1), (-1, 1, 1), (3, 4, 5), (-3, -4, -12),
]


def vectors(n):
    out = [(0, 0, 0)]
    for a in AXES:
        for s in (1, 10 ** 9, 10 ** 15, 10 ** 20):
            out.append(tuple(c * s for c in a))
    out += [(1, 10 ** 21, 0), (10 ** 21, 1, 0), (-(10 ** 21), 1, 0), (-(10 ** 21), -1, 0), (10 ** 21, 0, 1),
            (1, 0, 10 ** 21), (1, 1, -(10 ** 21)), (2 * 10 ** 21, 0, 0), (0, 0, -2 * 10 ** 21),
            (577350269189625764, 10 ** 18, 0), (10 ** 18, 577350269189625764, 0)]
    while len(out) < n:
        out.append(displacement())
    return out + TOO_LONG


def angle_cases(name_in, fn, names_out):
    out = []
    for v in vectors(300):
        out.append(attempt({name_in: texts(v)}, lambda: dict(zip(names_out, texts(fn(*v))))))
    return out


def turn():
    k = R.random()
    if k < 0.3:
        return R.choice([0, 15, 30, 45, 60, 90, 120, 135, 180, 225, 270, 315, 359, 360]) * DEG
    if k < 0.4:
        return R.choice([1, DEG - 1, 90 * DEG + 1, 90 * DEG - 1, 180 * DEG + 1, 360 * DEG - 1, 271500000000000])
    return R.randrange(0, 360 * DEG + 1)


def half_turn():
    k = R.random()
    if k < 0.3:
        return R.choice([0, 30, 45, 60, 90, 120, 135, 150, 180]) * DEG
    if k < 0.4:
        return R.choice([1, 90 * DEG - 1, 90 * DEG + 1, 180 * DEG - 1])
    return R.randrange(0, 180 * DEG + 1)


def length():
    return R.choice([0, 1, 10 ** 12, 10 ** 15, 10 ** 18, 2 * 10 ** 21, R.randrange(10 ** R.randint(1, 21))])


BAD_TURNS = [-1, 360 * DEG + 1, -90 * DEG, 720 * DEG, 10 ** 30]


def from_azimuth_tilt_cases():
    cases = [(turn(), half_turn(), length()) for _ in range(300)]
    cases += [(a, 90 * DEG, 10 ** 15) for a in BAD_TURNS]
    cases += [(0, t, 10 ** 15) for t in (-1, 180 * DEG + 1, 270 * DEG, -(10 ** 20))]
    cases += [(0, 0, -1), (0, 0, 2 * 10 ** 21 + 1), (45 * DEG, 45 * DEG, 10 ** 30)]
    return [attempt({"azimuth": str(a), "tilt": str(t), "distance": str(d)},
                    lambda: {"delta": texts(D.from_azimuth_tilt(a, t, d))}) for a, t, d in cases]


def pitch():
    return half_turn() - 90 * DEG


def from_heading_pitch_cases():
    cases = [(turn(), pitch(), length()) for _ in range(300)]
    cases += [(h, 0, 10 ** 15) for h in BAD_TURNS]
    cases += [(0, p, 10 ** 15) for p in (-90 * DEG - 1, 90 * DEG + 1, 180 * DEG, -(10 ** 20))]
    cases += [(0, 0, -1), (0, 0, 2 * 10 ** 21 + 1)]
    return [attempt({"heading": str(h), "pitch": str(p), "distance": str(d)},
                    lambda: {"ned": texts(D.from_heading_pitch(h, p, d))}) for h, p, d in cases]


def heading_to_gobbo_cases():
    out = []
    pts = points(110)
    cases = [(pts[i % len(pts)], KINDS[(i // len(pts) + i) % 2], turn(), pitch()) for i in range(330)]
    cases += [(NAMED_POINT, D.DRONE, h, 0) for h in BAD_TURNS]
    cases += [(NAMED_POINT, D.GOBBO, 0, p) for p in (-90 * DEG - 1, 90 * DEG + 1)]
    cases += [(OUTSIDE[0], D.DRONE, 0, 0), (NAMED_POINT, "true", 0, 0)]
    for p, kind, h, pc in cases:
        out.append(attempt({"point": texts(p), "kind": kind, "heading": str(h), "pitch": str(pc)},
                           lambda: dict(zip(("azimuth", "tilt"), texts(D.heading_to_gobbo(*p, h, pc, kind))))))
    return out


def gobbo_to_heading_cases():
    out = []
    pts = points(110)
    cases = [(pts[i % len(pts)], KINDS[(i // len(pts) + i) % 2], turn(), half_turn()) for i in range(330)]
    cases += [(NAMED_POINT, D.DRONE, a, 90 * DEG) for a in BAD_TURNS]
    cases += [(NAMED_POINT, D.GOBBO, 0, t) for t in (-1, 180 * DEG + 1)]
    cases += [(OUTSIDE[1], D.GOBBO, 0, 0), (NAMED_POINT, "", 0, 0)]
    for p, kind, a, t in cases:
        out.append(attempt({"point": texts(p), "kind": kind, "azimuth": str(a), "tilt": str(t)},
                           lambda: dict(zip(("heading", "pitch"), texts(D.gobbo_to_heading(*p, a, t, kind))))))
    return out


NAMED_POINT = D.point_of_position(*NAMED[0])


def main():
    pack = {
        "_readme": (
            "Conformance vectors for directions by whole numbers (spec/DIRECTIONS.md). Generated by "
            "tools/generate_direction_vectors.py from the Python reference. Every whole number is text. A point, a "
            "displacement and a unit direction are three numbers in the order x, y, z; North, East and Down are in "
            "that order. Points and lengths are picometres, unit directions are parts of 'one', angles are "
            "picodegrees ('degree' to the degree). Every float64 is 16 hexadecimal digits of its bits (a null height "
            "means 'not stated'). A case with 'refused' true must be refused and nothing put in its place."
        ),
        "one": str(D.ONE),
        "degree": str(D.DEGREE),
        "maxPointPm": str(D.MAX_POINT_PM),
        "maxLengthPm": str(D.MAX_LENGTH_PM),
        "voxelPoints": voxel_points(),
        "positionPoints": position_points(),
        "k": k_cases(),
        "frames": frame_cases(),
        "toNed": ned_cases("delta", "ned", D.to_ned),
        "fromNed": ned_cases("ned", "delta", D.from_ned),
        "azimuthTilt": angle_cases("delta", D.azimuth_tilt, ("azimuth", "tilt", "distance")),
        "fromAzimuthTilt": from_azimuth_tilt_cases(),
        "headingPitch": angle_cases("ned", D.heading_pitch, ("heading", "pitch", "distance")),
        "fromHeadingPitch": from_heading_pitch_cases(),
        "headingToGobbo": heading_to_gobbo_cases(),
        "gobboToHeading": gobbo_to_heading_cases(),
    }
    path = os.path.join(os.path.dirname(__file__), "..", "conformance", "direction-vectors.json")
    items = list(pack.items())
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("{\n")
        for i, (key, value) in enumerate(items):
            comma = "," if i < len(items) - 1 else ""
            if isinstance(value, list):
                fh.write(f" {json.dumps(key)}: [\n")
                for j, case in enumerate(value):
                    fh.write("  " + json.dumps(case, ensure_ascii=True) + ("," if j < len(value) - 1 else "") + "\n")
                fh.write(f" ]{comma}\n")
            else:
                fh.write(f" {json.dumps(key)}: {json.dumps(value, ensure_ascii=True)}{comma}\n")
        fh.write("}\n")
    total = sum(len(v) for v in pack.values() if isinstance(v, list))
    refused = sum(1 for v in pack.values() if isinstance(v, list) for c in v if c.get("refused"))
    print(f"{total} cases ({refused} refused) -> {os.path.normpath(path)}")
    for k, v in pack.items():
        if isinstance(v, list):
            print(f"  {k}: {len(v)} ({sum(1 for c in v if c.get('refused'))} refused)")


if __name__ == "__main__":
    main()
