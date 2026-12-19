# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""Canonical Gobbo STAMP sentence builder — frozen worldwide template.

Frozen template (spec/STAMP.md §2; the TypeScript implementation is
``buildStampSentence``)::

    At {voxel}@{depth} at {timeIso}, {assignment}'s {metric} of {value}[ ±{error}][, per {source}].

and its future tense for an E-STAMP (a forecast, ``fact_kind`` ``estimate``)::

    At {voxel}@{depth} at {timeIso}, {assignment}'s {metric} will be {value}[ ±{error}][, per {source}][, issued {issuedIso}].

- ``{voxel}``   — pathOct when available, otherwise pathInt.
- ``{timeIso}`` — ISO-8601 UTC with milliseconds (e.g. ``2026-01-01T12:00:00.000Z``).
  Unparseable time strings are used verbatim.
- ``{assignment}'s`` — possessive; assignments ending in ``s``/``S`` take a
  bare apostrophe.
- ``{value}``   — the Point, followed by a space and the unit when present.
- ``±{error}``  — the one-sigma uncertainty of the Point, in the same unit,
  formatted with the frozen ECMAScript number rule; omitted when unknown.
- ``per {source}`` — who produced the fact; omitted when no source is given.
- ``issued {issuedIso}`` — E-STAMP only: when the forecast was made.

A sentence with no error and no source is byte-identical to the original
three-part template, so every sentence written before these parts existed is
still a valid sentence.

The sentence is a derived, human/RAG-facing rendering of the S/T/A/M/P
tuple. It does NOT feed the content-addressed ``stamp_id`` hash (that is the
frozen ``stampv:2`` serialization in ``gobbo.core.stamp_canonical``).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from math import isfinite
from typing import Optional, Union

from gobbo.core.stamp_canonical import js_number_string, temporal_ms_from_temporal
from gobbo.core.stamp_models import FACT_KIND_ESTIMATE, StampFact

#: The frozen base template (present tense, no error, no source), exported for docs/tests.
STAMP_SENTENCE_TEMPLATE = "At {voxel}@{depth} at {timeIso}, {assignment}'s {metric} of {value}."

#: Full present-tense template; bracketed parts are omitted when absent.
STAMP_SENTENCE_TEMPLATE_FULL = (
    "At {voxel}@{depth} at {timeIso}, {assignment}'s {metric} of {value}"
    "[ ±{error}][, per {source}]."
)

#: Future tense (E-STAMP); bracketed parts are omitted when absent.
ESTAMP_SENTENCE_TEMPLATE = (
    "At {voxel}@{depth} at {timeIso}, {assignment}'s {metric} will be {value}"
    "[ ±{error}][, per {source}][, issued {issuedIso}]."
)

TENSE_PRESENT = "present"
TENSE_FUTURE = "future"


def possessive(assignment: str) -> str:
    """``"Iran"`` → ``"Iran's"``; trailing ``s``/``S`` → bare apostrophe."""
    s = assignment.strip()
    if not s:
        return "unknown's"
    if s.endswith("s") or s.endswith("S"):
        return f"{s}'"
    return f"{s}'s"


_EPOCH_UTC = datetime(1970, 1, 1, tzinfo=timezone.utc)


def _iso_utc_ms(dt: datetime) -> str:
    """Render like JavaScript ``Date.prototype.toISOString`` (ms + ``Z``)."""
    dt_utc = dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    ms = dt_utc.microsecond // 1000
    return dt_utc.strftime("%Y-%m-%dT%H:%M:%S") + f".{ms:03d}Z"


def format_time_phrase(temporal: Union[str, int]) -> str:
    """ISO-8601 UTC (ms precision) for parseable times; verbatim otherwise.

    Accepts ISO strings and lossless epoch integer strings (seconds through
    femtoseconds, scale detected by digit count as in ``stampv:2``).
    """
    raw = str(temporal).strip()
    epoch_ms = temporal_ms_from_temporal(raw)
    if epoch_ms is not None:
        # Whole-number time maths: a float division here can land a millisecond low.
        return _iso_utc_ms(_EPOCH_UTC + timedelta(milliseconds=epoch_ms))
    iso = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
    try:
        return _iso_utc_ms(datetime.fromisoformat(iso))
    except ValueError:
        return raw


def format_error_phrase(point_error: Optional[Union[float, int, str]]) -> str:
    """``±{error}`` with the frozen number rule, or ``""`` when unknown.

    A negative, NaN or infinite error is rejected: an uncertainty is a
    non-negative finite number.
    """
    if point_error is None or point_error == "":
        return ""
    value = float(point_error)
    if not isfinite(value) or value < 0:
        raise ValueError(f"point_error must be a finite number >= 0, got {point_error!r}")
    return f"±{js_number_string(value)}"


def assemble_stamp_sentence(
    voxel_phrase: str,
    time_phrase: str,
    assignment: str,
    metric: str,
    value_phrase: str,
    *,
    error_phrase: str = "",
    source: Optional[str] = None,
    tense: str = TENSE_PRESENT,
    issued_phrase: Optional[str] = None,
) -> str:
    """Low-level assembly from pre-formatted phrases (template exists once)."""
    m = (metric or "value").strip()
    v = str(value_phrase or "").strip() or "—"
    if tense == TENSE_PRESENT:
        verb = "of"
    elif tense == TENSE_FUTURE:
        verb = "will be"
    else:
        raise ValueError(f"tense must be {TENSE_PRESENT!r} or {TENSE_FUTURE!r}, got {tense!r}")
    out = f"At {voxel_phrase} at {time_phrase}, {possessive(assignment)} {m} {verb} {v}"
    if error_phrase:
        out += f" {error_phrase}"
    src = (source or "").strip()
    if src:
        out += f", per {src}"
    if tense == TENSE_FUTURE and issued_phrase:
        out += f", issued {issued_phrase}"
    return out + "."


def _format_value(stamp: StampFact) -> str:
    if stamp.point is not None and isfinite(stamp.point):
        return js_number_string(stamp.point)
    if stamp.point_value:
        return stamp.point_value
    return "unknown"


def build_stamp_sentence(
    *,
    depth: int,
    time: str,
    assignment: str,
    metric: str,
    point: str,
    path_oct: Optional[str] = None,
    path_int: Optional[str] = None,
    point_unit: Optional[str] = None,
    point_error: Optional[Union[float, int, str]] = None,
    source: Optional[str] = None,
    tense: str = TENSE_PRESENT,
    issued_at: Optional[Union[str, int]] = None,
) -> str:
    """Build the canonical Gobbo sentence (present tense) or its future tense.

    With only the first eight arguments this is byte-identical to the
    original template and to the TypeScript ``buildStampSentence``.
    """
    voxel_path = path_oct if path_oct else str(path_int or "0")
    voxel_phrase = f"{voxel_path}@{depth}"
    unit = (point_unit or "").strip()
    value_phrase = f"{point} {unit}" if unit else point
    issued_phrase = format_time_phrase(issued_at) if issued_at not in (None, "") else None
    return assemble_stamp_sentence(
        voxel_phrase,
        format_time_phrase(time),
        assignment,
        metric,
        value_phrase,
        error_phrase=format_error_phrase(point_error),
        source=source,
        tense=tense,
        issued_phrase=issued_phrase,
    )


def build_gobbo_sentence(stamp: StampFact) -> str:
    """Canonical sentence for a :class:`StampFact`.

    An ``estimate`` (E-STAMP) renders in the future tense; every other fact
    kind renders in the present tense.
    """
    tense = TENSE_FUTURE if stamp.fact_kind == FACT_KIND_ESTIMATE else TENSE_PRESENT
    return build_stamp_sentence(
        depth=stamp.spatial.depth,
        time=stamp.temporal,
        assignment=stamp.assignment,
        metric=stamp.metric,
        point=_format_value(stamp),
        path_oct=stamp.spatial.path_oct,
        path_int=str(stamp.spatial.path_int),
        point_unit=stamp.point_unit,
        point_error=stamp.point_error,
        source=stamp.source,
        tense=tense,
        issued_at=stamp.issued_at,
    )
