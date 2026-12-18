# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""Write conformance/stamp-vector-vectors.json from the Python reference.

Run once when the layout changes (a new ``stampvec`` version); tests only
read the file. Usage: ``PYTHONPATH=. python tools/generate_stamp_vector_vectors.py``.
"""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path

from gobbo.core.stamp_vector import (
    STAMP_VECTOR_FACT_KINDS,
    STAMP_VECTOR_LENGTH,
    STAMP_VECTOR_TEXT_BLOCKS,
    STAMP_VECTOR_VERSION,
    StampVectorError,
    build_stamp_vector,
)

KEYS = {
    "pathInt": "path_int",
    "depth": "depth",
    "temporal": "temporal",
    "assignment": "assignment",
    "metric": "metric",
    "point": "point",
    "pointValue": "point_value",
    "lat": "lat",
    "lon": "lon",
    "alt": "alt",
    "source": "source",
    "createdAt": "created_at_ms",
    "pointUnit": "point_unit",
    "pointError": "point_error",
    "positionErrorM": "position_error_m",
    "factKind": "fact_kind",
}

BASE = {
    "pathInt": "48752105195397304363",
    "depth": 22,
    "temporal": "1752444000000",
    "assignment": "callsign:GDL1",
    "metric": "ground_speed",
    "point": "452",
    "source": "adsb.lol",
    "createdAt": 1752444000123,
    "factKind": "raw_measurement",
}


def vector(record):
    return build_stamp_vector(**{KEYS[k]: v for k, v in record.items()})


def case(name, **changes):
    record = dict(BASE)
    for k, v in changes.items():
        if v is None:
            record.pop(k, None)
        else:
            record[k] = v
    return name, record


CASES = [
    case("base"),
    case("full-record", pointUnit="kt", pointError=3, positionErrorM=7.5, lat=29.98, lon=-95.34, alt=30,
         pointValue="452.0"),
    case("e-stamp", factKind="estimate", point="450", pointUnit="kt", pointError=5, source="gdl.forecast",
         temporal="1797562800000", createdAt=1797559200000),
    case("derived", factKind="derived_measurement"),
    case("label-text-point", factKind="label", point="moderate", metric="turbulence"),
    case("correction", factKind="correction", point="451.5"),
    case("root-voxel", pathInt="0", depth=0),
    case("depth-1-octant-0", pathInt="0", depth=1),
    case("depth-1-octant-7", pathInt="7", depth=1),
    case("depth-60-first", pathInt="0", depth=60),
    case("depth-60-last", pathInt=str(8**60 - 1), depth=60),
    case("depth-30", pathInt="841341920843126173301111571", depth=30),
    case("time-seconds", temporal="1752444000"),
    case("time-microseconds", temporal="1752444000000123"),
    case("time-nanoseconds", temporal="1752444000000123456"),
    case("time-femtoseconds", temporal="1752444000000123456789012"),
    case("time-with-fraction", temporal="1752444000.75"),
    case("time-zero", temporal="0", createdAt=0),
    case("point-negative-zero", point="-0"),
    case("point-decimal", point="-12.375"),
    case("point-exponent", point="6.02e23"),
    case("point-leading-dot", point=".5"),
    case("point-trailing-dot", point="5."),
    case("point-plus-sign", point="+7"),
    case("point-spaces", point=" 8 "),
    case("point-too-large-is-text", point="1e999"),
    case("point-too-small-is-zero", point="1e-999"),
    case("point-hex-is-text", point="0x10"),
    case("point-word-infinity-is-text", point="Infinity"),
    case("point-nan-is-text", point="NaN"),
    case("point-empty", point=""),
    case("point-0.1", point="0.1"),
    case("point-max-double", point="1.7976931348623157e308"),
    case("point-value-differs", point="23.5", pointValue="23.50 C (raw 0x5BCC)"),
    case("errors-zero", pointError=0, positionErrorM=0),
    case("south-west-below", lat=-33.8688, lon=-151.2093, alt=-12.5),
    case("alt-only", alt=10668),
    case("empty-source", source=""),
    case("no-source", source=None),
    case("upper-and-lower-case", assignment="CallSign:gdl1", metric="Ground_Speed"),
    case("punctuation-only", assignment="::", metric="--"),
    case("repeated-token", metric="speed_speed_speed"),
    case("non-ascii", assignment="station:Zürich", metric="température", pointUnit="°C", source="météo"),
    case("cjk-and-emoji", assignment="駅:東京", metric="気温", point="晴れ ☀", factKind="label"),
    case("unit-ucum", pointUnit="[kn_i]"),
    case("long-assignment", assignment="nexrad:KTLX radar site Oklahoma City sweep 0.5 degree tilt number 1"),
]

NFC = "station:Zürich"
NFD = unicodedata.normalize("NFD", NFC)
assert NFC != NFD

REJECTED = [
    case("depth-61", depth=61),
    case("depth-negative", depth=-1),
    case("path-outside-depth", pathInt="8", depth=1),
    case("path-negative", pathInt="-1"),
    case("path-not-a-number", pathInt="abc"),
    case("temporal-not-digits", temporal="2026-01-01T00:00:00Z"),
    case("temporal-empty", temporal=""),
    case("temporal-negative", temporal="-5"),
    case("temporal-too-long", temporal="1" * 31),
    case("created-at-negative", createdAt=-1),
    case("fact-kind-unknown", factKind="guess"),
    case("point-error-negative", pointError=-1),
    case("position-error-negative", positionErrorM=-0.5),
    case("control-character-in-assignment", assignment="a\tb"),
    case("control-character-in-point", point="1\n"),
    case("control-character-in-unit", pointUnit="k\u0000t"),
]


def main() -> None:
    cases = [{"name": n, "input": r, "vector": vector(r)} for n, r in CASES]
    for c in cases:
        assert len(c["vector"]) == STAMP_VECTOR_LENGTH
    for name, record in REJECTED:
        try:
            vector(record)
        except StampVectorError:
            continue
        raise AssertionError(f"{name} was not rejected")
    name, nfc = case("nfc", assignment=NFC)
    _, nfd = case("nfd", assignment=NFD)
    assert vector(nfc) == vector(nfd)
    doc = {
        "_readme": (
            "Gobbo STAMP vector conformance vectors (spec/STAMP_VECTOR.md). Every implementation "
            "must turn each input into exactly the expected vector, number for number, give the "
            "two inputs of each pair under 'nfcPairs' the same vector, and reject every input "
            "under 'rejected'. Input keys are the member names of a STAMP record (spec/STAMP.md "
            "section 1.1); a missing key means absent. Do not regenerate in tests."
        ),
        "version": STAMP_VECTOR_VERSION,
        "length": STAMP_VECTOR_LENGTH,
        "factKinds": list(STAMP_VECTOR_FACT_KINDS),
        "textBlocks": [{"field": f, "start": s, "length": n} for f, s, n in STAMP_VECTOR_TEXT_BLOCKS],
        "cases": cases,
        "nfcPairs": [{"name": "nfc-nfd-assignment", "inputNfc": nfc, "inputNfd": nfd, "vector": vector(nfc)}],
        "rejected": [{"name": n, "input": r} for n, r in REJECTED],
    }
    lines = ["{"]
    top = list(doc.items())
    for i, (key, value) in enumerate(top):
        comma = "," if i < len(top) - 1 else ""
        if isinstance(value, list) and value and isinstance(value[0], dict) and "input" in str(value[0].keys()):
            lines.append(f"  {json.dumps(key)}: [")
            for j, item in enumerate(value):
                lines.append("    " + json.dumps(item, ensure_ascii=False) + ("," if j < len(value) - 1 else ""))
            lines.append(f"  ]{comma}")
        else:
            lines.append(f"  {json.dumps(key)}: {json.dumps(value, ensure_ascii=False)}{comma}")
    lines.append("}")
    out = Path(__file__).resolve().parent.parent / "conformance" / "stamp-vector-vectors.json"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {out} ({len(cases)} cases, {len(REJECTED)} rejected)")


if __name__ == "__main__":
    main()
