// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

/**
 * Conformance: the STAMP sentence (spec/STAMP.md §2, §4) and E-STAMP scoring (§5).
 * Reads ../conformance/stamp-sentence-vectors.json and estamp-score-vectors.json.
 */

import { describe, expect, it } from "vitest";
import { buildStampSentence, STAMP_SENTENCE_TEMPLATE_FULL, ESTAMP_SENTENCE_TEMPLATE } from "../src/stamp-sentence.js";
import { scoreEStamp, EStampError } from "../src/estamp.js";
import { createEStamp, createStamp } from "../src/collection.js";
import { jsNumberString } from "../src/stamp-canonical.js";
import { loadPack } from "./pack.js";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const sentences: any = loadPack("stamp-sentence-vectors.json");
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const scores: any = loadPack("estamp-score-vectors.json");

describe("STAMP sentence (shared conformance pack)", () => {
  it("has the frozen templates", () => {
    expect(STAMP_SENTENCE_TEMPLATE_FULL).toBe(sentences.templates.present);
    expect(ESTAMP_SENTENCE_TEMPLATE).toBe(sentences.templates.future);
    expect(sentences.cases.length).toBeGreaterThanOrEqual(18);
  });

  for (const c of sentences.cases) {
    it(`case ${c.name}`, () => {
      expect(buildStampSentence(c.input)).toBe(c.sentence);
    });
  }

  for (const c of sentences.rejected) {
    it(`rejected ${c.name}`, () => {
      expect(() => buildStampSentence(c.input)).toThrow();
    });
  }
});

describe("E-STAMP scoring (shared conformance pack)", () => {
  const num = (x: number | null) => (x === null ? null : jsNumberString(x));

  for (const c of scores.cases) {
    it(`case ${c.name}`, () => {
      const s = scoreEStamp(c.estamp, c.observed, { timeToleranceMs: c.timeToleranceMs });
      expect({
        error: num(s.error),
        absError: num(s.absError),
        leadTimeS: num(s.leadTimeS),
        combinedSigma: num(s.combinedSigma),
        z: num(s.z),
        withinError: s.withinError,
        commonPathInt: s.commonPathInt,
        commonDepth: s.commonDepth,
        sentence: s.sentence,
      }).toEqual(c.expected);
    });
  }

  for (const c of scores.rejected) {
    it(`rejected ${c.name}`, () => {
      expect(() => scoreEStamp(c.estamp, c.observed, { timeToleranceMs: c.timeToleranceMs })).toThrow(EStampError);
    });
  }
});

describe("createStamp / createEStamp", () => {
  const VALID = 1797562800000;
  const place = { latStr: "13.4834", lonStr: "144.7967", alt: 10668 };

  it("puts value, unit, error and source in the sentence", () => {
    const s = createStamp({
      ...place, temporal: VALID, assignment: "callsign:GDL1", metric: "ground_speed",
      point: 452, pointUnit: "kt", pointError: 3, source: "adsb.lol", createdAt: VALID + 5,
    });
    expect(s.sentence.endsWith("callsign:GDL1's ground_speed of 452 kt ±3, per adsb.lol.")).toBe(true);
    const bare = createStamp({
      ...place, temporal: VALID, assignment: "callsign:GDL1", metric: "ground_speed",
      point: 452, source: "adsb.lol", createdAt: VALID + 5,
    });
    expect(bare.stampId).toBe(s.stampId); // unit and error are not hashed
  });

  it("mints an E-STAMP in the future tense and scores it", () => {
    const e = createEStamp({
      ...place, temporal: VALID, issuedAt: VALID - 3_600_000, assignment: "callsign:GDL1",
      metric: "ground_speed", point: 450, pointUnit: "kt", pointError: 5, source: "gdl.forecast",
    });
    expect(e.factKind).toBe("estimate");
    expect(e.sentence.endsWith(
      "callsign:GDL1's ground_speed will be 450 kt ±5, per gdl.forecast, issued 2026-12-18T02:00:00.000Z."
    )).toBe(true);
    const o = createStamp({
      ...place, temporal: VALID, assignment: "callsign:GDL1", metric: "ground_speed",
      point: 452, pointUnit: "kt", pointError: 3, source: "adsb.lol", createdAt: VALID + 1000,
    });
    const s = scoreEStamp(e, o);
    expect(s.error).toBe(2);
    expect(s.withinError).toBe(true);
    expect(s.leadTimeS).toBe(3600);
  });

  it("refuses a forecast issued after its valid time", () => {
    expect(() => createEStamp({
      ...place, temporal: VALID, issuedAt: VALID, assignment: "a", metric: "m", point: 1,
    })).toThrow();
  });
});
