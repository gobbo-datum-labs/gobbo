# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""Give-to-get: share STAMPs without giving away exactly where you are.

A contributor shares what they measured; the place is rounded to a coarse
Gobbo Voxel first, so the shared STAMP says "somewhere in this voxel" and
nothing finer. The contributor's name travels in every STAMP as its source,
so credit follows the data wherever it goes.

- :func:`coarsen_stamp`: re-mint one STAMP at a coarser Gobbo Voxel
- :func:`prepare_contribution`: coarsen a batch and put the contributor's
  name on it, ready to send

Pure standard library. Nothing is sent anywhere by this module.
"""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any, Dict, Iterable, List, Optional

from gobbo.core.constants import ROOT_METERS
from gobbo.core.create_stamp import GobboStampRecord, create_stamp
from gobbo.core.gobbo import gobbo_to_lla
from gobbo.core.stamp_sentence import TENSE_FUTURE, TENSE_PRESENT, build_stamp_sentence
from gobbo.core.stamp_models import FACT_KIND_ESTIMATE

#: Default privacy floor: no shared voxel smaller than about 1.9 km on a side.
DEFAULT_MIN_EDGE_M = 1000.0

__all__ = [
    "DEFAULT_MIN_EDGE_M",
    "voxel_edge_m",
    "depth_for_min_edge",
    "coarsen_stamp",
    "prepare_contribution",
]


def voxel_edge_m(depth: int) -> float:
    """Edge length in metres of a Gobbo Voxel at ``depth``."""
    return ROOT_METERS / (2 ** depth)


def depth_for_min_edge(min_edge_m: float) -> int:
    """Deepest depth whose Gobbo Voxel edge is at least ``min_edge_m``."""
    if not math.isfinite(min_edge_m) or min_edge_m <= 0:
        raise ValueError("min_edge_m must be a positive number of metres")
    depth = int(math.floor(math.log2(ROOT_METERS / min_edge_m)))
    return max(0, depth)


def coarsen_stamp(
    stamp: GobboStampRecord,
    *,
    depth: Optional[int] = None,
    min_edge_m: Optional[float] = None,
    source: Optional[str] = None,
) -> GobboStampRecord:
    """Re-mint ``stamp`` at a coarser Gobbo Voxel so the exact place is not shared.

    Give ``depth`` or ``min_edge_m`` (default: :data:`DEFAULT_MIN_EDGE_M`).
    The new STAMP's place is the coarse voxel and its latitude, longitude and
    altitude are that voxel's centre; the original coordinates are not kept
    anywhere in it. Its ``position_error_m`` is the voxel's half-diagonal.
    The time, subject, metric, value, unit and error are unchanged. It has a
    new ``stamp_id``, because it is a different, coarser fact.

    A STAMP that is already at or above the requested size is re-minted at its
    own depth, still with its coordinates replaced by the voxel centre.
    """
    if depth is not None and min_edge_m is not None:
        raise ValueError("pass depth OR min_edge_m, not both")
    if depth is None:
        depth = depth_for_min_edge(DEFAULT_MIN_EDGE_M if min_edge_m is None else min_edge_m)
    if depth < 0:
        raise ValueError("depth must be >= 0")
    target = min(depth, stamp.depth)
    ancestor = int(stamp.path_int) >> (3 * (stamp.depth - target))
    lat, lon, alt = gobbo_to_lla(ancestor, target)
    coarse = create_stamp(
        lat=lat,
        lon=lon,
        alt=alt,
        temporal=stamp.temporal,
        assignment=stamp.assignment,
        metric=stamp.metric,
        point=stamp.point,
        depth=target,
        point_value=stamp.point_value,
        point_unit=stamp.point_unit,
        point_error=stamp.point_error,
        source=source if source is not None else stamp.source,
        created_at=stamp.created_at_ms,
        fact_kind=stamp.fact_kind,
    )
    if int(coarse.path_int) != ancestor:
        raise RuntimeError("coarse voxel centre did not encode back to the same voxel")
    updates: Dict[str, Any] = {
        "position_error_m": voxel_edge_m(target) * math.sqrt(3.0) / 2.0,
        "issued_at_ms": stamp.issued_at_ms,
    }
    if stamp.fact_kind == FACT_KIND_ESTIMATE:
        updates["sentence"] = build_stamp_sentence(
            depth=coarse.depth,
            time=coarse.temporal,
            assignment=coarse.assignment,
            metric=coarse.metric,
            point=coarse.point,
            path_oct=coarse.path_oct,
            path_int=coarse.path_int,
            point_unit=coarse.point_unit,
            point_error=coarse.point_error,
            source=coarse.source,
            tense=TENSE_FUTURE,
            issued_at=stamp.issued_at_ms if stamp.issued_at_ms is not None else stamp.created_at_ms,
        )
    return replace(coarse, **updates)


def prepare_contribution(
    stamps: Iterable[GobboStampRecord],
    *,
    contributor: str,
    min_edge_m: float = DEFAULT_MIN_EDGE_M,
    licence: str = "CC-BY-4.0",
) -> Dict[str, Any]:
    """Coarsen a batch and put the contributor's name on it.

    Every STAMP is re-minted with :func:`coarsen_stamp` at ``min_edge_m`` and
    with ``source`` set to ``contributor``, so each sentence ends
    ``per {contributor}``. Returns a plain dictionary ready to serialize::

        {"contributor", "licence", "minEdgeM", "depth", "stamps": [...]}

    Nothing is sent; sending is up to the caller.
    """
    name = (contributor or "").strip()
    if not name:
        raise ValueError("contributor is required: credit travels with the data")
    depth = depth_for_min_edge(min_edge_m)
    shared: List[Dict[str, Any]] = []
    for stamp in stamps:
        coarse = coarsen_stamp(stamp, depth=depth, source=name)
        shared.append(
            {
                "stampId": coarse.stamp_id,
                "pathOct": coarse.path_oct,
                "pathInt": coarse.path_int,
                "depth": coarse.depth,
                "temporal": coarse.temporal,
                "temporalMs": coarse.temporal_ms,
                "assignment": coarse.assignment,
                "metric": coarse.metric,
                "point": coarse.point,
                "pointValue": coarse.point_value,
                "pointUnit": coarse.point_unit,
                "pointError": coarse.point_error,
                "positionErrorM": coarse.position_error_m,
                "lat": coarse.lat,
                "lon": coarse.lon,
                "alt": coarse.alt,
                "source": coarse.source,
                "createdAtMs": coarse.created_at_ms,
                "factKind": coarse.fact_kind,
                "datumId": coarse.datum_id,
                "sentence": coarse.sentence,
            }
        )
    return {
        "contributor": name,
        "licence": licence,
        "minEdgeM": float(min_edge_m),
        "depth": depth,
        "stamps": shared,
    }
