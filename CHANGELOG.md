# Changelog

All notable changes to the `gobbo` Python package are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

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
  Sphere-in-Cube via `precision_m`) → `stampv:2` `stamp_id` → frozen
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
  pm-exact half-open bounds, and the sphere-in-cube containment law.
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
  exact sphere-in-cube pipeline from LLA (matches TS `computeGobboHigh`).
- `pairwise_stamp.ecef_offset_to_traverse_tilt_distance` — 2TD triple with the
  TS reference degenerate-input conventions.
- `lla_to_ecef_display_m` — float64 display transform (explicitly non-identity).

### Changed (universality fixes — bit-identical to the TypeScript reference SDK)

- **Exact octree encode** in the legacy API (`gobbo_path`, `gobbo_from_lla`,
  `gobbo_path_oct`, `gobbo_from_lla_path_oct`): integer-millimeter grid-index
  method (round half-up to mm, one floor per axis) instead of float-kilometer
  repeated halving. pathInts now match the TS SDK/Kotlin at every depth
  through 60.
- **Exclusive upper bound** at the cube edge and every cell edge (half-open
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
- `gobbo_depth_for_precision(x, y, z, precision_meters)` — Sphere-in-Cube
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
