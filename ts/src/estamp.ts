// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

/**
 * E-STAMP: the future tense of a STAMP, and how it is scored
 * (spec/STAMP.md §4–§5).
 *
 * An E-STAMP is a forecast written in exactly the same shape as the STAMP it
 * predicts: same Gobbo Voxel, same valid time, same subject, same metric, a
 * predicted value with its ± error and unit, and the source that made it. Its
 * factKind is "estimate" and its createdAt is the moment it was issued.
 */

import { jsNumberString, temporalStringToEpochMs, FACT_KIND_ESTIMATE } from "./stamp-canonical.js";

/** The fields of a STAMP record that scoring reads. */
export interface ScorableStamp {
  pathInt: string;
  depth: number;
  /** Lossless temporal string/number (scale by digit count), or use temporalMs. */
  temporal?: string | number;
  /** Integer Unix milliseconds; wins over `temporal` when given. */
  temporalMs?: number;
  assignment: string;
  metric: string;
  point: string | number;
  pointUnit?: string | null;
  pointError?: number | null;
  source: string;
  /** Record-generation time, ms. For an E-STAMP this is the issue time. */
  createdAt?: number;
  createdAtMs?: number;
  factKind: string;
  stampId: string;
}

export interface EStampScore {
  estampId: string;
  stampId: string;
  /** observed − forecast, in the shared unit. */
  error: number;
  absError: number;
  /** Lead time: valid time − issue time, seconds. */
  leadTimeS: number;
  /** sqrt(forecastError² + observedError²); null if neither is known. */
  combinedSigma: number | null;
  /** error / combinedSigma; null when combinedSigma is null or 0. */
  z: number | null;
  /** |error| <= combinedSigma; null when unknown. */
  withinError: boolean | null;
  /** The voxel the two are compared in (the coarser one, which contains both). */
  commonPathInt: string;
  commonDepth: number;
  /** One sentence describing the result. */
  sentence: string;
}

export class EStampError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "EStampError";
  }
}

function timeMs(s: ScorableStamp): number {
  if (typeof s.temporalMs === "number") return s.temporalMs;
  const ms = s.temporal === undefined ? null : temporalStringToEpochMs(String(s.temporal));
  if (ms === null) throw new EStampError("a STAMP needs temporalMs or an integer temporal");
  return ms;
}

function createdMs(s: ScorableStamp): number {
  const v = s.createdAtMs ?? s.createdAt;
  if (typeof v !== "number") throw new EStampError("an E-STAMP needs createdAt (its issue time)");
  return v;
}

/**
 * Score an E-STAMP against the real STAMP for the same place, time, subject
 * and metric. Refuses (throws EStampError) any pair spec/STAMP.md §5 excludes.
 */
export function scoreEStamp(
  estamp: ScorableStamp,
  observed: ScorableStamp,
  options: { timeToleranceMs?: number } = {}
): EStampScore {
  const tolerance = options.timeToleranceMs ?? 0;
  if (estamp.factKind !== FACT_KIND_ESTIMATE) {
    throw new EStampError("first argument must be an E-STAMP (factKind 'estimate')");
  }
  if (observed.factKind === FACT_KIND_ESTIMATE) {
    throw new EStampError("second argument must be an observation, not another E-STAMP");
  }
  if (estamp.assignment !== observed.assignment) throw new EStampError("assignment differs");
  if (estamp.metric !== observed.metric) throw new EStampError("metric differs");
  if (estamp.pointUnit && observed.pointUnit && estamp.pointUnit !== observed.pointUnit) {
    throw new EStampError("unit differs");
  }
  const validMs = timeMs(estamp);
  const seenMs = timeMs(observed);
  if (Math.abs(validMs - seenMs) > tolerance) {
    throw new EStampError(`valid times differ by ${Math.abs(validMs - seenMs)} ms (tolerance ${tolerance} ms)`);
  }
  const commonDepth = Math.min(estamp.depth, observed.depth);
  const a = BigInt(estamp.pathInt) >> BigInt(3 * (estamp.depth - commonDepth));
  const b = BigInt(observed.pathInt) >> BigInt(3 * (observed.depth - commonDepth));
  if (a !== b) throw new EStampError("the two STAMPs are in different Gobbo Voxels");

  const parse = (p: string | number): number =>
    typeof p === "number" ? p : /^\s*[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?\s*$/.test(p) ? Number(p) : NaN;
  const forecast = parse(estamp.point);
  const actual = parse(observed.point);
  if (!Number.isFinite(forecast) || !Number.isFinite(actual)) {
    throw new EStampError("only finite numeric Points can be scored");
  }

  const error = actual - forecast;
  const sigmas = [estamp.pointError, observed.pointError].filter(
    (e): e is number => typeof e === "number"
  );
  const combinedSigma = sigmas.length ? Math.sqrt(sigmas.reduce((sum, e) => sum + e * e, 0)) : null;
  const z = combinedSigma ? error / combinedSigma : null;
  const withinError = combinedSigma === null ? null : Math.abs(error) <= combinedSigma;
  const leadTimeS = (validMs - createdMs(estamp)) / 1000;

  const unit = estamp.pointUnit || observed.pointUnit;
  const u = unit ? ` ${unit}` : "";
  const verdict =
    withinError === null ? "with no stated ±" : withinError ? "within its ±" : "outside its ±";
  const sentence =
    `${estamp.source}'s forecast of ${estamp.assignment}'s ${estamp.metric} ` +
    `was ${jsNumberString(forecast)}${u}; ${observed.source} observed ` +
    `${jsNumberString(actual)}${u}, an error of ${jsNumberString(error)}${u}, ` +
    `${verdict}, ${jsNumberString(leadTimeS)} s ahead.`;

  return {
    estampId: estamp.stampId,
    stampId: observed.stampId,
    error,
    absError: Math.abs(error),
    leadTimeS,
    combinedSigma,
    z,
    withinError,
    commonPathInt: a.toString(),
    commonDepth,
    sentence,
  };
}
