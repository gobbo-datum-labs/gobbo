// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

use crate::canonical::js_number_string;
use crate::fmath;
use crate::{err, GobboError};
use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;
use num_bigint::BigUint;

pub const FACT_KIND_ESTIMATE: &str = "estimate";

/// The fields of a STAMP that scoring reads.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct ScorableStamp {
    pub stamp_id: String,
    pub path_int: String,
    pub depth: u32,
    pub temporal_ms: i64,
    pub assignment: String,
    pub metric: String,
    pub point: String,
    pub point_unit: Option<String>,
    pub point_error: Option<f64>,
    pub source: String,
    pub created_at_ms: i64,
    /// When an E-STAMP was issued; `created_at_ms` is used when absent.
    pub issued_at_ms: Option<i64>,
    pub fact_kind: String,
}

/// How an E-STAMP compared with the STAMP it predicted.
#[derive(Debug, Clone, PartialEq)]
pub struct EStampScore {
    pub estamp_id: String,
    pub stamp_id: String,
    /// observed minus forecast
    pub error: f64,
    pub abs_error: f64,
    pub lead_time_s: f64,
    pub combined_sigma: Option<f64>,
    pub z: Option<f64>,
    pub within_error: Option<bool>,
    pub common_path_int: String,
    pub common_depth: u32,
    pub sentence: String,
}

fn ancestor(path_int: &str, depth: u32, to_depth: u32) -> Result<BigUint, GobboError> {
    let v: BigUint = match path_int.parse() {
        Ok(v) => v,
        Err(_) => return err(format!("pathInt is not a non-negative integer: {path_int:?}")),
    };
    Ok(v >> (3 * (depth - to_depth)) as usize)
}

fn parse_point(p: &str) -> Option<f64> {
    let t = p.trim();
    // Decimal numbers only: no "inf", "nan" or hex forms.
    if t.is_empty() || !t.bytes().all(|b| b.is_ascii_digit() || b"+-.eE".contains(&b)) {
        return None;
    }
    t.parse::<f64>().ok().filter(|v| v.is_finite())
}

/// Score an E-STAMP against the real STAMP for the same place, time, subject and metric.
pub fn score_estamp(
    estamp: &ScorableStamp,
    observed: &ScorableStamp,
    time_tolerance_ms: i64,
) -> Result<EStampScore, GobboError> {
    if estamp.fact_kind != FACT_KIND_ESTIMATE {
        return err("first argument must be an E-STAMP (fact_kind 'estimate')");
    }
    if observed.fact_kind == FACT_KIND_ESTIMATE {
        return err("second argument must be an observation, not another E-STAMP");
    }
    if estamp.assignment != observed.assignment {
        return err("assignment differs");
    }
    if estamp.metric != observed.metric {
        return err("metric differs");
    }
    let eu = estamp.point_unit.as_deref().unwrap_or("");
    let ou = observed.point_unit.as_deref().unwrap_or("");
    if !eu.is_empty() && !ou.is_empty() && eu != ou {
        return err("unit differs");
    }
    if (estamp.temporal_ms - observed.temporal_ms).abs() > time_tolerance_ms {
        return err("valid times differ by more than the tolerance");
    }
    let common_depth = estamp.depth.min(observed.depth);
    let a = ancestor(&estamp.path_int, estamp.depth, common_depth)?;
    let b = ancestor(&observed.path_int, observed.depth, common_depth)?;
    if a != b {
        return err("the two STAMPs are in different Gobbo Voxels");
    }
    let (forecast, actual) = match (parse_point(&estamp.point), parse_point(&observed.point)) {
        (Some(f), Some(o)) => (f, o),
        _ => return err("only numeric Points can be scored"),
    };
    let error = actual - forecast;
    let sigmas: Vec<f64> = [estamp.point_error, observed.point_error].into_iter().flatten().collect();
    let combined = if sigmas.is_empty() {
        None
    } else {
        Some(fmath::sqrt(sigmas.iter().map(|e| e * e).sum::<f64>()))
    };
    let z = combined.filter(|c| *c != 0.0).map(|c| error / c);
    let within = combined.map(|c| fmath::abs(error) <= c);
    let issued = estamp.issued_at_ms.unwrap_or(estamp.created_at_ms);
    let lead_s = (estamp.temporal_ms - issued) as f64 / 1000.0;
    let unit = if eu.is_empty() { ou } else { eu };
    let u = if unit.is_empty() { String::new() } else { format!(" {unit}") };
    let verdict = match within {
        Some(true) => "within its ±",
        Some(false) => "outside its ±",
        None => "with no stated ±",
    };
    let sentence = format!(
        "{}'s forecast of {}'s {} was {}{u}; {} observed {}{u}, an error of {}{u}, {verdict}, {} s ahead.",
        estamp.source,
        estamp.assignment,
        estamp.metric,
        js_number_string(forecast)?,
        observed.source,
        js_number_string(actual)?,
        js_number_string(error)?,
        js_number_string(lead_s)?,
    );
    Ok(EStampScore {
        estamp_id: estamp.stamp_id.clone(),
        stamp_id: observed.stamp_id.clone(),
        error,
        abs_error: fmath::abs(error),
        lead_time_s: lead_s,
        combined_sigma: combined,
        z,
        within_error: within,
        common_path_int: a.to_string(),
        common_depth,
        sentence,
    })
}
