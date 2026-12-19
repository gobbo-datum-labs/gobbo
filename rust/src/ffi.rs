// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

//! C ABI over the same code, declared in `c/gobbo.h`.
//!
//! Every returned string is owned by the caller and must be released with
//! `gobbo_string_free`. A null return means the input was refused.

use crate::{
    build_stamp_sentence, build_stamp_vector, compute_gobbo, compute_gobbo_high, lla_to_ecef_pm, stamp_id_v2, voxel_center_ecef_pm,
    CanonicalStampInput, EcefPm, SentenceInput, StampVectorInput, Tense, MAX_DEPTH, STAMP_VECTOR_LENGTH,
};
use alloc::ffi::CString;
use alloc::format;
use alloc::string::{String, ToString};
use core::ffi::{c_char, c_int, CStr};

unsafe fn opt(p: *const c_char) -> Option<String> {
    if p.is_null() {
        None
    } else {
        CStr::from_ptr(p).to_str().ok().map(str::to_string)
    }
}

unsafe fn req(p: *const c_char) -> Option<String> {
    opt(p)
}

unsafe fn num(p: *const f64) -> Option<f64> {
    if p.is_null() { None } else { Some(*p) }
}

fn out(s: Option<String>) -> *mut c_char {
    match s.and_then(|s| CString::new(s).ok()) {
        Some(c) => c.into_raw(),
        None => core::ptr::null_mut(),
    }
}

/// `stamp_id` (64 hex characters). Optional text fields and optional numbers
/// may be null.
///
/// # Safety
/// Text pointers must be null or valid NUL-terminated UTF-8; number pointers
/// must be null or point to a double.
#[no_mangle]
pub unsafe extern "C" fn gobbo_stamp_id(
    path_oct: *const c_char,
    path_int: *const c_char,
    depth: i64,
    temporal_ms: i64,
    assignment: *const c_char,
    metric: *const c_char,
    point: *const c_char,
    point_value: *const c_char,
    lat: *const f64,
    lon: *const f64,
    alt: *const f64,
    source: *const c_char,
    created_at_ms: i64,
) -> *mut c_char {
    let build = || {
        Some(CanonicalStampInput {
            path_oct: opt(path_oct),
            path_int: req(path_int)?,
            depth,
            temporal_ms,
            assignment: req(assignment)?,
            metric: req(metric)?,
            point: req(point)?,
            point_value: opt(point_value),
            lat: num(lat),
            lon: num(lon),
            alt: num(alt),
            source: req(source)?,
            created_at_ms,
        })
    };
    out(build().and_then(|i| stamp_id_v2(&i).ok()))
}

/// The STAMP sentence. `future` non-zero gives the E-STAMP future tense.
///
/// # Safety
/// Text pointers must be null or valid NUL-terminated UTF-8; `point_error`
/// must be null or point to a double.
#[no_mangle]
pub unsafe extern "C" fn gobbo_stamp_sentence(
    path_oct: *const c_char,
    path_int: *const c_char,
    depth: i64,
    time: *const c_char,
    assignment: *const c_char,
    metric: *const c_char,
    point: *const c_char,
    point_unit: *const c_char,
    point_error: *const f64,
    source: *const c_char,
    future: c_int,
    issued_at: *const c_char,
) -> *mut c_char {
    let build = || {
        Some(SentenceInput {
            path_oct: opt(path_oct),
            path_int: opt(path_int),
            depth,
            time: req(time)?,
            assignment: req(assignment)?,
            metric: req(metric)?,
            point: req(point)?,
            point_unit: opt(point_unit),
            point_error: num(point_error),
            source: opt(source),
            tense: if future != 0 { Tense::Future } else { Tense::Present },
            issued_at: opt(issued_at),
        })
    };
    out(build().and_then(|i| build_stamp_sentence(&i).ok()))
}

fn xyz(p: EcefPm) -> String {
    format!("{},{},{}", p.x, p.y, p.z)
}

fn depth_arg(depth: c_int) -> Option<u32> {
    u32::try_from(depth).ok().filter(|d| *d <= MAX_DEPTH)
}

/// The Gobbo Voxel at `depth` (0 to 60) that holds a point, as its integer
/// path in decimal digits.
#[no_mangle]
pub extern "C" fn gobbo_voxel_path_int(lat: f64, lon: f64, alt: f64, depth: c_int) -> *mut c_char {
    out(depth_arg(depth).and_then(|d| compute_gobbo(lat, lon, alt, d).ok()).map(|v| v.path_int.to_string()))
}

/// The same Gobbo Voxel as octal digits, one per level.
#[no_mangle]
pub extern "C" fn gobbo_voxel_path_oct(lat: f64, lon: f64, alt: f64, depth: c_int) -> *mut c_char {
    out(depth_arg(depth).and_then(|d| compute_gobbo(lat, lon, alt, d).ok()).map(|v| v.path_oct()))
}

/// Depth of the deepest Gobbo Voxel that fully holds a sphere of radius
/// `precision_m` metres around a point. Returns -1 when the point is refused.
#[no_mangle]
pub extern "C" fn gobbo_depth_for_precision(lat: f64, lon: f64, alt: f64, precision_m: f64) -> c_int {
    compute_gobbo_high(lat, lon, alt, precision_m).map(|v| v.depth as c_int).unwrap_or(-1)
}

/// A point in ECEF integer picometres, as `x,y,z` in decimal digits.
#[no_mangle]
pub extern "C" fn gobbo_lla_to_ecef_pm(lat: f64, lon: f64, alt: f64) -> *mut c_char {
    out(lla_to_ecef_pm(lat, lon, alt).ok().map(xyz))
}

/// The centre of a Gobbo Voxel in ECEF integer picometres, as `x,y,z`.
///
/// # Safety
/// `path_int` must be null or valid NUL-terminated UTF-8.
#[no_mangle]
pub unsafe extern "C" fn gobbo_voxel_center_ecef_pm(path_int: *const c_char, depth: c_int) -> *mut c_char {
    let build = || {
        let d = depth_arg(depth)?;
        let p: num_bigint::BigInt = req(path_int)?.parse().ok()?;
        crate::path_int_to_path_oct(&p, d).ok()?;
        Some(xyz(voxel_center_ecef_pm(&p, d)))
    };
    out(build())
}

/// The way back: the centre of a Gobbo Voxel as latitude and longitude in
/// degrees and altitude in metres. Writes three doubles to `out_lla` and
/// returns 0, or returns -1 when the address is refused.
///
/// # Safety
/// `path_int` must be null or valid NUL-terminated UTF-8; `out_lla` must
/// have room for three doubles.
#[no_mangle]
pub unsafe extern "C" fn gobbo_voxel_center_lla(path_int: *const c_char, depth: c_int, out_lla: *mut f64) -> c_int {
    if out_lla.is_null() {
        return -1;
    }
    let build = || {
        let d = depth_arg(depth)?;
        let p: num_bigint::BigInt = req(path_int)?.parse().ok()?;
        crate::path_int_to_path_oct(&p, d).ok()?;
        Some(crate::voxel_center_lla(&p, d))
    };
    match build() {
        Some(lla) => {
            core::ptr::copy_nonoverlapping(lla.as_ptr(), out_lla, 3);
            0
        }
        None => -1,
    }
}

/// The STAMP vector (`spec/STAMP_VECTOR.md`): writes 512 doubles to `out`
/// and returns 0, or returns -1 and writes nothing when the record is refused.
///
/// # Safety
/// Text pointers must be null or valid NUL-terminated UTF-8; number pointers
/// must be null or point to a double; `out` must have room for 512 doubles.
#[no_mangle]
pub unsafe extern "C" fn gobbo_stamp_vector(
    path_int: *const c_char,
    depth: i64,
    temporal: *const c_char,
    assignment: *const c_char,
    metric: *const c_char,
    point: *const c_char,
    point_value: *const c_char,
    lat: *const f64,
    lon: *const f64,
    alt: *const f64,
    source: *const c_char,
    created_at_ms: i64,
    point_unit: *const c_char,
    point_error: *const f64,
    position_error_m: *const f64,
    fact_kind: *const c_char,
    out: *mut f64,
) -> c_int {
    if out.is_null() {
        return -1;
    }
    let build = || {
        Some(StampVectorInput {
            path_int: req(path_int)?,
            depth,
            temporal: req(temporal)?,
            assignment: req(assignment)?,
            metric: req(metric)?,
            point: req(point)?,
            point_value: opt(point_value),
            lat: num(lat),
            lon: num(lon),
            alt: num(alt),
            source: opt(source),
            created_at_ms,
            point_unit: opt(point_unit),
            point_error: num(point_error),
            position_error_m: num(position_error_m),
            fact_kind: opt(fact_kind).unwrap_or_default(),
        })
    };
    match build().and_then(|i| build_stamp_vector(&i).ok()) {
        Some(v) => {
            core::ptr::copy_nonoverlapping(v.as_ptr(), out, STAMP_VECTOR_LENGTH);
            0
        }
        None => -1,
    }
}

// ---- The exactitude line (spec/STAMP_LINE_3.md) ----

fn big(p: Option<String>) -> Option<num_bigint::BigInt> {
    let s = p?;
    if s.is_empty() || !s.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    s.parse().ok()
}

/// The Gobbo Voxel of a position under identity epoch 3, as `pathInt@depth`.
/// `error_m` null means the error is not stated (depth 60, no weight claim).
///
/// # Safety
/// `error_m` must be null or point to a double.
#[no_mangle]
pub unsafe extern "C" fn gobbo_voxel_for_error(lat: f64, lon: f64, alt: f64, error_m: *const f64) -> *mut c_char {
    out(crate::voxel_for_error(lat, lon, alt, num(error_m)).ok().map(|(p, d)| format!("{p}@{d}")))
}

/// 1 when voxel A holds voxel B, 0 when it does not, -1 when an address is
/// refused.
///
/// # Safety
/// Text pointers must be null or valid NUL-terminated UTF-8.
#[no_mangle]
pub unsafe extern "C" fn gobbo_voxel_contains(path_a: *const c_char, depth_a: i64, path_b: *const c_char, depth_b: i64) -> c_int {
    let build = || crate::voxel_contains(&big(opt(path_a))?, depth_a, &big(opt(path_b))?, depth_b).ok();
    match build() {
        Some(true) => 1,
        Some(false) => 0,
        None => -1,
    }
}

/// Time text (1 to 31 ASCII digits, scale by digit count) as integer
/// milliseconds written to `out_ms`. Returns 0, or -1 when refused.
///
/// # Safety
/// `text` must be null or valid NUL-terminated UTF-8; `out_ms` must point to
/// an int64.
#[no_mangle]
pub unsafe extern "C" fn gobbo_time_ms_from_text(text: *const c_char, out_ms: *mut i64) -> c_int {
    if out_ms.is_null() {
        return -1;
    }
    match opt(text).and_then(|t| crate::time_ms_from_text(&t).ok()) {
        Some(ms) => {
            *out_ms = ms;
            0
        }
        None => -1,
    }
}

#[allow(clippy::too_many_arguments)]
unsafe fn stamp3(
    path_int: *const c_char,
    depth: i64,
    temporal_ms: i64,
    assignment: *const c_char,
    metric: *const c_char,
    point: *const c_char,
    point_value: *const c_char,
    lat: *const f64,
    lon: *const f64,
    alt: *const f64,
    lat_text: *const c_char,
    lon_text: *const c_char,
    alt_text: *const c_char,
    position_error: *const f64,
    point_error: *const f64,
    fact_kind: *const c_char,
    source: *const c_char,
    created_at_ms: i64,
) -> Option<crate::Stamp3> {
    Some(crate::Stamp3 {
        path_int: big(opt(path_int))?,
        depth,
        temporal_ms,
        assignment: req(assignment)?,
        metric: req(metric)?,
        point: req(point)?,
        source: req(source)?,
        created_at_ms,
        fact_kind: req(fact_kind)?,
        position_error: num(position_error),
        point_value: opt(point_value),
        lat: num(lat),
        lon: num(lon),
        alt: num(alt),
        lat_text: opt(lat_text),
        lon_text: opt(lon_text),
        alt_text: opt(alt_text),
        point_error: num(point_error),
    })
}

/// The `stampv:3` record ID (64 hex characters). `position_error` null means
/// "not stated".
///
/// # Safety
/// Text pointers must be null or valid NUL-terminated UTF-8; number pointers
/// must be null or point to a double.
#[no_mangle]
pub unsafe extern "C" fn gobbo_stamp_id_3(
    path_int: *const c_char,
    depth: i64,
    temporal_ms: i64,
    assignment: *const c_char,
    metric: *const c_char,
    point: *const c_char,
    point_value: *const c_char,
    lat: *const f64,
    lon: *const f64,
    alt: *const f64,
    lat_text: *const c_char,
    lon_text: *const c_char,
    alt_text: *const c_char,
    position_error: *const f64,
    point_error: *const f64,
    fact_kind: *const c_char,
    source: *const c_char,
    created_at_ms: i64,
) -> *mut c_char {
    let s = stamp3(
        path_int, depth, temporal_ms, assignment, metric, point, point_value, lat, lon, alt, lat_text, lon_text, alt_text,
        position_error, point_error, fact_kind, source, created_at_ms,
    );
    out(s.and_then(|s| crate::stamp_id_3(&s).ok()))
}

/// The STAMP vector of a record of the exactitude line (spec section 10):
/// writes 512 doubles to `out` and returns 0, or returns -1 and writes
/// nothing when the record is refused. Same arguments as `gobbo_stamp_id_3`.
///
/// # Safety
/// Text pointers must be null or valid NUL-terminated UTF-8; number pointers
/// must be null or point to a double; `out` must have room for 512 doubles.
#[no_mangle]
pub unsafe extern "C" fn gobbo_stamp_vector_3(
    path_int: *const c_char,
    depth: i64,
    temporal_ms: i64,
    assignment: *const c_char,
    metric: *const c_char,
    point: *const c_char,
    point_value: *const c_char,
    lat: *const f64,
    lon: *const f64,
    alt: *const f64,
    lat_text: *const c_char,
    lon_text: *const c_char,
    alt_text: *const c_char,
    position_error: *const f64,
    point_error: *const f64,
    fact_kind: *const c_char,
    source: *const c_char,
    created_at_ms: i64,
    out: *mut f64,
) -> c_int {
    if out.is_null() {
        return -1;
    }
    let s = stamp3(
        path_int, depth, temporal_ms, assignment, metric, point, point_value, lat, lon, alt, lat_text, lon_text, alt_text,
        position_error, point_error, fact_kind, source, created_at_ms,
    );
    match s.and_then(|s| crate::stamp_vector_3(&s).ok()) {
        Some(v) => {
            core::ptr::copy_nonoverlapping(v.as_ptr(), out, STAMP_VECTOR_LENGTH);
            0
        }
        None => -1,
    }
}

/// The `factv:1` fact ID (64 hex characters): the same for every record of
/// the same fact.
///
/// # Safety
/// Text pointers must be null or valid NUL-terminated UTF-8.
#[no_mangle]
pub unsafe extern "C" fn gobbo_fact_id(
    path_int: *const c_char,
    depth: i64,
    temporal_ms: i64,
    assignment: *const c_char,
    metric: *const c_char,
    point: *const c_char,
) -> *mut c_char {
    let build = || {
        Some(crate::Stamp3 {
            path_int: big(opt(path_int))?,
            depth,
            temporal_ms,
            assignment: req(assignment)?,
            metric: req(metric)?,
            point: req(point)?,
            source: String::new(),
            created_at_ms: 0,
            fact_kind: String::new(),
            position_error: None,
            point_value: None,
            lat: None,
            lon: None,
            alt: None,
            lat_text: None,
            lon_text: None,
            alt_text: None,
            point_error: None,
        })
    };
    out(build().and_then(|s| crate::fact_id(&s).ok()))
}

/// The written address `gv1:<depth>:<pathInt>:<cc>`.
///
/// # Safety
/// `path_int` must be null or valid NUL-terminated UTF-8.
#[no_mangle]
pub unsafe extern "C" fn gobbo_format_address(path_int: *const c_char, depth: i64) -> *mut c_char {
    out(big(opt(path_int)).and_then(|p| crate::format_address(&p, depth).ok()))
}

/// Reads a written address back as `pathInt@depth`; null when the text or
/// its check digits are wrong.
///
/// # Safety
/// `text` must be null or valid NUL-terminated UTF-8.
#[no_mangle]
pub unsafe extern "C" fn gobbo_parse_address(text: *const c_char) -> *mut c_char {
    out(opt(text).and_then(|t| crate::parse_address(&t).ok()).map(|(p, d)| format!("{p}@{d}")))
}

// ---- The size line (spec/STAMP_LINE_4.md) ----

/// The Gobbo Voxel of a position given as numbers, as `pathInt@depth`: the
/// stated position at the size the stated error calls for. `alt` null means
/// the height is not stated; `error_m` null means the error is not stated
/// (read as exact, depth 60).
///
/// # Safety
/// `alt` and `error_m` must be null or point to a double.
#[no_mangle]
pub unsafe extern "C" fn gobbo_voxel_for_error_4(lat: f64, lon: f64, alt: *const f64, error_m: *const f64) -> *mut c_char {
    out(crate::voxel_for_error_4(lat, lon, num(alt), num(error_m)).ok().map(|(p, d)| format!("{p}@{d}")))
}

/// The Gobbo Voxel of a position given as letters, as `pathInt@depth`.
/// `alt` null means the height is not stated; `error` null means the error
/// is not stated.
///
/// # Safety
/// Text pointers must be null or valid NUL-terminated UTF-8.
#[no_mangle]
pub unsafe extern "C" fn gobbo_voxel_for_text(
    lat: *const c_char,
    lon: *const c_char,
    alt: *const c_char,
    error: *const c_char,
) -> *mut c_char {
    let build = || {
        let (la, lo) = (req(lat)?, req(lon)?);
        crate::voxel_for_text(&la, &lo, opt(alt).as_deref(), opt(error).as_deref()).ok()
    };
    out(build().map(|(p, d)| format!("{p}@{d}")))
}

/// The float64 of a decimal text, read by whole numbers. Returns 0 and
/// writes `out_value`, or -1 when the text is refused.
///
/// # Safety
/// `text` must be null or valid NUL-terminated UTF-8; `out_value` must point
/// to a double.
#[no_mangle]
pub unsafe extern "C" fn gobbo_decimal_float64(text: *const c_char, out_value: *mut f64) -> c_int {
    if out_value.is_null() {
        return -1;
    }
    match opt(text).and_then(|t| crate::decimal_float64(&t).ok()) {
        Some(v) => {
            *out_value = v;
            0
        }
        None => -1,
    }
}

/// The time cell a text names, as `canonical|level|startFs|endFs`.
///
/// # Safety
/// `text` must be null or valid NUL-terminated UTF-8.
#[no_mangle]
pub unsafe extern "C" fn gobbo_time_cell(text: *const c_char) -> *mut c_char {
    out(opt(text)
        .and_then(|t| crate::time_cell(&t).ok())
        .map(|c| format!("{}|{}|{}|{}", c.text, c.level, c.start_fs, c.end_fs)))
}

/// The canonical time text of a Unix count (decimal digits, may be negative)
/// in a stated unit: s, ms, us, ns or fs.
///
/// # Safety
/// Text pointers must be null or valid NUL-terminated UTF-8.
#[no_mangle]
pub unsafe extern "C" fn gobbo_time_cell_from_unix(count: *const c_char, unit: *const c_char) -> *mut c_char {
    let build = || {
        let (c, u) = (req(count)?, req(unit)?);
        let digits = c.strip_prefix('-').unwrap_or(&c);
        if digits.is_empty() || digits.len() > 36 || !digits.bytes().all(|b| b.is_ascii_digit()) {
            return None;
        }
        crate::time_cell_from_unix(c.parse::<i128>().ok()?, &u).ok()
    };
    out(build().map(|c| c.text))
}

/// 1 when time cell A contains time cell B, 0 when not, -1 when a text is
/// refused.
///
/// # Safety
/// Text pointers must be null or valid NUL-terminated UTF-8.
#[no_mangle]
pub unsafe extern "C" fn gobbo_time_contains(a: *const c_char, b: *const c_char) -> c_int {
    let build = || crate::time_contains(&req(a)?, &req(b)?).ok();
    match build() {
        Some(true) => 1,
        Some(false) => 0,
        None => -1,
    }
}

#[allow(clippy::too_many_arguments)]
unsafe fn stamp4(
    path_int: *const c_char,
    depth: i64,
    temporal: *const c_char,
    assignment: *const c_char,
    metric: *const c_char,
    point: *const c_char,
    point_value: *const c_char,
    lat: *const f64,
    lon: *const f64,
    alt: *const f64,
    lat_text: *const c_char,
    lon_text: *const c_char,
    alt_text: *const c_char,
    position_error: *const f64,
    point_error: *const f64,
    fact_kind: *const c_char,
    source: *const c_char,
    created_at_ms: i64,
) -> Option<crate::Stamp4> {
    Some(crate::Stamp4 {
        path_int: big(opt(path_int))?,
        depth,
        temporal: req(temporal)?,
        assignment: req(assignment)?,
        metric: req(metric)?,
        point: req(point)?,
        source: req(source)?,
        created_at_ms,
        fact_kind: req(fact_kind)?,
        position_error: num(position_error),
        point_value: opt(point_value),
        lat: num(lat),
        lon: num(lon),
        alt: num(alt),
        lat_text: opt(lat_text),
        lon_text: opt(lon_text),
        alt_text: opt(alt_text),
        point_error: num(point_error),
    })
}

/// The `stampv:4` record ID (64 hex characters). `temporal` is the time
/// text; `position_error` null means "not stated"; `alt` null means the
/// height is not stated.
///
/// # Safety
/// Text pointers must be null or valid NUL-terminated UTF-8; number pointers
/// must be null or point to a double.
#[no_mangle]
pub unsafe extern "C" fn gobbo_stamp_id_4(
    path_int: *const c_char,
    depth: i64,
    temporal: *const c_char,
    assignment: *const c_char,
    metric: *const c_char,
    point: *const c_char,
    point_value: *const c_char,
    lat: *const f64,
    lon: *const f64,
    alt: *const f64,
    lat_text: *const c_char,
    lon_text: *const c_char,
    alt_text: *const c_char,
    position_error: *const f64,
    point_error: *const f64,
    fact_kind: *const c_char,
    source: *const c_char,
    created_at_ms: i64,
) -> *mut c_char {
    let s = stamp4(
        path_int, depth, temporal, assignment, metric, point, point_value, lat, lon, alt, lat_text, lon_text, alt_text,
        position_error, point_error, fact_kind, source, created_at_ms,
    );
    out(s.and_then(|s| crate::stamp_id_4(&s).ok()))
}

/// The STAMP vector of a record of the size line (`stampvec:2`): writes 512
/// doubles to `out` and returns 0, or returns -1 and writes nothing when the
/// record is refused. Same arguments as `gobbo_stamp_id_4`.
///
/// # Safety
/// Text pointers must be null or valid NUL-terminated UTF-8; number pointers
/// must be null or point to a double; `out` must have room for 512 doubles.
#[no_mangle]
pub unsafe extern "C" fn gobbo_stamp_vector_4(
    path_int: *const c_char,
    depth: i64,
    temporal: *const c_char,
    assignment: *const c_char,
    metric: *const c_char,
    point: *const c_char,
    point_value: *const c_char,
    lat: *const f64,
    lon: *const f64,
    alt: *const f64,
    lat_text: *const c_char,
    lon_text: *const c_char,
    alt_text: *const c_char,
    position_error: *const f64,
    point_error: *const f64,
    fact_kind: *const c_char,
    source: *const c_char,
    created_at_ms: i64,
    out: *mut f64,
) -> c_int {
    if out.is_null() {
        return -1;
    }
    let s = stamp4(
        path_int, depth, temporal, assignment, metric, point, point_value, lat, lon, alt, lat_text, lon_text, alt_text,
        position_error, point_error, fact_kind, source, created_at_ms,
    );
    match s.and_then(|s| crate::stamp_vector_4(&s).ok()) {
        Some(v) => {
            core::ptr::copy_nonoverlapping(v.as_ptr(), out, STAMP_VECTOR_LENGTH);
            0
        }
        None => -1,
    }
}

/// The `factv:2` fact ID (64 hex characters): the same for every record of
/// the same fact.
///
/// # Safety
/// Text pointers must be null or valid NUL-terminated UTF-8.
#[no_mangle]
pub unsafe extern "C" fn gobbo_fact_id_4(
    path_int: *const c_char,
    depth: i64,
    temporal: *const c_char,
    assignment: *const c_char,
    metric: *const c_char,
    point: *const c_char,
) -> *mut c_char {
    let build = || {
        Some(crate::Stamp4 {
            path_int: big(opt(path_int))?,
            depth,
            temporal: req(temporal)?,
            assignment: req(assignment)?,
            metric: req(metric)?,
            point: req(point)?,
            ..crate::Stamp4::default()
        })
    };
    out(build().and_then(|s| crate::fact_id_4(&s).ok()))
}

/// Two Gobbo Voxels compared, as `relation|centrePm|edgeAPm|edgeBPm`:
/// `relation` is `same`, `a_holds_b`, `b_holds_a` or `apart`; the distance is
/// centre to centre in whole picometres.
///
/// # Safety
/// Text pointers must be null or valid NUL-terminated UTF-8.
#[no_mangle]
pub unsafe extern "C" fn gobbo_compare_voxels(
    path_a: *const c_char,
    depth_a: i64,
    path_b: *const c_char,
    depth_b: i64,
) -> *mut c_char {
    let build = || crate::compare_voxels(&big(opt(path_a))?, depth_a, &big(opt(path_b))?, depth_b).ok();
    out(build().map(|c| format!("{}|{}|{}|{}", c.relation, c.centre_pm, c.edge_a_pm, c.edge_b_pm)))
}

/// One row of the level table (`spec/LEVELS.md`), as
/// `level|edgePm|dmsUnit|dmsDecimals|dmUnit|dmDecimals|ddDecimals|heightDecimals`.
/// Null when the level is not 0 to 60.
#[no_mangle]
pub extern "C" fn gobbo_level_row(level: i64) -> *mut c_char {
    out(crate::level_row(level).ok().map(|r| {
        format!(
            "{}|{}|{}|{}|{}|{}|{}|{}",
            r.level, r.edge_pm, r.dms_unit, r.dms_decimals, r.dm_unit, r.dm_decimals, r.dd_decimals, r.height_decimals
        )
    }))
}

/// A record of the size line from what a producer states. The position is
/// numbers (`lat`, `lon`, and `alt` when stated) or letters (`lat_text`,
/// `lon_text`, and `alt_text` when stated), never both. The position error
/// is a number or letters, or neither when none was recorded.
///
/// Returns eight lines joined by a line feed: stampId, factId, address, the
/// canonical time text, lat, lon, alt (empty when the height is not stated)
/// and positionError (`not stated` when there is none).
///
/// # Safety
/// Text pointers must be null or valid NUL-terminated UTF-8; number pointers
/// must be null or point to a double.
#[no_mangle]
pub unsafe extern "C" fn gobbo_make_record_4(
    time: *const c_char,
    assignment: *const c_char,
    metric: *const c_char,
    point: *const c_char,
    source: *const c_char,
    created_at_ms: i64,
    fact_kind: *const c_char,
    lat: *const f64,
    lon: *const f64,
    alt: *const f64,
    lat_text: *const c_char,
    lon_text: *const c_char,
    alt_text: *const c_char,
    position_error: *const f64,
    position_error_text: *const c_char,
    point_error: *const f64,
    point_value: *const c_char,
) -> *mut c_char {
    let build = || {
        let input = crate::RecordInput4 {
            time: req(time)?,
            assignment: req(assignment)?,
            metric: req(metric)?,
            point: req(point)?,
            source: req(source)?,
            created_at_ms,
            fact_kind: req(fact_kind)?,
            lat: num(lat),
            lon: num(lon),
            alt: num(alt),
            lat_text: opt(lat_text),
            lon_text: opt(lon_text),
            alt_text: opt(alt_text),
            position_error: num(position_error),
            position_error_text: opt(position_error_text),
            point_error: num(point_error),
            point_value: opt(point_value),
        };
        let r = crate::make_record_4(&input).ok()?;
        let number = |v: Option<f64>| v.and_then(|x| crate::js_number_string(x).ok()).unwrap_or_default();
        let error = match r.stamp.position_error {
            None => crate::NOT_STATED.to_string(),
            some => number(some),
        };
        Some(format!(
            "{}\n{}\n{}\n{}\n{}\n{}\n{}\n{}",
            r.stamp_id,
            r.fact_id,
            r.address,
            r.stamp.temporal,
            number(r.stamp.lat),
            number(r.stamp.lon),
            number(r.stamp.alt),
            error
        ))
    };
    out(build())
}

// ---- Directions by whole numbers (spec/DIRECTIONS.md) ----
//
// Whole numbers travel as decimal text, with a leading "-" when below zero.

/// A whole number written as decimal text; null or anything else is none.
fn whole(p: Option<String>) -> Option<num_bigint::BigInt> {
    let s = p?;
    let digits = s.strip_prefix('-').unwrap_or(&s);
    if digits.is_empty() || !digits.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    s.parse().ok()
}

unsafe fn whole3(a: *const c_char, b: *const c_char, c: *const c_char) -> Option<[num_bigint::BigInt; 3]> {
    Some([whole(opt(a))?, whole(opt(b))?, whole(opt(c))?])
}

fn joined(v: &[num_bigint::BigInt]) -> String {
    let mut s = String::new();
    for (i, c) in v.iter().enumerate() {
        if i > 0 {
            s.push('|');
        }
        s.push_str(&c.to_string());
    }
    s
}

/// The centre of a Gobbo Voxel in whole picometres from the Earth's centre,
/// as `x|y|z`.
///
/// # Safety
/// `path_int` must be null or valid NUL-terminated UTF-8.
#[no_mangle]
pub unsafe extern "C" fn gobbo_point_of_voxel(path_int: *const c_char, depth: i64) -> *mut c_char {
    let build = || crate::point_of_voxel(&whole(opt(path_int))?, depth).ok();
    out(build().map(|v| joined(&v)))
}

/// A stated latitude, longitude and height in whole picometres from the
/// Earth's centre, as `x|y|z`. A null `alt` means the height is not stated.
///
/// # Safety
/// `alt` must be null or point to a double.
#[no_mangle]
pub unsafe extern "C" fn gobbo_point_of_position(lat: f64, lon: f64, alt: *const f64) -> *mut c_char {
    out(crate::point_of_position(lat, lon, num(alt)).ok().map(|v| joined(&v)))
}

/// The whole number K that fixes straight down through the ellipsoid at a
/// point (`spec/DIRECTIONS.md` section 3).
///
/// # Safety
/// Text pointers must be null or valid NUL-terminated UTF-8.
#[no_mangle]
pub unsafe extern "C" fn gobbo_ellipsoid_k(x: *const c_char, y: *const c_char, z: *const c_char) -> *mut c_char {
    let build = || crate::ellipsoid_k(&whole3(x, y, z)?).ok();
    out(build().map(|k| k.to_string()))
}

/// North, East and Down at a point, each a unit direction in parts of
/// 10^30, as nine numbers joined by `|`: North x, y, z, then East, then
/// Down. `kind` is `gobbo` or `drone`.
///
/// # Safety
/// Text pointers must be null or valid NUL-terminated UTF-8.
#[no_mangle]
pub unsafe extern "C" fn gobbo_direction_frame(
    x: *const c_char,
    y: *const c_char,
    z: *const c_char,
    kind: *const c_char,
) -> *mut c_char {
    let build = || crate::direction_frame(&whole3(x, y, z)?, &opt(kind)?).ok();
    out(build().map(|f| format!("{}|{}|{}", joined(&f.north), joined(&f.east), joined(&f.down))))
}

/// A displacement from a point, given along the Earth's axes, as
/// `north|east|down`.
///
/// # Safety
/// Text pointers must be null or valid NUL-terminated UTF-8.
#[no_mangle]
pub unsafe extern "C" fn gobbo_to_ned(
    x: *const c_char,
    y: *const c_char,
    z: *const c_char,
    dx: *const c_char,
    dy: *const c_char,
    dz: *const c_char,
    kind: *const c_char,
) -> *mut c_char {
    let build = || crate::to_ned(&whole3(x, y, z)?, &whole3(dx, dy, dz)?, &opt(kind)?).ok();
    out(build().map(|v| joined(&v)))
}

/// A displacement given as North, East and Down at a point, along the
/// Earth's axes, as `dx|dy|dz`.
///
/// # Safety
/// Text pointers must be null or valid NUL-terminated UTF-8.
#[no_mangle]
pub unsafe extern "C" fn gobbo_from_ned(
    x: *const c_char,
    y: *const c_char,
    z: *const c_char,
    north: *const c_char,
    east: *const c_char,
    down: *const c_char,
    kind: *const c_char,
) -> *mut c_char {
    let build = || crate::from_ned(&whole3(x, y, z)?, &whole3(north, east, down)?, &opt(kind)?).ok();
    out(build().map(|v| joined(&v)))
}

/// Gobbo Azimuth, Gobbo Tilt and distance of a displacement along the
/// Earth's axes, as `azimuth|tilt|distance` (picodegrees and picometres).
///
/// # Safety
/// Text pointers must be null or valid NUL-terminated UTF-8.
#[no_mangle]
pub unsafe extern "C" fn gobbo_azimuth_tilt(dx: *const c_char, dy: *const c_char, dz: *const c_char) -> *mut c_char {
    let build = || crate::azimuth_tilt(&whole3(dx, dy, dz)?).ok();
    out(build().map(|v| joined(&v)))
}

/// The displacement with this Gobbo Azimuth, Gobbo Tilt and distance, as
/// `dx|dy|dz`.
///
/// # Safety
/// Text pointers must be null or valid NUL-terminated UTF-8.
#[no_mangle]
pub unsafe extern "C" fn gobbo_from_azimuth_tilt(
    azimuth: *const c_char,
    tilt: *const c_char,
    distance: *const c_char,
) -> *mut c_char {
    let build = || {
        let [a, t, d] = whole3(azimuth, tilt, distance)?;
        crate::from_azimuth_tilt(&a, &t, &d).ok()
    };
    out(build().map(|v| joined(&v)))
}

/// Heading, pitch and distance of a displacement given as North, East and
/// Down, as `heading|pitch|distance` (picodegrees and picometres).
///
/// # Safety
/// Text pointers must be null or valid NUL-terminated UTF-8.
#[no_mangle]
pub unsafe extern "C" fn gobbo_heading_pitch(
    north: *const c_char,
    east: *const c_char,
    down: *const c_char,
) -> *mut c_char {
    let build = || crate::heading_pitch(&whole3(north, east, down)?).ok();
    out(build().map(|v| joined(&v)))
}

/// The North, East and Down of a displacement with this heading, pitch and
/// distance, as `north|east|down`.
///
/// # Safety
/// Text pointers must be null or valid NUL-terminated UTF-8.
#[no_mangle]
pub unsafe extern "C" fn gobbo_from_heading_pitch(
    heading: *const c_char,
    pitch: *const c_char,
    distance: *const c_char,
) -> *mut c_char {
    let build = || {
        let [h, p, d] = whole3(heading, pitch, distance)?;
        crate::from_heading_pitch(&h, &p, &d).ok()
    };
    out(build().map(|v| joined(&v)))
}

/// A heading and pitch at a point, as Gobbo Azimuth and Gobbo Tilt:
/// `azimuth|tilt`. With `kind` `drone` the heading is from true north; with
/// `gobbo` it is from the N-Line.
///
/// # Safety
/// Text pointers must be null or valid NUL-terminated UTF-8.
#[no_mangle]
pub unsafe extern "C" fn gobbo_heading_to_gobbo(
    x: *const c_char,
    y: *const c_char,
    z: *const c_char,
    heading: *const c_char,
    pitch: *const c_char,
    kind: *const c_char,
) -> *mut c_char {
    let build =
        || crate::heading_to_gobbo(&whole3(x, y, z)?, &whole(opt(heading))?, &whole(opt(pitch))?, &opt(kind)?).ok();
    out(build().map(|(a, t)| format!("{a}|{t}")))
}

/// A Gobbo Azimuth and Gobbo Tilt, as the heading and pitch at a point:
/// `heading|pitch`. With `kind` `drone` the heading is from true north; with
/// `gobbo` it is from the N-Line.
///
/// # Safety
/// Text pointers must be null or valid NUL-terminated UTF-8.
#[no_mangle]
pub unsafe extern "C" fn gobbo_gobbo_to_heading(
    x: *const c_char,
    y: *const c_char,
    z: *const c_char,
    azimuth: *const c_char,
    tilt: *const c_char,
    kind: *const c_char,
) -> *mut c_char {
    let build =
        || crate::gobbo_to_heading(&whole3(x, y, z)?, &whole(opt(azimuth))?, &whole(opt(tilt))?, &opt(kind)?).ok();
    out(build().map(|(h, p)| format!("{h}|{p}")))
}

/// Release a string returned by this library.
///
/// # Safety
/// `s` must be null or a pointer returned by this library, freed once.
#[no_mangle]
pub unsafe extern "C" fn gobbo_string_free(s: *mut c_char) {
    if !s.is_null() {
        drop(CString::from_raw(s));
    }
}

/// On a small board the library takes its memory from the C `malloc` and
/// `free` of the board's own C library (feature `c-embedded`).
#[cfg(all(feature = "c-embedded", not(feature = "std")))]
mod embedded {
    use core::alloc::{GlobalAlloc, Layout};
    use core::ffi::c_void;

    extern "C" {
        fn malloc(size: usize) -> *mut c_void;
        fn free(p: *mut c_void);
        fn abort() -> !;
    }

    /// `malloc` aligns for any C type (8 bytes on 32-bit boards). A larger
    /// alignment is met by over-allocating and keeping the real pointer just
    /// below the aligned one.
    const MALLOC_ALIGN: usize = 2 * core::mem::size_of::<usize>();

    struct CHeap;

    unsafe impl GlobalAlloc for CHeap {
        unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
            if layout.align() <= MALLOC_ALIGN {
                return malloc(layout.size()) as *mut u8;
            }
            let word = core::mem::size_of::<usize>();
            let raw = malloc(layout.size() + layout.align() + word) as *mut u8;
            if raw.is_null() {
                return raw;
            }
            let start = raw as usize + word;
            let aligned = (start + layout.align() - 1) & !(layout.align() - 1);
            *((aligned - word) as *mut usize) = raw as usize;
            aligned as *mut u8
        }

        unsafe fn dealloc(&self, p: *mut u8, layout: Layout) {
            if layout.align() <= MALLOC_ALIGN {
                free(p as *mut c_void);
            } else {
                let word = core::mem::size_of::<usize>();
                free(*((p as usize - word) as *const usize) as *mut c_void);
            }
        }
    }

    #[global_allocator]
    static HEAP: CHeap = CHeap;

    #[panic_handler]
    fn panic(_: &core::panic::PanicInfo) -> ! {
        unsafe { abort() }
    }
}
