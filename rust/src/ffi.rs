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
