# Gobbo inside the database

> By downloading or using this software you agree to the Gobbo SDK
> [Supplemental EULA](../EULA.md) (names and STAMP format) in addition to the
> [Apache License 2.0](../LICENSE).

The Gobbo 9D Voxel Datum and Gobbo STAMP as functions you call in SQL. A
table of positions becomes a table of Gobbo Voxels with one `UPDATE`; a
STAMP gets its `stamp_id`, its sentence and its STAMP vector where the data
already lives, with the same answers as every other language of the Gobbo
SDK.

| Database | File | How it is built | Install |
|---|---|---|---|
| PostgreSQL 13 and later | [`postgresql/gobbo.sql`](postgresql/gobbo.sql) | Plain SQL and PL/pgSQL. No extension, no C code, no superuser. | `psql "$DATABASE_URL" -f sql/postgresql/gobbo.sql` |
| Oracle Database | [`oracle/gobbo.sql`](oracle/gobbo.sql) | A Java class inside the database (Oracle JVM), fourteen SQL types and the PL/SQL package `GOBBO`. | `sqlplus user/password@//host:1521/service @sql/oracle/gobbo.sql` |

Running a file again replaces the functions in place.

## What you can call

The names are the same in both databases. In PostgreSQL they live in the
schema `gobbo`; in Oracle they are the package `GOBBO` in the schema you
installed into.

| Function | Answer |
|---|---|
| `gobbo.voxel(lat, lon, alt, depth)` | The Gobbo Voxel that holds a position: `path_int`, `path_oct`, depth |
| `gobbo.path_int(lat, lon, alt, depth)`, `gobbo.path_oct(...)` | The same, as one value for a column, an index or a `GROUP BY` |
| `gobbo.voxel_for_precision(lat, lon, alt, precision_m)` | Sphere-in-Voxel: the deepest Gobbo Voxel that contains the position and its uncertainty |
| `gobbo.lla_to_ecef_pm(lat, lon, alt)` | ECEF in whole picometres (the exact transform) |
| `gobbo.voxel_from_ecef_pm(x_pm, y_pm, z_pm, depth)` | The Gobbo Voxel of an exact ECEF point |
| `gobbo.voxel_center_lla(path_int, depth)` | Back again: latitude, longitude and altitude of the centre of a Gobbo Voxel |
| `gobbo.voxel_center_ecef_pm(path_int, depth)` | The exact centre, ECEF picometres |
| `gobbo.voxel_bounds_pm(path_int, depth)` | The exact bounds, Gobbo grid picometres |
| `gobbo.voxel_ancestor(path_int, depth, to_depth)` | The larger Gobbo Voxel around this one; the key for "what else is in here" |
| `gobbo.path_int_to_oct(path_int, depth)`, `gobbo.path_oct_to_int(path_oct)` | Decimal path to octal path and back |
| `gobbo.stamp_id(...)`, `gobbo.stamp_canonical(...)` | The `stamp_id` of a STAMP (`stampv:2`) and the string it is the SHA-256 of |
| `gobbo.stamp_sentence(...)` | The STAMP sentence, and its future tense for an E-STAMP |
| `gobbo.stamp_vector(...)` | The STAMP vector (`stampvec:1`): 512 float64 numbers |
| `gobbo.js_number(x)`, `gobbo.temporal_ms(text)` | The number format and the time rule that `stamp_id` uses |

Latitude and longitude are WGS-84 degrees, altitude is metres above the
ellipsoid, depth is 0 to 60.

**The size line** ([`spec/STAMP_LINE_4.md`](../spec/STAMP_LINE_4.md)). The
Gobbo Voxel is the stated position at the size the stated error calls for:
the same error gives the same size everywhere. Every cell can enter as
letters, and letters are kept and hashed exactly as written, so `007` and
`7` are two different records. No height means "not stated" (the point on
the ellipsoid); no error means "not stated" (the position is read as exact,
depth 60).

| Function | Answer |
|---|---|
| `gobbo.make_record_4(...)` | One record from what a producer states: its Gobbo Voxel, its time cell, its record ID (`stampv:4`), its fact ID (`factv:2`) and its written address. For a table, call it once for every value cell |
| `gobbo.voxel_for_error_4(lat, lon, alt, error_m)`, `gobbo.voxel_for_text(lat_text, lon_text, alt_text, error_text)` | The Gobbo Voxel of a position given as numbers, or as letters |
| `gobbo.time_cell(text)`, `gobbo.time_cell_from_unix(count, unit)`, `gobbo.time_contains(a, b)` | A UTC time cell as written (`2026` is the whole year, `2026-12-19` the whole day); the cell of a Unix count in a stated unit; whether one cell holds another |
| `gobbo.stamp4_id(...)`, `gobbo.stamp4_canonical(...)`, `gobbo.fact2_id(...)`, `gobbo.fact2_canonical(...)` | The record ID and the fact ID of a record, and the strings they are the SHA-256 of |
| `gobbo.stamp4_vector(...)` | The STAMP vector of a record of this line (`stampvec:2`) |
| `gobbo.compare_voxels(path_a, depth_a, path_b, depth_b)` | Two Gobbo Voxels: the same location, one holding the other, or apart; then centre to centre and each edge, in whole picometres |
| `gobbo.decimal_fx(text)`, `gobbo.decimal_float8(text)`, `gobbo.float8_from_fx(fx)`, `gobbo.size_depth(r_pm)` | A decimal text as a whole number at the 10^30 scale; its nearest float64; the depth for an error radius |
| `gobbo.level_row(level)`, `gobbo.level_table()` | The level table ([`spec/LEVELS.md`](../spec/LEVELS.md)): for a level from 0 to 60, the edge of the Gobbo Voxel in whole picometres and the fewest written digits of a latitude or longitude that reach it, in degrees, minutes and seconds, in degrees and decimal minutes and in decimal degrees, with the decimals of a height. In Oracle the level column is `voxel_level` and all rows are `SELECT * FROM TABLE(gobbo.level_table)` |

**Directions by whole numbers** ([`spec/DIRECTIONS.md`](../spec/DIRECTIONS.md)).
The G-Line, the H-Plane and the N-Line of a place, the North, East and Down
a drone uses there, and the turns between them and Gobbo Azimuth and Gobbo
Tilt. A length is whole picometres (`_pm`), an angle whole picodegrees
(`_pdeg`, 10^12 to the degree) and a unit direction three whole numbers in
parts of 10^30. `kind` is `'gobbo'` (Down is the G-Line to the Earth's
centre, North is the N-Line) or `'drone'` (Down is straight down through the
WGS 84 ellipsoid, North is true north); it must be given.

| Function | Answer |
|---|---|
| `gobbo.point_of_voxel(path_int, depth)`, `gobbo.point_of_position(lat, lon, alt)` | A place as a point: the centre of a Gobbo Voxel, or a stated position (no height means the point on the ellipsoid). `x_pm`, `y_pm`, `z_pm` |
| `gobbo.direction_frame(x_pm, y_pm, z_pm, kind)` | North, East and Down at the point, nine whole numbers `north_x` to `down_z` |
| `gobbo.to_ned(x_pm, y_pm, z_pm, dx_pm, dy_pm, dz_pm, kind)`, `gobbo.from_ned(x_pm, y_pm, z_pm, north_pm, east_pm, down_pm, kind)` | A displacement as North, East and Down at the point, and back |
| `gobbo.azimuth_tilt(dx_pm, dy_pm, dz_pm)`, `gobbo.from_azimuth_tilt(azimuth_pdeg, tilt_pdeg, distance_pm)` | Gobbo Azimuth, Gobbo Tilt and distance of a displacement, and back |
| `gobbo.heading_pitch(north_pm, east_pm, down_pm)`, `gobbo.from_heading_pitch(heading_pdeg, pitch_pdeg, distance_pm)` | Heading, pitch and distance of a displacement given as North, East and Down, and back |
| `gobbo.heading_to_gobbo(x_pm, y_pm, z_pm, heading_pdeg, pitch_pdeg, kind)`, `gobbo.gobbo_to_heading(x_pm, y_pm, z_pm, azimuth_pdeg, tilt_pdeg, kind)` | A heading and pitch at the point as Gobbo Azimuth and Gobbo Tilt, and back. With `'drone'` the heading is the true heading |
| `gobbo.ellipsoid_k(x_pm, y_pm, z_pm)` | The whole number K that fixes straight down through the ellipsoid at the point |

An input that the rule refuses raises an error; nothing is put in its place.
An angle outside its range is refused, never wrapped.

The exactitude line of 4.0.0 ([`spec/STAMP_LINE_3.md`](../spec/STAMP_LINE_3.md))
is here too, unchanged: `gobbo.voxel_for_error`, `gobbo.stamp3_id`,
`gobbo.fact_id`, `gobbo.stamp3_vector`, `gobbo.format_address`,
`gobbo.parse_address` and `gobbo.voxel_contains`.

## PostgreSQL

```sql
-- The Gobbo Voxel of every row, at depth 30.
SELECT id, (gobbo.voxel(lat, lon, alt_m, 30)).*  FROM positions;

-- Keep it in the table and index it.
ALTER TABLE positions ADD COLUMN voxel30 text
  GENERATED ALWAYS AS (gobbo.path_oct(lat, lon, alt_m, 30)) STORED;
CREATE INDEX ON positions (voxel30 text_pattern_ops);

-- Everything inside one larger Gobbo Voxel: its octal path is a prefix.
SELECT * FROM positions WHERE voxel30 LIKE '5222222126' || '%';

-- An honest depth from the GPS accuracy of each fix.
SELECT (gobbo.voxel_for_precision(lat, lon, alt_m, accuracy_m)).* FROM fixes;

-- A STAMP: its id, its sentence and its vector.
SELECT gobbo.stamp_id(path_int => 48752105195397304363, depth => 22,
         temporal_ms => 1752444000000, assignment => 'callsign:GDL1',
         metric => 'ground_speed', point => '452', source => 'adsb.lol',
         created_at_ms => 1752444000123),
       gobbo.stamp_sentence(depth => 22, temporal => '1752444000000',
         assignment => 'callsign:GDL1', metric => 'ground_speed', point => '452',
         path_oct => '5222222126004010350053', point_unit => 'kt',
         point_error => 3, source => 'adsb.lol'),
       gobbo.stamp_vector(path_int => 48752105195397304363, depth => 22,
         temporal => '1752444000000', assignment => 'callsign:GDL1',
         metric => 'ground_speed', point => '452',
         created_at_ms => 1752444000123, source => 'adsb.lol');

-- The size line: one record for every value cell of a table of letters.
-- Here the value column is air_temperature; an empty cell makes no record,
-- and an empty error cell is "error not stated".
SELECT o.id, r.stamp_id, r.fact_id, r.address
  FROM observations o,
       LATERAL gobbo.make_record_4(
         time_text => o.time_utc, assignment => o.station,
         metric => 'air_temperature_celsius', point => o.air_temperature,
         source => 'weather table', created_at_ms => 1797653100000,
         fact_kind => 'raw_measurement', lat_text => o.latitude,
         lon_text => o.longitude,
         position_error_text => NULLIF(o.error_m, '')) r
 WHERE o.air_temperature <> '';
```

- `path_int` is `numeric` (it can have 55 digits). `float8`, `numeric` and
  `real` positions all work; a `numeric` latitude reaches the function as the
  same float64 any other language reads from the same digits.
- `stamp_vector` returns `float8[]`, which keeps every bit. The
  [pgvector](https://github.com/pgvector/pgvector) types hold 32-bit numbers,
  so `gobbo.stamp_vector(...)::vector(512)` is right for nearest-neighbour
  search but is no longer the exact vector; keep the `float8[]` beside it
  when you need to prove two STAMPs are the same.
- Needs a UTF8 database (the default on every managed service).
- Speed: about 0.4 ms for one position on an ordinary server core. It is
  whole-number arithmetic on 60-digit numbers, written for exactness, so
  compute a Gobbo Voxel once and store it instead of working it out in every
  query.

**Managed PostgreSQL.** Supabase, Amazon RDS and Aurora, Google Cloud SQL,
Azure Database for PostgreSQL and Neon do not let you load your own C
extension, and this file does not need one: it uses only what every
PostgreSQL 13 already has (`numeric`, `sha256`, `normalize`, PL/pgSQL). Run
it in the SQL editor or with `psql` as the role that owns your tables.

## Oracle

```sql
-- The Gobbo Voxel of every row, at depth 30.
SELECT p.id, gobbo.path_oct(p.lat, p.lon, p.alt_m, 30) AS voxel30 FROM positions p;

-- All three parts at once.
SELECT t.v.path_int, t.v.path_oct, t.v.depth
  FROM (SELECT gobbo.voxel(lat, lon, alt_m, 30) v FROM positions) t;

-- Keep it in the table and index it.
ALTER TABLE positions ADD (voxel30 VARCHAR2(60) GENERATED ALWAYS AS
  (CAST(gobbo.path_oct(lat, lon, alt_m, 30) AS VARCHAR2(60))) VIRTUAL);
CREATE INDEX positions_voxel30 ON positions (voxel30);

-- A STAMP: its id and its sentence.
SELECT gobbo.stamp_id(path_int => '48752105195397304363', depth => 22,
         temporal_ms => 1752444000000, assignment => 'callsign:GDL1',
         metric => 'ground_speed', point => '452', source => 'adsb.lol',
         created_at_ms => 1752444000123) AS stamp_id,
       gobbo.stamp_sentence(depth => 22, temporal => '1752444000000',
         assignment => 'callsign:GDL1', metric => 'ground_speed', point => '452',
         path_oct => '5222222126004010350053', point_unit => 'kt',
         point_error => 3, source => 'adsb.lol') AS sentence
  FROM dual;

-- The STAMP vector in Oracle's own VECTOR type (23ai and later).
INSERT INTO stamps (stamp_vector) VALUES (TO_VECTOR(
  gobbo.stamp_vector_json(path_int => '48752105195397304363', depth => 22,
    temporal => '1752444000000', assignment => 'callsign:GDL1',
    metric => 'ground_speed', point => '452', created_at_ms => 1752444000123,
    source => 'adsb.lol'), 512, FLOAT64));

-- The size line: one record for every value cell of a table of letters.
SELECT t.id, t.r.stamp_id, t.r.fact_id, t.r.address
  FROM (SELECT o.id, gobbo.make_record_4(
                 time_text => o.time_utc, assignment => o.station,
                 metric => 'air_temperature_celsius', point => o.air_temperature,
                 source => 'weather table', created_at_ms => 1797653100000,
                 fact_kind => 'raw_measurement', lat_text => o.latitude,
                 lon_text => o.longitude, position_error_text => o.error_m) r
          FROM observations o
         WHERE o.air_temperature IS NOT NULL) t;
```

- `path_int` is `VARCHAR2` in Oracle: a Gobbo Voxel path can have 55 digits
  and an Oracle `NUMBER` holds 38 to 40 exactly. `path_oct` is the natural
  key to store and index.
- Positions are `BINARY_DOUBLE`; a `NUMBER` column is converted for you and
  reaches the function as the same float64 any other language reads from the
  same digits.
- `stamp_vector` returns the type `GOBBO_VECTOR_T` (`VARRAY(512) OF
  BINARY_DOUBLE`); `stamp_vector_json` returns the same numbers as text for
  `TO_VECTOR(..., 512, FLOAT64)`, which keeps every bit.
- Oracle treats an empty string as NULL, so an empty text part of a STAMP
  and a missing one are the same here. The standard already hashes them the
  same way. In the size line this also means an empty height or error text
  is "not stated" in Oracle (rule 4 of the table rule, applied by the
  database itself); the three pack cases that expect an empty height or
  error text to be refused cannot be put to Oracle and are counted apart.
- Directions add the types `GOBBO_FRAME_T`, `GOBBO_NED_PM_T`,
  `GOBBO_AZIMUTH_TILT_T` and `GOBBO_HEADING_PITCH_T`; a point or a
  displacement along the Earth's axes is `GOBBO_XYZ_PM_T`. Their numbers are
  `NUMBER`, which holds every one of them exactly. `distance_pm` is NULL in
  the answers of `heading_to_gobbo` and `gobbo_to_heading`.
- The size line adds the types `GOBBO_TIME_CELL_T`, `GOBBO_COMPARISON_T` and
  `GOBBO_RECORD_T`. A decimal text at the 10^30 scale (`decimal_fx`) is
  `VARCHAR2`, for the same reason as `path_int`.
- The schema needs `CREATE PROCEDURE` and `CREATE TYPE`. The database needs
  Oracle JVM. The Java source is written for Java 8.
- Speed: about 2.4 ms for one position in Oracle Database Free. Compute a
  Gobbo Voxel once and store it.

**Where Oracle JVM is available.** It is part of Oracle Database Free and
of an ordinary Enterprise or Standard install. On Amazon RDS for Oracle it
is the `JVM` option of the option group. On Oracle Autonomous Database it
is a feature you turn on ([Oracle's guide](https://docs.oracle.com/en-us/iaas/autonomous-database-serverless/doc/autonomous-oracle-java.html)).
Of these, only Oracle Database Free has been run; see below. Some trimmed
container images of Oracle Database Free leave Java out, and the install
then stops with `ORA-29538: Java not installed`.

## What has been proven, and on what

`sql/test/run_conformance.py` installs nothing and trusts nothing: it calls
the functions in a running database and compares every answer with the
shared [conformance pack](../conformance), the same files the eight
language SDKs are held to. Whole numbers are compared as whole numbers,
text byte for byte, and the numbers of a STAMP vector as float64 bit
patterns.

```sh
pip install "psycopg[binary]" oracledb
python sql/test/run_conformance.py postgresql "postgresql://user:pw@host:5432/db"
python sql/test/run_conformance.py oracle "user/pw@host:1521/FREEPDB1"
```

| Run on | Result |
|---|---|
| PostgreSQL 13.23 and 18.7 | 11,154 of 11,154 checks |
| Oracle AI Database 26ai Free, release 23.26.4 (Oracle JVM, Java 11) | 11,243 of 11,243 checks (the extra ones are the vector as JSON text and stored in a `VECTOR` column; three refusals of an empty height or error text cannot be put to Oracle) |

The checks, from the pack:

- **Gobbo Voxel address** (`gobbo-golden-vectors.json`): ECEF picometres;
  every intermediate of the transform at scale 10^30 for the traced points;
  paths at depths 22, 30, 40, 50 and 60 from latitude and longitude and from
  ECEF; exact bounds and centres; Sphere-in-Voxel depths; and the centre
  read back as latitude and longitude and encoded again.
- **`stamp_id`** (`stamp-canonical-v2-vectors.json`): canonical strings and
  ids, the NFC/NFD pair, the inputs that must be refused, the number rule.
- **STAMP sentence** (`stamp-sentence-vectors.json`): every case, both
  tenses, and the inputs that must be refused.
- **STAMP vector** (`stamp-vector-vectors.json`): all 512 numbers of every
  case, the NFC/NFD pair, and the records that must be refused.
- **The exactitude line** (`stamp-line-3-vectors.json`): containment,
  time, record ID and fact ID with the vector of each record, written
  addresses, and every refusal.
- **The size line** (`stamp-line-4-vectors.json`): decimal texts, error
  sizes, Gobbo Voxels from numbers and from letters, time cells, Unix
  counts, time containment, record ID and fact ID with the vector of each
  record, records made from stated input, comparisons, tables (every value
  cell through `make_record_4`), and every refusal.
- **The level table** (`level-table-vectors.json`): all 61 rows and the
  levels that must be refused.
- **Directions by whole numbers** (`direction-vectors.json`): all 3,740
  cases, the refusals included.

Not in the databases, so not claimed: E-STAMP scoring, the float64 GHN
frame and the float64 Gobbo Azimuth and Gobbo Tilt (the whole-number ones
above are here), and the walk of a segment through Gobbo Voxels. Use a
language SDK for those. `voxel_center_lla` is a display conversion in
float64; it agrees with the language SDKs to the last digit or the one
before it (well under a nanometre) and always encodes back to the same
Gobbo Voxel.

Not run, so not claimed: Supabase, Amazon RDS, Aurora, Cloud SQL, Azure,
Neon, Oracle Autonomous Database, Amazon RDS for Oracle, Oracle 19c and
21c. The PostgreSQL file uses nothing those PostgreSQL services restrict.
The Oracle file is written for the Java 8 of Oracle 19c but has only been
run on the Java 11 of release 23.

## Other databases

Nothing is built for these. What each would take:

- **SQL Server.** T-SQL numbers stop at 38 digits and the transform needs
  about 67, so plain T-SQL cannot do the Gobbo Voxel address without
  hand-written long arithmetic. The practical route is a SQL CLR assembly
  made from the [C# package](../csharp), which works on your own SQL Server
  and on Azure SQL Managed Instance. Azure SQL Database does not load CLR
  assemblies, and Amazon RDS is
  [retiring them](https://aws.amazon.com/blogs/database/addressing-clr-assembly-deprecation-in-amazon-rds-for-sql-server/);
  there, compute in the application. `stamp_id` alone could be plain T-SQL
  (`HASHBYTES('SHA2_256', ...)`) once the text is NFC.
- **MySQL and MariaDB.** `DECIMAL` stops at 65 digits, just short of what
  the transform needs, and stored functions have no larger number. MySQL
  Enterprise and HeatWave can run
  [JavaScript stored programs](https://blogs.oracle.com/mysql/post/introducing-javascript-support-in-mysql),
  which could carry the TypeScript package; the free Community edition and
  most managed MySQL cannot. A plain-SQL port would have to split every
  number in two.
- **SQLite, DuckDB and others that load C.** The [C interface](../c) over
  the Rust library is the starting point for a loadable extension.
