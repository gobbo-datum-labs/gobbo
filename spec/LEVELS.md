# Levels: the edge of every Gobbo Voxel and the digits that reach it

Part of the Gobbo STAMP Standard, datum `gobbo:v1`. This document defines no
identity and changes no answer of any line. It holds for every line.

## 1. Level and edge

A level (also called a depth) is a whole number from 0 to 60. The Gobbo Voxel
at level 0 is the whole datum, a box 10^21 picometres (1,000,000 km) on each
edge. Each level halves the edge:

    edge(level) = 10^21 / 2^level   picometres

`edgePm` is that edge in whole picometres, rounded down.

## 2. The digits that reach a level

A latitude or longitude can be written three ways: degrees, minutes and
seconds; degrees and decimal minutes; decimal degrees. For each way, the row
of a level gives the fewest digits whose last digit steps no further than one
edge of that level. A height is written in metres, and the row gives the
fewest decimals of a metre the same way.

The rule uses whole numbers only.

    DEGREE_PM = 111,319,490,793,273,573
    ROOT_PM   = 10^21
    W         = DEGREE_PM x 2^level

`DEGREE_PM` is one degree of arc along the equator of WGS 84 in picometres
(2 x pi x 6,378,137 m / 360, to the nearest picometre).

| Field | Rule |
|---|---|
| `ddDecimals` | The smallest n >= 0 with W <= ROOT_PM x 10^n. |
| `dmUnit`, `dmDecimals` | If W <= ROOT_PM: `degree`, 0. Otherwise `minute` and the smallest n >= 0 with W <= ROOT_PM x 60 x 10^n. |
| `dmsUnit`, `dmsDecimals` | If W <= ROOT_PM: `degree`, 0. Otherwise, if W <= ROOT_PM x 60: `minute`, 0. Otherwise `second` and the smallest n >= 0 with W <= ROOT_PM x 3600 x 10^n. |
| `heightDecimals` | The smallest n >= 0 with 10^12 x 2^level <= ROOT_PM x 10^n. |

A unit of `degree` means whole degrees are enough. A unit of `minute` means
degrees and minutes must be written. A unit of `second` means degrees,
minutes and seconds must be written. The decimals belong to the unit named.

The degree is measured on the equator, where a degree of longitude is
longest. A degree of latitude is at most 0.34% longer (111,693,979,559,127,503
picometres at the poles), and the table is the same with that length, so the
digits are enough anywhere on the ellipsoid.

## 3. The row and the table

An implementation MUST give the row of a level and the table of all 61 rows,
level 0 first. A row has these fields:

| Field | Meaning |
|---|---|
| `level` | The level, 0 to 60. |
| `edgePm` | The edge of the Gobbo Voxel in whole picometres, rounded down. |
| `dmsUnit` | Degrees, minutes, seconds: the smallest unit that must be written (`degree`, `minute` or `second`). |
| `dmsDecimals` | Degrees, minutes, seconds: the decimals of that unit. |
| `dmUnit` | Degrees and decimal minutes: the smallest unit that must be written (`degree` or `minute`). |
| `dmDecimals` | Degrees and decimal minutes: the decimals of that unit. |
| `ddDecimals` | Decimal degrees: the decimals of a degree. |
| `heightDecimals` | Height: the decimals of a metre. |

A level that is not a whole number from 0 to 60 MUST be refused.

## 4. What the table is not

The datum never reads written digits as an error. The level of a record
comes from its stated error, and a position recorded with no error is read as
exact ([size line](STAMP_LINE_4.md), section 4). The table tells a person or
a program how many digits a writing must carry to tell apart neighbouring
Gobbo Voxels of a level. It does not turn digits into a level.

## 5. Conformance

[`../conformance/level-table-vectors.json`](../conformance/level-table-vectors.json)
holds all 61 rows and the levels that must be refused. An implementation
conforms when it gives every row exactly.

## 6. The table

<!-- level-table:start -->
| Level | Edge | `edgePm` | Degrees, minutes, seconds | Degrees, decimal minutes | Decimal degrees | Height |
|---|---|---|---|---|---|---|
| 0 | 1,000,000 km | 1000000000000000000000 | whole degrees | whole degrees | whole degrees | whole metres |
| 1 | 500,000 km | 500000000000000000000 | whole degrees | whole degrees | whole degrees | whole metres |
| 2 | 250,000 km | 250000000000000000000 | whole degrees | whole degrees | whole degrees | whole metres |
| 3 | 125,000 km | 125000000000000000000 | whole degrees | whole degrees | whole degrees | whole metres |
| 4 | 62,500 km | 62500000000000000000 | whole degrees | whole degrees | whole degrees | whole metres |
| 5 | 31,250 km | 31250000000000000000 | whole degrees | whole degrees | whole degrees | whole metres |
| 6 | 15,625 km | 15625000000000000000 | whole degrees | whole degrees | whole degrees | whole metres |
| 7 | 7,813 km | 7812500000000000000 | whole degrees | whole degrees | whole degrees | whole metres |
| 8 | 3,906 km | 3906250000000000000 | whole degrees | whole degrees | whole degrees | whole metres |
| 9 | 1,953 km | 1953125000000000000 | whole degrees | whole degrees | whole degrees | whole metres |
| 10 | 977 km | 976562500000000000 | whole degrees | whole degrees | whole degrees | whole metres |
| 11 | 488 km | 488281250000000000 | whole degrees | whole degrees | whole degrees | whole metres |
| 12 | 244 km | 244140625000000000 | whole degrees | whole degrees | whole degrees | whole metres |
| 13 | 122 km | 122070312500000000 | whole degrees | whole degrees | whole degrees | whole metres |
| 14 | 61.0 km | 61035156250000000 | whole minutes | whole minutes | 1 decimal of a degree | whole metres |
| 15 | 30.5 km | 30517578125000000 | whole minutes | whole minutes | 1 decimal of a degree | whole metres |
| 16 | 15.3 km | 15258789062500000 | whole minutes | whole minutes | 1 decimal of a degree | whole metres |
| 17 | 7.63 km | 7629394531250000 | whole minutes | whole minutes | 2 decimals of a degree | whole metres |
| 18 | 3.81 km | 3814697265625000 | whole minutes | whole minutes | 2 decimals of a degree | whole metres |
| 19 | 1.91 km | 1907348632812500 | whole minutes | whole minutes | 2 decimals of a degree | whole metres |
| 20 | 0.95 km | 953674316406250 | whole seconds | 1 decimal of a minute | 3 decimals of a degree | whole metres |
| 21 | 477 m | 476837158203125 | whole seconds | 1 decimal of a minute | 3 decimals of a degree | whole metres |
| 22 | 238 m | 238418579101562 | whole seconds | 1 decimal of a minute | 3 decimals of a degree | whole metres |
| 23 | 119 m | 119209289550781 | whole seconds | 2 decimals of a minute | 3 decimals of a degree | whole metres |
| 24 | 59.6 m | 59604644775390 | whole seconds | 2 decimals of a minute | 4 decimals of a degree | whole metres |
| 25 | 29.8 m | 29802322387695 | 1 decimal of a second | 2 decimals of a minute | 4 decimals of a degree | whole metres |
| 26 | 14.9 m | 14901161193847 | 1 decimal of a second | 3 decimals of a minute | 4 decimals of a degree | whole metres |
| 27 | 7.45 m | 7450580596923 | 1 decimal of a second | 3 decimals of a minute | 5 decimals of a degree | whole metres |
| 28 | 3.73 m | 3725290298461 | 1 decimal of a second | 3 decimals of a minute | 5 decimals of a degree | whole metres |
| 29 | 1.86 m | 1862645149230 | 2 decimals of a second | 3 decimals of a minute | 5 decimals of a degree | whole metres |
| 30 | 0.93 m | 931322574615 | 2 decimals of a second | 4 decimals of a minute | 6 decimals of a degree | 1 decimal of a metre |
| 31 | 466 mm | 465661287307 | 2 decimals of a second | 4 decimals of a minute | 6 decimals of a degree | 1 decimal of a metre |
| 32 | 233 mm | 232830643653 | 3 decimals of a second | 4 decimals of a minute | 6 decimals of a degree | 1 decimal of a metre |
| 33 | 116 mm | 116415321826 | 3 decimals of a second | 5 decimals of a minute | 6 decimals of a degree | 1 decimal of a metre |
| 34 | 58.2 mm | 58207660913 | 3 decimals of a second | 5 decimals of a minute | 7 decimals of a degree | 2 decimals of a metre |
| 35 | 29.1 mm | 29103830456 | 4 decimals of a second | 5 decimals of a minute | 7 decimals of a degree | 2 decimals of a metre |
| 36 | 14.6 mm | 14551915228 | 4 decimals of a second | 6 decimals of a minute | 7 decimals of a degree | 2 decimals of a metre |
| 37 | 7.28 mm | 7275957614 | 4 decimals of a second | 6 decimals of a minute | 8 decimals of a degree | 3 decimals of a metre |
| 38 | 3.64 mm | 3637978807 | 4 decimals of a second | 6 decimals of a minute | 8 decimals of a degree | 3 decimals of a metre |
| 39 | 1.82 mm | 1818989403 | 5 decimals of a second | 7 decimals of a minute | 8 decimals of a degree | 3 decimals of a metre |
| 40 | 0.91 mm | 909494701 | 5 decimals of a second | 7 decimals of a minute | 9 decimals of a degree | 4 decimals of a metre |
| 41 | 455 µm | 454747350 | 5 decimals of a second | 7 decimals of a minute | 9 decimals of a degree | 4 decimals of a metre |
| 42 | 227 µm | 227373675 | 6 decimals of a second | 7 decimals of a minute | 9 decimals of a degree | 4 decimals of a metre |
| 43 | 114 µm | 113686837 | 6 decimals of a second | 8 decimals of a minute | 9 decimals of a degree | 4 decimals of a metre |
| 44 | 56.8 µm | 56843418 | 6 decimals of a second | 8 decimals of a minute | 10 decimals of a degree | 5 decimals of a metre |
| 45 | 28.4 µm | 28421709 | 7 decimals of a second | 8 decimals of a minute | 10 decimals of a degree | 5 decimals of a metre |
| 46 | 14.2 µm | 14210854 | 7 decimals of a second | 9 decimals of a minute | 10 decimals of a degree | 5 decimals of a metre |
| 47 | 7.11 µm | 7105427 | 7 decimals of a second | 9 decimals of a minute | 11 decimals of a degree | 6 decimals of a metre |
| 48 | 3.55 µm | 3552713 | 7 decimals of a second | 9 decimals of a minute | 11 decimals of a degree | 6 decimals of a metre |
| 49 | 1.78 µm | 1776356 | 8 decimals of a second | 10 decimals of a minute | 11 decimals of a degree | 6 decimals of a metre |
| 50 | 0.89 µm | 888178 | 8 decimals of a second | 10 decimals of a minute | 12 decimals of a degree | 7 decimals of a metre |
| 51 | 444 nm | 444089 | 8 decimals of a second | 10 decimals of a minute | 12 decimals of a degree | 7 decimals of a metre |
| 52 | 222 nm | 222044 | 9 decimals of a second | 10 decimals of a minute | 12 decimals of a degree | 7 decimals of a metre |
| 53 | 111 nm | 111022 | 9 decimals of a second | 11 decimals of a minute | 13 decimals of a degree | 7 decimals of a metre |
| 54 | 55.5 nm | 55511 | 9 decimals of a second | 11 decimals of a minute | 13 decimals of a degree | 8 decimals of a metre |
| 55 | 27.8 nm | 27755 | 10 decimals of a second | 11 decimals of a minute | 13 decimals of a degree | 8 decimals of a metre |
| 56 | 13.9 nm | 13877 | 10 decimals of a second | 12 decimals of a minute | 13 decimals of a degree | 8 decimals of a metre |
| 57 | 6.94 nm | 6938 | 10 decimals of a second | 12 decimals of a minute | 14 decimals of a degree | 9 decimals of a metre |
| 58 | 3.47 nm | 3469 | 10 decimals of a second | 12 decimals of a minute | 14 decimals of a degree | 9 decimals of a metre |
| 59 | 1.73 nm | 1734 | 11 decimals of a second | 13 decimals of a minute | 14 decimals of a degree | 9 decimals of a metre |
| 60 | 0.87 nm | 867 | 11 decimals of a second | 13 decimals of a minute | 15 decimals of a degree | 10 decimals of a metre |
<!-- level-table:end -->
