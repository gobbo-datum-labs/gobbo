// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

use crate::{err, GobboError};
use alloc::format;
use alloc::string::{String, ToString};
use sha2::{Digest, Sha256};
use unicode_normalization::UnicodeNormalization;

pub const DATUM_ID: &str = "gobbo:v1";
pub const CANONICAL_V2_VERSION_LINE: &str = "stampv:2";
const MAX_SAFE_INTEGER: i64 = 9_007_199_254_740_991;

/// The 14-field tuple hashed into a `stamp_id` (the datum id is fixed).
#[derive(Debug, Clone, Default, PartialEq)]
pub struct CanonicalStampInput {
    pub path_oct: Option<String>,
    pub path_int: String,
    pub depth: i64,
    /// Integer milliseconds since the Unix epoch, UTC.
    pub temporal_ms: i64,
    pub assignment: String,
    pub metric: String,
    pub point: String,
    pub point_value: Option<String>,
    pub lat: Option<f64>,
    pub lon: Option<f64>,
    pub alt: Option<f64>,
    pub source: String,
    /// Integer milliseconds since the Unix epoch, UTC.
    pub created_at_ms: i64,
}

pub(crate) fn normalize_field(field: &str, value: &str) -> Result<String, GobboError> {
    let nfc: String = value.nfc().collect();
    for ch in nfc.chars() {
        let cp = ch as u32;
        if cp <= 0x1F || cp == 0x7F {
            return err(format!(
                "stampv:2 field \"{field}\" contains forbidden control character U+{cp:04X}"
            ));
        }
    }
    Ok(nfc)
}

/// Format a float64 exactly as ECMAScript `Number::toString(10)`.
pub fn js_number_string(x: f64) -> Result<String, GobboError> {
    if !x.is_finite() {
        return err(format!("stampv:2 rejects non-finite numeric field value: {x}"));
    }
    if x == 0.0 {
        return Ok("0".to_string());
    }
    let negative = x < 0.0;
    // `{:e}` gives the shortest digits that round-trip, as d[.ddd]e<exp>.
    let sci = format!("{:e}", if negative { -x } else { x });
    let (mantissa, exp) = sci.split_once('e').expect("exponent");
    let exp10: i32 = exp.parse().expect("exponent digits");
    let digits: String = mantissa.chars().filter(|c| *c != '.').collect();
    let digits = tie_to_even(x.abs(), &digits, exp10).unwrap_or(digits);
    let k = digits.len() as i32;
    let n = exp10 + 1;
    let out = if k <= n && n <= 21 {
        format!("{digits}{}", "0".repeat((n - k) as usize))
    } else if 0 < n && n <= 21 {
        format!("{}.{}", &digits[..n as usize], &digits[n as usize..])
    } else if -6 < n && n <= 0 {
        format!("0.{}{digits}", "0".repeat((-n) as usize))
    } else {
        let e = n - 1;
        let rest = if k > 1 { format!(".{}", &digits[1..]) } else { String::new() };
        format!("{}{rest}e{}{}", &digits[..1], if e >= 0 { "+" } else { "-" }, e.abs())
    };
    Ok(if negative { format!("-{out}") } else { out })
}

/// The number rule's tie case. When the value sits exactly halfway between
/// two shortest digit strings that both read back to it, ECMAScript takes the
/// one whose last digit is even; `{:e}` takes the upper one. Returns the even
/// string when it differs from `digits`, by whole-number arithmetic only.
fn tie_to_even(x_abs: f64, digits: &str, exp10: i32) -> Option<String> {
    let bits = x_abs.to_bits();
    let raw_exp = ((bits >> 52) & 0x7ff) as i32;
    if raw_exp == 0 {
        return None; // subnormal: its exact digits are far longer than any tie
    }
    let mut m: u64 = (bits & ((1u64 << 52) - 1)) | (1u64 << 52);
    let mut f = 1075 - raw_exp; // value = m / 2^f
    if f <= 0 {
        return None; // a whole number cannot sit on a tie that reads back
    }
    while m & 1 == 0 && f > 0 {
        m >>= 1;
        f -= 1;
    }
    if f == 0 || f > 27 {
        return None;
    }
    // value = m * 5^f / 10^f, so the exact significant digits are those of m * 5^f.
    let exact = ((m as u128) * 5u128.pow(f as u32)).to_string();
    let k = digits.len();
    if exact.len() != k + 1 || !exact.ends_with('5') {
        return None;
    }
    let lower = &exact[..k];
    let last = lower.as_bytes()[k - 1] - b'0';
    let want: String = if last % 2 == 0 {
        lower.to_string()
    } else {
        // lower ends in an odd digit, so adding one cannot carry
        let mut b = lower.as_bytes().to_vec();
        b[k - 1] += 1;
        String::from_utf8(b).ok()?
    };
    if want == digits {
        return None;
    }
    // Only when the even string also reads back to the same number.
    let text = format!("{}.{}e{}", &want[..1], &want[1..], exp10);
    let text = if k == 1 { format!("{}e{}", want, exp10) } else { text };
    match text.parse::<f64>() {
        Ok(v) if v == x_abs => Some(want),
        _ => None,
    }
}

/// Floor a lossless epoch string (seconds through femtoseconds, scale by
/// digit count) to integer Unix milliseconds. `None` when not an integer string.
pub fn temporal_ms_from_temporal(temporal: &str) -> Option<i64> {
    let int_part = temporal.trim().split('.').next().unwrap_or("");
    if int_part.is_empty() || !int_part.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    let big: u128 = int_part.parse().ok()?;
    let ms = match int_part.len() {
        22.. => big / 1_000_000_000_000,
        17..=21 => big / 1_000_000,
        15..=16 => big / 1_000,
        12..=14 => big,
        _ => big * 1000,
    };
    i64::try_from(ms).ok()
}

fn integer_field(field: &str, v: i64) -> Result<String, GobboError> {
    if v.abs() > MAX_SAFE_INTEGER {
        return err(format!(
            "stampv:2 field \"{field}\" exceeds the IEEE-754 safe-integer range: {v}"
        ));
    }
    Ok(v.to_string())
}

fn number_field(v: Option<f64>) -> Result<String, GobboError> {
    match v {
        None => Ok(String::new()),
        Some(x) => js_number_string(x),
    }
}

pub(crate) fn line(key: &str, value: &str) -> String {
    format!("{key}:{}:{value}", value.len())
}

/// Build the frozen `stampv:2` canonical string.
pub fn to_canonical_string_v2(s: &CanonicalStampInput) -> Result<String, GobboError> {
    if s.depth < 0 {
        return err(format!("stampv:2 field \"depth\" must be >= 0, got: {}", s.depth));
    }
    let lines = [
        CANONICAL_V2_VERSION_LINE.to_string(),
        line("datumId", DATUM_ID),
        line("pathOct", &normalize_field("pathOct", s.path_oct.as_deref().unwrap_or(""))?),
        line("pathInt", &normalize_field("pathInt", &s.path_int)?),
        line("depth", &integer_field("depth", s.depth)?),
        line("temporal", &integer_field("temporalMs", s.temporal_ms)?),
        line("assignment", &normalize_field("assignment", &s.assignment)?),
        line("metric", &normalize_field("metric", &s.metric)?),
        line("point", &normalize_field("point", &s.point)?),
        line("pointValue", &normalize_field("pointValue", s.point_value.as_deref().unwrap_or(""))?),
        line("lat", &number_field(s.lat)?),
        line("lon", &number_field(s.lon)?),
        line("alt", &number_field(s.alt)?),
        line("source", &normalize_field("source", &s.source)?),
        line("createdAt", &integer_field("createdAtMs", s.created_at_ms)?),
    ];
    Ok(lines.join("\n"))
}

/// SHA-256 over the UTF-8 canonical bytes, 64 lowercase hex characters.
pub fn compute_stamp_id(canonical: &str) -> String {
    let digest = Sha256::digest(canonical.as_bytes());
    digest.iter().map(|b| format!("{b:02x}")).collect()
}

/// `stamp_id` for a canonical input tuple.
pub fn stamp_id_v2(s: &CanonicalStampInput) -> Result<String, GobboError> {
    Ok(compute_stamp_id(&to_canonical_string_v2(s)?))
}
