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
| Oracle Database | [`oracle/gobbo.sql`](oracle/gobbo.sql) | A Java class inside the database (Oracle JVM), five SQL types and the PL/SQL package `GOBBO`. | `sqlplus user/password@//host:1521/service @sql/oracle/gobbo.sql` |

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
  same way.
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
| PostgreSQL 13.23, 16.15 and 18.7 | 409 of 409 checks |
| Oracle AI Database 26ai Free, release 23.26.4 (Oracle JVM, Java 11) | 501 of 501 checks (the extra ones are the vector as JSON text and stored in a `VECTOR` column) |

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

Not in the databases, so not claimed: E-STAMP scoring, the GHN frame, Gobbo
Azimuth and Gobbo Tilt, and the walk of a segment through Gobbo Voxels. Use
a language SDK for those. `voxel_center_lla` is a display conversion in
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
