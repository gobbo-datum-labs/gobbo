// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

/**
 * Canonical Gobbo STAMP sentence builder — the ONE shared implementation.
 *
 * Frozen template (spec/STAMP.md §2):
 *
 *   "At {voxel}@{depth} at {timeIso}, {assignment}'s {metric} of {value}."
 *
 * - {voxel}    = pathOct when available, otherwise pathInt.
 * - {timeIso}  = ISO-8601 UTC (e.g. 2026-01-01T12:00:00.000Z). If the event
 *                time cannot be parsed, the raw string is used verbatim.
 * - {assignment}'s = possessive; assignments ending in s/S take a bare
 *                apostrophe ("nexrads'" style).
 * - {value}    = point, followed by " {pointUnit}" when a unit is present.
 *
 * The sentence is a derived, human/RAG-facing rendering of the S/T/A/M/P
 * tuple. It does NOT feed the content-addressed stamp_id hash (that is
 * the frozen stampv:2 serialization in stamp-canonical.ts).
 *
 * Every sentence-producing STAMP writer (radar, weather, turbulence, system
 * intel events, ArduPilot converter) must build sentences through this module
 * so a dorm-room programmer and a Fortune 500 pipeline emit byte-identical
 * sentences for the same fact.
 */

import { jsNumberString, temporalStringToEpochMs } from "./stamp-canonical.js";

/**
 * The frozen template, exported for docs/tests.
 * Placeholders: voxel, depth, timeIso, assignment (possessive), metric, value.
 */
export const STAMP_SENTENCE_TEMPLATE =
  "At {voxel}@{depth} at {timeIso}, {assignment}'s {metric} of {value}.";

/** Possessive: "Iran" → "Iran's", "USA" → "USA's", trailing s → bare apostrophe. */
export function possessive(assignment: string): string {
  const s = assignment.trim();
  if (!s) return "unknown's";
  if (s.endsWith("s") || s.endsWith("S")) return `${s}'`;
  return `${s}'s`;
}

/**
 * Low-level assembly from pre-formatted phrases. All higher-level builders
 * delegate here so the template exists once.
 */
export function assembleStampSentence(
  voxelPhrase: string,
  timePhrase: string,
  assignment: string,
  metric: string,
  valuePhrase: string,
  extras: {
    /** Pre-formatted "±{error}", or "" when unknown. */
    errorPhrase?: string;
    source?: string | null;
    tense?: StampSentenceTense;
    /** Pre-formatted issue time (future tense only). */
    issuedPhrase?: string | null;
  } = {}
): string {
  const m = (metric || "value").trim();
  const v = (valuePhrase ?? "").toString().trim() || "—";
  const tense = extras.tense ?? "present";
  if (tense !== "present" && tense !== "future") {
    throw new Error(`tense must be "present" or "future", got ${JSON.stringify(tense)}`);
  }
  const verb = tense === "future" ? "will be" : "of";
  let out = `At ${voxelPhrase} at ${timePhrase}, ${possessive(assignment)} ${m} ${verb} ${v}`;
  if (extras.errorPhrase) out += ` ${extras.errorPhrase}`;
  const src = (extras.source ?? "").trim();
  if (src) out += `, per ${src}`;
  if (tense === "future" && extras.issuedPhrase) out += `, issued ${extras.issuedPhrase}`;
  return `${out}.`;
}

/** Present tense for a STAMP; future tense for an E-STAMP (a forecast). */
export type StampSentenceTense = "present" | "future";

/** Full present-tense template; bracketed parts are omitted when absent. */
export const STAMP_SENTENCE_TEMPLATE_FULL =
  "At {voxel}@{depth} at {timeIso}, {assignment}'s {metric} of {value}[ ±{error}][, per {source}].";

/** Future tense (E-STAMP); bracketed parts are omitted when absent. */
export const ESTAMP_SENTENCE_TEMPLATE =
  "At {voxel}@{depth} at {timeIso}, {assignment}'s {metric} will be {value}[ ±{error}][, per {source}][, issued {issuedIso}].";

/** "±{error}" in the frozen number format, or "" when unknown. Rejects negative / non-finite. */
export function formatErrorPhrase(pointError: number | string | null | undefined): string {
  if (pointError === null || pointError === undefined || pointError === "") return "";
  const value = Number(pointError);
  if (!Number.isFinite(value) || value < 0) {
    throw new Error(`pointError must be a finite number >= 0, got ${JSON.stringify(pointError)}`);
  }
  return `±${jsNumberString(value)}`;
}

export type StampSentenceInput = {
  /** Octal voxel path; preferred voxel phrase when present. */
  pathOct?: string | null;
  /** Decimal voxel path; fallback voxel phrase. */
  pathInt?: string | null;
  depth: number;
  /**
   * Event time: Date, epoch milliseconds, or a time string. Strings that
   * parse as dates are normalized to ISO-8601 UTC; otherwise used verbatim.
   */
  time: Date | number | string;
  assignment: string;
  metric: string;
  /** The Point ("how much"), as stored on the row. */
  point: string;
  /** Optional unit appended to the value phrase (e.g. "dBZ", "m/s"). */
  pointUnit?: string | null;
  /** One-sigma (±) uncertainty of the Point, in the same unit. */
  pointError?: number | string | null;
  /** Producer label, rendered as ", per {source}". */
  source?: string | null;
  /** "future" renders an E-STAMP ("will be"). Default "present". */
  tense?: StampSentenceTense;
  /** E-STAMP only: when the forecast was issued. */
  issuedAt?: Date | number | string | null;
};

/**
 * ISO-8601 UTC (ms precision) for parseable times; verbatim otherwise.
 * A non-negative integer (number or string) is a Unix time whose scale is
 * detected by digit count exactly as in stampv:2 (seconds through
 * femtoseconds); any other string is tried as an ISO date.
 */
export function formatTimePhrase(time: Date | number | string): string {
  if (time instanceof Date) return time.toISOString();
  const raw = (typeof time === "number" ? (Number.isFinite(time) ? String(Math.trunc(time)) : String(time)) : time).trim();
  const epochMs = temporalStringToEpochMs(raw);
  if (epochMs !== null && Number.isFinite(epochMs)) {
    const d = new Date(epochMs);
    if (Number.isFinite(d.getTime())) return d.toISOString();
  }
  if (typeof time === "number") {
    return Number.isFinite(time) ? new Date(time).toISOString() : String(time);
  }
  // Only ISO-8601 shapes are dates; anything else is used verbatim.
  if (!/^\d{4}-\d{2}-\d{2}/.test(raw)) return raw;
  const parsed = Date.parse(raw);
  return Number.isFinite(parsed) ? new Date(parsed).toISOString() : raw;
}

/**
 * Build the canonical Gobbo sentence for a STAMP row.
 * This is the single entry point for `stamps.gobbo_sentence`.
 */
export function buildStampSentence(input: StampSentenceInput): string {
  const voxelPath =
    input.pathOct && input.pathOct.length > 0
      ? input.pathOct
      : String(input.pathInt ?? "0");
  const voxelPhrase = `${voxelPath}@${input.depth}`;
  const unit = input.pointUnit?.trim();
  const valuePhrase = unit ? `${input.point} ${unit}` : input.point;
  const issued = input.issuedAt;
  return assembleStampSentence(
    voxelPhrase,
    formatTimePhrase(input.time),
    input.assignment,
    input.metric,
    valuePhrase,
    {
      errorPhrase: formatErrorPhrase(input.pointError),
      source: input.source,
      tense: input.tense,
      issuedPhrase: issued === null || issued === undefined || issued === "" ? null : formatTimePhrase(issued),
    }
  );
}
