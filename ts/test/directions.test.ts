// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

/**
 * Conformance: directions by whole numbers (spec/DIRECTIONS.md).
 * Reads ../conformance/direction-vectors.json.
 */

import { describe, expect, it } from "vitest";
import {
  DIRECTION_DEGREE,
  DIRECTION_ONE,
  DirectionError,
  MAX_LENGTH_PM,
  MAX_POINT_PM,
  azimuthTilt,
  directionFrame,
  ellipsoidK,
  fromAzimuthTilt,
  fromHeadingPitch,
  fromNed,
  gobboToHeading,
  headingPitch,
  headingToGobbo,
  pointOfPosition,
  pointOfVoxel,
  toNed,
} from "../src/index.js";
import { loadPack } from "./pack.js";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Case = any;
const pack = loadPack("direction-vectors.json") as Record<string, Case>;

const ints = (v: string[]): [bigint, bigint, bigint] => [BigInt(v[0]), BigInt(v[1]), BigInt(v[2])];
const texts = (v: readonly bigint[]): string[] => v.map((c) => c.toString());

function num(h: string | null): number | null {
  if (h === null) return null;
  const view = new DataView(new ArrayBuffer(8));
  view.setBigUint64(0, BigInt("0x" + h));
  return view.getFloat64(0);
}

/** Every case of a section: the stated answer, or a refusal with nothing in its place. */
function check(cases: Case[], run: (c: Case) => Record<string, unknown>): void {
  expect(cases.length).toBeGreaterThan(0);
  for (const c of cases) {
    if (c.refused) {
      expect(() => run(c), JSON.stringify(c)).toThrow(DirectionError);
    } else {
      const got = run(c);
      for (const key of Object.keys(got)) expect(got[key], JSON.stringify(c)).toEqual(c[key]);
    }
  }
}

describe("directions by whole numbers", () => {
  it("has the units of the pack", () => {
    expect(DIRECTION_ONE.toString()).toBe(pack.one);
    expect(DIRECTION_DEGREE.toString()).toBe(pack.degree);
    expect(MAX_POINT_PM.toString()).toBe(pack.maxPointPm);
    expect(MAX_LENGTH_PM.toString()).toBe(pack.maxLengthPm);
  });

  it("gives the point of a Gobbo Voxel and of a position", () => {
    check(pack.voxelPoints, (c) => ({ point: texts(pointOfVoxel(BigInt(c.pathInt), c.depth)) }));
    check(pack.positionPoints, (c) => ({
      point: texts(pointOfPosition(num(c.lat) as number, num(c.lon) as number, num(c.alt))),
    }));
  });

  it("finds K", () => {
    check(pack.k, (c) => ({ k: ellipsoidK(...ints(c.point)).toString() }));
  });

  it("gives both frames", () => {
    check(pack.frames, (c) => {
      const f = directionFrame(...ints(c.point), c.kind);
      return { north: texts(f.north), east: texts(f.east), down: texts(f.down) };
    });
  });

  it("turns a displacement to North, East, Down and back", () => {
    check(pack.toNed, (c) => ({ ned: texts(toNed(...ints(c.point), ...ints(c.delta), c.kind)) }));
    check(pack.fromNed, (c) => ({ delta: texts(fromNed(...ints(c.point), ...ints(c.ned), c.kind)) }));
  });

  it("gives Gobbo Azimuth and Tilt, heading and pitch, both ways", () => {
    check(pack.azimuthTilt, (c) => {
      const r = texts(azimuthTilt(...ints(c.delta)));
      return { azimuth: r[0], tilt: r[1], distance: r[2] };
    });
    check(pack.fromAzimuthTilt, (c) => ({
      delta: texts(fromAzimuthTilt(BigInt(c.azimuth), BigInt(c.tilt), BigInt(c.distance))),
    }));
    check(pack.headingPitch, (c) => {
      const r = texts(headingPitch(...ints(c.ned)));
      return { heading: r[0], pitch: r[1], distance: r[2] };
    });
    check(pack.fromHeadingPitch, (c) => ({
      ned: texts(fromHeadingPitch(BigInt(c.heading), BigInt(c.pitch), BigInt(c.distance))),
    }));
  });

  it("turns a heading to Gobbo Azimuth and Tilt and back", () => {
    check(pack.headingToGobbo, (c) => {
      const r = texts(headingToGobbo(...ints(c.point), BigInt(c.heading), BigInt(c.pitch), c.kind));
      return { azimuth: r[0], tilt: r[1] };
    });
    check(pack.gobboToHeading, (c) => {
      const r = texts(gobboToHeading(...ints(c.point), BigInt(c.azimuth), BigInt(c.tilt), c.kind));
      return { heading: r[0], pitch: r[1] };
    });
  });

  it("takes only whole numbers", () => {
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const bad = 1 as any;
    expect(() => directionFrame(bad, 2n, 3n, "gobbo")).toThrow(DirectionError);
    expect(() => azimuthTilt(1n, bad, 3n)).toThrow(DirectionError);
    expect(() => fromHeadingPitch(bad, 0n, 1n)).toThrow(DirectionError);
    expect(() => fromAzimuthTilt(0n, 0n, bad)).toThrow(DirectionError);
  });
});
