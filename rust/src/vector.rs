// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

//! The STAMP vector: one fixed vector for one STAMP (`stampvec:1`,
//! `spec/STAMP_VECTOR.md`). Every number is an exact integer or a value the
//! record already carries; nothing is rounded.

use crate::canonical::normalize_field;
use crate::{err, voxel_center_ecef_pm, GobboError};
use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;
use alloc::vec;
use num_bigint::BigInt;
use sha2::{Digest, Sha256};

pub const STAMP_VECTOR_VERSION: &str = "stampvec:1";
pub const STAMP_VECTOR_LENGTH: usize = 512;
/// Fact kinds in the order of their places (indices 22 to 26).
pub const STAMP_VECTOR_FACT_KINDS: [&str; 5] =
    ["raw_measurement", "derived_measurement", "estimate", "label", "correction"];
/// Hashed text blocks: record member, first index, length.
pub const STAMP_VECTOR_TEXT_BLOCKS: [(&str, usize, usize); 5] = [
    ("assignment", 32, 160),
    ("metric", 192, 160),
    ("point", 352, 64),
    ("pointUnit", 416, 32),
    ("source", 448, 64),
];

const MAX_SAFE_INTEGER: i64 = 9_007_199_254_740_991;

/// The members of a STAMP record that the vector reads (`spec/STAMP.md` §1.1).
#[derive(Debug, Clone, Default, PartialEq)]
pub struct StampVectorInput {
    pub path_int: String,
    pub depth: i64,
    /// The lossless time, decimal digits.
    pub temporal: String,
    pub assignment: String,
    pub metric: String,
    pub point: String,
    pub point_value: Option<String>,
    pub lat: Option<f64>,
    pub lon: Option<f64>,
    pub alt: Option<f64>,
    pub source: Option<String>,
    pub created_at_ms: i64,
    pub point_unit: Option<String>,
    pub point_error: Option<f64>,
    pub position_error_m: Option<f64>,
    /// One of the five fact kinds; empty means `raw_measurement`.
    pub fact_kind: String,
}

/// True when `t` matches `[-+]?([0-9]+\.?[0-9]*|\.[0-9]+)([eE][-+]?[0-9]+)?`.
fn is_decimal_number(t: &str) -> bool {
    let b = t.as_bytes();
    let mut i = 0;
    if i < b.len() && (b[i] == b'+' || b[i] == b'-') {
        i += 1;
    }
    let int_start = i;
    while i < b.len() && b[i].is_ascii_digit() {
        i += 1;
    }
    let int_digits = i - int_start;
    let mut frac_digits = 0;
    if i < b.len() && b[i] == b'.' {
        i += 1;
        let frac_start = i;
        while i < b.len() && b[i].is_ascii_digit() {
            i += 1;
        }
        frac_digits = i - frac_start;
    }
    if int_digits == 0 && frac_digits == 0 {
        return false;
    }
    if i < b.len() && (b[i] == b'e' || b[i] == b'E') {
        i += 1;
        if i < b.len() && (b[i] == b'+' || b[i] == b'-') {
            i += 1;
        }
        let exp_start = i;
        while i < b.len() && b[i].is_ascii_digit() {
            i += 1;
        }
        if i == exp_start {
            return false;
        }
    }
    i == b.len()
}

fn point_number(point: &str) -> Option<f64> {
    let t = point.trim_matches(' ');
    if !is_decimal_number(t) {
        return None;
    }
    t.parse::<f64>().ok().filter(|v| v.is_finite()).map(|v| v + 0.0)
}

fn split_time(temporal: &str) -> Result<(f64, f64), GobboError> {
    let digits = temporal.trim_matches(' ').split('.').next().unwrap_or("");
    let n = digits.len();
    if n == 0 || n > 30 || !digits.bytes().all(|b| b.is_ascii_digit()) {
        return err(format!("temporal must be a non-negative integer epoch time, got {temporal:?}"));
    }
    let (ms, rest): (String, i64) = if n >= 22 {
        (digits[..n - 12].to_string(), digits[n - 12..].parse().unwrap_or(0))
    } else if n >= 17 {
        (digits[..n - 6].to_string(), digits[n - 6..].parse::<i64>().unwrap_or(0) * 1_000_000)
    } else if n >= 15 {
        (digits[..n - 3].to_string(), digits[n - 3..].parse::<i64>().unwrap_or(0) * 1_000_000_000)
    } else if n >= 12 {
        (digits.to_string(), 0)
    } else {
        (format!("{digits}000"), 0)
    };
    match ms.parse::<i64>() {
        Ok(v) if v <= MAX_SAFE_INTEGER => Ok((v as f64, rest as f64)),
        _ => err(format!("temporal is out of range: {temporal:?}")),
    }
}

fn optional_number(name: &str, value: Option<f64>, non_negative: bool) -> Result<Option<f64>, GobboError> {
    match value {
        None => Ok(None),
        Some(v) if !v.is_finite() || (non_negative && v < 0.0) => {
            err(format!("{name} must be a finite number{}", if non_negative { " >= 0" } else { "" }))
        }
        Some(v) => Ok(Some(v + 0.0)),
    }
}

fn tokens(data: &[u8]) -> Vec<Vec<u8>> {
    let mut out = Vec::new();
    let mut cur: Vec<u8> = Vec::new();
    for &b in data {
        if b.is_ascii_uppercase() {
            cur.push(b + 0x20);
        } else if b.is_ascii_digit() || b.is_ascii_lowercase() || b >= 0x80 {
            cur.push(b);
        } else if !cur.is_empty() {
            out.push(core::mem::take(&mut cur));
        }
    }
    if !cur.is_empty() {
        out.push(cur);
    }
    out
}

fn hash_text(
    vec: &mut [f64],
    field: &str,
    start: usize,
    length: usize,
    text: Option<&str>,
    as_written: bool,
) -> Result<(), GobboError> {
    let text = match text {
        Some(t) if !t.is_empty() => t,
        _ => return Ok(()),
    };
    // `as_written` is the size line (spec/STAMP_LINE_4.md): the letters are
    // hashed exactly as written. Every earlier line normalises them first.
    let nfc = if as_written { text.to_string() } else { normalize_field(field, text)? };
    let data = nfc.as_bytes();
    let prefix = format!("{STAMP_VECTOR_VERSION}|{field}|");
    let mut features: Vec<Vec<u8>> = vec![[b"=".as_slice(), data].concat()];
    for t in tokens(data) {
        features.push([b"~".as_slice(), t.as_slice()].concat());
    }
    for feature in features {
        let mut h = Sha256::new();
        h.update(prefix.as_bytes());
        h.update(&feature);
        let d = h.finalize();
        let index = u32::from_be_bytes([d[0], d[1], d[2], d[3]]) as usize % length;
        vec[start + index] += if d[4] % 2 == 0 { 1.0 } else { -1.0 };
    }
    Ok(())
}

/// The STAMP vector (`stampvec:1`) from the members of a STAMP record.
pub fn build_stamp_vector(i: &StampVectorInput) -> Result<Vec<f64>, GobboError> {
    build_vector(i, false)
}

/// The same vector with the letters hashed exactly as written (the size line).
pub(crate) fn build_stamp_vector_as_written(i: &StampVectorInput) -> Result<Vec<f64>, GobboError> {
    build_vector(i, true)
}

fn build_vector(i: &StampVectorInput, as_written: bool) -> Result<Vec<f64>, GobboError> {
    if !(0..=60).contains(&i.depth) {
        return err(format!("depth must be an integer 0 to 60, got {}", i.depth));
    }
    let depth = i.depth as u32;
    let path: BigInt = match i.path_int.parse() {
        Ok(p) if i.path_int.bytes().all(|b| b.is_ascii_digit()) => p,
        _ => return err(format!("pathInt is not a non-negative integer: {:?}", i.path_int)),
    };
    if path >= (BigInt::from(1) << (3 * depth as usize)) {
        return err(format!("pathInt {path} is outside depth {depth}"));
    }
    let (temporal_ms, temporal_rest_fs) = split_time(&i.temporal)?;
    if !(0..=MAX_SAFE_INTEGER).contains(&i.created_at_ms) {
        return err(format!("createdAt is out of range: {}", i.created_at_ms));
    }
    let fact_kind = if i.fact_kind.is_empty() { "raw_measurement" } else { i.fact_kind.as_str() };
    let kind_index = match STAMP_VECTOR_FACT_KINDS.iter().position(|k| *k == fact_kind) {
        Some(k) => k,
        None => return err(format!("factKind {fact_kind:?} is not one of the five kinds")),
    };

    let mut vec = vec![0.0f64; STAMP_VECTOR_LENGTH];
    let centre = voxel_center_ecef_pm(&path, depth);
    let pm_per_m = BigInt::from(1_000_000_000_000i64);
    for (axis, pm) in [&centre.x, &centre.y, &centre.z].into_iter().enumerate() {
        let whole: BigInt = pm / &pm_per_m; // rounds toward zero
        let rest: BigInt = pm - &whole * &pm_per_m;
        vec[2 * axis] = i64::try_from(&whole).expect("fits") as f64;
        vec[2 * axis + 1] = i64::try_from(&rest).expect("fits") as f64;
    }
    vec[6] = depth as f64;
    vec[7] = temporal_ms;
    vec[8] = temporal_rest_fs;
    vec[9] = i.created_at_ms as f64;

    if let Some(n) = point_number(&i.point) {
        vec[10] = 1.0;
        vec[11] = n;
    }
    let pairs = [
        (12, optional_number("pointError", i.point_error, true)?),
        (14, optional_number("positionErrorM", i.position_error_m, true)?),
        (16, optional_number("lat", i.lat, false)?),
        (18, optional_number("lon", i.lon, false)?),
        (20, optional_number("alt", i.alt, false)?),
    ];
    for (index, value) in pairs {
        if let Some(v) = value {
            vec[index] = 1.0;
            vec[index + 1] = v;
        }
    }
    vec[22 + kind_index] = 1.0;

    let point_text = match i.point_value.as_deref() {
        Some(v) if !v.is_empty() => v,
        _ => i.point.as_str(),
    };
    let texts: [Option<&str>; 5] = [
        Some(i.assignment.as_str()),
        Some(i.metric.as_str()),
        Some(point_text),
        i.point_unit.as_deref(),
        i.source.as_deref(),
    ];
    for (block, text) in STAMP_VECTOR_TEXT_BLOCKS.iter().zip(texts) {
        hash_text(&mut vec, block.0, block.1, block.2, text, as_written)?;
    }
    Ok(vec)
}
