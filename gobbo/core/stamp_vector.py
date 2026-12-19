# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""The STAMP vector: one fixed vector for one STAMP (``stampvec:1``).

Normative reference: ``spec/STAMP_VECTOR.md``. The same STAMP data gives the
same 512 numbers in every language of this SDK, on every machine, with no
model and no network. Every number is either an exact integer or a value the
record already carries, so there is no floating-point arithmetic that could
differ between platforms.

Layout (index: meaning)::

    0-5     centre of the Gobbo Voxel, ECEF: whole metres and the remaining
            picometres for x, then y, then z
    6       depth
    7       time, integer milliseconds
    8       the rest of the time below one millisecond, in femtoseconds
    9       createdAt, integer milliseconds
    10-11   the Point is a number (1 or 0), and the number
    12-13   a ± error is given (1 or 0), and the error
    14-15   a position error is given (1 or 0), and its metres
    16-21   lat, lon and alt of the producer, each as (given, value)
    22-26   fact kind, one place each
    27-31   kept at zero
    32-191  assignment, hashed text (160)
    192-351 metric, hashed text (160)
    352-415 the Point as text, hashed (64)
    416-447 unit, hashed text (32)
    448-511 source, hashed text (64)
"""

from __future__ import annotations

import hashlib
import math
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from gobbo.core.gobbo import gobbo_center_ecef_pm
from gobbo.core.stamp_canonical import normalize_string_field_v2

STAMP_VECTOR_VERSION = "stampvec:1"
STAMP_VECTOR_LENGTH = 512

#: Fact kinds in the order of their places (indices 22 to 26).
STAMP_VECTOR_FACT_KINDS = (
    "raw_measurement",
    "derived_measurement",
    "estimate",
    "label",
    "correction",
)

#: Hashed text blocks: (record field, first index, length).
STAMP_VECTOR_TEXT_BLOCKS = (
    ("assignment", 32, 160),
    ("metric", 192, 160),
    ("point", 352, 64),
    ("pointUnit", 416, 32),
    ("source", 448, 64),
)

_PM_PER_M = 10**12
_MAX_SAFE_INTEGER = 9007199254740991
_NUMBER_RE = re.compile(r"^[-+]?([0-9]+\.?[0-9]*|\.[0-9]+)([eE][-+]?[0-9]+)?$")

__all__ = [
    "STAMP_VECTOR_VERSION",
    "STAMP_VECTOR_LENGTH",
    "STAMP_VECTOR_FACT_KINDS",
    "STAMP_VECTOR_TEXT_BLOCKS",
    "StampVectorError",
    "build_stamp_vector",
    "stamp_vector",
    "compare_stamp_vectors",
]


class StampVectorError(ValueError):
    """The STAMP data cannot be turned into a vector (a field breaks a rule)."""


def _split_pm(pm: int) -> Tuple[float, float]:
    """Picometres as (whole metres, remaining picometres), both toward zero."""
    whole = pm // _PM_PER_M if pm >= 0 else -((-pm) // _PM_PER_M)
    return float(whole), float(pm - whole * _PM_PER_M)


def _point_number(point: str) -> Optional[float]:
    text = point.strip(" ")
    if not _NUMBER_RE.match(text):
        return None
    value = float(text)
    if not math.isfinite(value):
        return None
    return value + 0.0  # -0.0 becomes 0.0


def _split_time(temporal: str) -> Tuple[int, int]:
    """A lossless time as (integer milliseconds, femtoseconds below them).

    The same scale rule as ``stampv:2``: the digit count of the integer part
    says whether it counts seconds, milli-, micro-, nano- or femtoseconds.
    """
    digits = temporal.strip(" ").split(".")[0]
    n = len(digits)
    if n == 0 or n > 30 or any(c not in "0123456789" for c in digits):
        raise StampVectorError(f"temporal must be a non-negative integer epoch time, got {temporal!r}")
    if n >= 22:
        ms, rest = digits[:-12], int(digits[-12:])
    elif n >= 17:
        ms, rest = digits[:-6], int(digits[-6:]) * 10**6
    elif n >= 15:
        ms, rest = digits[:-3], int(digits[-3:]) * 10**9
    elif n >= 12:
        ms, rest = digits, 0
    else:
        ms, rest = digits + "000", 0
    if int(ms) > _MAX_SAFE_INTEGER:
        raise StampVectorError(f"temporal is out of range: {temporal!r}")
    return int(ms), rest


def _tokens(data: bytes) -> List[bytes]:
    """Runs of ASCII letters and digits and non-ASCII bytes, ASCII lowered."""
    out: List[bytes] = []
    cur = bytearray()
    for b in data:
        if 0x41 <= b <= 0x5A:
            cur.append(b + 0x20)
        elif 0x30 <= b <= 0x39 or 0x61 <= b <= 0x7A or b >= 0x80:
            cur.append(b)
        elif cur:
            out.append(bytes(cur))
            cur = bytearray()
    if cur:
        out.append(bytes(cur))
    return out


def _hash_text(vec: List[float], field: str, start: int, length: int, text: Optional[str],
               as_written: bool = False) -> None:
    if not text:
        return
    # ``as_written`` is the size line (spec/STAMP_LINE_4.md): the letters are
    # hashed exactly as written. Every earlier line normalises them first.
    data = (text if as_written else normalize_string_field_v2(field, text)).encode("utf-8")
    prefix = f"{STAMP_VECTOR_VERSION}|{field}|".encode("ascii")
    features = [b"=" + data] + [b"~" + t for t in _tokens(data)]
    for feature in features:
        digest = hashlib.sha256(prefix + feature).digest()
        index = int.from_bytes(digest[:4], "big") % length
        vec[start + index] += 1.0 if digest[4] % 2 == 0 else -1.0


def _optional_number(name: str, value: Optional[float], non_negative: bool) -> Optional[float]:
    if value is None:
        return None
    v = float(value)
    if not math.isfinite(v) or (non_negative and v < 0):
        rule = "a finite number >= 0" if non_negative else "a finite number"
        raise StampVectorError(f"{name} must be {rule}, got {value!r}")
    return v + 0.0


def build_stamp_vector(
    *,
    path_int: Union[int, str],
    depth: int,
    temporal: Union[int, str],
    assignment: str,
    metric: str,
    point: str,
    source: str = "",
    created_at_ms: int,
    fact_kind: str = "raw_measurement",
    point_value: Optional[str] = None,
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    alt: Optional[float] = None,
    point_unit: Optional[str] = None,
    point_error: Optional[float] = None,
    position_error_m: Optional[float] = None,
    text_as_written: bool = False,
) -> List[float]:
    """The STAMP vector (``stampvec:1``) from the fields of a STAMP record.

    ``text_as_written`` is used only by the size line (``stampvec:2``).
    """
    try:
        path = int(path_int)
    except (TypeError, ValueError):
        raise StampVectorError(f"path_int is not an integer: {path_int!r}") from None
    if isinstance(depth, bool) or not isinstance(depth, int) or not 0 <= depth <= 60:
        raise StampVectorError(f"depth must be an integer 0 to 60, got {depth!r}")
    if path < 0 or path >= 8**depth:
        raise StampVectorError(f"path_int {path} is outside depth {depth}")
    temporal_ms, temporal_rest_fs = _split_time(str(temporal))
    created = int(created_at_ms)
    if created < 0 or created > _MAX_SAFE_INTEGER:
        raise StampVectorError(f"created_at_ms is out of range: {created_at_ms!r}")
    if fact_kind not in STAMP_VECTOR_FACT_KINDS:
        raise StampVectorError(f"fact_kind {fact_kind!r} is not one of {STAMP_VECTOR_FACT_KINDS}")

    vec = [0.0] * STAMP_VECTOR_LENGTH
    for axis, pm in enumerate(gobbo_center_ecef_pm(path, depth)):
        vec[2 * axis], vec[2 * axis + 1] = _split_pm(pm)
    vec[6] = float(depth)
    vec[7] = float(temporal_ms)
    vec[8] = float(temporal_rest_fs)
    vec[9] = float(created)

    point_str = str(point)
    number = _point_number(point_str)
    if number is not None:
        vec[10], vec[11] = 1.0, number
    pairs = (
        (12, _optional_number("point_error", point_error, True)),
        (14, _optional_number("position_error_m", position_error_m, True)),
        (16, _optional_number("lat", lat, False)),
        (18, _optional_number("lon", lon, False)),
        (20, _optional_number("alt", alt, False)),
    )
    for index, value in pairs:
        if value is not None:
            vec[index], vec[index + 1] = 1.0, value
    vec[22 + STAMP_VECTOR_FACT_KINDS.index(fact_kind)] = 1.0

    texts: Dict[str, Optional[str]] = {
        "assignment": assignment,
        "metric": metric,
        "point": point_value if point_value else point_str,
        "pointUnit": point_unit,
        "source": source,
    }
    try:
        for field, start, length in STAMP_VECTOR_TEXT_BLOCKS:
            _hash_text(vec, field, start, length, texts[field], text_as_written)
    except ValueError as exc:
        raise StampVectorError(str(exc)) from None
    return vec


def stamp_vector(stamp: Any) -> List[float]:
    """The STAMP vector of a minted STAMP (a :class:`GobboStampRecord`)."""
    return build_stamp_vector(
        path_int=stamp.path_int,
        depth=stamp.depth,
        temporal=stamp.temporal,
        assignment=stamp.assignment,
        metric=stamp.metric,
        point=stamp.point,
        source=stamp.source,
        created_at_ms=stamp.created_at_ms,
        fact_kind=stamp.fact_kind,
        point_value=stamp.point_value,
        lat=stamp.lat,
        lon=stamp.lon,
        alt=stamp.alt,
        point_unit=stamp.point_unit,
        point_error=stamp.point_error,
        position_error_m=stamp.position_error_m,
    )


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def compare_stamp_vectors(a: Sequence[float], b: Sequence[float]) -> Dict[str, Any]:
    """Read two STAMP vectors side by side, from ``a`` to ``b``.

    Distance between the two Gobbo Voxel centres, the time between them, the
    difference of the two values when both are numbers, and how alike each
    text part is (1.0 is the same text, 0.0 is nothing shared).
    """
    if len(a) != STAMP_VECTOR_LENGTH or len(b) != STAMP_VECTOR_LENGTH:
        raise StampVectorError(f"a STAMP vector has {STAMP_VECTOR_LENGTH} numbers")
    delta_pm = [
        (int(b[i]) - int(a[i])) * _PM_PER_M + (int(b[i + 1]) - int(a[i + 1])) for i in (0, 2, 4)
    ]
    distance_m = math.sqrt(sum((d / 1e12) ** 2 for d in delta_pm))
    out: Dict[str, Any] = {
        "identical": list(a) == list(b),
        "distance_m": distance_m,
        "delta_t_s": (b[7] - a[7]) / 1000.0,
        "delta_point": (b[11] - a[11]) if a[10] == 1.0 and b[10] == 1.0 else None,
        "same_fact_kind": list(a[22:27]) == list(b[22:27]),
    }
    for field, start, length in STAMP_VECTOR_TEXT_BLOCKS:
        key = "unit" if field == "pointUnit" else field
        out[f"{key}_similarity"] = _cosine(a[start : start + length], b[start : start + length])
    return out
