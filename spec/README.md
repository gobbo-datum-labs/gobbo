# The Gobbo STAMP Standard

**Version 2.1** (19 December 2026). Changes are listed in [CHANGELOG.md](CHANGELOG.md).

The Gobbo 9D Voxel Datum gives every volume of space, from the size of the
Earth–Moon system down to under a nanometre, one permanent address. A STAMP is
one fact placed at such an address at one moment. These documents define both,
exactly enough that anyone can build a conformant implementation in any
language without reading our code.

| Document | What it defines |
|---|---|
| [STAMP.md](STAMP.md) | What a STAMP is: the five parts, the record, the sentence, the rules |
| [STAMP_CANONICAL_V2.md](STAMP_CANONICAL_V2.md) | The frozen byte string and SHA-256 `stamp_id` (`stampv:2`) |
| [STAMP_VECTOR.md](STAMP_VECTOR.md) | The STAMP vector (`stampvec:1`): the one fixed vector of 512 numbers that the same STAMP data gives everywhere |
| [GOBBO_DATUM_V2_EXACT_TRANSFORM.md](GOBBO_DATUM_V2_EXACT_TRANSFORM.md) | The exact integer transform from latitude, longitude and altitude (or ECEF) to a Gobbo Voxel, and back to its centre |
| [STAMP_LINE_3.md](STAMP_LINE_3.md) | The exactitude line: depth by containment at factor 1.0 (identity epoch 3), error "not stated", the record ID `stampv:3`, the fact ID `factv:1` the written address `gv1` and the vector of such a record |
| [STAMP_LINE_4.md](STAMP_LINE_4.md) | The size line: the Gobbo Voxel is the stated position at the size the stated error calls for (identity epoch 4), every cell enters as letters and is kept as written, height stated or not stated, time as nested UTC cells, the record ID `stampv:4`, the fact ID `factv:2`, the vector `stampvec:2`, comparing two Gobbo Voxels, and turning a table into records |
| [LEVELS.md](LEVELS.md) | The level table: the edge of the Gobbo Voxel at every level from 0 to 60, and the fewest written digits of a latitude, a longitude and a height that reach it |
| [DIRECTIONS.md](DIRECTIONS.md) | Directions by whole numbers: the G-Line, the H-Plane and the N-Line of a place (the Gobbo frame), the North, East and Down a drone uses there (the drone frame, true north), Gobbo Azimuth and Gobbo Tilt, heading and pitch, and the turns between them |

## Conformance

An implementation conforms when it reproduces every vector in
[`../conformance/`](../conformance/README.md) exactly. The files there are the
same for every language. There are two levels: the STAMP level (identity,
sentence, scoring) and the Datum level (the STAMP level plus the exact
transform and the STAMP vector). The table of languages and levels is in the conformance README.

## Versioning

The standard has its own version, separate from any SDK's. A change that
would alter any existing `stamp_id`, Gobbo Voxel address or sentence is a new
major version and a new version line (`stampv:3`), never an edit to this one.
Additions that leave every existing vector unchanged are minor versions.

## Normative language

"MUST", "MUST NOT", "SHOULD" and "MAY" are used as in RFC 2119.

## Attribution

The Gobbo 9D Voxel Datum and Gobbo STAMP Technology were invented by Adam
Gobbo and are published by Gobbo Datum Labs. Implementations should credit
"Gobbo 9D Voxel Datum and Gobbo STAMP Technology" as set out in
[`../ATTRIBUTION.md`](../ATTRIBUTION.md).
