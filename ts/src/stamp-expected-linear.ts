// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

import { getGobboCenterEcef } from "./gobbo.js";

/** Gobbo Voxel centre in ECEF meters — the seam point where all eight children meet (foundation doc §6). */
export function centerEcefFromVoxel(pathInt: bigint, depth: number): { x: number; y: number; z: number } {
  return getGobboCenterEcef(pathInt, depth);
}

export function euclideanMeters(
  a: { x: number; y: number; z: number },
  b: { x: number; y: number; z: number }
): number {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const dz = b.z - a.z;
  return Math.sqrt(dx * dx + dy * dy + dz * dz);
}

export type LinearExpectedStampInput = {
  anchorA: {
    pathInt: bigint;
    depth: number;
    point: number;
  };
  anchorB: {
    pathInt: bigint;
    depth: number;
    point: number;
  };
  /** Position where a new measurement applies (same metric as anchors). */
  sample: {
    pathInt: bigint;
    depth: number;
  };
};

export type LinearExpectedStampResult = {
  pointExpected: number;
  /** Interpolation parameter along segment AB (0 = A, 1 = B), clamped to [0, 1]. */
  t: number;
  distanceAbM: number;
  /** Closest-point interpolation; if sample not colinear, still uses segment projection. */
  model: "linear_segment_ecef";
};

/**
 * Expected `point` along the segment between anchor voxels in ECEF space (linear in position).
 * Matches the intuitive case: same metric, two reference STAMPs, sample halfway in space → halfway in value.
 */
export function computeLinearExpectedPoint(input: LinearExpectedStampInput): LinearExpectedStampResult {
  const pa = centerEcefFromVoxel(input.anchorA.pathInt, input.anchorA.depth);
  const pb = centerEcefFromVoxel(input.anchorB.pathInt, input.anchorB.depth);
  const px = centerEcefFromVoxel(input.sample.pathInt, input.sample.depth);

  const abx = pb.x - pa.x;
  const aby = pb.y - pa.y;
  const abz = pb.z - pa.z;
  const ab2 = abx * abx + aby * aby + abz * abz;
  const dAb = Math.sqrt(ab2);

  if (dAb < 1e-9) {
    return {
      pointExpected: (input.anchorA.point + input.anchorB.point) / 2,
      t: 0.5,
      distanceAbM: dAb,
      model: "linear_segment_ecef",
    };
  }

  const axx = px.x - pa.x;
  const axy = px.y - pa.y;
  const axz = px.z - pa.z;
  const tRaw = (axx * abx + axy * aby + axz * abz) / ab2;
  const t = Math.min(1, Math.max(0, tRaw));

  const pointExpected = input.anchorA.point + t * (input.anchorB.point - input.anchorA.point);

  return {
    pointExpected,
    t,
    distanceAbM: dAb,
    model: "linear_segment_ecef",
  };
}
