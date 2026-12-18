# The STAMP vector: one fixed vector for one STAMP

**Status:** normative. Part of the Gobbo STAMP Standard (see [README](README.md)).
**Version line:** `stampvec:1`

Every STAMP has exactly one **STAMP vector**: 512 numbers worked out from the
data of the STAMP and nothing else. Two developers who hold the same STAMP
data get the same 512 numbers, bit for bit, in any language, on any machine,
with no model, no network and no setting to agree on first. A person, a
database or an AI model can therefore store, compare and search STAMPs from
datasets that never met.

The vector is derived from the record, like the sentence. It is never hashed
into `stampId`.

## 1. Why it is identical everywhere

- Every number is an IEEE-754 float64.
- Every number is either an exact integer or a value read straight from the
  record. Building the vector uses **no floating-point arithmetic**, so there
  is nothing a processor, compiler or language could round differently.
- The place comes from the exact integer centre of the Gobbo Voxel
  ([transform spec](GOBBO_DATUM_V2_EXACT_TRANSFORM.md)).
- Text is turned into numbers with SHA-256, which is the same everywhere.

## 2. Input

The input is a STAMP record ([STAMP §1](STAMP.md)). These members are read:

`pathInt`, `depth`, `temporal`, `createdAt`, `point`, `pointValue`,
`pointError`, `positionErrorM`, `lat`, `lon`, `alt`, `factKind`,
`assignment`, `metric`, `pointUnit`, `source`.

`pathOct`, `stampId` and `sentence` are not read: each is worked out from the
members above, so it adds nothing.

The builder MUST refuse the record when:

- `depth` is not an integer 0 to 60, or `pathInt` is not an integer with
  `0 ≤ pathInt < 8^depth`;
- `temporal` does not follow §4, or `createdAt` is not an integer
  `0 ≤ createdAt ≤ 2^53 − 1`;
- `factKind` is not one of the five kinds;
- `pointError` or `positionErrorM` is given and is not a finite number ≥ 0,
  or `lat`, `lon` or `alt` is given and is not finite;
- a text member contains a control character (U+0000 to U+001F, U+007F), as in
  [stampv:2](STAMP_CANONICAL_V2.md).

## 3. Layout

| Index | Number | From |
|---|---|---|
| 0, 1 | x of the Gobbo Voxel centre: whole metres, then the remaining picometres | S |
| 2, 3 | y, the same way | S |
| 4, 5 | z, the same way | S |
| 6 | `depth` | S |
| 7 | time in integer milliseconds | T |
| 8 | the part of the time below one millisecond, in femtoseconds | T |
| 9 | `createdAt`, integer milliseconds (the issue time of an E-STAMP) | record |
| 10 | 1 when the Point is a number (§5), otherwise 0 | P |
| 11 | the Point as a number, 0 when it is not one | P |
| 12, 13 | 1 and `pointError` when given, otherwise 0 and 0 | P |
| 14, 15 | 1 and `positionErrorM` when given, otherwise 0 and 0 | S |
| 16, 17 | 1 and `lat` when given, otherwise 0 and 0 | record |
| 18, 19 | 1 and `lon`, the same way | record |
| 20, 21 | 1 and `alt`, the same way | record |
| 22 to 26 | fact kind: 1 at its place, 0 at the others, in the order `raw_measurement`, `derived_measurement`, `estimate`, `label`, `correction` | record |
| 27 to 31 | 0 (kept for a later version line) | |
| 32 to 191 | `assignment` as hashed text (160) | A |
| 192 to 351 | `metric` as hashed text (160) | M |
| 352 to 415 | the Point as hashed text (64): `pointValue` when it is given and not empty, otherwise `point` | P |
| 416 to 447 | `pointUnit` as hashed text (32) | P |
| 448 to 511 | `source` as hashed text (64) | record |

**Centre.** The centre is the exact ECEF centre of the voxel in integer
picometres (transform spec, centre doctrine; depth 0 is the origin). For each
axis with centre `c` picometres: `whole = c / 10^12` rounded toward zero, and
`rest = c − whole · 10^12`. Both are integers below 2^53, so both are exact.
The centre in metres is `whole + rest / 10^12`.

**Zero.** A value of negative zero is written as positive zero.

## 4. Time

`temporal` is read as text. Leading and trailing spaces (U+0020) are dropped
and anything from the first `.` onward is dropped. What is left MUST be 1 to
30 ASCII digits. Its digit count `n` gives the scale, exactly as in stampv:2:

| `n` | Scale | Index 7 (milliseconds) | Index 8 (femtoseconds) |
|---|---|---|---|
| 22 or more | femtoseconds | all but the last 12 digits | the last 12 digits |
| 17 to 21 | nanoseconds | all but the last 6 digits | the last 6 digits × 10^6 |
| 15 or 16 | microseconds | all but the last 3 digits | the last 3 digits × 10^9 |
| 12 to 14 | milliseconds | all the digits | 0 |
| 11 or fewer | seconds | the digits followed by `000` | 0 |

The milliseconds MUST NOT exceed 2^53 − 1.

## 5. The Point as a number

Drop leading and trailing spaces (U+0020) from `point`. It is a number when
it matches

```
[-+]?([0-9]+\.?[0-9]*|\.[0-9]+)([eE][-+]?[0-9]+)?
```

and its nearest float64 (round to nearest, ties to even) is finite. Otherwise
the Point is text and indices 10 and 11 are 0.

## 6. Hashed text

Each text member fills its own block of `K` numbers (the count in the table),
starting from all zeros. A member that is absent or empty leaves its block at
zero. Otherwise:

1. Normalise the text to Unicode NFC and encode it as UTF-8 bytes `B`.
2. Split `B` into **tokens**: the longest runs of bytes that are ASCII letters,
   ASCII digits or any byte ≥ 0x80. Lower the ASCII capital letters in each
   token.
3. The **features** are the byte `=` followed by all of `B` unchanged, then,
   for every token in order (repeats included), the byte `~` followed by the
   token.
4. For each feature `F`: `H = SHA-256("stampvec:1|" + name + "|" + F)` where
   `name` is the member name in ASCII (`assignment`, `metric`, `point`,
   `pointUnit`, `source`). Let `i` be the first four bytes of `H` as a
   big-endian unsigned integer, modulo `K`. Add 1 to number `i` of the block
   when the fifth byte of `H` is even, and subtract 1 when it is odd.

So the same text always gives the same block, text that shares words gives
blocks that point the same way, and unrelated text gives blocks at right
angles (but for the rare chance of two features landing on one number).

Examples: `callsign:GDL1` has the features `=callsign:GDL1`, `~callsign` and
`~gdl1`; `ground_speed` and `air_speed` share the feature `~speed`.

## 7. Carrying the vector

A STAMP record MAY carry its vector as the JSON member `vector`: an array of
512 numbers. It is not hashed. A reader that checks it works the vector out
again from the record and refuses the record when any number differs.

## 8. Reading two vectors

Because every part has a fixed place, two vectors are compared part by part:

| Question | How |
|---|---|
| Is it the same STAMP data? | all 512 numbers are equal |
| How far apart? | the straight line between the two centres (indices 0 to 5) |
| How far apart in time? | index 7 of one minus index 7 of the other |
| How different is the value? | index 11, when index 10 is 1 in both |
| Same subject, metric, unit or source? | the cosine of the two blocks: 1 is the same text, 0 is nothing shared |

A search index can hold the whole vector and weight the parts it cares about.
The arithmetic of a comparison is the reader's own and is not part of this
standard; only the vector is.

## 9. What it is not

The STAMP vector is not a learned embedding. It knows that `ground_speed` and
`air_speed` share a word; it does not know that `wind` and `breeze` mean
nearly the same. A learned embedding of the STAMP sentence can sit beside it
for that purpose, and then both parties have to name the same model.

## 10. Conformance

`conformance/stamp-vector-vectors.json` pins every rule above: full vectors
for records of every fact kind, every time scale, the shallowest and deepest
voxels, numbers at the edges of float64, text in several scripts, an NFC/NFD
pair that MUST give one vector, and records that MUST be refused.
