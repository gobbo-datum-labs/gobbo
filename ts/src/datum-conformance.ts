// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

/**
 * Runtime check: live frozen constants still match gobbo:v1 datum_params_hash.
 *
 * TWO independent tripwires live here:
 *   1. `gobbo:v1` frame-constant fingerprint (ellipsoid, root/center metres,
 *      max depth, MILLIMETER_FACTOR, containment factor) → `DATUM_PARAMS_HASH`.
 *      This is the value persisted on every stamp's `datum_params_hash`.
 *   2. `gobbo v2` identity-ARITHMETIC fingerprint (below). The v1 fingerprint
 *      hashes CONSTANTS only, so a regression that reverted the encoder from
 *      the v2 picometer pipeline (10^21 pm root) back to v1 millimetre
 *      arithmetic (10^12 mm root) would produce DIFFERENT `pathInt` values but
 *      an IDENTICAL `datum_params_hash` — invisible to tripwire #1. Tripwire #2
 *      hashes the OUTPUT of the exact encode formula at fixed inputs, so any
 *      such arithmetic drift throws at load. It does NOT change the persisted
 *      hash, so no stored-row migration is required.
 */

import { createHash } from "crypto";
import { CENTER_METERS, ROOT_METERS } from "./gobbo.js";
import { DATUM_PARAMS_HASH } from "./stamp-canonical.js";
import {
  ROOT_PICOMETERS,
  GOBBO_OFFSET_PM,
  MAX_DEPTH_PM,
  CONTAINMENT_MARGIN_NUM,
  CONTAINMENT_MARGIN_DEN,
  axisIndexPm,
  minPm,
  marginRadiusPm,
  chooseDepthForPrecisionPm,
  type GobboPm,
} from "./gobbo-exact.js";

/** Pipe-delimited fingerprint of the frozen gobbo:v1 constants. */
function gobboV1DatumParamsFingerprint(): string {
  return [
    "6378137.0",
    "6356752.314245",
    ROOT_METERS.toFixed(1),
    CENTER_METERS.toFixed(1),
    "60",
    "1000",
    "0.15",
  ].join("|");
}

const computed = createHash("sha256").update(gobboV1DatumParamsFingerprint(), "utf8").digest("hex");

if (computed !== DATUM_PARAMS_HASH) {
  throw new Error(
    `gobbo:v1 frozen-constant drift: expected datum_params_hash ${DATUM_PARAMS_HASH}, computed ${computed}. ` +
      `Fingerprint was: ${gobboV1DatumParamsFingerprint()}`
  );
}

export function assertGobbov1DatumParamsConformant(): void {
  /* module load already threw if misaligned; exported for explicit tests */
}

// ---------------------------------------------------------------------------
// Tripwire #2 — v2 picometer identity-arithmetic fingerprint
// ---------------------------------------------------------------------------

/**
 * Deterministic fingerprint of the EXACT encode arithmetic. Unlike the v1
 * frame-constant fingerprint, this hashes the OUTPUT of the frozen picometer
 * formulas at fixed integer inputs, so it changes if the identity arithmetic
 * itself regresses (e.g. mm root 10^12 instead of pm root 10^21, a broken
 * `axisIndexPm`, or a changed Sphere-in-Voxel margin). No float64 inputs → the
 * fingerprint is portable and reproducible across platforms.
 */
export function gobboV2IdentityArithmeticFingerprint(): string {
  const parts: string[] = [
    "gobbo:v2-arith",
    ROOT_PICOMETERS.toString(),
    GOBBO_OFFSET_PM.toString(),
    String(MAX_DEPTH_PM),
    `${CONTAINMENT_MARGIN_NUM}/${CONTAINMENT_MARGIN_DEN}`,
  ];

  // Encode formula at fixed pm coordinates and depths (THE identity math).
  const samplePm: bigint[] = [
    1n,
    ROOT_PICOMETERS / 3n,
    (ROOT_PICOMETERS * 2n) / 3n,
    ROOT_PICOMETERS - 1n,
    98_765_432_109_876_543_210n % ROOT_PICOMETERS,
  ];
  const depths = [1, 8, 12, 22, 40, 60];
  for (const p of samplePm) {
    for (const d of depths) {
      const ix = axisIndexPm(p, d);
      parts.push(`${d}:${ix}:${minPm(ix, d)}`);
    }
  }

  // Sphere-in-Voxel margin + depth selection (exact-integer form).
  for (const prec of [0.001, 0.15, 1, 5, 238]) {
    parts.push(`m${marginRadiusPm(prec)}`);
  }
  // Deliberately non-boundary pm coordinates so depth selection returns a deep,
  // varied value (a face-aligned point trivially collapses to depth 0).
  const g: GobboPm = {
    gxPm: 314_159_265_358_979_323_846n % ROOT_PICOMETERS,
    gyPm: 271_828_182_845_904_523_536n % ROOT_PICOMETERS,
    gzPm: 161_803_398_874_989_484_820n % ROOT_PICOMETERS,
  };
  for (const prec of [0.001, 0.15, 1, 5, 238]) {
    parts.push(`d${chooseDepthForPrecisionPm(g, prec)}`);
  }

  return parts.join("|");
}

export function computeGobboV2ArithmeticHash(): string {
  return createHash("sha256")
    .update(gobboV2IdentityArithmeticFingerprint(), "utf8")
    .digest("hex");
}

/**
 * Frozen expected hash of the v2 identity arithmetic. Pinned by
 * `gobbo-v2-arithmetic-conformance.test.ts`. Changing the encode arithmetic is
 * an identity-epoch change and requires updating this constant deliberately
 * (and, for real rows, a migration plan) — never a silent edit.
 */
export const GOBBO_V2_ARITHMETIC_HASH =
  "fe89340cf946af49f198c79e3c6480adf5545fd9617cb8ea10e95cbc579c2de5";

const computedV2 = computeGobboV2ArithmeticHash();
if (GOBBO_V2_ARITHMETIC_HASH && computedV2 !== GOBBO_V2_ARITHMETIC_HASH) {
  throw new Error(
    `gobbo identity-arithmetic (v2 picometer) drift: expected ${GOBBO_V2_ARITHMETIC_HASH}, computed ${computedV2}. ` +
      `This catches a v1(mm 10^12)↔v2(pm 10^21) encoder regression that datum_params_hash cannot. ` +
      `Fingerprint was: ${gobboV2IdentityArithmeticFingerprint()}`
  );
}
