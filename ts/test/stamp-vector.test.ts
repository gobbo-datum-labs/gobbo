// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

/**
 * Conformance: the STAMP vector (spec/STAMP_VECTOR.md).
 * Reads ../conformance/stamp-vector-vectors.json.
 */

import { describe, expect, it } from "vitest";
import { buildStampVector, STAMP_VECTOR_LENGTH, STAMP_VECTOR_VERSION, StampVectorError } from "../src/stamp-vector.js";
import { createStamp } from "../src/collection.js";
import { loadPack } from "./pack.js";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const pack: any = loadPack("stamp-vector-vectors.json");

function bits(v: number[]): string {
  return Buffer.from(new Float64Array(v).buffer).toString("hex");
}

describe("STAMP vector (shared conformance pack)", () => {
  it("has the frozen version and length", () => {
    expect(STAMP_VECTOR_VERSION).toBe(pack.version);
    expect(STAMP_VECTOR_LENGTH).toBe(pack.length);
    expect(pack.cases.length).toBeGreaterThanOrEqual(40);
  });

  for (const c of pack.cases) {
    it(`case ${c.name}`, () => {
      const got = buildStampVector(c.input);
      expect(got.length).toBe(STAMP_VECTOR_LENGTH);
      expect(bits(got)).toBe(bits(c.vector));
    });
  }

  for (const c of pack.nfcPairs) {
    it(`pair ${c.name}`, () => {
      expect(bits(buildStampVector(c.inputNfc))).toBe(bits(c.vector));
      expect(bits(buildStampVector(c.inputNfd))).toBe(bits(c.vector));
    });
  }

  it("a minted STAMP gives the same vector every time", () => {
    const mint = () =>
      createStamp({
        latStr: "29.98", lonStr: "-95.34", alt: 30, temporal: "1752444000000",
        assignment: "callsign:GDL1", metric: "ground_speed", point: 452, pointUnit: "kt",
        pointError: 3, source: "adsb.lol", createdAt: 1752444000123,
      });
    const a = buildStampVector(mint());
    expect(bits(a)).toBe(bits(buildStampVector(mint())));
    expect(a.slice(10, 14)).toEqual([1, 452, 1, 3]);
  });

  for (const c of pack.rejected) {
    it(`rejected ${c.name}`, () => {
      expect(() => buildStampVector(c.input)).toThrow(StampVectorError);
    });
  }
});
