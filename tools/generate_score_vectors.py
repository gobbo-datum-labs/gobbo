# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""Generate conformance/estamp-score-vectors.json from the Python reference.

Run by hand only when the scoring rules are intentionally extended:
    PYTHONPATH=. python tools/generate_score_vectors.py
Tests never regenerate the file.
"""

import json
from pathlib import Path

import gobbo
from gobbo.core.stamp_canonical import js_number_string

OUT = Path(__file__).resolve().parents[1] / "conformance" / "estamp-score-vectors.json"
VALID = 1797562800000
PLACE = dict(lat=13.4834, lon=144.7967, alt=10668.0)


def rec(r):
    return {
        "pathInt": r.path_int, "depth": r.depth, "temporalMs": r.temporal_ms,
        "assignment": r.assignment, "metric": r.metric, "point": r.point,
        "pointUnit": r.point_unit, "pointError": r.point_error, "source": r.source,
        "createdAtMs": r.created_at_ms, "factKind": r.fact_kind, "stampId": r.stamp_id,
    }


def pair(fp, fe, op, oe, lead_ms=3_600_000, f_depth=22, o_depth=22, o_dt=0, unit="kt", o_over=None):
    f = gobbo.create_estamp(valid_at=VALID, issued_at=VALID - lead_ms, assignment="callsign:GDL1",
                            metric="ground_speed", point=fp, point_error=fe, point_unit=unit,
                            source="gdl.forecast", depth=f_depth, **PLACE)
    kw = dict(temporal=VALID + o_dt, assignment="callsign:GDL1", metric="ground_speed", point=op,
              point_error=oe, point_unit=unit, source="adsb.lol", created_at=VALID + 1000,
              depth=o_depth, **PLACE)
    kw.update(o_over or {})
    return f, gobbo.create_stamp(**kw)


def num(x):
    return None if x is None else js_number_string(x)


CASES = [
    ("within-error", pair(450, 5, 452, 3), 0),
    ("outside-error", pair(450, 5, 470, 3), 0),
    ("exact-hit", pair(450, 5, 450, 3), 0),
    ("forecast-error-only", pair(450, 5, 446, None), 0),
    ("no-errors", pair(450, None, 452, None), 0),
    ("negative-error-value", pair(450, 2, 441.5, 1.5, lead_ms=900_000), 0),
    ("coarser-forecast-voxel", pair(450, 5, 452, 3, f_depth=18), 0),
    ("time-tolerance", pair(450, 5, 452, 3, o_dt=500), 1000),
]
REJECTED = [
    ("metric-differs", pair(450, 5, 452, 3, o_over=dict(metric="altitude")), 0),
    ("unit-differs", pair(450, 5, 452, 3, o_over=dict(point_unit="km/h")), 0),
    ("time-differs", pair(450, 5, 452, 3, o_dt=60_000), 0),
    ("different-voxel", pair(450, 5, 452, 3, o_over=dict(lat=-33.865, lon=151.209)), 0),
    ("string-point", pair(450, 5, 452, 3, o_over=dict(point="fast")), 0),
]


def main():
    cases = []
    for name, (f, o), tol in CASES:
        s = gobbo.score_estamp(f, o, time_tolerance_ms=tol)
        cases.append({
            "name": name, "estamp": rec(f), "observed": rec(o), "timeToleranceMs": tol,
            "expected": {
                "error": num(s.error), "absError": num(s.abs_error), "leadTimeS": num(s.lead_time_s),
                "combinedSigma": num(s.combined_sigma), "z": num(s.z), "withinError": s.within_error,
                "commonPathInt": s.common_path_int, "commonDepth": s.common_depth,
                "sentence": s.sentence,
            },
        })
    rejected = []
    for name, (f, o), tol in REJECTED:
        try:
            gobbo.score_estamp(f, o, time_tolerance_ms=tol)
        except gobbo.EStampError:
            rejected.append({"name": name, "estamp": rec(f), "observed": rec(o), "timeToleranceMs": tol})
            continue
        raise SystemExit(f"{name} was not rejected")
    doc = {
        "_readme": "E-STAMP scoring conformance vectors (spec/STAMP.md section 5). Numbers in 'expected' are strings in the frozen ECMAScript number format; compare after formatting your float64 result the same way. Every pair under 'rejected' must be refused. Do not regenerate in tests.",
        "cases": cases,
        "rejected": rejected,
    }
    OUT.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT} ({len(cases)} cases, {len(rejected)} rejected)")


if __name__ == "__main__":
    main()
