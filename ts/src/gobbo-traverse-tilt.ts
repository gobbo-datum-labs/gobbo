// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

/**
 * 2TD (Traverse, Tilt, Distance) on the global ECEF-aligned axes of the Gobbo Datum.
 * No G-Line or H-plane in the core definition—same formula for every voxel.
 * System A: Gobbo Azimuth / Gobbo Tilt — global, independent of the local
 * GHN frame.
 *
 * Voxel-to-voxel vectors run centre → centre (centre doctrine: the centre is
 * the seam point inside the parent where all eight children meet). The
 * inverse query (origin voxel + 2TD → target voxel) is computed in exact
 * integer picometres so the centre is never round-tripped through LLA/float.
 */

import {
  computePathIntFromEcefPm,
  getGobboCenterEcefPm,
  pathIntToPathOct,
} from "./gobbo.js";
import { ecefFloatToPm } from "./gobbo-exact.js";

/**
 * NATO mils (6400 per circle; not milliradians).
 * Gobbo Azimuth (traverse): 360° = 6400 mils. Gobbo Tilt: 180° = 6400 mils (90° = 3200 mils).
 */
export const TRAVERSE_MILS_PER_360 = 6400;
export const TILT_MILS_PER_180 = 6400;

export function degreesToMilsTraverse(deg: number): number {
  return (deg / 360) * TRAVERSE_MILS_PER_360;
}

export function milsToDegreesTraverse(mils: number): number {
  return (mils / TRAVERSE_MILS_PER_360) * 360;
}

export function degreesToMilsTilt(deg: number): number {
  return (deg / 180) * TILT_MILS_PER_180;
}

export function milsToDegreesTilt(mils: number): number {
  return (mils / TILT_MILS_PER_180) * 180;
}

/** @deprecated Misspelling kept for API compatibility; use {@link TRAVERSE_MILS_PER_360}. */
export const TRAVERSE_MILLS_PER_360 = TRAVERSE_MILS_PER_360;
/** @deprecated Misspelling kept for API compatibility; use {@link TILT_MILS_PER_180}. */
export const TILT_MILLS_PER_180 = TILT_MILS_PER_180;
/** @deprecated Misspelling kept for API compatibility; use {@link degreesToMilsTraverse}. */
export const degreesToMillsTraverse = degreesToMilsTraverse;
/** @deprecated Misspelling kept for API compatibility; use {@link milsToDegreesTraverse}. */
export const millsToDegreesTraverse = milsToDegreesTraverse;
/** @deprecated Misspelling kept for API compatibility; use {@link degreesToMilsTilt}. */
export const degreesToMillsTilt = degreesToMilsTilt;
/** @deprecated Misspelling kept for API compatibility; use {@link milsToDegreesTilt}. */
export const millsToDegreesTilt = milsToDegreesTilt;

/**
 * From origin (0,0,0), direction from traverse (angle in X–Y from -X, 0–360°) and tilt (angle from -Z to +Z, 0–180°).
 * Returns ECEF offset in meters. Axis: -x = traverse 0°; y positive = 90°; tilt 0° = -z, 90° = horizontal.
 */
export function traverseTiltDistanceToEcefOffset(
  traverseDeg: number,
  tiltDeg: number,
  distanceM: number
): { dx: number; dy: number; dz: number } {
  const traverseRad = (traverseDeg * Math.PI) / 180;
  const tiltRad = (tiltDeg * Math.PI) / 180;
  const horizontal = Math.sin(tiltRad);
  const ux = horizontal * -Math.cos(traverseRad);
  const uy = horizontal * Math.sin(traverseRad);
  const uz = -Math.cos(tiltRad);
  return {
    dx: ux * distanceM,
    dy: uy * distanceM,
    dz: uz * distanceM,
  };
}

/**
 * Given ECEF offset, return traverse (0–360°), tilt (0–180°), distance (m).
 * Traverse = angle in X–Y from -X; tilt = angle from -Z to +Z.
 */
export function ecefOffsetToTraverseTiltDistance(
  dx: number,
  dy: number,
  dz: number
): { traverseDeg: number; tiltDeg: number; distanceM: number } {
  const d = Math.sqrt(dx * dx + dy * dy + dz * dz);
  if (d < 1e-10) {
    return { traverseDeg: 0, tiltDeg: 0, distanceM: 0 };
  }
  const tiltRad = Math.acos(Math.max(-1, Math.min(1, -dz / d)));
  const tiltDeg = (tiltRad * 180) / Math.PI;
  const h = Math.sqrt(dx * dx + dy * dy);
  let traverseDeg = 0;
  if (h >= 1e-10) {
    traverseDeg = (Math.atan2(dy, -dx) * 180) / Math.PI;
    if (traverseDeg < 0) traverseDeg += 360;
  }
  return { traverseDeg, tiltDeg, distanceM: d };
}

/**
 * Target ECEF point (float meters) from an origin Gobbo Voxel centre and (traverse, tilt, distance).
 * Vector/display use only — do not re-encode the result to find a voxel; use
 * {@link targetVoxelFrom2TD}, which works in exact picometres.
 */
export function targetEcefFromOriginCenter(
  originCenterEcef: { x: number; y: number; z: number },
  traverseDeg: number,
  tiltDeg: number,
  distanceM: number
): { x: number; y: number; z: number } {
  const { dx, dy, dz } = traverseTiltDistanceToEcefOffset(traverseDeg, tiltDeg, distanceM);
  return {
    x: originCenterEcef.x + dx,
    y: originCenterEcef.y + dy,
    z: originCenterEcef.z + dz,
  };
}

/**
 * Target voxel from origin (pathInt, depth) and 2TD. Origin = the origin
 * voxel's centre (exact pm lattice point where all eight children meet);
 * target depth defaults to origin depth.
 *
 * Computed entirely in integer picometres: target_pm = centre_pm + round(Δ·10^12)
 * per axis, then the canonical encoder (`computePathIntFromEcefPm`). The
 * centre is never converted to LLA or float meters, so zero distance returns
 * the origin voxel identity exactly (the centre lies inside its own
 * half-open cell, half an edge from every face) and a same-depth vector
 * between two centres lands on the target centre, deep inside the target. Throws "Point outside the root Gobbo Voxel" if the target leaves
 * the root Gobbo Voxel.
 */
export function targetVoxelFrom2TD(
  originPathInt: bigint,
  originDepth: number,
  traverseDeg: number,
  tiltDeg: number,
  distanceM: number,
  targetDepth?: number
): { pathOct: string; pathInt: string; depth: number } {
  const origin = getGobboCenterEcefPm(originPathInt, originDepth);
  const { dx, dy, dz } = traverseTiltDistanceToEcefOffset(traverseDeg, tiltDeg, distanceM);
  const xPm = origin.xPm + ecefFloatToPm(dx);
  const yPm = origin.yPm + ecefFloatToPm(dy);
  const zPm = origin.zPm + ecefFloatToPm(dz);
  const depth = targetDepth ?? originDepth;
  const pathIntBig = computePathIntFromEcefPm(xPm, yPm, zPm, depth);
  return { pathOct: pathIntToPathOct(pathIntBig, depth), pathInt: pathIntBig.toString(), depth };
}
