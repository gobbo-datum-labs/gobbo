# STAMP: one fact in space and time

**Status:** normative. Part of the Gobbo STAMP Standard (see [README](README.md)).

A **STAMP** is one immutable fact placed inside a Gobbo Voxel:

> **Here** (S) **at this time** (T), **subject** (A) **had a** quantity (M) **of** value (P).

The five letters are the five required parts of every STAMP. A complete STAMP
also says how sure it is and who says so: the value carries its unit and its
± error, the place carries its position error (through the depth of the
voxel), and the sentence names its source. That makes every STAMP a sentence
that can be checked.

| Letter | Name | Meaning | Example |
|---|---|---|---|
| **S** | Spatial | Where: a Gobbo Voxel, given as `pathInt` (decimal) and `depth`, with `pathOct` (octal) when available. The depth is chosen so the voxel contains the position's uncertainty (Sphere-in-Voxel, [transform spec §9](GOBBO_DATUM_V2_EXACT_TRANSFORM.md)). | `pathOct` `5222222126004010350053`, depth 22 |
| **T** | Temporal | When the fact was true: Unix time, any resolution from seconds to femtoseconds, kept losslessly. Its identity is the value floored to integer milliseconds. | `1752444000000` |
| **A** | Assignment | Who or what the fact is about. | `callsign:GDL1`, `nexrad:KTLX` |
| **M** | Metric | What was measured. | `ground_speed`, `reflectivity` |
| **P** | Point | How much: a number, or a string for non-numeric facts. | `452`, `"moderate"` |

## 1. The record

A STAMP record carries the five parts plus identity and provenance:

| Field | Required | Hashed into `stamp_id` | Notes |
|---|---|---|---|
| `pathInt`, `depth` | yes | yes | S |
| `pathOct` | no | yes | S, octal form of `pathInt` |
| `temporal` | yes | yes, as integer ms | T; the lossless string is kept beside it |
| `assignment` | yes | yes | A |
| `metric` | yes | yes | M |
| `point` | yes | yes | P; numbers use the frozen number rule |
| `pointValue` | no | yes | lossless raw form of P |
| `lat`, `lon`, `alt` | no | yes | the producer's own position, WGS-84 degrees and metres |
| `source` | yes | yes | who produced the record (a producer label) |
| `createdAt` | yes | yes | when the record was made, integer ms |
| `pointUnit` | no | no | unit of `point` and `pointError`; a [UCUM](https://ucum.org) code is recommended (`m/s`, `Cel`, `[kn_i]`), a plain label (`kt`, `dBZ`) is allowed |
| `pointError` | no | no | one-sigma (±) uncertainty of `point`, in `pointUnit`; a finite number ≥ 0 |
| `positionErrorM` | no | no | radius in metres of the position's uncertainty sphere; it chose `depth` (Sphere-in-Voxel) |
| `factKind` | yes | no | `raw_measurement`, `derived_measurement`, `estimate`, `label` or `correction` |
| `stampId` | yes | is the hash | [STAMP_CANONICAL_V2.md](STAMP_CANONICAL_V2.md) |
| `sentence` | no | no | the rendered sentence (§2) |
| `vector` | no | no | the STAMP vector: 512 numbers worked out from the record ([STAMP_VECTOR.md](STAMP_VECTOR.md)) |

`datumId` is the constant `gobbo:v1` and is hashed first.

### 1.1 The record as JSON

When a STAMP record is exchanged between systems it is one JSON object
([RFC 8259](https://www.rfc-editor.org/rfc/rfc8259)), encoded as UTF-8, whose
member names are exactly the field names of the table above.

| Member | JSON type | Form |
|---|---|---|
| `pathInt` | string | decimal digits; a string because it exceeds the exact range of a JSON number |
| `depth` | number | integer 0 to 60 |
| `pathOct` | string | octal digits, one per level |
| `temporal` | string | the lossless Unix time, decimal digits |
| `assignment`, `metric`, `source` | string | |
| `point` | string | a numeric value is written by the number rule of [STAMP_CANONICAL_V2.md](STAMP_CANONICAL_V2.md) §5 |
| `pointValue` | string | |
| `lat`, `lon`, `alt` | number | |
| `createdAt` | number | integer milliseconds since the Unix epoch, UTC |
| `pointUnit` | string | |
| `pointError`, `positionErrorM` | number | finite, ≥ 0 |
| `factKind` | string | one of the five values above |
| `stampId` | string | 64 lowercase hexadecimal characters |
| `sentence` | string | |
| `vector` | array of 512 numbers | the STAMP vector, [STAMP_VECTOR.md](STAMP_VECTOR.md) |

- An optional field that is absent is left out or given as `null`; the two
  mean the same.
- A reader MUST ignore members it does not know, so producers can carry
  extra data beside the record.
- A reader that checks identity recomputes `stampId` from the hashed fields
  and refuses the record when it differs.
- Several records are exchanged as a JSON array of such objects.

```json
{
  "pathOct": "5222222126004010350053",
  "pathInt": "48752105195397304363",
  "depth": 22,
  "temporal": "1752444000000",
  "assignment": "callsign:GDL1",
  "metric": "ground_speed",
  "point": "452",
  "pointUnit": "kt",
  "pointError": 3,
  "source": "adsb.lol",
  "createdAt": 1752444000123,
  "factKind": "raw_measurement",
  "stampId": "<64 hexadecimal characters>"
}
```

## 2. The sentence

Every STAMP renders to one frozen English sentence, so that a person, a
search index or an AI model reads the identical fact the identical way:

```
At {voxel}@{depth} at {timeIso}, {assignment}'s {metric} of {value}[ ±{error}][, per {source}].
```

- `{voxel}`: `pathOct` when available, otherwise `pathInt`.
- `{timeIso}`: ISO-8601 UTC with milliseconds (`2026-01-01T12:00:00.000Z`);
  a time string that does not parse is used verbatim.
- `{assignment}'s`: possessive; an assignment ending in `s` or `S` takes a bare
  apostrophe; an empty assignment renders as `unknown's`.
- `{value}`: the Point, then a space and the unit when there is one.
- ` ±{error}`: `pointError` in the frozen number format
  ([stampv:2 §5](STAMP_CANONICAL_V2.md)), in the same unit as the value.
  Omitted when the error is unknown. A negative or non-finite error MUST be
  rejected.
- `, per {source}`: the producer label. Omitted when there is none.

Examples:

```
At 5271003@20 at 2026-01-01T12:00:00.000Z, nexrad:KTLX's reflectivity_dbz of 45 dBZ.
At 52@22 at 2026-12-18T03:00:00.000Z, callsign:GDL1's ground_speed of 452 kt ±3, per adsb.lol.
```

A sentence with no error and no source is byte-identical to the original
three-part sentence, so every sentence written before those parts existed
remains valid.

The sentence is derived from the record. It is never hashed.

## 3. Rules

1. **Immutable.** A STAMP is never edited. A wrong STAMP is answered by a new
   STAMP with `factKind` `correction`.
2. **The originator mints.** The device or service that observed the fact
   creates its STAMP. Re-publishing someone else's STAMP as your own (echo) is
   not allowed; readers keep the original `stampId`.
3. **Identity is content.** Two producers that describe the same fact mint the
   same `stampId`; collections need no coordinator to de-duplicate.
4. **Honest depth.** The voxel is never smaller than the position's
   uncertainty allows.

## 4. E-STAMP: the future tense

An **E-STAMP** is a forecast. It is the same sentence in the future tense, and
the same record as the STAMP it predicts:

| Part | In an E-STAMP |
|---|---|
| S | the voxel the forecast is for |
| T | the **valid time**: when the forecast says the fact will be true |
| A, M | the same subject and metric the real STAMP will have |
| P | the predicted value, with `pointUnit` and `pointError` |
| `source` | who made the forecast |
| `createdAt` | the **issue time**: when the forecast was made. It MUST be earlier than T. |
| `factKind` | `estimate` |

```
At {voxel}@{depth} at {timeIso}, {assignment}'s {metric} will be {value}[ ±{error}][, per {source}][, issued {issuedIso}].
```

```
At 52@22 at 2026-12-18T03:00:00.000Z, callsign:GDL1's ground_speed will be 450 kt ±5, per gdl.forecast, issued 2026-12-18T02:00:00.000Z.
```

An E-STAMP has its own `stampId` (it hashes its own `point`, `source` and
`createdAt`), so a forecast and the observation it predicts are two records
that can sit side by side forever.

## 5. Scoring an E-STAMP

When the real STAMP arrives, the forecast is scored against it. A pair can be
scored when all of these hold; otherwise the scorer MUST refuse:

1. the first record has `factKind` `estimate` and the second does not;
2. `assignment` and `metric` are equal, and `pointUnit` is equal when both
   give one;
3. the two times (integer ms) differ by no more than the caller's tolerance
   (default 0);
4. one voxel contains the other. They are compared at the coarser depth `d`:
   the ancestor of a path at depth `D` is `pathInt >> 3·(D − d)`;
5. both Points are finite numbers.

The score:

```
error         = observed.point − estamp.point
absError      = |error|
leadTimeS     = (estamp.temporalMs − estamp.createdAtMs) / 1000
combinedSigma = sqrt(estamp.pointError² + observed.pointError²)   (known errors only; absent if neither is known)
z             = error / combinedSigma                             (absent if combinedSigma is absent or 0)
withinError   = absError ≤ combinedSigma                          (absent if combinedSigma is absent)
```

All arithmetic is IEEE-754 float64. The score also renders as one sentence:

```
gdl.forecast's forecast of callsign:GDL1's ground_speed was 450 kt; adsb.lol observed 452 kt, an error of 2 kt, within its ±, 3600 s ahead.
```

(`within its ±`, `outside its ±`, or `with no stated ±`.) A score is a derived
fact: a producer MAY publish it as a new STAMP with `factKind`
`derived_measurement`.

## 6. Conformance

`conformance/stamp-sentence-vectors.json` pins §2 and §4;
`conformance/estamp-score-vectors.json` pins §5;
`conformance/stamp-vector-vectors.json` pins the STAMP vector.
