# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""E-STAMP: the future tense of a STAMP, and how it is scored.

An E-STAMP is a forecast written in exactly the same shape as the STAMP it
predicts: same Gobbo Voxel (S), same valid time (T), same subject (A), same
metric (M), a predicted value (P) with its ± error and unit, and the source
that made the forecast. Its ``fact_kind`` is ``estimate``, its ``createdAt``
is the moment it was issued, and its sentence is in the future tense::

    At 5222…@22 at 2026-12-18T03:00:00.000Z, callsign:GDL1's ground_speed will be 450 kt ±5, per gdl.forecast, issued 2026-12-18T02:00:00.000Z.

When the real STAMP arrives, :func:`score_estamp` compares the two and says
how good the forecast was. Normative description: ``spec/STAMP.md`` §4–§5.

Pure stdlib.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional, Union

from gobbo.core.create_stamp import DEFAULT_SOURCE, GobboStampRecord, create_stamp
from gobbo.core.stamp_canonical import js_number_string, temporal_ms_from_temporal
from gobbo.core.stamp_models import FACT_KIND_ESTIMATE
from gobbo.core.stamp_sentence import TENSE_FUTURE, build_stamp_sentence


class EStampError(ValueError):
    """Raised for an E-STAMP that is not a forecast, or a pair that cannot be scored."""


def create_estamp(
    *,
    lat: float,
    lon: float,
    alt: float = 0.0,
    valid_at: Union[str, int, float],
    issued_at: int,
    assignment: str,
    metric: str,
    point: Union[str, int, float],
    point_error: Optional[float] = None,
    point_unit: Optional[str] = None,
    depth: Optional[int] = None,
    precision_m: Optional[float] = None,
    point_value: Optional[str] = None,
    source: str = DEFAULT_SOURCE,
) -> GobboStampRecord:
    """Mint one E-STAMP (a forecast) in the same shape as the STAMP it predicts.

    ``valid_at`` is the time the forecast is for (the T of the predicted
    STAMP, any Unix resolution). ``issued_at`` is when the forecast was made,
    in Unix **milliseconds**; it becomes ``createdAt`` and must be earlier
    than ``valid_at`` (a forecast speaks about the future).
    """
    valid_ms = temporal_ms_from_temporal(str(valid_at))
    if valid_ms is None:
        raise EStampError(f"valid_at must be a non-negative integer epoch time, got {valid_at!r}")
    issued_ms = int(issued_at)
    if issued_ms >= valid_ms:
        raise EStampError(
            "an E-STAMP must be issued before the time it forecasts "
            f"(issued_at {issued_ms} ms >= valid_at {valid_ms} ms)"
        )
    base = create_stamp(
        lat=lat,
        lon=lon,
        alt=alt,
        temporal=valid_at,
        assignment=assignment,
        metric=metric,
        point=point,
        depth=depth,
        precision_m=precision_m,
        point_value=point_value,
        point_unit=point_unit,
        point_error=point_error,
        source=source,
        created_at=issued_ms,
        fact_kind=FACT_KIND_ESTIMATE,
    )
    sentence = build_stamp_sentence(
        depth=base.depth,
        time=base.temporal,
        assignment=base.assignment,
        metric=base.metric,
        point=base.point,
        path_oct=base.path_oct,
        path_int=base.path_int,
        point_unit=base.point_unit,
        point_error=base.point_error,
        source=base.source,
        tense=TENSE_FUTURE,
        issued_at=issued_ms,
    )
    fields = dict(base.__dict__)
    fields.update(sentence=sentence, issued_at_ms=issued_ms)
    return GobboStampRecord(**fields)


@dataclass(frozen=True)
class EStampScore:
    """How an E-STAMP compared with the real STAMP it predicted."""

    estamp_id: str
    stamp_id: str
    #: observed − forecast, in the shared unit.
    error: float
    abs_error: float
    #: Lead time: valid time − issue time, seconds.
    lead_time_s: float
    #: Combined one-sigma: sqrt(forecast_error² + observed_error²); None if neither is known.
    combined_sigma: Optional[float]
    #: error / combined_sigma; None when combined_sigma is None or 0.
    z: Optional[float]
    #: True when |error| <= combined_sigma (the forecast's ± held); None when unknown.
    within_error: Optional[bool]
    #: The voxel the two are compared in (the coarser of the two, which contains both).
    common_path_int: str
    common_depth: int
    #: One sentence describing the result.
    sentence: str


def _ancestor(path_int: int, depth: int, to_depth: int) -> int:
    return path_int >> (3 * (depth - to_depth))


def score_estamp(
    estamp: GobboStampRecord,
    observed: GobboStampRecord,
    *,
    time_tolerance_ms: int = 0,
) -> EStampScore:
    """Score an E-STAMP against the real STAMP for the same place, time, subject and metric.

    Rules (spec/STAMP.md §5):

    - the E-STAMP must have ``fact_kind`` ``estimate``; the observation must not;
    - same ``assignment`` and ``metric``; same unit when both give one;
    - valid times equal within ``time_tolerance_ms``;
    - one voxel must contain the other (compared at the coarser depth);
    - both Points must be numbers.
    """
    if estamp.fact_kind != FACT_KIND_ESTIMATE:
        raise EStampError("first argument must be an E-STAMP (fact_kind 'estimate')")
    if observed.fact_kind == FACT_KIND_ESTIMATE:
        raise EStampError("second argument must be an observation, not another E-STAMP")
    if estamp.assignment != observed.assignment:
        raise EStampError(f"assignment differs: {estamp.assignment!r} vs {observed.assignment!r}")
    if estamp.metric != observed.metric:
        raise EStampError(f"metric differs: {estamp.metric!r} vs {observed.metric!r}")
    if estamp.point_unit and observed.point_unit and estamp.point_unit != observed.point_unit:
        raise EStampError(f"unit differs: {estamp.point_unit!r} vs {observed.point_unit!r}")
    if abs(estamp.temporal_ms - observed.temporal_ms) > time_tolerance_ms:
        raise EStampError(
            f"valid times differ by {abs(estamp.temporal_ms - observed.temporal_ms)} ms "
            f"(tolerance {time_tolerance_ms} ms)"
        )
    common_depth = min(estamp.depth, observed.depth)
    a = _ancestor(int(estamp.path_int), estamp.depth, common_depth)
    b = _ancestor(int(observed.path_int), observed.depth, common_depth)
    if a != b:
        raise EStampError("the two STAMPs are in different Gobbo Voxels")
    try:
        forecast = float(estamp.point)
        actual = float(observed.point)
    except ValueError as exc:
        raise EStampError("only numeric Points can be scored") from exc
    if not (math.isfinite(forecast) and math.isfinite(actual)):
        raise EStampError("only finite Points can be scored")

    error = actual - forecast
    sigmas = [e for e in (estamp.point_error, observed.point_error) if e is not None]
    combined = math.sqrt(sum(e * e for e in sigmas)) if sigmas else None
    z = error / combined if combined else None
    within = abs(error) <= combined if combined is not None else None
    issued = estamp.issued_at_ms if estamp.issued_at_ms is not None else estamp.created_at_ms
    lead_s = (estamp.temporal_ms - issued) / 1000.0


    unit = estamp.point_unit or observed.point_unit
    u = f" {unit}" if unit else ""
    verdict = (
        "within its ±" if within else "outside its ±"
    ) if within is not None else "with no stated ±"
    sentence = (
        f"{estamp.source}'s forecast of {estamp.assignment}'s {estamp.metric} "
        f"was {js_number_string(forecast)}{u}; {observed.source} observed "
        f"{js_number_string(actual)}{u}, an error of {js_number_string(error)}{u}, "
        f"{verdict}, {js_number_string(lead_s)} s ahead."
    )
    return EStampScore(
        estamp_id=estamp.stamp_id,
        stamp_id=observed.stamp_id,
        error=error,
        abs_error=abs(error),
        lead_time_s=lead_s,
        combined_sigma=combined,
        z=z,
        within_error=within,
        common_path_int=str(a),
        common_depth=common_depth,
        sentence=sentence,
    )
