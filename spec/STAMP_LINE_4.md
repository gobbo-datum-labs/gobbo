# The size line: identity epoch 4, `stampv:4`, `factv:2`, `stampvec:2`

**Status:** normative. Part of the Gobbo STAMP Standard (see [README](README.md)),
version 2.1.
**Version lines:** identity epoch 4, `stampv:4`, `factv:2`, `stampvec:2`. The
written address `gv1` is used unchanged.

This document adds one new version line beside the existing ones. It changes
none of them. The position transform (`gobbo:v1`,
[GOBBO_DATUM_V2_EXACT_TRANSFORM.md](GOBBO_DATUM_V2_EXACT_TRANSFORM.md)
sections 1 to 8), `stampv:2`, `stampvec:1` and the exactitude line
([STAMP_LINE_3.md](STAMP_LINE_3.md): identity epoch 3, `stampv:3`, `factv:1`)
stay frozen, and every STAMP made under them stays valid and keeps its ID.

The words REFUSE and REFUSED mean: the implementation reports an error and
produces no output. It never substitutes another value.

## 1. The rules of the line

1. One fact is one STAMP: a place (S), a time (T), a subject (A), a metric
   that includes its unit (M) and a point (P).
2. The data is the data. Every cell enters as the letters that were written
   and is kept as written. `007` is not `7`. Nothing is converted, rounded,
   trimmed, defaulted or interpreted on the way in.
3. The Gobbo Voxel is where the record says it is: the stated position, at
   the size the stated error calls for. The same error gives the same size
   everywhere on Earth. The size of the Gobbo Voxel is the weight of the data.
4. When no error was recorded, the position is read as exact. The record
   says `not stated` and no error is made up.
5. Height is either stated or not stated. Nothing is looked up.
6. A time is the whole of what was written: a year is the whole year, a day
   is the whole day. Time is always UTC.
7. Every step is made by whole numbers. Identical input gives an identical
   Gobbo Voxel, ID and vector in every implementation.
8. Two records in the same Gobbo Voxel are at the same location. Between
   two Gobbo Voxels the datum gives the distance from centre to centre and
   the edge of each. It works out nothing more.
9. A STAMP is never edited. A correction is a new STAMP. A version line
   never changes once published.
10. An implementation conforms by passing the public pack, and not by claim.

## 2. Stated references

- **Position** is WGS 84 latitude and longitude in degrees, as realised by
  the producer at the time of measurement.
- **Height** is metres above the WGS 84 ellipsoid, when it is stated.
- **Time** is UTC on the proleptic Gregorian calendar, leap seconds not
  counted. Local time is converted by the producer before the datum.
- **Unit.** The unit is part of the Metric text (`ground_speed_kt`). This
  line has no separate unit member.

## 3. Letters

### 3.1 Decimal text

A latitude, a longitude, a height and a position error may be given as
letters. Leading and trailing U+0020 are not part of the number; the text
without them MUST be 1 to 64 characters and match

```
[+-]? ( digits [ "." digits? ]  |  "." digits ) ( [eE] [+-]? digits )?
```

where `digits` is one or more of the ASCII digits `0` to `9`. The exponent,
when there is one, MUST be from −99 to 99. Anything else is REFUSED: no
other digits, no thousands marks, no comma, no other space.

The value at the 10^30 scale of the transform is a whole number:

```
unscaled = the digits before and after the point, read as one whole number
shift    = exponent − (count of digits after the point) + 30
fx       = unscaled · 10^shift                    when shift ≥ 0
fx       = roundDiv(unscaled, 10^(−shift))        when shift < 0   (half away from zero)
fx       = −fx                                    when the text starts with "-"
```

### 3.2 The float64 of a decimal text

`float64FromFx(fx)` is the float64 nearest to `fx / 10^30`, ties to the even
mantissa, found by whole-number division and built from its bits. `0` gives
`+0`. No language's own text-to-number reader is used.

### 3.3 Position input

A position is given in one of two ways, never both:

- **As numbers:** latitude and longitude as float64, read exactly as in
  section 3 of the exactitude line.
- **As letters:** latitude and longitude as decimal text. Their `fx` values
  (3.1) enter the transform directly, with no float64 between.

A latitude outside −90 to 90, a longitude outside −180 to 180, a number that
is not finite, or a position whose grid point is outside the datum is
REFUSED.

### 3.4 Height

A height is given the same way as the position (a float64 or decimal text),
or it is not stated. When it is not stated, the grid point is the point of
the WGS 84 ellipsoid at that latitude and longitude (height 0 in the
transform), and the record carries no height. The fact is then somewhere on
the vertical line through that point.

## 4. Identity epoch 4: the size of the stated error

### 4.1 Error radius

```
e      = stated position error in metres, float64
         (from letters: e = float64FromFx(fx of the text))
         REFUSE unless e is finite and e > 0
r_pm   = ceilDiv(float64ToFx(e), 10^18)       (whole picometres, rounded up)
```

### 4.2 Depth

```
depth = the largest d from 0 to 60 with   2 · r_pm · 2^d ≤ 10^21
        (0 when there is none)
```

So the edge of the Gobbo Voxel is at least the width of the error, and less
than twice that width. The depth depends on the error alone. A 5 m error
gives depth 26 (a 14.9 m Gobbo Voxel) at every place on Earth.

### 4.3 Error not stated

When no position error was recorded, the depth is 60, the position is read
as exact, and the record says `positionError` is `not stated`. No error is
made up.

### 4.4 Address

`pathInt` is the address of the grid point (3.3, 3.4) at that depth, by
section 8 of the transform. The stated position is always inside its Gobbo
Voxel.

### 4.5 Containment

Gobbo Voxel A contains Gobbo Voxel B when `depthA ≤ depthB` and
`pathIntB >> 3·(depthB − depthA) == pathIntA`, as in the exactitude line.

## 5. Time: nested UTC cells

### 5.1 The time text

A time is one of these texts, and it names the whole cell:

| Level | Text | The cell |
|---|---|---|
| 1 | `YYYY` | the whole year |
| 2 | `YYYY-MM` | the whole month |
| 3 | `YYYY-MM-DD` | the whole day |
| 4 | `YYYY-MM-DDThh` | the whole hour |
| 5 | `YYYY-MM-DDThh:mm` | the whole minute |
| 6 | `YYYY-MM-DDThh:mm:ss` | the whole second |
| 6 + n | `YYYY-MM-DDThh:mm:ss.f` with n decimals, n from 1 to 15 | that decimal of the second |

Only ASCII digits. The year is `0000` to `9999`, the month `01` to `12`, the
day a day of that month, the hour `00` to `23`, the minute and the second
`00` to `59`. A single U+0020 may stand in place of `T`. A text with a time
of day may end in `Z`. Anything else is REFUSED: no offset, no local time, no
second `60`, no other form.

The canonical text is the text with `T` as the separator and without `Z`.
The digits are kept exactly: `10:00` and `10:00:00` are different cells.

### 5.2 Start and end

Every cell is half-open. `start` is its first instant and `end` is the first
instant after it, both in whole femtoseconds from 1970-01-01T00:00:00 UTC
(negative before it). A year ends where the next year starts and a month
where the next month starts; a day is 86,400 s, an hour 3,600 s, a minute
60 s, a second 1 s, and n decimals 10^(15−n) fs.

### 5.3 A Unix count

A count from 1970-01-01T00:00:00 UTC is a time only with its unit stated:
`s`, `ms`, `us`, `ns` or `fs`. It gives the level 6 text for `s` and the text
with 3, 6, 9 or 15 decimals for the others. A count with no stated unit is
REFUSED: the datum never guesses the unit from the number of digits.

### 5.4 Containment

Time cell A contains time cell B when `startA ≤ startB` and `endB ≤ endA`.

## 6. `stampv:4`

### 6.1 The canonical string

Twenty-one lines joined by U+000A, each `key:<UTF-8 byte length>:<value>`
after the first, in this order:

```
stampv:4
datumId        gobbo:v1
epoch          4
pathInt        decimal digits
depth          0 to 60
temporal       the canonical time text (5.1)
assignment     text
metric         text
point          text
pointValue     text, or empty
lat            number, or empty
lon            number, or empty
alt            number, or empty when height is not stated
latText        text, or empty
lonText        text, or empty
altText        text, or empty
positionError  number, or the text "not stated"
pointError     number, or empty
factKind       raw_measurement, derived_measurement, estimate, label or correction
source         text
createdAt      whole milliseconds from 1970, 0 to 253402300799999
```

### 6.2 Text

Text is hashed exactly as written: the UTF-8 bytes of its characters, in the
order given. Nothing is normalised, trimmed or changed in case. Text that is
not well-formed Unicode, or that holds U+0000 to U+001F or U+007F, is
REFUSED. `assignment`, `metric`, `point` and `source` MUST be present.

(The earlier lines normalise text to NFC, which depends on each language's
Unicode tables. This line depends on none.)

### 6.3 Numbers

A float64 is written by the number rule of the exactitude line (6.3 there:
ECMAScript `Number::toString`). A whole number held by a producer is written
as its decimal digits. `positionError` MUST be finite and greater than 0, and
`pointError` finite and 0 or greater, when they are stated.

### 6.4 The record ID

`stampId` is the SHA-256 of the UTF-8 bytes of the canonical string, as 64
lower-case hexadecimal digits.

## 7. `factv:2`

```
factv:2
datumId, pathInt, depth, temporal, assignment, metric, point     (as in 6.1)
```

`factId` is the SHA-256 of that string. Two records with the same Gobbo
Voxel, time cell, Assignment, Metric and Point have the same fact ID,
whoever made them and whenever.

## 8. The written address

`gv1:<depth>:<pathInt>:<check>`, exactly as in section 8 of the exactitude
line.

## 9. Making a record

One entry makes a record from what a producer states, the same for every
kind of data:

| Given | Rule |
|---|---|
| time | a time text (5.1) |
| assignment, metric, source | text (6.2) |
| point | text as written; a float64 or a whole number is first written by 6.3 |
| position | numbers or letters (3.3) |
| height | number or letters, or not stated (3.4) |
| position error | number or letters, or not stated (4.1, 4.3) |
| createdAt, factKind, pointError, pointValue | as in 6.1 |

The record carries `stampLine` `stampv:4`, `epoch` 4, the address, the
members of 6.1, `stampId` and `factId`. When the position came as letters the
record keeps them in `latText`, `lonText` and `altText` exactly as written,
and `lat`, `lon` and `alt` are their float64 (3.2). `positionError` is a
number of metres or the text `not stated`.

## 10. The vector: `stampvec:2`

A record of this line has one STAMP vector. It is the vector of
[`stampvec:1`](STAMP_VECTOR.md), read as in section 10 of the exactitude
line, with three differences:

| Index | Value |
|---|---|
| 7 | whole milliseconds of the `start` of the time cell (floor; negative before 1970) |
| 8 | femtoseconds of the `start` below those milliseconds (0 to 10^12 − 1) |
| 27 | the level of the time cell (5.1) |

and the letters of the text blocks are hashed exactly as written (6.2), with
the same prefix and the same places as `stampvec:1`. The record MUST first
be valid by section 6.

## 11. Comparing two Gobbo Voxels

The datum gives four things and nothing else:

```
relation   same        the two addresses are equal
           a_holds_b   A contains B (4.5)
           b_holds_a   B contains A
           apart       otherwise
centrePm   the distance from the centre of A to the centre of B,
           whole picometres, rounded down
edgeAPm    floor(10^21 / 2^depthA)      the edge of A
edgeBPm    floor(10^21 / 2^depthB)      the edge of B
```

Two records in the same Gobbo Voxel are at the same location, whatever its
size. A fact may sit up to half an edge from the centre of its Gobbo Voxel on
each axis. How the distance spreads around `centrePm` is statistics, and
belongs to the analysis above the datum.

The centre distance is exact. On each axis the index `i` of a Gobbo Voxel at
its depth is read from `pathInt` (bit 4 of each octant digit is x, bit 2 is
y, bit 1 is z), and its centre in 2^61 parts of the datum edge is
`c = (2·i + 1) · 2^(60 − depth)`. Then

```
squared  = (cAx − cBx)² + (cAy − cBy)² + (cAz − cBz)²
centrePm = isqrt( floor( squared · 10^42 / 2^122 ) )
```

## 12. A table

A table is a header row and data rows, every cell text. It becomes records
by one rule, with nothing guessed:

1. The caller names, by its exact header text, the column of the latitude,
   of the longitude, of the time and of the Assignment, and, when the table
   has them, of the height and of the position error. The value columns are
   the columns the caller names, or every other column.
2. Two columns with the same header, a named header the table does not have,
   one column named twice, a header cell that is not text by 6.2, or a
   `source`, `createdAt` or `factKind` that 6.1 refuses, are REFUSED for the
   whole table.
3. Each value cell that is not empty becomes one record: S, T and A from
   the cells of its row, M the header of its column exactly as written, and P
   the cell exactly as written. `source`, `createdAt` and `factKind` are
   given once by the caller.
4. An empty height cell is "height not stated". An empty error cell is
   "error not stated". An empty value cell states nothing and makes no
   record.
5. A row with a different count of cells, with an empty latitude, longitude,
   time or Assignment cell, or with any cell that is REFUSED, makes no
   record at all. Its place, time and Assignment are checked whatever its
   value cells hold. It is reported with its row number (from 0) and the
   reason. A row is never dropped silently.

The records come in row order, then column order.

In a database build the table is the database's own table: every value cell
goes through the record maker of section 9, and the query that reads the
table keeps rules 3 to 5.

## 13. Conformance

The pack file `conformance/stamp-line-4-vectors.json` holds, for this line:
decimal texts with their `fx` and float64 bits, error sizes with their
depth, Gobbo Voxels from numbers and from letters (with and without a height
and an error), time texts with their cells, Unix counts, time containment,
record ID and fact ID cases with the vector of each record (as the SHA-256
of its 512 numbers, each as 8 bytes big-endian), records made from stated
input, comparisons, tables, and every input that must be REFUSED. An
implementation conforms to this line when it reproduces every answer and
refuses every refusal.
