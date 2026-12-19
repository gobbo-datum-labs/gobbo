// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

//! Gobbo for Rust: the Gobbo 9D Voxel Datum and Gobbo STAMP.
//!
//! - latitude, longitude and altitude to the Gobbo Voxel address, exact on
//!   every machine (`spec/GOBBO_DATUM_V2_EXACT_TRANSFORM.md`)
//! - `stampv:2` canonical string and `stamp_id` (`spec/STAMP_CANONICAL_V2.md`)
//! - the STAMP sentence and its E-STAMP future tense (`spec/STAMP.md` §2, §4)
//! - scoring an E-STAMP against the STAMP that arrives (`spec/STAMP.md` §5)
//! - the STAMP vector, the same 512 numbers for the same STAMP data everywhere
//!   (`spec/STAMP_VECTOR.md`)
//!
//! Held to the shared conformance pack in `conformance/`.
//!
//! Small boards (ESP32 and other microcontrollers): build with
//! `default-features = false`. The crate is then `no_std` and needs only an
//! allocator; every answer is the same. See `embedded/` in the repository.

#![cfg_attr(not(feature = "std"), no_std)]

extern crate alloc;

use alloc::string::String;

mod canonical;
mod datum;
mod directions;
mod estamp;
pub mod ffi;
mod fmath;
mod line3;
mod line4;
mod levels;
mod sentence;
mod vector;

pub use canonical::{
    compute_stamp_id, js_number_string, stamp_id_v2, temporal_ms_from_temporal,
    to_canonical_string_v2, CanonicalStampInput, CANONICAL_V2_VERSION_LINE, DATUM_ID,
};
pub use datum::*;
pub use line3::*;
pub use line4::*;
pub use levels::*;
pub use directions::*;
pub use estamp::{score_estamp, EStampScore, ScorableStamp, FACT_KIND_ESTIMATE};
pub use sentence::{build_stamp_sentence, format_time_phrase, SentenceInput, Tense};
pub use vector::{
    build_stamp_vector, StampVectorInput, STAMP_VECTOR_FACT_KINDS, STAMP_VECTOR_LENGTH,
    STAMP_VECTOR_TEXT_BLOCKS, STAMP_VECTOR_VERSION,
};

/// Error for any input the standard says must be refused.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct GobboError(pub String);

impl core::fmt::Display for GobboError {
    fn fmt(&self, f: &mut core::fmt::Formatter<'_>) -> core::fmt::Result {
        f.write_str(&self.0)
    }
}

#[cfg(feature = "std")]
impl std::error::Error for GobboError {}

pub(crate) fn err<T>(msg: impl Into<String>) -> Result<T, GobboError> {
    Err(GobboError(msg.into()))
}
