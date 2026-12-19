// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

/**
 * The level table (spec/LEVELS.md): the edge of the Gobbo Voxel at every
 * level and the fewest written digits of a latitude, a longitude and a height
 * that reach it. Whole-number arithmetic only.
 *
 * The table defines no identity. The level of a record comes from its stated
 * error, never from how many digits were written.
 */

import { ROOT_PICOMETERS } from "./gobbo-exact.js";

export const MAX_LEVEL = 60;
/** One degree of arc along the equator of WGS 84, to the nearest picometre. */
export const DEGREE_PM = 111_319_490_793_273_573n;
const METRE_PM = 10n ** 12n;

export type LevelUnit = "degree" | "minute" | "second";

/** An input the level table refuses. */
export class LevelError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "LevelError";
  }
}

/** One row of the level table (spec/LEVELS.md section 3). */
export interface LevelRow {
  /** The level (depth), 0 to 60. */
  level: number;
  /** Edge of the Gobbo Voxel, whole picometres rounded down. */
  edgePm: bigint;
  /** Degrees, minutes, seconds: the smallest unit that must be written. */
  dmsUnit: LevelUnit;
  /** Degrees, minutes, seconds: decimals of that unit. */
  dmsDecimals: number;
  /** Degrees and decimal minutes: the smallest unit that must be written. */
  dmUnit: LevelUnit;
  /** Degrees and decimal minutes: decimals of that unit. */
  dmDecimals: number;
  /** Decimal degrees: decimals of a degree. */
  ddDecimals: number;
  /** Height: decimals of a metre. */
  heightDecimals: number;
}

/** Smallest n >= 0 with `width <= unitEdges * 10^n`. */
function decimals(width: bigint, unitEdges: bigint): number {
  let n = 0;
  let reach = unitEdges;
  while (width > reach) {
    reach *= 10n;
    n += 1;
  }
  return n;
}

/** The row of one level, 0 to 60; any other level is refused. */
export function levelRow(level: number): LevelRow {
  if (typeof level !== "number" || !Number.isInteger(level) || level < 0 || level > MAX_LEVEL) {
    throw new LevelError("level must be a whole number from 0 to 60");
  }
  const shift = BigInt(level);
  const width = DEGREE_PM << shift;
  let dmsUnit: LevelUnit = "degree";
  let dmsDecimals = 0;
  let dmUnit: LevelUnit = "degree";
  let dmDecimals = 0;
  if (width > ROOT_PICOMETERS) {
    dmUnit = "minute";
    dmDecimals = decimals(width, ROOT_PICOMETERS * 60n);
    if (width <= ROOT_PICOMETERS * 60n) {
      dmsUnit = "minute";
    } else {
      dmsUnit = "second";
      dmsDecimals = decimals(width, ROOT_PICOMETERS * 3600n);
    }
  }
  return {
    level,
    edgePm: ROOT_PICOMETERS >> shift,
    dmsUnit,
    dmsDecimals,
    dmUnit,
    dmDecimals,
    ddDecimals: decimals(width, ROOT_PICOMETERS),
    heightDecimals: decimals(METRE_PM << shift, ROOT_PICOMETERS),
  };
}

/** All 61 rows, level 0 first. */
export function levelTable(): LevelRow[] {
  const rows: LevelRow[] = [];
  for (let level = 0; level <= MAX_LEVEL; level += 1) rows.push(levelRow(level));
  return rows;
}
