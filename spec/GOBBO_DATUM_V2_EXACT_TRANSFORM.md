# Gobbo Datum V2 — Exact Fixed-Point Transform (Identity Epoch v2)

Status: **NORMATIVE and FROZEN**.
Datum: `gobbo:v1` (unchanged octree/frame/labels) at **identity epoch 2** (new transform arithmetic).
Effective date: `2026-07-13`
Reference implementations: TypeScript `ts/src/gobbo-exact.ts`, Python `gobbo/core/gobbo_exact.py`.
Conformance fixtures: [`conformance/gobbo-golden-vectors.json`](../conformance/gobbo-golden-vectors.json) (`"identityEpoch": 2`).

This document is complete enough for a clean-room port. A port that reproduces
the golden fixtures bit-for-bit (every `ecefPm` integer, every `fxTrace`
intermediate, every `pathOct`) is v2-conformant. A port that deviates on any
integer is non-conformant.

---

## 1. Scope and rationale

Identity epoch v1 rounded input coordinates to integer **millimeters** and used
platform `sin`/`cos`/`sqrt` (libm). That capped true resolution near depth 40
(cell ≈ 0.9 mm) and achieved cross-platform parity only because mm-rounding
absorbed libm unit-in-last-place differences. Identity epoch v2 replaces both
with an **exact integer pipeline**: all identity-path arithmetic is arbitrary-
precision integer ("BigInt") decimal fixed point, with one frozen rounding
rule, deterministic trigonometry, and a **picometer** voxel grid. The result:
the same input bits produce the same voxel on every platform, at every depth
0–60, by construction — no libm, no floating-point environment dependence.

Everything the v1 spec froze about the **frame and octree** is unchanged:

- ECEF-aligned root Gobbo Voxel, edge 10^9 m, centred at the ECEF origin.
- Offset-only Gobbo grid (no rotation): `G = ECEF + 5·10^8 m` per axis.
- Octant labels `label = (x_bit << 2) | (y_bit << 1) | z_bit`, `pathOct`,
  `pathInt` base-8 fold, `MAX_DEPTH = 60`.
- 9D semantics, G-Line / H-Plane / N-Line, STAMP relationships.

What changed is **how a coordinate becomes a grid index** (§10 has the full
v1→v2 delta table).

## 2. Normative language

"MUST", "MUST NOT", "SHOULD", "MAY" are normative. Every numbered algorithm in
this document is FROZEN: a change to any of them is an identity-epoch break
and requires a new epoch number.

## 3. Fixed-point representation

- Scale: **FX = 10^30**. A quantity `q` in SI units (meters, radians, or
  dimensionless) is represented by the integer `q_fx ≈ q · 10^30`.
- Degrees are also carried at FX scale during input normalization.
- All representable integers are signed, arbitrary precision. Intermediate
  products reach ~10^67; implementations MUST NOT overflow (use BigInt /
  BigInteger / Python int / Kotlin BigInteger / Swift attaswift BigInt or
  equivalent).

### 3.1 Floor division (helper)

`floorDiv(n, d)`, `d > 0`: quotient rounded toward **negative infinity**.
Languages whose integer division truncates toward zero (JS BigInt, Kotlin,
Swift, C) MUST correct negative operands:

```
q = n / d            // truncating
if (n % d != 0 and n < 0) q = q - 1
```

### 3.2 THE frozen rounding rule

```
roundDiv(n, d) = floorDiv(2n + d, 2d),   d > 0
```

Round-half-**up** (ties toward +infinity) with floor semantics, valid for
negative `n`: `roundDiv(-3, 2) = -1`, `roundDiv(3, 2) = 2`,
`roundDiv(-1, 2) = 0`. This is the ONLY rounding used on the identity path
(plus `ceilDiv` in §8/§9 cell bounds and margin radii, and `floorDiv` in the
encode formula itself).

### 3.3 Ceiling division (helper)

```
ceilDiv(n, d) = floorDiv(n + d - 1, d),   d > 0
```

### 3.4 Fixed-point multiply

```
mulFx(a, b) = roundDiv(a * b, FX)
```

## 4. Frozen constants (decimal strings are the normative source)

| Symbol | Normative decimal string | FX integer (check value) |
|---|---|---|
| `PI` | `3.141592653589793238462643383279502884197` (40 sig. digits) | `PI_FX = 3141592653589793238462643383280` |
| `HALF_PI_FX` | `roundDiv(PI_FX, 2)` | `1570796326794896619231321691640` |
| `A` (WGS-84 semi-major) | `6378137` (exact) | `A_FX = 6378137 · 10^30` |
| `B` (WGS-84 semi-minor) | `6356752.314245` (exact, 6 decimals) | `B_FX = 6356752314245 · 10^24` |
| `E2` (first eccentricity²) | computed, §4.1 | `E2_FX = 6694379990197413546781985667` |
| `FX` | `10^30` | — |
| `FX_PER_PICOMETER` | `10^18` | — |
| `ROOT_PICOMETERS` | `10^21` (= 10^9 m) | — |
| `GOBBO_OFFSET_PM` | `5 · 10^20` (= 5·10^8 m) | — |
| `MAX_DEPTH` | `60` | — |

### 4.1 E2 derivation (frozen operation order)

```
E2_FX = FX − roundDiv(B_FX · B_FX, roundDiv(A_FX · A_FX, FX))
```

The check value above (≈ 0.006694379990197413546781985667) MUST be reproduced
exactly; do not substitute a literal E2 from other WGS-84 sources.

Also derived once: `ONE_MINUS_E2_FX = FX − E2_FX`.

## 5. Input canonicalization

### 5.1 Float64 → fixed point (exact)

A finite IEEE-754 float64 is the exact dyadic rational `s · M · 2^E`:

1. Extract the raw bits (big-endian view or bit-cast).
2. `sign = −1` if bit 63 set, else `+1`; `rawExp` = bits 62..52;
   `frac` = bits 51..0.
3. Normal (`rawExp ≠ 0`): `M = frac | 2^52`, `E = rawExp − 1023 − 52`.
   Subnormal (`rawExp = 0`): `M = frac`, `E = −1074`. Zero (±0) → `0`.
4. If `E ≥ 0`: `magnitude = M · FX · 2^E` (exact).
   If `E < 0`: `magnitude = roundDiv(M · FX, 2^(−E))` (ONE frozen rounding).
5. Result = `sign · magnitude`.

Same float64 bits → same fixed-point integer on every platform, by
construction. Non-finite inputs MUST be rejected.

Check value: `float64ToFx(0.1) = roundDiv(3602879701896397 · FX, 2^55)`.

### 5.2 Decimal string → fixed point (exact)

Plain decimal only (`[+-]?digits[.digits]?`, no exponent notation). Digits
convert exactly; if more than 30 fractional digits are supplied, apply
`roundDiv` once by the excess power of ten. The float64 path (§5.1) and the
string path agree whenever the decimal string is exactly representable in
float64 (e.g. `"38.5"`, `"-90.25"`).

### 5.3 Latitude / longitude normalization (fixed point, degrees)

```
lat  → clamp to [−90·FX, +90·FX]
lon  → floorMod(lon + 180·FX, 360·FX) − 180·FX        // range [−180, 180)
```

`floorMod` = remainder made non-negative (add the modulus if negative).
`−181° → 179°`; `+180° → −180°`.

### 5.4 Degrees → radians

```
radFx = roundDiv(degFx · PI_FX, 180 · FX)
```

## 6. Deterministic elementary functions

### 6.1 Integer square root

`isqrt(n) = floor(sqrt(n))`, `n ≥ 0`, by Newton iteration with frozen
termination:

```
if n < 2: return n
x = 2^ceil(bitLength(n) / 2)         // any power-of-two upper bound ≥ √n
loop:
  next = floorDiv(x + floorDiv(n, x), 2)
  if next >= x: return x
  x = next
```

Fixed-point form: `isqrtFx(v) = isqrt(v · FX)` — the FX-scale square root of
an FX-scale value (floor, NOT roundDiv; frozen).

### 6.2 Range reduction (frozen)

For an FX-scale radian angle `rad`:

```
k = roundDiv(rad, HALF_PI_FX)        // nearest quadrant, half-up
r = rad − k · HALF_PI_FX             // r ∈ ≈[−π/4, +π/4]
q = ((k mod 4) + 4) mod 4            // 0..3
```

Identity-path angles are bounded (`|φ| ≤ π/2`, `λ ∈ [−π, π)`), so `k ∈
[−2, 2]` and the reduction incurs at most 2·(π truncation error) ≈ 10^-39 rad
— below one FX unit.

### 6.3 Taylor sine on the reduced range (frozen recurrence AND order)

```
x2 = mulFx(x, x)
t = x;  sum = x
for k = 1, 2, 3, ...:
  t = mulFx(t, x2)
  t = roundDiv(t, (2k)(2k+1))
  t = −t
  sum = sum + t
  stop when t == 0
```

### 6.4 Taylor cosine on the reduced range (frozen recurrence AND order)

```
x2 = mulFx(x, x)
t = FX;  sum = FX
for k = 1, 2, 3, ...:
  t = mulFx(t, x2)
  t = roundDiv(t, (2k−1)(2k))
  t = −t
  stop when t == 0 (before accumulating)
  sum = sum + t
```

Note the asymmetry is intentional and frozen: sine accumulates the term then
tests; cosine tests then accumulates. Both terminate deterministically because
`|x| ≲ π/4` makes the term sequence strictly decrease to 0 at FX scale
(≈ 25 terms).

### 6.5 Quadrant recombination (frozen)

```
sinFx(rad): q=0 → sinT(r);  q=1 → cosT(r);  q=2 → −sinT(r);  q=3 → −cosT(r)
cosFx(rad): q=0 → cosT(r);  q=1 → −sinT(r); q=2 → −cosT(r);  q=3 → sinT(r)
```

Frozen check values (FX scale):

```
sinFx(FX)  = 841470984807896506652502321630        // sin(1 rad)
cosFx(FX)  = 540302305868139717400936607442
degFxToRadFx(30·FX) = 523598775598298873077107230547
sinFx(30°) = 500000000000000000000000000001
cosFx(30°) = 866025403784438646763723170751
sinFx(45°) = 707106781186547524400844362104
cosFx(45°) = 707106781186547524400844362106
sinFx(90°) = FX exactly;  cosFx(90°) = 0 exactly
```

## 7. LLA → ECEF (FROZEN operation order — normative)

Inputs: FX-scale degrees (`lat`, `lon`) and FX-scale meters (`alt`).
Output: FX-scale ECEF meters.

```
1. lat ← clampLat(lat);        lon ← normalizeLon(lon)             (§5.3)
2. φ = degToRad(lat);          λ = degToRad(lon)                   (§5.4)
3. s = sinFx(φ);  c = cosFx(φ);  sλ = sinFx(λ);  cλ = cosFx(λ)     (§6)
4. t = FX − mulFx(E2_FX, mulFx(s, s))
5. w = isqrtFx(t)                        // √(1 − E2·s²), floor
6. N = roundDiv(A_FX · FX, w)            // prime vertical radius
7. Nh = N + alt
   x = mulFx(mulFx(Nh, c), cλ)
   y = mulFx(mulFx(Nh, c), sλ)
8. Nr = mulFx(N, ONE_MINUS_E2_FX)
   z = mulFx(Nr + alt, s)
```

Every step, including the nesting order of the two `mulFx` calls in step 7, is
frozen. The golden fixtures publish the full intermediate trace
(`fxTrace`: `phiFx, lambdaFx, sinPhiFx, cosPhiFx, sinLambdaFx, cosLambdaFx,
wFx, nFx, nReducedFx, xFx, yFx, zFx`) for three points so a port can verify
each step in isolation.

### 7.1 Picometer quantum (identity output unit)

```
pm = roundDiv(fx, FX_PER_PICOMETER)      // FX meters → integer picometers
```

Canonical identity transform: `llaToEcefPm(lat, lon, alt)` = §5.1 canonicalize
each float64 input → §7 → §7.1 per axis. `ecefFloatToPm(x)` = §5.1 → §7.1
(for callers that already hold ECEF float64s, e.g. route pipelines; this too is
exact-dyadic and deterministic).

Observed agreement with the legacy float64 transform: max **4.0 nm** over
20,000 random points (the float64 path's own accumulated ULP error).

### 7.2 Frozen golden anchors (LLA float64 → ECEF pm)

| Point | lat, lon, alt | xPm | yPm | zPm |
|---|---|---|---|---|
| pentagon | 38.870996167380284, −77.05597707092063, 0 | 1113796394652687890 | −4845977508123475344 | 3981177173667379825 |
| equator-prime-meridian | 0, 0, 0 | 6378137000000000000 | 0 | 0 |
| sydney | −33.865, 151.209, 100 | −4646316523300105833 | 2553383784426164000 | −3534078129150580077 |
| svalbard | 78.22, 15.63, 50 | 1258025612967468601 | 351957216221479937 | 6222046064054351819 |
| north-pole | 90, 0, 0 | 0 | 0 | 6356752314245000000 |
| south-pole | −90, 0, 0 | 0 | 0 | −6356752314245000000 |
| midwest-cruise | 38.5, −90.2, 10668 | −17475660780480345 | −5006387700747882519 | 3955670380641428690 |
| antimeridian | −12.25, 180, 25 | −6233877748419233834 | 0 | −1344446679936450890 |
| near-antimeridian-west | 12.5, −179.999999, 3000 | −6230855206963541438 | −108748938302 | 1372104425858790743 |
| dead-sea-depression | 31.5, 35.5, −430 | 4431121217524359143 | 3160688047471463999 | 3313062343177539245 |

The complete set (with voxel encodings and traces) lives in the golden
fixture; this table is the human-readable seed.

## 8. Picometer voxel core

```
gPm  = GOBBO_OFFSET_PM + ecefPm                       // per axis
domain: 0 ≤ gPm < ROOT_PICOMETERS, else REJECT ("Point outside the root Gobbo Voxel")
```

### 8.1 THE encode formula (one formula at every depth 0–60)

```
index(gPm, d) = floorDiv(gPm · 2^d, ROOT_PICOMETERS),  clamped to [0, 2^d)
```

The three per-axis indices at depth `d` fold to `pathOct`/`pathInt` exactly as
in v1: bit `b` of the depth-`level` label reads bit `(d − 1 − level)` of the
axis index, `label = (x_bit << 2) | (y_bit << 1) | z_bit`. (Equivalently: the
v1 halving loop over an exact grid — identical output, and the index form is
the ONE formula the datum guarantees at every level.)

### 8.2 pm-exact decode (half-open cells)

A pm value `p` is in cell `i` at depth `d` **iff** `index(p, d) = i`.
Therefore:

```
minPm(i, d)          = ceilDiv(i · ROOT_PICOMETERS, 2^d)     // inclusive
maxPmExclusive(i, d) = minPm(i + 1, d)                       // exclusive
```

These bounds are definitionally consistent with the encoder:
`index(p,d) = i ⟺ minPm(i,d) ≤ p < minPm(i+1,d)`. The float64-exact meter
decode (`gridIndexToGobboMeters` hi/lo split) is retained unchanged for
display; pm bounds are authoritative for identity.

### 8.3 Centre doctrine (normative)

**a Gobbo Voxel has exactly one reference point, its centre — the
seam point inside the parent where all eight children meet.**

1. **One reference point.** The centre is used for every voxel-to-voxel
   vector (distance, Gobbo Azimuth / Gobbo Tilt 2TD, pairwise lines, GHN NED
   decomposition — the segment frame is the GHN basis at the origin voxel's
   centre), for the voxel's own dims 7–9, and for LLA. Vectors between
   voxels of different depths also run centre to centre.
2. **Center.** A voxel's CENTER is expressed **exactly** as the lowest lattice
   point of child octant 7 — the one child whose every axis starts at the
   seam where all eight children meet:

   ```
   childPathInt = pathInt · 8 + 7        (pathOct: append digit "7")
   childDepth   = depth + 1
   centerGPm    = minPm(childAxisIndex, childDepth)          // per axis
   centerEcefPm = centerGPm − GOBBO_OFFSET_PM
   ```

   This is an exact integer lattice point — **never** a float `(min+max)/2`.
   This seam point is mathematically identical to the real-number midpoint of
   the (dyadic) voxel bounds; on the pm lattice both are ceilings of the same
   real value, so they agree exactly through depth 20 (where `2^{d+1}` divides
   `10^21`) and within 1 pm beyond. The integer path is the normative
   definition and is what every port implements
   (TS `getGobboCenterEcefPm`, Python `gobbo_center_ecef_pm`,
   Kotlin `Gobbo.voxelCenterEcefPm`).
3. **Round-trip rule.** The centre (half a cell from every face) is the point
   that is converted to LLA and re-encoded. Cell bounds are never converted
   to coordinates and re-encoded: a bound lies ON a face, so any conversion
   error — however small — can flip it into a neighboring cell, whereas the
   centre has half a cell of protection on every side.

**Guarantee (conformance-tested):** for any voxel at depth 5–55,
`center → LLA (display ecefToLla) → re-encode at the SAME depth` returns the
ORIGINAL voxel, exactly — the spherical-conversion error (a few nm with the
convergent, pole-stable `ecefToLla`) stays inside the parent (half a cell at
depth 55 is ≈ 13.9 nm). Test: `tests/test_center_doctrine.py` (also proves that every one of the
eight children touches the centre on every axis).

Display support (non-identity, but pinned for port parity):

- `pmToMeters(pm)` splits the pm integer into whole meters + sub-meter
  remainder before float conversion, so each conversion stays exact even when
  `|pm|` exceeds the 2^53 float64 mantissa.
- `ecefToLla` iterates to the full float64 fixed point (`newLat == lat`) and
  uses the pole-stable altitude form `alt = p·cosφ + z·sinφ − a·√(1−e²sin²φ)`.

## 9. Sphere-in-Voxel containment law (identity epoch v2)

### 9.1 Margin radius (frozen integer form)

```
p = precisionMeters as float64;   if non-finite → 5;   if < 0.001 → 0.001
p_fx = float64ToFx(p)
r_pm = ceilDiv(23 · p_fx, 20 · FX_PER_PICOMETER)
```

(23/20 is the exact form of the frozen 1.15 containment factor; the ceiling
guarantees the margin never under-covers.)

### 9.2 Deepest candidate depth (deterministic)

The deepest depth whose cell could possibly hold a sphere of radius `r_pm`:

```
deepestCandidateDepth(r) = the largest d in [0, 60] with 2^d · 2r ≤ ROOT_PICOMETERS
                           (r ≤ 0 → 60;  2r > ROOT_PICOMETERS → −1)
```

Computed by integer doubling — v1's float `log2` starting depth is removed
(it was not cross-platform deterministic).

### 9.3 Selection rule (normative)

```
selected depth = the DEEPEST d in [0, deepestCandidateDepth(r_pm)] such that
                 for EVERY axis:
                 floorDiv((gPm − r)·2^d, 10^21) == floorDiv((gPm + r)·2^d, 10^21)
                 (fallback: 0 if no d ≥ 1 qualifies)
```

Scan downward from the candidate depth; the predicate is monotone (a cell that
contains the interval is inside a parent cell that also contains it), so the
first success is the deepest-valid depth.

### 9.4 Theorem: containment can never disagree with encoding

**Claim.** If depth `d` is selected by §9.3, then for the voxel the encoder
(§8.1) returns at depth `d`, every point of the axis-aligned box
`[gPm − r, gPm + r]³` lies inside the voxel's half-open pm bounds (§8.2), i.e.
all six face distances are ≥ `r_pm`.

**Proof.** Fix an axis. `floor` is monotone non-decreasing, so for every
integer `p ∈ [gPm − r, gPm + r]`:
`index(gPm − r, d) ≤ index(p, d) ≤ index(gPm + r, d)`. The selection predicate
makes the two ends equal to some `i`; hence every `p` in the interval has
`index(p, d) = i` — and `index(gPm, d) = i` in particular, so `i` IS the
encoder's own cell. By §8.2, `index(p,d) = i ⟺ minPm(i,d) ≤ p < minPm(i+1,d)`,
so `gPm − r ≥ minPm(i,d)` and `gPm + r < minPm(i+1,d)` (integers, half-open),
which is exactly "face distance ≥ r" on both faces. The three axes are
independent, giving all six faces. ∎

Because the containment predicate literally **is** the encode formula applied
to the interval endpoints, no rounding scheme, depth, or point can ever make
containment and encoding disagree — the v1 failure mode (truncated mm cell
sizes producing ~32% violation at deep depths) is structurally impossible.

**Conformance result (reference implementation):** 100,000 random points ×
log-uniform radii (1 mm – 100 km): **0 violations**, and every selection was
deepest-valid (depth+1 violates whenever selection stopped early; > 1,000
boundary cases exercised). Test:
the reference TypeScript test suite.

### 9.5 Seam behavior (honest ascent)

A point lying EXACTLY on an octree seam plane (e.g. LLA (0,0,0): the Gobbo Y
and Z coordinates are exactly `5·10^20` pm, the root voxel's centre seam) has zero
face distance at every depth ≥ 1, so any positive uncertainty sphere ascends
to depth 0. This is correct Sphere-in-Voxel semantics ("the Gobbo Voxel
encapsulates the sphere — never the reverse"); v1's truncated grid spuriously reported deep
containment on seams. Real-world coordinates lie on a seam with probability
zero; fixed-depth encoding (`computeGobbo`) is unaffected.

## 10. What changed vs identity epoch v1

| Aspect | v1 | v2 |
|---|---|---|
| Identity arithmetic | float64 + libm `sin/cos/sqrt` | BigInt fixed point, FX = 10^30, frozen `roundDiv` |
| Trig / sqrt | platform libm | frozen Taylor series (§6.3–6.5) + integer Newton sqrt (§6.1) |
| Input quantum | round to integer **millimeters** | exact float64 canonicalization → integer **picometers** |
| Grid | mm lattice, truncated cell sizes at depth > 40 | pm lattice, exact index formula at every depth 0–60 |
| Encode formula | halving loop over mm ints | `floor(gPm · 2^d / 10^21)` (equivalent loop allowed) |
| Cell bounds | `minG_mm = i · (10^12 >> d)` (truncated) | `minPm = ceil(i · 10^21 / 2^d)` (exact, half-open) |
| Sphere-in-Voxel | float bounds + truncated mm cells (≈32% violation) | encoder's own formula on interval endpoints (0 violation, theorem §9.4) |
| Depth-candidate search | float `log2` start | integer doubling (§9.2) |
| Cross-platform parity | emergent (mm absorbs libm ULPs) | by construction (integer-only) |
| Effective resolution | ~depth 40 (0.9 mm cells = input quantum) | full depth 60 (0.87 nm cells ≫ 1 pm quantum) |

### 10.1 Migration note (identity epoch)

Voxel IDs are preserved for almost all inputs: the mm→pm change moves a
coordinate by at most 0.5 mm, so only points within **0.5 mm of a cell face**
(at the encoding depth) can shift by one cell — and points exactly on seams
now honestly ascend (§9.5). Because pathOct feeds stamp identity, **stamp IDs
reset once** at this epoch (coordinated with the parallel STAMP serialization
freeze — see [`STAMP_CANONICAL_V2.md`](STAMP_CANONICAL_V2.md)). Historical v1 vectors remain
decodable (`datumId` unchanged); the fixture's `identityEpoch: 2` header marks
regenerated vectors.

## 11. Public API contract (reference SDK)

Unchanged signatures, rewired internals (all identity paths go through §5–§9):

- `computeGobbo(lat, lon, alt, depth)` — fixed-depth encode.
- `computeGobboHigh(lat, lon, alt, precisionM)` — Sphere-in-Voxel encode.
- `computePathOct(lat, lon, alt, depth)` / `buildPathIntFromDepth` /
  `smallestCommonGobboVoxel` — same shapes.
- **New:** `computePathOctFromEcef(x, y, z, depth)` — identity encode from
  float64 ECEF (exact-dyadic canonicalization; for route pipelines and ports).
- **New:** `computePathIntFromEcefPm(xPm, yPm, zPm, depth)` — identity encode
  from EXACT ECEF integer picometers (no float anywhere; golden-vector proof
  that LLA-input and ECEF-pm-input encodes agree).
- **New:** `getMinGAndCellSizePm(pathInt, depth)` — pm-exact bounds (§8.2).
- **New:** `getGobboCenterEcefPm(pathInt, depth)` — centre-doctrine centre
  (seam point where all eight children meet, §8.3). `getGobboCenter` / `getGobboBoundsEcef` route their
  centers through it.
- **New (module `gobbo-exact`):** `llaToEcefPm`, `llaStringsToEcefPm`,
  `ecefFloatToPm`, `llaToEcefFxTrace`, `axisIndexPm`, `minPm`,
  `maxPmExclusive`, `chooseDepthForPrecisionPm`, `marginRadiusPm`, and the
  fixed-point primitives.
- **Deprecated (kept byte-stable):** `getMinGAndCellSizeMm`, `cellSizeMm`,
  `MIN_PRECISION_METERS`. The mm helpers do NOT feed stamp hashing (verified:
  stamp identity consumes `pathOct`/`depth`, never mm values).
- `llaToEcef` / `ecefToLla` (float64) remain exported for
  **display/visualization only** — NOT identity. Documented in-code.

## 12. Porter checklist (one file list, no improvisation)

Each port must reproduce the golden fixture bit-for-bit (`ecefPm`, `fxTrace`,
`pathOct`/`pathInt` from BOTH LLA and ECEF-pm inputs, `minGPm`/`maxGPm`,
`centerEcefPm`, `sphereInVoxel` depths). Language notes:

1. **Python** (`gobbo/core/gobbo_exact.py`, stdlib only). Python `int` is
   arbitrary precision and `//` is already floor division, so
   `roundDiv(n,d) = (2n+d)//(2d)` holds for negative `n` with no shim.
   Float64 canonicalization via `struct.pack('>d')` bit extraction, never
   `repr`. Tests: `tests/test_golden_vectors.py`, `tests/test_center_doctrine.py`.
2. **TypeScript** (`ts/src/gobbo-exact.ts`, native `BigInt`). `BigInt`
   division truncates toward zero: `floorDiv` corrects negative numerators.
   Float64 canonicalization via a `DataView` bit view.
3. **Kotlin/JVM** (`java.math.BigInteger`). `BigInteger.divide` truncates
   toward zero, so `floorDiv` subtracts 1 when the remainder is non-zero and
   the numerator is negative. Float64 canonicalization via
   `java.lang.Double.doubleToRawLongBits`. `BigInteger.TWO` needs Android API
   33+; use `BigInteger.valueOf(2)`.
4. **Swift** (an arbitrary-precision integer package such as
   `attaswift/BigInt`, MIT). `/` truncates toward zero and `%` is remainder,
   so `floorDiv` and the §6.2 quadrant use explicit floor forms. Float64
   canonicalization via `Double.bitPattern`; never `String(describing:)` or
   `Decimal`. No Foundation/libm trig on the identity path.
5. **Rust, Go, C** follow the same rules with their big-integer libraries
   (`num-bigint`, `math/big`, GMP or an equivalent).

Port-verification order: §3 primitives → §5.1 canonicalization checks →
§6 trig check values → §7 `fxTrace` (3 points) → §7.2 anchors → §8/§9 fixture
sweep → §8.3 center/round-trip conformance.

## 13. Decisions this spec pins that the design brief left open

1. **Trig termination asymmetry** (§6.3 vs §6.4): sine accumulates-then-tests,
   cosine tests-then-accumulates. Frozen as implemented.
2. **`isqrtFx` uses floor, not roundDiv** (§6.1) — the monotone integer sqrt;
   frozen.
3. **Two-step float→pm rounding** (`float64ToFx` then `fxToPm`, §7.1): the
   composition is frozen as-is (one rounding at FX scale, one at pm scale).
4. **Margin-radius pre-clamp stays in float64** (§9.1): non-finite → 5 m,
   min 0.001 m — unchanged v1 semantics; these comparisons are exact in
   float64.
5. **`deepestCandidateDepth` by integer doubling** (§9.2) replaces the v1
   float `log2` start depth.
6. **Seam ascent is correct behavior** (§9.5), not a defect.
7. **`smallestCommonGobboVoxel`** keeps float64 probe heuristics for depth
   selection but derives the returned identity through the exact pipeline.
