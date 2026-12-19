# Gobbo for Rust

> **Terms:** by downloading, installing or using this SDK you agree to the [Gobbo SDK Supplemental End User License Agreement](https://github.com/gobbo-datum-labs/gobbo/blob/main/EULA.md), which sets the permitted Gobbo names and the naming of STAMP, STAMP Format and E-STAMP. The code is licensed under Apache-2.0.

The same Gobbo Voxel address, the same `stamp_id`, the same STAMP sentence, the same STAMP vector and the same E-STAMP scoring as
every other Gobbo SDK, held to the shared [conformance pack](../conformance).

```rust
use gobbo::{build_stamp_sentence, stamp_id_v2, CanonicalStampInput, SentenceInput};

let id = stamp_id_v2(&CanonicalStampInput {
    path_oct: Some("5222222126004010350053".into()),
    path_int: "48752105195397304363".into(),
    depth: 22,
    temporal_ms: 1752444000000,
    assignment: "callsign:GDL1".into(),
    metric: "ground_speed".into(),
    point: "452".into(),
    source: "adsb.lol".into(),
    created_at_ms: 1752444000123,
    ..Default::default()
})?;

let sentence = build_stamp_sentence(&SentenceInput {
    path_oct: Some("5222222126004010350053".into()),
    depth: 22,
    time: "1752444000000".into(),
    assignment: "callsign:GDL1".into(),
    metric: "ground_speed".into(),
    point: "452".into(),
    point_unit: Some("kt".into()),
    point_error: Some(3.0),
    source: Some("adsb.lol".into()),
    ..Default::default()
})?;
// At 5222222126004010350053@22 at 2025-07-13T22:00:00.000Z, callsign:GDL1's ground_speed of 452 kt ±3, per adsb.lol.
```

The Gobbo Voxel that holds a point, exact on every machine:

```rust
use gobbo::{compute_gobbo, compute_gobbo_high, voxel_center_ecef_pm};

let voxel = compute_gobbo(38.870996167380284, -77.05597707092063, 0.0, 22)?;
assert_eq!(voxel.path_int.to_string(), "48752105195416256316");
assert_eq!(voxel.path_oct(), "5222222126004120577474");

let fit = compute_gobbo_high(38.870996167380284, -77.05597707092063, 0.0, 5.0)?; // 5 m precision
let centre = voxel_center_ecef_pm(&voxel.path_int, voxel.depth);                 // integer picometres
```

Also here: exact bounds, the GHN frame, Gobbo Azimuth and Tilt
(`ecef_offset_to_two_td`) and the Gobbo Voxels along a segment
(`traverse_voxels_between_ecef`).

Directions by whole numbers: the frame of a place (`direction_frame`), North, East,
Down of a displacement (`to_ned`, `from_ned`) and a true heading and pitch
as Gobbo Azimuth and Gobbo Tilt (`heading_to_gobbo`, `gobbo_to_heading`), in the Gobbo frame
(`"gobbo"`, the G-Line, H-Plane and N-Line) or the drone frame (`"drone"`,
true north and straight down through the ellipsoid). Whole picometres and
picodegrees, the same answer in every language
([`spec/DIRECTIONS.md`](../spec/DIRECTIONS.md)).

The centre of a Gobbo Voxel as a place again: `voxel_center_lla`.

**Small boards.** With `default-features = false` the crate is `no_std` and
needs only an allocator; every answer is the same. ESP32, Arduino and C on
a microcontroller: see [`../embedded`](../embedded).

`cargo build --release` also produces `libgobbo.a` and `libgobbo.so` for the C
interface in [`../c`](../c).

Test: `cargo test`, and `cargo test --no-default-features` for the small-board build. Licence: Apache-2.0. Please credit "Gobbo 9D Voxel Datum
and Gobbo STAMP Technology" ([ATTRIBUTION](../ATTRIBUTION.md)).
