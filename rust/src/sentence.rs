// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

use crate::canonical::{js_number_string, temporal_ms_from_temporal};
use crate::{err, GobboError};
use alloc::format;
use alloc::string::{String, ToString};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum Tense {
    /// A STAMP: "... metric of value".
    #[default]
    Present,
    /// An E-STAMP: "... metric will be value".
    Future,
}

/// What the STAMP sentence is built from. Absent parts are left out.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct SentenceInput {
    pub path_oct: Option<String>,
    pub path_int: Option<String>,
    pub depth: i64,
    /// ISO-8601 time or a lossless epoch integer string.
    pub time: String,
    pub assignment: String,
    pub metric: String,
    pub point: String,
    pub point_unit: Option<String>,
    /// One-sigma uncertainty of the Point, in the same unit.
    pub point_error: Option<f64>,
    pub source: Option<String>,
    pub tense: Tense,
    /// E-STAMP only: when the forecast was made.
    pub issued_at: Option<String>,
}

fn days_from_civil(y: i64, m: i64, d: i64) -> i64 {
    let y = if m <= 2 { y - 1 } else { y };
    let era = if y >= 0 { y } else { y - 399 } / 400;
    let yoe = y - era * 400;
    let doy = (153 * (if m > 2 { m - 3 } else { m + 9 }) + 2) / 5 + d - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    era * 146_097 + doe - 719_468
}

fn civil_from_days(z: i64) -> (i64, i64, i64) {
    let z = z + 719_468;
    let era = if z >= 0 { z } else { z - 146_096 } / 146_097;
    let doe = z - era * 146_097;
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    (yoe + era * 400 + if m <= 2 { 1 } else { 0 }, m, d)
}

fn iso_from_ms(ms: i64) -> String {
    let days = ms.div_euclid(86_400_000);
    let rem = ms.rem_euclid(86_400_000);
    let (y, mo, d) = civil_from_days(days);
    format!(
        "{y:04}-{mo:02}-{d:02}T{:02}:{:02}:{:02}.{:03}Z",
        rem / 3_600_000,
        rem / 60_000 % 60,
        rem / 1000 % 60,
        rem % 1000
    )
}

fn num(s: &str) -> Option<i64> {
    if s.is_empty() || !s.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    s.parse().ok()
}

/// Strict ISO-8601: `YYYY-MM-DDTHH:MM[:SS[.fff]]` with `Z`, `±HH:MM` or no zone (UTC).
fn parse_iso_ms(raw: &str) -> Option<i64> {
    if !raw.is_ascii() || raw.len() < 16 {
        return None;
    }
    let b = raw.as_bytes();
    if b[4] != b'-' || b[7] != b'-' || b[10] != b'T' || b[13] != b':' {
        return None;
    }
    let (y, mo, d) = (num(&raw[0..4])?, num(&raw[5..7])?, num(&raw[8..10])?);
    let (h, mi) = (num(&raw[11..13])?, num(&raw[14..16])?);
    let mut rest = &raw[16..];
    let mut sec = 0;
    let mut ms = 0;
    if rest.starts_with(':') {
        if rest.len() < 3 {
            return None;
        }
        sec = num(&rest[1..3])?;
        rest = &rest[3..];
        if rest.starts_with('.') {
            let digits: String = rest[1..].chars().take_while(|c| c.is_ascii_digit()).collect();
            if digits.is_empty() {
                return None;
            }
            rest = &rest[1 + digits.len()..];
            let padded = format!("{digits:0<3}");
            ms = num(&padded[..3])?;
        }
    }
    let offset_min = match rest {
        "" | "Z" => 0,
        _ => {
            let rb = rest.as_bytes();
            if rest.len() != 6 || (rb[0] != b'+' && rb[0] != b'-') || rb[3] != b':' {
                return None;
            }
            let v = num(&rest[1..3])? * 60 + num(&rest[4..6])?;
            if rb[0] == b'-' { -v } else { v }
        }
    };
    if !(1..=12).contains(&mo) || !(1..=31).contains(&d) || h > 23 || mi > 59 || sec > 59 {
        return None;
    }
    if civil_from_days(days_from_civil(y, mo, d)) != (y, mo, d) {
        return None;
    }
    Some(
        days_from_civil(y, mo, d) * 86_400_000 + (h * 60 + mi - offset_min) * 60_000 + sec * 1000 + ms,
    )
}

/// ISO-8601 UTC with milliseconds for a parseable time; the text itself otherwise.
pub fn format_time_phrase(temporal: &str) -> String {
    let raw = temporal.trim();
    if let Some(ms) = temporal_ms_from_temporal(raw) {
        return iso_from_ms(ms);
    }
    match parse_iso_ms(raw) {
        Some(ms) => iso_from_ms(ms),
        None => raw.to_string(),
    }
}

fn possessive(assignment: &str) -> String {
    let s = assignment.trim();
    if s.is_empty() {
        "unknown's".to_string()
    } else if s.ends_with('s') || s.ends_with('S') {
        format!("{s}'")
    } else {
        format!("{s}'s")
    }
}

/// Build the STAMP sentence (present tense) or its E-STAMP future tense.
pub fn build_stamp_sentence(i: &SentenceInput) -> Result<String, GobboError> {
    let voxel = match i.path_oct.as_deref() {
        Some(p) if !p.is_empty() => p.to_string(),
        _ => i.path_int.clone().filter(|p| !p.is_empty()).unwrap_or_else(|| "0".to_string()),
    };
    let unit = i.point_unit.as_deref().unwrap_or("").trim();
    let value = if unit.is_empty() { i.point.clone() } else { format!("{} {unit}", i.point) };
    let value = value.trim();
    let value = if value.is_empty() { "—" } else { value };
    let metric = i.metric.trim();
    let metric = if metric.is_empty() { "value" } else { metric };
    let verb = match i.tense {
        Tense::Present => "of",
        Tense::Future => "will be",
    };
    let mut out = format!(
        "At {voxel}@{} at {}, {} {metric} {verb} {value}",
        i.depth,
        format_time_phrase(&i.time),
        possessive(&i.assignment)
    );
    if let Some(e) = i.point_error {
        if !e.is_finite() || e < 0.0 {
            return err(format!("point_error must be a finite number >= 0, got {e}"));
        }
        out.push_str(&format!(" ±{}", js_number_string(e)?));
    }
    if let Some(src) = i.source.as_deref().map(str::trim).filter(|s| !s.is_empty()) {
        out.push_str(&format!(", per {src}"));
    }
    if i.tense == Tense::Future {
        if let Some(issued) = i.issued_at.as_deref().filter(|s| !s.is_empty()) {
            out.push_str(&format!(", issued {}", format_time_phrase(issued)));
        }
    }
    out.push('.');
    Ok(out)
}
