# The exactitude line: identity epoch 3, `stampv:3`, `factv:1`, `gv1`

**Status:** normative. Part of the Gobbo STAMP Standard (see [README](README.md)),
version 2.0.
**Version lines:** identity epoch 3, `stampv:3`, `factv:1`, `gv1`

This document adds one new version line beside the existing ones. It changes
none of them. The position transform (`gobbo:v1`,
[GOBBO_DATUM_V2_EXACT_TRANSFORM.md](GOBBO_DATUM_V2_EXACT_TRANSFORM.md)
sections 1 to 8), `stampv:2` and `stampvec:1` stay frozen, and every STAMP
made under them stays valid and keeps its ID.

The words REFUSE and REFUSED mean: the implementation reports an error and
produces no output. It never substitutes another value.

## 1. The rules of the line

1. One fact is one STAMP: a place (S), a time (T), a subject (A), a metric
   that includes its unit (M) and a point (P).
2. Only what is. A STAMP holds what was measured, its stated error if one was
   stated, and its source. Nothing is converted, rounded, defaulted or
   interpreted on the way in.
3. The address is made by whole-number steps only.
4. When position error is stated, the Gobbo Voxel is the deepest one that
   wholly contains the error. The size of the voxel is the weight of the data.
5. When position error is not stated, the STAMP says `not stated` and claims
   no weight.
6. Identical input gives an identical ID in every implementation.
7. A STAMP is never edited. A correction is a new STAMP.
8. A version line never changes once published.
9. Derived things (vectors, scores, the octal spelling of an address) are
   never hashed.
10. An implementation conforms by passing the public pack, and not by claim.

## 2. Stated references

- **Position** is WGS 84 latitude and longitude in degrees, as realised by
  the producer at the time of measurement.
- **Height** is metres above the WGS 84 ellipsoid. A barometric altitude or a
  height above sea level is not a height in this sense. It is stamped as its
  own metric, or converted by the producer with a published geoid model that
  the producer names in the source.
- **Time** is Unix time: UTC, leap seconds not counted, from
  1970-01-01T00:00:00Z.
- **Unit.** The unit is part of the Metric text (`ground_speed_kt`). The
  Point is a number. This line has no separate unit member.

## 3. Position input

Latitude, longitude and height enter as float64, exactly as in the frozen
transform, with two differences:

- A latitude outside −90 to 90, a longitude outside −180 to 180, or any value
  that is not finite is REFUSED. (The frozen transform clamps latitude and
  wraps longitude. This line does not.)
- A position whose grid point is outside the root voxel is REFUSED.

The grid point `(gx, gy, gz)` in whole picometres is the one the frozen
transform gives (sections 5 to 8 of the transform document).

## 4. Identity epoch 3: depth by containment, factor 1.0

### 4.1 Error radius

```
e      = stated position error in metres, float64
         REFUSE unless e is finite and e > 0
e_fx   = float64ToFx(e)                       (transform section 5.1)
r_pm   = ceilDiv(e_fx, 10^18)                 (whole picometres, rounded up)
```

No factor is applied and no minimum is applied.

### 4.2 Depth

```
REFUSE unless  g − r_pm >= 0  and  g + r_pm < 10^21   on every axis
for d = 60 down to 0:
    if, on every axis,
       floorDiv((g − r_pm) · 2^d, 10^21) == floorDiv((g + r_pm) · 2^d, 10^21)
    then depth = d; stop
```

All values are whole numbers of unlimited size. Depth 0 always passes once
the first line has passed. Voxels are half-open: a voxel owns its lower faces
and not its upper faces. An error box that touches or crosses a face at depth
`d` is not contained at depth `d`.

### 4.3 Error not stated

When no position error is stated the depth is 60 and the record member
`positionError` is the text `not stated`. The address is the location of the
number as given. It claims no weight. A reader MUST NOT treat it as precise.

### 4.4 Address

`pathInt` at the chosen depth is the one the frozen transform gives for
`(gx, gy, gz)` (transform section 8).

### 4.5 Containment between two addresses

Voxel A `(pathA, depthA)` contains voxel B `(pathB, depthB)` when
`depthA <= depthB` and `pathB >> 3·(depthB − depthA) == pathA`.

## 5. Time

The time member of a record is integer milliseconds of Unix time, from 0 to
253402300799999 (the last millisecond of the year 9999). Anything else is
REFUSED.

A time given as text is read by this rule and no other:

```
REFUSE unless the text is 1 to 31 characters, each an ASCII digit 0 to 9
n = number of digits;  v = the whole number
n >= 22 : ms = floorDiv(v, 10^12)      (femtoseconds)
n >= 17 : ms = floorDiv(v, 10^6)       (nanoseconds)
n >= 15 : ms = floorDiv(v, 10^3)       (microseconds)
n >= 12 : ms = v                       (milliseconds)
else    : ms = v · 1000                (seconds)
REFUSE unless ms <= 253402300799999
```

Nothing is trimmed. A millisecond time before 1973-03-03 has fewer than 12
digits and would be read as seconds, so such a time is given as the integer
member and not as text.

## 6. The record ID: `stampv:3`

### 6.1 Grammar

The canonical string is 21 lines joined by LF (U+000A), with no LF at the
end. The first line is `stampv:3`. Each of the other 20 lines is
`key:<length>:<value>` where `<length>` is the count of UTF-8 bytes of
`<value>` in decimal. This is the grammar of `stampv:2`.

| # | Key | Value |
|---|---|---|
| 1 | | `stampv:3` |
| 2 | `datumId` | `gobbo:v1` |
| 3 | `epoch` | `3` |
| 4 | `pathInt` | decimal digits, no leading zero unless the value is `0`; REFUSE unless less than 8^depth |
| 5 | `depth` | whole number 0 to 60; anything else REFUSED |
| 6 | `temporal` | whole milliseconds, section 5 |
| 7 | `assignment` | text |
| 8 | `metric` | text, with its unit |
| 9 | `point` | text; a number is written by the number rule (6.3) |
| 10 | `pointValue` | text, or empty |
| 11 | `lat` | number rule, or empty |
| 12 | `lon` | number rule, or empty |
| 13 | `alt` | number rule, or empty |
| 14 | `latText` | latitude exactly as the producer wrote it, or empty |
| 15 | `lonText` | longitude exactly as written, or empty |
| 16 | `altText` | height exactly as written, or empty |
| 17 | `positionError` | number rule of the stated error in metres (finite, greater than 0), or the text `not stated` |
| 18 | `pointError` | number rule of the stated error of the Point (finite, 0 or greater), or empty |
| 19 | `factKind` | one of `raw_measurement`, `derived_measurement`, `estimate`, `label`, `correction`; anything else, empty included, REFUSED |
| 20 | `source` | text |
| 21 | `createdAt` | whole milliseconds, section 5 |

The octal spelling of the address
is not hashed, because it is derived from `pathInt` and `depth`.

### 6.2 Text

Every text value is put in Unicode NFC and then REFUSED if it holds a control
character U+0000 to U+001F or U+007F. Nothing is trimmed and no character is
removed.

### 6.3 The number rule

A number is written as ECMAScript `Number::toString(10)` writes it: the
shortest digits that read back to the same float64, in the ECMAScript layout.
Among shortest digit strings, the one closest to the exact value is used.
When two are equally close, the one whose last digit is even is used. Minus
zero is written `0`. A number that is not finite is REFUSED.

### 6.4 The ID

`stampId` is SHA-256 of the UTF-8 bytes of the canonical string, as 64
lowercase hexadecimal characters.

## 7. The fact ID: `factv:1`

The fact ID names the fact and not the record. Two producers who stamp the
same place, time, subject, metric and point get the same fact ID, whatever
their source name and whenever they made the record.

The canonical string is 8 lines in the grammar of section 6.1:

| # | Key | Value |
|---|---|---|
| 1 | | `factv:1` |
| 2 | `datumId` | `gobbo:v1` |
| 3 | `pathInt` | as in `stampv:3` |
| 4 | `depth` | as in `stampv:3` |
| 5 | `temporal` | as in `stampv:3` |
| 6 | `assignment` | as in `stampv:3` |
| 7 | `metric` | as in `stampv:3` |
| 8 | `point` | as in `stampv:3` |

`factId` is SHA-256 of its UTF-8 bytes, as 64 lowercase hexadecimal
characters.

Two observers with different error see the same thing at different depths
and so have different fact IDs. They agree by containment (4.5) with the same
subject, metric and time.

## 8. The written address: `gv1`

One text form of a Gobbo Voxel address, safe to type, print and read aloud:

```
gv1:<depth>:<pathInt>:<check>
```

- `<depth>` is 0 to 60 in decimal with no leading zero.
- `<pathInt>` is the address in decimal with no leading zero unless it is `0`.
- `<check>` is two decimal digits by ISO/IEC 7064 MOD 97-10:

```
N     = the whole number whose decimal digits are the depth as exactly two
        digits (00 to 60) followed by the digits of pathInt
check = 98 − ((N · 100) mod 97), written as two digits
```

A written address is valid when it matches this form exactly, the depth is 0
to 60, `pathInt` is less than 8^depth, and `(N · 100 + check) mod 97 == 1`.
Anything else is REFUSED. The check catches every single wrong digit and
almost every swap of two digits.

Example: depth 26, pathInt 123456789 gives `N = 26123456789` and the written
address in the conformance pack.

## 9. The record

A record of this line carries, beside the members of STAMP section 1.1:

| Member | Value |
|---|---|
| `stampLine` | `stampv:3` |
| `epoch` | `3` |
| `stampId` | section 6.4 |
| `factId` | section 7 |
| `positionError` | a number of metres, or the text `not stated` |
| `pointError` | a number, or absent |
| `latText`, `lonText`, `altText` | the position as written, when the producer has it |

A record without `stampLine` is a record of the earlier line.

## 10. The vector

A record of this line has exactly one STAMP vector, and it is the vector of
[`stampvec:1`](STAMP_VECTOR.md) unchanged: the same 512 numbers, the same
layout, the same hashed text. No new vector line is made. The record MUST
first be valid by section 6 (whatever the record ID refuses, the vector
refuses). The members are then read like this:

| `stampvec:1` reads | From the record of this line |
|---|---|
| `pathInt`, `depth` | the same |
| time, indices 7 and 8 | index 7 is `temporal` (integer milliseconds); index 8 is 0 |
| `createdAt` | the same |
| `point`, `pointValue`, `pointError` | the same |
| `positionErrorM`, indices 14 and 15 | 1 and `positionError` when it is a number; 0 and 0 when it is `not stated` |
| `lat`, `lon`, `alt` | the same (the numbers; `latText`, `lonText`, `altText` are not read) |
| `factKind`, `assignment`, `metric`, `source` | the same |
| `pointUnit`, indices 416 to 447 | absent, so the block is zero: the unit is stated in the Metric |

So "position error not stated" is carried by the vector as it always was:
index 14 is 0. Nothing is put in its place.

## 11. Conformance

The pack file `conformance/stamp-line-3-vectors.json` holds, for this line:
containment cases at factor 1.0 (on faces, beside faces, at the poles and the
equator, at every depth), error-not-stated cases, time cases, record ID and
fact ID cases with the vector of each record (as the SHA-256 of its 512
numbers, each as 8 bytes big-endian), written addresses valid and invalid, containment between
addresses, and every input that must be REFUSED. An implementation conforms
to this line when it reproduces every answer and refuses every refusal.
