# Changelog

All notable changes to the `gobbo` Python package are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [4.1.0] - 2026-12-19

### Added — the size line

A new version line beside the existing ones (`spec/STAMP_LINE_4.md`). Every
earlier line is unchanged and frozen, the exactitude line of 4.0.0 included.

- **The Gobbo Voxel is sized from the stated error** (identity epoch 4): the
  stated position, at the deepest depth whose edge is at least the width of
  the error. The same error gives the same size everywhere on Earth. With no
  error recorded the position is read as exact (depth 60) and the record
  says "not stated".
- **Every cell enters as letters** and is kept as written. `007` is not `7`.
  Positions, heights and errors given as letters are read by whole numbers
  with no float between. Text is hashed exactly as written; nothing is
  normalised.
- **Height is stated or not stated.** Not stated gives the point of the
  ellipsoid at that latitude and longitude, and the record carries no height.
- **Time is a nested UTC cell** at the resolution written: `2026` is the
  whole year, `2026-12-19` the whole day.
- **Comparing two Gobbo Voxels** gives the relation (same, one holds the
  other, apart), the centre-to-centre distance and the edge of each, by whole
  numbers.
- **A table becomes records by one rule**: one record per value cell, and a
  refused row is reported with its number and the reason.
- New record ID `stampv:4`, fact ID `factv:2`, vector `stampvec:2`.
  `conformance/stamp-line-4-vectors.json` holds the cases.

### Added — the level table

- **The level table is built into every SDK and both databases**
  (`spec/LEVELS.md`): for each level from 0 to 60, the edge of the Gobbo
  Voxel and the fewest written digits of a latitude or longitude that reach
  it, in degrees, minutes and seconds, in degrees and decimal minutes and in
  decimal degrees, with the decimals of a height. Python: `gobbo.level_row`
  and `gobbo.level_table`. The table is printed in the README. Every build is
  tested against `conformance/level-table-vectors.json`. It changes no
  answer of any line; the level of a record still comes from its stated
  error.

### Added — directions by whole numbers

- **The G-Line, the H-Plane and the N-Line by whole numbers, in every SDK
  and both databases** (`spec/DIRECTIONS.md`). A length is whole picometres,
  an angle whole picodegrees (10^12 to the degree) and a unit direction
  three whole numbers in parts of 10^30, so every build gives the same
  answer, digit for digit.
- **Two frames, named in every call.** `"gobbo"`: Down is the G-Line to the
  Earth's centre and North is the N-Line. `"drone"`: Down is straight down
  through the WGS 84 ellipsoid and North is true north, the North, East,
  Down a drone uses. There is no default frame.
- **Exact conversions for drone work**: a displacement to North, East, Down
  and back; Gobbo Azimuth and Gobbo Tilt and back; heading and pitch and
  back; and a true heading and pitch at any place to Gobbo Azimuth and Gobbo
  Tilt and back. An angle outside its range is refused, never wrapped.
- Python: `gobbo.directions` (`point_of_voxel`, `point_of_position`,
  `frame`, `to_ned`, `from_ned`, `azimuth_tilt`, `from_azimuth_tilt`,
  `heading_pitch`, `from_heading_pitch`, `heading_to_gobbo`,
  `gobbo_to_heading`, `ellipsoid_k`). The names in the other builds are in
  the README.
- Every build is tested against the 3,740 cases of
  `conformance/direction-vectors.json`, and the builds are checked against
  each other on random cases (2,000,000 before this release, no build
  differing).
- The float functions of the GHN frame are unchanged. Magnetic north is not
  part of this.

### Added — iPhone and Android guide

- **`docs/PHONES.md`**: what an iPhone and an Android phone give for
  latitude, longitude, position error, height, time and compass, and where
  each value goes in a record. Height is the height above the WGS 84
  ellipsoid (`ellipsoidalAltitude`, `getAltitude()`), never the sea level
  height; a heading is a fact of its own; a value the phone did not state is
  left "not stated". Swift and Kotlin examples, with one record every build
  must reproduce (tested in Python, Swift and Kotlin).

### Changed — the STAMP server for AI

- **`make_stamp` writes the size line and invents nothing.** The source and
  the kind of fact must be stated. The position error and the height are
  given only when the data has them: with an error the Gobbo Voxel is the
  size of that error, without one the position is read as exact and the
  record says "not stated"; without a height the record is the point on the
  ellipsoid. Latitude and longitude may be given as text, kept as written.
  The value is kept as written (`007` is not `7`). Time is UTC as written
  (`2026` is the whole year); a Unix count needs `time_unit`. The answer is
  the record with its record ID, fact ID and written address, and with
  `include_vector` its `stampvec:2` vector. The arguments `unit`, `depth`
  and `precision_m` are gone (the unit goes in the metric name), and there
  is no default source, height or depth. The answer has no sentence, because
  the size line defines none.
- **`locate` sizes the Gobbo Voxel from the stated error** (`precision_m`):
  5 m is depth 26 everywhere. With neither an error nor a depth the position
  is read as exact (depth 60); before, it was depth 30. A height left out is
  the point on the ellipsoid.
- `score_forecast` and `convert_to_stamps` still write the earlier line
  (`stampv:2`) and now name it in their answer (`stampLine`).

## [4.0.0] - 2026-12-19

### Added — the exactitude line

A new version line beside the existing ones (`spec/STAMP_LINE_3.md`,
standard version 2.0). `gobbo:v1`, `stampv:2` and `stampvec:1` are unchanged
and frozen: every existing STAMP keeps its address, its ID, its sentence and
its vector, and every existing function gives the answer it gave before.

- **Depth by strict containment at factor 1.0** (identity epoch 3). The
  Gobbo Voxel is the deepest one that holds the stated position error on
  every axis.
- **Nothing is invented.** A position error that is not stated is recorded
  as "not stated", with no default in its place. An error of zero, a
  negative or non-finite error, a latitude or longitude out of range and a
  time out of range are refused, never altered.
- **The record ID `stampv:3`.** The stated error, the kind of fact and the
  position as written are inside the ID.
- **The fact ID `factv:1`.** Two producers who stamp the same fact get the
  same fact ID, whatever their source name and whenever they made the record.
- **The written address `gv1`**, one short text with two check digits, such
  as `gv1:25:24961077860043419834183:96`.
- **The vector.** A record of the new line has the `stampvec:1` vector
  unchanged. "Position error not stated" is carried as it always was.
- **One way in, the same for every kind of data.** In Python,
  `gobbo.core.line3.make_record` makes a record from what the producer
  states. It holds no rule for any one source.
- **In every build:** Python (`gobbo.core.line3`), Rust (`line3`), C
  (`gobbo_voxel_for_error`, `gobbo_stamp_id_3`, `gobbo_fact_id`,
  `gobbo_stamp_vector_3`, `gobbo_format_address`), TypeScript
  (`@gobbodatumlabs/gobbo/line3`), Go (`VoxelForError`, `StampID3`, `FactID`,
  `StampVector3`), Kotlin and Swift (`Line3`), C# (`Line3`), PostgreSQL
  (`gobbo.voxel_for_error`, `gobbo.stamp3_id`, `gobbo.fact_id`,
  `gobbo.stamp3_vector`) and Oracle (package `GOBBO`).
- `conformance/stamp-line-3-vectors.json`: 2,394 cases for the new line,
  with the vector of each valid record. Every build passes all of them, and
  3,000,000 random records, ordinary and at the edges, gave the same answer
  in every build.

### Fixed — number and time text

- Rust (and C and the small-board build, which use it): a number exactly
  halfway between two shortest digit strings is now printed with the even
  last digit, as the frozen number rule says (`-194585816994577.12`, not
  `.13`). About 1 random float64 in 1,700 was affected; ordinary latitudes,
  longitudes and heights never were.
- PostgreSQL: whole numbers of 2^53 or more are now printed with the shortest
  digits (`80849552334773800`, not `80849552334773790`).
- Python: the time in the STAMP sentence is computed with whole numbers and
  can no longer print one millisecond low.
- The numbers that showed these are added to the shared conformance pack.
  No format changes; `stampv:2` is as it was.

### Added — ESP32 and other small boards

- Rust: the crate builds without the standard library
  (`default-features = false`); it then needs only an allocator. Every
  answer is the same; the whole conformance pack passes in that build.
- `embedded/`: the library for ESP32 chips (Xtensa and RISC-V) and ARM
  Cortex-M behind the same `gobbo.h`, an ESP-IDF component, an Arduino
  library for ESP32 boards and a program that runs the conformance pack on
  the board. On an emulated ESP32, ESP32-S3 and ESP32-C3 it passes 247 of
  247 checks. No physical board has run it yet; `embedded/README.md` lists
  what was and was not run, and the flash and memory it takes.
- Rust `voxel_center_lla` and `ecef_to_lla`, C `gobbo_voxel_center_lla`: the
  centre of a Gobbo Voxel as latitude, longitude and altitude.

### Added — Gobbo inside the database

- **PostgreSQL and Oracle** (`sql/`): the Gobbo Voxel from latitude,
  longitude and altitude and back, Sphere-in-Voxel, `stamp_id`, the STAMP
  sentence and the STAMP vector as functions you call in SQL.
  `sql/postgresql/gobbo.sql` is plain SQL and PL/pgSQL with no extension, so
  it installs on managed PostgreSQL; `sql/oracle/gobbo.sql` is a Java class
  inside the database behind the PL/SQL package `GOBBO`. Both are held to
  the shared conformance pack by `sql/test/run_conformance.py`, run on
  PostgreSQL 13, 16 and 18 and on Oracle Database Free release 23.

### Added — C# and .NET

- **Gobbo for C# and .NET** (`csharp/`, NuGet package `Gobbo`): the Gobbo
  Voxel from latitude, longitude and altitude and back, `stamp_id`, the STAMP
  sentence, E-STAMP scoring and the STAMP vector (`StampVector.Build`),
  written in C# with no dependencies. One package for .NET 8 and later and
  for .NET Standard 2.0 (.NET Framework 4.6.1 and later, Mono, Unity). It
  passes the whole conformance pack (Datum level), which makes eight
  languages.

## [3.3.0] - 2026-12-19

### Added — find similar STAMPs

- STAMP server for AI: the new tool `find_similar_stamps` returns the public
  STAMPs around a place that are most like a fact you describe, ranked by
  the STAMP vector (`stampvec:1`). `get_stamps` returns each STAMP's vector
  with `include_vector`. Both work the vector out from the STAMP at the time
  of asking; nothing is stored and no model is used.

## [3.2.0] - 2026-12-18

### Added — one identical vector per STAMP

- **The STAMP vector** (`stampvec:1`, `spec/STAMP_VECTOR.md`, standard
  version 1.2): 512 numbers worked out from all the data of a STAMP, with no
  model. The same STAMP data gives the same vector, bit for bit, in Python
  (`stamp.vector`, `stamp_vector`, `build_stamp_vector`), TypeScript
  (`buildStampVector`), Rust (`build_stamp_vector`), C
  (`gobbo_stamp_vector`), Go (`BuildStampVector`), Kotlin
  (`StampVector.build`) and Swift (`StampVector.build`). All seven are held
  to `conformance/stamp-vector-vectors.json`.
- `compare_stamp_vectors` (Python) reads two STAMP vectors: distance between
  the Gobbo Voxel centres, time apart, value difference, and how alike the
  subject, metric, unit and source are.
- A STAMP record may carry the vector as the JSON member `vector`. The
  `make_stamp` tool of the STAMP server returns it with `include_vector`.

## [3.1.1] - 2026-12-18

The first release with the final supplemental terms (version 1.2, Wyoming
law) on every registry, and the first published from GitHub to npm. The
language and converter work listed here was already in the 3.1.0 tag.

### Changed — the supplemental terms are final

- `EULA.md` is version 1.2, effective 18 December 2026, adopted by Gobbo
  Datum Labs, a Wyoming corporation. It names the SDK as it is published
  today, in every language. The permitted names and the STAMP naming rules
  are unchanged.
- The terms are governed by the laws of the State of Wyoming, with the state
  courts of Wyoming and the United States District Court for the District of
  Wyoming as the venue.
- The TypeScript package is published on npm as `@gobbodatumlabs/gobbo`
  (`npm install @gobbodatumlabs/gobbo`). The supplemental terms name it.
- The terms now travel inside the Python wheel, the npm package, the Rust
  crate and the JVM jar, and each language's README names them at the top.

### Added — the datum in every language

- **Rust, C, Go, Kotlin and Swift now work out the Gobbo Voxel from latitude,
  longitude and altitude**, the same exact integer transform as Python and
  TypeScript, at every depth to 60. Each also gives the exact bounds and
  centre of a Gobbo Voxel, the depth that holds a given precision, the GHN
  frame, Gobbo Azimuth and Tilt, and the Gobbo Voxels a straight segment
  passes through.
- All seven languages now pass the whole conformance pack (Datum level) on
  every pull request. C reaches the datum through the Rust library.
- Release workflows for crates.io and Maven Central, and one for the Go and
  Swift version tags.

### Added — more formats into STAMPs

- `gobbo.convert` now also reads **GPX** tracks and waypoints, **KML**
  placemarks and tracks, raw **METAR** reports, any latitude / longitude
  **grid**, weather model and satellite files opened with xarray (**GRIB2**,
  **NetCDF**), **GeoTIFF** rasters and **LAS / LAZ** point clouds.
- A grid or dataset that is valid after it was issued becomes E-STAMPs, so a
  forecast file can be scored against what was later observed.
- The STAMP server for AI assistants takes `gpx`, `kml` and `metar` in
  `convert_to_stamps`.
- New optional group `gobbo[grids]` (xarray, netCDF4, cfgrib).

### Added — the hosted STAMP server for AI

- **`https://gobbo-stamp-mcp.vercel.app/mcp`**: the STAMP server for AI assistants,
  run by Gobbo Datum Labs, free and with no sign-in.
- `gobbo-mcp --http` takes `--host` and `--port` (or `PORT`), and
  `gobbo.mcp_server.create_http_app()` returns the server as an ASGI app in
  which each request stands alone, so it can run as a serverless function.
  It answers POST only: with no session there is no event stream to hold open.
  `requests_per_minute` limits how many requests one address may send.
- `deploy/vercel/` holds the three files the hosted server is deployed from,
  and `tools/check_hosted_server.py` connects to it as an assistant would.
- `GobboClient.get_public_stamps` reads the public STAMP collection.

### Changed

- `get_stamps` now reads the public STAMP collection: live NOAA, NWS and FAA
  weather around a place, each as a STAMP sentence with its source. It looks
  in the block of Gobbo Voxels nearest the place instead of one exact Gobbo
  Voxel, returns the newest STAMP per subject and metric, takes
  `forecast=true` for E-STAMPs and `series=true` for every STAMP in a window,
  and its default depth is 18 (about 3.8 km). Times are read as times.
- `get_stamps` tells any STAMP about a time still to come in the future
  tense, as an E-STAMP, and passes on `live` and `note` when the answer was
  read from the source at the time of asking.
- The public STAMP collection now answers for any place: where it holds
  nothing, it reads NOAA at the time of asking (airport weather reports
  within 50 NM worldwide, the hourly NWS forecast in the United States).
  `tools/check_hosted_server.py` reads such a place too.

## [3.1.0]

### Added — the finished sentence

- **Value error, unit and source in the sentence.** `create_stamp` takes
  `point_error` (one-sigma, ±) beside `point_unit`, and the sentence now
  reads `… ground_speed of 452 kt ±3, per adsb.lol.` `StampFact` carries
  `point_unit`, `point_error`, `source` and `issued_at`. A sentence with no
  error and no source is unchanged. None of this changes any `stamp_id`.
- **E-STAMP is the future tense of the same sentence.**
  `gobbo.create_estamp(valid_at=…, issued_at=…)` mints a forecast in the
  same shape as the STAMP it predicts (`fact_kind` `estimate`):
  `… ground_speed will be 450 kt ±5, per gdl.forecast, issued …`.
- **Scoring.** `gobbo.score_estamp(estamp, observed)` returns the error,
  lead time, combined ±, z and whether the forecast's ± held, with a
  one-sentence result. It refuses pairs that are not the same place, time,
  subject, metric and unit.
- **TypeScript SDK in this repository (`ts/`, npm package `@gobbodatumlabs/gobbo`).** The
  same datum, `stamp_id`, sentence, E-STAMP and scoring as Python, held to
  the same `conformance/` pack in CI. A publish workflow for npm is included.
- CLI: `gobbo stamp-sentence` takes `--point-unit`, `--point-error`,
  `--source`, `--issued-at`.
- Spec: `spec/STAMP.md` §2, §4, §5. Conformance:
  `stamp-sentence-vectors.json`, `estamp-score-vectors.json`.

### Added — for AI

- **STAMP server for AI assistants** (`pip install "gobbo[mcp]"`, command
  `gobbo-mcp`): a Model Context Protocol server with seven read-only tools
  (`locate`, `voxel_info`, `make_stamp`, `score_forecast`, `vector_between`,
  `convert_to_stamps`, `get_stamps`).
- **Converters** (`gobbo.convert`): GeoJSON points, CSV rows and ADS-B
  `aircraft.json` into STAMPs, one per value.
- **The two vectors of a STAMP** (`gobbo.meaning`): the geometric vector
  between Gobbo Voxel centres and the meaning vector from the sentence, with
  the embedding function supplied by the caller.
- **Give-to-get** (`gobbo.contribute`): `coarsen_stamp` shares a STAMP at a
  coarse Gobbo Voxel without the original coordinates; `prepare_contribution`
  puts the contributor's name on every STAMP.
- Guide: `docs/AI_NATIVE.md`.

### Added — more languages

- **Rust, C, Go, Kotlin and Swift.** Each mints the same `stamp_id`, writes
  the same STAMP sentence (and E-STAMP future tense) and scores an E-STAMP the
  same way as Python and TypeScript, and each runs the shared `conformance/`
  pack on every pull request. C is a header (`c/gobbo.h`) over the Rust
  library and covers `stamp_id` and the sentence. These five take the Gobbo
  Voxel address as input; computing it from latitude and longitude is in
  Python and TypeScript today.
- The standard now has its own version (`spec/README.md`, 1.0) and change
  list, and the conformance pack names two levels: STAMP and Datum.

### Changed

- `create_stamp(...).sentence` now ends with `, per {source}`.
- `build_gobbo_sentence` formats a numeric Point with the frozen number
  rule (same digits as before for ordinary values).

### Removed

- The `nav` package, the `map-scene` CLI command and the `nav` extra, with the
  two bundled object-detection model files they loaded. Their licence was not
  compatible with Apache-2.0.
- The demo video and its script, the unused `us_cities` data and
  `gobbo_frames` images, the old PRD, `gobbo/core/tests.py` and
  `gobbo/core/requirements.txt` (use the `geospatial` extra instead).

### Added

- **The written standard** in `spec/`: `STAMP.md`, `STAMP_CANONICAL_V2.md`
  and `GOBBO_DATUM_V2_EXACT_TRANSFORM.md`.
- **The shared conformance pack** in `conformance/`: golden voxel vectors,
  `stampv:2` vectors and segment-traversal vectors. The tests that read them
  now run in every checkout instead of skipping.
- `gobbo.http_client.DEFAULT_BASE_URL` (`https://gobbodatumlabs.com`);
  `GobboClient()` needs no URL for the Gobbo STAMP API.
- CI runs the test suite on every pull request.

### Changed

- Wording: every Gobbo Voxel is called a Gobbo Voxel, and the depth rule is
  **Sphere-in-Voxel**. In the golden vectors the key is `sphereInVoxel`.
- Conformance STAMP sources are neutral producer labels; their `stamp_id`s
  were regenerated from the reference implementation.
- Line endings are LF everywhere.

## [3.0.1]

### Changed (breaking) — centre doctrine

- **A Gobbo Voxel has one reference point, its centre:** the seam point
  inside the voxel where all eight children meet, computed exactly as an
  integer lattice point (the lowest lattice point of child octant 7).
- `gobbo_distance`, `gobbo_voxel_to_ned` and `gobbo_voxels_to_ned` run
  **centre → centre**, differenced in exact integer picometres; the NED
  segment frame is the GHN basis at the reference voxel's centre (the same
  basis as `gobbo_ned_basis`). There is no change to voxel addresses,
  `stamp_id`, Gobbo Azimuth / Gobbo Tilt, or golden vectors.
- New: **`gobbo_center_ecef_m(path_int, depth)`** and the CLI command
  **`gobbo center PATH DEPTH`**.
- `stamp_interactions.compute_interaction_metrics` takes each voxel's
  centre (`gobbo_center_ecef_m`) as its endpoints.
- Tests: `tests/test_center_doctrine.py` proves the centre is a corner of
  every one of the eight children on every axis; vector tests in
  `tests/test_roundtrip_and_ned_conformance.py`.

## [2.0.1]

### Fixed (polish, no math changes)

- **Quieter, friendlier import:** the library no longer calls
  `logging.basicConfig()` (libraries must not configure the root logger), and
  the bare-install message about optional geospatial extras is now an
  INFO-level note explaining that core exact math is fully functional and how
  to add extras (`pip install "gobbo[geospatial]"`). Default installs are
  silent.
- **PyPI metadata:** "Gobbo Datum Labs" now leads the Author field
  ("Gobbo Datum Labs, Adam Gobbo (inventor)"); the maintainer entry carries
  the support contact.
- **Standalone test runs:** CLI tests invoke `sys.executable` (work in any
  venv), and the two monorepo-only parity tests (TS HTTP-surface manifest,
  TS segment-traverse golden) now skip cleanly when those private fixtures
  are absent instead of failing.

## [2.0.0]

### Changed (package renamed to `gobbo`)

- **Distribution and import renamed:** the package is now installed with
  `pip install gobbo` and imported as `import gobbo` (previously
  `gobbo-datum-sdk` / `gobbo_datum`). This is the one and only public name.
- **Training course bundled in the wheel:** `gobbo/docs/training/` (lessons
  0–8), `gobbo/docs/formal/PRIMER.md`, and runnable `gobbo/examples/` ship
  inside the package for offline learning.
- **Frozen canonical sentence:** `gobbo.core.stamp_sentence` now renders the
  frozen worldwide template
  `At {voxel}@{depth} at {timeIso}, {assignment}'s {metric} of {value}.`
  (parity with `lib/stamp-sentence.ts`), replacing the older
  `At pathOct … depth …` phrasing.

### Added (public API)

- `gobbo.create_stamp()` — one-call mint: LLA → voxel (fixed depth or
  Sphere-in-Voxel via `precision_m`) → `stampv:2` `stamp_id` → frozen
  sentence; returns the immutable `GobboStampRecord`.
- Top-level re-exports for the datum core (`gobbo_from_lla`,
  `gobbo_to_ecef`, `gobbo_to_lla`, `gobbo_ghn_basis`, `gobbo_voxel_to_ned`,
  `path_int_to_path_oct`, `gobbo_depth_for_precision_lla`, pm-exact helpers)
  and STAMP identity (`CanonicalStampInputV2`, `compute_stamp_id_v2`,
  `js_number_string`, `build_stamp_sentence`, `STAMP_SENTENCE_TEMPLATE`).

### Changed (identity epoch v2 — exact fixed-point transform, picometer core)

- **New exact core `gobbo.core.gobbo_exact`** (stdlib only): port of the
  frozen v2 algorithms from `docs/spec/GOBBO_DATUM_V2_EXACT_TRANSFORM.md` —
  `round_div`, exact float64 canonicalization (`struct` bit extraction),
  deterministic Taylor sin/cos + integer Newton sqrt, the frozen LLA→ECEF
  operation order at FX = 10^30, the picometer quantum, THE encode formula,
  pm-exact half-open bounds, and the Sphere-in-Voxel containment law.
  Bit-identical to the TypeScript reference (`gobbo-exact.ts`) and the Kotlin
  port (`GobboExact.kt`) — verified by the shared golden-vector fixture.
- **Voxel identity no longer uses pyproj or platform libm.** `gobbo_from_lla`,
  `gobbo_path`, `gobbo_from_ecef` and `gobbo_depth_for_precision` run through
  the exact pm pipeline (v1 rounded to integer millimeters after a float
  transform; parity was emergent, now it holds by construction at full
  depth 60). Points within 0.5 mm of a cell face may map to an adjacent voxel
  vs v1 — this is the coordinated identity-epoch reset.
- **centre doctrine (spec §8.3):** `gobbo_to_ecef_meters` /
  `gobbo_to_ecef` centers are the seam point where all eight children meet (exact
  integer picometers, converted once to float64) — never a float
  `(min+max)/2` average.
- **`gobbo_ecef_to_lla`** (display path) now iterates to the full float64
  fixed point and uses a pole-stable altitude form; the mpmath branch is gone
  so display output is platform-independent. Center → LLA → re-encode now
  round-trips exactly at depths 5–55 (`tests/test_center_doctrine.py`).

### Added (identity epoch v2)

- `gobbo_from_ecef_pm(x_pm, y_pm, z_pm, depth)` — exact identity encode from
  ECEF integer picometers (no float anywhere).
- `gobbo_min_max_pm(path_int, depth)` — pm-exact half-open voxel bounds.
- `gobbo_center_ecef_pm(path_int, depth)` — centre-doctrine center (seam point where all eight children meet).
- `gobbo_depth_for_precision_lla(lat, lon, alt, precision_meters)` — full
  exact Sphere-in-Voxel pipeline from LLA (matches TS `computeGobboHigh`).
- `pairwise_stamp.ecef_offset_to_traverse_tilt_distance` — 2TD triple with the
  TS reference degenerate-input conventions.
- `lla_to_ecef_display_m` — float64 display transform (explicitly non-identity).

### Changed (universality fixes — bit-identical to the TypeScript reference SDK)

- **Exact octree encode** in the legacy API (`gobbo_path`, `gobbo_from_lla`,
  `gobbo_path_oct`, `gobbo_from_lla_path_oct`): integer-millimeter grid-index
  method (round half-up to mm, one floor per axis) instead of float-kilometer
  repeated halving. pathInts now match the TS SDK/Kotlin at every depth
  through 60.
- **Exclusive upper bound** at the root edge and every cell edge (half-open
  `[min, max)` per axis, Law A.19). Previously the upper edge was inclusive.
- **Depth 0 accepted** by the legacy encoders (root voxel); previously the
  minimum depth was 1.
- **Exact decode**: `gobbo_to_ecef` recovers grid indices from the octant bits
  and maps `min bound = index * (root / 2^depth)` in one step (no accumulated
  truncation beyond depth 12).
- **`gobbo_voxel_to_ned` / `gobbo_voxels_to_ned` now use the canonical GHN
  basis** (G-Line = geocentric ECEF radial; N-Line = +Z projected onto the
  H-Plane) instead of a geodetic (ellipsoid-normal) tangent frame. Outputs
  shift by up to ~0.19 deg of frame tilt at mid latitudes.

### Added

- `gobbo_to_ecef_meters(path_int, depth)` — exact decode in meters.
- `gobbo_depth_for_precision(x, y, z, precision_meters)` — Sphere-in-Voxel
  depth selection (Law A.12, 1.15 containment margin), matching TS
  `computeGobboHigh`.

## [1.0.0] — 2026-05-15 (GA)

### Added

- `fact_kind` literals and `DEFAULT_FACT_KIND` aligned with B.12 / `lib/stamp-canonical.ts`.
- Cross-language segment traversal golden tests vs `lib/__tests__/fixtures/segment-traverse-golden.json`.
- `max_voxels` cap on `traverse_voxels_between_ecef`.
- Tag-driven `sdk-v1.0.0` GitHub Release flow with SHA256SUMS and OIDC build provenance attestation.
- Per-package `SECURITY.md`.

### Changed

- HTTP client: session, retries, timeouts, auth headers on stamp push, redacted `__repr__`.
- `__version__` and `pyproject.toml` bumped to `1.0.0`; CITATION.cff aligned with the `sdk-v1.0.0` tag.

## [0.4.0] — 2026-04-27

Maintenance release tracking TypeScript SDK parity and v1 deployment plan items.
