// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

/**
 * Conformance: the exactitude line (spec/STAMP_LINE_3.md).
 * Reads ../conformance/stamp-line-3-vectors.json.
 */

import { createHash } from "node:crypto";
import { describe, expect, it } from "vitest";
import {
  FACT_LINE_1,
  STAMP_LINE_3,
  Line3Error,
  canonicalString3,
  factCanonicalString,
  factId,
  formatAddress,
  parseAddress,
  stampId3,
  stampVector3,
  timeMsFromText,
  voxelContains,
  voxelForError,
  type Stamp3,
} from "../src/line3.js";
import { loadPack } from "./pack.js";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const pack: any = loadPack("stamp-line-3-vectors.json");

function f(h: string | null): number | null {
  return h === null ? null : Buffer.from(h, "hex").readDoubleBE(0);
}

describe("exactitude line (shared conformance pack)", () => {
  it("has the version lines", () => {
    expect(STAMP_LINE_3).toBe(pack.versionLine);
    expect(FACT_LINE_1).toBe(pack.factLine);
  });

  it(`containment: ${pack.containment.length} cases`, () => {
    for (const c of pack.containment) {
      const run = () => voxelForError(f(c.lat) as number, f(c.lon) as number, f(c.alt) as number, f(c.error));
      if (c.refused) {
        expect(run, JSON.stringify(c)).toThrow(Line3Error);
      } else {
        const got = run();
        expect([got.pathInt.toString(), got.depth], JSON.stringify(c)).toEqual([c.pathInt, c.depth]);
      }
    }
  });

  it(`time: ${pack.time.length} cases`, () => {
    for (const c of pack.time) {
      if (c.refused) expect(() => timeMsFromText(c.text), JSON.stringify(c)).toThrow(Line3Error);
      else expect(String(timeMsFromText(c.text)), JSON.stringify(c)).toBe(c.ms);
    }
  });

  it(`stamps: ${pack.stamps.length} cases`, () => {
    for (const c of pack.stamps) {
      const i = c.input;
      const s: Stamp3 = {
        pathInt: BigInt(i.pathInt),
        depth: i.depth,
        temporalMs: BigInt(i.temporalMs),
        assignment: i.assignment,
        metric: i.metric,
        point: i.point,
        source: i.source,
        createdAtMs: BigInt(i.createdAtMs),
        factKind: i.factKind,
        positionError: f(i.positionError),
        pointValue: i.pointValue,
        lat: f(i.lat),
        lon: f(i.lon),
        alt: f(i.alt),
        latText: i.latText,
        lonText: i.lonText,
        altText: i.altText,
        pointError: f(i.pointError),
      };
      if (c.refused) {
        expect(() => stampId3(s), JSON.stringify(c)).toThrow(Line3Error);
      } else {
        expect(canonicalString3(s)).toBe(c.canonical);
        expect(stampId3(s)).toBe(c.stampId);
        expect(factCanonicalString(s)).toBe(c.factCanonical);
        expect(factId(s)).toBe(c.factId);
        const bytes = Buffer.alloc(512 * 8);
        stampVector3(s).forEach((v, k) => bytes.writeDoubleBE(v, k * 8));
        expect(createHash("sha256").update(bytes).digest("hex")).toBe(c.vectorSha256);
        // Whole-millisecond numbers give the same answer as bigint.
        expect(stampId3({ ...s, temporalMs: Number(s.temporalMs), createdAtMs: Number(s.createdAtMs) })).toBe(c.stampId);
      }
    }
  });

  it("written addresses and containment between addresses", () => {
    for (const c of pack.addresses.valid) {
      expect(formatAddress(BigInt(c.pathInt), c.depth)).toBe(c.text);
      const back = parseAddress(c.text);
      expect([back.pathInt.toString(), back.depth]).toEqual([c.pathInt, c.depth]);
    }
    for (const t of pack.addresses.invalid) expect(() => parseAddress(t), JSON.stringify(t)).toThrow(Line3Error);
    for (const c of pack.contains) {
      expect(voxelContains(BigInt(c.pathA), c.depthA, BigInt(c.pathB), c.depthB)).toBe(c.contains);
    }
  });
});
