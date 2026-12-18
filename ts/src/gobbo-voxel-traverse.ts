// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

/**
 * Deterministic Gobbo voxel traversal along a segment in ECEF (WGS84 meters).
 *
 * At fixed depth, leaf voxels form a uniform axis-aligned grid in Gobbo coordinates
 * (same cell partition as the octree). This uses a 3D DDA (Amanatides–Woo style) in
 * Gobbo meter space so each step crosses one voxel face.
 *
 */

import {
  ROOT_METERS,
  ecefToGobbo,
  pathIntFromGridCell,
  pathIntToPathOct,
  pathOctToPathInt,
} from "./gobbo.js";
import { GOBBO_OFFSET_PM, axisIndexPm, ecefFloatToPm } from "./gobbo-exact.js";

export type EcefPoint = { x: number; y: number; z: number };

export type TraversalStep = {
  pathOct: string;
  pathInt: string;
  depth: number;
  /** Sub-interval of [0,1] along the segment in Gobbo-linear parameterization. */
  t0: number;
  t1: number;
};

export type TraverseVoxelsOptions = {
  /** Stop after this many voxels (default: unlimited, bounded by internal step limit). */
  maxVoxels?: number;
};

const EPS = 1e-9;
const INF = Number.POSITIVE_INFINITY;

/**
 * Seed cell of the start point, from the canonical pm-exact encoder
 * (`axisIndexPm(ecefFloatToPm(x) + offset, depth)`) so the first voxel of a
 * traversal is identical to the voxel `computeGobbo`/`computePathIntFromEcefPm`
 * would assign to the same ECEF point (no float `floor(g/h + EPS)` nudging
 * that could disagree with the encoder at a cell cut). axisIndexPm already
 * clamps to [0, 2^depth).
 */
function gridIndicesFromEcef(x: number, y: number, z: number, depth: number): {
  ix: number;
  iy: number;
  iz: number;
} {
  return {
    ix: Number(axisIndexPm(ecefFloatToPm(x) + GOBBO_OFFSET_PM, depth)),
    iy: Number(axisIndexPm(ecefFloatToPm(y) + GOBBO_OFFSET_PM, depth)),
    iz: Number(axisIndexPm(ecefFloatToPm(z) + GOBBO_OFFSET_PM, depth)),
  };
}

function stepToTraversal(
  ix: number,
  iy: number,
  iz: number,
  depth: number,
  t0: number,
  t1: number
): TraversalStep {
  const pathInt = pathIntFromGridCell(ix, iy, iz, depth);
  const pathOct = pathIntToPathOct(pathInt, depth);
  return {
    pathOct,
    pathInt: pathOctToPathInt(pathOct),
    depth,
    t0,
    t1,
  };
}

/**
 * Ordered voxels intersecting the closed segment from `start` to `end` in ECEF.
 * Parameter t in [0,1]: P(t) = g0 + t * (g1 - g0) in Gobbo meters (g0/g1 from ECEF).
 */
export function traverseVoxelsBetweenEcef(
  start: EcefPoint,
  end: EcefPoint,
  depth: number,
  options?: TraverseVoxelsOptions
): TraversalStep[] {
  if (depth < 1 || depth > 60) {
    throw new Error("depth must be 1–60");
  }

  const maxVoxels = options?.maxVoxels;

  const g0 = ecefToGobbo(start.x, start.y, start.z);
  const g1 = ecefToGobbo(end.x, end.y, end.z);

  const Dx = g1.gx - g0.gx;
  const Dy = g1.gy - g0.gy;
  const Dz = g1.gz - g0.gz;

  const n = 2 ** depth;
  const h = ROOT_METERS / n;

  if (maxVoxels === 0) {
    return [];
  }

  if (Math.abs(Dx) < EPS && Math.abs(Dy) < EPS && Math.abs(Dz) < EPS) {
    const { ix, iy, iz } = gridIndicesFromEcef(start.x, start.y, start.z, depth);
    return [stepToTraversal(ix, iy, iz, depth, 0, 1)];
  }

  let { ix, iy, iz } = gridIndicesFromEcef(start.x, start.y, start.z, depth);

  const stepX = Dx > EPS ? 1 : Dx < -EPS ? -1 : 0;
  const stepY = Dy > EPS ? 1 : Dy < -EPS ? -1 : 0;
  const stepZ = Dz > EPS ? 1 : Dz < -EPS ? -1 : 0;

  let tMaxX: number;
  let tMaxY: number;
  let tMaxZ: number;
  const tDeltaX = Math.abs(Dx) > EPS ? h / Math.abs(Dx) : INF;
  const tDeltaY = Math.abs(Dy) > EPS ? h / Math.abs(Dy) : INF;
  const tDeltaZ = Math.abs(Dz) > EPS ? h / Math.abs(Dz) : INF;

  if (stepX > 0) {
    tMaxX = ((ix + 1) * h - g0.gx) / Dx;
  } else if (stepX < 0) {
    tMaxX = (ix * h - g0.gx) / Dx;
  } else {
    tMaxX = INF;
  }

  if (stepY > 0) {
    tMaxY = ((iy + 1) * h - g0.gy) / Dy;
  } else if (stepY < 0) {
    tMaxY = (iy * h - g0.gy) / Dy;
  } else {
    tMaxY = INF;
  }

  if (stepZ > 0) {
    tMaxZ = ((iz + 1) * h - g0.gz) / Dz;
  } else if (stepZ < 0) {
    tMaxZ = (iz * h - g0.gz) / Dz;
  } else {
    tMaxZ = INF;
  }

  const out: TraversalStep[] = [];
  let t = 0;
  const tStop = 1;
  const maxSteps = n * 4 + 32;

  for (let iter = 0; iter < maxSteps; iter++) {
    if (ix < 0 || iy < 0 || iz < 0 || ix >= n || iy >= n || iz >= n) {
      break;
    }

    const tNext = Math.min(tMaxX, tMaxY, tMaxZ, tStop);
    const t1 = Math.min(tNext, tStop);
    if (t1 > t + EPS) {
      if (maxVoxels != null && out.length >= maxVoxels) {
        break;
      }
      out.push(stepToTraversal(ix, iy, iz, depth, t, t1));
      if (maxVoxels != null && out.length >= maxVoxels) {
        break;
      }
    }

    if (tNext >= tStop - EPS) {
      break;
    }

    t = tNext;

    // Advance every axis tied at tNext (grid corners / edges) so no voxel is skipped.
    const eqT = (a: number, b: number) => Math.abs(a - b) <= EPS * (1 + Math.abs(b));
    if (eqT(tMaxX, tNext) && stepX !== 0) {
      ix += stepX;
      tMaxX += tDeltaX;
    }
    if (eqT(tMaxY, tNext) && stepY !== 0) {
      iy += stepY;
      tMaxY += tDeltaY;
    }
    if (eqT(tMaxZ, tNext) && stepZ !== 0) {
      iz += stepZ;
      tMaxZ += tDeltaZ;
    }
  }

  return out;
}
