"""
Pairwise STAMP interaction lines, Gobbo Azimuth/Tilt/D encoding, E-STAMP helpers.

Aligned with project foundation §7 and docs/GOBBO_DATUM_PAIRWISE_LINES_AND_ESTAMPS.md
(ECEF segment carrier, C(n,2) line counts, linear expectation along a segment,
parent voxel aggregation). Pure stdlib; no network or server dependencies.
"""

from __future__ import annotations

import math
from typing import Iterable, List, Optional, Sequence, Tuple

# Direction is undefined when segment length is below this (meters).
EPSILON_M = 1e-6


def pairwise_line_count(n_stamps: int) -> int:
    """Number of unordered STAMP pairs: C(n,2) = n(n-1)/2."""
    if n_stamps < 0:
        raise ValueError("n_stamps must be non-negative")
    return n_stamps * (n_stamps - 1) // 2


def new_pairwise_lines_on_stamp_append(n_stamps_before_append: int) -> int:
    """
    When a new real STAMP is added, this many new pairwise lines appear
    (edges from the new STAMP to each existing one). Equals n before append.
    Total lines go from C(n,2) to C(n+1,2) = C(n,2) + n.
    """
    if n_stamps_before_append < 0:
        raise ValueError("n_stamps_before_append must be non-negative")
    return n_stamps_before_append


def euclidean_distance_m(dx: float, dy: float, dz: float) -> float:
    """ECEF segment length D = ||(dx,dy,dz)|| in meters."""
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def gobbo_azimuth_deg(dx: float, dy: float) -> float:
    """
    Gobbo Azimuth in degrees, [0, 360), from ECEF delta: atan2(dy, -dx).
    Undefined (returns float('nan')) when dx == dy == 0.
    """
    if abs(dx) < EPSILON_M and abs(dy) < EPSILON_M:
        return float("nan")
    rad = math.atan2(dy, -dx)
    deg = math.degrees(rad) % 360.0
    return deg


def gobbo_tilt_deg(dx: float, dy: float, dz: float) -> float:
    """
    Gobbo Tilt in degrees, [0, 180], from ECEF delta:
    atan2(sqrt(dx^2+dy^2), -dz). Foundation §7.
    Undefined when horizontal norm and dz are both ~0.
    """
    h = math.hypot(dx, dy)
    if h < EPSILON_M and abs(dz) < EPSILON_M:
        return float("nan")
    deg = math.degrees(math.atan2(h, -dz))
    if deg < 0:
        deg += 360.0
    # atan2(h,-dz) with h>=0 gives [0, 180] for physical tilts; clamp anyway
    return min(180.0, max(0.0, deg))


def ecef_delta_from_gobbo_az_tilt_distance(
    gobbo_azimuth_deg: float, gobbo_tilt_deg: float, distance_m: float
) -> Tuple[float, float, float]:
    """
    Reconstruct (dx, dy, dz) in meters from human triple (Az, Tilt, D),
    using the same axis conventions as foundation §7 (inverse of gobbo_*_deg).
    """
    if distance_m < 0:
        raise ValueError("distance_m must be non-negative")
    az = math.radians(gobbo_azimuth_deg % 360.0)
    tilt = math.radians(min(180.0, max(0.0, gobbo_tilt_deg)))
    h = distance_m * math.sin(tilt)
    dz = -distance_m * math.cos(tilt)
    dx = -h * math.cos(az)
    dy = h * math.sin(az)
    return (dx, dy, dz)


def gobbo_azimuth_tilt_distance_m(
    dx: float, dy: float, dz: float
) -> Tuple[float, float, float]:
    """Convenience: (gobbo_azimuth_deg, gobbo_tilt_deg, euclidean_distance_m)."""
    d = euclidean_distance_m(dx, dy, dz)
    return (gobbo_azimuth_deg(dx, dy), gobbo_tilt_deg(dx, dy, dz), d)


def ecef_offset_to_traverse_tilt_distance(
    dx: float, dy: float, dz: float
) -> Tuple[float, float, float]:
    """2TD triple (traverse_deg, tilt_deg, distance_m) with the TS reference
    conventions (``ecefOffsetToTraverseTiltDistance``): degenerate inputs
    return 0 instead of NaN — a zero-length segment is (0, 0, 0) and a purely
    vertical segment has traverse 0. Same operation order as the TS SDK so the
    golden-vector strings match at 9 decimal places.
    """
    d = math.sqrt(dx * dx + dy * dy + dz * dz)
    if d < 1e-10:
        return (0.0, 0.0, 0.0)
    tilt_rad = math.acos(max(-1.0, min(1.0, -dz / d)))
    tilt_deg = math.degrees(tilt_rad)
    h = math.sqrt(dx * dx + dy * dy)
    traverse_deg = 0.0
    if h >= 1e-10:
        traverse_deg = math.degrees(math.atan2(dy, -dx))
        if traverse_deg < 0:
            traverse_deg += 360.0
    return (traverse_deg, tilt_deg, d)


def linear_point_expected_along_segment(
    t: float, point_at_i: float, point_at_j: float
) -> float:
    """
    Linear E-STAMP / expectation along the straight segment P_i -> P_j in scalar `point`:
    (1-t)*point_at_i + t*point_at_j. Convention: t=0 at i, t=1 at j.
    """
    return (1.0 - t) * point_at_i + t * point_at_j


def parent_mean_from_eight_children(values: Sequence[float]) -> float:
    """Parent voxel scalar as arithmetic mean of the eight child values (1/8 each)."""
    if len(values) != 8:
        raise ValueError("expected exactly eight child values")
    return sum(values) / 8.0


def parent_partial_mean_from_known_children(values: Iterable[Optional[float]]) -> Optional[float]:
    """
    When only some children are known, parent estimate as mean of known values
    (partial-n mean). Returns None if nothing is known.
    """
    known: List[float] = [v for v in values if v is not None]
    if not known:
        return None
    return sum(known) / len(known)


def direction_unit_ecef_or_none(
    dx: float, dy: float, dz: float
) -> Optional[Tuple[float, float, float]]:
    """Unit direction (dx,dy,dz)/D, or None if D < EPSILON_M."""
    d = euclidean_distance_m(dx, dy, dz)
    if d < EPSILON_M:
        return None
    inv = 1.0 / d
    return (dx * inv, dy * inv, dz * inv)
