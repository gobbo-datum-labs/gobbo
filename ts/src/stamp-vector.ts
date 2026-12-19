// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

/**
 * The STAMP vector: one fixed vector for one STAMP (`stampvec:1`).
 *
 * Normative reference: spec/STAMP_VECTOR.md. The same STAMP data gives the
 * same 512 numbers in every language of this SDK. Every number is an exact
 * integer or a value the record already carries; nothing is rounded.
 */

import { createHash } from "crypto";
import { getGobboCenterEcefPm } from "./gobbo.js";
import { normalizeCanonicalStringFieldV2 } from "./stamp-canonical.js";

export const STAMP_VECTOR_VERSION = "stampvec:1";
export const STAMP_VECTOR_LENGTH = 512;

/** Fact kinds in the order of their places (indices 22 to 26). */
export const STAMP_VECTOR_FACT_KINDS = [
  "raw_measurement",
  "derived_measurement",
  "estimate",
  "label",
  "correction",
] as const;

/** Hashed text blocks: record member, first index, length. */
export const STAMP_VECTOR_TEXT_BLOCKS = [
  { field: "assignment", start: 32, length: 160 },
  { field: "metric", start: 192, length: 160 },
  { field: "point", start: 352, length: 64 },
  { field: "pointUnit", start: 416, length: 32 },
  { field: "source", start: 448, length: 64 },
] as const;

/** The members of a STAMP record that the vector reads (spec/STAMP.md §1.1). */
export interface StampVectorInput {
  pathInt: string | bigint;
  depth: number;
  temporal: string | number | bigint;
  assignment: string;
  metric: string;
  point: string;
  pointValue?: string | null;
  lat?: number | null;
  lon?: number | null;
  alt?: number | null;
  source?: string | null;
  createdAt: number;
  pointUnit?: string | null;
  pointError?: number | null;
  positionErrorM?: number | null;
  factKind?: string;
  /** Only the size line (`stampvec:2`): the letters are hashed exactly as written. */
  textAsWritten?: boolean;
}

export class StampVectorError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "StampVectorError";
  }
}

const PM_PER_M = 1_000_000_000_000n;
const NUMBER_RE = /^[-+]?([0-9]+\.?[0-9]*|\.[0-9]+)([eE][-+]?[0-9]+)?$/;
const DIGITS_RE = /^[0-9]+$/;

function trimSpaces(s: string): string {
  return s.replace(/^ +| +$/g, "");
}

function splitTime(temporal: string): [number, number] {
  const digits = trimSpaces(temporal).split(".")[0];
  const n = digits.length;
  if (n === 0 || n > 30 || !DIGITS_RE.test(digits)) {
    throw new StampVectorError(`temporal must be a non-negative integer epoch time, got ${temporal}`);
  }
  let ms: string;
  let rest: number;
  if (n >= 22) {
    ms = digits.slice(0, n - 12);
    rest = Number(digits.slice(n - 12));
  } else if (n >= 17) {
    ms = digits.slice(0, n - 6);
    rest = Number(digits.slice(n - 6)) * 1_000_000;
  } else if (n >= 15) {
    ms = digits.slice(0, n - 3);
    rest = Number(digits.slice(n - 3)) * 1_000_000_000;
  } else if (n >= 12) {
    ms = digits;
    rest = 0;
  } else {
    ms = `${digits}000`;
    rest = 0;
  }
  const big = BigInt(ms);
  if (big > BigInt(Number.MAX_SAFE_INTEGER)) {
    throw new StampVectorError(`temporal is out of range: ${temporal}`);
  }
  return [Number(big), rest];
}

function pointNumber(point: string): number | null {
  const text = trimSpaces(point);
  if (!NUMBER_RE.test(text)) return null;
  const value = Number(text);
  return Number.isFinite(value) ? value + 0 : null;
}

function optionalNumber(name: string, value: number | null | undefined, nonNegative: boolean): number | null {
  if (value === null || value === undefined) return null;
  if (typeof value !== "number" || !Number.isFinite(value) || (nonNegative && value < 0)) {
    throw new StampVectorError(`${name} must be a finite number${nonNegative ? " >= 0" : ""}, got ${String(value)}`);
  }
  return value + 0;
}

function tokens(data: Buffer): Buffer[] {
  const out: Buffer[] = [];
  let cur: number[] = [];
  for (const b of data) {
    if (b >= 0x41 && b <= 0x5a) cur.push(b + 0x20);
    else if ((b >= 0x30 && b <= 0x39) || (b >= 0x61 && b <= 0x7a) || b >= 0x80) cur.push(b);
    else if (cur.length) {
      out.push(Buffer.from(cur));
      cur = [];
    }
  }
  if (cur.length) out.push(Buffer.from(cur));
  return out;
}

function hashText(
  vec: number[],
  field: string,
  start: number,
  length: number,
  text: string | null | undefined,
  asWritten = false,
): void {
  if (!text) return;
  let nfc: string;
  try {
    nfc = asWritten ? text : normalizeCanonicalStringFieldV2(field, text);
  } catch (e) {
    throw new StampVectorError((e as Error).message);
  }
  const data = Buffer.from(nfc, "utf8");
  const prefix = Buffer.from(`${STAMP_VECTOR_VERSION}|${field}|`, "ascii");
  const features = [Buffer.concat([Buffer.from("="), data]), ...tokens(data).map((t) => Buffer.concat([Buffer.from("~"), t]))];
  for (const feature of features) {
    const digest = createHash("sha256").update(prefix).update(feature).digest();
    const index = digest.readUInt32BE(0) % length;
    vec[start + index] += digest[4] % 2 === 0 ? 1 : -1;
  }
}

/** The STAMP vector (`stampvec:1`) from the members of a STAMP record. */
export function buildStampVector(input: StampVectorInput): number[] {
  let path: bigint;
  try {
    path = typeof input.pathInt === "bigint" ? input.pathInt : BigInt(String(input.pathInt).match(/^-?[0-9]+$/) ? input.pathInt : "x");
  } catch {
    throw new StampVectorError(`pathInt is not an integer: ${String(input.pathInt)}`);
  }
  const depth = input.depth;
  if (!Number.isInteger(depth) || depth < 0 || depth > 60) {
    throw new StampVectorError(`depth must be an integer 0 to 60, got ${String(depth)}`);
  }
  if (path < 0n || path >= 1n << BigInt(3 * depth)) {
    throw new StampVectorError(`pathInt ${path} is outside depth ${depth}`);
  }
  const [temporalMs, temporalRestFs] = splitTime(String(input.temporal));
  const created = input.createdAt;
  if (!Number.isSafeInteger(created) || created < 0) {
    throw new StampVectorError(`createdAt is out of range: ${String(created)}`);
  }
  const factKind = input.factKind ?? "raw_measurement";
  const kindIndex = (STAMP_VECTOR_FACT_KINDS as readonly string[]).indexOf(factKind);
  if (kindIndex < 0) throw new StampVectorError(`factKind ${factKind} is not one of the five kinds`);

  const vec: number[] = new Array(STAMP_VECTOR_LENGTH).fill(0);
  const centre = depth === 0 ? { xPm: 0n, yPm: 0n, zPm: 0n } : getGobboCenterEcefPm(path, depth);
  [centre.xPm, centre.yPm, centre.zPm].forEach((pm, axis) => {
    const whole = pm / PM_PER_M; // BigInt division rounds toward zero
    vec[2 * axis] = Number(whole) + 0;
    vec[2 * axis + 1] = Number(pm - whole * PM_PER_M) + 0;
  });
  vec[6] = depth;
  vec[7] = temporalMs;
  vec[8] = temporalRestFs;
  vec[9] = created;

  const pointStr = String(input.point);
  const number = pointNumber(pointStr);
  if (number !== null) {
    vec[10] = 1;
    vec[11] = number;
  }
  const pairs: Array<[number, number | null]> = [
    [12, optionalNumber("pointError", input.pointError, true)],
    [14, optionalNumber("positionErrorM", input.positionErrorM, true)],
    [16, optionalNumber("lat", input.lat, false)],
    [18, optionalNumber("lon", input.lon, false)],
    [20, optionalNumber("alt", input.alt, false)],
  ];
  for (const [index, value] of pairs) {
    if (value !== null) {
      vec[index] = 1;
      vec[index + 1] = value;
    }
  }
  vec[22 + kindIndex] = 1;

  const texts: Record<string, string | null | undefined> = {
    assignment: input.assignment,
    metric: input.metric,
    point: input.pointValue ? input.pointValue : pointStr,
    pointUnit: input.pointUnit,
    source: input.source,
  };
  for (const block of STAMP_VECTOR_TEXT_BLOCKS) {
    hashText(vec, block.field, block.start, block.length, texts[block.field], input.textAsWritten === true);
  }
  return vec;
}
