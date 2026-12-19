// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

//! Float64 functions for the display helpers. With the standard library
//! they are its own; without it (small boards) they come from `libm`.
//! Nothing here decides a Gobbo Voxel address or a `stamp_id`.

#[cfg(feature = "std")]
mod imp {
    pub fn sin(x: f64) -> f64 { x.sin() }
    pub fn cos(x: f64) -> f64 { x.cos() }
    pub fn sqrt(x: f64) -> f64 { x.sqrt() }
    pub fn acos(x: f64) -> f64 { x.acos() }
    pub fn atan2(y: f64, x: f64) -> f64 { y.atan2(x) }
    pub fn fmod(x: f64, y: f64) -> f64 { x % y }
}

#[cfg(not(feature = "std"))]
mod imp {
    pub use libm::{acos, atan2, cos, fmod, sin, sqrt};
}

pub(crate) use imp::*;

pub(crate) fn abs(x: f64) -> f64 {
    f64::from_bits(x.to_bits() & !(1u64 << 63))
}

/// `min(max(x, lo), hi)` for a number that is not NaN.
pub(crate) fn clamp(x: f64, lo: f64, hi: f64) -> f64 {
    if x < lo {
        lo
    } else if x > hi {
        hi
    } else {
        x
    }
}

/// 2^n as float64, exact, for 0 <= n <= 1023.
pub(crate) fn pow2(n: u32) -> f64 {
    f64::from_bits((1023 + n as u64) << 52)
}
