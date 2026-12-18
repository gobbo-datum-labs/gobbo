// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

/**
 * Canonical STAMP serialization and content-addressed stamp_id (Laws C.2, C.7).
 * Deterministic field order for hashing so identical facts get the same stamp_id.
 * Field order is the same on every platform, for cross-platform dedupe.
 *
 * TWO serializations live here:
 *   - v2 (`toCanonicalStringV2`) — the frozen format for ALL NEW mints.
 *     Normative spec: spec/STAMP_CANONICAL_V2.md.
 *   - v1 (`toCanonicalString` / `...Legacy`) — retained ONLY to verify ids of
 *     already-stored stamps and for the ingest acceptance bridge. v1 is
 *     vulnerable to field-boundary injection (unescaped `key:value` lines)
 *     and platform-dependent number formatting; never mint with it.
 */

import { createHash } from "crypto";

export const DATUM_ID = "gobbo:v1";
/** SHA-256 of "A|B|ROOT_METERS|CENTER_METERS|MAX_DEPTH|MILLIMETER_FACTOR|CONTAINMENT_MARGIN_FACTOR" */
export const DATUM_PARAMS_HASH = "4314894cc5878ba496064f57444fc74b2dcb950a59c30939c00824ddb49a5e3e";
export const POSITION_FRAME_LLA = "LLA_WGS84";
export const POSITION_FRAME_GOBBO_XYZ = "GOBBO_XYZ";
export const FACT_KIND_RAW = "raw_measurement";
export const FACT_KIND_ESTIMATE = "estimate";
export const FACT_KIND_DERIVED = "derived_measurement";
export const FACT_KIND_LABEL = "label";
export const FACT_KIND_CORRECTION = "correction";
export const TIMESCALE_UTC = "UTC";
export const CLOCK_SOURCE_SYSTEM = "system_realtime";

/** B.10: Registered frame_ids. Ad-hoc strings MUST NOT be used. */
export const ALLOWED_FRAME_IDS = [
  "GOBBO_XYZ",
  /** Within-voxel offsets measured from the Gobbo Voxel centre (seam point where all eight children meet). */
  "VOXEL_CENTER",
  "ECEF",
  "LLA_WGS84",
  /** Local GHN-related basis at voxel center: N-Line, east on H-Plane, down (G-Line); ECEF unit vectors. */
  "GHN_LOCAL",
  /** Same basis as GHN_LOCAL with explicit NED-style registration id (B.10). */
  "GHN_LOCAL_NED",
  /** @deprecated Prefer GHN_LOCAL_NED; retained for back-compat (same numeric basis). */
  "NED_GOBBO",
  "BODY_FRD",
  "BODY_NED",
] as const;

export type FrameId = (typeof ALLOWED_FRAME_IDS)[number];

export function isAllowedFrameId(id: string | null | undefined): id is FrameId {
  return id != null && ALLOWED_FRAME_IDS.includes(id as FrameId);
}

export interface CanonicalStampInput {
  pathOct: string | null;
  pathInt: string;
  depth: number;
  temporal: string;
  assignment: string;
  metric: string;
  point: string;
  /** B.1/B.6: lossless raw "how much" when point is non-numeric or auxiliary; included in C.7 hash. */
  pointValue?: string | null;
  lat?: number | null;
  lon?: number | null;
  alt?: number | null;
  source: string;
  createdAt: number;
}

/**
 * Build canonical string for hashing. Field order is fixed (C.2, C.5).
 * Every platform builds the same string, for the same stamp_id.
 */
export function toCanonicalString(s: CanonicalStampInput): string {
  const lines = [
    `datumId:${DATUM_ID}`,
    `pathOct:${s.pathOct ?? ""}`,
    `pathInt:${s.pathInt}`,
    `depth:${s.depth}`,
    `temporal:${s.temporal}`,
    `assignment:${s.assignment}`,
    `metric:${s.metric}`,
    `point:${s.point}`,
    `pointValue:${s.pointValue ?? ""}`,
    `lat:${s.lat != null ? String(s.lat) : ""}`,
    `lon:${s.lon != null ? String(s.lon) : ""}`,
    `alt:${s.alt != null ? String(s.alt) : ""}`,
    `source:${s.source}`,
    `createdAt:${s.createdAt}`,
  ];
  return lines.join("\n");
}

/**
 * Pre–pointValue migration canonical bytes (no `pointValue:` line). Matches older
 * Clients before Law #10 included auxiliary point data in C.7.
 * Used only for dual-hash acceptance during producer cutover; new rows always use {@link toCanonicalString}.
 */
export function toCanonicalStringLegacy(s: CanonicalStampInput): string {
  const lines = [
    `datumId:${DATUM_ID}`,
    `pathOct:${s.pathOct ?? ""}`,
    `pathInt:${s.pathInt}`,
    `depth:${s.depth}`,
    `temporal:${s.temporal}`,
    `assignment:${s.assignment}`,
    `metric:${s.metric}`,
    `point:${s.point}`,
    `lat:${s.lat != null ? String(s.lat) : ""}`,
    `lon:${s.lon != null ? String(s.lon) : ""}`,
    `alt:${s.alt != null ? String(s.alt) : ""}`,
    `source:${s.source}`,
    `createdAt:${s.createdAt}`,
  ];
  return lines.join("\n");
}

/** C.7: stamp_id = hash(canonical_bytes), SHA-256 hex. */
export function computeStampId(canonical: string): string {
  return createHash("sha256").update(canonical, "utf8").digest("hex");
}

export function computeStampIdFromStamp(s: CanonicalStampInput): string {
  return computeStampId(toCanonicalString(s));
}

export function computeStampIdFromStampLegacy(s: CanonicalStampInput): string {
  return computeStampId(toCanonicalStringLegacy(s));
}

// ---------------------------------------------------------------------------
// STAMP canonical serialization v2 (frozen; normative spec:
// spec/STAMP_CANONICAL_V2.md).
//
// v2 fixes the release-blocking identity vulnerability of the v1 newline-
// joined `key:value` format: unescaped values allowed field-boundary
// injection (`assignment = "X\nassignment:Y"` collided with a different
// record). v2 is structurally unambiguous (length-prefixed fields), rejects
// control characters at mint, NFC-normalizes strings, freezes ONE number
// formatting rule (ECMAScript Number::toString) and freezes the hashed
// temporal as integer Unix milliseconds.
//
// v1 (`toCanonicalString` above) remains ONLY to verify the ids of stamps
// that were already stored (append-only; old ids are frozen forever) and for
// the transition acceptance bridge. ALL NEW MINTS MUST USE v2.
// ---------------------------------------------------------------------------

/** First line of every v2 canonical string; namespaces v2 ids away from v1. */
export const STAMP_CANONICAL_V2_VERSION_LINE = "stampv:2";

export interface CanonicalStampInputV2 {
  pathOct: string | null;
  pathInt: string;
  depth: number;
  /**
   * Frozen temporal identity: INTEGER count of milliseconds since the Unix
   * epoch (UTC, POSIX time as provided by the platform clock — leap seconds
   * are absorbed by the clock, not by this field). Sub-millisecond inputs
   * are floored to the millisecond by the caller (see
   * `temporalStringToEpochMs`).
   */
  temporalMs: number;
  assignment: string;
  metric: string;
  point: string;
  /** Lossless raw "how much" when point is non-numeric or auxiliary. */
  pointValue?: string | null;
  lat?: number | null;
  lon?: number | null;
  alt?: number | null;
  source: string;
  /** Record-generation time: INTEGER milliseconds since Unix epoch (UTC). */
  createdAtMs: number;
}

/** Thrown when a stamp field violates the frozen v2 validation rules. */
export class StampCanonicalV2Error extends Error {
  constructor(message: string) {
    super(message);
    this.name = "StampCanonicalV2Error";
  }
}

/**
 * The ONE frozen number-to-string rule for every numeric field:
 * ECMAScript 2015 `Number::toString(10)` (shortest round-trip decimal).
 * In this reference implementation it IS `String(x)`. Porters (Kotlin,
 * Python) must reimplement it — see spec/STAMP_CANONICAL_V2.md.
 * Rejects NaN / ±Infinity; normalizes -0 to 0 before formatting.
 */
export function jsNumberString(x: number): string {
  if (!Number.isFinite(x)) {
    throw new StampCanonicalV2Error(
      `stampv:2 rejects non-finite numeric field value: ${String(x)}`
    );
  }
  return Object.is(x, -0) ? "0" : String(x);
}

/**
 * v2 field integrity: NFC-normalize the string, then reject any Unicode
 * control character U+0000–U+001F or U+007F. This makes the v1 newline
 * injection impossible for conformant writers (the length prefix makes it
 * harmless even for non-conformant ones).
 */
export function normalizeCanonicalStringFieldV2(field: string, value: string): string {
  const nfc = value.normalize("NFC");
  for (const ch of nfc) {
    const cp = ch.codePointAt(0) as number;
    if (cp <= 0x1f || cp === 0x7f) {
      throw new StampCanonicalV2Error(
        `stampv:2 field "${field}" contains forbidden control character U+${cp
          .toString(16)
          .toUpperCase()
          .padStart(4, "0")}`
      );
    }
  }
  return nfc;
}

function integerFieldStringV2(field: string, value: number): string {
  if (!Number.isSafeInteger(value)) {
    throw new StampCanonicalV2Error(
      `stampv:2 field "${field}" must be a safe integer, got: ${String(value)}`
    );
  }
  return Object.is(value, -0) ? "0" : String(value);
}

/** `key:<utf8ByteLen>:<value>` — the v2 length-prefix grammar (injective). */
function fieldLineV2(key: string, value: string): string {
  return `${key}:${Buffer.byteLength(value, "utf8")}:${value}`;
}

/**
 * Serialize 14 already-stringified field values with the v2 length-prefix
 * grammar, WITHOUT validation or normalization.
 *
 * @internal Exposed ONLY so conformance tests can prove that even hostile
 * values (control characters, injected `key:` text) cannot make two distinct
 * field tuples serialize to the same byte string. Writers must never call
 * this; use {@link toCanonicalStringV2}.
 */
export function unsafeSerializeCanonicalV2FieldsNoValidation(fields: {
  datumId: string;
  pathOct: string;
  pathInt: string;
  depth: string;
  temporal: string;
  assignment: string;
  metric: string;
  point: string;
  pointValue: string;
  lat: string;
  lon: string;
  alt: string;
  source: string;
  createdAt: string;
}): string {
  const lines = [
    STAMP_CANONICAL_V2_VERSION_LINE,
    fieldLineV2("datumId", fields.datumId),
    fieldLineV2("pathOct", fields.pathOct),
    fieldLineV2("pathInt", fields.pathInt),
    fieldLineV2("depth", fields.depth),
    fieldLineV2("temporal", fields.temporal),
    fieldLineV2("assignment", fields.assignment),
    fieldLineV2("metric", fields.metric),
    fieldLineV2("point", fields.point),
    fieldLineV2("pointValue", fields.pointValue),
    fieldLineV2("lat", fields.lat),
    fieldLineV2("lon", fields.lon),
    fieldLineV2("alt", fields.alt),
    fieldLineV2("source", fields.source),
    fieldLineV2("createdAt", fields.createdAt),
  ];
  return lines.join("\n");
}

/**
 * Build the frozen v2 canonical string (validated + normalized).
 * Grammar, field order, and worked example: spec/STAMP_CANONICAL_V2.md.
 * Nullable fields (`pathOct`, `pointValue`, `lat`, `lon`, `alt`) serialize as
 * the empty value (byte length 0); numbers never format to "", so "" is
 * unambiguously "absent".
 */
export function toCanonicalStringV2(s: CanonicalStampInputV2): string {
  const depthStr = integerFieldStringV2("depth", s.depth);
  if (s.depth < 0) {
    throw new StampCanonicalV2Error(`stampv:2 field "depth" must be >= 0, got: ${s.depth}`);
  }
  return unsafeSerializeCanonicalV2FieldsNoValidation({
    datumId: DATUM_ID,
    pathOct: normalizeCanonicalStringFieldV2("pathOct", s.pathOct ?? ""),
    pathInt: normalizeCanonicalStringFieldV2("pathInt", s.pathInt),
    depth: depthStr,
    temporal: integerFieldStringV2("temporalMs", s.temporalMs),
    assignment: normalizeCanonicalStringFieldV2("assignment", s.assignment),
    metric: normalizeCanonicalStringFieldV2("metric", s.metric),
    point: normalizeCanonicalStringFieldV2("point", s.point),
    pointValue: normalizeCanonicalStringFieldV2("pointValue", s.pointValue ?? ""),
    lat: s.lat != null ? jsNumberString(s.lat) : "",
    lon: s.lon != null ? jsNumberString(s.lon) : "",
    alt: s.alt != null ? jsNumberString(s.alt) : "",
    source: normalizeCanonicalStringFieldV2("source", s.source),
    createdAt: integerFieldStringV2("createdAtMs", s.createdAtMs),
  });
}

/** v2 stamp_id = SHA-256 over the UTF-8 bytes of the v2 canonical string, 64-hex lowercase. */
export function computeStampIdFromStampV2(s: CanonicalStampInputV2): string {
  return computeStampId(toCanonicalStringV2(s));
}

/**
 * Floor a lossless canonical `temporal` string (femto/nano/micro/milli/
 * seconds since epoch, detected by integer digit count) to INTEGER Unix
 * milliseconds — the frozen v2 hashed temporal. Truncation rule: floor to
 * the millisecond (BigInt division; inputs are non-negative by contract).
 * Returns null when the input is not a parseable non-negative integer string.
 */
export function temporalStringToEpochMs(temporal: string): number | null {
  const intPart = String(temporal).trim().split(".")[0];
  if (!/^\d+$/.test(intPart)) return null;
  let big: bigint;
  try {
    big = BigInt(intPart);
  } catch {
    return null;
  }
  const len = intPart.length;
  if (len >= 22) return Number(big / 1_000_000_000_000n); // femtoseconds -> ms
  if (len >= 17) return Number(big / 1_000_000n); // nanoseconds -> ms
  if (len >= 15) return Number(big / 1_000n); // microseconds -> ms
  if (len >= 12) return Number(big); // milliseconds
  return Number(big) * 1000; // seconds -> ms
}
