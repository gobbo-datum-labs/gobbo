// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

//! Directions by whole numbers (`spec/DIRECTIONS.md`): the G-Line, the
//! H-Plane and the N-Line of a place, the North, East, Down a drone uses
//! there, and the turns between them and Gobbo Azimuth and Gobbo Tilt.
//!
//! Every value is a whole number and every step is whole-number maths, so
//! every build gives the same answer. Lengths are whole picometres; a unit
//! direction is three whole numbers in parts of 10^30; an angle is whole
//! picodegrees (10^12 to the degree).

use crate::datum::{cos_fx, isqrt, round_div, sin_fx, voxel_center_ecef_pm, E2_FX, FX, HALF_PI_FX, PI_FX};
use crate::line3::grid_pm_3;
use crate::{err, GobboError};
use num_bigint::{BigInt, Sign};

/// The length of a unit direction: its three numbers are parts of this.
pub const DIRECTION_ONE: i128 = FX;
/// One degree in picodegrees.
pub const DIRECTION_DEGREE: i128 = 1_000_000_000_000;
/// Largest size of a point's coordinate: half the edge of the datum, in picometres.
pub const MAX_POINT_PM: i128 = 500_000_000_000_000_000_000;
/// Longest displacement and largest distance, in picometres.
pub const MAX_LENGTH_PM: i128 = 2_000_000_000_000_000_000_000;

pub const FRAME_GOBBO: &str = "gobbo";
pub const FRAME_DRONE: &str = "drone";

const HALF_TURN: i128 = 180 * DIRECTION_DEGREE;
const FULL_TURN: i128 = 360 * DIRECTION_DEGREE;
const QUARTER_TURN: i128 = 90 * DIRECTION_DEGREE;
const A_PM: i128 = 6_378_137_000_000_000_000;
const NO_DOWN: &str = "straight down has no one answer this close to the Earth's centre";

/// Three whole numbers in the order x, y, z (or North, East, Down).
pub type Triple = [BigInt; 3];

/// North, East and Down at a place, each a unit direction in parts of 10^30.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct DirectionFrame {
    pub north: Triple,
    pub east: Triple,
    pub down: Triple,
}

fn big(v: i128) -> BigInt {
    BigInt::from(v)
}

fn sign(v: &BigInt) -> i32 {
    match v.sign() {
        Sign::Minus => -1,
        Sign::NoSign => 0,
        Sign::Plus => 1,
    }
}

fn is_zero(v: &BigInt) -> bool {
    v.sign() == Sign::NoSign
}

fn is_neg(v: &BigInt) -> bool {
    v.sign() == Sign::Minus
}

fn within(v: &BigInt, limit: i128) -> bool {
    *v >= big(-limit) && *v <= big(limit)
}

fn point(p: &Triple) -> Result<(), GobboError> {
    if p.iter().all(|c| within(c, MAX_POINT_PM)) {
        Ok(())
    } else {
        err("the point is outside the datum")
    }
}

fn lengths(v: &Triple) -> Result<(), GobboError> {
    if !v.iter().all(|c| within(c, MAX_LENGTH_PM)) {
        return err("the displacement is too long");
    }
    let m: BigInt = &v[0] * &v[0] + &v[1] * &v[1] + &v[2] * &v[2];
    if m > big(MAX_LENGTH_PM) * big(MAX_LENGTH_PM) {
        return err("the displacement is too long");
    }
    Ok(())
}

fn frame_kind(kind: &str) -> Result<bool, GobboError> {
    match kind {
        FRAME_GOBBO => Ok(false),
        FRAME_DRONE => Ok(true),
        _ => err("the frame is \"gobbo\" or \"drone\""),
    }
}

fn unit(v: &Triple) -> Triple {
    let m: BigInt = &v[0] * &v[0] + &v[1] * &v[1] + &v[2] * &v[2];
    let scale = big(FX) * big(FX);
    let part = |c: &BigInt| -> BigInt { isqrt(&(c * c * &scale / &m)) * sign(c) };
    [part(&v[0]), part(&v[1]), part(&v[2])]
}

/// The whole number K that fixes straight down through the ellipsoid at the
/// point (section 3). Refused where no such K exists.
pub fn ellipsoid_k(p: &Triple) -> Result<BigInt, GobboError> {
    point(p)?;
    let f = big(FX);
    let g = big(FX - E2_FX);
    let a2 = big(A_PM) * big(A_PM);
    let p2: BigInt = &p[0] * &p[0] + &p[1] * &p[1];
    let z2: BigInt = &p[2] * &p[2];
    let c1: BigInt = &p2 * &f * &f;
    let c2: BigInt = &g * &z2 * &f;
    let test = |k: &BigInt| -> BigInt {
        let u: BigInt = &f + k;
        let v: BigInt = &g + k;
        let uu: BigInt = &u * &u;
        let vv: BigInt = &v * &v;
        &c1 * &vv + &c2 * &uu - &a2 * &uu * &vv
    };
    let mut k: BigInt = isqrt(&((&p2 * &f + &g * &z2) * &f / &a2)) - &f;
    let second: BigInt = isqrt(&(&c2 / &a2)) - &g;
    if second > k {
        k = second;
    }
    let lowest: BigInt = big(1) - &g;
    if lowest > k {
        k = lowest;
    }
    let mut t = test(&k);
    if is_neg(&t) {
        return err(NO_DOWN);
    }
    loop {
        let u: BigInt = &f + &k;
        let v: BigInt = &g + &k;
        let step: BigInt = &t * &u * &v / ((&c1 * &v * &v * &v + &c2 * &u * &u * &u) * 2);
        if sign(&step) <= 0 {
            break;
        }
        k += step;
        t = test(&k);
    }
    let mut d = big(1);
    while !is_neg(&test(&(&k + &d))) {
        k += &d;
        d *= 2;
    }
    while d > big(1) {
        d /= 2;
        if !is_neg(&test(&(&k + &d))) {
            k += &d;
        }
    }
    Ok(k)
}

fn frame_at(p: &Triple, drone: bool) -> Result<DirectionFrame, GobboError> {
    let one = big(FX);
    let zero = || big(0);
    let (x, y, z) = (&p[0], &p[1], &p[2]);
    if is_zero(x) && is_zero(y) {
        if is_zero(z) {
            if drone {
                return err(NO_DOWN);
            }
            return Ok(DirectionFrame {
                north: [zero(), zero(), one.clone()],
                east: [zero(), one.clone(), zero()],
                down: [zero(), zero(), -one],
            });
        }
        let s = sign(z);
        return Ok(DirectionFrame {
            north: [zero(), &one * s, zero()],
            east: [one.clone(), zero(), zero()],
            down: [zero(), zero(), &one * -s],
        });
    }
    let (wh, wv) = if drone {
        let k = ellipsoid_k(p)?;
        (big(FX - E2_FX) + &k, big(FX) + &k)
    } else {
        (big(1), big(1))
    };
    let p2: BigInt = x * x + y * y;
    Ok(DirectionFrame {
        north: unit(&[-(x * z * &wv), -(y * z * &wv), &p2 * &wh]),
        east: unit(&[-y.clone(), x.clone(), zero()]),
        down: unit(&[-(x * &wh), -(y * &wh), -(z * &wv)]),
    })
}

/// North, East and Down at the point, as unit directions in parts of 10^30
/// (sections 2 to 4). `kind` is `"gobbo"` (Down is the G-Line, North is the
/// N-Line; North and East span the H-Plane) or `"drone"` (Down is straight
/// down through the ellipsoid, North is true north).
pub fn direction_frame(p: &Triple, kind: &str) -> Result<DirectionFrame, GobboError> {
    point(p)?;
    frame_at(p, frame_kind(kind)?)
}

fn to_ned_in(f: &DirectionFrame, d: &Triple) -> Triple {
    let one = big(FX);
    let along = |a: &Triple| -> BigInt { round_div(&(&a[0] * &d[0] + &a[1] * &d[1] + &a[2] * &d[2]), &one) };
    [along(&f.north), along(&f.east), along(&f.down)]
}

fn from_ned_in(f: &DirectionFrame, v: &Triple) -> Triple {
    let one = big(FX);
    let axis = |i: usize| -> BigInt { round_div(&(&v[0] * &f.north[i] + &v[1] * &f.east[i] + &v[2] * &f.down[i]), &one) };
    [axis(0), axis(1), axis(2)]
}

/// A displacement from the point, given along the Earth's axes, as North,
/// East and Down (section 5).
pub fn to_ned(p: &Triple, delta: &Triple, kind: &str) -> Result<Triple, GobboError> {
    lengths(delta)?;
    Ok(to_ned_in(&direction_frame(p, kind)?, delta))
}

/// A displacement given as North, East and Down at the point, along the
/// Earth's axes (section 5).
pub fn from_ned(p: &Triple, ned: &Triple, kind: &str) -> Result<Triple, GobboError> {
    lengths(ned)?;
    Ok(from_ned_in(&direction_frame(p, kind)?, ned))
}

// ---- angles (section 6) ----

fn atan_fx(start: &BigInt) -> BigInt {
    let f = big(FX);
    let ff: BigInt = &f * &f;
    let mut t = start.clone();
    for _ in 0..3 {
        t = round_div(&(&t * &f), &(&f + isqrt(&(&ff + &t * &t))));
    }
    let t2 = round_div(&(&t * &t), &f);
    let mut power = t.clone();
    let mut total = t;
    let mut k: i64 = 1;
    loop {
        power = round_div(&(&power * &t2), &f);
        if is_zero(&power) {
            break;
        }
        let term = round_div(&power, &big((2 * k + 1) as i128));
        if k % 2 == 1 {
            total -= term;
        } else {
            total += term;
        }
        k += 1;
    }
    total * 8
}

fn abs(v: &BigInt) -> BigInt {
    if is_neg(v) {
        -v.clone()
    } else {
        v.clone()
    }
}

fn angle_fx(y: &BigInt, x: &BigInt) -> BigInt {
    let f = big(FX);
    let a = abs(y);
    let b = abs(x);
    let mut angle = if a <= b {
        atan_fx(&round_div(&(&a * &f), &b))
    } else {
        big(HALF_PI_FX) - atan_fx(&round_div(&(&b * &f), &a))
    };
    if is_neg(x) {
        angle = big(PI_FX) - angle;
    }
    if is_neg(y) {
        -angle
    } else {
        angle
    }
}

fn angle_root_fx(y2: &BigInt, x: &BigInt) -> BigInt {
    let ff = big(FX) * big(FX);
    let x2: BigInt = x * x;
    let angle = if *y2 <= x2 {
        atan_fx(&isqrt(&(y2 * &ff / &x2)))
    } else {
        big(HALF_PI_FX) - atan_fx(&isqrt(&(&x2 * &ff / y2)))
    };
    if is_neg(x) {
        big(PI_FX) - angle
    } else {
        angle
    }
}

fn picodegrees(angle: &BigInt) -> BigInt {
    round_div(&(angle * big(HALF_TURN)), &big(PI_FX))
}

fn sin_cos(pdeg: &BigInt) -> (BigInt, BigInt) {
    let rad = round_div(&(pdeg * big(PI_FX)), &big(HALF_TURN));
    (sin_fx(&rad), cos_fx(&rad))
}

fn angle_in(name: &str, value: &BigInt, low: i128, high: i128) -> Result<(), GobboError> {
    if *value < big(low) || *value > big(high) {
        return err(alloc::format!("{name} is out of range"));
    }
    Ok(())
}

fn distance_in(value: &BigInt) -> Result<(), GobboError> {
    if is_neg(value) || *value > big(MAX_LENGTH_PM) {
        return err("distance is out of range");
    }
    Ok(())
}

fn full_turn_mod(v: &BigInt) -> BigInt {
    let m = big(FULL_TURN);
    ((v % &m) + &m) % &m
}

fn azimuth_tilt_of(d: &Triple) -> Triple {
    let h2: BigInt = &d[0] * &d[0] + &d[1] * &d[1];
    let d2: BigInt = &h2 + &d[2] * &d[2];
    if is_zero(&d2) {
        return [big(0), big(0), big(0)];
    }
    let azimuth = if is_zero(&h2) { big(0) } else { full_turn_mod(&picodegrees(&angle_fx(&d[1], &-d[0].clone()))) };
    [azimuth, picodegrees(&angle_root_fx(&h2, &-d[2].clone())), isqrt(&d2)]
}

fn from_azimuth_tilt_of(azimuth: &BigInt, tilt: &BigInt, distance: &BigInt) -> Triple {
    let f = big(FX);
    let ff: BigInt = &f * &f;
    let (sa, ca) = sin_cos(&full_turn_mod(azimuth));
    let (st, ct) = sin_cos(tilt);
    [
        round_div(&-(distance * &st * &ca), &ff),
        round_div(&(distance * &st * &sa), &ff),
        round_div(&-(distance * &ct), &f),
    ]
}

fn heading_pitch_of(v: &Triple) -> Triple {
    let h2: BigInt = &v[0] * &v[0] + &v[1] * &v[1];
    let d2: BigInt = &h2 + &v[2] * &v[2];
    if is_zero(&d2) {
        return [big(0), big(0), big(0)];
    }
    let heading = if is_zero(&h2) { big(0) } else { full_turn_mod(&picodegrees(&angle_fx(&v[1], &v[0]))) };
    [heading, big(QUARTER_TURN) - picodegrees(&angle_root_fx(&h2, &-v[2].clone())), isqrt(&d2)]
}

fn from_heading_pitch_of(heading: &BigInt, pitch: &BigInt, distance: &BigInt) -> Triple {
    let f = big(FX);
    let ff: BigInt = &f * &f;
    let (sh, ch) = sin_cos(&full_turn_mod(heading));
    let (sp, cp) = sin_cos(pitch);
    [
        round_div(&(distance * &cp * &ch), &ff),
        round_div(&(distance * &cp * &sh), &ff),
        round_div(&-(distance * &sp), &f),
    ]
}

/// Gobbo Azimuth, Gobbo Tilt and distance of a displacement along the
/// Earth's axes (section 7): azimuth 0 up to 360 degrees and tilt 0 to 180
/// degrees in picodegrees, distance in whole picometres cut down.
pub fn azimuth_tilt(delta: &Triple) -> Result<Triple, GobboError> {
    lengths(delta)?;
    Ok(azimuth_tilt_of(delta))
}

/// The displacement along the Earth's axes with this Gobbo Azimuth, Gobbo
/// Tilt and distance (section 7).
pub fn from_azimuth_tilt(azimuth: &BigInt, tilt: &BigInt, distance: &BigInt) -> Result<Triple, GobboError> {
    angle_in("azimuth", azimuth, 0, FULL_TURN)?;
    angle_in("tilt", tilt, 0, HALF_TURN)?;
    distance_in(distance)?;
    Ok(from_azimuth_tilt_of(azimuth, tilt, distance))
}

/// Heading, pitch and distance of a displacement given as North, East and
/// Down (section 8): heading 0 up to 360 degrees from North toward East,
/// pitch -90 to 90 degrees up from level, both in picodegrees.
pub fn heading_pitch(ned: &Triple) -> Result<Triple, GobboError> {
    lengths(ned)?;
    Ok(heading_pitch_of(ned))
}

/// The North, East and Down of a displacement with this heading, pitch and
/// distance (section 8).
pub fn from_heading_pitch(heading: &BigInt, pitch: &BigInt, distance: &BigInt) -> Result<Triple, GobboError> {
    angle_in("heading", heading, 0, FULL_TURN)?;
    angle_in("pitch", pitch, -QUARTER_TURN, QUARTER_TURN)?;
    distance_in(distance)?;
    Ok(from_heading_pitch_of(heading, pitch, distance))
}

/// A heading and pitch at the point, as Gobbo Azimuth and Gobbo Tilt
/// (section 9). With `kind` `"drone"` the heading is from true north; with
/// `"gobbo"` it is from the N-Line.
pub fn heading_to_gobbo(p: &Triple, heading: &BigInt, pitch: &BigInt, kind: &str) -> Result<(BigInt, BigInt), GobboError> {
    let f = direction_frame(p, kind)?;
    angle_in("heading", heading, 0, FULL_TURN)?;
    angle_in("pitch", pitch, -QUARTER_TURN, QUARTER_TURN)?;
    let [azimuth, tilt, _] = azimuth_tilt_of(&from_ned_in(&f, &from_heading_pitch_of(heading, pitch, &big(FX))));
    Ok((azimuth, tilt))
}

/// A Gobbo Azimuth and Gobbo Tilt, as the heading and pitch at the point
/// (section 9). With `kind` `"drone"` the heading is from true north; with
/// `"gobbo"` it is from the N-Line.
pub fn gobbo_to_heading(p: &Triple, azimuth: &BigInt, tilt: &BigInt, kind: &str) -> Result<(BigInt, BigInt), GobboError> {
    let f = direction_frame(p, kind)?;
    angle_in("azimuth", azimuth, 0, FULL_TURN)?;
    angle_in("tilt", tilt, 0, HALF_TURN)?;
    let [heading, pitch, _] = heading_pitch_of(&to_ned_in(&f, &from_azimuth_tilt_of(azimuth, tilt, &big(FX))));
    Ok((heading, pitch))
}

// ---- places (section 1) ----

/// The centre of a Gobbo Voxel in whole picometres from the Earth's centre.
pub fn point_of_voxel(path_int: &BigInt, depth: i64) -> Result<Triple, GobboError> {
    if !(0..=60).contains(&depth) {
        return err("depth must be a whole number from 0 to 60");
    }
    if is_neg(path_int) || !is_zero(&(path_int >> ((3 * depth) as usize))) {
        return err("pathInt does not fit the depth");
    }
    let c = voxel_center_ecef_pm(path_int, depth as u32);
    Ok([c.x, c.y, c.z])
}

/// A stated latitude, longitude and height in whole picometres from the
/// Earth's centre. The height is metres above the WGS 84 ellipsoid; `None`
/// puts the point on the ellipsoid. Out of range values are refused, as the
/// size line refuses them.
pub fn point_of_position(lat: f64, lon: f64, alt: Option<f64>) -> Result<Triple, GobboError> {
    let [gx, gy, gz] = grid_pm_3(lat, lon, alt.unwrap_or(0.0))?;
    let off = big(MAX_POINT_PM);
    Ok([gx - &off, gy - &off, gz - off])
}
