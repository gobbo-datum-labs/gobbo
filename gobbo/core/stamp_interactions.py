# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""Deterministic STAMP interaction row calculators."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional, Tuple

from gobbo.core.pairwise_stamp import (
    EPSILON_M,
    gobbo_azimuth_tilt_distance_m,
)
from gobbo.core.stamp_models import StampFact, StampInteractionRow


def _parse_time(value: str) -> datetime:
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _safe_ratio(numerator: Optional[float], denominator: float) -> Optional[float]:
    if numerator is None or abs(denominator) < EPSILON_M:
        return None
    return numerator / denominator


def compute_delta_t_seconds(anchor_temporal: str, neighbor_temporal: str) -> float:
    """Signed time delta in seconds: neighbor - anchor."""
    a = _parse_time(anchor_temporal)
    b = _parse_time(neighbor_temporal)
    return (b - a).total_seconds()


def compute_delta_v(anchor_point: Optional[float], neighbor_point: Optional[float]) -> Optional[float]:
    if anchor_point is None or neighbor_point is None:
        return None
    return neighbor_point - anchor_point


def compute_interaction_metrics(
    anchor_ecef_m: Tuple[float, float, float],
    neighbor_ecef_m: Tuple[float, float, float],
    anchor_temporal: str,
    neighbor_temporal: str,
    anchor_point: Optional[float],
    neighbor_point: Optional[float],
) -> dict:
    """Compute deterministic interaction metrics used in 9D STAMP interactions.

    Centre doctrine: ``anchor_ecef_m`` and ``neighbor_ecef_m`` MUST be each
    STAMP's Gobbo Voxel **centre** in ECEF meters — the seam point inside the
    parent where all eight children meet
    (``gobbo.core.gobbo.gobbo_center_ecef_m(path_int, depth)``) —
    voxel-to-voxel vectors are centre → centre. The only exception is a raw
    sensor sample, which is a point and uses its own position. Gobbo Azimuth /
    Tilt here are System A (global ECEF axes), with the canonical 1e-10 m
    degenerate rule (zero-length segment -> 0, 0; never NaN).
    """
    dx = neighbor_ecef_m[0] - anchor_ecef_m[0]
    dy = neighbor_ecef_m[1] - anchor_ecef_m[1]
    dz = neighbor_ecef_m[2] - anchor_ecef_m[2]

    az, tilt, distance_m = gobbo_azimuth_tilt_distance_m(dx, dy, dz)
    delta_t_s = compute_delta_t_seconds(anchor_temporal, neighbor_temporal)
    lead_lag_s = delta_t_s
    delta_v = compute_delta_v(anchor_point, neighbor_point)

    dvalue_dtime = _safe_ratio(delta_v, delta_t_s)
    dvalue_ddistance = _safe_ratio(delta_v, distance_m)
    ddistance_dtime = None if abs(delta_t_s) < EPSILON_M else distance_m / abs(delta_t_s)

    return {
        "distance_m": distance_m,
        "delta_t_s": delta_t_s,
        "lead_lag_s": lead_lag_s,
        "delta_v": delta_v,
        "dvalue_dtime": dvalue_dtime,
        "dvalue_ddistance": dvalue_ddistance,
        "ddistance_dtime": ddistance_dtime,
        "gobbo_azimuth_deg": az,
        "gobbo_tilt_deg": tilt,
    }


def build_interaction_row(
    anchor: StampFact,
    neighbor: StampFact,
    anchor_ecef_m: Tuple[float, float, float],
    neighbor_ecef_m: Tuple[float, float, float],
) -> StampInteractionRow:
    """Create one typed interaction row for anchor -> neighbor."""
    m = compute_interaction_metrics(
        anchor_ecef_m=anchor_ecef_m,
        neighbor_ecef_m=neighbor_ecef_m,
        anchor_temporal=anchor.temporal,
        neighbor_temporal=neighbor.temporal,
        anchor_point=anchor.point,
        neighbor_point=neighbor.point,
    )

    return StampInteractionRow(
        anchor_stamp_id=anchor.stamp_id,
        neighbor_stamp_id=neighbor.stamp_id,
        anchor_path_int=anchor.spatial.path_int,
        anchor_depth=anchor.spatial.depth,
        neighbor_path_int=neighbor.spatial.path_int,
        neighbor_depth=neighbor.spatial.depth,
        anchor_metric=anchor.metric,
        neighbor_metric=neighbor.metric,
        anchor_assignment=anchor.assignment,
        neighbor_assignment=neighbor.assignment,
        anchor_time=anchor.temporal,
        neighbor_time=neighbor.temporal,
        distance_m=m["distance_m"],
        delta_t_s=m["delta_t_s"],
        lead_lag_s=m["lead_lag_s"],
        delta_v=m["delta_v"],
        dvalue_dtime=m["dvalue_dtime"],
        dvalue_ddistance=m["dvalue_ddistance"],
        ddistance_dtime=m["ddistance_dtime"],
        gobbo_azimuth_deg=m["gobbo_azimuth_deg"],
        gobbo_tilt_deg=m["gobbo_tilt_deg"],
    )
