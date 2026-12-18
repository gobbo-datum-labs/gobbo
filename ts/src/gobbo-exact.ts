// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

/**
 * Gobbo Datum identity epoch v2 — exact fixed-point transform core.
 *
 * NORMATIVE SPEC: spec/GOBBO_DATUM_V2_EXACT_TRANSFORM.md
 * This module is the TypeScript reference implementation of that spec. Every
 * algorithm here (rounding rule, float64 canonicalization, sin/cos/sqrt,
 * LLA→ECEF operation order, picometer quantum, encode/decode, Sphere-in-Voxel)
 * is FROZEN. Ports (Python, Kotlin, Swift) must reproduce these BigInt outputs
 * bit-for-bit; changing anything here is an identity-epoch break.
 *
 * Design: all identity-path arithmetic is BigInt decimal fixed-point at scale
 * FX = 10^30 (one unit = 10^-30 of the quantity's SI unit; angles in radians
 * at the same scale). A float64 input is an exact dyadic rational m * 2^e and
 * is converted EXACTLY (single frozen rounding at FX scale), so the same
 * float64 bits produce the same fixed-point value on every platform, by
 * construction — no libm, no platform trig, no unit-in-last-place drift.
 */

// ---------------------------------------------------------------------------
// Frozen scale and rounding rule
// ---------------------------------------------------------------------------

/** Fixed-point scale: 1.0 (SI unit) = 10^30 fixed-point units. FROZEN. */
export const FX = 10n ** 30n;

/** pm quantum: FX units per picometer. 1 pm = 10^-12 m, so 10^30 / 10^12 = 10^18. FROZEN. */
export const FX_PER_PICOMETER = 10n ** 18n;

/**
 * Floor division for BigInt (rounds toward negative infinity for any sign of
 * `n`; `d` must be > 0). JS BigInt `/` truncates toward zero, which differs
 * from floor for negative `n` — this helper pins floor semantics explicitly.
 */
export function floorDiv(n: bigint, d: bigint): bigint {
  if (d <= 0n) throw new Error("floorDiv: divisor must be > 0");
  const q = n / d;
  return n % d !== 0n && n < 0n ? q - 1n : q;
}

/**
 * THE one frozen rounding rule (identity epoch v2): round-half-up with FLOOR
 * semantics. roundDiv(n, d) = floor((2n + d) / (2d)), d > 0. Ties (exact .5)
 * always round toward +infinity, for negative n too:
 * roundDiv(-3, 2) = floor(-4/4) = -1;  roundDiv(3, 2) = floor(10/4) = 2.
 */
export function roundDiv(n: bigint, d: bigint): bigint {
  if (d <= 0n) throw new Error("roundDiv: divisor must be > 0");
  return floorDiv(2n * n + d, 2n * d);
}

/** Ceiling division for BigInt, d > 0. Used only for pm cell bounds and margin radii. */
export function ceilDiv(n: bigint, d: bigint): bigint {
  if (d <= 0n) throw new Error("ceilDiv: divisor must be > 0");
  return floorDiv(n + d - 1n, d);
}

/** Fixed-point multiply: (a·b) rescaled to FX with the frozen rounding rule. */
export function mulFx(a: bigint, b: bigint): bigint {
  return roundDiv(a * b, FX);
}

// ---------------------------------------------------------------------------
// Frozen constants (decimal strings are the normative source)
// ---------------------------------------------------------------------------

/** π to 40 significant digits. FROZEN decimal string (normative). */
export const PI_STRING = "3.141592653589793238462643383279502884197";
/** WGS-84 semi-major axis A in meters — exact integer. FROZEN. */
export const WGS84_A_STRING = "6378137";
/** WGS-84 semi-minor axis B in meters — exact to 6 decimals. FROZEN. */
export const WGS84_B_STRING = "6356752.314245";

/**
 * Parse a plain decimal string ("-123.456", "42") to FX fixed point.
 * Digits are exact; if more than 30 fractional digits are supplied the value
 * is rounded once with roundDiv. No exponent notation (identity inputs are
 * plain decimal by spec).
 */
export function parseDecimalToFx(s: string): bigint {
  const m = /^([+-]?)(\d+)(?:\.(\d+))?$/.exec(s.trim());
  if (!m) throw new Error(`parseDecimalToFx: invalid decimal string "${s}"`);
  const sign = m[1] === "-" ? -1n : 1n;
  const intPart = BigInt(m[2]);
  const fracDigits = m[3] ?? "";
  const f = BigInt(fracDigits.length);
  const unscaled = intPart * 10n ** f + BigInt(fracDigits === "" ? 0 : fracDigits);
  let magnitude: bigint;
  if (f <= 30n) {
    magnitude = unscaled * 10n ** (30n - f); // exact
  } else {
    magnitude = roundDiv(unscaled, 10n ** (f - 30n)); // one frozen rounding
  }
  return sign * magnitude;
}

/** π at FX scale. Frozen check value: 3141592653589793238462643383280 (rounded half-up from the 40-digit string). */
export const PI_FX = parseDecimalToFx(PI_STRING);
/** π/2 at FX scale = roundDiv(PI_FX, 2). Frozen check value: 1570796326794896619231321691640. */
export const HALF_PI_FX = roundDiv(PI_FX, 2n);
/** A at FX scale (exact). */
export const WGS84_A_FX = parseDecimalToFx(WGS84_A_STRING);
/** B at FX scale (exact). */
export const WGS84_B_FX = parseDecimalToFx(WGS84_B_STRING);
/**
 * First eccentricity squared at FX scale, computed exactly in fixed point:
 * E2_FX = FX − roundDiv(B_FX·B_FX, roundDiv(A_FX·A_FX, FX)). FROZEN ORDER.
 * Frozen check value: 6694379990197413546781985667n
 * (i.e. E2 = 0.006694379990197413546781985667).
 */
export const WGS84_E2_FX = FX - roundDiv(WGS84_B_FX * WGS84_B_FX, roundDiv(WGS84_A_FX * WGS84_A_FX, FX));
/** (1 − E2) at FX scale, derived once from the frozen E2. */
export const ONE_MINUS_E2_FX = FX - WGS84_E2_FX;

const DEG_180_FX = 180n * FX;
const DEG_360_FX = 360n * FX;
const DEG_90_FX = 90n * FX;

// ---------------------------------------------------------------------------
// Float64 canonicalization (exact dyadic → fixed point)
// ---------------------------------------------------------------------------

const F64_VIEW = new DataView(new ArrayBuffer(8));

/**
 * Convert a float64 to FX fixed point EXACTLY.
 *
 * A finite float64 is the exact dyadic rational M · 2^E (M = 53-bit mantissa
 * with implicit bit for normals, E = unbiased exponent − 52; subnormals use
 * E = −1074). We multiply/divide by powers of two in BigInt and apply the
 * frozen roundDiv exactly once (only when E < 0). Same bits in → same BigInt
 * out, on every platform, by construction.
 */
export function float64ToFx(v: number): bigint {
  if (!Number.isFinite(v)) throw new Error(`float64ToFx: non-finite input ${v}`);
  if (v === 0) return 0n; // covers -0 too
  F64_VIEW.setFloat64(0, v);
  const bits = F64_VIEW.getBigUint64(0);
  const sign = bits >> 63n === 1n ? -1n : 1n;
  const rawExp = Number((bits >> 52n) & 0x7ffn);
  const frac = bits & 0xfffffffffffffn;
  let mantissa: bigint;
  let e: number; // value = mantissa * 2^e
  if (rawExp === 0) {
    mantissa = frac; // subnormal
    e = -1074;
  } else {
    mantissa = frac | (1n << 52n);
    e = rawExp - 1023 - 52;
  }
  let magnitude: bigint;
  if (e >= 0) {
    magnitude = mantissa * FX * (1n << BigInt(e)); // exact
  } else {
    magnitude = roundDiv(mantissa * FX, 1n << BigInt(-e)); // one frozen rounding
  }
  return sign * magnitude;
}

/** Exact float64 meters → integer picometers (single frozen rounding). */
export function ecefFloatToPm(v: number): bigint {
  return fxToPm(float64ToFx(v));
}

/** FX (meters) → integer picometers: pm = roundDiv(fx, 10^18). FROZEN. */
export function fxToPm(fx: bigint): bigint {
  return roundDiv(fx, FX_PER_PICOMETER);
}

// ---------------------------------------------------------------------------
// Deterministic integer square root
// ---------------------------------------------------------------------------

/**
 * Monotone integer square root: isqrt(n) = floor(sqrt(n)), n >= 0.
 * BigInt Newton iteration with the standard frozen termination: start from a
 * power-of-two upper bound, iterate x' = floor((x + floor(n/x)) / 2) while
 * x' < x, return x.
 */
export function isqrt(n: bigint): bigint {
  if (n < 0n) throw new Error("isqrt: negative input");
  if (n < 2n) return n;
  // Initial guess: 2^ceil(bitLength/2) >= sqrt(n).
  let bits = 0n;
  for (let t = n; t > 0n; t >>= 1n) bits++;
  let x = 1n << ((bits + 1n) / 2n);
  for (;;) {
    const next = (x + n / x) >> 1n;
    if (next >= x) return x;
    x = next;
  }
}

/** Fixed-point square root: isqrtFx(v) = floor(sqrt(v·FX)) — the FX-scale sqrt of an FX-scale value. */
export function isqrtFx(v: bigint): bigint {
  if (v < 0n) throw new Error("isqrtFx: negative input");
  return isqrt(v * FX);
}

// ---------------------------------------------------------------------------
// Deterministic sin/cos (frozen range reduction + Taylor recurrence)
// ---------------------------------------------------------------------------

/**
 * Taylor sine on the reduced range (|x| ≲ π/4 at FX scale).
 * FROZEN recurrence and accumulation order:
 *   x2 = mulFx(x, x); t_1 = x; sum = t_1
 *   for k = 1, 2, ...: t ← mulFx(t, x2); t ← roundDiv(t, (2k)(2k+1)); t ← −t; sum ← sum + t
 * Terminate when t == 0 at FX scale.
 */
function sinTaylorFx(x: bigint): bigint {
  const x2 = mulFx(x, x);
  let t = x;
  let sum = x;
  for (let k = 1n; t !== 0n; k++) {
    t = mulFx(t, x2);
    t = roundDiv(t, 2n * k * (2n * k + 1n));
    t = -t;
    sum += t;
  }
  return sum;
}

/**
 * Taylor cosine on the reduced range. FROZEN recurrence and accumulation order:
 *   x2 = mulFx(x, x); t_0 = FX; sum = t_0
 *   for k = 1, 2, ...: t ← mulFx(t, x2); t ← roundDiv(t, (2k−1)(2k)); t ← −t; sum ← sum + t
 * Terminate when t == 0 at FX scale.
 */
function cosTaylorFx(x: bigint): bigint {
  const x2 = mulFx(x, x);
  let t = FX;
  let sum = FX;
  for (let k = 1n; ; k++) {
    t = mulFx(t, x2);
    t = roundDiv(t, (2n * k - 1n) * (2n * k));
    t = -t;
    if (t === 0n) break;
    sum += t;
  }
  return sum;
}

/**
 * FROZEN range reduction: k = roundDiv(rad, π/2) (nearest quadrant, half-up),
 * r = rad − k·(π/2) ∈ ≈[−π/4, π/4], q = k mod 4 (floor mod, always 0..3).
 * Valid for any finite angle; identity-path angles are already bounded to
 * [−π/2, π/2] (clamped latitude) and [−π, π) (normalized longitude).
 */
function reduceAngle(rad: bigint): { r: bigint; q: bigint } {
  const k = roundDiv(rad, HALF_PI_FX);
  const r = rad - k * HALF_PI_FX;
  const q = ((k % 4n) + 4n) % 4n;
  return { r, q };
}

/** Deterministic fixed-point sine of an FX-scale angle in radians. */
export function sinFx(rad: bigint): bigint {
  const { r, q } = reduceAngle(rad);
  switch (q) {
    case 0n: return sinTaylorFx(r);
    case 1n: return cosTaylorFx(r);
    case 2n: return -sinTaylorFx(r);
    default: return -cosTaylorFx(r);
  }
}

/** Deterministic fixed-point cosine of an FX-scale angle in radians. */
export function cosFx(rad: bigint): bigint {
  const { r, q } = reduceAngle(rad);
  switch (q) {
    case 0n: return cosTaylorFx(r);
    case 1n: return -sinTaylorFx(r);
    case 2n: return -cosTaylorFx(r);
    default: return sinTaylorFx(r);
  }
}

// ---------------------------------------------------------------------------
// LLA → ECEF (frozen operation order)
// ---------------------------------------------------------------------------

/** Clamp an FX-scale latitude (degrees) to [−90, 90]. FROZEN. */
export function clampLatFx(latFx: bigint): bigint {
  if (latFx < -DEG_90_FX) return -DEG_90_FX;
  if (latFx > DEG_90_FX) return DEG_90_FX;
  return latFx;
}

/**
 * Normalize an FX-scale longitude (degrees) to [−180, 180). FROZEN:
 * lon' = floorMod(lon + 180, 360) − 180 (non-negative remainder, so −181 → 179).
 */
export function normalizeLonFx(lonFx: bigint): bigint {
  let n = (lonFx + DEG_180_FX) % DEG_360_FX;
  if (n < 0n) n += DEG_360_FX;
  return n - DEG_180_FX;
}

/** Degrees (FX) → radians (FX): roundDiv(deg·π_FX, 180·FX). FROZEN. */
export function degFxToRadFx(degFx: bigint): bigint {
  return roundDiv(degFx * PI_FX, DEG_180_FX);
}

export interface EcefFx {
  xFx: bigint;
  yFx: bigint;
  zFx: bigint;
}

/**
 * LLA → ECEF entirely in FX fixed point. FROZEN OPERATION ORDER (normative in
 * spec/GOBBO_DATUM_V2_EXACT_TRANSFORM.md §7):
 *
 *   1. lat ← clampLatFx(lat);  lon ← normalizeLonFx(lon)
 *   2. φ = degFxToRadFx(lat);  λ = degFxToRadFx(lon)
 *   3. s = sinFx(φ);  c = cosFx(φ);  sλ = sinFx(λ);  cλ = cosFx(λ)
 *   4. t = FX − mulFx(E2_FX, mulFx(s, s))
 *   5. w = isqrtFx(t)                       — √(1 − E2·s²) at FX scale (floor)
 *   6. N = roundDiv(A_FX · FX, w)           — prime vertical radius at FX scale
 *   7. Nh = N + alt;  x = mulFx(mulFx(Nh, c), cλ);  y = mulFx(mulFx(Nh, c), sλ)
 *   8. Nr = mulFx(N, ONE_MINUS_E2_FX);  z = mulFx(Nr + alt, s)
 *
 * Inputs are FX-scale degrees/meters; output is FX-scale ECEF meters.
 */
export function llaToEcefFx(latFx: bigint, lonFx: bigint, altFx: bigint): EcefFx {
  const t = llaToEcefFxTrace(latFx, lonFx, altFx);
  return { xFx: t.xFx, yFx: t.yFx, zFx: t.zFx };
}

/** Full intermediate trace of {@link llaToEcefFx} — emitted in golden vectors so ports can verify each frozen step. */
export interface EcefFxTrace extends EcefFx {
  phiFx: bigint;
  lambdaFx: bigint;
  sinPhiFx: bigint;
  cosPhiFx: bigint;
  sinLambdaFx: bigint;
  cosLambdaFx: bigint;
  wFx: bigint;
  nFx: bigint;
  nReducedFx: bigint;
}

/** Same frozen operation order as {@link llaToEcefFx}, returning every intermediate. */
export function llaToEcefFxTrace(latFx: bigint, lonFx: bigint, altFx: bigint): EcefFxTrace {
  const lat = clampLatFx(latFx);
  const lon = normalizeLonFx(lonFx);
  const phi = degFxToRadFx(lat);
  const lambda = degFxToRadFx(lon);
  const s = sinFx(phi);
  const c = cosFx(phi);
  const sinLambda = sinFx(lambda);
  const cosLambda = cosFx(lambda);
  const t = FX - mulFx(WGS84_E2_FX, mulFx(s, s));
  const w = isqrtFx(t);
  const n = roundDiv(WGS84_A_FX * FX, w);
  const nPlusAlt = n + altFx;
  const xFx = mulFx(mulFx(nPlusAlt, c), cosLambda);
  const yFx = mulFx(mulFx(nPlusAlt, c), sinLambda);
  const nReduced = mulFx(n, ONE_MINUS_E2_FX);
  const zFx = mulFx(nReduced + altFx, s);
  return {
    xFx,
    yFx,
    zFx,
    phiFx: phi,
    lambdaFx: lambda,
    sinPhiFx: s,
    cosPhiFx: c,
    sinLambdaFx: sinLambda,
    cosLambdaFx: cosLambda,
    wFx: w,
    nFx: n,
    nReducedFx: nReduced,
  };
}

export interface EcefPm {
  xPm: bigint;
  yPm: bigint;
  zPm: bigint;
}

/**
 * Canonical identity transform: float64 LLA → integer-picometer ECEF.
 * Float64 inputs are canonicalized exactly (float64ToFx), the exact FX
 * transform runs, and each axis is quantized once to picometers with roundDiv.
 */
export function llaToEcefPm(lat: number, lon: number, alt: number): EcefPm {
  const e = llaToEcefFx(float64ToFx(lat), float64ToFx(lon), float64ToFx(alt));
  return { xPm: fxToPm(e.xFx), yPm: fxToPm(e.yFx), zPm: fxToPm(e.zFx) };
}

/** Decimal-string LLA → integer-picometer ECEF (exact digit parse, same transform). */
export function llaStringsToEcefPm(lat: string, lon: string, alt: string): EcefPm {
  const e = llaToEcefFx(parseDecimalToFx(lat), parseDecimalToFx(lon), parseDecimalToFx(alt));
  return { xPm: fxToPm(e.xFx), yPm: fxToPm(e.yFx), zPm: fxToPm(e.zFx) };
}

// ---------------------------------------------------------------------------
// Picometer voxel core
// ---------------------------------------------------------------------------

/** Root Gobbo Voxel edge in picometers: 10^9 m = 10^21 pm. FROZEN. */
export const ROOT_PICOMETERS = 10n ** 21n;
/** Gobbo offset (root centre) in picometers: 5·10^20 pm = 5·10^8 m. FROZEN. */
export const GOBBO_OFFSET_PM = 5n * 10n ** 20n;
/** Maximum octree depth (frozen; unchanged from v1). */
export const MAX_DEPTH_PM = 60;

export interface GobboPm {
  gxPm: bigint;
  gyPm: bigint;
  gzPm: bigint;
}

/** ECEF pm → Gobbo pm (pure +offset). Throws outside [0, 10^21) per axis (unchanged semantics). */
export function ecefPmToGobboPm(xPm: bigint, yPm: bigint, zPm: bigint): GobboPm {
  const gxPm = GOBBO_OFFSET_PM + xPm;
  const gyPm = GOBBO_OFFSET_PM + yPm;
  const gzPm = GOBBO_OFFSET_PM + zPm;
  if (
    gxPm < 0n || gyPm < 0n || gzPm < 0n ||
    gxPm >= ROOT_PICOMETERS || gyPm >= ROOT_PICOMETERS || gzPm >= ROOT_PICOMETERS
  ) {
    throw new Error("Point outside the root Gobbo Voxel");
  }
  return { gxPm, gyPm, gzPm };
}

/**
 * THE encode formula (one formula at every depth 0–60):
 *   index = floor(gpm · 2^depth / 10^21), clamped to [0, 2^depth).
 * A pm value p is in cell i iff floor(p·2^d/10^21) = i (half-open cells).
 */
export function axisIndexPm(gPm: bigint, depth: number): bigint {
  const total = 1n << BigInt(depth);
  let ix = floorDiv(gPm * total, ROOT_PICOMETERS);
  if (ix < 0n) ix = 0n;
  if (ix >= total) ix = total - 1n;
  return ix;
}

/**
 * pm-exact cell lower bound: the smallest integer pm value inside cell i at
 * depth d is ceil(i·10^21 / 2^d) — consistent with the encoder by definition
 * (floor(p·2^d/10^21) = i ⟺ minPm(i,d) ≤ p < minPm(i+1,d)).
 */
export function minPm(index: bigint, depth: number): bigint {
  return ceilDiv(index * ROOT_PICOMETERS, 1n << BigInt(depth));
}

/** Exclusive pm upper bound of cell i at depth d: minPm(i+1, d). */
export function maxPmExclusive(index: bigint, depth: number): bigint {
  return minPm(index + 1n, depth);
}

// ---------------------------------------------------------------------------
// Sphere-in-Voxel = the encoder's own formula (identity epoch v2)
// ---------------------------------------------------------------------------

/** Sphere-in-Voxel margin: r_required = 1.15·r as the exact integer form ceilDiv(23·r, 20). FROZEN. */
export const CONTAINMENT_MARGIN_NUM = 23n;
export const CONTAINMENT_MARGIN_DEN = 20n;

/**
 * Margin radius in integer picometers from a float64 precision in meters.
 * FROZEN integer form: r_pm = ceilDiv(23 · p_fx, 20 · 10^18) — the 1.15
 * containment factor and the FX→pm quantization in one ceiling division.
 * Precision is pre-clamped in float64: non-finite → 5 m; minimum 0.001 m
 * (unchanged v1 semantics; these comparisons are exact in float64).
 */
export function marginRadiusPm(precisionMeters: number): bigint {
  const safePrecision = Number.isFinite(precisionMeters) ? Math.max(precisionMeters, 0.001) : 5;
  const pFx = float64ToFx(safePrecision);
  return ceilDiv(CONTAINMENT_MARGIN_NUM * pFx, CONTAINMENT_MARGIN_DEN * FX_PER_PICOMETER);
}

/**
 * Deepest candidate depth: the largest d in [0, 60] whose cell can possibly
 * contain a sphere of radius r_pm, i.e. 2^d · (2·r_pm) ≤ 10^21. Deterministic
 * BigInt form (replaces the v1 float64 log2, which was not cross-platform
 * deterministic). Returns −1 when even the root cell is smaller than the sphere.
 */
export function deepestCandidateDepth(rPm: bigint): number {
  if (rPm <= 0n) return MAX_DEPTH_PM;
  let d = -1;
  let cellNeeds = 2n * rPm; // 2^0 · 2r
  while (d < MAX_DEPTH_PM && cellNeeds <= ROOT_PICOMETERS) {
    d++;
    cellNeeds <<= 1n;
  }
  return d;
}

/**
 * Sphere-in-Voxel depth selection, identity epoch v2 (normative).
 *
 * Selected depth = the DEEPEST d in [0, deepestCandidateDepth(r)] such that
 * for EVERY axis:  floor((p−r)·2^d/10^21) == floor((p+r)·2^d/10^21).
 *
 * Because this containment test IS the encode formula, the sphere
 * [p−r, p+r]³ can never straddle a face of the voxel the encoder returns —
 * containment can never disagree with encoding (theorem in the v2 spec §9).
 * Returns 0 if no depth ≥ 1 contains the sphere (root fallback, as in v1).
 */
export function chooseDepthForPrecisionPm(g: GobboPm, precisionMeters: number): number {
  const rPm = marginRadiusPm(precisionMeters);
  const startDepth = deepestCandidateDepth(rPm);
  for (let depth = startDepth; depth >= 0; depth--) {
    const total = 1n << BigInt(depth);
    if (
      floorDiv((g.gxPm - rPm) * total, ROOT_PICOMETERS) === floorDiv((g.gxPm + rPm) * total, ROOT_PICOMETERS) &&
      floorDiv((g.gyPm - rPm) * total, ROOT_PICOMETERS) === floorDiv((g.gyPm + rPm) * total, ROOT_PICOMETERS) &&
      floorDiv((g.gzPm - rPm) * total, ROOT_PICOMETERS) === floorDiv((g.gzPm + rPm) * total, ROOT_PICOMETERS)
    ) {
      return depth;
    }
  }
  return 0;
}
