// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

//! The Gobbo 9D Voxel Datum: latitude, longitude and altitude to the Gobbo
//! Voxel address (`spec/GOBBO_DATUM_V2_EXACT_TRANSFORM.md`).
//!
//! Everything that decides an address is integer arithmetic at a fixed scale
//! of 10^30, so the same input gives the same Gobbo Voxel on every machine.
//! The float helpers at the end (ECEF metres, the GHN frame, Gobbo Azimuth
//! and Tilt, the segment walk) are for display and vectors and never decide
//! an address.

use crate::fmath;
use crate::{err, GobboError};
use alloc::format;
use alloc::string::String;
use alloc::vec;
use alloc::vec::Vec;
use num_bigint::{BigInt, Sign};
use sha2::{Digest, Sha256};

/// Deepest level of the Gobbo Voxel tree.
pub const MAX_DEPTH: u32 = 60;
/// Edge of the root Gobbo Voxel in metres.
pub const ROOT_METERS: f64 = 1_000_000_000.0;
/// Offset from ECEF to Gobbo coordinates in metres (the root centre).
pub const CENTER_METERS: f64 = ROOT_METERS / 2.0;

#[cfg(test)]
const PI_STRING: &str = "3.141592653589793238462643383279502884197";
#[cfg(test)]
const WGS84_A_STRING: &str = "6378137";
#[cfg(test)]
const WGS84_B_STRING: &str = "6356752.314245";

fn big(v: i64) -> BigInt {
    BigInt::from(v)
}

fn pow10(n: u32) -> BigInt {
    big(10).pow(n)
}

fn is_neg(v: &BigInt) -> bool {
    v.sign() == Sign::Minus
}

fn is_zero(v: &BigInt) -> bool {
    v.sign() == Sign::NoSign
}

/// Floor division, `d > 0`.
pub fn floor_div(n: &BigInt, d: &BigInt) -> BigInt {
    let q = n / d;
    if is_neg(n) && !is_zero(&(n % d)) {
        q - 1
    } else {
        q
    }
}

/// The one rounding rule: `floor((2n + d) / (2d))`, `d > 0`. Ties go up.
pub fn round_div(n: &BigInt, d: &BigInt) -> BigInt {
    floor_div(&(n * 2 + d), &(d * 2))
}

/// Ceiling division, `d > 0`.
pub fn ceil_div(n: &BigInt, d: &BigInt) -> BigInt {
    floor_div(&(n + d - 1), d)
}

struct Consts {
    fx: BigInt,
    fx_per_pm: BigInt,
    pi: BigInt,
    half_pi: BigInt,
    a: BigInt,
    e2: BigInt,
    one_minus_e2: BigInt,
    root_pm: BigInt,
    offset_pm: BigInt,
}

// The constants at the 10^30 scale, as integers. `consts_from_strings` (a
// test) derives each one from the decimal strings above and checks it.
pub(crate) const FX: i128 = 1_000_000_000_000_000_000_000_000_000_000;
pub(crate) const PI_FX: i128 = 3_141_592_653_589_793_238_462_643_383_280;
pub(crate) const HALF_PI_FX: i128 = 1_570_796_326_794_896_619_231_321_691_640;
const A_FX: i128 = 6_378_137_000_000_000_000_000_000_000_000_000_000;
pub(crate) const E2_FX: i128 = 6_694_379_990_197_413_546_781_985_667;

fn build_consts() -> Consts {
    Consts {
        fx: BigInt::from(FX),
        fx_per_pm: pow10(18),
        pi: BigInt::from(PI_FX),
        half_pi: BigInt::from(HALF_PI_FX),
        a: BigInt::from(A_FX),
        e2: BigInt::from(E2_FX),
        one_minus_e2: BigInt::from(FX - E2_FX),
        root_pm: pow10(21),
        offset_pm: big(5) * pow10(20),
    }
}

/// Built once and kept where the standard library is present.
#[cfg(feature = "std")]
fn consts() -> &'static Consts {
    static C: std::sync::OnceLock<Consts> = std::sync::OnceLock::new();
    C.get_or_init(build_consts)
}

/// Small boards: no shared state, so the constants are built when asked for.
#[cfg(not(feature = "std"))]
fn consts() -> Consts {
    build_consts()
}

fn mul_fx(a: &BigInt, b: &BigInt) -> BigInt {
    round_div(&(a * b), &BigInt::from(FX))
}

/// Parse a plain decimal string (`-123.456`, `42`) to the 10^30 scale.
pub fn parse_decimal_to_fx(s: &str) -> Result<BigInt, GobboError> {
    let t = s.trim();
    let (neg, body) = match t.as_bytes().first() {
        Some(b'-') => (true, &t[1..]),
        Some(b'+') => (false, &t[1..]),
        _ => (false, t),
    };
    let (int_part, frac) = match body.split_once('.') {
        Some((i, f)) => (i, f),
        None => (body, ""),
    };
    let digits = |p: &str| !p.is_empty() && p.bytes().all(|b| b.is_ascii_digit());
    if !digits(int_part) || (body.contains('.') && !digits(frac)) {
        return err(format!("invalid decimal string \"{s}\""));
    }
    let unscaled: BigInt = format!("{int_part}{frac}").parse().map_err(|_| GobboError("invalid decimal".into()))?;
    let f = frac.len() as u32;
    let magnitude = if f <= 30 { unscaled * pow10(30 - f) } else { round_div(&unscaled, &pow10(f - 30)) };
    Ok(if neg { -magnitude } else { magnitude })
}

/// A float64 to the 10^30 scale, exactly (one rounding, only for negative
/// binary exponents).
pub fn float64_to_fx(v: f64) -> Result<BigInt, GobboError> {
    if !v.is_finite() {
        return err(format!("non-finite input {v}"));
    }
    if v == 0.0 {
        return Ok(big(0));
    }
    let bits = v.to_bits();
    let raw_exp = ((bits >> 52) & 0x7ff) as i32;
    let frac = bits & 0x000f_ffff_ffff_ffff;
    let (mantissa, e) = if raw_exp == 0 { (frac, -1074) } else { (frac | (1u64 << 52), raw_exp - 1075) };
    let m = BigInt::from(mantissa) * &consts().fx;
    let magnitude = if e >= 0 { m << (e as usize) } else { round_div(&m, &(big(1) << ((-e) as usize))) };
    Ok(if bits >> 63 == 1 { -magnitude } else { magnitude })
}

/// 10^30-scale metres to integer picometres.
pub fn fx_to_pm(fx: &BigInt) -> BigInt {
    round_div(fx, &consts().fx_per_pm)
}

/// Float64 metres to integer picometres.
pub fn ecef_float_to_pm(v: f64) -> Result<BigInt, GobboError> {
    Ok(fx_to_pm(&float64_to_fx(v)?))
}

pub(crate) fn isqrt(n: &BigInt) -> BigInt {
    if *n < big(2) {
        return n.clone();
    }
    let bits = n.bits();
    let mut x = big(1) << (((bits + 1) / 2) as usize);
    loop {
        let next: BigInt = (&x + n / &x) >> 1usize;
        if next >= x {
            return x;
        }
        x = next;
    }
}

fn sin_taylor(x: &BigInt) -> BigInt {
    let x2 = mul_fx(x, x);
    let mut t = x.clone();
    let mut sum = x.clone();
    let mut k: i64 = 1;
    while !is_zero(&t) {
        t = mul_fx(&t, &x2);
        t = round_div(&t, &big(2 * k * (2 * k + 1)));
        t = -t;
        sum += &t;
        k += 1;
    }
    sum
}

fn cos_taylor(x: &BigInt) -> BigInt {
    let x2 = mul_fx(x, x);
    let mut t = BigInt::from(FX);
    let mut sum = t.clone();
    let mut k: i64 = 1;
    loop {
        t = mul_fx(&t, &x2);
        t = round_div(&t, &big((2 * k - 1) * (2 * k)));
        t = -t;
        if is_zero(&t) {
            return sum;
        }
        sum += &t;
        k += 1;
    }
}

fn reduce_angle(rad: &BigInt) -> (BigInt, u8) {
    let half_pi = &consts().half_pi;
    let k = round_div(rad, half_pi);
    let r = rad - &k * half_pi;
    let q: BigInt = ((&k % 4) + 4) % 4;
    (r, u8::try_from(&q).expect("quadrant"))
}

pub(crate) fn sin_fx(rad: &BigInt) -> BigInt {
    let (r, q) = reduce_angle(rad);
    match q {
        0 => sin_taylor(&r),
        1 => cos_taylor(&r),
        2 => -sin_taylor(&r),
        _ => -cos_taylor(&r),
    }
}

pub(crate) fn cos_fx(rad: &BigInt) -> BigInt {
    let (r, q) = reduce_angle(rad);
    match q {
        0 => cos_taylor(&r),
        1 => -sin_taylor(&r),
        2 => -cos_taylor(&r),
        _ => sin_taylor(&r),
    }
}

/// Every intermediate of the latitude, longitude, altitude to ECEF steps,
/// at the 10^30 scale. The conformance pack pins each one.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct EcefFxTrace {
    pub phi_fx: BigInt,
    pub lambda_fx: BigInt,
    pub sin_phi_fx: BigInt,
    pub cos_phi_fx: BigInt,
    pub sin_lambda_fx: BigInt,
    pub cos_lambda_fx: BigInt,
    pub w_fx: BigInt,
    pub n_fx: BigInt,
    pub n_reduced_fx: BigInt,
    pub x_fx: BigInt,
    pub y_fx: BigInt,
    pub z_fx: BigInt,
}

/// Latitude and longitude in degrees and altitude in metres (all at the
/// 10^30 scale) to ECEF, in the frozen order of operations.
pub fn lla_to_ecef_fx_trace(lat_fx: &BigInt, lon_fx: &BigInt, alt_fx: &BigInt) -> EcefFxTrace {
    let c = consts();
    let d90 = big(90) * &c.fx;
    let d180 = big(180) * &c.fx;
    let d360 = big(360) * &c.fx;
    let lat = if *lat_fx < -&d90 { -&d90 } else if *lat_fx > d90 { d90.clone() } else { lat_fx.clone() };
    let mut n = (lon_fx + &d180) % &d360;
    if is_neg(&n) {
        n += &d360;
    }
    let lon = n - &d180;
    let phi = round_div(&(&lat * &c.pi), &d180);
    let lambda = round_div(&(&lon * &c.pi), &d180);
    let s = sin_fx(&phi);
    let co = cos_fx(&phi);
    let sin_lambda = sin_fx(&lambda);
    let cos_lambda = cos_fx(&lambda);
    let t = &c.fx - mul_fx(&c.e2, &mul_fx(&s, &s));
    let w = isqrt(&(&t * &c.fx));
    let nn = round_div(&(&c.a * &c.fx), &w);
    let n_plus_alt = &nn + alt_fx;
    let x = mul_fx(&mul_fx(&n_plus_alt, &co), &cos_lambda);
    let y = mul_fx(&mul_fx(&n_plus_alt, &co), &sin_lambda);
    let n_reduced = mul_fx(&nn, &c.one_minus_e2);
    let z = mul_fx(&(&n_reduced + alt_fx), &s);
    EcefFxTrace {
        phi_fx: phi,
        lambda_fx: lambda,
        sin_phi_fx: s,
        cos_phi_fx: co,
        sin_lambda_fx: sin_lambda,
        cos_lambda_fx: cos_lambda,
        w_fx: w,
        n_fx: nn,
        n_reduced_fx: n_reduced,
        x_fx: x,
        y_fx: y,
        z_fx: z,
    }
}

/// A point in ECEF, integer picometres.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct EcefPm {
    pub x: BigInt,
    pub y: BigInt,
    pub z: BigInt,
}

/// Latitude and longitude in degrees and altitude in metres to ECEF integer
/// picometres. This is the transform that decides the Gobbo Voxel.
pub fn lla_to_ecef_pm(lat: f64, lon: f64, alt: f64) -> Result<EcefPm, GobboError> {
    let t = lla_to_ecef_fx_trace(&float64_to_fx(lat)?, &float64_to_fx(lon)?, &float64_to_fx(alt)?);
    Ok(EcefPm { x: fx_to_pm(&t.x_fx), y: fx_to_pm(&t.y_fx), z: fx_to_pm(&t.z_fx) })
}

pub(crate) fn gobbo_pm(p: &EcefPm) -> Result<[BigInt; 3], GobboError> {
    let c = consts();
    let g = [&c.offset_pm + &p.x, &c.offset_pm + &p.y, &c.offset_pm + &p.z];
    if g.iter().any(|v| is_neg(v) || *v >= c.root_pm) {
        return err("Point outside the root Gobbo Voxel");
    }
    Ok(g)
}

fn axis_index(g: &BigInt, depth: u32) -> BigInt {
    let total = big(1) << (depth as usize);
    let ix = floor_div(&(g * &total), &consts().root_pm);
    if is_neg(&ix) {
        big(0)
    } else if ix >= total {
        total - 1
    } else {
        ix
    }
}

fn min_pm(index: &BigInt, depth: u32) -> BigInt {
    ceil_div(&(index * &consts().root_pm), &(big(1) << (depth as usize)))
}

/// The integer path of grid cell `(ix, iy, iz)` at `depth`.
pub fn path_int_from_grid_cell(ix: &BigInt, iy: &BigInt, iz: &BigInt, depth: u32) -> BigInt {
    let mut path = big(0);
    for level in (0..depth as u64).rev() {
        let mut label = 0u8;
        if ix.bit(level) {
            label += 4;
        }
        if iy.bit(level) {
            label += 2;
        }
        if iz.bit(level) {
            label += 1;
        }
        path = path * 8 + label;
    }
    path
}

fn grid_cell_from_path_int(path_int: &BigInt, depth: u32) -> [BigInt; 3] {
    let mut cell = [big(0), big(0), big(0)];
    for level in (0..depth as u64).rev() {
        for (axis, item) in cell.iter_mut().enumerate() {
            *item = &*item * 2 + u8::from(path_int.bit(level * 3 + (2 - axis as u64)));
        }
    }
    cell
}

pub(crate) fn path_int_from_gobbo_pm(g: &[BigInt; 3], depth: u32) -> BigInt {
    let d = depth.min(MAX_DEPTH);
    path_int_from_grid_cell(&axis_index(&g[0], d), &axis_index(&g[1], d), &axis_index(&g[2], d), d)
}

/// The integer path of the Gobbo Voxel at `depth` that holds an ECEF point
/// given in integer picometres.
pub fn path_int_from_ecef_pm(p: &EcefPm, depth: u32) -> Result<BigInt, GobboError> {
    Ok(path_int_from_gobbo_pm(&gobbo_pm(p)?, depth))
}

/// A Gobbo Voxel address: the integer path and its depth, always together.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Voxel {
    pub path_int: BigInt,
    pub depth: u32,
}

impl Voxel {
    /// The path as octal digits, one per level, left-padded to the depth.
    pub fn path_oct(&self) -> String {
        path_int_to_path_oct(&self.path_int, self.depth).unwrap_or_default()
    }
}

/// The Gobbo Voxel at `depth` (0 to 60) that holds a point.
pub fn compute_gobbo(lat: f64, lon: f64, alt: f64, depth: u32) -> Result<Voxel, GobboError> {
    let g = gobbo_pm(&lla_to_ecef_pm(lat, lon, alt)?)?;
    let d = depth.min(MAX_DEPTH);
    Ok(Voxel { path_int: path_int_from_gobbo_pm(&g, d), depth: d })
}

fn margin_radius_pm(precision_m: f64) -> BigInt {
    let safe = if precision_m.is_finite() { if precision_m > 0.001 { precision_m } else { 0.001 } } else { 5.0 };
    let p_fx = float64_to_fx(safe).expect("finite");
    ceil_div(&(p_fx * 23), &(&consts().fx_per_pm * 20))
}

fn choose_depth(g: &[BigInt; 3], precision_m: f64) -> u32 {
    let root = &consts().root_pm;
    let r = margin_radius_pm(precision_m);
    let mut start: i32 = -1;
    let mut needs: BigInt = &r * 2;
    while start < MAX_DEPTH as i32 && needs <= *root {
        start += 1;
        needs <<= 1usize;
    }
    let mut depth = start;
    while depth >= 0 {
        let total = big(1) << (depth as usize);
        if g.iter().all(|p| floor_div(&((p - &r) * &total), root) == floor_div(&((p + &r) * &total), root)) {
            return depth as u32;
        }
        depth -= 1;
    }
    0
}

/// The deepest Gobbo Voxel that fully holds a sphere of radius
/// `precision_m` metres (with the 1.15 margin) around a point.
pub fn compute_gobbo_high(lat: f64, lon: f64, alt: f64, precision_m: f64) -> Result<Voxel, GobboError> {
    let g = gobbo_pm(&lla_to_ecef_pm(lat, lon, alt)?)?;
    let depth = choose_depth(&g, precision_m);
    Ok(Voxel { path_int: path_int_from_gobbo_pm(&g, depth), depth })
}

/// Integer path to octal digits, left-padded to `depth`. Refuses a path
/// that cannot be a Gobbo Voxel at that depth.
pub fn path_int_to_path_oct(path_int: &BigInt, depth: u32) -> Result<String, GobboError> {
    if is_neg(path_int) {
        return err("pathInt must be >= 0");
    }
    let s = if is_zero(path_int) { String::new() } else { path_int.to_str_radix(8) };
    if depth == 0 {
        return if s.is_empty() { Ok("0".into()) } else { err("pathInt is not the root") };
    }
    if s.len() > depth as usize {
        return err(format!("pathInt has {} octal digits but depth is {depth}", s.len()));
    }
    Ok(format!("{}{s}", "0".repeat(depth as usize - s.len())))
}

/// Octal digits to the integer path. Refuses any character outside 0 to 7.
pub fn path_oct_to_path_int(path_oct: &str) -> Result<BigInt, GobboError> {
    if path_oct.is_empty() {
        return Ok(big(0));
    }
    BigInt::parse_bytes(path_oct.as_bytes(), 8)
        .filter(|_| path_oct.bytes().all(|b| (b'0'..=b'7').contains(&b)))
        .ok_or_else(|| GobboError(format!("pathOct \"{path_oct}\" contains non-octal characters")))
}

/// Exact bounds of a Gobbo Voxel in Gobbo picometres: lowest value inside
/// on each axis, and the first value outside.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct BoundsPm {
    pub min: [BigInt; 3],
    pub max: [BigInt; 3],
}

pub fn voxel_bounds_pm(path_int: &BigInt, depth: u32) -> BoundsPm {
    if depth == 0 {
        let root = consts().root_pm.clone();
        return BoundsPm { min: [big(0), big(0), big(0)], max: [root.clone(), root.clone(), root] };
    }
    let cell = grid_cell_from_path_int(path_int, depth);
    BoundsPm {
        min: [min_pm(&cell[0], depth), min_pm(&cell[1], depth), min_pm(&cell[2], depth)],
        max: [min_pm(&(&cell[0] + 1), depth), min_pm(&(&cell[1] + 1), depth), min_pm(&(&cell[2] + 1), depth)],
    }
}

/// The centre of a Gobbo Voxel in ECEF integer picometres: the point inside
/// it where its eight children meet.
pub fn voxel_center_ecef_pm(path_int: &BigInt, depth: u32) -> EcefPm {
    if depth == 0 {
        return EcefPm { x: big(0), y: big(0), z: big(0) };
    }
    let child: BigInt = path_int * 8 + 7;
    let cell = grid_cell_from_path_int(&child, depth + 1);
    let off = &consts().offset_pm;
    EcefPm {
        x: min_pm(&cell[0], depth + 1) - off,
        y: min_pm(&cell[1], depth + 1) - off,
        z: min_pm(&cell[2], depth + 1) - off,
    }
}

fn big_to_f64(v: &BigInt) -> f64 {
    // Only used on values below 2^53.
    i64::try_from(v).expect("fits") as f64
}

fn grid_index_to_meters(index: &BigInt, depth: u32) -> f64 {
    let cell = ROOT_METERS / fmath::pow2(depth);
    let low: BigInt = index & big(4095);
    let high: BigInt = index >> 12usize;
    big_to_f64(&high) * (cell * 4096.0) + big_to_f64(&low) * cell
}

/// Bounds of a Gobbo Voxel in Gobbo metres as float64, for display:
/// `[min_x, max_x, min_y, max_y, min_z, max_z]`.
pub fn voxel_bounds_m(path_int: &BigInt, depth: u32) -> [f64; 6] {
    if depth == 0 {
        return [0.0, ROOT_METERS, 0.0, ROOT_METERS, 0.0, ROOT_METERS];
    }
    let c = grid_cell_from_path_int(path_int, depth);
    let mut out = [0.0; 6];
    for axis in 0..3 {
        out[axis * 2] = grid_index_to_meters(&c[axis], depth);
        out[axis * 2 + 1] = grid_index_to_meters(&(&c[axis] + 1), depth);
    }
    out
}

// ---------------------------------------------------------------------------
// Float helpers: display and vectors only
// ---------------------------------------------------------------------------

/// Latitude, longitude, altitude to ECEF metres in float64. For display and
/// vectors; the address comes from [`lla_to_ecef_pm`].
pub fn lla_to_ecef(lat: f64, lon: f64, alt: f64) -> [f64; 3] {
    const A: f64 = 6378137.0;
    const B: f64 = 6356752.314245;
    let e2 = 1.0 - (B * B) / (A * A);
    let lat = fmath::clamp(lat, -90.0, 90.0);
    let mut n = fmath::fmod(lon + 180.0, 360.0);
    if n < 0.0 {
        n += 360.0;
    }
    let lon = n - 180.0;
    let phi = lat * core::f64::consts::PI / 180.0;
    let lambda = lon * core::f64::consts::PI / 180.0;
    let (s, c) = (fmath::sin(phi), fmath::cos(phi));
    let nn = A / fmath::sqrt(1.0 - e2 * s * s);
    [(nn + alt) * c * fmath::cos(lambda), (nn + alt) * c * fmath::sin(lambda), (nn * (1.0 - e2) + alt) * s]
}

/// ECEF metres to latitude and longitude in degrees and altitude in metres
/// above the ellipsoid, in float64. For display; it never decides an address.
pub fn ecef_to_lla(x: f64, y: f64, z: f64) -> [f64; 3] {
    const A: f64 = 6378137.0;
    const B: f64 = 6356752.314245;
    let e2 = 1.0 - (B * B) / (A * A);
    let p = fmath::sqrt(x * x + y * y);
    let lon = fmath::atan2(y, x);
    let mut lat = fmath::atan2(z, p * (1.0 - e2));
    let mut alt = 0.0;
    for _ in 0..50 {
        let (s, c) = (fmath::sin(lat), fmath::cos(lat));
        let w = fmath::sqrt(1.0 - e2 * s * s);
        let n = A / w;
        alt = p * c + z * s - A * w;
        let next = fmath::atan2(z, p * (1.0 - e2 * n / (n + alt)));
        if next == lat {
            break;
        }
        lat = next;
    }
    let deg = 180.0 / core::f64::consts::PI;
    [lat * deg, lon * deg, if alt == 0.0 { 0.0 } else { alt }]
}

fn pm_to_meters(pm: &BigInt) -> f64 {
    let unit = pow10(12);
    // Both parts are below 2^53; the quotient truncates toward zero.
    big_to_f64(&(pm / &unit)) + big_to_f64(&(pm % &unit)) / 1e12
}

/// The centre of a Gobbo Voxel as latitude and longitude in degrees and
/// altitude in metres: the way back from a Gobbo Voxel to a place. The
/// centre is exact in picometres ([`voxel_center_ecef_pm`]); the last step
/// to degrees is float64, for display.
pub fn voxel_center_lla(path_int: &BigInt, depth: u32) -> [f64; 3] {
    let c = voxel_center_ecef_pm(path_int, depth);
    ecef_to_lla(pm_to_meters(&c.x), pm_to_meters(&c.y), pm_to_meters(&c.z))
}

/// ECEF metres to Gobbo metres. Refuses a point outside the root Gobbo Voxel.
pub fn ecef_to_gobbo(x: f64, y: f64, z: f64) -> Result<[f64; 3], GobboError> {
    let g = [CENTER_METERS + x, CENTER_METERS + y, CENTER_METERS + z];
    if g.iter().any(|v| *v < 0.0 || *v >= ROOT_METERS) {
        return err("Point outside the root Gobbo Voxel");
    }
    Ok(g)
}

/// The local GHN frame at an ECEF point: unit vectors north (N-Line), east
/// and down (G-Line, toward the Earth's centre).
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct GhnBasis {
    pub north: [f64; 3],
    pub east: [f64; 3],
    pub down: [f64; 3],
}

pub fn ghn_basis_from_ecef(x: f64, y: f64, z: f64) -> GhnBasis {
    let r = fmath::sqrt(x * x + y * y + z * z);
    if r < 1e-10 {
        return GhnBasis { north: [0.0, 0.0, 1.0], east: [0.0, 1.0, 0.0], down: [0.0, 0.0, -1.0] };
    }
    let up = [x / r, y / r, z / r];
    let down = [-up[0], -up[1], -up[2]];
    let dot = up[2];
    let mut north = [0.0 - dot * up[0], 0.0 - dot * up[1], 1.0 - dot * up[2]];
    let mag = |v: &[f64; 3]| fmath::sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
    let mut n_mag = mag(&north);
    if n_mag < 1e-10 {
        let dot_y = up[1];
        north = [0.0 - dot_y * up[0], 1.0 - dot_y * up[1], 0.0 - dot_y * up[2]];
        n_mag = mag(&north);
        if up[2] < 0.0 {
            north = [-north[0], -north[1], -north[2]];
        }
    }
    north = [north[0] / n_mag, north[1] / n_mag, north[2] / n_mag];
    let east = [
        down[1] * north[2] - down[2] * north[1],
        down[2] * north[0] - down[0] * north[2],
        down[0] * north[1] - down[1] * north[0],
    ];
    let e_mag = mag(&east);
    GhnBasis { north, east: [east[0] / e_mag, east[1] / e_mag, east[2] / e_mag], down }
}

/// Gobbo Azimuth (traverse), Gobbo Tilt and distance of an ECEF offset.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct TwoTd {
    pub traverse_deg: f64,
    pub tilt_deg: f64,
    pub distance_m: f64,
}

/// Traverse is the angle in the X-Y plane from -X (0 to 360 degrees); tilt
/// is the angle from -Z toward +Z (0 to 180 degrees).
pub fn ecef_offset_to_two_td(dx: f64, dy: f64, dz: f64) -> TwoTd {
    let d = fmath::sqrt(dx * dx + dy * dy + dz * dz);
    if d < 1e-10 {
        return TwoTd { traverse_deg: 0.0, tilt_deg: 0.0, distance_m: 0.0 };
    }
    let tilt_deg = fmath::acos(fmath::clamp(-dz / d, -1.0, 1.0)) * 180.0 / core::f64::consts::PI;
    let h = fmath::sqrt(dx * dx + dy * dy);
    let mut traverse_deg = 0.0;
    if h >= 1e-10 {
        traverse_deg = fmath::atan2(dy, -dx) * 180.0 / core::f64::consts::PI;
        if traverse_deg < 0.0 {
            traverse_deg += 360.0;
        }
    }
    TwoTd { traverse_deg, tilt_deg, distance_m: d }
}

/// The ordered Gobbo Voxels (integer paths at `depth`, 1 to 60) that the
/// straight ECEF segment from `start` to `end` passes through.
pub fn traverse_voxels_between_ecef(start: [f64; 3], end: [f64; 3], depth: u32) -> Result<Vec<BigInt>, GobboError> {
    if !(1..=MAX_DEPTH).contains(&depth) {
        return err("depth must be 1-60");
    }
    const EPS: f64 = 1e-9;
    let g0 = ecef_to_gobbo(start[0], start[1], start[2])?;
    let g1 = ecef_to_gobbo(end[0], end[1], end[2])?;
    let d = [g1[0] - g0[0], g1[1] - g0[1], g1[2] - g0[2]];
    let n = fmath::pow2(depth);
    let h = ROOT_METERS / n;
    let off = &consts().offset_pm;
    let mut idx = [0f64; 3];
    for a in 0..3 {
        idx[a] = big_to_f64(&axis_index(&(ecef_float_to_pm(start[a])? + off), depth));
    }
    let cell = |i: &[f64; 3]| {
        path_int_from_grid_cell(&BigInt::from(i[0] as u64), &BigInt::from(i[1] as u64), &BigInt::from(i[2] as u64), depth)
    };
    if d.iter().all(|v| fmath::abs(*v) < EPS) {
        return Ok(vec![cell(&idx)]);
    }
    let mut step = [0f64; 3];
    let mut t_max = [f64::INFINITY; 3];
    let mut t_delta = [f64::INFINITY; 3];
    for a in 0..3 {
        step[a] = if d[a] > EPS { 1.0 } else if d[a] < -EPS { -1.0 } else { 0.0 };
        if fmath::abs(d[a]) > EPS {
            t_delta[a] = h / fmath::abs(d[a]);
        }
        if step[a] > 0.0 {
            t_max[a] = ((idx[a] + 1.0) * h - g0[a]) / d[a];
        } else if step[a] < 0.0 {
            t_max[a] = (idx[a] * h - g0[a]) / d[a];
        }
    }
    let mut out = Vec::new();
    let mut t = 0.0f64;
    let max_steps = n * 4.0 + 32.0;
    let mut iter = 0.0;
    while iter < max_steps {
        iter += 1.0;
        if idx.iter().any(|i| *i < 0.0 || *i >= n) {
            break;
        }
        let t_next = t_max[0].min(t_max[1]).min(t_max[2]).min(1.0);
        if t_next > t + EPS {
            out.push(cell(&idx));
        }
        if t_next >= 1.0 - EPS {
            break;
        }
        t = t_next;
        for a in 0..3 {
            if fmath::abs(t_max[a] - t_next) <= EPS * (1.0 + fmath::abs(t_next)) && step[a] != 0.0 {
                idx[a] += step[a];
                t_max[a] += t_delta[a];
            }
        }
    }
    Ok(out)
}

/// The retired `stampv:1` canonical string. Kept only to check the ids of
/// STAMPs minted before `stampv:2`; never mint with it.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct CanonicalV1Input {
    pub path_oct: Option<String>,
    pub path_int: String,
    pub depth: i64,
    pub temporal: String,
    pub assignment: String,
    pub metric: String,
    pub point: String,
    pub point_value: Option<String>,
    pub lat: Option<f64>,
    pub lon: Option<f64>,
    pub alt: Option<f64>,
    pub source: String,
    pub created_at_ms: i64,
}

pub fn to_canonical_string_v1(s: &CanonicalV1Input) -> Result<String, GobboError> {
    let num = |v: Option<f64>| v.map(crate::js_number_string).transpose().map(Option::unwrap_or_default);
    Ok([
        format!("datumId:{}", crate::DATUM_ID),
        format!("pathOct:{}", s.path_oct.clone().unwrap_or_default()),
        format!("pathInt:{}", s.path_int),
        format!("depth:{}", s.depth),
        format!("temporal:{}", s.temporal),
        format!("assignment:{}", s.assignment),
        format!("metric:{}", s.metric),
        format!("point:{}", s.point),
        format!("pointValue:{}", s.point_value.clone().unwrap_or_default()),
        format!("lat:{}", num(s.lat)?),
        format!("lon:{}", num(s.lon)?),
        format!("alt:{}", num(s.alt)?),
        format!("source:{}", s.source),
        format!("createdAt:{}", s.created_at_ms),
    ]
    .join("\n"))
}

pub fn stamp_id_v1(s: &CanonicalV1Input) -> Result<String, GobboError> {
    let digest = Sha256::digest(to_canonical_string_v1(s)?.as_bytes());
    Ok(digest.iter().map(|b| format!("{b:02x}")).collect())
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The integer constants are the decimal strings of the specification.
    #[test]
    fn consts_from_strings() {
        let fx = pow10(30);
        let pi = parse_decimal_to_fx(PI_STRING).unwrap();
        let a = parse_decimal_to_fx(WGS84_A_STRING).unwrap();
        let b = parse_decimal_to_fx(WGS84_B_STRING).unwrap();
        let e2 = &fx - round_div(&(&b * &b), &round_div(&(&a * &a), &fx));
        assert_eq!(fx, BigInt::from(FX));
        assert_eq!(round_div(&pi, &big(2)), BigInt::from(HALF_PI_FX));
        assert_eq!(pi, BigInt::from(PI_FX));
        assert_eq!(a, BigInt::from(A_FX));
        assert_eq!(e2, BigInt::from(E2_FX));
    }
}
