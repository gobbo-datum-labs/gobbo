# Gobbo 9D Voxel Datum + STAMP — Formal Primer

**Status:** Faithful condensed summary. This document introduces the frozen
normative specifications; it never overrides them. Where any wording here and
a frozen spec could be read differently, **the frozen spec wins**.

**Frozen sources of truth** (in the Gobbo Datum Labs repository,
`github.com/Adam-Gobbo/envelope_1`):

| Topic | Normative document |
|-------|--------------------|
| Formal geometry, GHN frame, 2TD, STAMP placement | `docs/GOBBO_9D_FORMAL_GEOMETRY_AND_STAMP_PLACEMENT.md` |
| Octree, `pathInt`, encoding pipeline | `docs/GOBBO_9D_VOXEL_FORMULA.md` |
| Exact transform, Identity Epoch v2 | `docs/spec/GOBBO_DATUM_V2_EXACT_TRANSFORM.md` |
| STAMP semantics + immutability | `docs/STAMP_CONCEPT.md` |
| STAMP canonical serialization `stampv:2` | `docs/spec/STAMP_CANONICAL_V2.md` |
| 2TD (Traverse/Tilt/Distance) | `docs/GOBBO_TRAVERSE_TILT_DISTANCE.md` |
| STAMP origination doctrine | `docs/STAMP_ORIGINATION_DOCTRINE.md` |

Conformance fixtures: `lib/__tests__/fixtures/gobbo-golden-vectors.json`
(identity epoch 2) and `lib/__tests__/fixtures/stamp-canonical-v2-vectors.json`.
A port that reproduces every integer in those fixtures is conformant; one
that deviates on any integer is not.

---

## 1. The datum (`gobbo:v1`)

- Root cube: edge L = 10⁹ m, ECEF-axis-aligned, centered at the ECEF origin.
- Gobbo grid: `G = ECEF + 5·10⁸ m` per axis (offset only; no rotation).
- Octree: each cell splits into 8 children; label
  `(x_bit << 2) | (y_bit << 1) | z_bit ∈ {0..7}`; depth d ∈ [0, 60].
- Spatial identity: `(pathInt, depth)`; `pathOct` is the octal digit string
  (one digit per level, leading zeros significant → depth is part of the
  identity).
- Cell edge `s_d = L / 2^d`; volume `V_d = s_d³`. Cells are half-open
  `[min, min + s_d)` per axis: depth-d voxels partition ℝ³ — every point is
  in exactly one voxel per depth.

## 2. The nine dimensions

| Dim | Quantity |
|-----|----------|
| 1–3 | Gobbo position (Gx, Gy, Gz) = ECEF + offset |
| 4 | Unix time (s) |
| 5 | Depth d |
| 6 | Volume V_d (m³) |
| 7–9 | GHN orientation parameters (θ, φ, ψ) at the voxel center — jointly a rotation R ∈ SO(3) whose columns are the local NED basis |

## 3. GHN frame at point P (ECEF)

- **G-Line**: û = P/|P| (up); d̂ = −û (down). Pure ECEF radial — NOT the
  ellipsoidal normal, NOT the geoid normal, NOT the plumb line.
- **H-Plane**: plane through P with normal û.
- **N-Line (Grid North)**: n̂ = normalize(k̂ − (k̂·û)û) with k̂ = (0,0,1) —
  the ECEF +Z projection onto the H-Plane. NOT magnetic north.
- East: ê = n̂ × û. Then {n̂, ê, d̂} is NED; {ê, n̂, û} is ENU.
- **Pole degeneracy (frozen fallback)**: iff |n_raw| < 10⁻¹⁰, project ECEF
  +Y instead, sign-flipped when û_z < 0 (so East = +X at both poles). At the
  ECEF origin itself: n̂=(0,0,1), ê=(0,1,0), d̂=(0,0,−1). No other fallback
  is conformant.

## 4. Two angular systems (never conflated)

For an ECEF displacement Δ = (Δx, Δy, Δz):

**System A — Gobbo Azimuth/Tilt (2TD), global:**

```
azimuth = atan2(Δy, −Δx)                ∈ [0°, 360°)     (−X = 0°, +Y = 90°)
tilt    = atan2(√(Δx²+Δy²), −Δz)        ∈ [0°, 180°]     (−Z = 0°, +Z = 180°)
```

Observer-independent; anchor for voxel-to-voxel vectors is the **LBF**
(minimum corner). Positive angles only. Mills convention: traverse
360° = 6400 mills; tilt 180° = 6400 mills (90° = 3200).

**System B — GHN local direction**, with ΔN = Δ·n̂, ΔE = Δ·ê, ΔU = Δ·û:

```
local azimuth = atan2(ΔE, ΔN)            ∈ [0°, 360°)
local tilt    = atan2(ΔU, √(ΔN²+ΔE²))    ∈ [−90°, +90°]
```

Frame varies with position. Both systems are simultaneously valid and
interconvertible; implementations MUST NOT return one under the other's
name.

**Distance** (both systems): the Euclidean norm √(Δx²+Δy²+Δz²). There is no
alternate metric.

## 5. Identity Epoch v2 (exact transform)

All identity-path arithmetic is arbitrary-precision integer decimal fixed
point at scale FX = 10³⁰, with ONE frozen rounding rule
`roundDiv(n,d) = floorDiv(2n+d, 2d)` (half-up):

1. **Input canonicalization**: a finite float64 is decomposed from its raw
   bits into the exact dyadic rational s·M·2^E → exact FX integer (one
   roundDiv for negative exponents). Same bits → same integer, always.
2. **LLA → ECEF**: frozen WGS-84 formulas (A = 6378137 m exact;
   B = 6356752.314245 m exact; E2 derived in a frozen operation order), with
   deterministic Taylor-series sin/cos (frozen recurrences, range reduction,
   quadrant recombination) and integer Newton isqrt. No platform libm on the
   identity path.
3. **Picometer quantum**: FX meters → integer picometers
   (`pm = roundDiv(fx, 10¹⁸)`). Root = 10²¹ pm.
4. **Encode**: per axis `index(gPm, d) = floorDiv(gPm · 2^d, 10²¹)`, clamped
   to [0, 2^d); indices interleave into pathOct/pathInt. Exact bounds:
   `minPm(i,d) = ceilDiv(i·10²¹, 2^d)`, half-open.
5. **Sphere-in-Cube (Law A.12)**: margin radius
   `r_pm = ceilDiv(23·p_fx, 20·10¹⁸)` (the exact 1.15 factor); selected
   depth = the deepest d where `index(gPm−r, d) == index(gPm+r, d)` on every
   axis. Because the containment predicate IS the encode formula on the
   interval endpoints, containment and encoding can never disagree
   (theorem, spec §9.4). Points exactly on octree seams honestly ascend.

**LBF lattice doctrine**: every referenced point is an LBF lattice point.
Anchor = own LBF at depth d. CENTER = LBF of child octant 7
(`pathInt·8 + 7`, depth+1) — an exact integer lattice point, never a float
midpoint. Only centers round-trip through LLA; corners travel as voxel
identities.

Float64 `ecefToLla` / `llaToEcef` remain for **display only** — never
identity.

## 6. STAMP

**Tuple** (atomic, frozen at mint): Spatial `(pathInt, depth)` — Temporal —
Assignment — Metric — Point. Corrections are new stamps
(`fact_kind = correction`); no row of the 5-tuple is ever updated.

**Canonical sentence (frozen template):**

```
At {voxel}@{depth} at {timeIso}, {assignment}'s {metric} of {value}.
```

**Canonical serialization `stampv:2`** (SHA-256 → 64-hex `stamp_id`):

- 14 fields, fixed order: datumId, pathOct, pathInt, depth, temporal,
  assignment, metric, point, pointValue, lat, lon, alt, source, createdAt.
- Grammar: version line `stampv:2`, then `key:<utf8ByteLen>:<value>` lines —
  length-prefixed, hence injective (no newline/boundary forgery possible).
- Strings: NFC-normalized, control characters U+0000–U+001F / U+007F
  rejected.
- Numbers: ECMAScript `Number::toString(10)` exactly (shortest round-trip;
  `100.0` → `"100"`; `-0` → `"0"`; NaN/±Inf rejected; e-notation only for
  ≥ 1e21 or < 1e-6).
- Temporal: INTEGER milliseconds since the Unix epoch (floor from finer
  resolutions). Lossless producer strings live outside the hash.
- v1 ids are append-only history; new mints MUST be v2.

**Origination doctrine**: the originator of the observation mints the STAMP.
Devices mint what they physically sense; servers mint what they fetch or
derive. Re-uploading received facts ("echo") is forbidden; content-address
collision is the dedupe.

## 7. Conformance

A port is conformant iff it reproduces, bit-for-bit:

1. the golden voxel vectors (every `ecefPm` integer, every `fxTrace`
   intermediate, every `pathOct`/`pathInt`, pm bounds, child-7 centers,
   sphere-in-cube depths), and
2. the `stampv:2` vectors (canonical bytes and SHA-256 digests, including
   the NFC pair, the emoji byte-length case, and the mandatory rejections).

Reference implementation: the TypeScript SDK
(`packages/gobbo-datum-ts-sdk`). This Python package is a verified port and
carries the same fixtures in its test suite.

---

*Copyright 2026 Gobbo Datum Labs. Inventor: Adam Gobbo. Apache-2.0; see
LICENSE, NOTICE, and TRADEMARKS.md in the package root.*
