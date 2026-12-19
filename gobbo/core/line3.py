# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.
"""The exactitude line: identity epoch 3, ``stampv:3``, ``factv:1``, ``gv1``.

Normative text: ``spec/STAMP_LINE_3.md``. Conformance vectors:
``conformance/stamp-line-3-vectors.json`` (this module generates them).

Nothing here changes the frozen lines. ``gobbo:v1``, ``stampv:2`` and
``stampvec:1`` are used as they are. Every function either gives the one
answer the standard defines or raises :class:`Line3Error`; none substitutes a
default.
"""
from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from typing import Optional, Tuple

from .constants import DATUM_ID
from .gobbo_exact import (
    FX_PER_PICOMETER,
    ROOT_PICOMETERS,
    ceil_div,
    ecef_pm_to_gobbo_pm,
    float64_to_fx,
    lla_to_ecef_pm,
)
from .stamp_canonical import StampCanonicalV2Error, js_number_string, normalize_string_field_v2

STAMP_LINE_3 = "stampv:3"
FACT_LINE_1 = "factv:1"
ADDRESS_PREFIX = "gv1"
EPOCH_3 = 3
NOT_STATED = "not stated"
MAX_DEPTH = 60
#: The last millisecond of the year 9999.
MAX_TIME_MS = 253402300799999
FACT_KINDS = ("raw_measurement", "derived_measurement", "estimate", "label", "correction")


class Line3Error(ValueError):
    """An input the exactitude line refuses."""


# ---------------------------------------------------------------------------
# Identity epoch 3: depth by containment, factor 1.0 (spec section 4)
# ---------------------------------------------------------------------------

def error_radius_pm(error_m: float) -> int:
    """The stated position error in whole picometres, rounded up (4.1)."""
    if isinstance(error_m, bool) or not isinstance(error_m, (int, float)):
        raise Line3Error("position error must be a number of metres")
    e = float(error_m)
    if not math.isfinite(e) or e <= 0:
        raise Line3Error("position error must be finite and greater than 0")
    return ceil_div(float64_to_fx(e), FX_PER_PICOMETER)


def containment_depth(gx_pm: int, gy_pm: int, gz_pm: int, r_pm: int) -> int:
    """Deepest depth whose voxel wholly contains the error box (4.2)."""
    grid = (gx_pm, gy_pm, gz_pm)
    if r_pm < 1:
        raise Line3Error("error radius must be at least one picometre")
    if any(g - r_pm < 0 or g + r_pm >= ROOT_PICOMETERS for g in grid):
        raise Line3Error("the error volume is not inside the datum")
    for depth in range(MAX_DEPTH, -1, -1):
        scale = 1 << depth
        if all(((g - r_pm) * scale) // ROOT_PICOMETERS == ((g + r_pm) * scale) // ROOT_PICOMETERS for g in grid):
            return depth
    raise Line3Error("the error volume is not inside the datum")  # unreachable


def grid_pm(lat: float, lon: float, alt: float) -> Tuple[int, int, int]:
    """The grid point of a position; out-of-range input is refused (section 3)."""
    for name, v in (("latitude", lat), ("longitude", lon), ("height", alt)):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
            raise Line3Error(f"{name} must be a finite number")
    if not -90.0 <= float(lat) <= 90.0:
        raise Line3Error("latitude must be from -90 to 90")
    if not -180.0 <= float(lon) <= 180.0:
        raise Line3Error("longitude must be from -180 to 180")
    try:
        return ecef_pm_to_gobbo_pm(*lla_to_ecef_pm(float(lat), float(lon), float(alt)))
    except ValueError as exc:
        raise Line3Error("the position is outside the datum") from exc


def path_int_at(gx_pm: int, gy_pm: int, gz_pm: int, depth: int) -> int:
    """The address of a grid point at a depth (transform section 8)."""
    path = 0
    for level in range(1, depth + 1):
        shift = 1 << level
        octant = 0
        for bit, g in ((4, gx_pm), (2, gy_pm), (1, gz_pm)):
            if ((g * shift) // ROOT_PICOMETERS) & 1:
                octant |= bit
        path = (path << 3) | octant
    return path


def voxel_for_error(lat: float, lon: float, alt: float, error_m: Optional[float]) -> Tuple[int, int]:
    """``(pathInt, depth)`` of a position under identity epoch 3.

    ``error_m`` is the stated position error in metres, or ``None`` when no
    error is stated: the depth is then 60 and no weight is claimed (4.3).
    """
    g = grid_pm(lat, lon, alt)
    depth = MAX_DEPTH if error_m is None else containment_depth(*g, error_radius_pm(error_m))
    return path_int_at(*g, depth), depth


def voxel_contains(path_a: int, depth_a: int, path_b: int, depth_b: int) -> bool:
    """Whether voxel A contains voxel B (4.5)."""
    _check_address(path_a, depth_a)
    _check_address(path_b, depth_b)
    return depth_a <= depth_b and (path_b >> (3 * (depth_b - depth_a))) == path_a


def _check_address(path_int: int, depth: int) -> None:
    if isinstance(depth, bool) or not isinstance(depth, int) or not 0 <= depth <= MAX_DEPTH:
        raise Line3Error("depth must be a whole number from 0 to 60")
    if isinstance(path_int, bool) or not isinstance(path_int, int) or not 0 <= path_int < (1 << (3 * depth)):
        raise Line3Error("pathInt must be a whole number from 0 to 8^depth - 1")


# ---------------------------------------------------------------------------
# Time (spec section 5)
# ---------------------------------------------------------------------------

_TIME_RE = re.compile(r"\A[0-9]{1,31}\Z", re.ASCII)


def time_ms_from_text(text: str) -> int:
    """Whole milliseconds from a time text; anything else is refused."""
    if not isinstance(text, str) or not _TIME_RE.match(text):
        raise Line3Error("time text must be 1 to 31 ASCII digits")
    v, n = int(text), len(text)
    if n >= 22:
        ms = v // 10**12
    elif n >= 17:
        ms = v // 10**6
    elif n >= 15:
        ms = v // 10**3
    elif n >= 12:
        ms = v
    else:
        ms = v * 1000
    return _check_time("time", ms)


def _check_time(name: str, ms: int) -> int:
    if isinstance(ms, bool) or not isinstance(ms, int) or not 0 <= ms <= MAX_TIME_MS:
        raise Line3Error(f"{name} must be whole milliseconds from 0 to {MAX_TIME_MS}")
    return ms


# ---------------------------------------------------------------------------
# stampv:3 and factv:1 (spec sections 6 and 7)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Stamp3:
    """Everything a producer states about one fact (spec section 6.1)."""

    path_int: int
    depth: int
    temporal_ms: int
    assignment: str
    metric: str
    point: str
    source: str
    created_at_ms: int
    fact_kind: str
    #: Stated position error in metres, or ``None`` for "not stated".
    position_error: Optional[float] = None
    point_value: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    alt: Optional[float] = None
    lat_text: Optional[str] = None
    lon_text: Optional[str] = None
    alt_text: Optional[str] = None
    #: Stated error of the Point, or ``None`` when none is stated.
    point_error: Optional[float] = None


def _text(name: str, value: Optional[str]) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise Line3Error(f"{name} must be text")
    try:
        return normalize_string_field_v2(name, value)
    except StampCanonicalV2Error as exc:
        raise Line3Error(f"{name} holds a control character") from exc


def _number(name: str, value: Optional[float]) -> str:
    if value is None:
        return ""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise Line3Error(f"{name} must be a number")
    try:
        return js_number_string(float(value))
    except StampCanonicalV2Error as exc:
        raise Line3Error(f"{name} must be finite") from exc


def _line(key: str, value: str) -> str:
    return f"{key}:{len(value.encode('utf-8'))}:{value}"


def _shared_lines(s: Stamp3):
    _check_address(s.path_int, s.depth)
    return [
        _line("pathInt", str(s.path_int)),
        _line("depth", str(s.depth)),
        _line("temporal", str(_check_time("temporal", s.temporal_ms))),
        _line("assignment", _text("assignment", s.assignment)),
        _line("metric", _text("metric", s.metric)),
        _line("point", _text("point", s.point)),
    ]


def canonical_string_3(s: Stamp3) -> str:
    """The ``stampv:3`` canonical string (6.1)."""
    for name in ("assignment", "metric", "point", "source"):
        if not isinstance(getattr(s, name), str):
            raise Line3Error(f"{name} must be text")
    if s.fact_kind not in FACT_KINDS:
        raise Line3Error("factKind must be one of " + ", ".join(FACT_KINDS))
    if s.position_error is None:
        position_error = NOT_STATED
    else:
        error_radius_pm(s.position_error)  # finite and greater than 0
        position_error = _number("positionError", s.position_error)
    if s.point_error is not None:
        pe = s.point_error
        if isinstance(pe, bool) or not isinstance(pe, (int, float)) or not math.isfinite(float(pe)) or pe < 0:
            raise Line3Error("pointError must be finite and 0 or greater")
    lines = [STAMP_LINE_3, _line("datumId", DATUM_ID), _line("epoch", str(EPOCH_3))]
    lines += _shared_lines(s)
    lines += [
        _line("pointValue", _text("pointValue", s.point_value)),
        _line("lat", _number("lat", s.lat)),
        _line("lon", _number("lon", s.lon)),
        _line("alt", _number("alt", s.alt)),
        _line("latText", _text("latText", s.lat_text)),
        _line("lonText", _text("lonText", s.lon_text)),
        _line("altText", _text("altText", s.alt_text)),
        _line("positionError", position_error),
        _line("pointError", _number("pointError", s.point_error)),
        _line("factKind", s.fact_kind),
        _line("source", _text("source", s.source)),
        _line("createdAt", str(_check_time("createdAt", s.created_at_ms))),
    ]
    return "\n".join(lines)


def stamp_id_3(s: Stamp3) -> str:
    """The record ID: SHA-256 of the ``stampv:3`` canonical string (6.4)."""
    return hashlib.sha256(canonical_string_3(s).encode("utf-8")).hexdigest()


def fact_canonical_string(s: Stamp3) -> str:
    """The ``factv:1`` canonical string (section 7)."""
    for name in ("assignment", "metric", "point"):
        if not isinstance(getattr(s, name), str):
            raise Line3Error(f"{name} must be text")
    return "\n".join([FACT_LINE_1, _line("datumId", DATUM_ID)] + _shared_lines(s))


def fact_id(s: Stamp3) -> str:
    """The fact ID: SHA-256 of the ``factv:1`` canonical string."""
    return hashlib.sha256(fact_canonical_string(s).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# The vector (section 10)
# ---------------------------------------------------------------------------

def vector_3(s: Stamp3) -> list:
    """The STAMP vector of a record of this line (spec section 10).

    It is the ``stampvec:1`` vector unchanged. The record must be valid for
    the record ID first. The time is integer milliseconds (nothing below
    them), and a position error that is not stated stays not stated.
    """
    from gobbo.core.stamp_vector import StampVectorError, build_stamp_vector

    canonical_string_3(s)
    try:
        return build_stamp_vector(
            path_int=s.path_int, depth=s.depth,
            # 27 digits: read by stampvec:1 as femtoseconds, so index 7 is
            # the milliseconds and index 8 is 0 for every time of this line.
            temporal="%015d" % s.temporal_ms + "0" * 12,
            assignment=s.assignment, metric=s.metric, point=s.point, source=s.source,
            created_at_ms=s.created_at_ms, fact_kind=s.fact_kind, point_value=s.point_value,
            lat=s.lat, lon=s.lon, alt=s.alt, point_error=s.point_error,
            position_error_m=s.position_error,
        )
    except StampVectorError as exc:
        raise Line3Error(str(exc)) from None


def vector_sha256(vector) -> str:
    """SHA-256 of a vector: its numbers as 8 bytes each, big-endian, in order."""
    import struct

    return hashlib.sha256(b"".join(struct.pack(">d", v) for v in vector)).hexdigest()


# ---------------------------------------------------------------------------
# The written address gv1 (spec section 8)
# ---------------------------------------------------------------------------

_ADDRESS_RE = re.compile(r"\Agv1:(0|[1-9][0-9]?):(0|[1-9][0-9]*):([0-9]{2})\Z", re.ASCII)


def _check_digits(path_int: int, depth: int) -> int:
    n = int(f"{depth:02d}{path_int}")
    return 98 - (n * 100) % 97


def format_address(path_int: int, depth: int) -> str:
    """``gv1:<depth>:<pathInt>:<check>``."""
    _check_address(path_int, depth)
    return f"{ADDRESS_PREFIX}:{depth}:{path_int}:{_check_digits(path_int, depth):02d}"


def parse_address(text: str) -> Tuple[int, int]:
    """``(pathInt, depth)`` of a written address; anything invalid is refused."""
    m = _ADDRESS_RE.match(text) if isinstance(text, str) else None
    if not m:
        raise Line3Error("not a written Gobbo Voxel address")
    depth, path_int, check = int(m.group(1)), int(m.group(2)), int(m.group(3))
    _check_address(path_int, depth)
    if check != _check_digits(path_int, depth):
        raise Line3Error("the check digits of the address do not match")
    return path_int, depth


# ---------------------------------------------------------------------------
# Making a record (spec sections 4, 6, 7 and 8 together)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Record3:
    """One fact with its identities: what a producer stores and sends."""

    stamp: Stamp3
    #: The record ID (``stampv:3``): differs when anything stated differs.
    stamp_id: str
    #: The fact ID (``factv:1``): the same for every record of the same fact.
    fact_id: str
    #: The written address of the Gobbo Voxel (``gv1``).
    address: str

    def to_dict(self) -> dict:
        """The record as JSON members (spec section 9); absent members are left out."""
        s = self.stamp
        out = {
            "stampLine": STAMP_LINE_3,
            "epoch": EPOCH_3,
            "pathInt": str(s.path_int),
            "depth": s.depth,
            "temporal": str(s.temporal_ms),
            "assignment": s.assignment,
            "metric": s.metric,
            "point": s.point,
            "pointValue": s.point_value,
            "lat": s.lat,
            "lon": s.lon,
            "alt": s.alt,
            "latText": s.lat_text,
            "lonText": s.lon_text,
            "altText": s.alt_text,
            "positionError": NOT_STATED if s.position_error is None else s.position_error,
            "pointError": s.point_error,
            "factKind": s.fact_kind,
            "source": s.source,
            "createdAt": s.created_at_ms,
            "stampId": self.stamp_id,
            "factId": self.fact_id,
            "address": self.address,
        }
        return {k: v for k, v in out.items() if v is not None}


def make_record(
    lat: float,
    lon: float,
    alt: float,
    *,
    time_ms: int,
    assignment: str,
    metric: str,
    point,
    source: str,
    created_at_ms: int,
    fact_kind: str,
    position_error: Optional[float] = None,
    point_error: Optional[float] = None,
    point_value: Optional[str] = None,
    lat_text: Optional[str] = None,
    lon_text: Optional[str] = None,
    alt_text: Optional[str] = None,
) -> Record3:
    """A record of the exactitude line from what a producer states.

    ``position_error`` is the stated position error in metres, or ``None``
    when the source states none: no error is then invented, the record says
    "not stated" and the address is the full-depth address of the position
    as written. ``point`` is a number (written by the number rule) or text.
    Nothing has a default that stands in for data: the fact kind, the source
    and both times are given by the producer.
    """
    if isinstance(point, bool):
        raise Line3Error("point must be a number or text")
    if isinstance(point, (int, float)):
        point = _number("point", point)
    path_int, depth = voxel_for_error(lat, lon, alt, position_error)
    stamp = Stamp3(
        path_int=path_int, depth=depth, temporal_ms=time_ms, assignment=assignment, metric=metric,
        point=point, source=source, created_at_ms=created_at_ms, fact_kind=fact_kind,
        position_error=None if position_error is None else float(position_error),
        point_value=point_value, lat=float(lat), lon=float(lon), alt=float(alt),
        lat_text=lat_text, lon_text=lon_text, alt_text=alt_text,
        point_error=None if point_error is None else float(point_error),
    )
    return Record3(stamp=stamp, stamp_id=stamp_id_3(stamp), fact_id=fact_id(stamp),
                   address=format_address(path_int, depth))
