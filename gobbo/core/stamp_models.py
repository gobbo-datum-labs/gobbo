"""Typed STAMP models for deterministic Gobbo workflows."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

# B.12 — must match `lib/stamp-canonical.ts` and `db/schema/stamps-schema.ts` fact_kind enum.
FACT_KIND_RAW_MEASUREMENT = "raw_measurement"
FACT_KIND_DERIVED_MEASUREMENT = "derived_measurement"
FACT_KIND_ESTIMATE = "estimate"
FACT_KIND_LABEL = "label"
FACT_KIND_CORRECTION = "correction"
ALLOWED_FACT_KINDS = frozenset(
    {
        FACT_KIND_RAW_MEASUREMENT,
        FACT_KIND_DERIVED_MEASUREMENT,
        FACT_KIND_ESTIMATE,
        FACT_KIND_LABEL,
        FACT_KIND_CORRECTION,
    }
)
DEFAULT_FACT_KIND = FACT_KIND_RAW_MEASUREMENT


@dataclass(frozen=True)
class StampSpatial:
    """Canonical spatial identity for one STAMP fact."""

    path_int: int
    depth: int
    path_oct: Optional[str] = None


@dataclass(frozen=True)
class StampFact:
    """Canonical STAMP shape used by sentence and interaction helpers.

    This keeps the SDK contract explicit without requiring any database dependency.
    """

    spatial: StampSpatial
    temporal: str
    assignment: str
    metric: str
    point: Optional[float] = None
    point_value: Optional[str] = None
    stamp_id: Optional[str] = None
    fact_kind: str = DEFAULT_FACT_KIND
    source_refs: Optional[str] = None


@dataclass(frozen=True)
class StampInteractionRow:
    """Deterministic pairwise interaction features for one anchor->neighbor pair."""

    anchor_stamp_id: Optional[str]
    neighbor_stamp_id: Optional[str]
    anchor_path_int: int
    anchor_depth: int
    neighbor_path_int: int
    neighbor_depth: int
    anchor_metric: str
    neighbor_metric: str
    anchor_assignment: str
    neighbor_assignment: str
    anchor_time: str
    neighbor_time: str
    distance_m: float
    delta_t_s: float
    lead_lag_s: float
    delta_v: Optional[float]
    dvalue_dtime: Optional[float]
    dvalue_ddistance: Optional[float]
    ddistance_dtime: Optional[float]
    gobbo_azimuth_deg: float
    gobbo_tilt_deg: float
