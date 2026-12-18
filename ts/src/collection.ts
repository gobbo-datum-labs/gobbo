// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

/**
 * Universal STAMP collection SDK surface (domain-agnostic).
 *
 * The platform's business model: **writing the collection and this SDK are
 * free; reading/querying the collection is paid.** This module gives any
 * cross-domain app the same two primitives the aviation vertical uses:
 *
 *   - `createStamp(...)` - PURE, offline, content-addressed STAMP builder.
 *     Turn (location, time, metric, value) into a canonical Gobbo STAMP with a
 *     deterministic `stampId`. No network, no key, no domain coupling: the same
 *     atom carries turbulence, soil moisture, or retail sales.
 *   - `CollectionClient` - thin HTTP client for the PAID read (and the free
 *     write). `query()` pulls STAMPs under a `pathOct` prefix + time window;
 *     `push()` posts created STAMPs to the free ingest endpoint.
 *
 * Determinism note: `createStamp` uses `smallestCommonGobboVoxel`, which is
 * precision-aware - pass `latStr`/`lonStr` as STRINGS so trailing-zero accuracy
 * is preserved (the voxel depth reflects the real coordinate precision).
 */

import { smallestCommonGobboVoxel } from "./gobbo.js";
import {
  computeStampIdFromStampV2,
  temporalStringToEpochMs,
  StampCanonicalV2Error,
  DATUM_ID,
  FACT_KIND_RAW,
  FACT_KIND_ESTIMATE,
} from "./stamp-canonical.js";
import { buildStampSentence, formatErrorPhrase } from "./stamp-sentence.js";

/** The Gobbo STAMP API run by Gobbo Datum Labs. */
export const DEFAULT_BASE_URL = "https://gobbodatumlabs.com";

export interface CreateStampInput {
  /** Latitude as a STRING to preserve precision (e.g. "40.6413"). */
  latStr: string;
  /** Longitude as a STRING to preserve precision (e.g. "-73.7781"). */
  lonStr: string;
  /** Altitude in meters (MSL). Defaults to 0. */
  alt?: number;
  /** Canonical temporal field (lossless; femto/nano/micro/milli/seconds string). */
  temporal: string | number;
  /** Who/what this fact is about (e.g. "callsign:GDL1", "sensor:field-7"). */
  assignment: string;
  /** What is measured (namespaced, e.g. "soil.moisture", "retail.sales"). */
  metric: string;
  /** The numeric "how much". */
  point: number | string;
  /** Lossless raw value when `point` is auxiliary/non-numeric (B.1/B.6). */
  pointValue?: string | null;
  /** Unit of `point` and `pointError` (UCUM code recommended). Not hashed. */
  pointUnit?: string | null;
  /** One-sigma (±) uncertainty of `point`, in `pointUnit`. Not hashed. */
  pointError?: number | null;
  /** "estimate" makes this an E-STAMP (a forecast); default "raw_measurement". */
  factKind?: string;
  /** Coarse substrate tag (e.g. "agriculture", "retail", "aviation"). */
  domain?: string | null;
  /** Producer label; defaults to the SDK id. */
  source?: string;
  /** Record-generation time (epoch ms); defaults to now. Distinct from temporal. */
  createdAt?: number;
}

export interface GobboStamp {
  pathOct: string | null;
  pathInt: string;
  depth: number;
  temporal: string;
  assignment: string;
  metric: string;
  point: string;
  pointValue: string | null;
  lat: number;
  lon: number;
  alt: number | null;
  domain: string | null;
  source: string;
  createdAt: number;
  factKind: string;
  datumId: string;
  /** Content-addressed SHA-256 of the stampv:2 canonical S/T/A/M/P bytes (C.7 / STAMP_CANONICAL_V2). */
  stampId: string;
  pointUnit: string | null;
  pointError: number | null;
  /** The frozen sentence (derived; never hashed). Future tense for an E-STAMP. */
  sentence: string;
}

/**
 * Build a domain-agnostic, content-addressed STAMP. Pure and free: no network,
 * no key. Identical inputs always produce an identical `stampId` across Swift,
 * Kotlin, and TS, so the same fact dedupes everywhere it is written.
 */
export function createStamp(input: CreateStampInput): GobboStamp {
  const alt = input.alt ?? 0;
  const scgv = smallestCommonGobboVoxel(input.latStr, input.lonStr, alt);
  const pathOct = scgv.pathOct || null;
  const pathInt = scgv.pathInt.toString();
  const depth = scgv.depth;

  const lat = parseFloat(input.latStr);
  const lon = parseFloat(input.lonStr);
  const temporal = String(input.temporal);
  const point = String(input.point);
  const pointValue = input.pointValue ?? point;
  const source = input.source ?? "gobbo-ts-sdk";
  const createdAt = input.createdAt ?? Date.now();

  // stampv:2 content id (spec/STAMP_CANONICAL_V2.md): the hashed
  // temporal is the lossless `temporal` string FLOORED to integer Unix ms;
  // strings are validated (control characters throw) and NFC-normalized.
  const temporalMs = temporalStringToEpochMs(temporal);
  if (temporalMs == null) {
    throw new StampCanonicalV2Error(
      `createStamp temporal must be a non-negative integer epoch time string, got "${temporal}"`
    );
  }
  const stampId = computeStampIdFromStampV2({
    pathOct,
    pathInt,
    depth,
    temporalMs,
    assignment: input.assignment,
    metric: input.metric,
    point,
    pointValue,
    lat,
    lon,
    alt,
    source,
    createdAtMs: Math.floor(createdAt),
  });

  const factKind = input.factKind ?? FACT_KIND_RAW;
  const pointUnit = input.pointUnit?.trim() || null;
  const pointError = input.pointError ?? null;
  formatErrorPhrase(pointError); // validates: finite and >= 0
  const isForecast = factKind === FACT_KIND_ESTIMATE;
  const sentence = buildStampSentence({
    pathOct,
    pathInt,
    depth,
    time: temporal,
    assignment: input.assignment,
    metric: input.metric,
    point,
    pointUnit,
    pointError,
    source,
    tense: isForecast ? "future" : "present",
    issuedAt: isForecast ? Math.floor(createdAt) : null,
  });

  return {
    pathOct,
    pathInt,
    depth,
    temporal,
    assignment: input.assignment,
    metric: input.metric,
    point,
    pointValue,
    lat,
    lon,
    alt,
    domain: input.domain ?? null,
    source,
    createdAt,
    factKind,
    datumId: DATUM_ID,
    stampId,
    pointUnit,
    pointError,
    sentence,
  };
}

/**
 * Mint an E-STAMP: a forecast in the same shape as the STAMP it predicts.
 * `temporal` is the time the forecast is for; `issuedAt` (epoch ms) is when
 * it was made and must be earlier.
 */
export function createEStamp(
  input: Omit<CreateStampInput, "createdAt" | "factKind"> & { issuedAt: number }
): GobboStamp {
  const validMs = temporalStringToEpochMs(String(input.temporal));
  if (validMs === null) {
    throw new StampCanonicalV2Error("createEStamp: temporal must be a non-negative integer epoch time");
  }
  if (input.issuedAt >= validMs) {
    throw new Error("an E-STAMP must be issued before the time it forecasts");
  }
  return createStamp({ ...input, createdAt: input.issuedAt, factKind: FACT_KIND_ESTIMATE });
}

export interface CollectionClientOptions {
  /** Origin of the collection API. Default "https://gobbodatumlabs.com". */
  baseUrl?: string;
  /** Bearer token (paid read entitlement / mobile identity). */
  token?: string;
  /** API key (sent as x-api-key) where the endpoint accepts one. */
  apiKey?: string;
  /** Read endpoint path. Default "/api/v1/stamps/under-path". */
  readPath?: string;
  /** Write endpoint path (free ingest). Default "/api/stamps/push". */
  writePath?: string;
  /** Custom fetch (tests/non-global runtimes). Defaults to globalThis.fetch. */
  fetchImpl?: typeof fetch;
}

export interface UnderPathQueryParams {
  /** pathOct prefix (required; whole-root scans are rejected by the server). */
  pathOct: string;
  metrics?: string[];
  factKinds?: string[];
  domain?: string;
  /** Inclusive lower bound, epoch ms. */
  since?: number;
  /** Inclusive upper bound, epoch ms. */
  until?: number;
  limit?: number;
  /** Opaque keyset cursor from a prior page's `next_cursor`. */
  cursor?: string;
}

export interface UnderPathResponse {
  ok: boolean;
  path_oct?: string;
  count?: number;
  truncated?: boolean;
  next_cursor?: string | null;
  stamps?: unknown[];
  error?: string;
}

/** Thin client for the universal collection's paid read + free write. */
export class CollectionClient {
  private readonly baseUrl: string;
  private readonly readPath: string;
  private readonly writePath: string;
  private readonly token?: string;
  private readonly apiKey?: string;
  private readonly fetchImpl: typeof fetch;

  constructor(opts: CollectionClientOptions) {
    this.baseUrl = (opts.baseUrl ?? DEFAULT_BASE_URL).replace(/\/+$/, "");
    this.readPath = opts.readPath ?? "/api/v1/stamps/under-path";
    this.writePath = opts.writePath ?? "/api/stamps/push";
    this.token = opts.token;
    this.apiKey = opts.apiKey;
    const f = opts.fetchImpl ?? globalThis.fetch;
    if (!f) throw new Error("No fetch implementation available; pass fetchImpl.");
    this.fetchImpl = f.bind(globalThis);
  }

  private headers(extra?: Record<string, string>): Record<string, string> {
    const h: Record<string, string> = { ...extra };
    if (this.token) h["Authorization"] = `Bearer ${this.token}`;
    if (this.apiKey) h["x-api-key"] = this.apiKey;
    return h;
  }

  /**
   * PAID read: pull STAMPs under a pathOct prefix within a time window.
   * Returns the parsed response; a 402 surfaces as `{ ok:false, error }` so
   * callers can prompt for an upgrade.
   */
  async query(params: UnderPathQueryParams): Promise<UnderPathResponse> {
    const url = new URL(this.baseUrl + this.readPath);
    url.searchParams.set("path_oct", params.pathOct);
    if (params.metrics?.length) url.searchParams.set("metrics", params.metrics.join(","));
    if (params.factKinds?.length) url.searchParams.set("fact_kinds", params.factKinds.join(","));
    if (params.domain) url.searchParams.set("domain", params.domain);
    if (params.since != null) url.searchParams.set("since", String(params.since));
    if (params.until != null) url.searchParams.set("until", String(params.until));
    if (params.limit != null) url.searchParams.set("limit", String(params.limit));
    if (params.cursor) url.searchParams.set("cursor", params.cursor);

    const res = await this.fetchImpl(url.toString(), { method: "GET", headers: this.headers() });
    return (await res.json()) as UnderPathResponse;
  }

  /** Convenience async iterator over all pages of a query (keyset pagination). */
  async *queryAll(params: UnderPathQueryParams): AsyncGenerator<unknown, void, void> {
    let cursor = params.cursor;
    for (;;) {
      const page = await this.query({ ...params, cursor });
      for (const s of page.stamps ?? []) yield s;
      if (!page.next_cursor) return;
      cursor = page.next_cursor;
    }
  }

  /**
   * FREE write: push created STAMPs to the ingest endpoint. The exact request
   * shape depends on the configured `writePath`; the default posts `{ stamps }`.
   */
  async push(stamps: GobboStamp[], extraBody?: Record<string, unknown>): Promise<unknown> {
    const res = await this.fetchImpl(this.baseUrl + this.writePath, {
      method: "POST",
      headers: this.headers({ "Content-Type": "application/json" }),
      body: JSON.stringify({ stamps, ...extraBody }),
    });
    return await res.json();
  }
}
