# Known limitations — `gobbo` (Python)

- **Value units and error are not hashed.** `stampv:2` hashes the Point but
  not its unit or ± error. Two STAMPs that differ only in unit or error share
  a `stamp_id`, so producers should put the unit in the Metric name when
  identity must depend on it (for example `ground_speed_kt`). See
  `spec/STAMP_CANONICAL_V2.md` §10.
- **Grid indices in segment traversal** use float `n = 2**depth`, like the
  TypeScript client. Above the float-integer range of indices, cap the walk
  with `max_voxels`.
- **Optional stack.** UTM/MGRS converters and the LAS, GeoJSON and SRTM parsers
  need the `geospatial` extra. PPP refinement (`gobbo.core.gnss`) needs
  `pyrtklib`, which is not on PyPI.
- **Display transforms are float64.** `gobbo_to_lla` and the metre helpers are
  for display; voxel identity always goes through the exact integer core.

## Databases (`sql/`)

- PostgreSQL and Oracle cover the Gobbo Voxel address, `stamp_id`, the
  sentence and the STAMP vector. E-STAMP scoring, the GHN frame and the
  segment walk are not in the database.
- Run on PostgreSQL 13, 16 and 18 and on Oracle Database Free release 23
  only. Managed services and Oracle 19c have not been run.
- Oracle needs Oracle JVM; some trimmed container images of Oracle Database
  Free leave it out (`ORA-29538: Java not installed`).
- One position takes about 0.4 ms in PostgreSQL and about 2.4 ms in Oracle.
  Store the Gobbo Voxel instead of computing it in every query.
- SQL Server and MySQL are not built; `sql/README.md` says what each would
  take.

## STAMP server for AI assistants

- `gobbo-mcp` runs on your own machine or host. A public hosted endpoint is
  not provided by this package.
- `get_stamps` reads from a Gobbo STAMP API over the network. The other six
  tools work offline.
- C covers the Gobbo Voxel address, `stamp_id` and the sentence through the
  Rust library. The full conformance pack runs in the Rust tests over the
  same code; the C check covers one point of it.
- ESP32 and other small boards (`embedded/`): proven on emulated ESP32,
  ESP32-S3 and ESP32-C3, not yet on a physical board. 8-bit boards are not
  supported.
