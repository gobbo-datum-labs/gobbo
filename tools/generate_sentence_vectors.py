# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""Generate conformance/stamp-sentence-vectors.json from the Python reference.

Run by hand only when the sentence rules are intentionally extended:
    PYTHONPATH=. python tools/generate_sentence_vectors.py
Tests never regenerate the file.
"""

import json
from pathlib import Path

from gobbo.core.stamp_sentence import build_stamp_sentence

OUT = Path(__file__).resolve().parents[1] / "conformance" / "stamp-sentence-vectors.json"

T = "1797562800000"  # 2026-12-18T03:00:00.000Z
CASES = [
    ("base-no-unit", dict(pathOct="0173", depth=10, time="2026-04-12T10:11:12Z", assignment="sensor.alpha", metric="temperature_c", point="23.5")),
    ("base-with-unit", dict(pathOct="5271003", depth=20, time="2026-01-01T12:00:00.000Z", assignment="nexrad:KTLX", metric="reflectivity_dbz", point="45", pointUnit="dBZ")),
    ("path-int-fallback", dict(pathInt="123", depth=10, time=T, assignment="a", metric="m", point="1")),
    ("possessive-trailing-s", dict(pathOct="7", depth=1, time=T, assignment="sensors", metric="count", point="3")),
    ("empty-assignment", dict(pathOct="7", depth=1, time=T, assignment="  ", metric="count", point="3")),
    ("time-seconds", dict(pathOct="7", depth=1, time="1797562800", assignment="a", metric="m", point="1")),
    ("time-femtoseconds", dict(pathOct="7", depth=1, time="1797562800123456789012345", assignment="a", metric="m", point="1")),
    ("time-verbatim", dict(pathOct="7", depth=1, time="last tuesday", assignment="a", metric="m", point="1")),
    ("value-error", dict(pathOct="52", depth=22, time=T, assignment="callsign:GDL1", metric="ground_speed", point="452", pointUnit="kt", pointError=3)),
    ("value-error-source", dict(pathOct="52", depth=22, time=T, assignment="callsign:GDL1", metric="ground_speed", point="452", pointUnit="kt", pointError=3, source="adsb.lol")),
    ("source-only", dict(pathOct="52", depth=22, time=T, assignment="callsign:GDL1", metric="squawk", point="7700", source="adsb.lol")),
    ("error-fraction", dict(pathOct="52", depth=22, time=T, assignment="metar:PGUM", metric="temperature", point="29.4", pointUnit="Cel", pointError=0.5, source="noaa.metar")),
    ("error-zero", dict(pathOct="52", depth=22, time=T, assignment="a", metric="count", point="12", pointError=0)),
    ("error-tiny-exponent", dict(pathOct="52", depth=22, time=T, assignment="a", metric="m", point="1", pointError=1.5e-7)),
    ("string-point", dict(pathOct="52", depth=22, time=T, assignment="pirep:GDL7", metric="turbulence", point="moderate", source="faa.pirep")),
    ("estamp-future", dict(pathOct="52", depth=22, time=T, assignment="callsign:GDL1", metric="ground_speed", point="450", pointUnit="kt", pointError=5, source="gdl.forecast", tense="future", issuedAt="1797559200000")),
    ("estamp-future-no-issue-time", dict(pathOct="52", depth=22, time=T, assignment="taf:PGUM", metric="wind_speed", point="12", pointUnit="kt", source="noaa.taf", tense="future")),
    ("issued-ignored-in-present", dict(pathOct="52", depth=22, time=T, assignment="a", metric="m", point="1", issuedAt="1797559200000")),
]
REJECTED = [
    ("negative-error", dict(pathOct="7", depth=1, time=T, assignment="a", metric="m", point="1", pointError=-1)),
    ("bad-tense", dict(pathOct="7", depth=1, time=T, assignment="a", metric="m", point="1", tense="past")),
]


def call(i):
    return build_stamp_sentence(
        depth=i["depth"], time=i["time"], assignment=i["assignment"], metric=i["metric"],
        point=i["point"], path_oct=i.get("pathOct"), path_int=i.get("pathInt"),
        point_unit=i.get("pointUnit"), point_error=i.get("pointError"),
        source=i.get("source"), tense=i.get("tense", "present"), issued_at=i.get("issuedAt"),
    )


def main():
    for name, i in REJECTED:
        try:
            call(i)
        except ValueError:
            continue
        raise SystemExit(f"{name} was not rejected")
    doc = {
        "_readme": "Gobbo STAMP sentence conformance vectors (spec/STAMP.md sections 2 and 4). Every implementation must render each input to exactly the expected sentence and reject every input under 'rejected'. Missing input keys mean absent. Do not regenerate in tests.",
        "templates": {
            "present": "At {voxel}@{depth} at {timeIso}, {assignment}'s {metric} of {value}[ ±{error}][, per {source}].",
            "future": "At {voxel}@{depth} at {timeIso}, {assignment}'s {metric} will be {value}[ ±{error}][, per {source}][, issued {issuedIso}].",
        },
        "cases": [{"name": n, "input": i, "sentence": call(i)} for n, i in CASES],
        "rejected": [{"name": n, "input": i} for n, i in REJECTED],
    }
    OUT.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT} ({len(CASES)} cases)")


if __name__ == "__main__":
    main()
