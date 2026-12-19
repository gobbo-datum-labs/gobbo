# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.
"""Directions by whole numbers against the shared pack (spec/DIRECTIONS.md)."""
import json
import math
import os
import random
import struct

import pytest

import gobbo
from gobbo.core import directions as D
from gobbo.core.gobbo import gobbo_ghn_basis_from_ecef
from gobbo.core.pairwise_stamp import gobbo_azimuth_deg, gobbo_tilt_deg

ROOT = os.path.join(os.path.dirname(__file__), "..")
PACK = json.load(open(os.path.join(ROOT, "conformance", "direction-vectors.json"), encoding="utf-8"))
DEG = D.DEGREE


def ints(v):
    return [int(c) for c in v]


def texts(v):
    return [str(c) for c in v]


def num(h):
    return None if h is None else struct.unpack(">d", bytes.fromhex(h))[0]


def check(cases, run):
    """Every case of a section: the stated answer, or a refusal with nothing in its place."""
    assert cases
    for case in cases:
        if case.get("refused"):
            with pytest.raises(D.DirectionError):
                run(case)
        else:
            for key, value in run(case).items():
                assert case[key] == value, (case, key, value)


def test_constants():
    assert str(D.ONE) == PACK["one"] and D.ONE == 10 ** 30
    assert str(D.DEGREE) == PACK["degree"]
    assert str(D.MAX_POINT_PM) == PACK["maxPointPm"]
    assert str(D.MAX_LENGTH_PM) == PACK["maxLengthPm"]
    assert gobbo.directions is D


def test_points():
    check(PACK["voxelPoints"], lambda c: {"point": texts(D.point_of_voxel(int(c["pathInt"]), c["depth"]))})
    check(PACK["positionPoints"],
          lambda c: {"point": texts(D.point_of_position(num(c["lat"]), num(c["lon"]), num(c["alt"])))})


def test_k():
    check(PACK["k"], lambda c: {"k": str(D.ellipsoid_k(*ints(c["point"])))})


def test_frames():
    def run(c):
        f = D.frame(*ints(c["point"]), c["kind"])
        return {"north": texts(f.north), "east": texts(f.east), "down": texts(f.down)}
    check(PACK["frames"], run)


def test_ned():
    check(PACK["toNed"], lambda c: {"ned": texts(D.to_ned(*ints(c["point"]), *ints(c["delta"]), c["kind"]))})
    check(PACK["fromNed"], lambda c: {"delta": texts(D.from_ned(*ints(c["point"]), *ints(c["ned"]), c["kind"]))})


def test_angles():
    check(PACK["azimuthTilt"],
          lambda c: dict(zip(("azimuth", "tilt", "distance"), texts(D.azimuth_tilt(*ints(c["delta"]))))))
    check(PACK["fromAzimuthTilt"],
          lambda c: {"delta": texts(D.from_azimuth_tilt(int(c["azimuth"]), int(c["tilt"]), int(c["distance"])))})
    check(PACK["headingPitch"],
          lambda c: dict(zip(("heading", "pitch", "distance"), texts(D.heading_pitch(*ints(c["ned"]))))))
    check(PACK["fromHeadingPitch"],
          lambda c: {"ned": texts(D.from_heading_pitch(int(c["heading"]), int(c["pitch"]), int(c["distance"])))})


def test_heading_and_gobbo():
    check(PACK["headingToGobbo"], lambda c: dict(zip(("azimuth", "tilt"), texts(
        D.heading_to_gobbo(*ints(c["point"]), int(c["heading"]), int(c["pitch"]), c["kind"])))))
    check(PACK["gobboToHeading"], lambda c: dict(zip(("heading", "pitch"), texts(
        D.gobbo_to_heading(*ints(c["point"]), int(c["azimuth"]), int(c["tilt"]), c["kind"])))))


def test_only_whole_numbers_are_taken():
    for bad in (1.0, "1", None, True):
        with pytest.raises(D.DirectionError):
            D.frame(bad, 2, 3, D.GOBBO)
        with pytest.raises(D.DirectionError):
            D.azimuth_tilt(1, bad, 3)
        with pytest.raises(D.DirectionError):
            D.from_heading_pitch(bad, 0, 1)
        with pytest.raises(D.DirectionError):
            D.from_azimuth_tilt(0, 0, bad)


def test_the_axis_and_the_centre():
    one = D.ONE
    assert D.frame(0, 0, 0, D.GOBBO) == ((0, 0, one), (0, one, 0), (0, 0, -one))
    for kind in (D.GOBBO, D.DRONE):
        assert D.frame(0, 0, 7, kind) == ((0, one, 0), (one, 0, 0), (0, 0, -one))
        assert D.frame(0, 0, -7, kind) == ((0, -one, 0), (one, 0, 0), (0, 0, one))
    with pytest.raises(D.DirectionError):
        D.frame(0, 0, 0, D.DRONE)


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def test_frames_are_true_frames_and_match_the_float_ones():
    r = random.Random(11)
    for _ in range(400):
        lat = math.degrees(math.asin(r.uniform(-1, 1)))
        lon = r.uniform(-180, 180)
        p = D.point_of_position(lat, lon, r.choice([None, r.uniform(-400, 9000), r.uniform(0, 4e7)]))
        gobbo_frame = D.frame(*p, D.GOBBO)
        drone_frame = D.frame(*p, D.DRONE)
        for f in (gobbo_frame, drone_frame):
            for i in range(3):
                for j in range(3):
                    want = D.ONE * D.ONE if i == j else 0
                    assert abs(dot(f[i], f[j]) - want) <= 4 * D.ONE
            # East is Down cross North
            d, n = f.down, f.north
            cross = (d[1] * n[2] - d[2] * n[1], d[2] * n[0] - d[0] * n[2], d[0] * n[1] - d[1] * n[0])
            assert all(abs(c - e * D.ONE) <= 4 * D.ONE for c, e in zip(cross, f.east))
        assert gobbo_frame.east == drone_frame.east
        # the frozen float GHN frame
        for whole, flt in zip(gobbo_frame, gobbo_ghn_basis_from_ecef(*[c / 1e12 for c in p])):
            assert all(abs(a / D.ONE - b) < 1e-11 for a, b in zip(whole, flt))
        # North, East, Down from the latitude and longitude, as a drone has them
        la, lo = math.radians(lat), math.radians(lon)
        geodetic = (
            (-math.sin(la) * math.cos(lo), -math.sin(la) * math.sin(lo), math.cos(la)),
            (-math.sin(lo), math.cos(lo), 0.0),
            (-math.cos(la) * math.cos(lo), -math.cos(la) * math.sin(lo), -math.sin(la)),
        )
        for whole, flt in zip(drone_frame, geodetic):
            assert all(abs(a / D.ONE - b) < 1e-14 for a, b in zip(whole, flt))


def test_angles_match_the_float_ones():
    r = random.Random(12)
    for _ in range(2000):
        s = 10 ** r.randint(3, 21)
        dx, dy, dz = (r.randint(-s, s) for _ in range(3))
        if dx == 0 and dy == 0:
            continue
        azimuth, tilt, distance = D.azimuth_tilt(dx, dy, dz)
        assert 0 <= azimuth < 360 * DEG and 0 <= tilt <= 180 * DEG
        assert distance == math.isqrt(dx * dx + dy * dy + dz * dz)
        gap = abs(azimuth / DEG - gobbo_azimuth_deg(float(dx), float(dy)))
        assert min(gap, 360 - gap) < 1e-9
        assert abs(tilt / DEG - gobbo_tilt_deg(float(dx), float(dy), float(dz))) < 1e-9


def test_round_trips():
    r = random.Random(13)
    for _ in range(500):
        p = D.point_of_position(math.degrees(math.asin(r.uniform(-1, 1))), r.uniform(-180, 180), r.uniform(-400, 20000))
        kind = r.choice([D.GOBBO, D.DRONE])
        s = 10 ** r.randint(0, 21)
        delta = tuple(r.randint(-s, s) for _ in range(3))
        ned = D.to_ned(*p, *delta, kind)
        back = D.from_ned(*p, *ned, kind)
        assert all(abs(a - b) <= 1 for a, b in zip(delta, back))
        heading = r.randrange(0, 360 * DEG)
        pitch = r.randrange(-80 * DEG, 80 * DEG)
        azimuth, tilt = D.heading_to_gobbo(*p, heading, pitch, kind)
        if 10 * DEG < tilt < 170 * DEG:
            h, q = D.gobbo_to_heading(*p, azimuth, tilt, kind)
            gap = abs(h - heading)
            assert min(gap, 360 * DEG - gap) <= 100 and abs(q - pitch) <= 100


def test_the_two_norths_at_three_airports():
    """Sydney, Los Angeles, Dubai: the same heading and pitch give different Gobbo Azimuths, and come back."""
    for lat, lon, alt in ((-33.9461, 151.1772, 6.0), (33.9425, -118.4081, 38.0), (25.2532, 55.3657, 19.0)):
        p = D.point_of_position(lat, lon, alt)
        azimuth, tilt = D.heading_to_gobbo(*p, 90 * DEG, 0, D.DRONE)
        heading, pitch = D.gobbo_to_heading(*p, azimuth, tilt, D.DRONE)
        assert abs(heading - 90 * DEG) <= 2 and abs(pitch) <= 2
        # due east is level in both frames and has no part along the Earth's axis
        assert tilt == 90 * DEG
        # the tip between the G-Line and straight down, about 0.18 degrees at these latitudes
        down = [c // 10 ** 12 for c in D.frame(*p, D.DRONE).down]
        n, e, d = D.to_ned(*p, *down, D.GOBBO)
        _, off_level, _ = D.heading_pitch(n, e, d)
        assert 0.1 < 90 - abs(off_level) / DEG < 0.2
