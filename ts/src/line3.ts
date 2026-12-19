// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

/**
 * The exactitude line: identity epoch 3, `stampv:3`, `factv:1`, `gv1`.
 *
 * Normative text: spec/STAMP_LINE_3.md. Conformance vectors:
 * conformance/stamp-line-3-vectors.json.
 *
 * Nothing here changes the frozen lines. Every function either gives the
 * one answer the standard defines or throws {@link Line3Error}; none
 * substitutes a default.
 */

import { createHash } from "node:crypto";
import {
  FX_PER_PICOMETER,
  ROOT_PICOMETERS,
  ceilDiv,
  ecefPmToGobboPm,
  float64ToFx,
  floorDiv,
  llaToEcefPm,
} from "./gobbo-exact.js";
import { DATUM_ID, jsNumberString, normalizeCanonicalStringFieldV2 } from "./stamp-canonical.js";
import { StampVectorError, buildStampVector } from "./stamp-vector.js";

export const STAMP_LINE_3 = "stampv:3";
export const FACT_LINE_1 = "factv:1";
export const ADDRESS_PREFIX = "gv1";
export const NOT_STATED = "not stated";
export const LINE3_MAX_DEPTH = 60;
/** The last millisecond of the year 9999. */
export const MAX_TIME_MS = 253402300799999;
export const LINE3_FACT_KINDS = ["raw_measurement", "derived_measurement", "estimate", "label", "correction"] as const;

/** An input the exactitude line refuses. */
export class Line3Error extends Error {
  constructor(message: string) {
    super(message);
    this.name = "Line3Error";
  }
}

// ---- Identity epoch 3: depth by containment, factor 1.0 (section 4) ----

/** The stated position error in whole picometres, rounded up (4.1). */
export function errorRadiusPm(errorM: number): bigint {
  if (typeof errorM !== "number" || !Number.isFinite(errorM) || errorM <= 0) {
    throw new Line3Error("position error must be finite and greater than 0");
  }
  return ceilDiv(float64ToFx(errorM), FX_PER_PICOMETER);
}

/** The grid point of a position; out-of-range input is refused (section 3). */
export function gridPm3(lat: number, lon: number, alt: number): [bigint, bigint, bigint] {
  for (const v of [lat, lon, alt]) {
    if (typeof v !== "number" || !Number.isFinite(v)) {
      throw new Line3Error("latitude, longitude and height must be finite numbers");
    }
  }
  if (lat < -90 || lat > 90) throw new Line3Error("latitude must be from -90 to 90");
  if (lon < -180 || lon > 180) throw new Line3Error("longitude must be from -180 to 180");
  try {
    const e = llaToEcefPm(lat, lon, alt);
    const g = ecefPmToGobboPm(e.xPm, e.yPm, e.zPm);
    return [g.gxPm, g.gyPm, g.gzPm];
  } catch {
    throw new Line3Error("the position is outside the datum");
  }
}

/** Deepest depth whose voxel wholly contains the error box (4.2). */
export function containmentDepth3(g: readonly [bigint, bigint, bigint], rPm: bigint): number {
  if (rPm < 1n) throw new Line3Error("error radius must be at least one picometre");
  if (g.some((v) => v - rPm < 0n || v + rPm >= ROOT_PICOMETERS)) {
    throw new Line3Error("the error volume is not inside the datum");
  }
  for (let depth = LINE3_MAX_DEPTH; depth >= 0; depth--) {
    const scale = 1n << BigInt(depth);
    if (g.every((v) => floorDiv((v - rPm) * scale, ROOT_PICOMETERS) === floorDiv((v + rPm) * scale, ROOT_PICOMETERS))) {
      return depth;
    }
  }
  throw new Line3Error("the error volume is not inside the datum");
}

function pathIntAt(g: readonly [bigint, bigint, bigint], depth: number): bigint {
  let path = 0n;
  for (let level = 1; level <= depth; level++) {
    const shift = 1n << BigInt(level);
    let octant = 0n;
    if ((g[0] * shift) / ROOT_PICOMETERS & 1n) octant |= 4n;
    if ((g[1] * shift) / ROOT_PICOMETERS & 1n) octant |= 2n;
    if ((g[2] * shift) / ROOT_PICOMETERS & 1n) octant |= 1n;
    path = (path << 3n) | octant;
  }
  return path;
}

/**
 * The Gobbo Voxel of a position under identity epoch 3. `errorM` is the
 * stated position error in metres, or `null` when no error is stated: the
 * depth is then 60 and no weight is claimed (4.3).
 */
export function voxelForError(
  lat: number,
  lon: number,
  alt: number,
  errorM: number | null,
): { pathInt: bigint; depth: number } {
  const g = gridPm3(lat, lon, alt);
  const depth = errorM === null || errorM === undefined ? LINE3_MAX_DEPTH : containmentDepth3(g, errorRadiusPm(errorM));
  return { pathInt: pathIntAt(g, depth), depth };
}

function checkAddress(pathInt: bigint, depth: number): void {
  if (typeof depth !== "number" || !Number.isInteger(depth) || depth < 0 || depth > LINE3_MAX_DEPTH) {
    throw new Line3Error("depth must be a whole number from 0 to 60");
  }
  if (typeof pathInt !== "bigint" || pathInt < 0n || pathInt >= 1n << BigInt(3 * depth)) {
    throw new Line3Error("pathInt must be a whole number from 0 to 8^depth - 1");
  }
}

/** Whether voxel A contains voxel B (4.5). */
export function voxelContains(pathA: bigint, depthA: number, pathB: bigint, depthB: number): boolean {
  checkAddress(pathA, depthA);
  checkAddress(pathB, depthB);
  return depthA <= depthB && pathB >> BigInt(3 * (depthB - depthA)) === pathA;
}

// ---- Time (section 5) ----

function checkTime(name: string, ms: number | bigint): string {
  const ok =
    typeof ms === "bigint"
      ? ms >= 0n && ms <= BigInt(MAX_TIME_MS)
      : typeof ms === "number" && Number.isInteger(ms) && ms >= 0 && ms <= MAX_TIME_MS;
  if (!ok) throw new Line3Error(`${name} must be whole milliseconds from 0 to ${MAX_TIME_MS}`);
  return BigInt(ms).toString();
}

/** Whole milliseconds from a time text; anything else is refused. */
export function timeMsFromText(text: string): number {
  if (typeof text !== "string" || !/^[0-9]{1,31}$/.test(text) || text.includes("\n")) {
    throw new Line3Error("time text must be 1 to 31 ASCII digits");
  }
  const v = BigInt(text);
  const n = text.length;
  let ms: bigint;
  if (n >= 22) ms = v / 10n ** 12n;
  else if (n >= 17) ms = v / 10n ** 6n;
  else if (n >= 15) ms = v / 10n ** 3n;
  else if (n >= 12) ms = v;
  else ms = v * 1000n;
  checkTime("time", ms);
  return Number(ms);
}

// ---- stampv:3 and factv:1 (sections 6 and 7) ----

/** Everything a producer states about one fact (6.1). */
export interface Stamp3 {
  pathInt: bigint;
  depth: number;
  temporalMs: number | bigint;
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
  alt?: number | null;
  latText?: string | null;
  lonText?: string | null;
  altText?: string | null;
  /** Stated error of the Point; `null` or absent when none is stated. */
  pointError?: number | null;
}

function text(name: string, value: string | null | undefined, required = false): string {
  if (value === null || value === undefined) {
    if (required) throw new Line3Error(`${name} must be text`);
    return "";
  }
  if (typeof value !== "string") throw new Line3Error(`${name} must be text`);
  try {
    return normalizeCanonicalStringFieldV2(name, value);
  } catch {
    throw new Line3Error(`${name} holds a control character`);
  }
}

function number(name: string, value: number | null | undefined): string {
  if (value === null || value === undefined) return "";
  if (typeof value !== "number" || !Number.isFinite(value)) throw new Line3Error(`${name} must be finite`);
  return jsNumberString(value);
}

function line(key: string, value: string): string {
  return `${key}:${Buffer.byteLength(value, "utf8")}:${value}`;
}

function sharedLines(s: Stamp3): string[] {
  checkAddress(s.pathInt, s.depth);
  return [
    line("pathInt", s.pathInt.toString()),
    line("depth", String(s.depth)),
    line("temporal", checkTime("temporal", s.temporalMs)),
    line("assignment", text("assignment", s.assignment, true)),
    line("metric", text("metric", s.metric, true)),
    line("point", text("point", s.point, true)),
  ];
}

/** The `stampv:3` canonical string (6.1). */
export function canonicalString3(s: Stamp3): string {
  if (!(LINE3_FACT_KINDS as readonly string[]).includes(s.factKind)) {
    throw new Line3Error(`factKind must be one of ${LINE3_FACT_KINDS.join(", ")}`);
  }
  let positionError = NOT_STATED;
  if (s.positionError !== null && s.positionError !== undefined) {
    errorRadiusPm(s.positionError);
    positionError = jsNumberString(s.positionError);
  }
  if (s.pointError !== null && s.pointError !== undefined) {
    if (typeof s.pointError !== "number" || !Number.isFinite(s.pointError) || s.pointError < 0) {
      throw new Line3Error("pointError must be finite and 0 or greater");
    }
  }
  return [
    STAMP_LINE_3,
    line("datumId", DATUM_ID),
    line("epoch", "3"),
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

/** The record ID: SHA-256 of the `stampv:3` canonical string (6.4). */
export function stampId3(s: Stamp3): string {
  return sha256(canonicalString3(s));
}

/**
 * The STAMP vector of a record of this line (spec section 10): the
 * `stampvec:1` vector unchanged. The record must be valid for the record ID
 * first. Index 7 is the time in milliseconds and index 8 is 0; a position
 * error that is not stated stays not stated (index 14 is 0).
 */
export function stampVector3(s: Stamp3): number[] {
  canonicalString3(s);
  try {
    return buildStampVector({
      pathInt: s.pathInt,
      depth: s.depth,
      // 27 digits: read by stampvec:1 as femtoseconds, so index 7 is the
      // milliseconds and index 8 is 0 for every time of this line.
      temporal: BigInt(s.temporalMs).toString().padStart(15, "0") + "000000000000",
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
    });
  } catch (e) {
    if (e instanceof StampVectorError) throw new Line3Error(e.message);
    throw e;
  }
}

/** The `factv:1` canonical string (section 7). */
export function factCanonicalString(
  s: Pick<Stamp3, "pathInt" | "depth" | "temporalMs" | "assignment" | "metric" | "point">,
): string {
  return [FACT_LINE_1, line("datumId", DATUM_ID), ...sharedLines(s as Stamp3)].join("\n");
}

/** The fact ID: the same for every record of the same fact. */
export function factId(
  s: Pick<Stamp3, "pathInt" | "depth" | "temporalMs" | "assignment" | "metric" | "point">,
): string {
  return sha256(factCanonicalString(s));
}

// ---- The written address gv1 (section 8) ----

function checkDigits(pathInt: bigint, depth: number): string {
  const n = BigInt(String(depth).padStart(2, "0") + pathInt.toString());
  return String(98n - ((n * 100n) % 97n)).padStart(2, "0");
}

/** `gv1:<depth>:<pathInt>:<check>`. */
export function formatAddress(pathInt: bigint, depth: number): string {
  checkAddress(pathInt, depth);
  return `${ADDRESS_PREFIX}:${depth}:${pathInt}:${checkDigits(pathInt, depth)}`;
}

/** The address of a written form; anything invalid is refused. */
export function parseAddress(textValue: string): { pathInt: bigint; depth: number } {
  const m = typeof textValue === "string" && !textValue.includes("\n")
    ? /^gv1:(0|[1-9][0-9]?):(0|[1-9][0-9]*):([0-9]{2})$/.exec(textValue)
    : null;
  if (!m) throw new Line3Error("not a written Gobbo Voxel address");
  const depth = Number(m[1]);
  const pathInt = BigInt(m[2] as string);
  checkAddress(pathInt, depth);
  if (m[3] !== checkDigits(pathInt, depth)) throw new Line3Error("the check digits of the address do not match");
  return { pathInt, depth };
}
