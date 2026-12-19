// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

//! The size line: identity epoch 4, `stampv:4`, `factv:2`, `stampvec:2`.
//!
//! Normative text: `spec/STAMP_LINE_4.md`. Nothing here changes an earlier
//! line. Every function gives the one answer the standard defines or returns
//! an error; none substitutes a default.

use crate::canonical::{compute_stamp_id, js_number_string, line, DATUM_ID};
use crate::datum::{fx_to_pm, gobbo_pm, lla_to_ecef_fx_trace, path_int_from_gobbo_pm, round_div, EcefPm};
use crate::line3::{
    error_radius_pm, format_address, grid_pm_3, voxel_contains, LINE3_FACT_KINDS, LINE3_MAX_DEPTH, MAX_TIME_MS,
    NOT_STATED,
};
use crate::{err, GobboError};
use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;
use num_bigint::BigInt;

pub const STAMP_LINE_4: &str = "stampv:4";
pub const FACT_LINE_2: &str = "factv:2";
pub const VECTOR_LINE_2: &str = "stampvec:2";
/// Index of the time level in the vector (`stampvec:2`).
pub const VECTOR_TIME_LEVEL_INDEX: usize = 27;

fn pow10(n: u32) -> BigInt {
    BigInt::from(10u32).pow(n)
}

// ---- Decimal text (section 3) ----

/// A number written as decimal text, at the 10^30 scale (3.1).
pub fn decimal_fx(text: &str) -> Result<BigInt, GobboError> {
    let bad = || GobboError("not a decimal number as this line reads it".into());
    let t = text.trim_matches(' ').as_bytes();
    if t.is_empty() || t.len() > 64 {
        return Err(bad());
    }
    let mut i = 0;
    let negative = t[0] == b'-';
    if t[0] == b'+' || t[0] == b'-' {
        i = 1;
    }
    let digits_from = |from: usize| -> usize {
        let mut k = from;
        while k < t.len() && t[k].is_ascii_digit() {
            k += 1;
        }
        k
    };
    let whole_end = digits_from(i);
    let whole = &t[i..whole_end];
    i = whole_end;
    let mut frac: &[u8] = &[];
    if i < t.len() && t[i] == b'.' {
        let frac_end = digits_from(i + 1);
        frac = &t[i + 1..frac_end];
        i = frac_end;
    }
    if whole.is_empty() && frac.is_empty() {
        return Err(bad());
    }
    let mut exp: i64 = 0;
    if i < t.len() && (t[i] == b'e' || t[i] == b'E') {
        i += 1;
        let exp_negative = i < t.len() && t[i] == b'-';
        if i < t.len() && (t[i] == b'+' || t[i] == b'-') {
            i += 1;
        }
        let exp_end = digits_from(i);
        if exp_end == i {
            return Err(bad());
        }
        for b in &t[i..exp_end] {
            exp = (exp * 10 + (b - b'0') as i64).min(1000);
        }
        if exp_negative {
            exp = -exp;
        }
        i = exp_end;
    }
    if i != t.len() {
        return Err(bad());
    }
    if !(-99..=99).contains(&exp) {
        return err("the exponent of a decimal text must be from -99 to 99");
    }
    let mut unscaled = BigInt::from(0);
    for b in whole.iter().chain(frac.iter()) {
        unscaled = unscaled * 10u32 + (b - b'0') as u32;
    }
    let shift = exp - frac.len() as i64 + 30;
    let magnitude = if shift >= 0 { unscaled * pow10(shift as u32) } else { round_div(&unscaled, &pow10((-shift) as u32)) };
    Ok(if negative { -magnitude } else { magnitude })
}

/// The float64 nearest to `fx / 10^30`, ties to even, by whole numbers (3.2).
pub fn float64_from_fx(fx: &BigInt) -> f64 {
    let zero = BigInt::from(0);
    if *fx == zero {
        return 0.0;
    }
    let negative = *fx < zero;
    let n: BigInt = if negative { -fx } else { fx.clone() };
    let scale = pow10(30);
    let one = BigInt::from(1);
    let top: BigInt = &one << 53usize;
    let low: BigInt = &one << 52usize;
    let mut e: i64 = n.bits() as i64 - scale.bits() as i64 - 53;
    let (mut m, rem, den) = loop {
        let (num, den) = if e >= 0 { (n.clone(), &scale << (e as usize)) } else { (&n << ((-e) as usize), scale.clone()) };
        let m: BigInt = &num / &den;
        if m >= top {
            e += 1;
        } else if m < low {
            e -= 1;
        } else {
            let rem: BigInt = num - &m * &den;
            break (m, rem, den);
        }
    };
    let twice: BigInt = &rem * 2u32;
    if twice > den || (twice == den && (&m % 2u32) == one) {
        m += 1u32;
    }
    if m == top {
        m = low.clone();
        e += 1;
    }
    let mantissa = u64::try_from(&(m - &low)).expect("fits");
    let bits = ((negative as u64) << 63) | (((e + 52 + 1023) as u64) << 52) | mantissa;
    f64::from_bits(bits)
}

/// The float64 of a decimal text (3.2).
pub fn decimal_float64(text: &str) -> Result<f64, GobboError> {
    Ok(float64_from_fx(&decimal_fx(text)?))
}

// ---- Identity epoch 4: the size of the stated error (section 4) ----

/// Deepest depth whose Gobbo Voxel edge is at least the width of the error (4.2).
pub fn size_depth(r_pm: &BigInt) -> Result<u32, GobboError> {
    if r_pm < &BigInt::from(1) {
        return err("error radius must be at least one picometre");
    }
    let root = pow10(21);
    let width: BigInt = r_pm * 2u32;
    let mut depth = 0;
    while depth < LINE3_MAX_DEPTH && (&width << ((depth + 1) as usize)) <= root {
        depth += 1;
    }
    Ok(depth)
}

fn grid_text(lat_text: &str, lon_text: &str, alt_text: Option<&str>) -> Result<[BigInt; 3], GobboError> {
    let scale = pow10(30);
    let lat_fx = decimal_fx(lat_text)?;
    let lon_fx = decimal_fx(lon_text)?;
    let alt_fx = match alt_text {
        None => BigInt::from(0),
        Some(t) => decimal_fx(t)?,
    };
    let within = |v: &BigInt, limit: u32| -> bool {
        let bound: BigInt = &scale * limit;
        v <= &bound && v >= &(-bound)
    };
    if !within(&lat_fx, 90) {
        return err("latitude must be from -90 to 90");
    }
    if !within(&lon_fx, 180) {
        return err("longitude must be from -180 to 180");
    }
    // Nothing farther than the datum edge from the ellipsoid can be inside the datum.
    if !within(&alt_fx, 1_000_000_000) {
        return err("the position is outside the datum");
    }
    let t = lla_to_ecef_fx_trace(&lat_fx, &lon_fx, &alt_fx);
    gobbo_pm(&EcefPm { x: fx_to_pm(&t.x_fx), y: fx_to_pm(&t.y_fx), z: fx_to_pm(&t.z_fx) })
        .map_err(|_| GobboError("the position is outside the datum".into()))
}

fn depth_for(error_m: Option<f64>) -> Result<u32, GobboError> {
    match error_m {
        None => Ok(LINE3_MAX_DEPTH),
        Some(e) => size_depth(&error_radius_pm(e)?),
    }
}

/// `(pathInt, depth)` of a position given as numbers (section 4). `None`
/// height or error means "not stated".
pub fn voxel_for_error_4(lat: f64, lon: f64, alt: Option<f64>, error_m: Option<f64>) -> Result<(BigInt, u32), GobboError> {
    let g = grid_pm_3(lat, lon, alt.unwrap_or(0.0))?;
    let depth = depth_for(error_m)?;
    Ok((path_int_from_gobbo_pm(&g, depth), depth))
}

/// `(pathInt, depth)` of a position given as letters (section 4). `None`
/// height or error means "not stated".
pub fn voxel_for_text(
    lat_text: &str,
    lon_text: &str,
    alt_text: Option<&str>,
    error_text: Option<&str>,
) -> Result<(BigInt, u32), GobboError> {
    let g = grid_text(lat_text, lon_text, alt_text)?;
    let error = match error_text {
        None => None,
        Some(t) => Some(decimal_float64(t)?),
    };
    let depth = depth_for(error)?;
    Ok((path_int_from_gobbo_pm(&g, depth), depth))
}

// ---- Time: nested UTC cells (section 5) ----

const FS_PER_SECOND: i128 = 1_000_000_000_000_000;
const FS_PER_MS: i128 = 1_000_000_000_000;

fn days_from_civil(y: i64, m: i64, d: i64) -> i64 {
    let y = if m <= 2 { y - 1 } else { y };
    let era = y.div_euclid(400);
    let yoe = y - era * 400;
    let doy = (153 * (m + if m > 2 { -3 } else { 9 }) + 2) / 5 + d - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    era * 146_097 + doe - 719_468
}

fn civil_from_days(days: i64) -> (i64, i64, i64) {
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z - era * 146_097;
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    (yoe + era * 400 + if m <= 2 { 1 } else { 0 }, m, d)
}

fn days_in_month(y: i64, m: i64) -> i64 {
    match m {
        2 => {
            if y % 4 == 0 && (y % 100 != 0 || y % 400 == 0) {
                29
            } else {
                28
            }
        }
        4 | 6 | 9 | 11 => 30,
        _ => 31,
    }
}

/// One UTC time cell: the whole year, month, day, hour, minute, second or
/// decimal of a second.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct TimeCell {
    /// The canonical text, as hashed.
    pub text: String,
    /// 1 year, 2 month, 3 day, 4 hour, 5 minute, 6 second, 6 + n for n decimals of a second.
    pub level: u32,
    /// First instant of the cell, in femtoseconds from 1970-01-01T00:00:00 UTC.
    pub start_fs: i128,
    /// First instant after the cell, in the same count.
    pub end_fs: i128,
}

/// The time cell a text names; anything else is refused (5.1).
pub fn time_cell(text: &str) -> Result<TimeCell, GobboError> {
    let bad = || GobboError("not a time as this line reads it".into());
    let b = text.as_bytes();
    let n = b.len();
    // `len` ASCII digits at `from`, as a number.
    let digits = |from: usize, len: usize| -> Option<i64> {
        if from + len > n {
            return None;
        }
        let mut v = 0i64;
        for c in &b[from..from + len] {
            if !c.is_ascii_digit() {
                return None;
            }
            v = v * 10 + (c - b'0') as i64;
        }
        Some(v)
    };
    let part = |at: usize, sep: &[u8]| -> Option<i64> {
        if at < n && sep.contains(&b[at]) {
            digits(at + 1, 2)
        } else {
            None
        }
    };
    let y = digits(0, 4).ok_or_else(bad)?;
    let (mut mo, mut d, mut h, mut mi, mut s) = (1, 1, 0, 0, 0);
    let mut level = 1u32;
    let mut pos = 4;
    let mut frac_len = 0usize;
    let mut frac_value: i128 = 0;
    if pos < n {
        mo = part(pos, b"-").ok_or_else(bad)?;
        pos += 3;
        level = 2;
    }
    if pos < n {
        d = part(pos, b"-").ok_or_else(bad)?;
        pos += 3;
        level = 3;
    }
    if pos < n {
        h = part(pos, b"T ").ok_or_else(bad)?;
        pos += 3;
        level = 4;
        if let Some(v) = part(pos, b":") {
            mi = v;
            pos += 3;
            level = 5;
            if let Some(v) = part(pos, b":") {
                s = v;
                pos += 3;
                level = 6;
                if pos < n && b[pos] == b'.' {
                    let mut k = pos + 1;
                    while k < n && b[k].is_ascii_digit() {
                        frac_value = frac_value * 10 + (b[k] - b'0') as i128;
                        k += 1;
                        if k - pos - 1 > 15 {
                            return Err(bad());
                        }
                    }
                    frac_len = k - pos - 1;
                    if frac_len == 0 {
                        return Err(bad());
                    }
                    pos = k;
                    level = 6 + frac_len as u32;
                }
            }
        }
        if pos < n && b[pos] == b'Z' {
            pos += 1;
        }
    }
    if pos != n {
        return Err(bad());
    }
    if !((1..=12).contains(&mo) && d >= 1 && d <= days_in_month(y, mo) && h <= 23 && mi <= 59 && s <= 59) {
        return Err(bad());
    }
    let day_fs = 86_400 * FS_PER_SECOND;
    let seconds = days_from_civil(y, mo, d) as i128 * 86_400 + (h * 3600 + mi * 60 + s) as i128;
    let start_fs = seconds * FS_PER_SECOND + frac_value * 10i128.pow(15 - frac_len as u32);
    let end_fs = match level {
        1 => days_from_civil(y + 1, 1, 1) as i128 * day_fs,
        2 => (if mo == 12 { days_from_civil(y + 1, 1, 1) } else { days_from_civil(y, mo + 1, 1) }) as i128 * day_fs,
        3 => start_fs + day_fs,
        4 => start_fs + 3600 * FS_PER_SECOND,
        5 => start_fs + 60 * FS_PER_SECOND,
        _ => start_fs + 10i128.pow(15 - (level - 6)),
    };
    let mut canonical = format!("{y:04}");
    if level >= 2 {
        canonical += &format!("-{mo:02}");
    }
    if level >= 3 {
        canonical += &format!("-{d:02}");
    }
    if level >= 4 {
        canonical += &format!("T{h:02}");
    }
    if level >= 5 {
        canonical += &format!(":{mi:02}");
    }
    if level >= 6 {
        canonical += &format!(":{s:02}");
    }
    if frac_len > 0 {
        canonical += &format!(".{frac_value:0width$}", width = frac_len);
    }
    Ok(TimeCell { text: canonical, level, start_fs, end_fs })
}

/// The time cell of a Unix count in a stated unit: s, ms, us, ns or fs (5.3).
pub fn time_cell_from_unix(count: i128, unit: &str) -> Result<TimeCell, GobboError> {
    let n: u32 = match unit {
        "s" => 0,
        "ms" => 3,
        "us" => 6,
        "ns" => 9,
        "fs" => 15,
        _ => return err("the unit of a Unix count must be s, ms, us, ns or fs"),
    };
    let scale = 10i128.pow(n);
    let seconds = count.div_euclid(scale);
    let frac = count - seconds * scale;
    let days = seconds.div_euclid(86_400);
    let sod = (seconds - days * 86_400) as i64;
    if !(-800_000..=3_000_000).contains(&days) {
        return err("the year of a time must be from 0000 to 9999");
    }
    let (y, mo, d) = civil_from_days(days as i64);
    if !(0..=9999).contains(&y) {
        return err("the year of a time must be from 0000 to 9999");
    }
    let mut text = format!("{y:04}-{mo:02}-{d:02}T{:02}:{:02}:{:02}", sod / 3600, sod % 3600 / 60, sod % 60);
    if n > 0 {
        text += &format!(".{frac:0width$}", width = n as usize);
    }
    time_cell(&text)
}

/// Whether time cell A contains time cell B (5.4).
pub fn time_contains(a: &str, b: &str) -> Result<bool, GobboError> {
    let (ca, cb) = (time_cell(a)?, time_cell(b)?);
    Ok(ca.start_fs <= cb.start_fs && cb.end_fs <= ca.end_fs)
}

// ---- stampv:4 and factv:2 (sections 6 and 7) ----

/// Everything a producer states about one fact (spec section 6.1).
#[derive(Debug, Clone, Default, PartialEq)]
pub struct Stamp4 {
    pub path_int: BigInt,
    pub depth: i64,
    /// The time cell, as text (section 5).
    pub temporal: String,
    pub assignment: String,
    pub metric: String,
    pub point: String,
    pub source: String,
    pub created_at_ms: i64,
    pub fact_kind: String,
    /// Stated position error in metres, or `None` for "not stated".
    pub position_error: Option<f64>,
    pub point_value: Option<String>,
    pub lat: Option<f64>,
    pub lon: Option<f64>,
    /// Height in metres, or `None` for "not stated".
    pub alt: Option<f64>,
    pub lat_text: Option<String>,
    pub lon_text: Option<String>,
    pub alt_text: Option<String>,
    /// Stated error of the Point, or `None` when none is stated.
    pub point_error: Option<f64>,
}

/// Text exactly as written (6.2): no control character, nothing changed.
/// A Rust `str` is always well-formed.
fn text(name: &str, value: Option<&str>) -> Result<String, GobboError> {
    match value {
        None => Ok(String::new()),
        Some(v) => {
            if v.chars().any(|c| (c as u32) <= 0x1F || c as u32 == 0x7F) {
                return err(format!("{name} holds a control character"));
            }
            Ok(v.to_string())
        }
    }
}

fn number(name: &str, value: Option<f64>) -> Result<String, GobboError> {
    match value {
        None => Ok(String::new()),
        Some(v) if v.is_finite() => js_number_string(v),
        Some(_) => err(format!("{name} must be finite")),
    }
}

fn check_address(path_int: &BigInt, depth: i64) -> Result<(), GobboError> {
    if !(0..=LINE3_MAX_DEPTH as i64).contains(&depth) {
        return err("depth must be a whole number from 0 to 60");
    }
    if path_int < &BigInt::from(0) || path_int >= &(BigInt::from(1) << (3 * depth as usize)) {
        return err("pathInt must be a whole number from 0 to 8^depth - 1");
    }
    Ok(())
}

fn check_time(name: &str, ms: i64) -> Result<i64, GobboError> {
    if !(0..=MAX_TIME_MS).contains(&ms) {
        return err(format!("{name} must be whole milliseconds from 0 to {MAX_TIME_MS}"));
    }
    Ok(ms)
}

fn check_fact_kind(fact_kind: &str) -> Result<(), GobboError> {
    if !LINE3_FACT_KINDS.contains(&fact_kind) {
        return err("factKind must be one of raw_measurement, derived_measurement, estimate, label, correction");
    }
    Ok(())
}

fn shared_lines(s: &Stamp4) -> Result<Vec<String>, GobboError> {
    check_address(&s.path_int, s.depth)?;
    Ok(alloc::vec![
        line("pathInt", &s.path_int.to_string()),
        line("depth", &s.depth.to_string()),
        line("temporal", &time_cell(&s.temporal)?.text),
        line("assignment", &text("assignment", Some(&s.assignment))?),
        line("metric", &text("metric", Some(&s.metric))?),
        line("point", &text("point", Some(&s.point))?),
    ])
}

/// The `stampv:4` canonical string (6.1).
pub fn canonical_string_4(s: &Stamp4) -> Result<String, GobboError> {
    check_fact_kind(&s.fact_kind)?;
    let position_error = match s.position_error {
        None => NOT_STATED.to_string(),
        Some(e) => {
            error_radius_pm(e)?;
            js_number_string(e)?
        }
    };
    if let Some(pe) = s.point_error {
        if !pe.is_finite() || pe < 0.0 {
            return err("pointError must be finite and 0 or greater");
        }
    }
    let mut lines: Vec<String> = alloc::vec![STAMP_LINE_4.to_string(), line("datumId", DATUM_ID), line("epoch", "4")];
    lines.extend(shared_lines(s)?);
    lines.push(line("pointValue", &text("pointValue", s.point_value.as_deref())?));
    lines.push(line("lat", &number("lat", s.lat)?));
    lines.push(line("lon", &number("lon", s.lon)?));
    lines.push(line("alt", &number("alt", s.alt)?));
    lines.push(line("latText", &text("latText", s.lat_text.as_deref())?));
    lines.push(line("lonText", &text("lonText", s.lon_text.as_deref())?));
    lines.push(line("altText", &text("altText", s.alt_text.as_deref())?));
    lines.push(line("positionError", &position_error));
    lines.push(line("pointError", &number("pointError", s.point_error)?));
    lines.push(line("factKind", &s.fact_kind));
    lines.push(line("source", &text("source", Some(&s.source))?));
    lines.push(line("createdAt", &check_time("createdAt", s.created_at_ms)?.to_string()));
    Ok(lines.join("\n"))
}

/// The record ID: SHA-256 of the `stampv:4` canonical string (6.4).
pub fn stamp_id_4(s: &Stamp4) -> Result<String, GobboError> {
    Ok(compute_stamp_id(&canonical_string_4(s)?))
}

/// The `factv:2` canonical string (section 7).
pub fn fact_canonical_string_4(s: &Stamp4) -> Result<String, GobboError> {
    let mut lines: Vec<String> = alloc::vec![FACT_LINE_2.to_string(), line("datumId", DATUM_ID)];
    lines.extend(shared_lines(s)?);
    Ok(lines.join("\n"))
}

/// The fact ID: SHA-256 of the `factv:2` canonical string.
pub fn fact_id_4(s: &Stamp4) -> Result<String, GobboError> {
    Ok(compute_stamp_id(&fact_canonical_string_4(s)?))
}

/// The STAMP vector of a record of this line (`stampvec:2`, section 10): the
/// `stampvec:1` vector with the time read from the time cell (indices 7, 8
/// and 27) and the letters hashed exactly as written.
pub fn stamp_vector_4(s: &Stamp4) -> Result<Vec<f64>, GobboError> {
    canonical_string_4(s)?;
    let cell = time_cell(&s.temporal)?;
    let mut v = crate::vector::build_stamp_vector_as_written(&crate::vector::StampVectorInput {
        path_int: s.path_int.to_string(),
        depth: s.depth,
        temporal: "0".to_string(),
        assignment: s.assignment.clone(),
        metric: s.metric.clone(),
        point: s.point.clone(),
        point_value: s.point_value.clone(),
        lat: s.lat,
        lon: s.lon,
        alt: s.alt,
        source: Some(s.source.clone()),
        created_at_ms: s.created_at_ms,
        point_unit: None,
        point_error: s.point_error,
        position_error_m: s.position_error,
        fact_kind: s.fact_kind.clone(),
    })?;
    let start_ms = cell.start_fs.div_euclid(FS_PER_MS);
    v[7] = start_ms as f64;
    v[8] = (cell.start_fs - start_ms * FS_PER_MS) as f64;
    v[VECTOR_TIME_LEVEL_INDEX] = cell.level as f64;
    Ok(v)
}

// ---- Comparing two Gobbo Voxels (section 11) ----

pub const RELATION_SAME: &str = "same";
pub const RELATION_A_HOLDS_B: &str = "a_holds_b";
pub const RELATION_B_HOLDS_A: &str = "b_holds_a";
pub const RELATION_APART: &str = "apart";

/// Two Gobbo Voxels side by side: the sure fact first, then the distance.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct VoxelComparison {
    /// `same`, `a_holds_b`, `b_holds_a` or `apart`.
    pub relation: &'static str,
    /// Centre to centre, whole picometres (rounded down).
    pub centre_pm: BigInt,
    /// Edge of Gobbo Voxel A, whole picometres (rounded down).
    pub edge_a_pm: BigInt,
    /// Edge of Gobbo Voxel B, whole picometres (rounded down).
    pub edge_b_pm: BigInt,
}

fn isqrt(n: &BigInt) -> BigInt {
    if *n < BigInt::from(2) {
        return n.clone();
    }
    let mut x = BigInt::from(1) << ((n.bits() as usize + 1) / 2);
    loop {
        let next: BigInt = (&x + n / &x) >> 1usize;
        if next >= x {
            return x;
        }
        x = next;
    }
}

fn centre_units(path_int: &BigInt, depth: u32) -> [BigInt; 3] {
    let mut index = [BigInt::from(0), BigInt::from(0), BigInt::from(0)];
    let seven = BigInt::from(7);
    for level in 0..depth {
        let digit: BigInt = (path_int >> (3 * (depth - 1 - level)) as usize) & &seven;
        let octant = u32::try_from(&digit).expect("small");
        for (axis, bit) in [(0usize, 2u32), (1, 1), (2, 0)] {
            index[axis] = (&index[axis] << 1usize) + ((octant >> bit) & 1);
        }
    }
    let half = (LINE3_MAX_DEPTH - depth) as usize;
    index.map(|i| (i * 2u32 + 1u32) << half)
}

/// Compare two Gobbo Voxels by whole numbers (section 11).
pub fn compare_voxels(path_a: &BigInt, depth_a: i64, path_b: &BigInt, depth_b: i64) -> Result<VoxelComparison, GobboError> {
    check_address(path_a, depth_a)?;
    check_address(path_b, depth_b)?;
    let relation = if path_a == path_b && depth_a == depth_b {
        RELATION_SAME
    } else if voxel_contains(path_a, depth_a, path_b, depth_b)? {
        RELATION_A_HOLDS_B
    } else if voxel_contains(path_b, depth_b, path_a, depth_a)? {
        RELATION_B_HOLDS_A
    } else {
        RELATION_APART
    };
    let (a, b) = (centre_units(path_a, depth_a as u32), centre_units(path_b, depth_b as u32));
    let mut squared = BigInt::from(0);
    for axis in 0..3 {
        let delta: BigInt = &b[axis] - &a[axis];
        squared += &delta * &delta;
    }
    let root = pow10(21);
    Ok(VoxelComparison {
        relation,
        centre_pm: isqrt(&((squared * pow10(42)) >> 122usize)),
        edge_a_pm: &root >> (depth_a as usize),
        edge_b_pm: &root >> (depth_b as usize),
    })
}

// ---- Making a record (section 9) ----

/// What a producer states about one fact. The position is numbers or
/// letters, never both. `point` is text as written; a float64 is first
/// written with `js_number_string` and a whole number as its digits (6.3).
#[derive(Debug, Clone, Default, PartialEq)]
pub struct RecordInput4 {
    pub time: String,
    pub assignment: String,
    pub metric: String,
    pub point: String,
    pub source: String,
    pub created_at_ms: i64,
    pub fact_kind: String,
    pub lat: Option<f64>,
    pub lon: Option<f64>,
    pub alt: Option<f64>,
    pub lat_text: Option<String>,
    pub lon_text: Option<String>,
    pub alt_text: Option<String>,
    pub position_error: Option<f64>,
    pub position_error_text: Option<String>,
    pub point_error: Option<f64>,
    pub point_value: Option<String>,
}

/// One fact with its identities: what a producer stores and sends.
#[derive(Debug, Clone, PartialEq)]
pub struct Record4 {
    pub stamp: Stamp4,
    /// The record ID (`stampv:4`).
    pub stamp_id: String,
    /// The fact ID (`factv:2`).
    pub fact_id: String,
    /// The written address of the Gobbo Voxel (`gv1`).
    pub address: String,
}

/// A record of the size line from what a producer states (section 9).
pub fn make_record_4(i: &RecordInput4) -> Result<Record4, GobboError> {
    let numbers = i.lat.is_some() || i.lon.is_some() || i.alt.is_some();
    let letters = i.lat_text.is_some() || i.lon_text.is_some() || i.alt_text.is_some();
    if numbers == letters {
        return err("the position is given as numbers or as letters, one of the two");
    }
    if i.position_error.is_some() && i.position_error_text.is_some() {
        return err("the position error is given as a number or as letters, not both");
    }
    let error = match &i.position_error_text {
        Some(t) => Some(decimal_float64(t)?),
        None => i.position_error,
    };
    if let Some(e) = error {
        error_radius_pm(e)?;
    }
    let (g, lat, lon, alt) = if letters {
        let (lat_text, lon_text) = match (&i.lat_text, &i.lon_text) {
            (Some(a), Some(b)) => (a, b),
            _ => return err("latitude and longitude are both needed"),
        };
        let g = grid_text(lat_text, lon_text, i.alt_text.as_deref())?;
        let alt = match &i.alt_text {
            Some(t) => Some(decimal_float64(t)?),
            None => None,
        };
        (g, decimal_float64(lat_text)?, decimal_float64(lon_text)?, alt)
    } else {
        let (lat, lon) = match (i.lat, i.lon) {
            (Some(a), Some(b)) => (a, b),
            _ => return err("latitude and longitude are both needed"),
        };
        (grid_pm_3(lat, lon, i.alt.unwrap_or(0.0))?, lat, lon, i.alt)
    };
    let depth = depth_for(error)?;
    let path_int = path_int_from_gobbo_pm(&g, depth);
    let stamp = Stamp4 {
        path_int: path_int.clone(),
        depth: depth as i64,
        temporal: time_cell(&i.time)?.text,
        assignment: i.assignment.clone(),
        metric: i.metric.clone(),
        point: i.point.clone(),
        source: i.source.clone(),
        created_at_ms: i.created_at_ms,
        fact_kind: i.fact_kind.clone(),
        position_error: error,
        point_value: i.point_value.clone(),
        lat: Some(lat),
        lon: Some(lon),
        alt,
        lat_text: i.lat_text.clone(),
        lon_text: i.lon_text.clone(),
        alt_text: i.alt_text.clone(),
        point_error: i.point_error,
    };
    let stamp_id = stamp_id_4(&stamp)?;
    let fact_id = fact_id_4(&stamp)?;
    let address = format_address(&path_int, depth as i64)?;
    Ok(Record4 { stamp, stamp_id, fact_id, address })
}

// ---- A table (section 12) ----

/// How the columns of a table are read. Columns are named by their exact
/// header text.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct TableRoles {
    pub lat: String,
    pub lon: String,
    pub time: String,
    pub assignment: String,
    pub height: Option<String>,
    pub error: Option<String>,
    /// The value columns; `None` means every column that is not a role.
    pub metrics: Option<Vec<String>>,
    pub source: String,
    pub created_at_ms: i64,
    pub fact_kind: String,
}

/// What a table gives: its records in order, and every row it refused with
/// its number (from 0) and the reason.
#[derive(Debug, Clone, PartialEq)]
pub struct TableResult {
    pub records: Vec<Record4>,
    pub refused: Vec<(usize, String)>,
}

fn has_duplicates(names: &[&String]) -> bool {
    names.iter().enumerate().any(|(k, n)| names[..k].contains(n))
}

/// One record for every value cell of a table of letters (section 12).
pub fn records_from_table(header: &[String], rows: &[Vec<String>], roles: &TableRoles) -> Result<TableResult, GobboError> {
    for n in header {
        text("a header cell", Some(n))?;
    }
    let names: Vec<&String> = header.iter().collect();
    if has_duplicates(&names) {
        return err("two columns have the same header");
    }
    let mut role_names: Vec<&String> = alloc::vec![&roles.lat, &roles.lon, &roles.time, &roles.assignment];
    role_names.extend(roles.height.iter());
    role_names.extend(roles.error.iter());
    if has_duplicates(&role_names) {
        return err("one column is named for two roles");
    }
    let named: Vec<&String> = roles.metrics.iter().flatten().collect();
    for name in role_names.iter().chain(named.iter()) {
        if !names.contains(name) {
            return err(format!("the table has no column with the header {name:?}"));
        }
    }
    let value_names: Vec<&String> = match &roles.metrics {
        Some(_) => named,
        None => names.iter().filter(|n| !role_names.contains(n)).cloned().collect(),
    };
    if has_duplicates(&value_names) || value_names.iter().any(|n| role_names.contains(n)) {
        return err("a value column is named twice or is also a role");
    }
    text("source", Some(&roles.source))?;
    check_time("createdAt", roles.created_at_ms)?;
    check_fact_kind(&roles.fact_kind)?;
    let col = |name: &String| -> usize { names.iter().position(|n| *n == name).expect("checked") };
    let optional = |row: &Vec<String>, name: &Option<String>| -> Option<String> {
        name.as_ref().map(|n| row[col(n)].clone()).filter(|cell| !cell.is_empty())
    };
    let mut records = Vec::new();
    let mut refused = Vec::new();
    for (index, row) in rows.iter().enumerate() {
        let made = |metric: &str, point: &str| -> Result<Record4, GobboError> {
            make_record_4(&RecordInput4 {
                time: row[col(&roles.time)].clone(),
                assignment: row[col(&roles.assignment)].clone(),
                metric: metric.to_string(),
                point: point.to_string(),
                source: roles.source.clone(),
                created_at_ms: roles.created_at_ms,
                fact_kind: roles.fact_kind.clone(),
                lat_text: Some(row[col(&roles.lat)].clone()),
                lon_text: Some(row[col(&roles.lon)].clone()),
                alt_text: optional(row, &roles.height),
                position_error_text: optional(row, &roles.error),
                ..RecordInput4::default()
            })
        };
        let run = || -> Result<Vec<Record4>, GobboError> {
            if row.len() != names.len() {
                return err("the row does not have one text cell for every column");
            }
            for role in [&roles.lat, &roles.lon, &roles.time, &roles.assignment] {
                if row[col(role)].is_empty() {
                    return err(format!("the cell under {role:?} is empty"));
                }
            }
            made("", "")?; // the place, the time and the Assignment of the row are valid, whatever its values
            let mut out = Vec::new();
            for name in &value_names {
                let cell = &row[col(name)];
                if !cell.is_empty() {
                    out.push(made(name, cell)?);
                }
            }
            Ok(out)
        };
        match run() {
            Ok(out) => records.extend(out),
            Err(e) => refused.push((index, e.0)),
        }
    }
    Ok(TableResult { records, refused })
}
