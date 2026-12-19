// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

/**
 * Conformance: the level table (spec/LEVELS.md).
 * Reads ../conformance/level-table-vectors.json.
 */

import { describe, expect, it } from "vitest";
import { DEGREE_PM, LevelError, levelRow, levelTable, type LevelRow } from "../src/index.js";
import { loadPack } from "./pack.js";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const pack: any = loadPack("level-table-vectors.json");

function asCase(r: LevelRow) {
  return {
    level: r.level,
    edgePm: r.edgePm.toString(),
    dmsUnit: r.dmsUnit,
    dmsDecimals: r.dmsDecimals,
    dmUnit: r.dmUnit,
    dmDecimals: r.dmDecimals,
    ddDecimals: r.ddDecimals,
    heightDecimals: r.heightDecimals,
  };
}

describe("level table", () => {
  it("gives every row of the pack", () => {
    expect(pack.rows.length).toBe(61);
    expect(DEGREE_PM.toString()).toBe(pack.degreePm);
    for (const row of pack.rows) expect(asCase(levelRow(row.level))).toEqual(row);
    expect(levelTable().map(asCase)).toEqual(pack.rows);
  });

  it("refuses every level outside 0 to 60", () => {
    for (const level of [...pack.refused, 26.5, Number.NaN]) {
      expect(() => levelRow(level)).toThrow(LevelError);
    }
  });
});
