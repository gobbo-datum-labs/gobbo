// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

//! Runs the shared conformance pack in `../conformance`.

use gobbo::*;
use serde_json::Value;
use sha2::{Digest, Sha256};

fn pack(name: &str) -> Value {
    let path = format!("{}/../conformance/{name}", env!("CARGO_MANIFEST_DIR"));
    serde_json::from_str(&std::fs::read_to_string(path).unwrap()).unwrap()
}

fn s(v: &Value, k: &str) -> String {
    v[k].as_str().unwrap_or("").to_string()
}

fn os(v: &Value, k: &str) -> Option<String> {
    v[k].as_str().map(str::to_string)
}

fn canonical_input(v: &Value) -> CanonicalStampInput {
    CanonicalStampInput {
        path_oct: os(v, "pathOct"),
        path_int: s(v, "pathInt"),
        depth: v["depth"].as_i64().unwrap(),
        temporal_ms: v["temporalMs"].as_i64().unwrap(),
        assignment: s(v, "assignment"),
        metric: s(v, "metric"),
        point: s(v, "point"),
        point_value: os(v, "pointValue"),
        lat: v["lat"].as_f64(),
        lon: v["lon"].as_f64(),
        alt: v["alt"].as_f64(),
        source: s(v, "source"),
        created_at_ms: v["createdAtMs"].as_i64().unwrap(),
    }
}

#[test]
fn stamp_canonical_v2() {
    let p = pack("stamp-canonical-v2-vectors.json");
    assert_eq!(p["versionLine"], CANONICAL_V2_VERSION_LINE);
    let cases = p["cases"].as_array().unwrap();
    assert!(!cases.is_empty());
    for c in cases {
        let i = canonical_input(&c["input"]);
        assert_eq!(to_canonical_string_v2(&i).unwrap(), s(c, "canonical"), "{}", c["name"]);
        assert_eq!(stamp_id_v2(&i).unwrap(), s(c, "stampId"), "{}", c["name"]);
    }
    for c in p["nfcPairs"].as_array().unwrap() {
        let a = stamp_id_v2(&canonical_input(&c["inputNfc"])).unwrap();
        let b = stamp_id_v2(&canonical_input(&c["inputNfd"])).unwrap();
        assert_eq!(a, b);
        assert_eq!(a, s(c, "stampId"));
    }
    for c in p["rejected"].as_array().unwrap() {
        assert!(to_canonical_string_v2(&canonical_input(&c["input"])).is_err(), "{}", c["name"]);
    }
    for c in p["jsNumberString"].as_array().unwrap() {
        let x: f64 = s(c, "valueRepr").parse().unwrap();
        assert_eq!(js_number_string(x).unwrap(), s(c, "expected"));
    }
}

fn sentence_input(v: &Value) -> Result<SentenceInput, GobboError> {
    let tense = match v["tense"].as_str() {
        None | Some("present") => Tense::Present,
        Some("future") => Tense::Future,
        Some(other) => return Err(GobboError(format!("bad tense {other}"))),
    };
    Ok(SentenceInput {
        path_oct: os(v, "pathOct"),
        path_int: os(v, "pathInt"),
        depth: v["depth"].as_i64().unwrap(),
        time: s(v, "time"),
        assignment: s(v, "assignment"),
        metric: s(v, "metric"),
        point: s(v, "point"),
        point_unit: os(v, "pointUnit"),
        point_error: v["pointError"].as_f64(),
        source: os(v, "source"),
        tense,
        issued_at: os(v, "issuedAt"),
    })
}

#[test]
fn stamp_sentence() {
    let p = pack("stamp-sentence-vectors.json");
    let cases = p["cases"].as_array().unwrap();
    assert!(!cases.is_empty());
    for c in cases {
        let got = build_stamp_sentence(&sentence_input(&c["input"]).unwrap()).unwrap();
        assert_eq!(got, s(c, "sentence"), "{}", c["name"]);
    }
    for c in p["rejected"].as_array().unwrap() {
        let r = sentence_input(&c["input"]).and_then(|i| build_stamp_sentence(&i));
        assert!(r.is_err(), "{}", c["name"]);
    }
}

fn scorable(v: &Value) -> ScorableStamp {
    ScorableStamp {
        stamp_id: s(v, "stampId"),
        path_int: s(v, "pathInt"),
        depth: v["depth"].as_u64().unwrap() as u32,
        temporal_ms: v["temporalMs"].as_i64().unwrap(),
        assignment: s(v, "assignment"),
        metric: s(v, "metric"),
        point: s(v, "point"),
        point_unit: os(v, "pointUnit"),
        point_error: v["pointError"].as_f64(),
        source: s(v, "source"),
        created_at_ms: v["createdAtMs"].as_i64().unwrap(),
        issued_at_ms: v["issuedAtMs"].as_i64(),
        fact_kind: s(v, "factKind"),
    }
}

fn fmt(x: Option<f64>) -> Value {
    x.map(|v| Value::String(js_number_string(v).unwrap())).unwrap_or(Value::Null)
}

#[test]
fn estamp_score() {
    let p = pack("estamp-score-vectors.json");
    let cases = p["cases"].as_array().unwrap();
    assert!(!cases.is_empty());
    for c in cases {
        let tol = c["timeToleranceMs"].as_i64().unwrap_or(0);
        let r = score_estamp(&scorable(&c["estamp"]), &scorable(&c["observed"]), tol).unwrap();
        let e = &c["expected"];
        let name = &c["name"];
        assert_eq!(fmt(Some(r.error)), e["error"], "{name}");
        assert_eq!(fmt(Some(r.abs_error)), e["absError"], "{name}");
        assert_eq!(fmt(Some(r.lead_time_s)), e["leadTimeS"], "{name}");
        assert_eq!(fmt(r.combined_sigma), e["combinedSigma"], "{name}");
        assert_eq!(fmt(r.z), e["z"], "{name}");
        assert_eq!(r.within_error.map(Value::Bool).unwrap_or(Value::Null), e["withinError"], "{name}");
        assert_eq!(r.common_path_int, s(e, "commonPathInt"), "{name}");
        assert_eq!(r.common_depth as u64, e["commonDepth"].as_u64().unwrap(), "{name}");
        assert_eq!(r.sentence, s(e, "sentence"), "{name}");
    }
    for c in p["rejected"].as_array().unwrap() {
        let tol = c["timeToleranceMs"].as_i64().unwrap_or(0);
        assert!(score_estamp(&scorable(&c["estamp"]), &scorable(&c["observed"]), tol).is_err(), "{}", c["name"]);
    }
}

// ---------------------------------------------------------------------------
// Datum level
// ---------------------------------------------------------------------------

use num_bigint::BigInt;

/// Fixed decimals; a value that rounds to zero is written without a minus sign.
fn fixed(v: f64, dp: usize) -> String {
    let s = format!("{v:.dp$}");
    match s.strip_prefix('-') {
        Some(rest) if rest.bytes().all(|b| b == b'0' || b == b'.') => rest.to_string(),
        _ => s,
    }
}

fn bi(v: &Value) -> BigInt {
    v.as_str().unwrap().parse().unwrap()
}

#[test]
fn datum_golden_vectors() {
    let p = pack("gobbo-golden-vectors.json");
    assert_eq!(p["datumId"], "gobbo:v1");
    assert_eq!(p["identityEpoch"], 2);
    let points = p["points"].as_array().unwrap();
    assert!(points.len() >= 6);
    for pt in points {
        let name = &pt["name"];
        let (lat, lon, alt) = (pt["lat"].as_f64().unwrap(), pt["lon"].as_f64().unwrap(), pt["alt"].as_f64().unwrap());

        let e = lla_to_ecef(lat, lon, alt);
        let g = ecef_to_gobbo(e[0], e[1], e[2]).unwrap();
        for (i, k) in ["x", "y", "z"].iter().enumerate() {
            assert_eq!(fixed(e[i], 6), s(&pt["ecef"], k), "{name} ecef");
            assert_eq!(fixed(g[i], 6), s(&pt["gobbo"], &format!("g{k}")), "{name} gobbo");
        }

        let pm = lla_to_ecef_pm(lat, lon, alt).unwrap();
        assert_eq!(pm.x.to_string(), s(&pt["ecefPm"], "x"), "{name}");
        assert_eq!(pm.y.to_string(), s(&pt["ecefPm"], "y"), "{name}");
        assert_eq!(pm.z.to_string(), s(&pt["ecefPm"], "z"), "{name}");

        if let Some(tr) = pt.get("fxTrace").filter(|t| t.is_object()) {
            let (la, lo, al) = (float64_to_fx(lat).unwrap(), float64_to_fx(lon).unwrap(), float64_to_fx(alt).unwrap());
            assert_eq!(la.to_string(), s(tr, "latFx"));
            assert_eq!(lo.to_string(), s(tr, "lonFx"));
            assert_eq!(al.to_string(), s(tr, "altFx"));
            let t = lla_to_ecef_fx_trace(&la, &lo, &al);
            for (k, v) in [
                ("phiFx", &t.phi_fx), ("lambdaFx", &t.lambda_fx), ("sinPhiFx", &t.sin_phi_fx),
                ("cosPhiFx", &t.cos_phi_fx), ("sinLambdaFx", &t.sin_lambda_fx), ("cosLambdaFx", &t.cos_lambda_fx),
                ("wFx", &t.w_fx), ("nFx", &t.n_fx), ("nReducedFx", &t.n_reduced_fx),
                ("xFx", &t.x_fx), ("yFx", &t.y_fx), ("zFx", &t.z_fx),
            ] {
                assert_eq!(v.to_string(), s(tr, k), "{name} {k}");
            }
        }

        let exact = EcefPm { x: bi(&pt["ecefPm"]["x"]), y: bi(&pt["ecefPm"]["y"]), z: bi(&pt["ecefPm"]["z"]) };
        for v in pt["voxels"].as_array().unwrap() {
            let depth = v["depth"].as_u64().unwrap() as u32;
            let r = compute_gobbo(lat, lon, alt, depth).unwrap();
            assert_eq!(r.depth, depth);
            assert_eq!(r.path_int.to_string(), s(v, "pathInt"), "{name} d{depth}");
            assert_eq!(r.path_oct(), s(v, "pathOct"), "{name} d{depth}");
            assert_eq!(path_oct_to_path_int(&s(v, "pathOct")).unwrap(), r.path_int);
            assert_eq!(path_int_from_ecef_pm(&exact, depth).unwrap(), r.path_int);
            let b = voxel_bounds_pm(&r.path_int, depth);
            let c = voxel_center_ecef_pm(&r.path_int, depth);
            for (i, k) in ["x", "y", "z"].iter().enumerate() {
                assert_eq!(b.min[i].to_string(), s(&v["minGPm"], k), "{name} d{depth}");
                assert_eq!(b.max[i].to_string(), s(&v["maxGPm"], k), "{name} d{depth}");
            }
            assert_eq!(c.x.to_string(), s(&v["centerEcefPm"], "x"));
            assert_eq!(c.y.to_string(), s(&v["centerEcefPm"], "y"));
            assert_eq!(c.z.to_string(), s(&v["centerEcefPm"], "z"));
        }

        for b in pt["boundsX"].as_array().unwrap() {
            let depth = b["depth"].as_u64().unwrap() as u32;
            let r = compute_gobbo(lat, lon, alt, depth).unwrap();
            let m = voxel_bounds_m(&r.path_int, depth);
            assert_eq!(fixed(m[0], 3), s(b, "minGx"), "{name}");
            assert_eq!(fixed(m[1], 3), s(b, "maxGx"), "{name}");
        }

        let basis = ghn_basis_from_ecef(e[0], e[1], e[2]);
        for (axis, v) in [("north", basis.north), ("east", basis.east), ("down", basis.down)] {
            for (i, k) in ["x", "y", "z"].iter().enumerate() {
                assert_eq!(fixed(v[i], 12), s(&pt["ghn"][axis], k), "{name} {axis}");
            }
        }

        for c in pt["sphereInVoxel"].as_array().unwrap() {
            let r = compute_gobbo_high(lat, lon, alt, c["radiusM"].as_f64().unwrap()).unwrap();
            assert_eq!(r.depth as u64, c["depth"].as_u64().unwrap(), "{name}");
        }
    }

    for t in p["twoTd"].as_array().unwrap() {
        let r = ecef_offset_to_two_td(t["dx"].as_f64().unwrap(), t["dy"].as_f64().unwrap(), t["dz"].as_f64().unwrap());
        assert_eq!(fixed(r.traverse_deg, 9), s(t, "traverseDeg"));
        assert_eq!(fixed(r.tilt_deg, 9), s(t, "tiltDeg"));
        assert_eq!(fixed(r.distance_m, 6), s(t, "distanceM"));
    }

    for c in p["stampHash"].as_array().unwrap() {
        let i = CanonicalV1Input {
            path_oct: os(c, "pathOct"),
            path_int: s(c, "pathInt"),
            depth: c["depth"].as_i64().unwrap(),
            temporal: s(c, "temporal"),
            assignment: s(c, "assignment"),
            metric: s(c, "metric"),
            point: s(c, "point"),
            point_value: os(c, "pointValue"),
            lat: c["lat"].as_f64(),
            lon: c["lon"].as_f64(),
            alt: c["alt"].as_f64(),
            source: s(c, "source"),
            created_at_ms: c["createdAt"].as_i64().unwrap(),
        };
        assert_eq!(to_canonical_string_v1(&i).unwrap(), s(c, "canonical"));
        assert_eq!(stamp_id_v1(&i).unwrap(), s(c, "stampId"));
    }
}

#[test]
fn segment_traverse() {
    let p = pack("segment-traverse-golden.json");
    let cases = p["cases"].as_array().unwrap();
    assert!(!cases.is_empty());
    for c in cases {
        let xyz = |k: &str| -> [f64; 3] {
            let a = c[k].as_array().unwrap();
            [a[0].as_f64().unwrap(), a[1].as_f64().unwrap(), a[2].as_f64().unwrap()]
        };
        let got: Vec<String> = traverse_voxels_between_ecef(xyz("start"), xyz("end"), c["depth"].as_u64().unwrap() as u32)
            .unwrap()
            .iter()
            .map(BigInt::to_string)
            .collect();
        let want: Vec<String> = c["path_ints"].as_array().unwrap().iter().map(|v| v.as_str().unwrap().to_string()).collect();
        assert_eq!(got, want, "{}", c["id"]);
    }
}

fn vector_input(v: &Value) -> StampVectorInput {
    StampVectorInput {
        path_int: s(v, "pathInt"),
        depth: v["depth"].as_i64().unwrap(),
        temporal: s(v, "temporal"),
        assignment: s(v, "assignment"),
        metric: s(v, "metric"),
        point: s(v, "point"),
        point_value: os(v, "pointValue"),
        lat: v["lat"].as_f64(),
        lon: v["lon"].as_f64(),
        alt: v["alt"].as_f64(),
        source: os(v, "source"),
        created_at_ms: v["createdAt"].as_i64().unwrap(),
        point_unit: os(v, "pointUnit"),
        point_error: v["pointError"].as_f64(),
        position_error_m: v["positionErrorM"].as_f64(),
        fact_kind: s(v, "factKind"),
    }
}

fn bits(v: &[f64]) -> Vec<u64> {
    v.iter().map(|x| x.to_bits()).collect()
}

fn expected_bits(v: &Value) -> Vec<u64> {
    v.as_array().unwrap().iter().map(|x| x.as_f64().unwrap().to_bits()).collect()
}

#[test]
fn stamp_vector() {
    let p = pack("stamp-vector-vectors.json");
    assert_eq!(p["version"], STAMP_VECTOR_VERSION);
    assert_eq!(p["length"].as_u64().unwrap() as usize, STAMP_VECTOR_LENGTH);
    let cases = p["cases"].as_array().unwrap();
    assert!(cases.len() >= 40);
    for c in cases {
        let got = build_stamp_vector(&vector_input(&c["input"])).unwrap();
        assert_eq!(bits(&got), expected_bits(&c["vector"]), "{}", c["name"]);
    }
    for c in p["nfcPairs"].as_array().unwrap() {
        let want = expected_bits(&c["vector"]);
        assert_eq!(bits(&build_stamp_vector(&vector_input(&c["inputNfc"])).unwrap()), want);
        assert_eq!(bits(&build_stamp_vector(&vector_input(&c["inputNfd"])).unwrap()), want);
    }
    for c in p["rejected"].as_array().unwrap() {
        assert!(build_stamp_vector(&vector_input(&c["input"])).is_err(), "{}", c["name"]);
    }
}

/// The way back from a Gobbo Voxel to a place (display path, float64). The
/// first check is the Python reference value; the second is that the centre
/// of every Gobbo Voxel in the pack, down to depth 50, lies in that voxel.
#[test]
fn voxel_to_place() {
    let p: BigInt = "48752105195416256316".parse().unwrap();
    let lla = voxel_center_lla(&p, 22);
    assert!((lla[0] - 38.871419318377335).abs() < 1e-9);
    assert!((lla[1] - -77.05624486942769).abs() < 1e-9);
    assert!((lla[2] - 30.1102883676067).abs() < 1e-6);

    let pack = pack("gobbo-golden-vectors.json");
    let mut checked = 0;
    for pt in pack["points"].as_array().unwrap() {
        for v in pt["voxels"].as_array().unwrap() {
            let depth = v["depth"].as_u64().unwrap() as u32;
            if depth > 50 {
                continue;
            }
            let path = bi(&v["pathInt"]);
            let c = voxel_center_lla(&path, depth);
            assert_eq!(compute_gobbo(c[0], c[1], c[2], depth).unwrap().path_int, path, "{} d{depth}", pt["name"]);
            checked += 1;
        }
    }
    assert!(checked >= 20);
}

// ---------------------------------------------------------------------------
// The exactitude line (spec/STAMP_LINE_3.md)
// ---------------------------------------------------------------------------

fn fbits(v: &Value) -> Option<f64> {
    v.as_str().map(|h| f64::from_bits(u64::from_str_radix(h, 16).unwrap()))
}

fn bigv(v: &Value) -> num_bigint::BigInt {
    v.as_str().unwrap().parse().unwrap()
}

fn refused(v: &Value) -> bool {
    v["refused"].as_bool().unwrap_or(false)
}

#[test]
fn line3_containment() {
    let p = pack("stamp-line-3-vectors.json");
    let cases = p["containment"].as_array().unwrap();
    assert!(cases.len() > 1000);
    for c in cases {
        let got = voxel_for_error(fbits(&c["lat"]).unwrap(), fbits(&c["lon"]).unwrap(), fbits(&c["alt"]).unwrap(), fbits(&c["error"]));
        if refused(c) {
            assert!(got.is_err(), "must refuse: {c}");
        } else {
            let (path, depth) = got.unwrap();
            assert_eq!((path, depth as i64), (bigv(&c["pathInt"]), c["depth"].as_i64().unwrap()), "{c}");
        }
    }
}

#[test]
fn line3_time() {
    let p = pack("stamp-line-3-vectors.json");
    for c in p["time"].as_array().unwrap() {
        let got = time_ms_from_text(c["text"].as_str().unwrap());
        if refused(c) {
            assert!(got.is_err(), "must refuse: {c}");
        } else {
            assert_eq!(got.unwrap().to_string(), c["ms"].as_str().unwrap());
        }
    }
}

#[test]
fn line3_stamps() {
    let p = pack("stamp-line-3-vectors.json");
    for c in p["stamps"].as_array().unwrap() {
        let i = &c["input"];
        let ms = |k: &str| i[k].as_str().unwrap().parse::<i128>().unwrap();
        let fits = |v: i128| v >= i64::MIN as i128 && v <= i64::MAX as i128;
        if !fits(ms("temporalMs")) || !fits(ms("createdAtMs")) {
            assert!(refused(c));
            continue;
        }
        let st = Stamp3 {
            path_int: bigv(&i["pathInt"]),
            depth: i["depth"].as_i64().unwrap(),
            temporal_ms: ms("temporalMs") as i64,
            assignment: s(i, "assignment"),
            metric: s(i, "metric"),
            point: s(i, "point"),
            source: s(i, "source"),
            created_at_ms: ms("createdAtMs") as i64,
            fact_kind: s(i, "factKind"),
            position_error: fbits(&i["positionError"]),
            point_value: os(i, "pointValue"),
            lat: fbits(&i["lat"]),
            lon: fbits(&i["lon"]),
            alt: fbits(&i["alt"]),
            lat_text: os(i, "latText"),
            lon_text: os(i, "lonText"),
            alt_text: os(i, "altText"),
            point_error: fbits(&i["pointError"]),
        };
        if refused(c) {
            assert!(stamp_id_3(&st).is_err(), "must refuse: {c}");
        } else {
            assert_eq!(canonical_string_3(&st).unwrap(), c["canonical"].as_str().unwrap());
            assert_eq!(stamp_id_3(&st).unwrap(), c["stampId"].as_str().unwrap());
            assert_eq!(fact_canonical_string(&st).unwrap(), c["factCanonical"].as_str().unwrap());
            assert_eq!(fact_id(&st).unwrap(), c["factId"].as_str().unwrap());
            let mut h = Sha256::new();
            for v in stamp_vector_3(&st).unwrap() {
                h.update(v.to_be_bytes());
            }
            let hex: String = h.finalize().iter().map(|b| format!("{b:02x}")).collect();
            assert_eq!(hex, c["vectorSha256"].as_str().unwrap());
        }
    }
}

#[test]
fn line3_addresses_and_contains() {
    let p = pack("stamp-line-3-vectors.json");
    for c in p["addresses"]["valid"].as_array().unwrap() {
        let (path, depth) = (bigv(&c["pathInt"]), c["depth"].as_i64().unwrap());
        assert_eq!(format_address(&path, depth).unwrap(), c["text"].as_str().unwrap());
        assert_eq!(parse_address(c["text"].as_str().unwrap()).unwrap(), (path, depth));
    }
    for t in p["addresses"]["invalid"].as_array().unwrap() {
        assert!(parse_address(t.as_str().unwrap()).is_err(), "must refuse: {t}");
    }
    for c in p["contains"].as_array().unwrap() {
        let got = voxel_contains(&bigv(&c["pathA"]), c["depthA"].as_i64().unwrap(), &bigv(&c["pathB"]), c["depthB"].as_i64().unwrap()).unwrap();
        assert_eq!(got, c["contains"].as_bool().unwrap());
    }
}

// ---- The size line (spec/STAMP_LINE_4.md) ----

fn hexbits(x: Option<f64>) -> Value {
    match x {
        None => Value::Null,
        Some(v) => Value::String(format!("{:016x}", v.to_bits())),
    }
}

fn vector_sha(v: &[f64]) -> String {
    let mut h = Sha256::new();
    for x in v {
        h.update(x.to_be_bytes());
    }
    h.finalize().iter().map(|b| format!("{b:02x}")).collect()
}

#[test]
fn line4_decimal_and_size() {
    let p = pack("stamp-line-4-vectors.json");
    assert_eq!((STAMP_LINE_4, FACT_LINE_2, VECTOR_LINE_2), (
        p["versionLine"].as_str().unwrap(),
        p["factLine"].as_str().unwrap(),
        p["vectorLine"].as_str().unwrap()
    ));
    let cases = p["decimal"].as_array().unwrap();
    assert!(cases.len() > 500);
    for c in cases {
        let got = decimal_fx(c["text"].as_str().unwrap());
        if refused(c) {
            assert!(got.is_err(), "must refuse: {c}");
        } else {
            let fx = got.unwrap();
            assert_eq!(fx.to_string(), c["fx"].as_str().unwrap(), "{c}");
            assert_eq!(hexbits(Some(float64_from_fx(&fx))), c["float"], "{c}");
        }
    }
    for c in p["size"].as_array().unwrap() {
        assert_eq!(size_depth(&bigv(&c["rPm"])).unwrap() as i64, c["depth"].as_i64().unwrap(), "{c}");
    }
}

#[test]
fn line4_voxels() {
    let p = pack("stamp-line-4-vectors.json");
    for c in p["voxelNumbers"].as_array().unwrap() {
        let got = voxel_for_error_4(fbits(&c["lat"]).unwrap(), fbits(&c["lon"]).unwrap(), fbits(&c["alt"]), fbits(&c["error"]));
        if refused(c) {
            assert!(got.is_err(), "must refuse: {c}");
        } else {
            let (path, depth) = got.unwrap();
            assert_eq!((path, depth as i64), (bigv(&c["pathInt"]), c["depth"].as_i64().unwrap()), "{c}");
        }
    }
    for c in p["voxelText"].as_array().unwrap() {
        let got = voxel_for_text(c["lat"].as_str().unwrap(), c["lon"].as_str().unwrap(), c["alt"].as_str(), c["error"].as_str());
        if refused(c) {
            assert!(got.is_err(), "must refuse: {c}");
        } else {
            let (path, depth) = got.unwrap();
            assert_eq!((path, depth as i64), (bigv(&c["pathInt"]), c["depth"].as_i64().unwrap()), "{c}");
        }
    }
}

#[test]
fn line4_time() {
    let p = pack("stamp-line-4-vectors.json");
    for c in p["time"].as_array().unwrap() {
        let got = time_cell(c["text"].as_str().unwrap());
        if refused(c) {
            assert!(got.is_err(), "must refuse: {c}");
        } else {
            let t = got.unwrap();
            assert_eq!(
                (t.text.as_str(), t.level as i64, t.start_fs.to_string(), t.end_fs.to_string()),
                (c["canonical"].as_str().unwrap(), c["level"].as_i64().unwrap(), s(c, "startFs"), s(c, "endFs")),
                "{c}"
            );
        }
    }
    for c in p["unix"].as_array().unwrap() {
        let got = time_cell_from_unix(c["count"].as_str().unwrap().parse::<i128>().unwrap(), c["unit"].as_str().unwrap());
        if refused(c) {
            assert!(got.is_err(), "must refuse: {c}");
        } else {
            assert_eq!(got.unwrap().text, c["text"].as_str().unwrap(), "{c}");
        }
    }
    for c in p["timeContains"].as_array().unwrap() {
        let got = time_contains(c["a"].as_str().unwrap(), c["b"].as_str().unwrap()).unwrap();
        assert_eq!(got, c["contains"].as_bool().unwrap(), "{c}");
    }
}

#[test]
fn line4_stamps() {
    let p = pack("stamp-line-4-vectors.json");
    for c in p["stamps"].as_array().unwrap() {
        let i = &c["input"];
        let created = i["createdAtMs"].as_str().unwrap().parse::<i128>().unwrap();
        if created < i64::MIN as i128 || created > i64::MAX as i128 {
            assert!(refused(c));
            continue;
        }
        let st = Stamp4 {
            path_int: i["pathInt"].as_str().unwrap().parse().unwrap(),
            depth: i["depth"].as_i64().unwrap(),
            temporal: s(i, "temporal"),
            assignment: s(i, "assignment"),
            metric: s(i, "metric"),
            point: s(i, "point"),
            source: s(i, "source"),
            created_at_ms: created as i64,
            fact_kind: s(i, "factKind"),
            position_error: fbits(&i["positionError"]),
            point_value: os(i, "pointValue"),
            lat: fbits(&i["lat"]),
            lon: fbits(&i["lon"]),
            alt: fbits(&i["alt"]),
            lat_text: os(i, "latText"),
            lon_text: os(i, "lonText"),
            alt_text: os(i, "altText"),
            point_error: fbits(&i["pointError"]),
        };
        if refused(c) {
            assert!(stamp_id_4(&st).is_err(), "must refuse: {c}");
            assert!(stamp_vector_4(&st).is_err(), "must refuse: {c}");
        } else {
            assert_eq!(canonical_string_4(&st).unwrap(), c["canonical"].as_str().unwrap());
            assert_eq!(stamp_id_4(&st).unwrap(), c["stampId"].as_str().unwrap());
            assert_eq!(fact_canonical_string_4(&st).unwrap(), c["factCanonical"].as_str().unwrap());
            assert_eq!(fact_id_4(&st).unwrap(), c["factId"].as_str().unwrap());
            assert_eq!(vector_sha(&stamp_vector_4(&st).unwrap()), c["vectorSha256"].as_str().unwrap(), "{c}");
        }
    }
}

#[test]
fn line4_records() {
    let p = pack("stamp-line-4-vectors.json");
    for c in p["records"].as_array().unwrap() {
        let i = &c["input"];
        let got = make_record_4(&RecordInput4 {
            time: s(i, "time"),
            assignment: s(i, "assignment"),
            metric: s(i, "metric"),
            point: s(i, "point"),
            source: s(i, "source"),
            created_at_ms: i["createdAtMs"].as_str().unwrap().parse().unwrap(),
            fact_kind: s(i, "factKind"),
            lat: fbits(&i["lat"]),
            lon: fbits(&i["lon"]),
            alt: fbits(&i["alt"]),
            lat_text: os(i, "latText"),
            lon_text: os(i, "lonText"),
            alt_text: os(i, "altText"),
            position_error: fbits(&i["positionError"]),
            position_error_text: os(i, "positionErrorText"),
            point_error: fbits(&i["pointError"]),
            point_value: os(i, "pointValue"),
        });
        if refused(c) {
            assert!(got.is_err(), "must refuse: {c}");
            continue;
        }
        let r = got.unwrap();
        let st = &r.stamp;
        let want = &c["record"];
        assert_eq!(st.path_int.to_string(), want["pathInt"].as_str().unwrap(), "{c}");
        assert_eq!(st.depth, want["depth"].as_i64().unwrap(), "{c}");
        assert_eq!(st.temporal, want["temporal"].as_str().unwrap(), "{c}");
        assert_eq!(hexbits(st.lat), want["lat"], "{c}");
        assert_eq!(hexbits(st.lon), want["lon"], "{c}");
        assert_eq!(hexbits(st.alt), want["alt"], "{c}");
        assert_eq!(hexbits(st.position_error), want["positionError"], "{c}");
        assert_eq!(r.stamp_id, want["stampId"].as_str().unwrap(), "{c}");
        assert_eq!(r.fact_id, want["factId"].as_str().unwrap(), "{c}");
        assert_eq!(r.address, want["address"].as_str().unwrap(), "{c}");
        assert_eq!(vector_sha(&stamp_vector_4(st).unwrap()), want["vectorSha256"].as_str().unwrap(), "{c}");
    }
}

#[test]
fn line4_compare_and_tables() {
    let p = pack("stamp-line-4-vectors.json");
    for c in p["compare"].as_array().unwrap() {
        let got = compare_voxels(
            &bigv(&c["pathA"]), c["depthA"].as_i64().unwrap(), &bigv(&c["pathB"]), c["depthB"].as_i64().unwrap(),
        )
        .unwrap();
        assert_eq!(
            (got.relation, got.centre_pm.to_string(), got.edge_a_pm.to_string(), got.edge_b_pm.to_string()),
            (c["relation"].as_str().unwrap(), s(c, "centrePm"), s(c, "edgeAPm"), s(c, "edgeBPm")),
            "{c}"
        );
    }
    let strings = |v: &Value| -> Vec<String> { v.as_array().unwrap().iter().map(|x| x.as_str().unwrap().to_string()).collect() };
    for c in p["tables"].as_array().unwrap() {
        let header = strings(&c["header"]);
        let rows: Vec<Vec<String>> = c["rows"].as_array().unwrap().iter().map(strings).collect();
        let roles = TableRoles {
            lat: s(c, "lat"),
            lon: s(c, "lon"),
            time: s(c, "time"),
            assignment: s(c, "assignment"),
            height: os(c, "height"),
            error: os(c, "error"),
            metrics: if c["metrics"].is_null() { None } else { Some(strings(&c["metrics"])) },
            source: s(c, "source"),
            created_at_ms: c["createdAtMs"].as_str().unwrap().parse().unwrap(),
            fact_kind: s(c, "factKind"),
        };
        let got = records_from_table(&header, &rows, &roles);
        if refused(c) {
            assert!(got.is_err(), "must refuse: {c}");
            continue;
        }
        let t = got.unwrap();
        assert_eq!(t.records.iter().map(|r| r.stamp_id.clone()).collect::<Vec<_>>(), strings(&c["stampIds"]));
        assert_eq!(t.records.iter().map(|r| r.fact_id.clone()).collect::<Vec<_>>(), strings(&c["factIds"]));
        assert_eq!(t.records.iter().map(|r| r.address.clone()).collect::<Vec<_>>(), strings(&c["addresses"]));
        let rows_refused: Vec<i64> = t.refused.iter().map(|(k, _)| *k as i64).collect();
        let want: Vec<i64> = c["refusedRows"].as_array().unwrap().iter().map(|x| x.as_i64().unwrap()).collect();
        assert_eq!(rows_refused, want);
    }
}

#[test]
fn level_table_rows() {
    let p = pack("level-table-vectors.json");
    assert_eq!(DEGREE_PM.to_string(), s(&p, "degreePm"));
    let rows = p["rows"].as_array().unwrap();
    assert_eq!(rows.len(), 61);
    let table = level_table();
    assert_eq!(table.len(), 61);
    for (c, from_table) in rows.iter().zip(&table) {
        let got = level_row(c["level"].as_i64().unwrap()).unwrap();
        assert_eq!(&got, from_table);
        assert_eq!(
            (
                got.level as i64, got.edge_pm.to_string(), got.dms_unit, got.dms_decimals as i64, got.dm_unit,
                got.dm_decimals as i64, got.dd_decimals as i64, got.height_decimals as i64,
            ),
            (
                c["level"].as_i64().unwrap(), s(c, "edgePm"), c["dmsUnit"].as_str().unwrap(),
                c["dmsDecimals"].as_i64().unwrap(), c["dmUnit"].as_str().unwrap(), c["dmDecimals"].as_i64().unwrap(),
                c["ddDecimals"].as_i64().unwrap(), c["heightDecimals"].as_i64().unwrap(),
            ),
            "{c}"
        );
    }
    for level in p["refused"].as_array().unwrap() {
        assert!(level_row(level.as_i64().unwrap()).is_err(), "{level}");
    }
}

// Directions by whole numbers (spec/DIRECTIONS.md)

fn dir_big3(v: &Value) -> [num_bigint::BigInt; 3] {
    let a = v.as_array().unwrap();
    let n = |i: usize| a[i].as_str().unwrap().parse::<num_bigint::BigInt>().unwrap();
    [n(0), n(1), n(2)]
}

fn dir_big(v: &Value, k: &str) -> num_bigint::BigInt {
    v[k].as_str().unwrap().parse().unwrap()
}

fn dir_texts(v: &[num_bigint::BigInt]) -> Vec<String> {
    v.iter().map(|c| c.to_string()).collect()
}

fn dir_want(c: &Value, k: &str) -> Vec<String> {
    c[k].as_array().unwrap().iter().map(|v| v.as_str().unwrap().to_string()).collect()
}

fn dir_bits(v: &Value) -> Option<f64> {
    v.as_str().map(|h| f64::from_bits(u64::from_str_radix(h, 16).unwrap()))
}

/// Every case of a section: the stated answer, or a refusal with nothing in its place.
fn dir_check<T: PartialEq + std::fmt::Debug>(
    cases: &Value,
    run: impl Fn(&Value) -> Result<T, GobboError>,
    expected: impl Fn(&Value) -> T,
) {
    let cases = cases.as_array().unwrap();
    assert!(!cases.is_empty());
    for c in cases {
        if c["refused"].as_bool() == Some(true) {
            assert!(run(c).is_err(), "{c}");
        } else {
            assert_eq!(run(c).unwrap(), expected(c), "{c}");
        }
    }
}

#[test]
fn direction_vectors() {
    let p = pack("direction-vectors.json");
    assert_eq!(DIRECTION_ONE.to_string(), s(&p, "one"));
    assert_eq!(DIRECTION_DEGREE.to_string(), s(&p, "degree"));
    assert_eq!(MAX_POINT_PM.to_string(), s(&p, "maxPointPm"));
    assert_eq!(MAX_LENGTH_PM.to_string(), s(&p, "maxLengthPm"));
    let kind = |c: &Value| c["kind"].as_str().unwrap().to_string();

    dir_check(
        &p["voxelPoints"],
        |c| point_of_voxel(&dir_big(c, "pathInt"), c["depth"].as_i64().unwrap()).map(|v| dir_texts(&v)),
        |c| dir_want(c, "point"),
    );
    dir_check(
        &p["positionPoints"],
        |c| point_of_position(dir_bits(&c["lat"]).unwrap(), dir_bits(&c["lon"]).unwrap(), dir_bits(&c["alt"])).map(|v| dir_texts(&v)),
        |c| dir_want(c, "point"),
    );
    dir_check(&p["k"], |c| ellipsoid_k(&dir_big3(&c["point"])).map(|k| k.to_string()), |c| s(c, "k"));
    dir_check(
        &p["frames"],
        |c| direction_frame(&dir_big3(&c["point"]), &kind(c)).map(|f| (dir_texts(&f.north), dir_texts(&f.east), dir_texts(&f.down))),
        |c| (dir_want(c, "north"), dir_want(c, "east"), dir_want(c, "down")),
    );
    dir_check(
        &p["toNed"],
        |c| to_ned(&dir_big3(&c["point"]), &dir_big3(&c["delta"]), &kind(c)).map(|v| dir_texts(&v)),
        |c| dir_want(c, "ned"),
    );
    dir_check(
        &p["fromNed"],
        |c| from_ned(&dir_big3(&c["point"]), &dir_big3(&c["ned"]), &kind(c)).map(|v| dir_texts(&v)),
        |c| dir_want(c, "delta"),
    );
    dir_check(
        &p["azimuthTilt"],
        |c| azimuth_tilt(&dir_big3(&c["delta"])).map(|v| dir_texts(&v)),
        |c| vec![s(c, "azimuth"), s(c, "tilt"), s(c, "distance")],
    );
    dir_check(
        &p["fromAzimuthTilt"],
        |c| from_azimuth_tilt(&dir_big(c, "azimuth"), &dir_big(c, "tilt"), &dir_big(c, "distance")).map(|v| dir_texts(&v)),
        |c| dir_want(c, "delta"),
    );
    dir_check(
        &p["headingPitch"],
        |c| heading_pitch(&dir_big3(&c["ned"])).map(|v| dir_texts(&v)),
        |c| vec![s(c, "heading"), s(c, "pitch"), s(c, "distance")],
    );
    dir_check(
        &p["fromHeadingPitch"],
        |c| from_heading_pitch(&dir_big(c, "heading"), &dir_big(c, "pitch"), &dir_big(c, "distance")).map(|v| dir_texts(&v)),
        |c| dir_want(c, "ned"),
    );
    dir_check(
        &p["headingToGobbo"],
        |c| {
            heading_to_gobbo(&dir_big3(&c["point"]), &dir_big(c, "heading"), &dir_big(c, "pitch"), &kind(c))
                .map(|(a, t)| vec![a.to_string(), t.to_string()])
        },
        |c| vec![s(c, "azimuth"), s(c, "tilt")],
    );
    dir_check(
        &p["gobboToHeading"],
        |c| {
            gobbo_to_heading(&dir_big3(&c["point"]), &dir_big(c, "azimuth"), &dir_big(c, "tilt"), &kind(c))
                .map(|(h, q)| vec![h.to_string(), q.to_string()])
        },
        |c| vec![s(c, "heading"), s(c, "pitch")],
    );
}
