"""Canonical Gobbo STAMP sentence builder — frozen worldwide template.

Frozen template (docs/STAMP_CONCEPT.md § "Canonical Gobbo sentence"; the
reference implementation is ``buildStampSentence`` in ``lib/stamp-sentence.ts``):

    At {voxel}@{depth} at {timeIso}, {assignment}'s {metric} of {value}.

- ``{voxel}``   — pathOct when available, otherwise pathInt.
- ``{timeIso}`` — ISO-8601 UTC with milliseconds (e.g. ``2026-01-01T12:00:00.000Z``).
  Unparseable time strings are used verbatim.
- ``{assignment}'s`` — possessive; assignments ending in ``s``/``S`` take a
  bare apostrophe.
- ``{value}``   — the Point, followed by a space and the unit when present.

The sentence is a derived, human/RAG-facing rendering of the S/T/A/M/P tuple.
It does NOT feed the content-addressed ``stamp_id`` hash (that is the frozen
``stampv:2`` serialization in ``gobbo.core.stamp_canonical``).
"""

from __future__ import annotations

from datetime import datetime, timezone
from math import isfinite
from typing import Optional

from gobbo.core.stamp_canonical import temporal_ms_from_temporal
from gobbo.core.stamp_models import StampFact

#: The frozen template, exported for docs/tests.
STAMP_SENTENCE_TEMPLATE = "At {voxel}@{depth} at {timeIso}, {assignment}'s {metric} of {value}."


def possessive(assignment: str) -> str:
    """``"Iran"`` → ``"Iran's"``; trailing ``s``/``S`` → bare apostrophe."""
    s = assignment.strip()
    if not s:
        return "unknown's"
    if s.endswith("s") or s.endswith("S"):
        return f"{s}'"
    return f"{s}'s"


def _iso_utc_ms(dt: datetime) -> str:
    """Render like JavaScript ``Date.prototype.toISOString`` (ms + ``Z``)."""
    dt_utc = dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    ms = dt_utc.microsecond // 1000
    return dt_utc.strftime("%Y-%m-%dT%H:%M:%S") + f".{ms:03d}Z"


def format_time_phrase(temporal: str) -> str:
    """ISO-8601 UTC (ms precision) for parseable times; verbatim otherwise.

    Accepts ISO strings and lossless epoch integer strings (seconds through
    femtoseconds, scale detected by digit count as in ``stampv:2``).
    """
    raw = str(temporal).strip()
    epoch_ms = temporal_ms_from_temporal(raw)
    if epoch_ms is not None:
        return _iso_utc_ms(datetime.fromtimestamp(epoch_ms / 1000.0, tz=timezone.utc))
    iso = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
    try:
        return _iso_utc_ms(datetime.fromisoformat(iso))
    except ValueError:
        return raw


def assemble_stamp_sentence(
    voxel_phrase: str,
    time_phrase: str,
    assignment: str,
    metric: str,
    value_phrase: str,
) -> str:
    """Low-level assembly from pre-formatted phrases (template exists once)."""
    m = (metric or "value").strip()
    v = str(value_phrase or "").strip() or "—"
    return f"At {voxel_phrase} at {time_phrase}, {possessive(assignment)} {m} of {v}."


def _format_value(stamp: StampFact) -> str:
    if stamp.point is not None and isfinite(stamp.point):
        return format(stamp.point, ".15g")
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
) -> str:
    """Build the canonical Gobbo sentence — parity port of the TS reference."""
    voxel_path = path_oct if path_oct else str(path_int or "0")
    voxel_phrase = f"{voxel_path}@{depth}"
    unit = (point_unit or "").strip()
    value_phrase = f"{point} {unit}" if unit else point
    return assemble_stamp_sentence(
        voxel_phrase, format_time_phrase(time), assignment, metric, value_phrase
    )


def build_gobbo_sentence(stamp: StampFact) -> str:
    """Canonical sentence for a :class:`StampFact` (frozen template)."""
    return build_stamp_sentence(
        depth=stamp.spatial.depth,
        time=stamp.temporal,
        assignment=stamp.assignment,
        metric=stamp.metric,
        point=_format_value(stamp),
        path_oct=stamp.spatial.path_oct,
        path_int=str(stamp.spatial.path_int),
    )
