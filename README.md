# gobbo — Gobbo 9D Voxel Datum + STAMP Technology

**Copyright 2026 Gobbo Datum Labs.** **Gobbo 9D Voxel Datum** with **STAMP Technology** — **inventor: Adam Gobbo.** Licensed under **Apache-2.0**; retain `LICENSE`, `NOTICE`, `ATTRIBUTION.md`, and **`EULA.md`** when redistributing. See `ATTRIBUTION.md` for citation text and goodwill rules.

**Binding supplemental terms:** By **downloading, installing, or using** this SDK in any language, you agree to the [Gobbo SDK Supplemental End User License Agreement (`EULA.md`)](https://github.com/gobbo-datum-labs/gobbo/blob/main/EULA.md), which sets the only permitted names for the **Gobbo 9D Voxel Datum** (**Permitted Gobbo Designations**) and the naming of **STAMP**, **STAMP Format** and **E-STAMP**. If you do not agree, do not download or use it.

**Open source:** install from PyPI with `pip install gobbo`. Source and issues live at **[github.com/gobbo-datum-labs/gobbo](https://github.com/gobbo-datum-labs/gobbo)**. Writing STAMPs with this SDK is free; **reading/querying** the hosted Gobbo STAMP collection at scale is a paid service of [Gobbo Datum Labs](https://www.gobbodatumlabs.com).

**The standard:** the written specification is in [`spec/`](spec/README.md) and the shared conformance pack every implementation must pass is in [`conformance/`](conformance/README.md).

**Languages:** Python (`pip install gobbo`), TypeScript (`npm install @gobbodatumlabs/gobbo`, source in [`ts/`](ts)), [Go](go) (`go get github.com/gobbo-datum-labs/gobbo/go@v1.3.0`), [Swift](swift) (add this repository's address as a package, version 4.1.0), [Rust](rust), [C](c), [Kotlin](kotlin) and [C# / .NET](csharp). Each works out the same Gobbo Voxel from latitude, longitude and altitude, mints the same `stamp_id`, writes the same sentence, builds the same STAMP vector and scores E-STAMPs the same way; all eight are held to the same conformance pack. **Databases:** the same answers as SQL functions inside [PostgreSQL and Oracle](sql) (Gobbo Voxel, `stamp_id`, sentence, STAMP vector), held to the same pack.

**The exactitude line (new in 4.0.0):** a second way to make a record, beside the first and changing nothing in it. Depth comes from the stated position error by strict containment at factor 1.0. When no error is stated the record says "not stated" and none is invented. Anything out of range is refused, never altered. Each record has a record ID (`stampv:3`), a fact ID that two producers of the same fact share (`factv:1`), a written address with check digits (`gv1:25:24961077860043419834183:96`) and the same STAMP vector. Every build gives the same answers; see [`spec/STAMP_LINE_3.md`](spec/STAMP_LINE_3.md).

**The size line (new in 4.1.0):** the Gobbo Voxel of a record is the stated position at the size the stated error calls for, so the same error gives the same level everywhere on Earth: 5 m is level 26, about 15 m. With no error recorded the position is read as exact (level 60) and the record says "not stated". Every value enters as letters and is kept as written: `007` is not `7`. Height is stated or not stated, never filled in. Time is a UTC cell at the resolution written: `2026` is the whole year, `2026-12-19` the whole day. Each record has a record ID (`stampv:4`), a fact ID (`factv:2`), the written address and a vector (`stampvec:2`). The line stands beside the earlier ones and changes none of them. Every build gives the same answers; see [`spec/STAMP_LINE_4.md`](spec/STAMP_LINE_4.md), the [level table](#levels-the-edge-of-every-gobbo-voxel-and-the-digits-that-reach-it) and, for iPhone and Android, [`docs/PHONES.md`](docs/PHONES.md).

**For AI:** a STAMP server for AI assistants (`pip install "gobbo[mcp]"`, then `gobbo-mcp`; its `make_stamp` tool writes the size line and fills in nothing the data does not state), converters from GeoJSON, CSV, ADS-B, GPX, KML, METAR, weather model files (GRIB2, NetCDF), GeoTIFF and LAS, the STAMP vector (one fixed vector per STAMP, identical for identical STAMP data in every language), and give-to-get sharing at coarse Gobbo Voxels. See [`docs/AI_NATIVE.md`](docs/AI_NATIVE.md).

Universal positioning framework for converting spatial data to Gobbo octree paths. "The one datum to rule them all."

## Installation

```bash
pip install gobbo
```

```python
import gobbo
```

That is the only install line and the only import name. The core package is
dependency-free standard-library Python.

**Optional dependency groups:**

```bash
pip install "gobbo[geospatial]"   # pyproj, laspy, rasterio, shapely, mpmath, mgrs — UTM/MGRS + file parsers
pip install "gobbo[grids]"        # xarray, cfgrib, netCDF4 — weather model and satellite files into STAMPs
pip install "gobbo[gnss]"         # NumPy — PPP helpers in gobbo.core.gnss
pip install "gobbo[http]"         # requests — GobboClient for hosted /api/stamps/*
pip install "gobbo[http-strict]"  # requests + pydantic — typed HTTP responses
```

## Learn it (training course ships in the package)

A complete beginner-to-formal course is bundled inside the wheel:

- **`gobbo/docs/training/README.md`** — Lessons 0–8: why Gobbo, the nine
  dimensions, G-Line / H-Plane / N-Line, depth + Sphere-in-Voxel, STAMP
  Technology, a hands-on first-stamp tutorial, 2TD vs GHN angles, the
  identity epoch, and collections.
- **`gobbo/docs/formal/PRIMER.md`** — faithful condensed formal primer with
  pointers to the frozen normative specifications.
- **`gobbo/examples/`** — runnable scripts (`01_lla_to_voxel.py`,
  `02_create_stamp.py`, `03_ghn_and_2td.py`).

Locate them after install:

```python
import gobbo, pathlib
print(pathlib.Path(gobbo.__file__).parent / "docs" / "training")
```

## Quick start

```python
import gobbo

# Position → voxel identity (identity epoch v2, exact on every platform)
path_int, depth = gobbo.gobbo_from_lla(40.6413, -73.7781, 4.0, depth=30)
print(gobbo.path_int_to_path_oct(path_int, depth))

# Honest depth from GPS precision (Sphere-in-Voxel rule)
d = gobbo.gobbo_depth_for_precision_lla(40.6413, -73.7781, 4.0, 5.0)

# Mint an immutable STAMP fact (stampv:2 content-addressed id + frozen sentence)
stamp = gobbo.create_stamp(
    lat=40.6413, lon=-73.7781, alt=4.0, depth=30,
    temporal=1752444000, assignment="sensor:jfk-roof-1",
    metric="temperature_c", point=22.5, source="quickstart",
)
print(stamp.stamp_id)
print(stamp.sentence)
# At …@30 at 2025-07-13T22:00:00.000Z, sensor:jfk-roof-1's temperature_c of 22.5, per quickstart.

# A value with its unit and ± error, and a forecast (E-STAMP) scored against it
seen = gobbo.create_stamp(
    lat=13.4834, lon=144.7967, alt=10668, precision_m=30,
    temporal=1797562800000, assignment="callsign:GDL1", metric="ground_speed",
    point=452, point_unit="kt", point_error=3, source="adsb.lol",
)
print(seen.sentence)   # … callsign:GDL1's ground_speed of 452 kt ±3, per adsb.lol.
forecast = gobbo.create_estamp(
    lat=13.4834, lon=144.7967, alt=10668, precision_m=30,
    valid_at=1797562800000, issued_at=1797559200000,
    assignment="callsign:GDL1", metric="ground_speed",
    point=450, point_unit="kt", point_error=5, source="gdl.forecast",
)
print(forecast.sentence)  # … ground_speed will be 450 kt ±5, per gdl.forecast, issued …
print(gobbo.score_estamp(forecast, seen).sentence)
```

## Levels: the edge of every Gobbo Voxel and the digits that reach it

Every level halves the edge of the Gobbo Voxel, from 1,000,000 km at level 0
to 0.87 nm at level 60. The table shows one latitude written three ways, with
the fewest digits that reach each level. The same digits work for a
longitude.

<!-- level-table:start -->
| Level | Edge of the Gobbo Voxel | Degrees, minutes, seconds | Degrees, decimal minutes | Decimal degrees |
|---|---|---|---|---|
| 0 | 1,000,000 km | 13° | 13° | 13° |
| 1 | 500,000 km | 13° | 13° | 13° |
| 2 | 250,000 km | 13° | 13° | 13° |
| 3 | 125,000 km | 13° | 13° | 13° |
| 4 | 62,500 km | 13° | 13° | 13° |
| 5 | 31,250 km | 13° | 13° | 13° |
| 6 | 15,625 km | 13° | 13° | 13° |
| 7 | 7,813 km | 13° | 13° | 13° |
| 8 | 3,906 km | 13° | 13° | 13° |
| 9 | 1,953 km | 13° | 13° | 13° |
| 10 | 977 km | 13° | 13° | 13° |
| 11 | 488 km | 13° | 13° | 13° |
| 12 | 244 km | 13° | 13° | 13° |
| 13 | 122 km | 13° | 13° | 13° |
| 14 | 61.0 km | 13° 26′ | 13° 26′ | 13.4° |
| 15 | 30.5 km | 13° 26′ | 13° 26′ | 13.4° |
| 16 | 15.3 km | 13° 26′ | 13° 26′ | 13.4° |
| 17 | 7.63 km | 13° 26′ | 13° 26′ | 13.44° |
| 18 | 3.81 km | 13° 26′ | 13° 26′ | 13.44° |
| 19 | 1.91 km | 13° 26′ | 13° 26′ | 13.44° |
| 20 | 0.95 km | 13° 26′ 12″ | 13° 26.2′ | 13.437° |
| 21 | 477 m | 13° 26′ 12″ | 13° 26.2′ | 13.437° |
| 22 | 238 m | 13° 26′ 12″ | 13° 26.2′ | 13.437° |
| 23 | 119 m | 13° 26′ 12″ | 13° 26.21′ | 13.437° |
| 24 | 59.6 m | 13° 26′ 12″ | 13° 26.21′ | 13.4368° |
| 25 | 29.8 m | 13° 26′ 12.3″ | 13° 26.21′ | 13.4368° |
| 26 | 14.9 m | 13° 26′ 12.3″ | 13° 26.206′ | 13.4368° |
| 27 | 7.45 m | 13° 26′ 12.3″ | 13° 26.206′ | 13.43676° |
| 28 | 3.73 m | 13° 26′ 12.3″ | 13° 26.206′ | 13.43676° |
| 29 | 1.86 m | 13° 26′ 12.35″ | 13° 26.206′ | 13.43676° |
| 30 | 0.93 m | 13° 26′ 12.35″ | 13° 26.2058′ | 13.436763° |
| 31 | 466 mm | 13° 26′ 12.35″ | 13° 26.2058′ | 13.436763° |
| 32 | 233 mm | 13° 26′ 12.346″ | 13° 26.2058′ | 13.436763° |
| 33 | 116 mm | 13° 26′ 12.346″ | 13° 26.20576′ | 13.436763° |
| 34 | 58.2 mm | 13° 26′ 12.346″ | 13° 26.20576′ | 13.4367627° |
| 35 | 29.1 mm | 13° 26′ 12.3457″ | 13° 26.20576′ | 13.4367627° |
| 36 | 14.6 mm | 13° 26′ 12.3457″ | 13° 26.205761′ | 13.4367627° |
| 37 | 7.28 mm | 13° 26′ 12.3457″ | 13° 26.205761′ | 13.43676269° |
| 38 | 3.64 mm | 13° 26′ 12.3457″ | 13° 26.205761′ | 13.43676269° |
| 39 | 1.82 mm | 13° 26′ 12.34568″ | 13° 26.2057613′ | 13.43676269° |
| 40 | 0.91 mm | 13° 26′ 12.34568″ | 13° 26.2057613′ | 13.436762689° |
<!-- level-table:end -->

- One degree is 111.3 km, one minute is 1,855 m and one second is 30.9 m,
  measured on the equator, so the digits are enough anywhere on Earth.
- A height in whole metres reaches level 29. One decimal of a metre reaches
  level 33, two reach 36, three reach 39 and four reach 43.
- The level of a record still comes from its stated error, never from how
  many digits were written.

The table is built into every SDK and both databases, for all 61 levels
(0 to 60). The rule is in [`spec/LEVELS.md`](spec/LEVELS.md) and every build
is tested against the same file,
[`conformance/level-table-vectors.json`](conformance/level-table-vectors.json).

A phone gives latitude and longitude as a 64-bit number, which reaches level
58 everywhere. How to put an iPhone's or an Android phone's latitude,
longitude, height and compass into a record is in
[`docs/PHONES.md`](docs/PHONES.md).

```python
import gobbo

row = gobbo.level_row(26)
print(row.edge_pm)                      # 14901161193847 picometres (14.9 m)
print(row.dms_unit, row.dms_decimals)   # second 1   -> 13° 26′ 12.3″
print(row.dm_unit, row.dm_decimals)     # minute 3   -> 13° 26.206′
print(row.dd_decimals)                  # 4          -> 13.4368°
print(len(gobbo.level_table()))         # 61
```

| Language | One level | All 61 levels |
|---|---|---|
| Python | `gobbo.level_row(26)` | `gobbo.level_table()` |
| TypeScript | `levelRow(26)` | `levelTable()` |
| Rust | `gobbo::level_row(26)` | `gobbo::level_table()` |
| C | `gobbo_level_row(26)` | call it for 0 to 60 |
| Go | `gobbo.LevelRow(26)` | `gobbo.LevelTable()` |
| Kotlin | `Levels.row(26)` | `Levels.table()` |
| Swift | `Levels.row(26)` | `Levels.table()` |
| C# | `Levels.Row(26)` | `Levels.Table()` |
| PostgreSQL | `SELECT * FROM gobbo.level_row(26)` | `SELECT * FROM gobbo.level_table()` |
| Oracle | `gobbo.level_row(26)` | `SELECT * FROM TABLE(gobbo.level_table)` |

## Directions: the G-Line, H-Plane and N-Line by whole numbers

Every direction at a place is worked out with whole numbers, so every
language and both databases give the same answer, digit for digit. A length
is whole picometres. An angle is whole picodegrees (10^12 to the degree). A
unit direction is three whole numbers in parts of 10^30.

There are two frames, and every call names the one it wants. Nothing is
assumed.

- **`"gobbo"`**: Down is the G-Line, the straight line to the Earth's
  centre. North is the N-Line, in the H-Plane. This is the frame the datum
  has always had.
- **`"drone"`**: Down is straight down through the WGS 84 ellipsoid and
  North is true north. This is the North, East, Down (NED) that a drone, a
  phone and a survey use.

East is the same in both. North and Down are tipped from one frame to the
other: not at all on the equator and at the poles, and at most 0.19 degrees
near latitude 45. At Sydney the tip is 0.178 degrees, so 1 km flown level to
the north in the drone frame is 3.1 m off level in the Gobbo frame.

```python
from gobbo import directions as d

# A drone 120 m above the ellipsoid at Sydney airport, as a point in picometres.
x, y, z = d.point_of_position(-33.9461, 151.1772, 120.0)

# 1 km north in the drone's North, East, Down, as a displacement along the Earth's axes.
dx, dy, dz = d.from_ned(x, y, z, 1000 * 10**12, 0, 0, "drone")
# (-489233735993933, 269212100277264, 829563256557161)

d.to_ned(x, y, z, dx, dy, dz, "drone")    # (1000000000000000, 0, 0)
d.to_ned(x, y, z, dx, dy, dz, "gobbo")    # (999995171681112, 0, -3107509366430)

# True heading 045 and pitch 10 up, as Gobbo Azimuth and Gobbo Tilt, and back.
azimuth, tilt = d.heading_to_gobbo(x, y, z, 45 * d.DEGREE, 10 * d.DEGREE, "drone")
# (336248761909724, 118731837729763): 336.248761909724 and 118.731837729763 degrees
d.gobbo_to_heading(x, y, z, azimuth, tilt, "drone")    # (45000000000000, 10000000000000)
```

A place is the centre of a Gobbo Voxel (`point_of_voxel`) or a stated
position (`point_of_position`). The other functions are `frame` (the three
unit directions), `to_ned` and `from_ned`, `azimuth_tilt` and
`from_azimuth_tilt`, `heading_pitch` and `from_heading_pitch`,
`heading_to_gobbo` and `gobbo_to_heading`, and `ellipsoid_k`. In the drone
frame a heading is the true heading. In the Gobbo frame it is the local
azimuth from the N-Line. An angle outside its range is refused, never
wrapped.

| Language | The frame of a place | True heading and pitch to Gobbo Azimuth and Tilt |
|---|---|---|
| Python | `gobbo.directions.frame(x, y, z, "drone")` | `gobbo.directions.heading_to_gobbo(x, y, z, heading, pitch, "drone")` |
| TypeScript | `directionFrame(x, y, z, "drone")` | `headingToGobbo(x, y, z, heading, pitch, "drone")` |
| Rust | `gobbo::direction_frame(&point, "drone")` | `gobbo::heading_to_gobbo(&point, &heading, &pitch, "drone")` |
| C | `gobbo_direction_frame(x, y, z, "drone")` | `gobbo_heading_to_gobbo(x, y, z, heading, pitch, "drone")` |
| Go | `gobbo.DirectionFrameAt(point, "drone")` | `gobbo.HeadingToGobbo(point, heading, pitch, "drone")` |
| Kotlin | `Directions.frame(point, "drone")` | `Directions.headingToGobbo(point, heading, pitch, "drone")` |
| Swift | `Directions.frame(point, "drone")` | `Directions.headingToGobbo(point, heading, pitch, "drone")` |
| C# | `Directions.Frame(point, "drone")` | `Directions.HeadingToGobbo(point, heading, pitch, "drone")` |
| PostgreSQL | `SELECT * FROM gobbo.direction_frame(x, y, z, 'drone')` | `SELECT * FROM gobbo.heading_to_gobbo(x, y, z, heading, pitch, 'drone')` |
| Oracle | `gobbo.direction_frame(x, y, z, 'drone')` | `gobbo.heading_to_gobbo(x, y, z, heading, pitch, 'drone')` |

The rule is in [`spec/DIRECTIONS.md`](spec/DIRECTIONS.md). Every build is
tested against the same 3,740 cases,
[`conformance/direction-vectors.json`](conformance/direction-vectors.json),
and against each other on random cases. The float functions of the GHN frame
below are unchanged. Magnetic north is not part of this: it needs a model of
the Earth's field and a date, which sit above the datum.

## Features

- Convert ECEF, LLA, UTM, MGRS to Gobbo paths; decode paths back to
  centers/bounds (centre doctrine).
- **Exact identity core** (`gobbo.core.gobbo_exact`): BigInt fixed-point
  WGS-84 transform, picometer voxel grid, deterministic trig — bit-identical
  voxel identity across Python / TypeScript / Kotlin / Swift (identity
  epoch v2).
- **STAMP minting** (`gobbo.create_stamp`) with the frozen `stampv:2`
  canonical serialization and SHA-256 `stamp_id`. Each STAMP is one checkable
  sentence: value, unit, ± error and source.
- **E-STAMP** (`gobbo.create_estamp`, `gobbo.score_estamp`): a forecast is the
  same sentence in the future tense, scored when the real STAMP arrives.
- **GHN frame** (`gobbo.gobbo_ghn_basis`, `gobbo.gobbo_ghn_basis_from_ecef`):
  G-Line (ECEF radial) / H-Plane / N-Line (ECEF +Z projected onto the
  H-Plane) local NED basis at a voxel centre or at any ECEF point.
- **Centre → centre voxel vectors** (`gobbo_distance`, `gobbo_voxel_to_ned`,
  `gobbo_center_ecef_m`): every Gobbo Voxel has one reference point, its
  centre — the seam point where all eight children meet. Voxel-to-voxel
  quantities run centre to centre; the segment frame is the GHN basis at the
  origin voxel's centre (also where its own dims 7–9 and LLA are evaluated).
- **Pairwise STAMP interaction math:** line counts C(n,2), Gobbo Azimuth /
  Tilt / distance (2TD) from ECEF deltas, linear E-STAMP along a segment,
  1/8 parent mean and partial-n mean over children (see
  `docs/PAIRWISE_LINES_AND_ENRICHMENTS.md`).
- Parse LAS, GeoJSON, SRTM to voxel lists when the `geospatial` extra is
  installed.
- Spatial ops: overlap, diff, fuse, distance.
- CLI entry point: `gobbo` (see `gobbo/core/cli.py`).

## HTTP client (Gobbo STAMP API)

For calling a deployed API (`/api/stamps/push`, `by-voxel`, E-STAMP routes),
install the **`http`** extra and use `gobbo.http_client.GobboClient`:

```python
from gobbo.http_client import GobboClient

client = GobboClient(
    # base_url defaults to https://gobbodatumlabs.com; pass another host
    # that implements the same /api/stamps/* routes to use it instead.
    bearer_token="...",  # optional for public routes
    api_key="...",       # optional if the server enables x-api-key
)
rows = client.get_stamps_by_voxel(path_int="123", depth=23)
```

Strict response parsing (Pydantic):

```python
from gobbo.http_client import GobboClient
from gobbo.stamp_http_models import parse_by_voxel_response

client = GobboClient(bearer_token="…")
data = client.get_stamps_by_voxel(path_int="1", depth=10)
typed = parse_by_voxel_response(data)
```



## Deterministic STAMP utilities

**`fact_kind`** must be one of: `raw_measurement`,
`derived_measurement`, `estimate`, `label`, `correction` — same as the hosted
API schema. Defaults use `raw_measurement`.

- `gobbo.core.stamp_models` — `StampSpatial`, `StampFact`,
  `StampInteractionRow`, `FACT_KIND_*` literals
- `gobbo.core.stamp_sentence` — frozen canonical sentence builder
  (`At {voxel}@{depth} at {timeIso}, {assignment}'s {metric} of {value}[ ±{error}][, per {source}].`)
- `gobbo.core.estamp` — `create_estamp` (the future tense) and `score_estamp`
- `gobbo.core.stamp_canonical` — frozen `stampv:2` serialization +
  `compute_stamp_id_v2`
- `gobbo.core.stamp_interactions` — `compute_delta_t_seconds`,
  `compute_delta_v`, `compute_interaction_metrics`, `build_interaction_row`

CLI access for non-developers:

```bash
gobbo stamp-sentence --path-int 123 --depth 10 --temporal "2026-04-12T10:11:12Z" --assignment "sensor.alpha" --metric "temperature_c" --point 23.5
```

## Tests and conformance

Golden-vector conformance (identity epoch v2 + `stampv:2`, GHN basis incl.
the pole fallback, Sphere-in-Voxel, 2TD, segment traversal) and the full test
suite run under the stdlib runner:

```bash
python3 -m unittest discover -s tests
```

`pytest` also collects the same files (`python3 -m pytest tests`) but is not
required. The golden vectors come from the shared conformance pack in
[`conformance/`](conformance/README.md), the same files every language
implementation is tested against.
The HTTP-client tests need the `http` / `http-strict` extras (`requests`,
`pydantic`) and skip when they are not installed; the UTM/MGRS round-trip
tests need the geospatial extra (`pip install "gobbo[geospatial]"`).

## Documentation in this bundle

| Path | Contents |
|------|----------|
| `gobbo/docs/training/` | Lessons 0–8 — full beginner-to-formal course |
| `gobbo/docs/formal/PRIMER.md` | Formal primer → frozen specs bridge |
| `gobbo/examples/` | Runnable training example scripts |
| `spec/` | The Gobbo STAMP Standard: STAMP, `stampv:2`, exact datum transform, the size line, the level table, directions by whole numbers |
| `conformance/` | Shared conformance pack (golden vectors for every language) |
| `ts/`, `rust/`, `c/`, `go/`, `kotlin/`, `swift/`, `csharp/` | The other language SDKs |
| `sql/` | Gobbo functions inside PostgreSQL and Oracle |
| `embedded/` | ESP32 and other small boards: the C interface with no operating system underneath |
| `docs/PHONES.md` | iPhone and Android: latitude, longitude, height and compass in Gobbo records |
| `docs/PAIRWISE_LINES_AND_ENRICHMENTS.md` | Pairwise lines, §7 encoding, E-STAMP linear model, parent/child means |
| `gobbo/core/gobbo.py` | Octree path generation, converters, spatial ops |
| `gobbo/core/gobbo_exact.py` | Exact fixed-point identity core (epoch v2) |

## License and attribution

- License: **Apache-2.0** (`LICENSE`)
- Required attribution notices: `NOTICE`
- Branding/trademark usage guidance: `TRADEMARKS.md`
- Suggested software citation metadata: `CITATION.cff`

The Apache-2.0 license keeps the SDK open source and broadly adoptable, while
`NOTICE` and `TRADEMARKS.md` preserve clear attribution to Gobbo Datum and
Gobbo Datum Labs and protect against misleading branding.
