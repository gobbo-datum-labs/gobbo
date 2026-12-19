// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

//! The level table (`spec/LEVELS.md`): the edge of the Gobbo Voxel at every
//! level and the fewest written digits of a latitude, a longitude and a
//! height that reach it. Whole-number arithmetic only.
//!
//! The table defines no identity. The level of a record comes from its
//! stated error, never from how many digits were written.

use crate::{err, GobboError};
use alloc::vec::Vec;
use num_bigint::BigInt;

pub const MAX_LEVEL: i64 = 60;
/// One degree of arc along the equator of WGS 84, to the nearest picometre.
pub const DEGREE_PM: u128 = 111_319_490_793_273_573;
const ROOT_PM: u128 = 1_000_000_000_000_000_000_000;
const METRE_PM: u128 = 1_000_000_000_000;

pub const UNIT_DEGREE: &str = "degree";
pub const UNIT_MINUTE: &str = "minute";
pub const UNIT_SECOND: &str = "second";

/// One row of the level table (`spec/LEVELS.md` section 3).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct LevelRow {
    /// The level (depth), 0 to 60.
    pub level: u32,
    /// Edge of the Gobbo Voxel, whole picometres rounded down.
    pub edge_pm: BigInt,
    /// Degrees, minutes, seconds: the smallest unit that must be written.
    pub dms_unit: &'static str,
    /// Degrees, minutes, seconds: decimals of that unit.
    pub dms_decimals: u32,
    /// Degrees and decimal minutes: the smallest unit that must be written.
    pub dm_unit: &'static str,
    /// Degrees and decimal minutes: decimals of that unit.
    pub dm_decimals: u32,
    /// Decimal degrees: decimals of a degree.
    pub dd_decimals: u32,
    /// Height: decimals of a metre.
    pub height_decimals: u32,
}

/// Smallest n >= 0 with `width <= unit_edges * 10^n`. Every product stays
/// under 2^128 for levels 0 to 60 (the largest is under 10^37).
fn decimals(width: u128, unit_edges: u128) -> u32 {
    let mut n = 0;
    let mut reach = unit_edges;
    while width > reach {
        reach *= 10;
        n += 1;
    }
    n
}

/// The row of one level, 0 to 60; any other level is refused.
pub fn level_row(level: i64) -> Result<LevelRow, GobboError> {
    if !(0..=MAX_LEVEL).contains(&level) {
        return err("level must be a whole number from 0 to 60");
    }
    let level = level as u32;
    let width = DEGREE_PM << level;
    let (mut dms_unit, mut dms_decimals) = (UNIT_DEGREE, 0);
    let (mut dm_unit, mut dm_decimals) = (UNIT_DEGREE, 0);
    if width > ROOT_PM {
        dm_unit = UNIT_MINUTE;
        dm_decimals = decimals(width, ROOT_PM * 60);
        if width <= ROOT_PM * 60 {
            dms_unit = UNIT_MINUTE;
        } else {
            dms_unit = UNIT_SECOND;
            dms_decimals = decimals(width, ROOT_PM * 3600);
        }
    }
    Ok(LevelRow {
        level,
        edge_pm: BigInt::from(ROOT_PM >> level),
        dms_unit,
        dms_decimals,
        dm_unit,
        dm_decimals,
        dd_decimals: decimals(width, ROOT_PM),
        height_decimals: decimals(METRE_PM << level, ROOT_PM),
    })
}

/// All 61 rows, level 0 first.
pub fn level_table() -> Vec<LevelRow> {
    (0..=MAX_LEVEL).map(|level| level_row(level).expect("levels 0 to 60 have a row")).collect()
}
