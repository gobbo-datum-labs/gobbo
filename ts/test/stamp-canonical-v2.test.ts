// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

/**
 * Conformance: STAMP canonical serialization v2 (spec/STAMP_CANONICAL_V2.md).
 * Reads ../conformance/stamp-canonical-v2-vectors.json. Never regenerates it.
 */

import { describe, expect, it } from "vitest";
import {
  computeStampIdFromStampV2,
  jsNumberString,
  toCanonicalStringV2,
  StampCanonicalV2Error,
  STAMP_CANONICAL_V2_VERSION_LINE,
  type CanonicalStampInputV2,
} from "../src/stamp-canonical.js";
import { loadPack } from "./pack.js";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const fixture: any = loadPack("stamp-canonical-v2-vectors.json");

function asV2Input(raw: Record<string, unknown>): CanonicalStampInputV2 {
  return raw as unknown as CanonicalStampInputV2;
}

describe("stamp canonical v2 golden vectors (shared conformance pack)", () => {
  it("carries the frozen version line", () => {
    expect(fixture.versionLine).toBe(STAMP_CANONICAL_V2_VERSION_LINE);
    expect(STAMP_CANONICAL_V2_VERSION_LINE).toBe("stampv:2");
  });

  for (const c of fixture.cases) {
    it(`case ${c.name}: canonical bytes + stamp_id`, () => {
      const input = asV2Input(c.input);
      expect(toCanonicalStringV2(input)).toBe(c.canonical);
      expect(computeStampIdFromStampV2(input)).toBe(c.stampId);
      expect(c.stampId).toMatch(/^[0-9a-f]{64}$/);
      expect(c.canonical.startsWith("stampv:2\n")).toBe(true);
    });
  }

  for (const p of fixture.nfcPairs) {
    it(`NFC/NFD pair ${p.name} hashes identically`, () => {
      const nfc = asV2Input(p.inputNfc);
      const nfd = asV2Input(p.inputNfd);
      // The fixture inputs really are different code point sequences.
      expect(p.inputNfc.assignment).not.toBe(p.inputNfd.assignment);
      expect(toCanonicalStringV2(nfc)).toBe(p.canonical);
      expect(toCanonicalStringV2(nfd)).toBe(p.canonical);
      expect(computeStampIdFromStampV2(nfc)).toBe(p.stampId);
      expect(computeStampIdFromStampV2(nfd)).toBe(p.stampId);
    });
  }

  for (const r of fixture.rejected) {
    it(`rejected input ${r.name} throws StampCanonicalV2Error`, () => {
      expect(() => toCanonicalStringV2(asV2Input(r.input))).toThrow(StampCanonicalV2Error);
      expect(() => computeStampIdFromStampV2(asV2Input(r.input))).toThrow(/control character/);
    });
  }

  it("jsNumberString matches every fixture vector (frozen ECMAScript rule)", () => {
    for (const v of fixture.jsNumberString) {
      expect(jsNumberString(Number(v.valueRepr))).toBe(v.expected);
    }
  });
});
