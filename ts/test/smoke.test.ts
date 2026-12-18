// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

import { describe, expect, it } from "vitest";
import {
  computeGobbo,
  pathOctToPathInt,
  pathIntToPathOct,
  decodeGobboCode,
  llaToEcef,
  ecefToGobbo,
  gobboToEcef,
  CENTER_METERS,
  ROOT_METERS,
} from "../src/gobbo.js";
import {
  computeStampIdFromStamp,
  toCanonicalString,
  DATUM_PARAMS_HASH,
} from "../src/stamp-canonical.js";
import { assertGobbov1DatumParamsConformant } from "../src/datum-conformance.js";

describe("gobbo:v1 datum smoke", () => {
  it("frozen DATUM_PARAMS_HASH is the canonical 64-char hex", () => {
    expect(DATUM_PARAMS_HASH).toMatch(/^[0-9a-f]{64}$/);
    expect(() => assertGobbov1DatumParamsConformant()).not.toThrow();
  });

  it("CENTER_METERS and ROOT_METERS are the gobbo:v1 frozen constants", () => {
    expect(CENTER_METERS).toBe(500_000_000);
    expect(ROOT_METERS).toBe(1_000_000_000);
  });

  it("llaToEcef -> ecefToGobbo -> gobboToEcef is reversible (within float epsilon)", () => {
    const lat = 35.999691;
    const lon = -95.892994;
    const alt = 0;
    const e = llaToEcef(lat, lon, alt);
    const g = ecefToGobbo(e.x, e.y, e.z);
    const eBack = gobboToEcef(g.gx, g.gy, g.gz);
    expect(Math.abs(eBack.x - e.x)).toBeLessThan(1e-6);
    expect(Math.abs(eBack.y - e.y)).toBeLessThan(1e-6);
    expect(Math.abs(eBack.z - e.z)).toBeLessThan(1e-6);
  });

  it("computeGobbo produces a deterministic pathInt/cellSize at depth 25", () => {
    const r = computeGobbo(35.999691, -95.892994, 0, 25);
    expect(r.depth).toBe(25);
    expect(typeof r.pathInt).toBe("bigint");
    expect(r.cellSizeMeters).toBeGreaterThan(0);
    expect(r.cellSizeMeters).toBeLessThan(ROOT_METERS);

    const pathOct = pathIntToPathOct(r.pathInt, r.depth);
    expect(pathOct).toMatch(/^[0-7]{25}$/);
    expect(pathOctToPathInt(pathOct)).toBe(r.pathInt.toString());
  });

  it("decodeGobboCode returns axis-aligned Gobbo bounds inside the root Gobbo Voxel", () => {
    const r = computeGobbo(35.999691, -95.892994, 0, 25);
    const dec = decodeGobboCode(r.pathInt, r.depth);
    expect(dec.minGx).toBeLessThan(dec.maxGx);
    expect(dec.minGy).toBeLessThan(dec.maxGy);
    expect(dec.minGz).toBeLessThan(dec.maxGz);
    expect(dec.minGx).toBeGreaterThanOrEqual(0);
    expect(dec.maxGx).toBeLessThanOrEqual(ROOT_METERS);
  });

  it("computeStampIdFromStamp is deterministic SHA-256 hex with canonical datum id", () => {
    const row = {
      pathOct: "0123456701234567012345670",
      pathInt: "1234567890",
      depth: 25,
      temporal: "2026-05-15T00:00:00Z",
      assignment: "test-source",
      metric: "presence",
      point: "1",
      pointValue: null,
      lat: 35.999691,
      lon: -95.892994,
      alt: 0,
      source: "smoke-test",
      createdAt: 1_700_000_000,
    };
    const id = computeStampIdFromStamp(row);
    expect(id).toMatch(/^[0-9a-f]{64}$/);
    expect(computeStampIdFromStamp(row)).toBe(id);
    expect(toCanonicalString(row)).toContain(`datumId:gobbo:v1`);
  });
});
