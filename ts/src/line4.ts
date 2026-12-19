// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

/**
 * The size line: identity epoch 4, `stampv:4`, `factv:2`, `stampvec:2`.
 *
 * Normative text: spec/STAMP_LINE_4.md. Conformance vectors:
 * conformance/stamp-line-4-vectors.json.
 *
 * Nothing here changes an earlier line. Every function either gives the one
 * answer the standard defines or throws {@link Line4Error}; none substitutes
 * a default.
 */

import { createHash } from "node:crypto";
import {
  FX,
  ROOT_PICOMETERS,
  ecefPmToGobboPm,
  floorDiv,
  fxToPm,
  isqrt,
  llaToEcefFx,
  roundDiv,
} from "./gobbo-exact.js";
import {
  LINE3_FACT_KINDS,
  LINE3_MAX_DEPTH,
  Line3Error,
  MAX_TIME_MS,
  NOT_STATED,
  errorRadiusPm,
  formatAddress,
  gridPm3,
  voxelContains,
} from "./line3.js";
import { DATUM_ID, jsNumberString } from "./stamp-canonical.js";
import { StampVectorError, buildStampVector } from "./stamp-vector.js";

export const STAMP_LINE_4 = "stampv:4";
export const FACT_LINE_2 = "factv:2";
export const VECTOR_LINE_2 = "stampvec:2";
/** Index of the time level in the vector (`stampvec:2`). */
export const VECTOR_TIME_LEVEL_INDEX = 27;

/** An input the size line refuses. */
export class Line4Error extends Error {
  constructor(message: string) {
    super(message);
    this.name = "Line4Error";
  }
}

function wrap<T>(fn: () => T): T {
  try {
    return fn();
  } catch (e) {
    if (e instanceof Line3Error) throw new Line4Error(e.message);
    throw e;
  }
}

type Grid = readonly [bigint, bigint, bigint];

// ---- Decimal text (section 3) ----

const DECIMAL_RE = /^([+-]?)(?:([0-9]+)\.?([0-9]*)|\.([0-9]+))(?:[eE]([+-]?[0-9]+))?$/;

/** A number written as decimal text, at the 10^30 scale (3.1). */
export function decimalFx(text: string): bigint {
  if (typeof text !== "string") throw new Line4Error("a decimal text must be text");
  const t = text.replace(/^ +/, "").replace(/ +$/, "");
  const m = t.length >= 1 && t.length <= 64 ? DECIMAL_RE.exec(t) : null;
  if (!m) throw new Line4Error("not a decimal number as this line reads it");
  const whole = m[4] !== undefined ? "" : (m[2] as string);
  const frac = m[4] !== undefined ? m[4] : (m[3] ?? "");
  const exp = m[5] !== undefined ? Number(m[5]) : 0;
  if (!(exp >= -99 && exp <= 99)) throw new Line4Error("the exponent of a decimal text must be from -99 to 99");
  const unscaled = BigInt(whole + frac === "" ? "0" : whole + frac);
  const shift = exp - frac.length + 30;
  const magnitude = shift >= 0 ? unscaled * 10n ** BigInt(shift) : roundDiv(unscaled, 10n ** BigInt(-shift));
  return m[1] === "-" ? -magnitude : magnitude;
}

function bitLength(n: bigint): number {
  return n.toString(2).length;
}

const F64 = new DataView(new ArrayBuffer(8));

/** The float64 nearest to `fx / 10^30`, ties to even, by whole numbers (3.2). */
export function float64FromFx(fx: bigint): number {
  if (fx === 0n) return 0;
  const n = fx < 0n ? -fx : fx;
  let e = bitLength(n) - bitLength(FX) - 53;
  let m: bigint;
  let rem: bigint;
  let den: bigint;
  for (;;) {
    const num = e >= 0 ? n : n << BigInt(-e);
    den = e >= 0 ? FX << BigInt(e) : FX;
    m = num / den;
    rem = num % den;
    if (m >= 1n << 53n) e += 1;
    else if (m < 1n << 52n) e -= 1;
    else break;
  }
  if (2n * rem > den || (2n * rem === den && (m & 1n) === 1n)) m += 1n;
  if (m === 1n << 53n) {
    m = 1n << 52n;
    e += 1;
  }
  const bits = (fx < 0n ? 1n << 63n : 0n) | (BigInt(e + 52 + 1023) << 52n) | (m - (1n << 52n));
  F64.setBigUint64(0, bits);
  return F64.getFloat64(0);
}

/** The float64 of a decimal text (3.2). */
export function decimalFloat64(text: string): number {
  return float64FromFx(decimalFx(text));
}

// ---- Identity epoch 4: the size of the stated error (section 4) ----

/** Deepest depth whose Gobbo Voxel edge is at least the width of the error (4.2). */
export function sizeDepth(rPm: bigint): number {
  if (typeof rPm !== "bigint" || rPm < 1n) throw new Line4Error("error radius must be at least one picometre");
  let depth = 0;
  while (depth < LINE3_MAX_DEPTH && (2n * rPm) << BigInt(depth + 1) <= ROOT_PICOMETERS) depth += 1;
  return depth;
}

function gridNumbers(lat: number, lon: number, alt: number | null | undefined): Grid {
  return wrap(() => gridPm3(lat, lon, alt === null || alt === undefined ? 0 : alt));
}

function gridText(latText: string, lonText: string, altText: string | null | undefined): Grid {
  const latFx = decimalFx(latText);
  const lonFx = decimalFx(lonText);
  const altFx = altText === null || altText === undefined ? 0n : decimalFx(altText);
  if (latFx > 90n * FX || latFx < -90n * FX) throw new Line4Error("latitude must be from -90 to 90");
  if (lonFx > 180n * FX || lonFx < -180n * FX) throw new Line4Error("longitude must be from -180 to 180");
  // Nothing farther than the datum edge from the ellipsoid can be inside the datum.
  if (altFx > 10n ** 9n * FX || altFx < -(10n ** 9n) * FX) throw new Line4Error("the position is outside the datum");
  try {
    const e = llaToEcefFx(latFx, lonFx, altFx);
    const g = ecefPmToGobboPm(fxToPm(e.xFx), fxToPm(e.yFx), fxToPm(e.zFx));
    return [g.gxPm, g.gyPm, g.gzPm];
  } catch {
    throw new Line4Error("the position is outside the datum");
  }
}

function pathIntAt(g: Grid, depth: number): bigint {
  let path = 0n;
  for (let level = 1; level <= depth; level++) {
    const shift = 1n << BigInt(level);
    let octant = 0n;
    if (((g[0] * shift) / ROOT_PICOMETERS) & 1n) octant |= 4n;
    if (((g[1] * shift) / ROOT_PICOMETERS) & 1n) octant |= 2n;
    if (((g[2] * shift) / ROOT_PICOMETERS) & 1n) octant |= 1n;
    path = (path << 3n) | octant;
  }
  return path;
}

function depthFor(errorM: number | null | undefined): number {
  return errorM === null || errorM === undefined ? LINE3_MAX_DEPTH : sizeDepth(wrap(() => errorRadiusPm(errorM)));
}

/** The Gobbo Voxel of a position given as numbers (section 4). `null` height or error means "not stated". */
export function voxelForError4(
  lat: number,
  lon: number,
  alt: number | null,
  errorM: number | null,
): { pathInt: bigint; depth: number } {
  const g = gridNumbers(lat, lon, alt);
  const depth = depthFor(errorM);
  return { pathInt: pathIntAt(g, depth), depth };
}

/** The Gobbo Voxel of a position given as letters (section 4). `null` height or error means "not stated". */
export function voxelForText(
  latText: string,
  lonText: string,
  altText: string | null,
  errorText: string | null,
): { pathInt: bigint; depth: number } {
  const g = gridText(latText, lonText, altText);
  const depth = depthFor(errorText === null || errorText === undefined ? null : decimalFloat64(errorText));
  return { pathInt: pathIntAt(g, depth), depth };
}

// ---- Time: nested UTC cells (section 5) ----

const TIME_RE =
  /^([0-9]{4})(?:-([0-9]{2})(?:-([0-9]{2})(?:[T ]([0-9]{2})(?::([0-9]{2})(?::([0-9]{2})(?:\.([0-9]{1,15}))?)?)?(Z)?)?)?)?$/;
const FS_PER_SECOND = 10n ** 15n;
const FS_PER_MS = 10n ** 12n;
const UNIX_UNITS: Record<string, number> = { s: 0, ms: 3, us: 6, ns: 9, fs: 15 };

function daysFromCivil(y: number, m: number, d: number): number {
  const yy = m <= 2 ? y - 1 : y;
  const era = Math.floor(yy / 400);
  const yoe = yy - era * 400;
  const doy = Math.floor((153 * (m + (m > 2 ? -3 : 9)) + 2) / 5) + d - 1;
  const doe = yoe * 365 + Math.floor(yoe / 4) - Math.floor(yoe / 100) + doy;
  return era * 146097 + doe - 719468;
}

function civilFromDays(days: number): [number, number, number] {
  const z = days + 719468;
  const era = Math.floor(z / 146097);
  const doe = z - era * 146097;
  const yoe = Math.floor((doe - Math.floor(doe / 1460) + Math.floor(doe / 36524) - Math.floor(doe / 146096)) / 365);
  const doy = doe - (365 * yoe + Math.floor(yoe / 4) - Math.floor(yoe / 100));
  const mp = Math.floor((5 * doy + 2) / 153);
  const d = doy - Math.floor((153 * mp + 2) / 5) + 1;
  const m = mp < 10 ? mp + 3 : mp - 9;
  return [yoe + era * 400 + (m <= 2 ? 1 : 0), m, d];
}

function daysInMonth(y: number, m: number): number {
  if (m === 2) return y % 4 === 0 && (y % 100 !== 0 || y % 400 === 0) ? 29 : 28;
  return m === 4 || m === 6 || m === 9 || m === 11 ? 30 : 31;
}

/** One UTC time cell: the whole year, month, day, hour, minute, second or decimal of a second. */
export interface TimeCell {
  /** The canonical text, as hashed. */
  text: string;
  /** 1 year, 2 month, 3 day, 4 hour, 5 minute, 6 second, 6 + n for n decimals of a second. */
  level: number;
  /** First instant of the cell, in femtoseconds from 1970-01-01T00:00:00 UTC. */
  startFs: bigint;
  /** First instant after the cell, in the same count. */
  endFs: bigint;
}

/** The time cell a text names; anything else is refused (5.1). */
export function timeCell(text: string): TimeCell {
  const m = typeof text === "string" ? TIME_RE.exec(text) : null;
  if (!m) throw new Line4Error("not a time as this line reads it");
  const [, ys, mos, ds, hs, mis, ss, frac] = m;
  const y = Number(ys);
  const mo = mos ? Number(mos) : 1;
  const d = ds ? Number(ds) : 1;
  const h = hs ? Number(hs) : 0;
  const mi = mis ? Number(mis) : 0;
  const s = ss ? Number(ss) : 0;
  if (!(mo >= 1 && mo <= 12 && d >= 1 && d <= daysInMonth(y, mo) && h <= 23 && mi <= 59 && s <= 59)) {
    throw new Line4Error("not a time as this line reads it");
  }
  const level = 1 + [mos, ds, hs, mis, ss].filter((x) => x !== undefined).length + (frac ? frac.length : 0);
  const dayFs = 86400n * FS_PER_SECOND;
  const seconds = BigInt(daysFromCivil(y, mo, d)) * 86400n + BigInt(h * 3600 + mi * 60 + s);
  const startFs = seconds * FS_PER_SECOND + (frac ? BigInt(frac) * 10n ** BigInt(15 - frac.length) : 0n);
  let endFs: bigint;
  if (level === 1) endFs = BigInt(daysFromCivil(y + 1, 1, 1)) * dayFs;
  else if (level === 2) endFs = BigInt(mo === 12 ? daysFromCivil(y + 1, 1, 1) : daysFromCivil(y, mo + 1, 1)) * dayFs;
  else if (level === 3) endFs = startFs + dayFs;
  else if (level === 4) endFs = startFs + 3600n * FS_PER_SECOND;
  else if (level === 5) endFs = startFs + 60n * FS_PER_SECOND;
  else endFs = startFs + 10n ** BigInt(15 - (level - 6));
  let canonical = ys as string;
  if (mos) canonical += "-" + mos;
  if (ds) canonical += "-" + ds;
  if (hs) canonical += "T" + hs;
  if (mis) canonical += ":" + mis;
  if (ss) canonical += ":" + ss;
  if (frac) canonical += "." + frac;
  return { text: canonical, level, startFs, endFs };
}

const pad = (n: number, width: number): string => String(n).padStart(width, "0");

/** The time cell of a Unix count in a stated unit: s, ms, us, ns or fs (5.3). */
export function timeCellFromUnix(count: bigint | number, unit: string): TimeCell {
  if (typeof count === "number") {
    if (!Number.isSafeInteger(count)) throw new Line4Error("a Unix count must be a whole number");
    count = BigInt(count);
  }
  if (typeof count !== "bigint") throw new Line4Error("a Unix count must be a whole number");
  if (typeof unit !== "string" || !Object.prototype.hasOwnProperty.call(UNIX_UNITS, unit)) {
    throw new Line4Error("the unit of a Unix count must be s, ms, us, ns or fs");
  }
  const n = UNIX_UNITS[unit] as number;
  const scale = 10n ** BigInt(n);
  const seconds = floorDiv(count, scale);
  const frac = count - seconds * scale;
  const days = floorDiv(seconds, 86400n);
  const sod = Number(seconds - days * 86400n);
  if (days < -800000n || days > 3000000n) throw new Line4Error("the year of a time must be from 0000 to 9999");
  const [y, mo, d] = civilFromDays(Number(days));
  if (y < 0 || y > 9999) throw new Line4Error("the year of a time must be from 0000 to 9999");
  let text = `${pad(y, 4)}-${pad(mo, 2)}-${pad(d, 2)}T${pad(Math.floor(sod / 3600), 2)}:${pad(Math.floor((sod % 3600) / 60), 2)}:${pad(sod % 60, 2)}`;
  if (n) text += "." + frac.toString().padStart(n, "0");
  return timeCell(text);
}

/** Whether time cell A contains time cell B (5.4). */
export function timeContains(a: string, b: string): boolean {
  const ca = timeCell(a);
  const cb = timeCell(b);
  return ca.startFs <= cb.startFs && cb.endFs <= ca.endFs;
}

// ---- stampv:4 and factv:2 (sections 6 and 7) ----

/** Everything a producer states about one fact (6.1). */
export interface Stamp4 {
  pathInt: bigint;
  depth: number;
  /** The time cell, as text (section 5). */
  temporal: string;
  assignment: string;
  metric: string;
  point: string;
  source: string;
  createdAtMs: number | bigint;
  factKind: string;
  /** Stated position error in metres; `null` or absent means "not stated". */
  positionError?: number | null;
  pointValue?: string | null;
  lat?: number | null;
  lon?: number | null;
  /** Height in metres; `null` or absent means "not stated". */
  alt?: number | null;
  latText?: string | null;
  lonText?: string | null;
  altText?: string | null;
  /** Stated error of the Point; `null` or absent when none is stated. */
  pointError?: number | null;
}

/** Text exactly as written (6.2): well-formed, no control character, nothing changed. */
function text(name: string, value: string | null | undefined, required = false): string {
  if ((value === null || value === undefined) && !required) return "";
  if (typeof value !== "string") throw new Line4Error(`${name} must be text`);
  for (let i = 0; i < value.length; i++) {
    const c = value.charCodeAt(i);
    if (c <= 0x1f || c === 0x7f) throw new Line4Error(`${name} holds a control character`);
    if (c >= 0xd800 && c <= 0xdbff) {
      const next = i + 1 < value.length ? value.charCodeAt(i + 1) : 0;
      if (next < 0xdc00 || next > 0xdfff) throw new Line4Error(`${name} is not well-formed text`);
      i++;
    } else if (c >= 0xdc00 && c <= 0xdfff) {
      throw new Line4Error(`${name} is not well-formed text`);
    }
  }
  return value;
}

function number(name: string, value: number | null | undefined): string {
  if (value === null || value === undefined) return "";
  if (typeof value !== "number" || !Number.isFinite(value)) throw new Line4Error(`${name} must be finite`);
  return jsNumberString(value);
}

function line(key: string, value: string): string {
  return `${key}:${Buffer.byteLength(value, "utf8")}:${value}`;
}

function checkAddress(pathInt: bigint, depth: number): void {
  if (typeof depth !== "number" || !Number.isInteger(depth) || depth < 0 || depth > LINE3_MAX_DEPTH) {
    throw new Line4Error("depth must be a whole number from 0 to 60");
  }
  if (typeof pathInt !== "bigint" || pathInt < 0n || pathInt >= 1n << BigInt(3 * depth)) {
    throw new Line4Error("pathInt must be a whole number from 0 to 8^depth - 1");
  }
}

function checkTime(name: string, ms: number | bigint): string {
  const ok =
    typeof ms === "bigint"
      ? ms >= 0n && ms <= BigInt(MAX_TIME_MS)
      : typeof ms === "number" && Number.isInteger(ms) && ms >= 0 && ms <= MAX_TIME_MS;
  if (!ok) throw new Line4Error(`${name} must be whole milliseconds from 0 to ${MAX_TIME_MS}`);
  return BigInt(ms).toString();
}

function checkFactKind(factKind: string): void {
  if (!(LINE3_FACT_KINDS as readonly string[]).includes(factKind)) {
    throw new Line4Error(`factKind must be one of ${LINE3_FACT_KINDS.join(", ")}`);
  }
}

type FactParts = Pick<Stamp4, "pathInt" | "depth" | "temporal" | "assignment" | "metric" | "point">;

function sharedLines(s: FactParts): string[] {
  checkAddress(s.pathInt, s.depth);
  return [
    line("pathInt", s.pathInt.toString()),
    line("depth", String(s.depth)),
    line("temporal", timeCell(s.temporal).text),
    line("assignment", text("assignment", s.assignment, true)),
    line("metric", text("metric", s.metric, true)),
    line("point", text("point", s.point, true)),
  ];
}

/** The `stampv:4` canonical string (6.1). */
export function canonicalString4(s: Stamp4): string {
  checkFactKind(s.factKind);
  let positionError = NOT_STATED;
  if (s.positionError !== null && s.positionError !== undefined) {
    const e = s.positionError;
    wrap(() => errorRadiusPm(e));
    positionError = jsNumberString(e);
  }
  if (s.pointError !== null && s.pointError !== undefined) {
    if (typeof s.pointError !== "number" || !Number.isFinite(s.pointError) || s.pointError < 0) {
      throw new Line4Error("pointError must be finite and 0 or greater");
    }
  }
  return [
    STAMP_LINE_4,
    line("datumId", DATUM_ID),
    line("epoch", "4"),
    ...sharedLines(s),
    line("pointValue", text("pointValue", s.pointValue)),
    line("lat", number("lat", s.lat)),
    line("lon", number("lon", s.lon)),
    line("alt", number("alt", s.alt)),
    line("latText", text("latText", s.latText)),
    line("lonText", text("lonText", s.lonText)),
    line("altText", text("altText", s.altText)),
    line("positionError", positionError),
    line("pointError", number("pointError", s.pointError)),
    line("factKind", s.factKind),
    line("source", text("source", s.source, true)),
    line("createdAt", checkTime("createdAt", s.createdAtMs)),
  ].join("\n");
}

function sha256(s: string): string {
  return createHash("sha256").update(s, "utf8").digest("hex");
}

/** The record ID: SHA-256 of the `stampv:4` canonical string (6.4). */
export function stampId4(s: Stamp4): string {
  return sha256(canonicalString4(s));
}

/** The `factv:2` canonical string (section 7). */
export function factCanonicalString4(s: FactParts): string {
  return [FACT_LINE_2, line("datumId", DATUM_ID), ...sharedLines(s)].join("\n");
}

/** The fact ID: the same for every record of the same fact. */
export function factId4(s: FactParts): string {
  return sha256(factCanonicalString4(s));
}

/**
 * The STAMP vector of a record of this line (`stampvec:2`, section 10): the
 * `stampvec:1` vector with the time read from the time cell (indices 7, 8
 * and 27) and the letters hashed exactly as written.
 */
export function stampVector4(s: Stamp4): number[] {
  canonicalString4(s);
  const cell = timeCell(s.temporal);
  let v: number[];
  try {
    v = buildStampVector({
      pathInt: s.pathInt,
      depth: s.depth,
      temporal: "0",
      assignment: s.assignment,
      metric: s.metric,
      point: s.point,
      pointValue: s.pointValue ?? null,
      lat: s.lat ?? null,
      lon: s.lon ?? null,
      alt: s.alt ?? null,
      source: s.source,
      createdAt: Number(s.createdAtMs),
      pointError: s.pointError ?? null,
      positionErrorM: s.positionError ?? null,
      factKind: s.factKind,
      textAsWritten: true,
    });
  } catch (e) {
    if (e instanceof StampVectorError) throw new Line4Error(e.message);
    throw e;
  }
  const startMs = floorDiv(cell.startFs, FS_PER_MS);
  v[7] = Number(startMs);
  v[8] = Number(cell.startFs - startMs * FS_PER_MS);
  v[VECTOR_TIME_LEVEL_INDEX] = cell.level;
  return v;
}

// ---- Comparing two Gobbo Voxels (section 11) ----

export type VoxelRelation = "same" | "a_holds_b" | "b_holds_a" | "apart";

/** Two Gobbo Voxels side by side: the sure fact first, then the distance. */
export interface VoxelComparison {
  relation: VoxelRelation;
  /** Centre to centre, whole picometres (rounded down). */
  centrePm: bigint;
  /** Edge of Gobbo Voxel A, whole picometres (rounded down). */
  edgeAPm: bigint;
  /** Edge of Gobbo Voxel B, whole picometres (rounded down). */
  edgeBPm: bigint;
}

function centreUnits(pathInt: bigint, depth: number): [bigint, bigint, bigint] {
  let ix = 0n;
  let iy = 0n;
  let iz = 0n;
  for (let level = 0; level < depth; level++) {
    const octant = (pathInt >> BigInt(3 * (depth - 1 - level))) & 7n;
    ix = (ix << 1n) | (octant >> 2n);
    iy = (iy << 1n) | ((octant >> 1n) & 1n);
    iz = (iz << 1n) | (octant & 1n);
  }
  const half = BigInt(LINE3_MAX_DEPTH - depth);
  return [(2n * ix + 1n) << half, (2n * iy + 1n) << half, (2n * iz + 1n) << half];
}

/** Compare two Gobbo Voxels by whole numbers (section 11). */
export function compareVoxels(pathA: bigint, depthA: number, pathB: bigint, depthB: number): VoxelComparison {
  checkAddress(pathA, depthA);
  checkAddress(pathB, depthB);
  let relation: VoxelRelation = "apart";
  if (pathA === pathB && depthA === depthB) relation = "same";
  else if (voxelContains(pathA, depthA, pathB, depthB)) relation = "a_holds_b";
  else if (voxelContains(pathB, depthB, pathA, depthA)) relation = "b_holds_a";
  const a = centreUnits(pathA, depthA);
  const b = centreUnits(pathB, depthB);
  let squared = 0n;
  for (let i = 0; i < 3; i++) squared += ((b[i] as bigint) - (a[i] as bigint)) ** 2n;
  return {
    relation,
    centrePm: isqrt((squared * ROOT_PICOMETERS * ROOT_PICOMETERS) >> 122n),
    edgeAPm: ROOT_PICOMETERS >> BigInt(depthA),
    edgeBPm: ROOT_PICOMETERS >> BigInt(depthB),
  };
}

// ---- Making a record (section 9) ----

/** One fact with its identities: what a producer stores and sends. */
export interface Record4 {
  stamp: Stamp4;
  /** The record ID (`stampv:4`). */
  stampId: string;
  /** The fact ID (`factv:2`). */
  factId: string;
  /** The written address of the Gobbo Voxel (`gv1`). */
  address: string;
}

/** What a producer states about one fact. The position is numbers or letters, never both. */
export interface RecordInput4 {
  time: string;
  assignment: string;
  metric: string;
  /** Text as written; a bigint is written as its digits and a number by the number rule (6.3). */
  point: string | number | bigint;
  source: string;
  createdAtMs: number | bigint;
  factKind: string;
  lat?: number | null;
  lon?: number | null;
  alt?: number | null;
  latText?: string | null;
  lonText?: string | null;
  altText?: string | null;
  positionError?: number | null;
  positionErrorText?: string | null;
  pointError?: number | null;
  pointValue?: string | null;
}

const given = (v: unknown): boolean => v !== null && v !== undefined;

/** A record of the size line from what a producer states (section 9). */
export function makeRecord4(i: RecordInput4): Record4 {
  let point: string;
  if (typeof i.point === "bigint") point = i.point.toString();
  else if (typeof i.point === "number") point = number("point", i.point);
  else point = i.point;
  const numbers = given(i.lat) || given(i.lon) || given(i.alt);
  const letters = given(i.latText) || given(i.lonText) || given(i.altText);
  if (numbers === letters) throw new Line4Error("the position is given as numbers or as letters, one of the two");
  if (given(i.positionError) && given(i.positionErrorText)) {
    throw new Line4Error("the position error is given as a number or as letters, not both");
  }
  const error = given(i.positionErrorText) ? decimalFloat64(i.positionErrorText as string) : (i.positionError ?? null);
  if (error !== null) wrap(() => errorRadiusPm(error));
  let g: Grid;
  let lat: number;
  let lon: number;
  let alt: number | null;
  if (letters) {
    if (!given(i.latText) || !given(i.lonText)) throw new Line4Error("latitude and longitude are both needed");
    g = gridText(i.latText as string, i.lonText as string, i.altText);
    lat = decimalFloat64(i.latText as string);
    lon = decimalFloat64(i.lonText as string);
    alt = given(i.altText) ? decimalFloat64(i.altText as string) : null;
  } else {
    if (!given(i.lat) || !given(i.lon)) throw new Line4Error("latitude and longitude are both needed");
    g = gridNumbers(i.lat as number, i.lon as number, i.alt);
    lat = i.lat as number;
    lon = i.lon as number;
    alt = given(i.alt) ? (i.alt as number) : null;
  }
  const depth = depthFor(error);
  const pathInt = pathIntAt(g, depth);
  const stamp: Stamp4 = {
    pathInt,
    depth,
    temporal: timeCell(i.time).text,
    assignment: i.assignment,
    metric: i.metric,
    point,
    source: i.source,
    createdAtMs: i.createdAtMs,
    factKind: i.factKind,
    positionError: error,
    pointValue: i.pointValue ?? null,
    lat,
    lon,
    alt,
    latText: i.latText ?? null,
    lonText: i.lonText ?? null,
    altText: i.altText ?? null,
    pointError: i.pointError ?? null,
  };
  return { stamp, stampId: stampId4(stamp), factId: factId4(stamp), address: wrap(() => formatAddress(pathInt, depth)) };
}

// ---- A table (section 12) ----

/** How the columns of a table are read. Columns are named by their exact header text. */
export interface TableRoles {
  lat: string;
  lon: string;
  time: string;
  assignment: string;
  height?: string | null;
  error?: string | null;
  /** The value columns; left out, every column that is not a role. */
  metrics?: readonly string[] | null;
  source: string;
  createdAtMs: number | bigint;
  factKind: string;
}

/** What a table gives: its records in order, and every row it refused with the reason. */
export interface TableResult {
  records: Record4[];
  refused: Array<{ row: number; reason: string }>;
}

/** One record for every value cell of a table of letters (section 12). */
export function recordsFromTable(
  header: readonly string[],
  rows: ReadonlyArray<readonly string[]>,
  roles: TableRoles,
): TableResult {
  const names = [...header];
  for (const n of names) text("a header cell", n, true);
  if (new Set(names).size !== names.length) throw new Line4Error("two columns have the same header");
  const height = roles.height ?? null;
  const error = roles.error ?? null;
  const roleNames = [roles.lat, roles.lon, roles.time, roles.assignment];
  if (height !== null) roleNames.push(height);
  if (error !== null) roleNames.push(error);
  if (new Set(roleNames).size !== roleNames.length) throw new Line4Error("one column is named for two roles");
  const metrics = roles.metrics ?? null;
  for (const name of [...roleNames, ...(metrics ?? [])]) {
    if (!names.includes(name)) throw new Line4Error(`the table has no column with the header ${JSON.stringify(name)}`);
  }
  const valueNames = metrics !== null ? [...metrics] : names.filter((n) => !roleNames.includes(n));
  if (new Set(valueNames).size !== valueNames.length || valueNames.some((n) => roleNames.includes(n))) {
    throw new Line4Error("a value column is named twice or is also a role");
  }
  text("source", roles.source, true);
  checkTime("createdAt", roles.createdAtMs);
  checkFactKind(roles.factKind);
  const at = new Map(names.map((n, k) => [n, k] as const));
  const col = (name: string): number => at.get(name) as number;
  const records: Record4[] = [];
  const refused: Array<{ row: number; reason: string }> = [];
  rows.forEach((row, index) => {
    try {
      if (row.length !== names.length || row.some((c) => typeof c !== "string")) {
        throw new Line4Error("the row does not have one text cell for every column");
      }
      for (const role of [roles.lat, roles.lon, roles.time, roles.assignment]) {
        if (row[col(role)] === "") throw new Line4Error(`the cell under ${JSON.stringify(role)} is empty`);
      }
      const made = (metric: string, point: string): Record4 =>
        makeRecord4({
          latText: row[col(roles.lat)] as string,
          lonText: row[col(roles.lon)] as string,
          altText: height !== null ? row[col(height)] || null : null,
          positionErrorText: error !== null ? row[col(error)] || null : null,
          time: row[col(roles.time)] as string,
          assignment: row[col(roles.assignment)] as string,
          metric,
          point,
          source: roles.source,
          createdAtMs: roles.createdAtMs,
          factKind: roles.factKind,
        });
      made("", ""); // the place, the time and the Assignment of the row are valid, whatever its values
      const out = valueNames.filter((n) => row[col(n)] !== "").map((n) => made(n, row[col(n)] as string));
      records.push(...out);
    } catch (e) {
      if (!(e instanceof Line4Error)) throw e;
      refused.push({ row: index, reason: e.message });
    }
  });
  return { records, refused };
}
