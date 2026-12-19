// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

//! The exactitude line: identity epoch 3, `stampv:3`, `factv:1`, `gv1`.
//!
//! Normative text: `spec/STAMP_LINE_3.md`. Nothing here changes the frozen
//! lines. Every function gives the one answer the standard defines or
//! returns an error; none substitutes a default.

use crate::canonical::{compute_stamp_id, js_number_string, line, normalize_field, DATUM_ID};
use crate::datum::{ceil_div, float64_to_fx, floor_div, gobbo_pm, lla_to_ecef_pm, path_int_from_gobbo_pm};
use crate::{err, GobboError};
use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;
use num_bigint::BigInt;

pub const STAMP_LINE_3: &str = "stampv:3";
pub const FACT_LINE_1: &str = "factv:1";
pub const NOT_STATED: &str = "not stated";
pub const LINE3_MAX_DEPTH: u32 = 60;
/// The last millisecond of the year 9999.
pub const MAX_TIME_MS: i64 = 253_402_300_799_999;
pub const LINE3_FACT_KINDS: [&str; 5] = ["raw_measurement", "derived_measurement", "estimate", "label", "correction"];

fn pow10(n: u32) -> BigInt {
    BigInt::from(10u32).pow(n)
}

/// The stated position error in whole picometres, rounded up (4.1).
pub fn error_radius_pm(error_m: f64) -> Result<BigInt, GobboError> {
    if !error_m.is_finite() || error_m <= 0.0 {
        return err("position error must be finite and greater than 0");
    }
    Ok(ceil_div(&float64_to_fx(error_m)?, &pow10(18)))
}

/// The grid point of a position; out-of-range input is refused (section 3).
pub fn grid_pm_3(lat: f64, lon: f64, alt: f64) -> Result<[BigInt; 3], GobboError> {
    if !lat.is_finite() || !lon.is_finite() || !alt.is_finite() {
        return err("latitude, longitude and height must be finite numbers");
    }
    if !(-90.0..=90.0).contains(&lat) {
        return err("latitude must be from -90 to 90");
    }
    if !(-180.0..=180.0).contains(&lon) {
        return err("longitude must be from -180 to 180");
    }
    gobbo_pm(&lla_to_ecef_pm(lat, lon, alt)?)
}

/// Deepest depth whose voxel wholly contains the error box (4.2).
pub fn containment_depth_3(g: &[BigInt; 3], r_pm: &BigInt) -> Result<u32, GobboError> {
    let root = pow10(21);
    let zero = BigInt::from(0);
    if r_pm < &BigInt::from(1) {
        return err("error radius must be at least one picometre");
    }
    for axis in g {
        if (axis - r_pm) < zero || (axis + r_pm) >= root {
            return err("the error volume is not inside the datum");
        }
    }
    let mut depth = LINE3_MAX_DEPTH;
    loop {
        let inside = g.iter().all(|axis| {
            floor_div(&((axis - r_pm) << (depth as usize)), &root)
                == floor_div(&((axis + r_pm) << (depth as usize)), &root)
        });
        if inside {
            return Ok(depth);
        }
        if depth == 0 {
            return err("the error volume is not inside the datum");
        }
        depth -= 1;
    }
}

/// `(pathInt, depth)` of a position under identity epoch 3. `error_m` is the
/// stated position error in metres, or `None` when no error is stated: the
/// depth is then 60 and no weight is claimed (4.3).
pub fn voxel_for_error(lat: f64, lon: f64, alt: f64, error_m: Option<f64>) -> Result<(BigInt, u32), GobboError> {
    let g = grid_pm_3(lat, lon, alt)?;
    let depth = match error_m {
        None => LINE3_MAX_DEPTH,
        Some(e) => containment_depth_3(&g, &error_radius_pm(e)?)?,
    };
    Ok((path_int_from_gobbo_pm(&g, depth), depth))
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

/// Whether voxel A contains voxel B (4.5).
pub fn voxel_contains(path_a: &BigInt, depth_a: i64, path_b: &BigInt, depth_b: i64) -> Result<bool, GobboError> {
    check_address(path_a, depth_a)?;
    check_address(path_b, depth_b)?;
    Ok(depth_a <= depth_b && &(path_b >> (3 * (depth_b - depth_a) as usize)) == path_a)
}

fn check_time(name: &str, ms: i64) -> Result<i64, GobboError> {
    if !(0..=MAX_TIME_MS).contains(&ms) {
        return err(format!("{name} must be whole milliseconds from 0 to {MAX_TIME_MS}"));
    }
    Ok(ms)
}

/// Whole milliseconds from a time text; anything else is refused (section 5).
pub fn time_ms_from_text(text: &str) -> Result<i64, GobboError> {
    let n = text.len();
    if n == 0 || n > 31 || !text.bytes().all(|b| b.is_ascii_digit()) {
        return err("time text must be 1 to 31 ASCII digits");
    }
    let v: u128 = text.parse().map_err(|_| GobboError("time text must be 1 to 31 ASCII digits".into()))?;
    let ms: u128 = if n >= 22 {
        v / 1_000_000_000_000
    } else if n >= 17 {
        v / 1_000_000
    } else if n >= 15 {
        v / 1_000
    } else if n >= 12 {
        v
    } else {
        v * 1000
    };
    if ms > MAX_TIME_MS as u128 {
        return err(format!("time must be whole milliseconds from 0 to {MAX_TIME_MS}"));
    }
    Ok(ms as i64)
}

/// Everything a producer states about one fact (spec section 6.1).
#[derive(Debug, Clone, Default, PartialEq)]
pub struct Stamp3 {
    pub path_int: BigInt,
    pub depth: i64,
    pub temporal_ms: i64,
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
    pub alt: Option<f64>,
    pub lat_text: Option<String>,
    pub lon_text: Option<String>,
    pub alt_text: Option<String>,
    /// Stated error of the Point, or `None` when none is stated.
    pub point_error: Option<f64>,
}

fn text(name: &str, value: Option<&str>) -> Result<String, GobboError> {
    match value {
        None => Ok(String::new()),
        Some(v) => normalize_field(name, v),
    }
}

fn number(value: Option<f64>) -> Result<String, GobboError> {
    match value {
        None => Ok(String::new()),
        Some(v) => js_number_string(v),
    }
}

fn shared_lines(s: &Stamp3) -> Result<Vec<String>, GobboError> {
    check_address(&s.path_int, s.depth)?;
    Ok(alloc::vec![
        line("pathInt", &s.path_int.to_string()),
        line("depth", &s.depth.to_string()),
        line("temporal", &check_time("temporal", s.temporal_ms)?.to_string()),
        line("assignment", &text("assignment", Some(&s.assignment))?),
        line("metric", &text("metric", Some(&s.metric))?),
        line("point", &text("point", Some(&s.point))?),
    ])
}

/// The `stampv:3` canonical string (6.1).
pub fn canonical_string_3(s: &Stamp3) -> Result<String, GobboError> {
    if !LINE3_FACT_KINDS.contains(&s.fact_kind.as_str()) {
        return err("factKind must be one of raw_measurement, derived_measurement, estimate, label, correction");
    }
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
    let mut lines: Vec<String> = alloc::vec![STAMP_LINE_3.to_string(), line("datumId", DATUM_ID), line("epoch", "3")];
    lines.extend(shared_lines(s)?);
    lines.push(line("pointValue", &text("pointValue", s.point_value.as_deref())?));
    lines.push(line("lat", &number(s.lat)?));
    lines.push(line("lon", &number(s.lon)?));
    lines.push(line("alt", &number(s.alt)?));
    lines.push(line("latText", &text("latText", s.lat_text.as_deref())?));
    lines.push(line("lonText", &text("lonText", s.lon_text.as_deref())?));
    lines.push(line("altText", &text("altText", s.alt_text.as_deref())?));
    lines.push(line("positionError", &position_error));
    lines.push(line("pointError", &number(s.point_error)?));
    lines.push(line("factKind", &s.fact_kind));
    lines.push(line("source", &text("source", Some(&s.source))?));
    lines.push(line("createdAt", &check_time("createdAt", s.created_at_ms)?.to_string()));
    Ok(lines.join("\n"))
}

/// The record ID: SHA-256 of the `stampv:3` canonical string (6.4).
pub fn stamp_id_3(s: &Stamp3) -> Result<String, GobboError> {
    Ok(compute_stamp_id(&canonical_string_3(s)?))
}

/// The STAMP vector of a record of this line (spec section 10): the
/// `stampvec:1` vector unchanged. The record must be valid for the record ID
/// first. Index 7 is the time in milliseconds and index 8 is 0; a position
/// error that is not stated stays not stated (index 14 is 0).
pub fn stamp_vector_3(s: &Stamp3) -> Result<Vec<f64>, GobboError> {
    canonical_string_3(s)?;
    crate::vector::build_stamp_vector(&crate::vector::StampVectorInput {
        path_int: s.path_int.to_string(),
        depth: s.depth,
        // 27 digits: read by stampvec:1 as femtoseconds, so index 7 is the
        // milliseconds and index 8 is 0 for every time of this line.
        temporal: format!("{:015}000000000000", s.temporal_ms),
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
    })
}

/// The `factv:1` canonical string (section 7).
pub fn fact_canonical_string(s: &Stamp3) -> Result<String, GobboError> {
    let mut lines: Vec<String> = alloc::vec![FACT_LINE_1.to_string(), line("datumId", DATUM_ID)];
    lines.extend(shared_lines(s)?);
    Ok(lines.join("\n"))
}

/// The fact ID: SHA-256 of the `factv:1` canonical string.
pub fn fact_id(s: &Stamp3) -> Result<String, GobboError> {
    Ok(compute_stamp_id(&fact_canonical_string(s)?))
}

fn check_digits(path_int: &BigInt, depth: i64) -> u32 {
    let n: BigInt = format!("{depth:02}{path_int}").parse().expect("digits");
    let rem: BigInt = (n * 100u32) % 97u32;
    98 - rem.to_string().parse::<u32>().expect("small")
}

/// `gv1:<depth>:<pathInt>:<check>` (section 8).
pub fn format_address(path_int: &BigInt, depth: i64) -> Result<String, GobboError> {
    check_address(path_int, depth)?;
    Ok(format!("gv1:{depth}:{path_int}:{:02}", check_digits(path_int, depth)))
}

fn plain_number(s: &str, max_len: usize) -> bool {
    !s.is_empty() && s.len() <= max_len && s.bytes().all(|b| b.is_ascii_digit()) && (s == "0" || !s.starts_with('0'))
}

/// `(pathInt, depth)` of a written address; anything invalid is refused.
pub fn parse_address(text: &str) -> Result<(BigInt, i64), GobboError> {
    let bad = || GobboError("not a written Gobbo Voxel address".into());
    let parts: Vec<&str> = text.split(':').collect();
    if parts.len() != 4 || parts[0] != "gv1" || !plain_number(parts[1], 2) || !plain_number(parts[2], 60) {
        return Err(bad());
    }
    if parts[3].len() != 2 || !parts[3].bytes().all(|b| b.is_ascii_digit()) {
        return Err(bad());
    }
    let depth: i64 = parts[1].parse().map_err(|_| bad())?;
    let path_int: BigInt = parts[2].parse().map_err(|_| bad())?;
    check_address(&path_int, depth)?;
    let check: u32 = parts[3].parse().map_err(|_| bad())?;
    if check != check_digits(&path_int, depth) {
        return err("the check digits of the address do not match");
    }
    Ok((path_int, depth))
}
