// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

/**
 * Conformance: the size line (spec/STAMP_LINE_4.md).
 * Reads ../conformance/stamp-line-4-vectors.json.
 */

import { createHash } from "node:crypto";
import { describe, expect, it } from "vitest";
import {
  FACT_LINE_2,
  Line4Error,
  STAMP_LINE_4,
  VECTOR_LINE_2,
  canonicalString4,
  compareVoxels,
  decimalFx,
  factCanonicalString4,
  factId4,
  float64FromFx,
  makeRecord4,
  recordsFromTable,
  sizeDepth,
  stampId4,
  stampVector4,
  timeCell,
  timeCellFromUnix,
  timeContains,
  voxelForError4,
  voxelForText,
  type Stamp4,
} from "../src/line4.js";
import { loadPack } from "./pack.js";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const pack: any = loadPack("stamp-line-4-vectors.json");

function f(h: string | null): number | null {
  return h === null ? null : Buffer.from(h, "hex").readDoubleBE(0);
}

function bits(x: number | null | undefined): string | null {
  if (x === null || x === undefined) return null;
  const b = Buffer.alloc(8);
  b.writeDoubleBE(x, 0);
  return b.toString("hex");
}

function vectorSha(v: number[]): string {
  const bytes = Buffer.alloc(512 * 8);
  v.forEach((x, k) => bytes.writeDoubleBE(x, k * 8));
  return createHash("sha256").update(bytes).digest("hex");
}

describe("size line (shared conformance pack)", () => {
  it("has the version lines", () => {
    expect([STAMP_LINE_4, FACT_LINE_2, VECTOR_LINE_2]).toEqual([pack.versionLine, pack.factLine, pack.vectorLine]);
  });

  it(`decimal text: ${pack.decimal.length} cases`, () => {
    for (const c of pack.decimal) {
      if (c.refused) {
        expect(() => decimalFx(c.text), JSON.stringify(c)).toThrow(Line4Error);
      } else {
        const fx = decimalFx(c.text);
        expect([fx.toString(), bits(float64FromFx(fx))], JSON.stringify(c)).toEqual([c.fx, c.float]);
      }
    }
  });

  it(`size: ${pack.size.length} cases`, () => {
    for (const c of pack.size) expect(sizeDepth(BigInt(c.rPm)), JSON.stringify(c)).toBe(c.depth);
  });

  it(`Gobbo Voxel from numbers: ${pack.voxelNumbers.length} cases`, () => {
    for (const c of pack.voxelNumbers) {
      const run = () => voxelForError4(f(c.lat) as number, f(c.lon) as number, f(c.alt), f(c.error));
      if (c.refused) {
        expect(run, JSON.stringify(c)).toThrow(Line4Error);
      } else {
        const got = run();
        expect([got.pathInt.toString(), got.depth], JSON.stringify(c)).toEqual([c.pathInt, c.depth]);
      }
    }
  });

  it(`Gobbo Voxel from letters: ${pack.voxelText.length} cases`, () => {
    for (const c of pack.voxelText) {
      const run = () => voxelForText(c.lat, c.lon, c.alt, c.error);
      if (c.refused) {
        expect(run, JSON.stringify(c)).toThrow(Line4Error);
      } else {
        const got = run();
        expect([got.pathInt.toString(), got.depth], JSON.stringify(c)).toEqual([c.pathInt, c.depth]);
      }
    }
  });

  it(`time: ${pack.time.length} cells, ${pack.unix.length} Unix counts`, () => {
    for (const c of pack.time) {
      if (c.refused) {
        expect(() => timeCell(c.text), JSON.stringify(c)).toThrow(Line4Error);
      } else {
        const t = timeCell(c.text);
        expect([t.text, t.level, t.startFs.toString(), t.endFs.toString()], JSON.stringify(c)).toEqual([
          c.canonical,
          c.level,
          c.startFs,
          c.endFs,
        ]);
      }
    }
    for (const c of pack.unix) {
      if (c.refused) expect(() => timeCellFromUnix(BigInt(c.count), c.unit), JSON.stringify(c)).toThrow(Line4Error);
      else expect(timeCellFromUnix(BigInt(c.count), c.unit).text, JSON.stringify(c)).toBe(c.text);
    }
    for (const c of pack.timeContains) expect(timeContains(c.a, c.b), JSON.stringify(c)).toBe(c.contains);
  });

  it(`stamps: ${pack.stamps.length} cases`, () => {
    for (const c of pack.stamps) {
      const i = c.input;
      const s: Stamp4 = {
        pathInt: BigInt(i.pathInt),
        depth: i.depth,
        temporal: i.temporal,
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
        expect(() => stampId4(s), JSON.stringify(c)).toThrow(Line4Error);
        expect(() => stampVector4(s), JSON.stringify(c)).toThrow(Line4Error);
      } else {
        expect(canonicalString4(s)).toBe(c.canonical);
        expect(stampId4(s)).toBe(c.stampId);
        expect(factCanonicalString4(s)).toBe(c.factCanonical);
        expect(factId4(s)).toBe(c.factId);
        expect(vectorSha(stampVector4(s)), JSON.stringify(c)).toBe(c.vectorSha256);
      }
    }
  });

  it(`records: ${pack.records.length} cases`, () => {
    for (const c of pack.records) {
      const i = c.input;
      const run = () =>
        makeRecord4({
          time: i.time,
          assignment: i.assignment,
          metric: i.metric,
          point: i.point,
          source: i.source,
          createdAtMs: BigInt(i.createdAtMs),
          factKind: i.factKind,
          lat: f(i.lat),
          lon: f(i.lon),
          alt: f(i.alt),
          latText: i.latText,
          lonText: i.lonText,
          altText: i.altText,
          positionError: f(i.positionError),
          positionErrorText: i.positionErrorText,
          pointError: f(i.pointError),
          pointValue: i.pointValue,
        });
      if (c.refused) {
        expect(run, JSON.stringify(c)).toThrow(Line4Error);
        continue;
      }
      const r = run();
      const s = r.stamp;
      expect(
        {
          pathInt: s.pathInt.toString(),
          depth: s.depth,
          temporal: s.temporal,
          lat: bits(s.lat),
          lon: bits(s.lon),
          alt: bits(s.alt),
          positionError: bits(s.positionError),
          stampId: r.stampId,
          factId: r.factId,
          address: r.address,
          vectorSha256: vectorSha(stampVector4(s)),
        },
        JSON.stringify(c),
      ).toEqual(c.record);
    }
  });

  it(`compare: ${pack.compare.length} cases`, () => {
    for (const c of pack.compare) {
      const got = compareVoxels(BigInt(c.pathA), c.depthA, BigInt(c.pathB), c.depthB);
      expect(
        [got.relation, got.centrePm.toString(), got.edgeAPm.toString(), got.edgeBPm.toString()],
        JSON.stringify(c),
      ).toEqual([c.relation, c.centrePm, c.edgeAPm, c.edgeBPm]);
    }
  });

  it(`tables: ${pack.tables.length} cases`, () => {
    for (const c of pack.tables) {
      const run = () =>
        recordsFromTable(c.header, c.rows, {
          lat: c.lat,
          lon: c.lon,
          time: c.time,
          assignment: c.assignment,
          height: c.height,
          error: c.error,
          metrics: c.metrics,
          source: c.source,
          createdAtMs: BigInt(c.createdAtMs),
          factKind: c.factKind,
        });
      if (c.refused) {
        expect(run, JSON.stringify(c)).toThrow(Line4Error);
        continue;
      }
      const t = run();
      expect(t.records.map((r) => r.stampId)).toEqual(c.stampIds);
      expect(t.records.map((r) => r.factId)).toEqual(c.factIds);
      expect(t.records.map((r) => r.address)).toEqual(c.addresses);
      expect(t.refused.map((r) => r.row)).toEqual(c.refusedRows);
    }
  });

  it("keeps letters as written and refuses text that is not well-formed", () => {
    const base = {
      time: "2026-12-19",
      assignment: "guam-1",
      metric: "code",
      source: "sheet.csv",
      createdAtMs: 1797638400000,
      factKind: "label",
      latText: "13.4443",
      lonText: "144.7937",
    };
    const ids = new Set(["007", "7", "07", "7.0", "+7", " 7", "7e0"].map((p) => makeRecord4({ ...base, point: p }).factId));
    expect(ids.size).toBe(7);
    expect(makeRecord4({ ...base, point: 9007199254740993n }).stamp.point).toBe("9007199254740993");
    expect(makeRecord4({ ...base, point: "caf\u00e9" }).factId).not.toBe(makeRecord4({ ...base, point: "cafe\u0301" }).factId);
    expect(() => makeRecord4({ ...base, point: "\ud800" })).toThrow(Line4Error);
    expect(() => makeRecord4({ ...base, point: "a\udc00b" })).toThrow(Line4Error);
    expect(makeRecord4({ ...base, point: "\ud83d\ude00" }).stamp.point).toBe("\ud83d\ude00");
  });
});
