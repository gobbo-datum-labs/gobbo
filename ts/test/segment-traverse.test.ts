// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

/**
 * Conformance: the ordered voxels a straight ECEF segment passes through.
 * Reads ../conformance/segment-traverse-golden.json.
 */

import { describe, expect, it } from "vitest";
import { traverseVoxelsBetweenEcef } from "../src/gobbo-voxel-traverse.js";
import { loadPack } from "./pack.js";

type GoldenCase = {
  id: string;
  depth: number;
  start: [number, number, number];
  end: [number, number, number];
  path_ints: string[];
};

const golden = loadPack("segment-traverse-golden.json") as { version: number; cases: GoldenCase[] };

describe("segment traverse (shared conformance pack)", () => {
  it.each(golden.cases)("matches $id", (c) => {
    const [sx, sy, sz] = c.start;
    const [ex, ey, ez] = c.end;
    const steps = traverseVoxelsBetweenEcef({ x: sx, y: sy, z: sz }, { x: ex, y: ey, z: ez }, c.depth);
    expect(steps.map((s) => s.pathInt)).toEqual(c.path_ints);
  });
});
