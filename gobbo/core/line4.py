# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.
"""The size line: identity epoch 4, ``stampv:4``, ``factv:2``, ``stampvec:2``.

Normative text: ``spec/STAMP_LINE_4.md``. Conformance vectors:
``conformance/stamp-line-4-vectors.json`` (this module generates them).

Nothing here changes an earlier line. Every function either gives the one
answer the standard defines or raises :class:`Line4Error`; none substitutes a
default.

What this line states that the exactitude line (``line3``) does not:

- the Gobbo Voxel is the stated position at the size the stated error calls
  for; with no error recorded the position is read as exact (depth 60);
- a position, a height and an error may be given as letters, read by whole
  numbers with no float between;
- height is either stated or not stated;
- a time is a nested UTC cell at the resolution it was written;
- two Gobbo Voxels are compared by the sure fact first, then the distance.
"""
from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from . import line3
from .constants import DATUM_ID
from .gobbo_exact import (
    FX,
    ROOT_PICOMETERS,
    ecef_pm_to_gobbo_pm,
    fx_to_pm,
    isqrt,
    lla_to_ecef_fx,
    round_div,
)

STAMP_LINE_4 = "stampv:4"
FACT_LINE_2 = "factv:2"
VECTOR_LINE_2 = "stampvec:2"
EPOCH_4 = 4
NOT_STATED = line3.NOT_STATED
MAX_DEPTH = line3.MAX_DEPTH
MAX_TIME_MS = line3.MAX_TIME_MS
FACT_KINDS = line3.FACT_KINDS
#: Index of the time level in the vector (``stampvec:2``).
VECTOR_TIME_LEVEL_INDEX = 27


class Line4Error(ValueError):
    """An input the size line refuses."""


def _wrap(fn, *args):
    try:
        return fn(*args)
    except line3.Line3Error as exc:
        raise Line4Error(str(exc)) from None


# ---------------------------------------------------------------------------
# Decimal text (spec section 3)
# ---------------------------------------------------------------------------

_DECIMAL_RE = re.compile(r"\A([+-]?)(?:([0-9]+)\.?([0-9]*)|\.([0-9]+))(?:[eE]([+-]?[0-9]+))?\Z", re.ASCII)
MAX_DECIMAL_LENGTH = 64
MAX_DECIMAL_EXPONENT = 99


def decimal_fx(text: str) -> int:
    """A number written as decimal text, at the 10^30 scale (3.1).

    Leading and trailing U+0020 are not part of the number. Whole-number
    steps only: the digits are exact, and a value with more than 30 decimal
    places is rounded once by the frozen rounding rule.
    """
    if not isinstance(text, str):
        raise Line4Error("a decimal text must be text")
    t = text.strip(" ")
    m = _DECIMAL_RE.match(t) if 1 <= len(t) <= MAX_DECIMAL_LENGTH else None
    if not m:
        raise Line4Error("not a decimal number as this line reads it")
    sign, whole, frac, bare_frac, exponent = m.groups()
    if bare_frac is not None:
        whole, frac = "", bare_frac
    exp = int(exponent) if exponent is not None else 0
    if not -MAX_DECIMAL_EXPONENT <= exp <= MAX_DECIMAL_EXPONENT:
        raise Line4Error("the exponent of a decimal text must be from -99 to 99")
    unscaled = int((whole + frac) or "0")
    shift = exp - len(frac) + 30
    magnitude = unscaled * 10**shift if shift >= 0 else round_div(unscaled, 10 ** (-shift))
    return -magnitude if sign == "-" else magnitude


def float64_from_fx(fx: int) -> float:
    """The float64 nearest to ``fx / 10^30``, ties to even, by whole numbers (3.2)."""
    if fx == 0:
        return 0.0
    n = abs(fx)
    e = n.bit_length() - FX.bit_length() - 53
    while True:
        num, den = (n, FX << e) if e >= 0 else (n << -e, FX)
        m, rem = divmod(num, den)
        if m >= 1 << 53:
            e += 1
        elif m < 1 << 52:
            e -= 1
        else:
            break
    if 2 * rem > den or (2 * rem == den and m & 1):
        m += 1
    if m == 1 << 53:
        m, e = 1 << 52, e + 1
    value = math.ldexp(m, e)
    return -value if fx < 0 else value


def decimal_float64(text: str) -> float:
    """The float64 of a decimal text (3.2)."""
    return float64_from_fx(decimal_fx(text))


# ---------------------------------------------------------------------------
# Identity epoch 4: the size of the stated error (spec section 4)
# ---------------------------------------------------------------------------

def size_depth(r_pm: int) -> int:
    """Deepest depth whose Gobbo Voxel edge is at least the width of the error (4.2)."""
    if isinstance(r_pm, bool) or not isinstance(r_pm, int) or r_pm < 1:
        raise Line4Error("error radius must be at least one picometre")
    depth = 0
    while depth < MAX_DEPTH and (2 * r_pm) << (depth + 1) <= ROOT_PICOMETERS:
        depth += 1
    return depth


def error_radius_pm(error_m: float) -> int:
    """The stated position error in whole picometres, rounded up (4.1)."""
    return _wrap(line3.error_radius_pm, error_m)


def grid_pm(lat: float, lon: float, alt: Optional[float]) -> Tuple[int, int, int]:
    """The grid point of a position given as numbers; no height is height 0 on the ellipsoid (3.3)."""
    return _wrap(line3.grid_pm, lat, lon, 0.0 if alt is None else alt)


def grid_pm_text(lat_text: str, lon_text: str, alt_text: Optional[str]) -> Tuple[int, int, int]:
    """The grid point of a position given as letters (3.3)."""
    lat_fx, lon_fx = decimal_fx(lat_text), decimal_fx(lon_text)
    alt_fx = 0 if alt_text is None else decimal_fx(alt_text)
    if abs(lat_fx) > 90 * FX:
        raise Line4Error("latitude must be from -90 to 90")
    if abs(lon_fx) > 180 * FX:
        raise Line4Error("longitude must be from -180 to 180")
    x, y, z = lla_to_ecef_fx(lat_fx, lon_fx, alt_fx)
    try:
        return ecef_pm_to_gobbo_pm(fx_to_pm(x), fx_to_pm(y), fx_to_pm(z))
    except ValueError:
        raise Line4Error("the position is outside the datum") from None


def _depth_for(error_m: Optional[float]) -> int:
    return MAX_DEPTH if error_m is None else size_depth(error_radius_pm(error_m))


def voxel_for_error(lat: float, lon: float, alt: Optional[float], error_m: Optional[float]) -> Tuple[int, int]:
    """``(pathInt, depth)`` of a position given as numbers (section 4)."""
    g = grid_pm(lat, lon, alt)
    depth = _depth_for(error_m)
    return line3.path_int_at(*g, depth), depth


def voxel_for_text(lat_text: str, lon_text: str, alt_text: Optional[str],
                   error_text: Optional[str]) -> Tuple[int, int]:
    """``(pathInt, depth)`` of a position given as letters (section 4)."""
    g = grid_pm_text(lat_text, lon_text, alt_text)
    depth = _depth_for(None if error_text is None else decimal_float64(error_text))
    return line3.path_int_at(*g, depth), depth


# ---------------------------------------------------------------------------
# Time: nested UTC cells (spec section 5)
# ---------------------------------------------------------------------------

_TIME_RE = re.compile(
    r"\A([0-9]{4})(?:-([0-9]{2})(?:-([0-9]{2})(?:[T ]([0-9]{2})(?::([0-9]{2})(?::([0-9]{2})(?:\.([0-9]{1,15}))?)?)?(Z)?)?)?)?\Z",
    re.ASCII,
)
_FS_PER_SECOND = 10**15
_FS_PER_MS = 10**12
_UNIX_UNITS = {"s": 0, "ms": 3, "us": 6, "ns": 9, "fs": 15}


def _days_from_civil(y: int, m: int, d: int) -> int:
    y -= 1 if m <= 2 else 0
    era = y // 400
    yoe = y - era * 400
    doy = (153 * (m + (-3 if m > 2 else 9)) + 2) // 5 + d - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


def _civil_from_days(z: int) -> Tuple[int, int, int]:
    z += 719468
    era = z // 146097
    doe = z - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    d = doy - (153 * mp + 2) // 5 + 1
    m = mp + 3 if mp < 10 else mp - 9
    return yoe + era * 400 + (1 if m <= 2 else 0), m, d


def _days_in_month(y: int, m: int) -> int:
    if m == 2:
        return 29 if (y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)) else 28
    return 30 if m in (4, 6, 9, 11) else 31


@dataclass(frozen=True)
class TimeCell:
    """One UTC time cell: the whole year, month, day, hour, minute, second or decimal of a second."""

    #: The canonical text, as hashed.
    text: str
    #: 1 year, 2 month, 3 day, 4 hour, 5 minute, 6 second, 6 + n for n decimals of a second.
    level: int
    #: First instant of the cell, in femtoseconds from 1970-01-01T00:00:00 UTC.
    start_fs: int
    #: First instant after the cell, in the same count.
    end_fs: int

    @property
    def start_ms(self) -> int:
        """Whole milliseconds of the first instant (floor)."""
        return self.start_fs // _FS_PER_MS

    @property
    def start_rest_fs(self) -> int:
        """Femtoseconds of the first instant below its whole millisecond."""
        return self.start_fs - self.start_ms * _FS_PER_MS


def time_cell(text: str) -> TimeCell:
    """The time cell a text names; anything else is refused (5.1)."""
    m = _TIME_RE.match(text) if isinstance(text, str) else None
    if not m:
        raise Line4Error("not a time as this line reads it")
    ys, mos, ds, hs, mis, ss, frac, _z = m.groups()
    y = int(ys)
    mo = int(mos) if mos else 1
    d = int(ds) if ds else 1
    h = int(hs) if hs else 0
    mi = int(mis) if mis else 0
    s = int(ss) if ss else 0
    if not (1 <= mo <= 12 and 1 <= d <= _days_in_month(y, mo) and h <= 23 and mi <= 59 and s <= 59):
        raise Line4Error("not a time as this line reads it")
    level = 1 + sum(x is not None for x in (mos, ds, hs, mis, ss)) + (len(frac) if frac else 0)
    seconds = _days_from_civil(y, mo, d) * 86400 + h * 3600 + mi * 60 + s
    start = seconds * _FS_PER_SECOND + (int(frac) * 10 ** (15 - len(frac)) if frac else 0)
    if level == 1:
        end = _days_from_civil(y + 1, 1, 1) * 86400 * _FS_PER_SECOND
    elif level == 2:
        ny, nm = (y + 1, 1) if mo == 12 else (y, mo + 1)
        end = _days_from_civil(ny, nm, 1) * 86400 * _FS_PER_SECOND
    else:
        span = {3: 86400 * _FS_PER_SECOND, 4: 3600 * _FS_PER_SECOND, 5: 60 * _FS_PER_SECOND}.get(
            level, 10 ** (15 - (level - 6)))
        end = start + span
    canonical = ys
    if mos:
        canonical += "-" + mos
    if ds:
        canonical += "-" + ds
    if hs:
        canonical += "T" + hs
    if mis:
        canonical += ":" + mis
    if ss:
        canonical += ":" + ss
    if frac:
        canonical += "." + frac
    return TimeCell(text=canonical, level=level, start_fs=start, end_fs=end)


def time_cell_from_unix(count: int, unit: str) -> TimeCell:
    """The time cell of a Unix count in a stated unit: s, ms, us, ns or fs (5.2)."""
    if isinstance(count, bool) or not isinstance(count, int):
        raise Line4Error("a Unix count must be a whole number")
    if unit not in _UNIX_UNITS:
        raise Line4Error("the unit of a Unix count must be s, ms, us, ns or fs")
    n = _UNIX_UNITS[unit]
    seconds = count // 10**n
    frac = count - seconds * 10**n
    days = seconds // 86400
    sod = seconds - days * 86400
    y, mo, d = _civil_from_days(days)
    if not 0 <= y <= 9999:
        raise Line4Error("the year of a time must be from 0000 to 9999")
    text = "%04d-%02d-%02dT%02d:%02d:%02d" % (y, mo, d, sod // 3600, sod % 3600 // 60, sod % 60)
    if n:
        text += "." + str(frac).rjust(n, "0")
    return time_cell(text)


def time_contains(a: str, b: str) -> bool:
    """Whether time cell A contains time cell B (5.3)."""
    ca, cb = time_cell(a), time_cell(b)
    return ca.start_fs <= cb.start_fs and cb.end_fs <= ca.end_fs


# ---------------------------------------------------------------------------
# stampv:4 and factv:2 (spec sections 6 and 7)
# ---------------------------------------------------------------------------

def _text(name: str, value: Optional[str], required: bool = False) -> str:
    """Text exactly as written (6.2): well-formed, no control character, nothing changed."""
    if value is None and not required:
        return ""
    if not isinstance(value, str):
        raise Line4Error(f"{name} must be text")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise Line4Error(f"{name} is not well-formed text") from None
    if any(ord(ch) <= 0x1F or ord(ch) == 0x7F for ch in value):
        raise Line4Error(f"{name} holds a control character")
    return value


@dataclass(frozen=True)
class Stamp4:
    """Everything a producer states about one fact (spec section 6.1)."""

    path_int: int
    depth: int
    #: The time cell, as text (section 5).
    temporal: str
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
    #: Height in metres, or ``None`` for "not stated".
    alt: Optional[float] = None
    lat_text: Optional[str] = None
    lon_text: Optional[str] = None
    alt_text: Optional[str] = None
    #: Stated error of the Point, or ``None`` when none is stated.
    point_error: Optional[float] = None


def _shared_lines(s: Stamp4) -> List[str]:
    _wrap(line3._check_address, s.path_int, s.depth)
    return [
        line3._line("pathInt", str(s.path_int)),
        line3._line("depth", str(s.depth)),
        line3._line("temporal", time_cell(s.temporal).text),
        line3._line("assignment", _text("assignment", s.assignment, True)),
        line3._line("metric", _text("metric", s.metric, True)),
        line3._line("point", _text("point", s.point, True)),
    ]


def canonical_string(s: Stamp4) -> str:
    """The ``stampv:4`` canonical string (6.1)."""
    if s.fact_kind not in FACT_KINDS:
        raise Line4Error("factKind must be one of " + ", ".join(FACT_KINDS))
    if s.position_error is None:
        position_error = NOT_STATED
    else:
        error_radius_pm(s.position_error)  # finite and greater than 0
        position_error = _wrap(line3._number, "positionError", s.position_error)
    if s.point_error is not None:
        pe = s.point_error
        if isinstance(pe, bool) or not isinstance(pe, (int, float)) or not math.isfinite(float(pe)) or pe < 0:
            raise Line4Error("pointError must be finite and 0 or greater")
    lines = [STAMP_LINE_4, line3._line("datumId", DATUM_ID), line3._line("epoch", str(EPOCH_4))]
    lines += _shared_lines(s)
    lines += [
        line3._line("pointValue", _text("pointValue", s.point_value)),
        line3._line("lat", _wrap(line3._number, "lat", s.lat)),
        line3._line("lon", _wrap(line3._number, "lon", s.lon)),
        line3._line("alt", _wrap(line3._number, "alt", s.alt)),
        line3._line("latText", _text("latText", s.lat_text)),
        line3._line("lonText", _text("lonText", s.lon_text)),
        line3._line("altText", _text("altText", s.alt_text)),
        line3._line("positionError", position_error),
        line3._line("pointError", _wrap(line3._number, "pointError", s.point_error)),
        line3._line("factKind", s.fact_kind),
        line3._line("source", _text("source", s.source, True)),
        line3._line("createdAt", str(_wrap(line3._check_time, "createdAt", s.created_at_ms))),
    ]
    return "\n".join(lines)


def stamp_id(s: Stamp4) -> str:
    """The record ID: SHA-256 of the ``stampv:4`` canonical string (6.2)."""
    return hashlib.sha256(canonical_string(s).encode("utf-8")).hexdigest()


def fact_canonical_string(s: Stamp4) -> str:
    """The ``factv:2`` canonical string (section 7)."""
    return "\n".join([FACT_LINE_2, line3._line("datumId", DATUM_ID)] + _shared_lines(s))


def fact_id(s: Stamp4) -> str:
    """The fact ID: SHA-256 of the ``factv:2`` canonical string."""
    return hashlib.sha256(fact_canonical_string(s).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# The vector: stampvec:2 (spec section 9)
# ---------------------------------------------------------------------------

def vector(s: Stamp4) -> list:
    """The STAMP vector of a record of this line (``stampvec:2``).

    It is the ``stampvec:1`` vector with two differences. The time is read
    from the time cell: index 7 is the whole milliseconds of the first
    instant of the cell, index 8 the femtoseconds below them, and index 27
    the level of the cell. The letters are hashed exactly as written.
    """
    from gobbo.core.stamp_vector import StampVectorError, build_stamp_vector

    canonical_string(s)
    cell = time_cell(s.temporal)
    try:
        v = build_stamp_vector(
            path_int=s.path_int, depth=s.depth, temporal="0",
            assignment=s.assignment, metric=s.metric, point=s.point, source=s.source,
            created_at_ms=s.created_at_ms, fact_kind=s.fact_kind, point_value=s.point_value,
            lat=s.lat, lon=s.lon, alt=s.alt, point_error=s.point_error,
            position_error_m=s.position_error, text_as_written=True,
        )
    except StampVectorError as exc:
        raise Line4Error(str(exc)) from None
    v[7] = float(cell.start_ms)
    v[8] = float(cell.start_rest_fs)
    v[VECTOR_TIME_LEVEL_INDEX] = float(cell.level)
    return v


vector_sha256 = line3.vector_sha256


# ---------------------------------------------------------------------------
# Comparing two Gobbo Voxels (spec section 10)
# ---------------------------------------------------------------------------

SAME = "same"
A_HOLDS_B = "a_holds_b"
B_HOLDS_A = "b_holds_a"
APART = "apart"


@dataclass(frozen=True)
class VoxelComparison:
    """Two Gobbo Voxels side by side: the sure fact first, then the distance."""

    #: ``same``, ``a_holds_b``, ``b_holds_a`` or ``apart``.
    relation: str
    #: Centre to centre, whole picometres (rounded down).
    centre_pm: int
    #: Edge of Gobbo Voxel A, whole picometres (rounded down).
    edge_a_pm: int
    #: Edge of Gobbo Voxel B, whole picometres (rounded down).
    edge_b_pm: int


def edge_pm(depth: int) -> int:
    """The edge of a Gobbo Voxel at a depth, whole picometres rounded down (10.1)."""
    if isinstance(depth, bool) or not isinstance(depth, int) or not 0 <= depth <= MAX_DEPTH:
        raise Line4Error("depth must be a whole number from 0 to 60")
    return ROOT_PICOMETERS >> depth


def _centre_units(path_int: int, depth: int) -> Tuple[int, int, int]:
    """The centre of a Gobbo Voxel on each axis, counted in 2^61 parts of the datum edge (exact)."""
    ix = iy = iz = 0
    for level in range(depth):
        octant = (path_int >> (3 * (depth - 1 - level))) & 7
        ix, iy, iz = (ix << 1) | (octant >> 2), (iy << 1) | ((octant >> 1) & 1), (iz << 1) | (octant & 1)
    half = MAX_DEPTH - depth
    return ((2 * ix + 1) << half, (2 * iy + 1) << half, (2 * iz + 1) << half)


def compare_voxels(path_a: int, depth_a: int, path_b: int, depth_b: int) -> VoxelComparison:
    """Compare two Gobbo Voxels by whole numbers (section 10).

    Two records in the same Gobbo Voxel are at the same location. Otherwise
    the distance is centre to centre, and each Gobbo Voxel's edge says how
    far its own fact may sit from its centre. Nothing else is worked out
    here: the spread is for analysis above the datum.
    """
    _wrap(line3._check_address, path_a, depth_a)
    _wrap(line3._check_address, path_b, depth_b)
    if (path_a, depth_a) == (path_b, depth_b):
        relation = SAME
    elif line3.voxel_contains(path_a, depth_a, path_b, depth_b):
        relation = A_HOLDS_B
    elif line3.voxel_contains(path_b, depth_b, path_a, depth_a):
        relation = B_HOLDS_A
    else:
        relation = APART
    c_a, c_b = _centre_units(path_a, depth_a), _centre_units(path_b, depth_b)
    squared = sum((c_b[i] - c_a[i]) ** 2 for i in range(3))
    centre = isqrt((squared * ROOT_PICOMETERS * ROOT_PICOMETERS) >> 122)
    return VoxelComparison(relation, centre, edge_pm(depth_a), edge_pm(depth_b))


# ---------------------------------------------------------------------------
# Making a record (spec section 8)
# ---------------------------------------------------------------------------

format_address = line3.format_address


def parse_address(text: str) -> Tuple[int, int]:
    """``(pathInt, depth)`` of a written address; anything invalid is refused."""
    return _wrap(line3.parse_address, text)


@dataclass(frozen=True)
class Record4:
    """One fact with its identities: what a producer stores and sends."""

    stamp: Stamp4
    #: The record ID (``stampv:4``).
    stamp_id: str
    #: The fact ID (``factv:2``).
    fact_id: str
    #: The written address of the Gobbo Voxel (``gv1``).
    address: str

    def to_dict(self) -> dict:
        """The record as JSON members (spec section 8); absent members are left out."""
        s = self.stamp
        out = {
            "stampLine": STAMP_LINE_4,
            "epoch": EPOCH_4,
            "pathInt": str(s.path_int),
            "depth": s.depth,
            "temporal": s.temporal,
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
    *,
    time: str,
    assignment: str,
    metric: str,
    point,
    source: str,
    created_at_ms: int,
    fact_kind: str,
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    alt: Optional[float] = None,
    lat_text: Optional[str] = None,
    lon_text: Optional[str] = None,
    alt_text: Optional[str] = None,
    position_error: Optional[float] = None,
    position_error_text: Optional[str] = None,
    point_error: Optional[float] = None,
    point_value: Optional[str] = None,
) -> Record4:
    """A record of the size line from what a producer states (section 8).

    The position is given either as numbers (``lat``, ``lon`` and, when it is
    stated, ``alt``) or as letters (``lat_text``, ``lon_text`` and, when it is
    stated, ``alt_text``), never both. The position error is a number or a
    decimal text, or neither when none was recorded. ``point`` is text as
    written; a whole number is written as its digits and a float64 by the
    number rule (6.3).
    """
    if isinstance(point, bool):
        raise Line4Error("point must be text or a number")
    if isinstance(point, int):
        point = str(point)
    elif isinstance(point, float):
        point = _wrap(line3._number, "point", point)
    numbers = lat is not None or lon is not None or alt is not None
    letters = lat_text is not None or lon_text is not None or alt_text is not None
    if numbers == letters:
        raise Line4Error("the position is given as numbers or as letters, one of the two")
    if position_error is not None and position_error_text is not None:
        raise Line4Error("the position error is given as a number or as letters, not both")
    error = decimal_float64(position_error_text) if position_error_text is not None else position_error
    if error is not None:
        error_radius_pm(error)
        error = float(error)
    if letters:
        if lat_text is None or lon_text is None:
            raise Line4Error("latitude and longitude are both needed")
        g = grid_pm_text(lat_text, lon_text, alt_text)
        lat, lon = decimal_float64(lat_text), decimal_float64(lon_text)
        alt = None if alt_text is None else decimal_float64(alt_text)
    else:
        if lat is None or lon is None:
            raise Line4Error("latitude and longitude are both needed")
        g = grid_pm(lat, lon, alt)
        lat, lon = float(lat), float(lon)
        alt = None if alt is None else float(alt)
    depth = _depth_for(error)
    path_int = line3.path_int_at(*g, depth)
    stamp = Stamp4(
        path_int=path_int, depth=depth, temporal=time_cell(time).text, assignment=assignment, metric=metric,
        point=point, source=source, created_at_ms=created_at_ms, fact_kind=fact_kind,
        position_error=error, point_value=point_value, lat=lat, lon=lon, alt=alt,
        lat_text=lat_text, lon_text=lon_text, alt_text=alt_text,
        point_error=None if point_error is None else float(point_error),
    )
    return Record4(stamp=stamp, stamp_id=stamp_id(stamp), fact_id=fact_id(stamp),
                   address=format_address(path_int, depth))


# ---------------------------------------------------------------------------
# A table (spec section 11)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TableResult:
    """What a table gives: its records in order, and every row it refused with the reason."""

    records: List[Record4]
    #: ``(row number from 0, reason)`` for every refused row.
    refused: List[Tuple[int, str]]


def records_from_table(
    header: Sequence[str],
    rows: Sequence[Sequence[str]],
    *,
    lat: str,
    lon: str,
    time: str,
    assignment: str,
    source: str,
    created_at_ms: int,
    fact_kind: str,
    height: Optional[str] = None,
    error: Optional[str] = None,
    metrics: Optional[Sequence[str]] = None,
) -> TableResult:
    """One record for every value cell of a table of letters (section 11).

    ``lat``, ``lon``, ``time``, ``assignment`` and, when the table has them,
    ``height`` and ``error`` name columns by their header text. ``metrics``
    names the value columns; left out, every other column is one. A cell is
    read exactly as written; an empty cell states nothing.
    """
    names = list(header)
    for n in names:
        _text("a header cell", n, True)
    if len(set(names)) != len(names):
        raise Line4Error("two columns have the same header")
    roles = [lat, lon, time, assignment] + [c for c in (height, error) if c is not None]
    if len(set(roles)) != len(roles):
        raise Line4Error("one column is named for two roles")
    for name in roles + list(metrics or []):
        if name not in names:
            raise Line4Error("the table has no column with the header " + repr(name))
    value_names = list(metrics) if metrics is not None else [n for n in names if n not in roles]
    if len(set(value_names)) != len(value_names) or any(n in roles for n in value_names):
        raise Line4Error("a value column is named twice or is also a role")
    _text("source", source, True)
    _wrap(line3._check_time, "createdAt", created_at_ms)
    if fact_kind not in FACT_KINDS:
        raise Line4Error("factKind must be one of " + ", ".join(FACT_KINDS))
    at = {n: i for i, n in enumerate(names)}
    records: List[Record4] = []
    refused: List[Tuple[int, str]] = []
    for index, row in enumerate(rows):
        try:
            if len(row) != len(names) or any(not isinstance(c, str) for c in row):
                raise Line4Error("the row does not have one text cell for every column")
            for role in (lat, lon, time, assignment):
                if row[at[role]] == "":
                    raise Line4Error("the cell under " + repr(role) + " is empty")

            def made(metric: str, point: str) -> Record4:
                return make_record(
                    lat_text=row[at[lat]], lon_text=row[at[lon]],
                    alt_text=(row[at[height]] or None) if height is not None else None,
                    position_error_text=(row[at[error]] or None) if error is not None else None,
                    time=row[at[time]], assignment=row[at[assignment]], metric=metric, point=point,
                    source=source, created_at_ms=created_at_ms, fact_kind=fact_kind,
                )

            made("", "")  # the place, the time and the Assignment of the row are valid, whatever its values
            records.extend([made(name, row[at[name]]) for name in value_names if row[at[name]] != ""])
        except Line4Error as exc:
            refused.append((index, str(exc)))
    return TableResult(records=records, refused=refused)
