# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""One-call STAMP minting: LLA → voxel → stampv:2 id → canonical sentence.

Parity port of ``createStamp`` in the reference TypeScript SDK
(``ts/src/collection.ts``), adapted to the Python
SDK's explicit depth / Sphere-in-Voxel controls. Normative references:
``spec/STAMP.md`` and ``spec/STAMP_CANONICAL_V2.md``.
"""

from __future__ import annotations

import time as _time
from dataclasses import dataclass
from numbers import Real
from typing import Optional, Union

from gobbo.core.gobbo import (
    gobbo_depth_for_precision_lla,
    gobbo_from_lla,
    path_int_to_path_oct,
)
from gobbo.core.stamp_canonical import (
    CanonicalStampInputV2,
    StampCanonicalV2Error,
    compute_stamp_id_v2,
    js_number_string,
    normalize_string_field_v2,
    temporal_ms_from_temporal,
)
from gobbo.core.stamp_models import ALLOWED_FACT_KINDS, DEFAULT_FACT_KIND
from gobbo.core.stamp_sentence import build_stamp_sentence, format_error_phrase
from gobbo.core.stamp_vector import stamp_vector

DATUM_ID = "gobbo:v1"
DEFAULT_DEPTH = 30
DEFAULT_SOURCE = "gobbo-python-sdk"


@dataclass(frozen=True)
class GobboStampRecord:
    """An immutable minted STAMP: the 5-tuple plus identity and rendering."""

    path_oct: str
    path_int: str
    depth: int
    temporal: str
    temporal_ms: int
    assignment: str
    metric: str
    point: str
    point_value: Optional[str]
    lat: float
    lon: float
    alt: float
    source: str
    created_at_ms: int
    fact_kind: str
    datum_id: str
    #: Content-addressed SHA-256 of the frozen stampv:2 canonical bytes.
    stamp_id: str
    #: Frozen worldwide sentence rendering (derived; not part of the hash).
    sentence: str
    #: Unit of ``point`` and ``point_error`` (not hashed).
    point_unit: Optional[str] = None
    #: One-sigma (±) uncertainty of ``point`` in ``point_unit`` (not hashed).
    point_error: Optional[float] = None
    #: Position uncertainty radius in metres that chose the depth, when given.
    position_error_m: Optional[float] = None
    #: E-STAMP only: when the forecast was issued (equals ``created_at_ms``).
    issued_at_ms: Optional[int] = None

    @property
    def vector(self) -> "list[float]":
        """The STAMP vector (``stampvec:1``): 512 numbers, the same for the
        same STAMP data in every language (spec/STAMP_VECTOR.md)."""
        return stamp_vector(self)


def create_stamp(
    *,
    lat: float,
    lon: float,
    alt: float = 0.0,
    temporal: Union[str, int, float],
    assignment: str,
    metric: str,
    point: Union[str, int, float],
    depth: Optional[int] = None,
    precision_m: Optional[float] = None,
    point_value: Optional[str] = None,
    point_unit: Optional[str] = None,
    point_error: Optional[float] = None,
    source: str = DEFAULT_SOURCE,
    created_at: Optional[int] = None,
    fact_kind: str = DEFAULT_FACT_KIND,
) -> GobboStampRecord:
    """Mint one immutable STAMP fact.

    Spatial identity comes from the exact identity-epoch-v2 pipeline:

    - ``depth=N`` encodes at a fixed octree depth;
    - ``precision_m=R`` lets the Sphere-in-Voxel rule pick the deepest depth
      whose voxel fully contains the uncertainty sphere of radius ``R`` m;
    - neither → ``DEFAULT_DEPTH`` (30, ~93 cm cells).

    ``temporal`` is the lossless event time (Unix seconds/ms/µs/ns/fs integer
    or integer string; scale detected by digit count). The hashed temporal is
    that value floored to integer milliseconds, per the frozen stampv:2 rule.
    ``created_at`` is the record-generation time in epoch **milliseconds**
    (defaults to now) — distinct from ``temporal``.

    ``point_unit`` and ``point_error`` (one-sigma, same unit) travel with the
    record and appear in the sentence (``452 kt ±3``); ``source`` appears as
    ``per {source}``. None of the three changes how ``stamp_id`` is hashed
    beyond ``source``, which ``stampv:2`` already hashes.
    """
    if depth is not None and precision_m is not None:
        raise ValueError("create_stamp: pass depth OR precision_m, not both")
    if fact_kind not in ALLOWED_FACT_KINDS:
        raise ValueError(
            f"create_stamp: fact_kind {fact_kind!r} not in {sorted(ALLOWED_FACT_KINDS)}"
        )

    if precision_m is not None:
        # Sphere-in-Voxel law (identity epoch v2): deepest depth whose voxel
        # fully contains the uncertainty sphere (1.15 margin), spec §9.
        target_depth = gobbo_depth_for_precision_lla(lat, lon, alt, precision_m)
    else:
        target_depth = depth if depth is not None else DEFAULT_DEPTH
    path_int, used_depth = gobbo_from_lla(lat, lon, alt, depth=target_depth)
    path_int_str = str(path_int)
    path_oct = path_int_to_path_oct(path_int, used_depth)

    temporal_str = str(temporal)
    temporal_ms = temporal_ms_from_temporal(temporal_str)
    if temporal_ms is None:
        raise StampCanonicalV2Error(
            f"create_stamp: temporal must be a non-negative integer epoch time, got {temporal!r}"
        )

    # Numeric points use the frozen ECMAScript number rule so every platform
    # hashes identical bytes for the identical value (100.0 -> "100").
    if isinstance(point, bool):
        raise ValueError("create_stamp: point must be a number or string")
    point_str = js_number_string(float(point)) if isinstance(point, Real) else str(point)
    point_value_str = point_value if point_value is not None else point_str

    created_at_ms = int(created_at) if created_at is not None else int(_time.time() * 1000)

    stamp_id = compute_stamp_id_v2(
        CanonicalStampInputV2(
            path_int=path_int_str,
            depth=used_depth,
            temporal_ms=temporal_ms,
            assignment=assignment,
            metric=metric,
            point=point_str,
            source=source,
            created_at_ms=created_at_ms,
            path_oct=path_oct,
            point_value=point_value_str,
            lat=float(lat),
            lon=float(lon),
            alt=float(alt),
        )
    )

    unit = point_unit.strip() if point_unit and point_unit.strip() else None
    if unit is not None:
        normalize_string_field_v2("point_unit", unit)
    error = None
    if point_error is not None:
        error = float(point_error)
        format_error_phrase(error)  # validates: finite and >= 0

    sentence = build_stamp_sentence(
        depth=used_depth,
        time=temporal_str,
        assignment=assignment,
        metric=metric,
        point=point_str,
        path_oct=path_oct,
        path_int=path_int_str,
        point_unit=unit,
        point_error=error,
        source=source,
    )

    return GobboStampRecord(
        path_oct=path_oct,
        path_int=path_int_str,
        depth=used_depth,
        temporal=temporal_str,
        temporal_ms=temporal_ms,
        assignment=assignment,
        metric=metric,
        point=point_str,
        point_value=point_value_str,
        lat=float(lat),
        lon=float(lon),
        alt=float(alt),
        source=source,
        created_at_ms=created_at_ms,
        fact_kind=fact_kind,
        datum_id=DATUM_ID,
        stamp_id=stamp_id,
        sentence=sentence,
        point_unit=unit,
        point_error=error,
        position_error_m=float(precision_m) if precision_m is not None else None,
    )
