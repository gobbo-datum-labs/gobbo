// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

/**
 * Gobbo Datum: The 7 Sacred Steps
 *
 * Canonical representation: pathOct (nested/hierarchical) = "35621"
 * Each digit 0–7 = octal octant at that level. Ideal for indexing (LIKE prefix),
 * vectorization (split → array), and hierarchy ops. pathInt derived for legacy API.
 *
 * **THE SINGLE MOST POWERFUL PROPERTY OF THE GOBBO DATUM:**
 * 
 * Every possible Gobbo voxel that ever was, is, or will be, **already exists mathematically**
 * from the instant the root Gobbo Voxel is defined. There is no "creation". There is only **discovery**.
 * 
 * The entire infinite octree is **pre-computed by pure mathematics** the moment we declare:
 * - Root Gobbo Voxel: 1,000,000 km side
 * - Center: Earth center (0,0,0 ECEF)
 * - Orientation: +X = Prime Meridian/Equator seam, +Z = North Pole
 * 
 * From that single declaration, **8^60 voxels at depth 60** (picometer scale) **already exist**
 * — immutably, eternally, perfectly.
 * 
 * A point in space does not "enter" a voxel. The voxel was **always waiting** for the point.
 * 
 * **This is the opposite of LLA.**
 * - LLA is **probabilistic** — CEP95, HDOP, VDOP, SEP — a cloud of possibility
 * - Gobbo is **deterministic** — binary truth: **IN or NOT IN**
 * 
 * **THE SPHERE-IN-VOXEL RULE:**
 * If the uncertainty sphere (from GPS error) touches two children, we **do not split**.
 * We **ascend** to the parent that fully contains the sphere.
 * 
 * **The Gobbo Voxel encapsulates the sphere — never the reverse.**
 * 
 * No floating-point drift. No projection error. No "close enough".
 * Only **IN or NOT IN**.
 * 
 * ---
 * 
 * Step 1: LLA → ECEF (WGS84 exact formulas, BigInt fixed point — identity epoch v2, see gobbo-exact.ts)
 * Step 2: ECEF → Gobbo Grid (Gx = 500M + X, Gy = 500M + Y, Gz = 500M + Z) - Simple offset (matches Python SDK)
 * Step 3: Meters → Picometers (exact integer; v1 used millimeters — see spec/GOBBO_DATUM_V2_EXACT_TRANSFORM.md)
 * Step 4: Determine Depth (direct or auto-select via Sphere-in-Voxel rule)
 * Step 5: Picometers → Cell Indices (one floor division: floor(gpm·2^d/10^21))
 * Step 6: Indices → Integer Path (bit extraction in XYZ order, 0-7 encoding)
 * Step 7: There is no step 7. The voxel is immutable physical law.
 * 
 * Integer Path Encoding (matches Python SDK):
 * - 0 = 000 (Left=0, Bottom=0, Front=0)
 * - 1 = 001 (Left=0, Bottom=0, Back=1)
 * - 2 = 010 (Left=0, Top=1, Front=0)
 * - 3 = 011 (Left=0, Top=1, Back=1)
 * - 4 = 100 (Right=1, Bottom=0, Front=0)
 * - 5 = 101 (Right=1, Bottom=0, Back=1)
 * - 6 = 110 (Right=1, Top=1, Front=0)
 * - 7 = 111 (Right=1, Top=1, Back=1)
 * 
 * Encoding: label = (x_bit << 2) | (y_bit << 1) | z_bit
 * Where: x_bit = Right (0=left, 1=right), y_bit = Top (0=bottom, 1=top), z_bit = Back (0=front, 1=back)
 */

import {
  chooseDepthForPrecisionPm,
  ecefFloatToPm,
  ecefPmToGobboPm,
  GOBBO_OFFSET_PM,
  llaToEcefPm,
  maxPmExclusive,
  minPm,
  ROOT_PICOMETERS,
  type GobboPm,
} from "./gobbo-exact.js";

const A = 6378137.0; // WGS84 semi-major axis (meters)
const B = 6356752.314245; // WGS84 semi-minor axis (meters)
const E2 = 1 - (B * B) / (A * A); // First eccentricity squared
/** 1 billion meters = 1 million km root Gobbo Voxel. Single source of truth for root size. */
export const ROOT_METERS = 1_000_000_000.0;
const MILLIMETER_FACTOR = 1000; // Convert meters to millimeters
const ROOT_MILLIMETERS = BigInt(Math.round(ROOT_METERS * MILLIMETER_FACTOR)); // 1,000,000,000,000 mm
/** Root centre = Earth centre (ECEF 0,0,0). A.1. */
export const CENTER_METERS = ROOT_METERS / 2.0;
const MAX_HIGH_DEPTH = 60; // ~0.9 nm minimum cell size (frozen; depth semantics unchanged in identity epoch v2)

/**
 * @deprecated Letter encoding is deprecated. Use integer paths (0-7) directly like the Python SDK.
 * These functions are kept for backward compatibility only.
 */
export function pathIntToCode(pathInt: bigint, depth: number): string {
  console.warn('pathIntToCode is deprecated. Use integer paths directly.');
  if (depth <= 0) {
    return "ROOT";
  }
  // Return pathInt as string for display
  return pathInt.toString();
}

/**
 * @deprecated Letter encoding is deprecated. Use integer paths (0-7) directly like the Python SDK.
 * These functions are kept for backward compatibility only.
 */
export function codeToPathInt(code: string | number): number {
  console.warn('codeToPathInt is deprecated. Use integer paths directly.');
  if (typeof code === 'number') {
    return code;
  }
  if (code === "ROOT" || code.length === 0) {
    return 0;
  }
  // Try to parse as integer path
  const parsed = parseInt(code, 10);
  if (!isNaN(parsed)) {
    return parsed;
  }
  throw new Error(`Invalid Gobbo code: ${code}. Use integer paths (0-7) instead.`);
}

type GobboResult = {
  pathInt: bigint;     // Integer path (0-7 encoding, matches Python SDK) - BigInt to stay exact through depth 60
  depth: number;
  cellSizeMeters: number;
};

/**
 * LLA → ECEF (WGS84 exact formulas) in float64 — DISPLAY/VISUALIZATION ONLY.
 *
 * Identity epoch v2: this function is NO LONGER in the voxel identity path.
 * Voxel addresses are computed through the exact BigInt fixed-point transform
 * in `gobbo-exact.ts` (`llaToEcefPm`), which is deterministic across platforms
 * (platform `Math.sin/cos` are not — libm implementations differ by ULPs).
 * This float64 version agrees with the exact path to within a few nanometers
 * and remains exported for rendering, deltas, and legacy comparisons.
 * Longitude normalized to [-180, 180) and latitude clamped to [-90, 90] per Smallest Common Gobbo Voxel spec.
 */
export function llaToEcef(lat: number, lon: number, alt = 0) {
  lat = clampLat(lat);
  lon = normalizeLon(lon);
  const phi = (lat * Math.PI) / 180; // Latitude in radians
  const lambda = (lon * Math.PI) / 180; // Longitude in radians
  const sinPhi = Math.sin(phi);
  const cosPhi = Math.cos(phi);
  const N = A / Math.sqrt(1 - E2 * sinPhi * sinPhi); // Prime vertical radius
  const x = (N + alt) * cosPhi * Math.cos(lambda);
  const y = (N + alt) * cosPhi * Math.sin(lambda);
  const z = (N * (1 - E2) + alt) * sinPhi;
  return { x, y, z };
}

// ---------- Smallest Common Gobbo Voxel (precision from coordinate string) ----------

/**
 * Number of digits after the decimal point in a canonical decimal string.
 * Trailing zeros are authoritative. No scientific notation unless trailing zeros can be preserved.
 */
export function getDecimalDigits(s: string): number {
  if (typeof s !== "string") return 0;
  const dot = s.indexOf(".");
  return dot === -1 ? 0 : s.length - dot - 1;
}

/**
 * Normalize longitude to [-180, 180). Mandatory before ECEF conversion for determinism.
 * Uses non-negative remainder so that -181 → 179 (matches Python/spec).
 */
export function normalizeLon(lon: number): number {
  let n = (lon + 180) % 360;
  if (n < 0) n += 360;
  return n - 180;
}

/**
 * Clamp latitude to [-90, 90]. Mandatory before ECEF conversion.
 */
export function clampLat(lat: number): number {
  return Math.max(-90, Math.min(90, lat));
}

/** Options for smallestCommonGobboVoxel. */
export type SmallestCommonOptions = {
  mode?: "positive-shift" | "centered";
  maxDepth?: number;
  /** When both lat and lon have 0 decimal digits, use this depth instead of 0. */
  fallbackDepth?: number;
};

/** Result of smallest-common voxel: canonical depth and path from coordinate precision. */
export type SmallestCommonResult = {
  depth: number;
  pathInt: bigint;
  pathOct: string;
  cellSizeMeters: number;
};

/**
 * Encoder for LCA: ECEF + depth → pathOct string (prefix-monotonic).
 * Identity epoch v2: float64 ECEF is canonicalized exactly to picometers
 * (dyadic → pm, one frozen rounding), then encoded with the pm pipeline.
 * Clamps into the root Gobbo Voxel so we never throw.
 */
function encodeVoxelForLCA(x: number, y: number, z: number, depth: number): string {
  const clampPm = (v: number): bigint => {
    let gPm = ecefFloatToPm(v) + ROOT_PICOMETERS / 2n;
    if (gPm < 0n) gPm = 0n;
    if (gPm >= ROOT_PICOMETERS) gPm = ROOT_PICOMETERS - 1n;
    return gPm;
  };
  const g: GobboPm = { gxPm: clampPm(x), gyPm: clampPm(y), gzPm: clampPm(z) };
  return buildPathOctFromDepthPm(g, depth);
}

/**
 * Smallest Common Gobbo Voxel: map LLA coordinate strings to the mathematically smallest
 * voxel (depth d* and path) that strictly contains the closed LLA precision rectangle.
 * Precision = accuracy; no overstatement. Supports 9D Gobbo Datum and STAMP.
 */
export function smallestCommonGobboVoxel(
  latStr: string,
  lonStr: string,
  alt: number,
  options: SmallestCommonOptions = {}
): SmallestCommonResult {
  if (/[eE]/.test(latStr) || /[eE]/.test(lonStr)) {
    throw new Error("Smallest Common Gobbo Voxel: scientific notation rejected (trailing zeros cannot be preserved)");
  }
  const mode = options.mode ?? "positive-shift";
  const maxDepth = Math.min(60, Math.max(0, options.maxDepth ?? 60));
  const fallbackDepth = options.fallbackDepth ?? 10;

  const lat = parseFloat(latStr);
  const lon = normalizeLon(parseFloat(lonStr));
  const digitsLat = getDecimalDigits(latStr);
  const digitsLon = getDecimalDigits(lonStr);
  const dLatDeg = digitsLat === 0 ? 1 : Math.pow(10, -digitsLat);
  const dLonDeg = digitsLon === 0 ? 1 : Math.pow(10, -digitsLon);

  let lat1: number, lat2: number, lon1: number, lon2: number;
  let P: { x: number; y: number; z: number };

  if (mode === "positive-shift") {
    lat1 = clampLat(lat);
    lat2 = clampLat(lat + dLatDeg);
    lon1 = normalizeLon(lon);
    lon2 = normalizeLon(lon + dLonDeg);
    P = llaToEcef(lat1, lon1, alt);
  } else {
    lat1 = clampLat(lat - dLatDeg / 2);
    lat2 = clampLat(lat + dLatDeg / 2);
    lon1 = normalizeLon(lon - dLonDeg / 2);
    lon2 = normalizeLon(lon + dLonDeg / 2);
    P = llaToEcef(clampLat(lat), normalizeLon(lon), alt);
  }

  const P00 = llaToEcef(lat1, lon1, alt);
  const P01 = llaToEcef(lat1, lon2, alt);
  const P10 = llaToEcef(lat2, lon1, alt);
  const P11 = llaToEcef(lat2, lon2, alt);

  const dx = [P00.x - P.x, P01.x - P.x, P10.x - P.x, P11.x - P.x];
  const dy = [P00.y - P.y, P01.y - P.y, P10.y - P.y, P11.y - P.y];
  const dz = [P00.z - P.z, P01.z - P.z, P10.z - P.z, P11.z - P.z];

  const deltaX = Math.max(...dx.map((v) => Math.abs(v)));
  const deltaY = Math.max(...dy.map((v) => Math.abs(v)));
  const deltaZ = Math.max(...dz.map((v) => Math.abs(v)));

  const C1 = { x: P.x - deltaX, y: P.y - deltaY, z: P.z - deltaZ };
  const C2 = { x: P.x + deltaX, y: P.y + deltaY, z: P.z + deltaZ };

  let prevKey = "";
  let dStar = 0;

  for (let d = 0; d <= maxDepth; d++) {
    const s1 = encodeVoxelForLCA(C1.x, C1.y, C1.z, d);
    const s2 = encodeVoxelForLCA(C2.x, C2.y, C2.z, d);
    if (s1 !== s2) {
      dStar = d > 0 ? d - 1 : 0;
      break;
    }
    prevKey = s1;
    dStar = d;
  }

  if (digitsLat === 0 && digitsLon === 0 && dStar === 0 && fallbackDepth > 0) {
    dStar = Math.min(fallbackDepth, maxDepth);
    const keyAtFallback = encodeVoxelForLCA(P.x, P.y, P.z, dStar);
    prevKey = keyAtFallback;
  }

  const pathOct = dStar === 0 ? "" : prevKey;
  const pathInt = pathOct ? BigInt(pathOctToPathInt(pathOct)) : 0n;
  const cellSizeMeters = ROOT_METERS / Math.pow(2, dStar);

  return { depth: dStar, pathInt, pathOct, cellSizeMeters };
}

// ---------- End Smallest Common Gobbo Voxel ----------

/**
 * Step 2: ECEF → Gobbo Grid
 * Applies the one and only Gobbo transformation (matches Python SDK):
 * - Gx = 500,000,000 + X (ECEF X → Gobbo X, direct shift)
 * - Gy = 500,000,000 + Y (ECEF Y → Gobbo Y, direct shift)
 * - Gz = 500,000,000 + Z (ECEF Z → Gobbo Z, direct shift)
 * 
 * This centers a 1 million km root Gobbo Voxel at Earth's center (0,0,0 ECEF).
 * Every point on Earth and in orbit is now inside [0, 1,000,000,000]³ meters.
 * 
 * The transformation is a simple offset (no axis rotation), matching Python SDK.
 */
export function ecefToGobbo(x: number, y: number, z: number) {
  // Python SDK transformation: simple offset (no axis rotation)
  const gx = CENTER_METERS + x; // ECEF X → Gobbo X (direct shift)
  const gy = CENTER_METERS + y; // ECEF Y → Gobbo Y (direct shift)
  const gz = CENTER_METERS + z; // ECEF Z → Gobbo Z (direct shift)
  // A.19: canonical position MUST satisfy 0 ≤ g < ROOT_METERS (exclusive upper bound)
  if (gx < 0 || gy < 0 || gz < 0 || gx >= ROOT_METERS || gy >= ROOT_METERS || gz >= ROOT_METERS) {
    throw new Error("Point outside the root Gobbo Voxel");
  }
  return { gx, gy, gz };
}

/**
 * Step 1–3 (identity epoch v2): float64 LLA → exact fixed-point WGS-84 → integer
 * picometers → Gobbo pm (+5·10^20 offset). Throws "Point outside the root Gobbo Voxel"
 * outside [0, 10^21) per axis (unchanged semantics).
 */
function llaToGobboPm(lat: number, lon: number, alt: number): GobboPm {
  const pm = llaToEcefPm(lat, lon, alt);
  return ecefPmToGobboPm(pm.xPm, pm.yPm, pm.zPm);
}

function clampDepth(depth: number) {
  return Math.max(0, Math.min(MAX_HIGH_DEPTH, depth));
}

/**
 * Integer path for leaf grid cell (ix, iy, iz) at depth — canonical octree encoding (0–7 labels per level).
 * Indices are in [0, 2^depth); use BigInt so depth 60 and large indices stay exact (avoid `1 << depth` in JS).
 */
export function pathIntFromGridCell(
  ix: number | bigint,
  iy: number | bigint,
  iz: number | bigint,
  depth: number
): bigint {
  if (depth <= 0) {
    return 0n;
  }
  let x = BigInt(ix);
  let y = BigInt(iy);
  let z = BigInt(iz);
  let n = 1n << BigInt(depth);
  let pathInt = 0n;
  for (let level = 0; level < depth; level++) {
    const half = n >> 1n;
    let label = 0;
    if (x >= half) {
      label += 4;
      x -= half;
    }
    if (y >= half) {
      label += 2;
      y -= half;
    }
    if (z >= half) {
      label += 1;
      z -= half;
    }
    n = half;
    pathInt = pathInt * 8n + BigInt(label);
  }
  return pathInt;
}

/**
 * Build integer path from Gobbo picometer coordinates (identity epoch v2).
 *
 * ONE formula at every depth 0–60: per-axis index = floor(gpm·2^d / 10^21),
 * clamped to [0, 2^d), then {@link pathIntFromGridCell}. This replaces the v1
 * millimeter rounding (which capped real resolution at ~depth 40 and only
 * achieved cross-platform parity because mm rounding absorbed libm ULP drift).
 */
function buildPathIntFromDepthPm(g: GobboPm, depth: number): bigint {
  if (depth <= 0) {
    return 0n; // ROOT
  }
  const n = 1n << BigInt(depth);
  const axisIndex = (v: bigint): bigint => {
    let ix = (v * n) / ROOT_PICOMETERS; // v >= 0 in-domain, so truncation == floor
    if (ix < 0n) return 0n;
    if (ix >= n) return n - 1n;
    return ix;
  };
  return pathIntFromGridCell(axisIndex(g.gxPm), axisIndex(g.gyPm), axisIndex(g.gzPm), depth);
}

/**
 * Build pathOct (canonical nested/hierarchical) from Gobbo pm coordinates.
 * Returns "35621" – each digit 0–7 is octal octant; right = deeper level. No slashes.
 */
function buildPathOctFromDepthPm(g: GobboPm, depth: number): string {
  if (depth <= 0) return "";
  return pathIntToPathOct(buildPathIntFromDepthPm(g, depth), depth);
}

/**
 * Compute pathOct (canonical nested/hierarchical) from LLA at given depth.
 * Identity epoch v2: runs through the exact fixed-point pm pipeline.
 */
export function computePathOct(lat: number, lon: number, alt: number, depth: number): string {
  const g = llaToGobboPm(lat, lon, alt);
  const d = Math.max(0, Math.min(MAX_HIGH_DEPTH, depth));
  return buildPathOctFromDepthPm(g, d);
}

/**
 * Compute pathInt from EXACT ECEF integer picometers at given depth (identity
 * epoch v2). The canonical identity input — no float involved at all. Used by
 * the golden-vector fixture to prove LLA-input and ECEF-pm-input encodes agree
 * on every platform. Throws "Point outside the root Gobbo Voxel".
 */
export function computePathIntFromEcefPm(xPm: bigint, yPm: bigint, zPm: bigint, depth: number): bigint {
  const g = ecefPmToGobboPm(xPm, yPm, zPm);
  return buildPathIntFromDepthPm(g, clampDepth(depth));
}

/**
 * Compute pathOct from float64 ECEF meters at given depth (identity epoch v2).
 * The float64 values are exact dyadic rationals and are canonicalized to
 * integer picometers with the frozen rounding — so any port fed the same
 * ECEF doubles produces the same voxel. Throws "Point outside the root Gobbo Voxel".
 */
export function computePathOctFromEcef(x: number, y: number, z: number, depth: number): string {
  const pmX = ecefFloatToPm(x);
  const pmY = ecefFloatToPm(y);
  const pmZ = ecefFloatToPm(z);
  const g = ecefPmToGobboPm(pmX, pmY, pmZ);
  const d = Math.max(0, Math.min(MAX_HIGH_DEPTH, depth));
  return buildPathOctFromDepthPm(g, d);
}

/**
 * Convert pathOct to pathInt (decimal string) for legacy API compatibility.
 *
 * Throws on any character outside 0–7: an octal path with an "8", "9", or a
 * letter is not a voxel address, and silently coercing the digit (the old
 * behaviour) would relabel the input as some other voxel.
 */
export function pathOctToPathInt(pathOct: string): string {
  if (!pathOct) return "0";
  if (!/^[0-7]+$/.test(pathOct)) {
    throw new Error(`pathOctToPathInt: pathOct "${pathOct}" contains non-octal characters`);
  }
  let n = 0n;
  for (const c of pathOct) {
    n = n * 8n + BigInt(c.charCodeAt(0) - 48);
  }
  return n.toString();
}

/**
 * Convert pathInt (decimal string or bigint) to pathOct for display/indexing.
 * If depth is given, pads with leading zeros for lossless round-trip (e.g. pathOct "001" at depth 3).
 *
 * Identity = (pathInt, depth) exactly. Throws when the pathInt cannot be a
 * voxel at `depth` (more octal digits than `depth`, negative, or a string that
 * is not a decimal integer) instead of silently truncating to an ancestor or
 * coercing characters — a silent fallback would relabel one voxel as another.
 */
export function pathIntToPathOct(pathInt: string | bigint, depth?: number): string {
  let n: bigint;
  if (typeof pathInt === "bigint") {
    n = pathInt;
  } else {
    const str = (pathInt ?? "").trim();
    if (str === "") {
      n = 0n;
    } else if (!/^\d+$/.test(str)) {
      throw new Error(`pathIntToPathOct: pathInt "${str}" is not a non-negative decimal integer`);
    } else {
      n = BigInt(str);
    }
  }
  if (n < 0n) {
    throw new Error(`pathIntToPathOct: pathInt must be >= 0, got ${n.toString()}`);
  }
  const digits: number[] = [];
  while (n > 0n) {
    const [q, r] = [n / 8n, n % 8n];
    digits.unshift(Number(r));
    n = q;
  }
  let s = digits.join("");
  if (s === "" && (depth === undefined || depth <= 0)) return "0"; // pathOct "0" round-trip
  if (depth !== undefined) {
    if (s.length > depth) {
      throw new Error(
        `pathIntToPathOct: pathInt has ${s.length} octal digits but depth is ${depth} (not a voxel at this depth)`
      );
    }
    if (s.length < depth) s = "0".repeat(depth - s.length) + s;
  }
  return s;
}

/**
 * Decode pathOct to voxel center LLA. Uses pathOctToPathInt → decode → center.
 */
export function getGobboCenterFromPathOct(pathOct: string): { lat: number; lon: number; alt: number } {
  if (!pathOct) {
    return getGobboCenter(0n, 0);
  }
  const depth = pathOct.length;
  const pathInt = BigInt(pathOctToPathInt(pathOct));
  return getGobboCenter(pathInt, depth);
}

/**
 * THE SPHERE-IN-VOXEL RULE — SACRED, UNBREAKABLE, THE SOURCE OF GOBBO'S PERFECT IMMUTABILITY
 * 
 * **Every possible Gobbo voxel that ever was, is, or will be, already exists mathematically**
 * from the instant the root Gobbo Voxel is defined. There is no "creation". There is only **discovery**.
 * 
 * The entire infinite octree is **pre-computed by pure mathematics** the moment we declare:
 * - Root Gobbo Voxel: 1,000,000 km side
 * - Center: Earth center (0,0,0 ECEF)
 * - Orientation: +X = Prime Meridian/Equator seam, +Z = North Pole
 * 
 * From that single declaration, **8^60 voxels at depth 60** (picometer scale) **already exist**
 * — immutably, eternally, perfectly.
 * 
 * A point in space does not "enter" a voxel. The voxel was **always waiting** for the point.
 * 
 * **This is the opposite of LLA.**
 * - LLA is **probabilistic** — CEP95, HDOP, VDOP, SEP — a cloud of possibility
 * - Gobbo is **deterministic** — binary truth
 * 
 * **The point is either inside the voxel or it is not.**
 * 
 * If the uncertainty sphere (from GPS error) touches two children, we **do not split**.
 * We **ascend** to the parent that fully contains the sphere.
 * 
 * **The Gobbo Voxel encapsulates the sphere — never the reverse.**
 * 
 * **No floating-point drift. No projection error. No "close enough".**
 * **Only IN or NOT IN.**
 *
 * Identity epoch v2: the Sphere-in-Voxel rule is implemented by
 * `chooseDepthForPrecisionPm` in gobbo-exact.ts. The containment test IS the
 * encode formula — depth d contains the sphere iff, on every axis,
 * floor((p−r)·2^d/10^21) == floor((p+r)·2^d/10^21) in integer picometers
 * (theorem in spec/GOBBO_DATUM_V2_EXACT_TRANSFORM.md §9). Because the
 * test uses the encoder's own index formula, the selected voxel can never
 * disagree with the encoded voxel — the v1 truncated-mm-grid containment bug
 * (32% violation rate at fine depths) is impossible here.
 */
function buildResultPm(g: GobboPm, depth: number): GobboResult {
  const resolvedDepth = clampDepth(depth);
  const pathInt = buildPathIntFromDepthPm(g, resolvedDepth);
  const cellSizeMeters = ROOT_METERS / Math.pow(2, resolvedDepth);
  return { pathInt, depth: resolvedDepth, cellSizeMeters };
}

/**
 * Compute Gobbo address at specified depth
 * 
 * **Discovery, not creation.** The voxel already exists mathematically.
 * This function discovers which pre-existing voxel contains the point.
 * 
 * @param lat - Latitude in degrees
 * @param lon - Longitude in degrees
 * @param alt - Altitude in meters
 * @param depth - Depth level (0-60, frozen max under gobbo:v1). The voxel at this depth already exists.
 * @returns Gobbo address and cell size for the discovered voxel
 */
export function computeGobbo(lat: number, lon: number, alt: number, depth: number): GobboResult {
  // Identity epoch v2: exact fixed-point LLA → ECEF → integer picometers.
  return buildResultPm(llaToGobboPm(lat, lon, alt), depth);
}

/**
 * Compute Gobbo address with automatic depth selection using the Sphere-in-Voxel rule
 * 
 * **Discovery, not creation.** The voxel already exists mathematically.
 * This function discovers the deepest pre-existing voxel that fully contains
 * the uncertainty sphere (GPS error).
 * 
 * **The Sphere-in-Voxel rule:** The Gobbo Voxel encapsulates the sphere — never the reverse.
 * If the uncertainty sphere touches any boundary, we ascend to the parent voxel.
 * 
 * @param lat - Latitude in degrees
 * @param lon - Longitude in degrees
 * @param alt - Altitude in meters
 * @param precisionMeters - Uncertainty radius in meters (e.g., GPS CEP95, HDOP)
 * @returns Gobbo address and cell size for the discovered voxel that fully contains the uncertainty sphere
 */
export function computeGobboHigh(lat: number, lon: number, alt: number, precisionMeters: number): GobboResult {
  // Identity epoch v2: exact fixed-point LLA → ECEF → integer picometers.
  const g = llaToGobboPm(lat, lon, alt);
  // Sphere-in-Voxel rule via the encoder's own index formula (containment can
  // never disagree with encoding — see gobbo-exact.ts + v2 spec §9).
  const depth = chooseDepthForPrecisionPm(g, precisionMeters);
  return buildResultPm(g, depth);
}

export async function currentGobbo(depth: number) {
  const pos = await new Promise<GeolocationPosition>((resolve, reject) =>
    navigator.geolocation.getCurrentPosition(resolve, reject, {
      enableHighAccuracy: true,
      timeout: 15000
    })
  );
  const { latitude, longitude, altitude } = pos.coords;
  return computeGobbo(latitude, longitude, altitude ?? 0, depth);
}

/**
 * Decode integer path to voxel bounds (matches Python SDK exactly)
 * 
 * Python SDK algorithm (gobbo_to_ecef):
 * - Extract labels: labels.append(temp_path % 8), temp_path //= 8, then reverse
 * - Reconstruct position:
 *   - x, y, z = 0, size = 1000000
 *   - for each label:
 *     - half = size / 2
 *     - if label & 4: x += half
 *     - if label & 2: y += half
 *     - if label & 1: z += half
 *     - size /= 2
 * - center = (x - 500000 + size/2, y - 500000 + size/2, z - 500000 + size/2)
 * 
 * @param pathInt - Integer path (e.g., 12345)
 * @param depth - Depth level
 * @returns Voxel bounds in Gobbo space (millimeters, BigInt)
 */
/**
 * Extract per-axis grid indices (ix, iy, iz) in [0, 2^depth) from a pathInt.
 * Exact inverse of {@link pathIntFromGridCell}: each octant label contributes one
 * bit per axis (4 → x, 2 → y, 1 → z), most-significant level first.
 */
function gridCellFromPathInt(pathInt: bigint, depth: number): { ix: bigint; iy: bigint; iz: bigint } {
  let ix = 0n;
  let iy = 0n;
  let iz = 0n;
  const labels: number[] = [];
  let tempPath = pathInt;
  for (let i = 0; i < depth; i++) {
    labels.push(Number(tempPath % 8n));
    tempPath = tempPath / 8n;
  }
  labels.reverse(); // root-to-leaf order
  for (const label of labels) {
    ix = ix * 2n + (label & 4 ? 1n : 0n);
    iy = iy * 2n + (label & 2 ? 1n : 0n);
    iz = iz * 2n + (label & 1 ? 1n : 0n);
  }
  return { ix, iy, iz };
}

/**
 * Exact grid-index → Gobbo meters: index * (ROOT_METERS / 2^depth).
 *
 * ROOT_METERS / 2^depth is exactly representable in float64 for every depth
 * (division by a power of two only shifts the exponent), and the index is split
 * into high/low parts so each Number() conversion is exact even at depth 60
 * (indices up to 2^60 exceed the 2^53 float mantissa). Total rounding error is
 * < 1 µm — versus the previous integer-mm repeated-halving decode, which
 * accumulated ~1 mm of truncation per level beyond depth 12 (10^12 mm is only
 * divisible by 2 twelve times), i.e. ~9 mm at depth 40+, exceeding the cell
 * size itself at depth ≥ 40.
 */
function gridIndexToGobboMeters(index: bigint, depth: number): number {
  const cellMeters = ROOT_METERS / Math.pow(2, depth); // exact in float64
  const LOW_BITS = 12n;
  const low = index & ((1n << LOW_BITS) - 1n);
  const high = index >> LOW_BITS;
  // high < 2^48 and low < 2^12, so both Number() conversions are exact.
  return Number(high) * (cellMeters * Math.pow(2, Number(LOW_BITS))) + Number(low) * cellMeters;
}

function decodePathInt(pathInt: bigint, depth: number): {
  minGx: number;
  maxGx: number;
  minGy: number;
  maxGy: number;
  minGz: number;
  maxGz: number;
} {
  // Root is depth <= 0 ONLY. pathInt 0n at depth d > 0 is a real voxel (the
  // all-octant-0 corner cell "00…0", reachable at depth 1 for Earth points
  // with X,Y,Z < 0); identity = (pathInt, depth), never pathInt alone.
  if (depth <= 0) {
    return {
      minGx: 0,
      maxGx: ROOT_METERS,
      minGy: 0,
      maxGy: ROOT_METERS,
      minGz: 0,
      maxGz: ROOT_METERS,
    };
  }

  // Exact inverse of encoding: recover the per-axis grid indices, then map each
  // index to meters as index * (ROOT_METERS / 2^depth). min bound = index,
  // max bound = index + 1. Half-open bounds [min, max) per axis.
  const { ix, iy, iz } = gridCellFromPathInt(pathInt, depth);

  return {
    minGx: gridIndexToGobboMeters(ix, depth),
    maxGx: gridIndexToGobboMeters(ix + 1n, depth),
    minGy: gridIndexToGobboMeters(iy, depth),
    maxGy: gridIndexToGobboMeters(iy + 1n, depth),
    minGz: gridIndexToGobboMeters(iz, depth),
    maxGz: gridIndexToGobboMeters(iz + 1n, depth),
  };
}

/**
 * Decode integer path back to voxel bounds (matches Python SDK)
 * 
 * **Discovery, not creation.** The voxel already exists mathematically.
 * This function reconstructs the bounds of a pre-existing voxel from its integer path.
 * 
 * @param pathInt - Integer path (e.g., 12345) - 0-7 encoding
 * @param depth - Depth level
 * @returns Voxel bounds in Gobbo space (meters, floating-point for exact precision)
 */
export function decodeGobboCode(pathInt: bigint, depth: number): {
  minGx: number;
  maxGx: number;
  minGy: number;
  maxGy: number;
  minGz: number;
  maxGz: number;
} {
  return decodePathInt(pathInt, depth);
}

/**
 * A.14: Cell size in millimeters at depth (deterministic).
 * Integer floor of ROOT_MILLIMETERS / 2^depth. Note: 10^12 mm is only divisible
 * by 2 twelve times, so this is a floor (≤ 1 mm low) beyond depth 12 and reaches
 * 0 at depth ≥ 40 (cells are sub-millimeter there). For exact geometry use
 * decodeGobboCode / getGobboBoundsEcef (meters, float64-exact).
 *
 * @deprecated Identity epoch v2: prefer {@link getMinGAndCellSizePm} (integer
 * picometers, exact at every depth through 60). Kept byte-stable for callers
 * that persisted mm values; not consumed by STAMP hashing.
 */
export function cellSizeMm(depth: number): bigint {
  const d = Math.max(0, Math.min(MAX_HIGH_DEPTH, depth));
  if (d === 0) return ROOT_MILLIMETERS;
  return ROOT_MILLIMETERS >> BigInt(d);
}

/**
 * A.14: Min bound and cell size in millimeters for canonical storage/audit.
 * Exact-floor form: minMm = floor(index * ROOT_MILLIMETERS / 2^depth) — a single
 * truncation of < 1 mm, instead of accumulating ~1 mm of error per level beyond
 * depth 12 as repeated integer halving would.
 *
 * @deprecated Identity epoch v2: prefer {@link getMinGAndCellSizePm} (integer
 * picometers, exact at every depth through 60). Kept byte-stable for callers
 * that persisted mm values; not consumed by STAMP hashing.
 */
export function getMinGAndCellSizeMm(pathInt: bigint, depth: number): {
  minGxMm: bigint;
  minGyMm: bigint;
  minGzMm: bigint;
  cellSizeMm: bigint;
} {
  if (depth <= 0) {
    return {
      minGxMm: 0n,
      minGyMm: 0n,
      minGzMm: 0n,
      cellSizeMm: ROOT_MILLIMETERS,
    };
  }
  const { ix, iy, iz } = gridCellFromPathInt(pathInt, depth);
  const d = BigInt(depth);
  return {
    minGxMm: (ix * ROOT_MILLIMETERS) >> d,
    minGyMm: (iy * ROOT_MILLIMETERS) >> d,
    minGzMm: (iz * ROOT_MILLIMETERS) >> d,
    cellSizeMm: ROOT_MILLIMETERS >> d,
  };
}

/**
 * Identity epoch v2: pm-exact voxel geometry (Gobbo picometers, BigInt).
 *
 * Cell boundaries are defined BY the encoder: pm value p is in cell i at depth
 * d iff floor(p·2^d / 10^21) = i. Hence the exact half-open pm bounds are
 * [ceil(i·10^21/2^d), ceil((i+1)·10^21/2^d)) — integer ceilings, not floors,
 * so `minGxPm` is the smallest integer picometer actually inside the cell.
 * `cellSizePm` values differ by at most 1 between adjacent cells when 2^depth
 * does not divide 10^21 (depth > 21); per-axis exact sizes are max − min.
 */
export function getMinGAndCellSizePm(pathInt: bigint, depth: number): {
  minGxPm: bigint;
  minGyPm: bigint;
  minGzPm: bigint;
  maxGxPm: bigint;
  maxGyPm: bigint;
  maxGzPm: bigint;
} {
  if (depth <= 0) {
    return {
      minGxPm: 0n,
      minGyPm: 0n,
      minGzPm: 0n,
      maxGxPm: ROOT_PICOMETERS,
      maxGyPm: ROOT_PICOMETERS,
      maxGzPm: ROOT_PICOMETERS,
    };
  }
  const { ix, iy, iz } = gridCellFromPathInt(pathInt, depth);
  return {
    minGxPm: minPm(ix, depth),
    minGyPm: minPm(iy, depth),
    minGzPm: minPm(iz, depth),
    maxGxPm: maxPmExclusive(ix, depth),
    maxGyPm: maxPmExclusive(iy, depth),
    maxGzPm: maxPmExclusive(iz, depth),
  };
}

/**
 * Centre doctrine (normative — spec/GOBBO_DATUM_V2_EXACT_TRANSFORM.md,
 * "Centre doctrine" section): a Gobbo Voxel's CENTRE is the seam point inside
 * the parent where all eight children meet — an exact integer lattice point,
 * never a float (min+max)/2. It is computed as the lowest lattice point of
 * child octant 7 (childPathInt = pathInt·8 + 7, childDepth = depth + 1), the
 * one child whose every axis starts at the seam. It is mathematically
 * identical to the real-number midpoint of the (dyadic) voxel bounds; the
 * integer path is the definition ports must implement. The centre is the ONLY
 * reference point of a Gobbo Voxel: its own dims 7–9, LLA, and every
 * voxel-to-voxel vector (distance, Gobbo Azimuth / Gobbo Tilt, pairwise lines).
 *
 * Returns the center in exact ECEF integer picometers:
 * xPm = minPm(child index, depth+1) − 5·10^20 per axis. Root (depth ≤ 0)
 * keeps the historical semantics: center = ECEF origin (0, 0, 0). pathInt 0n
 * at depth d > 0 is the corner voxel "00…0" and gets its real center.
 */
export function getGobboCenterEcefPm(pathInt: bigint, depth: number): {
  xPm: bigint;
  yPm: bigint;
  zPm: bigint;
} {
  if (depth <= 0) {
    return { xPm: 0n, yPm: 0n, zPm: 0n };
  }
  const childPathInt = pathInt * 8n + 7n;
  const childDepth = depth + 1;
  const { ix, iy, iz } = gridCellFromPathInt(childPathInt, childDepth);
  return {
    xPm: minPm(ix, childDepth) - GOBBO_OFFSET_PM,
    yPm: minPm(iy, childDepth) - GOBBO_OFFSET_PM,
    zPm: minPm(iz, childDepth) - GOBBO_OFFSET_PM,
  };
}

/**
 * Exact-pm value → float64 ECEF meters (display), split into whole meters plus
 * a sub-meter remainder so each Number() conversion is exact (|pm| can exceed
 * the 2^53 mantissa; |whole| ≤ 6.4×10^6 and |frac| < 10^12 cannot). The
 * remainder division by the exactly representable 10^12 is correctly rounded,
 * so the result is EXACT whenever the meter value is a representable dyadic
 * (e.g. every cell corner/center at depth ≤ 30) and within ~0.5 nm otherwise —
 * far more precise than averaging float Gobbo meters at the 5·10^8 m offset
 * (whose ULP is ~119 nm).
 */
function pmToMeters(pm: bigint): number {
  const whole = pm / 1_000_000_000_000n; // truncates toward zero; sign preserved
  const frac = pm % 1_000_000_000_000n; // same sign as pm
  return Number(whole) + Number(frac) / 1e12;
}

/**
 * A.20: Deterministic tie-break for a within-voxel offset Δ measured from the
 * Gobbo Voxel centre (VOXEL_CENTER frame). The half-open domain holds exactly
 * `cellSizeMm` integer values: [−h, cellSizeMm − h) with h = floor(cellSizeMm / 2).
 */
export function clampOffsetMm(deltaMm: bigint, cellSizeMm: bigint): bigint {
  if (cellSizeMm <= 0n) return 0n;
  const low = -(cellSizeMm / 2n);
  const high = cellSizeMm + low - 1n;
  if (deltaMm < low) return low;
  if (deltaMm > high) return high;
  return deltaMm;
}

// Convert Gobbo coordinates to ECEF
export function gobboToEcef(gx: number, gy: number, gz: number) {
  // Python SDK inverse transformation: simple offset
  const x = gx - CENTER_METERS;
  const y = gy - CENTER_METERS;
  const z = gz - CENTER_METERS;
  return { x, y, z };
}

// Convert ECEF to LLA (display path — NOT identity).
//
// Centre doctrine support: this inverse must be accurate to a few
// nanometers so that voxel-center → LLA → re-encode round-trips exactly at
// deep depths (half a cell at depth 55 is ~14 nm). Two changes vs the legacy
// version, both display-path only:
//  1. Iterate to the full float64 fixed point (the previous 1e-10 rad
//     early-exit left up to ~0.6 mm of error).
//  2. Altitude uses the numerically stable form
//        alt = p·cosφ + z·sinφ − a·√(1 − e²·sin²φ)
//     instead of p/cosφ − N, which is catastrophically ill-conditioned near
//     the polar axis (p/cos amplifies one ULP of latitude into ~10^5 m of
//     altitude when p is nanometers from the axis).
export function ecefToLla(x: number, y: number, z: number): { lat: number; lon: number; alt: number } {
  const a = A;
  const e2 = E2;
  const p = Math.sqrt(x * x + y * y);
  const lon = Math.atan2(y, x);
  let lat = Math.atan2(z, p * (1 - e2));
  let alt = 0;

  for (let i = 0; i < 50; i++) {
    const sinLat = Math.sin(lat);
    const cosLat = Math.cos(lat);
    const w = Math.sqrt(1 - e2 * sinLat * sinLat);
    const N = a / w;
    alt = p * cosLat + z * sinLat - a * w; // stable at every latitude incl. poles
    const newLat = Math.atan2(z, p * (1 - e2 * N / (N + alt)));
    if (newLat === lat) break; // converged to the float64 fixed point
    lat = newLat;
  }

  return {
    lat: (lat * 180) / Math.PI,
    lon: (lon * 180) / Math.PI,
    alt: alt || 0,
  };
}

/**
 * Voxel center in ECEF float64 meters, derived from the exact pm lattice
 * point (`getGobboCenterEcefPm` = seam point where all eight children meet).
 * Display / vector path (every voxel-to-voxel vector runs centre → centre);
 * for identity-adjacent work (re-encode, inverse 2TD) use the pm form.
 */
export function getGobboCenterEcef(pathInt: bigint, depth: number): { x: number; y: number; z: number } {
  const { xPm, yPm, zPm } = getGobboCenterEcefPm(pathInt, depth);
  return { x: pmToMeters(xPm), y: pmToMeters(yPm), z: pmToMeters(zPm) };
}

// Get Gobbo voxel center in LLA.
// Centre doctrine: the center IS the seam point where all eight children meet
// (getGobboCenterEcefPm), converted to meters and then to LLA on the display
// path. Never computed as a float (min+max)/2 average.
export function getGobboCenter(pathInt: bigint, depth: number): { lat: number; lon: number; alt: number } {
  const { xPm, yPm, zPm } = getGobboCenterEcefPm(pathInt, depth);
  return ecefToLla(pmToMeters(xPm), pmToMeters(yPm), pmToMeters(zPm));
}

// Get Gobbo Voxel bounds in ECEF (for 3D Gobbo Voxel visualization)
export function getGobboBoundsEcef(pathInt: bigint, depth: number): {
  corners: Array<{ x: number; y: number; z: number }>;
  center: { x: number; y: number; z: number };
} {
  const bounds = decodeGobboCode(pathInt, depth);
  // Bounds are already in meters (floating-point)
  const minGx = bounds.minGx;
  const maxGx = bounds.maxGx;
  const minGy = bounds.minGy;
  const maxGy = bounds.maxGy;
  const minGz = bounds.minGz;
  const maxGz = bounds.maxGz;

  // All 8 corners of the Gobbo Voxel in box-drawing order
  // Bottom face (z = minGz): corners 0-3, counter-clockwise when viewed from above
  // Top face (z = maxGz): corners 4-7, counter-clockwise when viewed from above
  // Vertical edges: 0-4, 1-5, 2-6, 3-7
  const corners = [
    { gx: minGx, gy: minGy, gz: minGz }, // 0: x min, y min, z min
    { gx: maxGx, gy: minGy, gz: minGz }, // 1: x max, y min, z min
    { gx: maxGx, gy: maxGy, gz: minGz }, // 2: x max, y max, z min
    { gx: minGx, gy: maxGy, gz: minGz }, // 3: x min, y max, z min
    { gx: minGx, gy: minGy, gz: maxGz }, // 4: x min, y min, z max
    { gx: maxGx, gy: minGy, gz: maxGz }, // 5: x max, y min, z max
    { gx: maxGx, gy: maxGy, gz: maxGz }, // 6: x max, y max, z max
    { gx: minGx, gy: maxGy, gz: maxGz }, // 7: x min, y max, z max
  ].map((corner) => gobboToEcef(corner.gx, corner.gy, corner.gz));

  // Centre doctrine: center = seam point where all eight children meet (exact
  // pm lattice point), not a float (min+max)/2 average of the corner decodes.
  const centerPm = getGobboCenterEcefPm(pathInt, depth);
  const center = {
    x: pmToMeters(centerPm.xPm),
    y: pmToMeters(centerPm.yPm),
    z: pmToMeters(centerPm.zPm),
  };

  return { corners, center };
}

/**
 * Unit vector in ECEF (meters): point → Earth center (G-Line, down).
 * The G-Line is the pure radial through the point from ECEF (0,0,0) —
 * NOT the ellipsoidal normal, NOT the geoid normal, NOT the plumb/gravity vector.
 */
export function gobboRadialVectorFromEcef(
  x: number,
  y: number,
  z: number
): { x: number; y: number; z: number } {
  const mag = Math.sqrt(x * x + y * y + z * z);
  if (mag < 1e-10) return { x: 0, y: 0, z: -1 };
  return { x: -x / mag, y: -y / mag, z: -z / mag };
}

/** Unit vector in ECEF (meters): voxel center → Earth center (G-line, down). */
export function gobboRadialVector(pathInt: bigint, depth: number): { x: number; y: number; z: number } {
  const { center } = getGobboBoundsEcef(pathInt, depth);
  return gobboRadialVectorFromEcef(center.x, center.y, center.z);
}

/**
 * GHN local frame at an arbitrary ECEF point (meters):
 * N-Line (Grid North = ECEF +Z projected onto the H-Plane, normalized),
 * East (right-hand rule), Down (G-Line, radial toward Earth center).
 *
 * Canonical single source for the GHN/NED basis. All other
 * TypeScript GHN basis computations should delegate here.
 */
export function gobboGhnBasisFromEcef(
  x: number,
  y: number,
  z: number
): {
  north: { x: number; y: number; z: number };
  east: { x: number; y: number; z: number };
  down: { x: number; y: number; z: number };
} {
  const r = Math.sqrt(x * x + y * y + z * z);
  if (r < 1e-10) {
    return {
      north: { x: 0, y: 0, z: 1 },
      east: { x: 0, y: 1, z: 0 },
      down: { x: 0, y: 0, z: -1 },
    };
  }
  const up = { x: x / r, y: y / r, z: z / r };
  const down = { x: -up.x, y: -up.y, z: -up.z };
  const zUnit = { x: 0, y: 0, z: 1 };
  const dot = zUnit.z * up.z;
  let north = {
    x: zUnit.x - dot * up.x,
    y: zUnit.y - dot * up.y,
    z: zUnit.z - dot * up.z,
  };
  let nMag = Math.sqrt(north.x * north.x + north.y * north.y + north.z * north.z);
  if (nMag < 1e-10) {
    const yUnit = { x: 0, y: 1, z: 0 };
    const dotY = yUnit.y * up.y;
    north = {
      x: yUnit.x - dotY * up.x,
      y: yUnit.y - dotY * up.y,
      z: yUnit.z - dotY * up.z,
    };
    nMag = Math.sqrt(north.x * north.x + north.y * north.y + north.z * north.z);
    if (up.z < 0) north = { x: -north.x, y: -north.y, z: -north.z };
  }
  north = { x: north.x / nMag, y: north.y / nMag, z: north.z / nMag };
  const east = {
    x: down.y * north.z - down.z * north.y,
    y: down.z * north.x - down.x * north.z,
    z: down.x * north.y - down.y * north.x,
  };
  const eMag = Math.sqrt(east.x * east.x + east.y * east.y + east.z * east.z);
  return {
    north,
    east: { x: east.x / eMag, y: east.y / eMag, z: east.z / eMag },
    down,
  };
}

/**
 * GHN local frame at voxel center: N-Line (grid north), E (east on H-Plane), Down (G-Line).
 * Same orthonormal basis as NED; use this name in public API per AGENTS.md / formal geometry.
 */
export function gobboGhnBasis(pathInt: bigint, depth: number): ReturnType<typeof gobboGhnBasisFromEcef> {
  const { center } = getGobboBoundsEcef(pathInt, depth);
  return gobboGhnBasisFromEcef(center.x, center.y, center.z);
}

/** @deprecated Use gobboGhnBasis — identical math; NED labels the GHN/N-Line basis. */
export function gobboNedBasis(pathInt: bigint, depth: number): ReturnType<typeof gobboGhnBasis> {
  return gobboGhnBasis(pathInt, depth);
}

/** Horizon plane at voxel center: normal (down) and point (center) in ECEF meters. */
export function gobboHorizonPlane(pathInt: bigint, depth: number): {
  normal: { x: number; y: number; z: number };
  point: { x: number; y: number; z: number };
} {
  const { center } = getGobboBoundsEcef(pathInt, depth);
  const normal = gobboRadialVector(pathInt, depth);
  return { normal, point: center };
}

/**
 * The parent's centre as a child identity: child octant 7 (pathInt·8 + 7,
 * depth + 1) is the one child whose every axis starts at the seam where all
 * eight children meet, so its lowest lattice point IS the parent centre.
 * Returns that child identity and the centre in ECEF (exact pm lattice point,
 * consistent with getGobboCenter / getGobboBoundsEcef).
 */
export function getParentCenterChild(
  pathInt: bigint,
  depth: number
): { childPathInt: bigint; childDepth: number; centerEcef: { x: number; y: number; z: number } } {
  const childPathInt = pathInt * 8n + 7n;
  const childDepth = depth + 1;
  const centerPm = getGobboCenterEcefPm(pathInt, depth);
  const centerEcef = {
    x: pmToMeters(centerPm.xPm),
    y: pmToMeters(centerPm.yPm),
    z: pmToMeters(centerPm.zPm),
  };
  return { childPathInt, childDepth, centerEcef };
}
