// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

/**
 * Conformance: the Gobbo 9D Voxel Datum golden vectors
 * (identity epoch v2, spec/GOBBO_DATUM_V2_EXACT_TRANSFORM.md).
 * Reads ../conformance/gobbo-golden-vectors.json, the same file every
 * language implementation is tested against. Never regenerates it.
 */

import { describe, expect, it } from "vitest";
import {
  computeGobbo,
  computeGobboHigh,
  computePathIntFromEcefPm,
  computePathOct,
  decodeGobboCode,
  ecefToGobbo,
  getGobboCenterEcefPm,
  getMinGAndCellSizePm,
  gobboGhnBasisFromEcef,
  llaToEcef,
} from "../src/gobbo.js";
import { float64ToFx, llaToEcefFxTrace, llaToEcefPm } from "../src/gobbo-exact.js";
import { ecefOffsetToTraverseTiltDistance } from "../src/gobbo-traverse-tilt.js";
import {
  computeStampIdFromStamp,
  toCanonicalString,
  type CanonicalStampInput,
} from "../src/stamp-canonical.js";
import { loadPack } from "./pack.js";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const fixture: any = loadPack("gobbo-golden-vectors.json");

/** Fixed decimals; a value that rounds to zero is written without a minus sign. */
const f = (v: number, dp: number) => v.toFixed(dp).replace(/^-(0\.0*)$/, "$1");

describe("gobbo golden vectors (shared conformance pack)", () => {
  it("is the gobbo:v1 datum at identity epoch 2", () => {
    expect(fixture.datumId).toBe("gobbo:v1");
    expect(fixture.identityEpoch).toBe(2);
    expect(fixture.points.length).toBeGreaterThanOrEqual(6);
  });

  for (const p of fixture.points) {
    describe(p.name, () => {
      const ecef = llaToEcef(p.lat, p.lon, p.alt);

      it("LLA -> ECEF -> Gobbo meters", () => {
        expect(f(ecef.x, 6)).toBe(p.ecef.x);
        expect(f(ecef.y, 6)).toBe(p.ecef.y);
        expect(f(ecef.z, 6)).toBe(p.ecef.z);
        const g = ecefToGobbo(ecef.x, ecef.y, ecef.z);
        expect(f(g.gx, 6)).toBe(p.gobbo.gx);
        expect(f(g.gy, 6)).toBe(p.gobbo.gy);
        expect(f(g.gz, 6)).toBe(p.gobbo.gz);
      });

      it("exact LLA -> ECEF integer picometers (identity epoch v2, bit-exact)", () => {
        const pm = llaToEcefPm(p.lat, p.lon, p.alt);
        expect(pm.xPm.toString()).toBe(p.ecefPm.x);
        expect(pm.yPm.toString()).toBe(p.ecefPm.y);
        expect(pm.zPm.toString()).toBe(p.ecefPm.z);
      });

      if ("fxTrace" in p && p.fxTrace) {
        it("fixed-point intermediate trace (port verification, bit-exact)", () => {
          const trace = p.fxTrace as Record<string, string>;
          expect(float64ToFx(p.lat).toString()).toBe(trace.latFx);
          expect(float64ToFx(p.lon).toString()).toBe(trace.lonFx);
          expect(float64ToFx(p.alt).toString()).toBe(trace.altFx);
          const t = llaToEcefFxTrace(float64ToFx(p.lat), float64ToFx(p.lon), float64ToFx(p.alt));
          for (const key of [
            "phiFx",
            "lambdaFx",
            "sinPhiFx",
            "cosPhiFx",
            "sinLambdaFx",
            "cosLambdaFx",
            "wFx",
            "nFx",
            "nReducedFx",
            "xFx",
            "yFx",
            "zFx",
          ] as const) {
            expect(t[key].toString(), key).toBe(trace[key]);
          }
        });
      }

      it("pathInt + pathOct encode at depths 22/30/40/50/60 (exact, LLA input)", () => {
        for (const v of p.voxels) {
          const r = computeGobbo(p.lat, p.lon, p.alt, v.depth);
          expect(r.depth).toBe(v.depth);
          expect(r.pathInt.toString()).toBe(v.pathInt);
          expect(computePathOct(p.lat, p.lon, p.alt, v.depth)).toBe(v.pathOct);
        }
      });

      it("pathInt encode from exact ECEF-pm input agrees (exact)", () => {
        for (const v of p.voxels) {
          const fromPm = computePathIntFromEcefPm(
            BigInt(p.ecefPm.x),
            BigInt(p.ecefPm.y),
            BigInt(p.ecefPm.z),
            v.depth
          );
          expect(fromPm.toString()).toBe(v.pathInt);
        }
      });

      it("pm-exact bounds and centre-doctrine center (seam point where all eight children meet, exact)", () => {
        for (const v of p.voxels) {
          const pathInt = BigInt(v.pathInt);
          const b = getMinGAndCellSizePm(pathInt, v.depth);
          expect(b.minGxPm.toString()).toBe(v.minGPm.x);
          expect(b.minGyPm.toString()).toBe(v.minGPm.y);
          expect(b.minGzPm.toString()).toBe(v.minGPm.z);
          expect(b.maxGxPm.toString()).toBe(v.maxGPm.x);
          expect(b.maxGyPm.toString()).toBe(v.maxGPm.y);
          expect(b.maxGzPm.toString()).toBe(v.maxGPm.z);
          const c = getGobboCenterEcefPm(pathInt, v.depth);
          expect(c.xPm.toString()).toBe(v.centerEcefPm.x);
          expect(c.yPm.toString()).toBe(v.centerEcefPm.y);
          expect(c.zPm.toString()).toBe(v.centerEcefPm.z);
        }
      });

      it("decode bounds (X axis) at depths 22 and 60, mm precision", () => {
        for (const b of p.boundsX) {
          const r = computeGobbo(p.lat, p.lon, p.alt, b.depth);
          const bounds = decodeGobboCode(r.pathInt, b.depth);
          expect(f(bounds.minGx, 3)).toBe(b.minGx);
          expect(f(bounds.maxGx, 3)).toBe(b.maxGx);
        }
      });

      it("GHN basis to 12 decimal places", () => {
        const basis = gobboGhnBasisFromEcef(ecef.x, ecef.y, ecef.z);
        for (const axis of ["north", "east", "down"] as const) {
          expect(f(basis[axis].x, 12)).toBe(p.ghn[axis].x);
          expect(f(basis[axis].y, 12)).toBe(p.ghn[axis].y);
          expect(f(basis[axis].z, 12)).toBe(p.ghn[axis].z);
        }
      });

      it("Sphere-in-Voxel depth selection (1.15 margin) for 0.5/5/100 m", () => {
        for (const c of p.sphereInVoxel) {
          const r = computeGobboHigh(p.lat, p.lon, p.alt, c.radiusM);
          expect(r.depth).toBe(c.depth);
        }
      });
    });
  }

  it("2TD (Gobbo Azimuth, Gobbo Tilt, distance) for ECEF displacement pairs", () => {
    for (const t of fixture.twoTd) {
      const r = ecefOffsetToTraverseTiltDistance(t.dx, t.dy, t.dz);
      expect(f(r.traverseDeg, 9)).toBe(t.traverseDeg);
      expect(f(r.tiltDeg, 9)).toBe(t.tiltDeg);
      expect(f(r.distanceM, 6)).toBe(t.distanceM);
    }
  });

  it("STAMP canonical bytes + stamp_id (SHA-256) parity", () => {
    for (const c of fixture.stampHash) {
      const input: CanonicalStampInput = {
        pathOct: c.pathOct,
        pathInt: c.pathInt,
        depth: c.depth,
        temporal: c.temporal,
        assignment: c.assignment,
        metric: c.metric,
        point: c.point,
        pointValue: c.pointValue,
        lat: c.lat,
        lon: c.lon,
        alt: c.alt,
        source: c.source,
        createdAt: c.createdAt,
      };
      expect(toCanonicalString(input)).toBe(c.canonical);
      expect(computeStampIdFromStamp(input)).toBe(c.stampId);
    }
  });
});
