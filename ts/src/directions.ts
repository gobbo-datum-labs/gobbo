// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

/**
 * Directions by whole numbers.
 *
 * Normative text: spec/DIRECTIONS.md. Conformance vectors:
 * conformance/direction-vectors.json.
 *
 * The G-Line, the H-Plane and the N-Line of a place, the North, East, Down a
 * drone uses there, and the turns between them and Gobbo Azimuth and Gobbo
 * Tilt. Every value is a bigint and every step is whole-number maths, so
 * every build gives the same answer.
 *
 * Units: lengths are whole picometres; a unit direction is three whole
 * numbers in parts of 10^30 ({@link DIRECTION_ONE}); an angle is whole
 * picodegrees ({@link DIRECTION_DEGREE}, 10^12 to the degree).
 *
 * Every function either gives the one answer the standard defines or throws
 * {@link DirectionError}; none substitutes a default.
 */

import { FX, HALF_PI_FX, PI_FX, WGS84_E2_FX, cosFx, isqrt, roundDiv, sinFx } from "./gobbo-exact.js";
import { getGobboCenterEcefPm } from "./gobbo.js";
import { GOBBO_OFFSET_PM } from "./gobbo-exact.js";
import { Line3Error, gridPm3 } from "./line3.js";

/** The length of a unit direction: its three numbers are parts of this. */
export const DIRECTION_ONE = FX;
/** One degree in picodegrees. */
export const DIRECTION_DEGREE = 10n ** 12n;
/** Largest size of a point's coordinate: half the edge of the datum, in picometres. */
export const MAX_POINT_PM = 5n * 10n ** 20n;
/** Longest displacement and largest distance, in picometres. */
export const MAX_LENGTH_PM = 2n * 10n ** 21n;

export const FRAME_GOBBO = "gobbo";
export const FRAME_DRONE = "drone";

const ONE = FX;
const HALF_TURN = 180n * DIRECTION_DEGREE;
const FULL_TURN = 360n * DIRECTION_DEGREE;
const QUARTER_TURN = 90n * DIRECTION_DEGREE;
const A2 = (6378137n * 10n ** 12n) ** 2n;
const G = FX - WGS84_E2_FX;

/** Three whole numbers in the order x, y, z (or North, East, Down). */
export type Triple = readonly [bigint, bigint, bigint];

/** North, East and Down at a place, each a unit direction in parts of 10^30. */
export interface DirectionFrame {
  north: Triple;
  east: Triple;
  down: Triple;
}

/** An input the direction rule refuses. */
export class DirectionError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "DirectionError";
  }
}

function whole(name: string, value: bigint, limit: bigint): bigint {
  if (typeof value !== "bigint") throw new DirectionError(`${name} must be a whole number (bigint)`);
  if (value < -limit || value > limit) throw new DirectionError(`${name} is out of range`);
  return value;
}

function point(x: bigint, y: bigint, z: bigint): Triple {
  return [whole("x", x, MAX_POINT_PM), whole("y", y, MAX_POINT_PM), whole("z", z, MAX_POINT_PM)];
}

function lengths(a: bigint, b: bigint, c: bigint): Triple {
  whole("a displacement part", a, MAX_LENGTH_PM);
  whole("a displacement part", b, MAX_LENGTH_PM);
  whole("a displacement part", c, MAX_LENGTH_PM);
  if (a * a + b * b + c * c > MAX_LENGTH_PM * MAX_LENGTH_PM) throw new DirectionError("the displacement is too long");
  return [a, b, c];
}

function frameKind(kind: string): string {
  if (kind !== FRAME_GOBBO && kind !== FRAME_DRONE) throw new DirectionError('the frame is "gobbo" or "drone"');
  return kind;
}

function sign(v: bigint): bigint {
  return v > 0n ? 1n : v < 0n ? -1n : 0n;
}

function unit(v: Triple): Triple {
  const m = v[0] * v[0] + v[1] * v[1] + v[2] * v[2];
  const scale = ONE * ONE;
  const part = (c: bigint): bigint => sign(c) * isqrt((c * c * scale) / m);
  return [part(v[0]), part(v[1]), part(v[2])];
}

/** The whole number K that fixes straight down through the ellipsoid at the point (section 3). */
export function ellipsoidK(x: bigint, y: bigint, z: bigint): bigint {
  point(x, y, z);
  const p2 = x * x + y * y;
  const z2 = z * z;
  const test = (k: bigint): bigint => {
    const u = FX + k;
    const v = G + k;
    return p2 * FX * FX * v * v + G * z2 * FX * u * u - A2 * u * u * v * v;
  };
  let k = isqrt(((p2 * FX + G * z2) * FX) / A2) - FX;
  const second = isqrt((G * z2 * FX) / A2) - G;
  if (second > k) k = second;
  if (1n - G > k) k = 1n - G;
  let t = test(k);
  if (t < 0n) throw new DirectionError("straight down has no one answer this close to the Earth's centre");
  for (;;) {
    const u = FX + k;
    const v = G + k;
    const step = (t * u * v) / (2n * (p2 * FX * FX * v * v * v + G * z2 * FX * u * u * u));
    if (step <= 0n) break;
    k += step;
    t = test(k);
  }
  let d = 1n;
  while (test(k + d) >= 0n) {
    k += d;
    d *= 2n;
  }
  while (d > 1n) {
    d /= 2n;
    if (test(k + d) >= 0n) k += d;
  }
  return k;
}

function frameAt(x: bigint, y: bigint, z: bigint, kind: string): DirectionFrame {
  if (x === 0n && y === 0n) {
    if (z === 0n) {
      if (kind === FRAME_DRONE) {
        throw new DirectionError("straight down has no one answer this close to the Earth's centre");
      }
      return { north: [0n, 0n, ONE], east: [0n, ONE, 0n], down: [0n, 0n, -ONE] };
    }
    const s = sign(z);
    return { north: [0n, s * ONE, 0n], east: [ONE, 0n, 0n], down: [0n, 0n, -s * ONE] };
  }
  let wh = 1n;
  let wv = 1n;
  if (kind === FRAME_DRONE) {
    const k = ellipsoidK(x, y, z);
    wh = G + k;
    wv = FX + k;
  }
  const p2 = x * x + y * y;
  return {
    north: unit([-x * z * wv, -y * z * wv, p2 * wh]),
    east: unit([-y, x, 0n]),
    down: unit([-x * wh, -y * wh, -z * wv]),
  };
}

/**
 * North, East and Down at the point, as unit directions in parts of 10^30
 * (sections 2 to 4). `kind` is `"gobbo"` (Down is the G-Line, North is the
 * N-Line; North and East span the H-Plane) or `"drone"` (Down is straight
 * down through the ellipsoid, North is true north).
 */
export function directionFrame(x: bigint, y: bigint, z: bigint, kind: string): DirectionFrame {
  point(x, y, z);
  return frameAt(x, y, z, frameKind(kind));
}

function toNedIn(f: DirectionFrame, d: Triple): Triple {
  const along = (a: Triple): bigint => roundDiv(a[0] * d[0] + a[1] * d[1] + a[2] * d[2], ONE);
  return [along(f.north), along(f.east), along(f.down)];
}

function fromNedIn(f: DirectionFrame, v: Triple): Triple {
  const axis = (i: 0 | 1 | 2): bigint => roundDiv(v[0] * f.north[i] + v[1] * f.east[i] + v[2] * f.down[i], ONE);
  return [axis(0), axis(1), axis(2)];
}

/** A displacement from the point, given along the Earth's axes, as North, East and Down (section 5). */
export function toNed(x: bigint, y: bigint, z: bigint, dx: bigint, dy: bigint, dz: bigint, kind: string): Triple {
  const d = lengths(dx, dy, dz);
  return toNedIn(directionFrame(x, y, z, kind), d);
}

/** A displacement given as North, East and Down at the point, along the Earth's axes (section 5). */
export function fromNed(
  x: bigint,
  y: bigint,
  z: bigint,
  north: bigint,
  east: bigint,
  down: bigint,
  kind: string,
): Triple {
  const v = lengths(north, east, down);
  return fromNedIn(directionFrame(x, y, z, kind), v);
}

// ---- angles (section 6) ----

function atanFx(start: bigint): bigint {
  let t = start;
  for (let i = 0; i < 3; i++) t = roundDiv(t * FX, FX + isqrt(FX * FX + t * t));
  const t2 = roundDiv(t * t, FX);
  let power = t;
  let total = t;
  let k = 1n;
  for (;;) {
    power = roundDiv(power * t2, FX);
    if (power === 0n) break;
    const term = roundDiv(power, 2n * k + 1n);
    total = k % 2n === 1n ? total - term : total + term;
    k += 1n;
  }
  return 8n * total;
}

function abs(v: bigint): bigint {
  return v < 0n ? -v : v;
}

function angleFx(y: bigint, x: bigint): bigint {
  const a = abs(y);
  const b = abs(x);
  let angle = a <= b ? atanFx(roundDiv(a * FX, b)) : HALF_PI_FX - atanFx(roundDiv(b * FX, a));
  if (x < 0n) angle = PI_FX - angle;
  return y < 0n ? -angle : angle;
}

function angleRootFx(y2: bigint, x: bigint): bigint {
  const x2 = x * x;
  const angle =
    y2 <= x2 ? atanFx(isqrt((y2 * FX * FX) / x2)) : HALF_PI_FX - atanFx(isqrt((x2 * FX * FX) / y2));
  return x < 0n ? PI_FX - angle : angle;
}

function picodegrees(angle: bigint): bigint {
  return roundDiv(angle * HALF_TURN, PI_FX);
}

function sinCos(pdeg: bigint): [bigint, bigint] {
  const rad = roundDiv(pdeg * PI_FX, HALF_TURN);
  return [sinFx(rad), cosFx(rad)];
}

function angleIn(name: string, value: bigint, low: bigint, high: bigint): bigint {
  if (typeof value !== "bigint") throw new DirectionError(`${name} must be a whole number of picodegrees (bigint)`);
  if (value < low || value > high) throw new DirectionError(`${name} is out of range`);
  return value;
}

function distanceIn(value: bigint): bigint {
  whole("distance", value, MAX_LENGTH_PM);
  if (value < 0n) throw new DirectionError("distance must not be below zero");
  return value;
}

function mod(a: bigint, m: bigint): bigint {
  const r = a % m;
  return r < 0n ? r + m : r;
}

function azimuthTiltOf(d: Triple): Triple {
  const h2 = d[0] * d[0] + d[1] * d[1];
  const d2 = h2 + d[2] * d[2];
  if (d2 === 0n) return [0n, 0n, 0n];
  const azimuth = h2 === 0n ? 0n : mod(picodegrees(angleFx(d[1], -d[0])), FULL_TURN);
  return [azimuth, picodegrees(angleRootFx(h2, -d[2])), isqrt(d2)];
}

function fromAzimuthTiltOf(azimuth: bigint, tilt: bigint, distance: bigint): Triple {
  const [sa, ca] = sinCos(mod(azimuth, FULL_TURN));
  const [st, ct] = sinCos(tilt);
  return [
    roundDiv(-distance * st * ca, FX * FX),
    roundDiv(distance * st * sa, FX * FX),
    roundDiv(-distance * ct, FX),
  ];
}

function headingPitchOf(v: Triple): Triple {
  const h2 = v[0] * v[0] + v[1] * v[1];
  const d2 = h2 + v[2] * v[2];
  if (d2 === 0n) return [0n, 0n, 0n];
  const heading = h2 === 0n ? 0n : mod(picodegrees(angleFx(v[1], v[0])), FULL_TURN);
  return [heading, QUARTER_TURN - picodegrees(angleRootFx(h2, -v[2])), isqrt(d2)];
}

function fromHeadingPitchOf(heading: bigint, pitch: bigint, distance: bigint): Triple {
  const [sh, ch] = sinCos(mod(heading, FULL_TURN));
  const [sp, cp] = sinCos(pitch);
  return [
    roundDiv(distance * cp * ch, FX * FX),
    roundDiv(distance * cp * sh, FX * FX),
    roundDiv(-distance * sp, FX),
  ];
}

/**
 * Gobbo Azimuth, Gobbo Tilt and distance of a displacement along the Earth's
 * axes (section 7): azimuth 0 up to 360 degrees and tilt 0 to 180 degrees in
 * picodegrees, distance in whole picometres cut down.
 */
export function azimuthTilt(dx: bigint, dy: bigint, dz: bigint): Triple {
  return azimuthTiltOf(lengths(dx, dy, dz));
}

/** The displacement along the Earth's axes with this Gobbo Azimuth, Gobbo Tilt and distance (section 7). */
export function fromAzimuthTilt(azimuth: bigint, tilt: bigint, distance: bigint): Triple {
  angleIn("azimuth", azimuth, 0n, FULL_TURN);
  angleIn("tilt", tilt, 0n, HALF_TURN);
  return fromAzimuthTiltOf(azimuth, tilt, distanceIn(distance));
}

/**
 * Heading, pitch and distance of a displacement given as North, East and
 * Down (section 8): heading 0 up to 360 degrees from North toward East,
 * pitch -90 to 90 degrees up from level, both in picodegrees.
 */
export function headingPitch(north: bigint, east: bigint, down: bigint): Triple {
  return headingPitchOf(lengths(north, east, down));
}

/** The North, East and Down of a displacement with this heading, pitch and distance (section 8). */
export function fromHeadingPitch(heading: bigint, pitch: bigint, distance: bigint): Triple {
  angleIn("heading", heading, 0n, FULL_TURN);
  angleIn("pitch", pitch, -QUARTER_TURN, QUARTER_TURN);
  return fromHeadingPitchOf(heading, pitch, distanceIn(distance));
}

/**
 * A heading and pitch at the point, as Gobbo Azimuth and Gobbo Tilt (section
 * 9). With `kind` `"drone"` the heading is from true north; with `"gobbo"`
 * it is from the N-Line.
 */
export function headingToGobbo(
  x: bigint,
  y: bigint,
  z: bigint,
  heading: bigint,
  pitch: bigint,
  kind: string,
): [bigint, bigint] {
  const f = directionFrame(x, y, z, kind);
  angleIn("heading", heading, 0n, FULL_TURN);
  angleIn("pitch", pitch, -QUARTER_TURN, QUARTER_TURN);
  const r = azimuthTiltOf(fromNedIn(f, fromHeadingPitchOf(heading, pitch, ONE)));
  return [r[0], r[1]];
}

/**
 * A Gobbo Azimuth and Gobbo Tilt, as the heading and pitch at the point
 * (section 9). With `kind` `"drone"` the heading is from true north; with
 * `"gobbo"` it is from the N-Line.
 */
export function gobboToHeading(
  x: bigint,
  y: bigint,
  z: bigint,
  azimuth: bigint,
  tilt: bigint,
  kind: string,
): [bigint, bigint] {
  const f = directionFrame(x, y, z, kind);
  angleIn("azimuth", azimuth, 0n, FULL_TURN);
  angleIn("tilt", tilt, 0n, HALF_TURN);
  const r = headingPitchOf(toNedIn(f, fromAzimuthTiltOf(azimuth, tilt, ONE)));
  return [r[0], r[1]];
}

// ---- places (section 1) ----

/** The centre of a Gobbo Voxel in whole picometres from the Earth's centre. */
export function pointOfVoxel(pathInt: bigint, depth: number): Triple {
  if (typeof depth !== "number" || !Number.isInteger(depth) || depth < 0 || depth > 60) {
    throw new DirectionError("depth must be a whole number from 0 to 60");
  }
  if (typeof pathInt !== "bigint" || pathInt < 0n || pathInt >> BigInt(3 * depth) !== 0n) {
    throw new DirectionError("pathInt does not fit the depth");
  }
  const c = getGobboCenterEcefPm(pathInt, depth);
  return [c.xPm, c.yPm, c.zPm];
}

/**
 * A stated latitude, longitude and height in whole picometres from the
 * Earth's centre. The height is metres above the WGS 84 ellipsoid; left out,
 * the point is on the ellipsoid. Out of range values are refused, as the
 * size line refuses them.
 */
export function pointOfPosition(lat: number, lon: number, alt?: number | null): Triple {
  try {
    const g = gridPm3(lat, lon, alt === null || alt === undefined ? 0 : alt);
    return [g[0] - GOBBO_OFFSET_PM, g[1] - GOBBO_OFFSET_PM, g[2] - GOBBO_OFFSET_PM];
  } catch (e) {
    if (e instanceof Line3Error) throw new DirectionError(e.message);
    throw e;
  }
}
