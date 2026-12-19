-- SPDX-License-Identifier: Apache-2.0
-- Copyright Gobbo Datum Labs.
--
-- Gobbo 9D Voxel Datum and Gobbo STAMP for PostgreSQL.
--
-- Inventor: Adam Gobbo. Owner: Gobbo Datum Labs. Use of the names is governed
-- by EULA.md and TRADEMARKS.md at the root of the Gobbo SDK.
--
-- One file of plain SQL and PL/pgSQL. No extension, no C code and no
-- superuser: run it once as any role that may create a schema, on your own
-- server or on a managed one (Supabase, Amazon RDS and Aurora, Google Cloud
-- SQL, Azure, Neon).
--
--     psql "$DATABASE_URL" -f gobbo.sql
--
-- Needs PostgreSQL 13 or later and a UTF8 database. Running it again
-- replaces the functions in place.
--
-- Everything that decides a Gobbo Voxel address is exact integer arithmetic
-- on `numeric`, following spec/GOBBO_DATUM_V2_EXACT_TRANSFORM.md step by step,
-- so the answers are the same as in every other language of the Gobbo SDK.
-- sql/postgresql/test/run_conformance.py proves that against the shared
-- conformance pack.

CREATE SCHEMA IF NOT EXISTS gobbo;

COMMENT ON SCHEMA gobbo IS
  'Gobbo 9D Voxel Datum and Gobbo STAMP (Gobbo Datum Labs; inventor Adam Gobbo).';

-- ---------------------------------------------------------------------------
-- Version
-- ---------------------------------------------------------------------------

CREATE OR REPLACE FUNCTION gobbo.version() RETURNS text
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS
$$ SELECT '4.1.0'::text $$;

-- ---------------------------------------------------------------------------
-- Integer helpers (transform spec section 3). All arguments are whole numbers.
-- ---------------------------------------------------------------------------

-- Quotient rounded toward negative infinity, d > 0.
CREATE OR REPLACE FUNCTION gobbo._floor_div(n numeric, d numeric) RETURNS numeric
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS
$$ SELECT div(n, d) - CASE WHEN n < 0 AND div(n, d) * d <> n THEN 1 ELSE 0 END $$;

-- THE frozen rounding rule: round half up, valid for negative n.
CREATE OR REPLACE FUNCTION gobbo._round_div(n numeric, d numeric) RETURNS numeric
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS
$$ SELECT gobbo._floor_div(2 * n + d, 2 * d) $$;

CREATE OR REPLACE FUNCTION gobbo._ceil_div(n numeric, d numeric) RETURNS numeric
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS
$$ SELECT gobbo._floor_div(n + d - 1, d) $$;

-- Fixed-point multiply at scale 10^30.
CREATE OR REPLACE FUNCTION gobbo._mul_fx(a numeric, b numeric) RETURNS numeric
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS
$$ SELECT gobbo._round_div(a * b, 1000000000000000000000000000000::numeric) $$;

-- 2^n as an exact whole number (numeric power is not exact for large results).
CREATE OR REPLACE FUNCTION gobbo._pow2(n integer) RETURNS numeric
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
DECLARE
  r numeric := 1;
  left_bits integer := n;
BEGIN
  IF n < 0 THEN
    RAISE EXCEPTION 'gobbo: negative power of two';
  END IF;
  WHILE left_bits >= 30 LOOP
    r := r * 1073741824;
    left_bits := left_bits - 30;
  END LOOP;
  RETURN r * (1::bigint << left_bits);
END $$;

-- floor(sqrt(n)), n >= 0, by Newton iteration (transform spec 6.1).
CREATE OR REPLACE FUNCTION gobbo._isqrt(n numeric) RETURNS numeric
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
DECLARE
  x numeric;
  nxt numeric;
BEGIN
  IF n < 0 THEN
    RAISE EXCEPTION 'gobbo: square root of a negative number';
  END IF;
  IF n < 2 THEN
    RETURN n;
  END IF;
  -- Any start at or above the root gives the same floor.
  x := ('1' || repeat('0', (length(trunc(n)::text) + 1) / 2))::numeric;
  LOOP
    nxt := div(x + div(n, x), 2);
    IF nxt >= x THEN
      RETURN x;
    END IF;
    x := nxt;
  END LOOP;
END $$;

-- ---------------------------------------------------------------------------
-- Input: float8 to fixed point (transform spec section 5.1)
-- ---------------------------------------------------------------------------

-- A float8 as the exact whole number value * 10^30 (one frozen rounding).
CREATE OR REPLACE FUNCTION gobbo._float8_to_fx(v double precision) RETURNS numeric
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
DECLARE
  b bytea := float8send(v);
  fx CONSTANT numeric := 1000000000000000000000000000000;
  negative boolean := get_byte(b, 0) >= 128;
  raw_exp integer := ((get_byte(b, 0) & 127) << 4) | (get_byte(b, 1) >> 4);
  frac bigint := ((get_byte(b, 1) & 15)::bigint << 48)
               | (get_byte(b, 2)::bigint << 40) | (get_byte(b, 3)::bigint << 32)
               | (get_byte(b, 4)::bigint << 24) | (get_byte(b, 5)::bigint << 16)
               | (get_byte(b, 6)::bigint << 8)  |  get_byte(b, 7)::bigint;
  m numeric;
  e integer;
  mag numeric;
BEGIN
  IF raw_exp = 2047 THEN
    RAISE EXCEPTION 'gobbo: a coordinate must be a finite number';
  END IF;
  IF raw_exp = 0 THEN
    IF frac = 0 THEN
      RETURN 0;
    END IF;
    m := frac;
    e := -1074;
  ELSE
    m := frac | (1::bigint << 52);
    e := raw_exp - 1075;
  END IF;
  IF e >= 0 THEN
    mag := m * fx * gobbo._pow2(e);
  ELSE
    mag := gobbo._round_div(m * fx, gobbo._pow2(-e));
  END IF;
  RETURN CASE WHEN negative THEN -mag ELSE mag END;
END $$;

-- ---------------------------------------------------------------------------
-- Deterministic sine and cosine (transform spec section 6)
-- ---------------------------------------------------------------------------

-- which = 's' for sine, 'c' for cosine; rad at scale 10^30.
CREATE OR REPLACE FUNCTION gobbo._trig_fx(rad numeric, which "char") RETURNS numeric
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
DECLARE
  fx CONSTANT numeric := 1000000000000000000000000000000;
  half_pi CONSTANT numeric := 1570796326794896619231321691640;
  k numeric := gobbo._round_div(rad, half_pi);
  r numeric := rad - k * half_pi;
  q integer := (((k % 4) + 4) % 4)::integer;
  use_sine boolean;
  negate boolean;
  x2 numeric := gobbo._mul_fx(r, r);
  t numeric;
  total numeric;
  i integer := 1;
BEGIN
  IF which = 's' THEN
    use_sine := q IN (0, 2);
    negate := q IN (2, 3);
  ELSE
    use_sine := q IN (1, 3);
    negate := q IN (1, 2);
  END IF;
  IF use_sine THEN
    -- Sine adds the term, then tests it.
    t := r;
    total := r;
    LOOP
      t := gobbo._mul_fx(t, x2);
      t := -gobbo._round_div(t, (2 * i) * (2 * i + 1));
      total := total + t;
      EXIT WHEN t = 0;
      i := i + 1;
    END LOOP;
  ELSE
    -- Cosine tests the term, then adds it.
    t := fx;
    total := fx;
    LOOP
      t := gobbo._mul_fx(t, x2);
      t := -gobbo._round_div(t, (2 * i - 1) * (2 * i));
      EXIT WHEN t = 0;
      total := total + t;
      i := i + 1;
    END LOOP;
  END IF;
  RETURN CASE WHEN negate THEN -total ELSE total END;
END $$;

-- ---------------------------------------------------------------------------
-- Latitude, longitude, altitude to ECEF (transform spec section 7)
-- ---------------------------------------------------------------------------

-- Every intermediate of the frozen operation order, at scale 10^30.
CREATE OR REPLACE FUNCTION gobbo._lla_fx_trace(
  lat_in numeric, lon_in numeric, alt_fx numeric,
  OUT lat_fx numeric, OUT lon_fx numeric,
  OUT phi_fx numeric, OUT lambda_fx numeric,
  OUT sin_phi_fx numeric, OUT cos_phi_fx numeric,
  OUT sin_lambda_fx numeric, OUT cos_lambda_fx numeric,
  OUT w_fx numeric, OUT n_fx numeric, OUT n_reduced_fx numeric,
  OUT x_fx numeric, OUT y_fx numeric, OUT z_fx numeric)
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
DECLARE
  fx CONSTANT numeric := 1000000000000000000000000000000;
  pi_fx CONSTANT numeric := 3141592653589793238462643383280;
  a_fx CONSTANT numeric := 6378137 * fx;
  b_fx CONSTANT numeric := 6356752314245 * 1000000000000000000000000::numeric;
  e2_fx CONSTANT numeric := fx - gobbo._round_div(b_fx * b_fx, gobbo._round_div(a_fx * a_fx, fx));
  full_turn CONSTANT numeric := 360 * fx;
  nh numeric;
BEGIN
  lat_fx := greatest(-90 * fx, least(90 * fx, lat_in));
  lon_fx := lon_in + 180 * fx;
  lon_fx := lon_fx - gobbo._floor_div(lon_fx, full_turn) * full_turn - 180 * fx;
  phi_fx := gobbo._round_div(lat_fx * pi_fx, 180 * fx);
  lambda_fx := gobbo._round_div(lon_fx * pi_fx, 180 * fx);
  sin_phi_fx := gobbo._trig_fx(phi_fx, 's');
  cos_phi_fx := gobbo._trig_fx(phi_fx, 'c');
  sin_lambda_fx := gobbo._trig_fx(lambda_fx, 's');
  cos_lambda_fx := gobbo._trig_fx(lambda_fx, 'c');
  w_fx := gobbo._isqrt((fx - gobbo._mul_fx(e2_fx, gobbo._mul_fx(sin_phi_fx, sin_phi_fx))) * fx);
  n_fx := gobbo._round_div(a_fx * fx, w_fx);
  nh := n_fx + alt_fx;
  x_fx := gobbo._mul_fx(gobbo._mul_fx(nh, cos_phi_fx), cos_lambda_fx);
  y_fx := gobbo._mul_fx(gobbo._mul_fx(nh, cos_phi_fx), sin_lambda_fx);
  n_reduced_fx := gobbo._mul_fx(n_fx, fx - e2_fx);
  z_fx := gobbo._mul_fx(n_reduced_fx + alt_fx, sin_phi_fx);
END $$;

-- WGS-84 latitude and longitude (degrees) and altitude (metres above the
-- ellipsoid) to ECEF in whole picometres. This is the identity transform.
CREATE OR REPLACE FUNCTION gobbo.lla_to_ecef_pm(
  lat double precision, lon double precision, alt double precision DEFAULT 0,
  OUT x_pm numeric, OUT y_pm numeric, OUT z_pm numeric)
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
DECLARE
  per_pm CONSTANT numeric := 1000000000000000000;
  t record;
BEGIN
  SELECT * INTO t FROM gobbo._lla_fx_trace(
    gobbo._float8_to_fx(lat), gobbo._float8_to_fx(lon), gobbo._float8_to_fx(alt));
  x_pm := gobbo._round_div(t.x_fx, per_pm);
  y_pm := gobbo._round_div(t.y_fx, per_pm);
  z_pm := gobbo._round_div(t.z_fx, per_pm);
END $$;

-- A float8 ECEF coordinate in metres to whole picometres (exact).
CREATE OR REPLACE FUNCTION gobbo.ecef_m_to_pm(v double precision) RETURNS numeric
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS
$$ SELECT gobbo._round_div(gobbo._float8_to_fx(v), 1000000000000000000::numeric) $$;

-- ---------------------------------------------------------------------------
-- The Gobbo Voxel grid (transform spec section 8)
-- ---------------------------------------------------------------------------

CREATE OR REPLACE FUNCTION gobbo._check_depth(depth integer) RETURNS integer
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
BEGIN
  IF depth < 0 OR depth > 60 THEN
    RAISE EXCEPTION 'gobbo: depth must be between 0 and 60, got %', depth;
  END IF;
  RETURN depth;
END $$;

-- ECEF picometres to Gobbo grid picometres on one axis; refuses a point
-- outside the root Gobbo Voxel.
CREATE OR REPLACE FUNCTION gobbo._g_pm(ecef_pm numeric) RETURNS numeric
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
DECLARE
  g numeric := ecef_pm + 500000000000000000000::numeric;
BEGIN
  IF ecef_pm <> trunc(ecef_pm) THEN
    RAISE EXCEPTION 'gobbo: picometres must be a whole number';
  END IF;
  IF g < 0 OR g >= 1000000000000000000000::numeric THEN
    RAISE EXCEPTION 'gobbo: point outside the root Gobbo Voxel';
  END IF;
  RETURN g;
END $$;

-- THE encode formula: the cell index of a grid coordinate at a depth.
CREATE OR REPLACE FUNCTION gobbo._axis_index(g_pm numeric, depth integer) RETURNS bigint
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS
$$ SELECT greatest(0, least((1::bigint << depth) - 1,
     gobbo._floor_div(g_pm * (1::bigint << depth), 1000000000000000000000::numeric)))::bigint $$;

-- Lower bound (inclusive) of cell `idx` at a depth, in grid picometres.
CREATE OR REPLACE FUNCTION gobbo._min_pm(idx bigint, depth integer) RETURNS numeric
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS
$$ SELECT gobbo._ceil_div(idx::numeric * 1000000000000000000000::numeric, gobbo._pow2(depth)) $$;

-- Three cell indices to the decimal path: one octal digit per level,
-- digit = x bit * 4 + y bit * 2 + z bit.
CREATE OR REPLACE FUNCTION gobbo._path_from_cell(ix bigint, iy bigint, iz bigint, depth integer)
RETURNS numeric
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
DECLARE
  p numeric := 0;
  s integer;
BEGIN
  FOR level IN 0 .. depth - 1 LOOP
    s := depth - 1 - level;
    p := p * 8 + ((((ix >> s) & 1) << 2) | (((iy >> s) & 1) << 1) | ((iz >> s) & 1));
  END LOOP;
  RETURN p;
END $$;

CREATE OR REPLACE FUNCTION gobbo._check_path(path_int numeric, depth integer) RETURNS numeric
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
BEGIN
  PERFORM gobbo._check_depth(depth);
  IF path_int <> trunc(path_int) OR path_int < 0 OR path_int >= gobbo._pow2(3 * depth) THEN
    RAISE EXCEPTION 'gobbo: path_int % is not a Gobbo Voxel at depth %', path_int, depth;
  END IF;
  RETURN trunc(path_int);
END $$;

-- The decimal path back to its three cell indices.
CREATE OR REPLACE FUNCTION gobbo._cell_from_path(
  path_int numeric, depth integer, OUT ix bigint, OUT iy bigint, OUT iz bigint)
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
DECLARE
  p numeric := trunc(path_int);
  digit integer;
BEGIN
  ix := 0; iy := 0; iz := 0;
  FOR level IN 0 .. depth - 1 LOOP
    digit := (p % 8)::integer;
    p := div(p, 8);
    ix := ix | (((digit >> 2) & 1)::bigint << level);
    iy := iy | (((digit >> 1) & 1)::bigint << level);
    iz := iz | ((digit & 1)::bigint << level);
  END LOOP;
END $$;

-- The octal path: exactly `depth` digits ("0" at depth 0).
CREATE OR REPLACE FUNCTION gobbo.path_int_to_oct(path_int numeric, depth integer) RETURNS text
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
DECLARE
  p numeric := gobbo._check_path(path_int, depth);
  out text := '';
BEGIN
  IF depth = 0 THEN
    RETURN '0';
  END IF;
  FOR i IN 1 .. depth LOOP
    out := (p % 8)::integer::text || out;
    p := div(p, 8);
  END LOOP;
  RETURN out;
END $$;

-- The decimal path of an octal path.
CREATE OR REPLACE FUNCTION gobbo.path_oct_to_int(path_oct text) RETURNS numeric
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
DECLARE
  p numeric := 0;
BEGIN
  IF path_oct !~ '^[0-7]{1,60}$' THEN
    RAISE EXCEPTION 'gobbo: not an octal Gobbo Voxel path: %', path_oct;
  END IF;
  FOR i IN 1 .. length(path_oct) LOOP
    p := p * 8 + substr(path_oct, i, 1)::integer;
  END LOOP;
  RETURN p;
END $$;

-- The Gobbo Voxel that holds an exact ECEF point (whole picometres) at a depth.
CREATE OR REPLACE FUNCTION gobbo.voxel_from_ecef_pm(
  x_pm numeric, y_pm numeric, z_pm numeric, depth integer,
  OUT path_int numeric, OUT path_oct text, OUT depth_out integer)
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
BEGIN
  depth_out := gobbo._check_depth(depth);
  path_int := gobbo._path_from_cell(
    gobbo._axis_index(gobbo._g_pm(x_pm), depth),
    gobbo._axis_index(gobbo._g_pm(y_pm), depth),
    gobbo._axis_index(gobbo._g_pm(z_pm), depth), depth);
  path_oct := gobbo.path_int_to_oct(path_int, depth);
END $$;

-- The Gobbo Voxel that holds a latitude, longitude and altitude at a depth.
CREATE OR REPLACE FUNCTION gobbo.voxel(
  lat double precision, lon double precision, alt double precision, depth integer,
  OUT path_int numeric, OUT path_oct text, OUT depth_out integer)
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
DECLARE
  e record;
BEGIN
  SELECT * INTO e FROM gobbo.lla_to_ecef_pm(lat, lon, alt);
  SELECT v.path_int, v.path_oct, v.depth_out INTO path_int, path_oct, depth_out
    FROM gobbo.voxel_from_ecef_pm(e.x_pm, e.y_pm, e.z_pm, depth) v;
END $$;

-- The same, as single values for a column, an index or a GROUP BY.
CREATE OR REPLACE FUNCTION gobbo.path_int(
  lat double precision, lon double precision, alt double precision, depth integer)
RETURNS numeric
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS
$$ SELECT v.path_int FROM gobbo.voxel(lat, lon, alt, depth) v $$;

CREATE OR REPLACE FUNCTION gobbo.path_oct(
  lat double precision, lon double precision, alt double precision, depth integer)
RETURNS text
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS
$$ SELECT v.path_oct FROM gobbo.voxel(lat, lon, alt, depth) v $$;

-- Sphere-in-Voxel (transform spec section 9): the deepest Gobbo Voxel that
-- fully contains a position and its uncertainty of `precision_m` metres.
CREATE OR REPLACE FUNCTION gobbo.voxel_for_precision(
  lat double precision, lon double precision, alt double precision,
  precision_m double precision,
  OUT path_int numeric, OUT path_oct text, OUT depth_out integer)
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
DECLARE
  root CONSTANT numeric := 1000000000000000000000;
  e record;
  gx numeric; gy numeric; gz numeric;
  p double precision := precision_m;
  r numeric;
  d integer;
  total numeric;
BEGIN
  SELECT * INTO e FROM gobbo.lla_to_ecef_pm(lat, lon, alt);
  gx := gobbo._g_pm(e.x_pm); gy := gobbo._g_pm(e.y_pm); gz := gobbo._g_pm(e.z_pm);
  IF p = 'NaN'::float8 OR p = 'Infinity'::float8 OR p = '-Infinity'::float8 THEN
    p := 5;
  ELSIF p < 0.001 THEN
    p := 0.001;
  END IF;
  r := gobbo._ceil_div(23 * gobbo._float8_to_fx(p), 20 * 1000000000000000000::numeric);
  -- Deepest depth whose cell could hold the sphere at all.
  IF r <= 0 THEN
    d := 60;
  ELSIF 2 * r > root THEN
    d := -1;
  ELSE
    d := 0;
    WHILE d < 60 AND gobbo._pow2(d + 1) * 2 * r <= root LOOP
      d := d + 1;
    END LOOP;
  END IF;
  depth_out := 0;
  WHILE d >= 0 LOOP
    total := gobbo._pow2(d);
    IF gobbo._floor_div((gx - r) * total, root) = gobbo._floor_div((gx + r) * total, root)
       AND gobbo._floor_div((gy - r) * total, root) = gobbo._floor_div((gy + r) * total, root)
       AND gobbo._floor_div((gz - r) * total, root) = gobbo._floor_div((gz + r) * total, root) THEN
      depth_out := d;
      EXIT;
    END IF;
    d := d - 1;
  END LOOP;
  path_int := gobbo._path_from_cell(
    gobbo._axis_index(gx, depth_out), gobbo._axis_index(gy, depth_out),
    gobbo._axis_index(gz, depth_out), depth_out);
  path_oct := gobbo.path_int_to_oct(path_int, depth_out);
END $$;

-- Exact bounds of a Gobbo Voxel in Gobbo grid picometres: min is inside the
-- voxel, max is the first value outside it (half-open on every axis).
CREATE OR REPLACE FUNCTION gobbo.voxel_bounds_pm(
  path_int numeric, depth integer,
  OUT min_gx_pm numeric, OUT min_gy_pm numeric, OUT min_gz_pm numeric,
  OUT max_gx_pm numeric, OUT max_gy_pm numeric, OUT max_gz_pm numeric)
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
DECLARE
  c record;
BEGIN
  SELECT * INTO c FROM gobbo._cell_from_path(gobbo._check_path(path_int, depth), depth);
  min_gx_pm := gobbo._min_pm(c.ix, depth);     max_gx_pm := gobbo._min_pm(c.ix + 1, depth);
  min_gy_pm := gobbo._min_pm(c.iy, depth);     max_gy_pm := gobbo._min_pm(c.iy + 1, depth);
  min_gz_pm := gobbo._min_pm(c.iz, depth);     max_gz_pm := gobbo._min_pm(c.iz + 1, depth);
END $$;

-- Centre doctrine: the one reference point of a Gobbo Voxel, the seam where
-- its eight children meet, in exact ECEF picometres.
CREATE OR REPLACE FUNCTION gobbo.voxel_center_ecef_pm(
  path_int numeric, depth integer,
  OUT x_pm numeric, OUT y_pm numeric, OUT z_pm numeric)
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
DECLARE
  offset_pm CONSTANT numeric := 500000000000000000000;
  p numeric := gobbo._check_path(path_int, depth);
  c record;
BEGIN
  IF depth = 0 THEN
    x_pm := 0; y_pm := 0; z_pm := 0;
    RETURN;
  END IF;
  SELECT * INTO c FROM gobbo._cell_from_path(p * 8 + 7, depth + 1);
  x_pm := gobbo._min_pm(c.ix, depth + 1) - offset_pm;
  y_pm := gobbo._min_pm(c.iy, depth + 1) - offset_pm;
  z_pm := gobbo._min_pm(c.iz, depth + 1) - offset_pm;
END $$;

-- Whole picometres to float8 metres, split so each step stays exact.
CREATE OR REPLACE FUNCTION gobbo._pm_to_m(pm numeric) RETURNS double precision
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS
$$ SELECT div(pm, 1000000000000)::float8
        + (pm - div(pm, 1000000000000) * 1000000000000)::float8 / 1e12::float8 $$;

-- ECEF metres to latitude, longitude (degrees) and altitude (metres).
-- For display and for reading a voxel back; never decides an address.
CREATE OR REPLACE FUNCTION gobbo.ecef_m_to_lla(
  x double precision, y double precision, z double precision,
  OUT lat double precision, OUT lon double precision, OUT alt double precision)
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
DECLARE
  a CONSTANT double precision := 6378137.0;
  e2 CONSTANT double precision := 0.006694379990197619;  -- 1 - b*b/(a*a) in float8
  p double precision := sqrt(x * x + y * y);
  phi double precision := atan2(z, p * (1 - e2));
  nxt double precision;
  s double precision; c double precision; w double precision; n double precision;
BEGIN
  alt := 0;
  FOR i IN 1 .. 50 LOOP
    s := sin(phi); c := cos(phi);
    w := sqrt(1 - e2 * s * s);
    n := a / w;
    alt := p * c + z * s - a * w;
    nxt := atan2(z, p * (1 - e2 * n / (n + alt)));
    EXIT WHEN nxt = phi;
    phi := nxt;
  END LOOP;
  lat := phi * (180.0::float8 / pi());
  lon := atan2(y, x) * (180.0::float8 / pi());
  alt := alt + 0.0;
END $$;

-- "And back": the latitude, longitude and altitude of the centre of a Gobbo
-- Voxel. Encoding the answer again at the same depth returns the same voxel.
CREATE OR REPLACE FUNCTION gobbo.voxel_center_lla(
  path_int numeric, depth integer,
  OUT lat double precision, OUT lon double precision, OUT alt double precision)
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
DECLARE
  c record;
BEGIN
  SELECT * INTO c FROM gobbo.voxel_center_ecef_pm(path_int, depth);
  SELECT l.lat, l.lon, l.alt INTO lat, lon, alt
    FROM gobbo.ecef_m_to_lla(gobbo._pm_to_m(c.x_pm), gobbo._pm_to_m(c.y_pm), gobbo._pm_to_m(c.z_pm)) l;
END $$;

-- The ancestor of a Gobbo Voxel at a shallower depth: every voxel inside the
-- same ancestor shares this value, so it is the key for "what is near here".
CREATE OR REPLACE FUNCTION gobbo.voxel_ancestor(path_int numeric, depth integer, to_depth integer)
RETURNS numeric
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
BEGIN
  IF to_depth < 0 OR to_depth > depth THEN
    RAISE EXCEPTION 'gobbo: to_depth must be between 0 and the depth of the voxel';
  END IF;
  RETURN div(gobbo._check_path(path_int, depth), gobbo._pow2(3 * (depth - to_depth)));
END $$;

-- ---------------------------------------------------------------------------
-- STAMP identity: stampv:2 (spec/STAMP_CANONICAL_V2.md)
-- ---------------------------------------------------------------------------

-- Shortest digits of a whole float8 of 2^53 or more, as 'digits n' where n is
-- the count of digits before the decimal point. Among the shortest strings
-- that read back to the same float8 the closest to the exact value is taken,
-- and the even one on a tie (ECMAScript Number::toString).
CREATE OR REPLACE FUNCTION gobbo._shortest_whole_digits(v double precision) RETURNS text
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
DECLARE
  b bytea := float8send(v);
  raw_exp integer := ((get_byte(b, 0) & 127) << 4) | (get_byte(b, 1) >> 4);
  frac bigint := ((get_byte(b, 1) & 15)::bigint << 48)
               | (get_byte(b, 2)::bigint << 40) | (get_byte(b, 3)::bigint << 32)
               | (get_byte(b, 4)::bigint << 24) | (get_byte(b, 5)::bigint << 16)
               | (get_byte(b, 6)::bigint << 8)  |  get_byte(b, 7)::bigint;
  exact numeric := (frac | (1::bigint << 52))::numeric * gobbo._pow2(raw_exp - 1075);
  len integer := length(exact::text);
  max_float8 CONSTANT numeric := 9007199254740991::numeric * gobbo._pow2(971);
  p numeric; lo numeric; hi numeric; pick numeric;
  lo_ok boolean; hi_ok boolean;
BEGIN
  FOR kk IN 1..17 LOOP
    p := power(10::numeric, len - kk);
    lo := div(exact, p) * p;
    hi := lo + p;
    lo_ok := lo > 0 AND lo::double precision = v;
    hi_ok := hi <= max_float8 AND hi::double precision = v;
    pick := NULL;
    IF lo_ok AND hi_ok THEN
      IF exact - lo < hi - exact THEN pick := lo;
      ELSIF exact - lo > hi - exact THEN pick := hi;
      ELSIF mod(div(lo, p), 2) = 0 THEN pick := lo;
      ELSE pick := hi;
      END IF;
    ELSIF lo_ok THEN pick := lo;
    ELSIF hi_ok THEN pick := hi;
    END IF;
    IF pick IS NOT NULL THEN
      RETURN rtrim(trunc(pick)::text, '0') || ' ' || length(trunc(pick)::text)::text;
    END IF;
  END LOOP;
  RAISE EXCEPTION 'gobbo: no 17-digit form of a float8 reads back';
END $$;

-- The ONE number format: ECMAScript Number::toString(10).
CREATE OR REPLACE FUNCTION gobbo.js_number(x double precision) RETURNS text
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE
SET extra_float_digits = 1 AS $$
DECLARE
  t text;
  m text[];
  int_part text; frac_part text; digits text;
  exp10 integer; n integer; k integer;
  body text;
BEGIN
  IF x = 'NaN'::float8 OR x = 'Infinity'::float8 OR x = '-Infinity'::float8 THEN
    RAISE EXCEPTION 'gobbo: stampv:2 rejects a number that is not finite';
  END IF;
  IF x = 0 THEN
    RETURN '0';
  END IF;
  -- PostgreSQL 12+ prints the shortest digits that read back to the same
  -- float8; only the layout differs from ECMAScript.
  IF abs(x) >= 9007199254740992 THEN
    -- A whole number of 2^53 or more: PostgreSQL does not always print the
    -- shortest digits here, so they are found by exact whole-number steps.
    digits := gobbo._shortest_whole_digits(abs(x));
    n := split_part(digits, ' ', 2)::integer;
    digits := split_part(digits, ' ', 1);
  ELSE
    t := abs(x)::text;
    m := regexp_match(t, '^([0-9]*)(?:\.([0-9]*))?(?:e([-+]?[0-9]+))?$');
    int_part := coalesce(m[1], '');
    frac_part := coalesce(m[2], '');
    exp10 := coalesce(m[3], '0')::integer;
    digits := ltrim(int_part || frac_part, '0');
    n := length(int_part) + exp10 - (length(int_part || frac_part) - length(digits));
    digits := rtrim(digits, '0');
  END IF;
  k := length(digits);
  IF k <= n AND n <= 21 THEN
    body := digits || repeat('0', n - k);
  ELSIF 0 < n AND n <= 21 THEN
    body := substr(digits, 1, n) || '.' || substr(digits, n + 1);
  ELSIF -6 < n AND n <= 0 THEN
    body := '0.' || repeat('0', -n) || digits;
  ELSE
    body := substr(digits, 1, 1)
         || CASE WHEN k > 1 THEN '.' || substr(digits, 2) ELSE '' END
         || 'e' || CASE WHEN n - 1 >= 0 THEN '+' ELSE '-' END || abs(n - 1)::text;
  END IF;
  RETURN CASE WHEN x < 0 THEN '-' || body ELSE body END;
END $$;

-- A lossless Unix time (seconds to femtoseconds, told apart by digit count)
-- floored to whole milliseconds. NULL when the text is not such a time.
CREATE OR REPLACE FUNCTION gobbo.temporal_ms(temporal text) RETURNS numeric
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
DECLARE
  digits text := split_part(btrim(temporal, E' \t\n\r\f\v'), '.', 1);
  n integer := length(digits);
BEGIN
  IF digits !~ '^[0-9]+$' THEN
    RETURN NULL;
  END IF;
  IF n >= 22 THEN RETURN div(digits::numeric, 1000000000000); END IF;
  IF n >= 17 THEN RETURN div(digits::numeric, 1000000); END IF;
  IF n >= 15 THEN RETURN div(digits::numeric, 1000); END IF;
  IF n >= 12 THEN RETURN digits::numeric; END IF;
  RETURN digits::numeric * 1000;
END $$;

-- NFC-normalise a text field and refuse control characters.
CREATE OR REPLACE FUNCTION gobbo._text_field(field text, value text) RETURNS text
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  v text := normalize(coalesce(value, ''), NFC);
BEGIN
  IF v ~ '[\x01-\x1F\x7F]' THEN
    RAISE EXCEPTION 'gobbo: stampv:2 field "%" contains a control character', field;
  END IF;
  RETURN v;
END $$;

CREATE OR REPLACE FUNCTION gobbo._int_field(field text, value numeric) RETURNS text
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
BEGIN
  IF value IS NULL OR value <> trunc(value) THEN
    RAISE EXCEPTION 'gobbo: stampv:2 field "%" must be a whole number', field;
  END IF;
  IF abs(value) > 9007199254740991 THEN
    RAISE EXCEPTION 'gobbo: stampv:2 field "%" is outside the safe integer range', field;
  END IF;
  RETURN trunc(value)::text;
END $$;

-- key:<UTF-8 byte length>:<value>
CREATE OR REPLACE FUNCTION gobbo._field_line(key text, value text) RETURNS text
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS
$$ SELECT key || ':' || octet_length(convert_to(value, 'UTF8'))::text || ':' || value $$;

-- The frozen stampv:2 canonical string of a STAMP.
CREATE OR REPLACE FUNCTION gobbo.stamp_canonical(
  path_int numeric, depth integer, temporal_ms bigint,
  assignment text, metric text, point text, source text, created_at_ms bigint,
  path_oct text DEFAULT NULL, point_value text DEFAULT NULL,
  lat double precision DEFAULT NULL, lon double precision DEFAULT NULL,
  alt double precision DEFAULT NULL)
RETURNS text
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
BEGIN
  IF path_int IS NULL OR path_int <> trunc(path_int) OR path_int < 0 THEN
    RAISE EXCEPTION 'gobbo: stampv:2 field "pathInt" must be a whole number, zero or more';
  END IF;
  IF depth IS NULL OR depth < 0 THEN
    RAISE EXCEPTION 'gobbo: stampv:2 field "depth" must be zero or more';
  END IF;
  IF assignment IS NULL OR metric IS NULL OR point IS NULL OR source IS NULL THEN
    RAISE EXCEPTION 'gobbo: assignment, metric, point and source are required';
  END IF;
  RETURN 'stampv:2'
    || E'\n' || gobbo._field_line('datumId', 'gobbo:v1')
    || E'\n' || gobbo._field_line('pathOct', gobbo._text_field('pathOct', path_oct))
    || E'\n' || gobbo._field_line('pathInt', trunc(path_int)::text)
    || E'\n' || gobbo._field_line('depth', depth::text)
    || E'\n' || gobbo._field_line('temporal', gobbo._int_field('temporal', temporal_ms))
    || E'\n' || gobbo._field_line('assignment', gobbo._text_field('assignment', assignment))
    || E'\n' || gobbo._field_line('metric', gobbo._text_field('metric', metric))
    || E'\n' || gobbo._field_line('point', gobbo._text_field('point', point))
    || E'\n' || gobbo._field_line('pointValue', gobbo._text_field('pointValue', point_value))
    || E'\n' || gobbo._field_line('lat', coalesce(gobbo.js_number(lat), ''))
    || E'\n' || gobbo._field_line('lon', coalesce(gobbo.js_number(lon), ''))
    || E'\n' || gobbo._field_line('alt', coalesce(gobbo.js_number(alt), ''))
    || E'\n' || gobbo._field_line('source', gobbo._text_field('source', source))
    || E'\n' || gobbo._field_line('createdAt', gobbo._int_field('createdAt', created_at_ms));
END $$;

-- stamp_id: SHA-256 of the canonical string, 64 lowercase hexadecimal characters.
CREATE OR REPLACE FUNCTION gobbo.stamp_id(
  path_int numeric, depth integer, temporal_ms bigint,
  assignment text, metric text, point text, source text, created_at_ms bigint,
  path_oct text DEFAULT NULL, point_value text DEFAULT NULL,
  lat double precision DEFAULT NULL, lon double precision DEFAULT NULL,
  alt double precision DEFAULT NULL)
RETURNS text
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS
$$ SELECT encode(sha256(convert_to(gobbo.stamp_canonical(
     path_int, depth, temporal_ms, assignment, metric, point, source, created_at_ms,
     path_oct, point_value, lat, lon, alt), 'UTF8')), 'hex') $$;

-- ---------------------------------------------------------------------------
-- The STAMP sentence (spec/STAMP.md sections 2 and 4)
-- ---------------------------------------------------------------------------

CREATE OR REPLACE FUNCTION gobbo._days_from_civil(y bigint, m bigint, d bigint) RETURNS bigint
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
DECLARE
  yy bigint := CASE WHEN m <= 2 THEN y - 1 ELSE y END;
  era bigint := (CASE WHEN yy >= 0 THEN yy ELSE yy - 399 END) / 400;
  yoe bigint := yy - era * 400;
  doy bigint := (153 * (CASE WHEN m > 2 THEN m - 3 ELSE m + 9 END) + 2) / 5 + d - 1;
BEGIN
  RETURN era * 146097 + (yoe * 365 + yoe / 4 - yoe / 100 + doy) - 719468;
END $$;

CREATE OR REPLACE FUNCTION gobbo._civil_from_days(
  days bigint, OUT y bigint, OUT m bigint, OUT d bigint)
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
DECLARE
  z bigint := days + 719468;
  era bigint := (CASE WHEN z >= 0 THEN z ELSE z - 146096 END) / 146097;
  doe bigint := z - era * 146097;
  yoe bigint := (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
  doy bigint := doe - (365 * yoe + yoe / 4 - yoe / 100);
  mp bigint := (5 * doy + 2) / 153;
BEGIN
  d := doy - (153 * mp + 2) / 5 + 1;
  m := CASE WHEN mp < 10 THEN mp + 3 ELSE mp - 9 END;
  y := yoe + era * 400 + CASE WHEN m <= 2 THEN 1 ELSE 0 END;
END $$;

-- Whole milliseconds since the Unix epoch as 2026-01-01T12:00:00.000Z.
CREATE OR REPLACE FUNCTION gobbo._iso_from_ms(ms numeric) RETURNS text
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
DECLARE
  days bigint := gobbo._floor_div(ms, 86400000)::bigint;
  rem bigint := (ms - days::numeric * 86400000)::bigint;
  c record;
BEGIN
  SELECT * INTO c FROM gobbo._civil_from_days(days);
  RETURN lpad(c.y::text, 4, '0') || '-' || lpad(c.m::text, 2, '0') || '-' || lpad(c.d::text, 2, '0')
      || 'T' || lpad((rem / 3600000)::text, 2, '0') || ':' || lpad((rem / 60000 % 60)::text, 2, '0')
      || ':' || lpad((rem / 1000 % 60)::text, 2, '0') || '.' || lpad((rem % 1000)::text, 3, '0') || 'Z';
END $$;

-- Strict ISO-8601 (YYYY-MM-DDTHH:MM[:SS[.fff]] with Z, +HH:MM, -HH:MM or no
-- zone, read as UTC) to whole milliseconds. NULL when the text is not that.
CREATE OR REPLACE FUNCTION gobbo._iso_to_ms(raw text) RETURNS numeric
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
DECLARE
  m text[] := regexp_match(raw,
    '^([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2})(?::([0-9]{2})(?:\.([0-9]+))?)?(Z|[+-][0-9]{2}:[0-9]{2})?$');
  y bigint; mo bigint; d bigint; h bigint; mi bigint; sec bigint; ms bigint;
  off_min bigint := 0;
  days bigint;
  c record;
BEGIN
  IF m IS NULL THEN
    RETURN NULL;
  END IF;
  y := m[1]::bigint; mo := m[2]::bigint; d := m[3]::bigint;
  h := m[4]::bigint; mi := m[5]::bigint;
  sec := coalesce(m[6], '0')::bigint;
  ms := substr(rpad(coalesce(m[7], '0'), 3, '0'), 1, 3)::bigint;
  IF m[8] IS NOT NULL AND m[8] <> 'Z' THEN
    off_min := substr(m[8], 2, 2)::bigint * 60 + substr(m[8], 5, 2)::bigint;
    IF substr(m[8], 1, 1) = '-' THEN
      off_min := -off_min;
    END IF;
  END IF;
  IF mo < 1 OR mo > 12 OR d < 1 OR d > 31 OR h > 23 OR mi > 59 OR sec > 59 THEN
    RETURN NULL;
  END IF;
  days := gobbo._days_from_civil(y, mo, d);
  SELECT * INTO c FROM gobbo._civil_from_days(days);
  IF c.y <> y OR c.m <> mo OR c.d <> d THEN
    RETURN NULL;
  END IF;
  RETURN days::numeric * 86400000 + (h * 60 + mi - off_min) * 60000 + sec * 1000 + ms;
END $$;

-- ISO-8601 UTC with milliseconds for a time that can be read; the text
-- itself otherwise.
CREATE OR REPLACE FUNCTION gobbo._time_phrase(temporal text) RETURNS text
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
DECLARE
  raw text := btrim(temporal, E' \t\n\r\f\v');
  ms numeric := gobbo.temporal_ms(raw);
BEGIN
  IF ms IS NULL THEN
    ms := gobbo._iso_to_ms(raw);
  END IF;
  -- Past the year 9999 there is no agreed spelling; keep the text.
  IF ms IS NULL OR ms > 253402300799999 THEN
    RETURN raw;
  END IF;
  RETURN gobbo._iso_from_ms(ms);
END $$;

-- The STAMP sentence. tense is 'present', or 'future' for an E-STAMP.
CREATE OR REPLACE FUNCTION gobbo.stamp_sentence(
  depth integer, temporal text, assignment text, metric text, point text,
  path_oct text DEFAULT NULL, path_int numeric DEFAULT NULL,
  point_unit text DEFAULT NULL, point_error double precision DEFAULT NULL,
  source text DEFAULT NULL, tense text DEFAULT 'present', issued_at text DEFAULT NULL)
RETURNS text
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  ws CONSTANT text := E' \t\n\r\f\v';
  voxel text := CASE WHEN coalesce(path_oct, '') <> '' THEN path_oct
                     ELSE coalesce(trunc(path_int)::text, '0') END;
  unit text := btrim(coalesce(point_unit, ''), ws);
  who text := btrim(coalesce(assignment, ''), ws);
  what text := btrim(coalesce(metric, ''), ws);
  val text := btrim(CASE WHEN unit <> '' THEN coalesce(point, '') || ' ' || unit
                         ELSE coalesce(point, '') END, ws);
  src text := btrim(coalesce(source, ''), ws);
  verb text;
  out text;
BEGIN
  IF depth IS NULL OR temporal IS NULL THEN
    RAISE EXCEPTION 'gobbo: depth and temporal are required';
  END IF;
  IF tense = 'present' THEN
    verb := 'of';
  ELSIF tense = 'future' THEN
    verb := 'will be';
  ELSE
    RAISE EXCEPTION 'gobbo: tense must be present or future, got %', tense;
  END IF;
  IF who = '' THEN
    who := 'unknown''s';
  ELSIF right(who, 1) IN ('s', 'S') THEN
    who := who || '''';
  ELSE
    who := who || '''s';
  END IF;
  out := 'At ' || voxel || '@' || depth::text || ' at ' || gobbo._time_phrase(temporal) || ', '
      || who || ' ' || CASE WHEN what = '' THEN 'value' ELSE what END
      || ' ' || verb || ' ' || CASE WHEN val = '' THEN '—' ELSE val END;
  IF point_error IS NOT NULL THEN
    IF point_error = 'NaN'::float8 OR point_error = 'Infinity'::float8 OR point_error < 0 THEN
      RAISE EXCEPTION 'gobbo: point_error must be a finite number, zero or more';
    END IF;
    out := out || ' ±' || gobbo.js_number(point_error);
  END IF;
  IF src <> '' THEN
    out := out || ', per ' || src;
  END IF;
  IF tense = 'future' AND coalesce(issued_at, '') <> '' THEN
    out := out || ', issued ' || gobbo._time_phrase(issued_at);
  END IF;
  RETURN out || '.';
END $$;

-- ---------------------------------------------------------------------------
-- The STAMP vector: stampvec:1 (spec/STAMP_VECTOR.md)
-- ---------------------------------------------------------------------------

-- The Point as a float8 when it is a number; NULL when it is text.
CREATE OR REPLACE FUNCTION gobbo._point_number(point text) RETURNS double precision
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
DECLARE
  t text := btrim(point, ' ');
  m text[] := regexp_match(t, '^[-+]?(?:([0-9]+)\.?([0-9]*)|\.([0-9]+))(?:[eE]([-+]?[0-9]+))?$');
  digits text;
  lead integer;
  v double precision;
BEGIN
  IF m IS NULL THEN
    RETURN NULL;
  END IF;
  BEGIN
    v := t::float8;
  EXCEPTION WHEN numeric_value_out_of_range THEN
    -- PostgreSQL refuses both a value too large for float8 and one too small.
    -- Too small is a number (its nearest float8 is zero); too large is not.
    digits := coalesce(m[1], '') || coalesce(m[2], '') || coalesce(m[3], '');
    lead := length(coalesce(m[1], '')) - (length(digits) - length(ltrim(digits, '0')));
    IF ltrim(digits, '0') = '' THEN
      RETURN 0;
    END IF;
    -- A huge exponent of either sign settles it without arithmetic.
    IF length(ltrim(m[4], '+-0')) > 9 THEN
      RETURN CASE WHEN left(m[4], 1) = '-' THEN 0 ELSE NULL END;
    END IF;
    RETURN CASE WHEN lead + coalesce(m[4], '0')::bigint <= 0 THEN 0 ELSE NULL END;
  END;
  IF v = 'Infinity'::float8 OR v = '-Infinity'::float8 OR v = 'NaN'::float8 THEN
    RETURN NULL;
  END IF;
  RETURN v + 0.0;
END $$;

-- A given, finite number (zero or more when must_be_positive).
CREATE OR REPLACE FUNCTION gobbo._vector_number(name text, v double precision, non_negative boolean)
RETURNS double precision
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
BEGIN
  IF v IS NULL THEN
    RETURN NULL;
  END IF;
  IF v = 'NaN'::float8 OR v = 'Infinity'::float8 OR v = '-Infinity'::float8
     OR (non_negative AND v < 0) THEN
    RAISE EXCEPTION 'gobbo: % must be a finite number%', name,
      CASE WHEN non_negative THEN ', zero or more' ELSE '' END;
  END IF;
  RETURN v + 0.0;
END $$;

-- The work of the STAMP vector. text_as_written is used only by the size
-- line (stampvec:2, spec/STAMP_LINE_4.md): the letters are hashed exactly as
-- written. Every earlier line normalises them first.
CREATE OR REPLACE FUNCTION gobbo._stamp_vector_any(
  path_int numeric, depth integer, temporal text,
  assignment text, metric text, point text, created_at_ms bigint,
  source text, fact_kind text, point_value text,
  lat double precision, lon double precision, alt double precision,
  point_unit text, point_error double precision, position_error_m double precision,
  text_as_written boolean)
RETURNS double precision[]
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  pm_per_m CONSTANT numeric := 1000000000000;
  max_safe CONSTANT numeric := 9007199254740991;
  kinds CONSTANT text[] := ARRAY['raw_measurement', 'derived_measurement', 'estimate', 'label', 'correction'];
  names CONSTANT text[] := ARRAY['assignment', 'metric', 'point', 'pointUnit', 'source'];
  starts CONSTANT integer[] := ARRAY[32, 192, 352, 416, 448];
  sizes CONSTANT integer[] := ARRAY[160, 160, 64, 32, 64];
  vec double precision[] := array_fill(0::float8, ARRAY[512]);
  c record;
  axes numeric[];
  whole numeric;
  digits text;
  n integer;
  ms numeric;
  rest numeric;
  kind integer;
  num double precision;
  texts text[];
  data bytea;
  prefix bytea;
  features bytea[];
  token bytea;
  b integer;
  h bytea;
  slot integer;
BEGIN
  IF path_int IS NULL OR depth IS NULL OR temporal IS NULL OR created_at_ms IS NULL
     OR assignment IS NULL OR metric IS NULL OR point IS NULL THEN
    RAISE EXCEPTION 'gobbo: path_int, depth, temporal, assignment, metric, point and created_at_ms are required';
  END IF;
  SELECT * INTO c FROM gobbo.voxel_center_ecef_pm(path_int, depth);

  -- Time (section 4).
  digits := split_part(btrim(temporal, ' '), '.', 1);
  n := length(digits);
  IF digits !~ '^[0-9]{1,30}$' THEN
    RAISE EXCEPTION 'gobbo: temporal must be a Unix time in digits, got %', temporal;
  END IF;
  IF n >= 22 THEN
    ms := left(digits, n - 12)::numeric;  rest := right(digits, 12)::numeric;
  ELSIF n >= 17 THEN
    ms := left(digits, n - 6)::numeric;   rest := right(digits, 6)::numeric * 1000000;
  ELSIF n >= 15 THEN
    ms := left(digits, n - 3)::numeric;   rest := right(digits, 3)::numeric * 1000000000;
  ELSIF n >= 12 THEN
    ms := digits::numeric;                rest := 0;
  ELSE
    ms := (digits || '000')::numeric;     rest := 0;
  END IF;
  IF ms > max_safe THEN
    RAISE EXCEPTION 'gobbo: temporal is out of range: %', temporal;
  END IF;
  IF created_at_ms < 0 OR created_at_ms > max_safe THEN
    RAISE EXCEPTION 'gobbo: created_at_ms is out of range: %', created_at_ms;
  END IF;
  kind := array_position(kinds, fact_kind);
  IF kind IS NULL THEN
    RAISE EXCEPTION 'gobbo: fact_kind % is not one of the five kinds', fact_kind;
  END IF;

  -- Centre: whole metres, then the remaining picometres, both toward zero.
  axes := ARRAY[c.x_pm, c.y_pm, c.z_pm];
  FOR i IN 1 .. 3 LOOP
    whole := div(axes[i], pm_per_m);
    vec[2 * i - 1] := whole::float8 + 0.0;
    vec[2 * i] := (axes[i] - whole * pm_per_m)::float8 + 0.0;
  END LOOP;
  vec[7] := depth;
  vec[8] := ms::float8;
  vec[9] := rest::float8;
  vec[10] := created_at_ms::float8;

  num := gobbo._point_number(point);
  IF num IS NOT NULL THEN
    vec[11] := 1; vec[12] := num;
  END IF;
  num := gobbo._vector_number('point_error', point_error, true);
  IF num IS NOT NULL THEN vec[13] := 1; vec[14] := num; END IF;
  num := gobbo._vector_number('position_error_m', position_error_m, true);
  IF num IS NOT NULL THEN vec[15] := 1; vec[16] := num; END IF;
  num := gobbo._vector_number('lat', lat, false);
  IF num IS NOT NULL THEN vec[17] := 1; vec[18] := num; END IF;
  num := gobbo._vector_number('lon', lon, false);
  IF num IS NOT NULL THEN vec[19] := 1; vec[20] := num; END IF;
  num := gobbo._vector_number('alt', alt, false);
  IF num IS NOT NULL THEN vec[21] := 1; vec[22] := num; END IF;
  vec[22 + kind] := 1;

  -- Hashed text (section 6).
  texts := ARRAY[assignment, metric,
                 CASE WHEN coalesce(point_value, '') <> '' THEN point_value ELSE point END,
                 point_unit, source];
  FOR f IN 1 .. 5 LOOP
    CONTINUE WHEN coalesce(texts[f], '') = '';
    data := convert_to(CASE WHEN text_as_written THEN texts[f]
                            ELSE gobbo._text_field(names[f], texts[f]) END, 'UTF8');
    prefix := convert_to('stampvec:1|' || names[f] || '|', 'UTF8');
    features := ARRAY['\x3d'::bytea || data];
    token := ''::bytea;
    FOR i IN 0 .. length(data) - 1 LOOP
      b := get_byte(data, i);
      IF b BETWEEN 65 AND 90 THEN
        token := token || set_byte('\x00'::bytea, 0, b + 32);
      ELSIF b BETWEEN 48 AND 57 OR b BETWEEN 97 AND 122 OR b >= 128 THEN
        token := token || set_byte('\x00'::bytea, 0, b);
      ELSIF length(token) > 0 THEN
        features := features || ('\x7e'::bytea || token);
        token := ''::bytea;
      END IF;
    END LOOP;
    IF length(token) > 0 THEN
      features := features || ('\x7e'::bytea || token);
    END IF;
    FOR i IN 1 .. array_length(features, 1) LOOP
      h := sha256(prefix || features[i]);
      slot := starts[f] + 1 + (((get_byte(h, 0)::bigint << 24) | (get_byte(h, 1) << 16)
                              | (get_byte(h, 2) << 8) | get_byte(h, 3)) % sizes[f])::integer;
      vec[slot] := vec[slot] + CASE WHEN get_byte(h, 4) % 2 = 0 THEN 1 ELSE -1 END;
    END LOOP;
  END LOOP;
  RETURN vec;
END $$;

-- The STAMP vector of a STAMP record: 512 float8 numbers.
CREATE OR REPLACE FUNCTION gobbo.stamp_vector(
  path_int numeric, depth integer, temporal text,
  assignment text, metric text, point text, created_at_ms bigint,
  source text DEFAULT '', fact_kind text DEFAULT 'raw_measurement',
  point_value text DEFAULT NULL,
  lat double precision DEFAULT NULL, lon double precision DEFAULT NULL,
  alt double precision DEFAULT NULL,
  point_unit text DEFAULT NULL, point_error double precision DEFAULT NULL,
  position_error_m double precision DEFAULT NULL)
RETURNS double precision[]
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
BEGIN
  RETURN gobbo._stamp_vector_any(
    path_int, depth, temporal, assignment, metric, point, created_at_ms, source, fact_kind,
    point_value, lat, lon, alt, point_unit, point_error, position_error_m, false);
END $$;

-- ---------------------------------------------------------------------------
-- The exactitude line (spec/STAMP_LINE_3.md): identity epoch 3, stampv:3,
-- factv:1 and the written address gv1. Nothing above changes. Every function
-- gives the one answer the standard defines or raises an error; none
-- substitutes a default.
-- ---------------------------------------------------------------------------

-- The stated position error in whole picometres, rounded up (4.1).
CREATE OR REPLACE FUNCTION gobbo.error_radius_pm(error_m double precision) RETURNS numeric
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
BEGIN
  IF error_m IS NULL OR error_m = 'NaN'::float8 OR error_m = 'Infinity'::float8 OR error_m <= 0 THEN
    RAISE EXCEPTION 'gobbo line 3: position error must be finite and greater than 0';
  END IF;
  RETURN gobbo._ceil_div(gobbo._float8_to_fx(error_m), 1000000000000000000::numeric);
END $$;

-- The Gobbo Voxel of a position under identity epoch 3. error_m is the
-- stated position error in metres (strict containment, factor 1.0). NULL
-- means the error is not stated: the depth is then 60 and no weight is
-- claimed (4.3).
CREATE OR REPLACE FUNCTION gobbo.voxel_for_error(
  lat double precision, lon double precision, alt double precision,
  error_m double precision DEFAULT NULL,
  OUT path_int numeric, OUT depth_out integer)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  root CONSTANT numeric := 1000000000000000000000;
  e record;
  gx numeric; gy numeric; gz numeric;
  r numeric;
  d integer;
  total numeric;
BEGIN
  IF lat IS NULL OR lon IS NULL OR alt IS NULL
     OR alt = 'NaN'::float8 OR alt = 'Infinity'::float8 OR alt = '-Infinity'::float8 THEN
    RAISE EXCEPTION 'gobbo line 3: latitude, longitude and height must be finite numbers';
  END IF;
  -- NaN sorts above every number here, so it is refused by the range checks.
  IF lat < -90 OR lat > 90 THEN
    RAISE EXCEPTION 'gobbo line 3: latitude must be from -90 to 90';
  END IF;
  IF lon < -180 OR lon > 180 THEN
    RAISE EXCEPTION 'gobbo line 3: longitude must be from -180 to 180';
  END IF;
  SELECT * INTO e FROM gobbo.lla_to_ecef_pm(lat, lon, alt);
  gx := gobbo._g_pm(e.x_pm); gy := gobbo._g_pm(e.y_pm); gz := gobbo._g_pm(e.z_pm);
  IF error_m IS NULL THEN
    depth_out := 60;
  ELSE
    r := gobbo.error_radius_pm(error_m);
    IF r < 1 OR gx - r < 0 OR gy - r < 0 OR gz - r < 0
       OR gx + r >= root OR gy + r >= root OR gz + r >= root THEN
      RAISE EXCEPTION 'gobbo line 3: the error volume is not inside the datum';
    END IF;
    d := 60;
    LOOP
      total := gobbo._pow2(d);
      EXIT WHEN gobbo._floor_div((gx - r) * total, root) = gobbo._floor_div((gx + r) * total, root)
        AND gobbo._floor_div((gy - r) * total, root) = gobbo._floor_div((gy + r) * total, root)
        AND gobbo._floor_div((gz - r) * total, root) = gobbo._floor_div((gz + r) * total, root);
      d := d - 1;
    END LOOP;
    depth_out := d;
  END IF;
  path_int := gobbo._path_from_cell(
    gobbo._axis_index(gx, depth_out), gobbo._axis_index(gy, depth_out),
    gobbo._axis_index(gz, depth_out), depth_out);
END $$;

CREATE OR REPLACE FUNCTION gobbo._check_address_3(path_int numeric, depth integer) RETURNS numeric
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
BEGIN
  IF depth IS NULL OR depth < 0 OR depth > 60 THEN
    RAISE EXCEPTION 'gobbo line 3: depth must be a whole number from 0 to 60';
  END IF;
  IF path_int IS NULL OR path_int = 'NaN'::numeric OR path_int <> trunc(path_int)
     OR path_int < 0 OR path_int >= gobbo._pow2(3 * depth) THEN
    RAISE EXCEPTION 'gobbo line 3: pathInt must be a whole number from 0 to 8^depth - 1';
  END IF;
  RETURN trunc(path_int);
END $$;

-- Whether voxel A contains voxel B (4.5).
CREATE OR REPLACE FUNCTION gobbo.voxel_contains(
  path_a numeric, depth_a integer, path_b numeric, depth_b integer) RETURNS boolean
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  a numeric := gobbo._check_address_3(path_a, depth_a);
  b numeric := gobbo._check_address_3(path_b, depth_b);
BEGIN
  RETURN depth_a <= depth_b AND gobbo._floor_div(b, gobbo._pow2(3 * (depth_b - depth_a))) = a;
END $$;

CREATE OR REPLACE FUNCTION gobbo._check_time_3(name text, ms numeric) RETURNS text
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
BEGIN
  IF ms IS NULL OR ms = 'NaN'::numeric OR ms <> trunc(ms) OR ms < 0 OR ms > 253402300799999 THEN
    RAISE EXCEPTION 'gobbo line 3: % must be whole milliseconds from 0 to 253402300799999', name;
  END IF;
  RETURN trunc(ms)::text;
END $$;

-- Whole milliseconds from a time text of 1 to 31 ASCII digits (scale by
-- digit count); anything else is refused (section 5).
CREATE OR REPLACE FUNCTION gobbo.time_ms_from_text(t text) RETURNS bigint
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  n integer;
  v numeric;
  ms numeric;
BEGIN
  IF t IS NULL OR octet_length(t) < 1 OR octet_length(t) > 31 OR translate(t, '0123456789', '') <> '' THEN
    RAISE EXCEPTION 'gobbo line 3: time text must be 1 to 31 ASCII digits';
  END IF;
  n := octet_length(t);
  v := t::numeric;
  ms := CASE WHEN n >= 22 THEN div(v, 1000000000000)
             WHEN n >= 17 THEN div(v, 1000000)
             WHEN n >= 15 THEN div(v, 1000)
             WHEN n >= 12 THEN v
             ELSE v * 1000 END;
  RETURN gobbo._check_time_3('time', ms)::bigint;
END $$;

CREATE OR REPLACE FUNCTION gobbo._text_3(field text, value text) RETURNS text
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  v text := normalize(coalesce(value, ''), NFC);
BEGIN
  IF v ~ '[\x01-\x1F\x7F]' THEN
    RAISE EXCEPTION 'gobbo line 3: % holds a control character', field;
  END IF;
  RETURN v;
END $$;

CREATE OR REPLACE FUNCTION gobbo._number_3(field text, value double precision) RETURNS text
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
BEGIN
  IF value IS NULL THEN
    RETURN '';
  END IF;
  IF value = 'NaN'::float8 OR value = 'Infinity'::float8 OR value = '-Infinity'::float8 THEN
    RAISE EXCEPTION 'gobbo line 3: % must be finite', field;
  END IF;
  RETURN gobbo.js_number(value);
END $$;

CREATE OR REPLACE FUNCTION gobbo._shared_lines_3(
  path_int numeric, depth integer, temporal_ms numeric, assignment text, metric text, point text)
RETURNS text
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
BEGIN
  IF assignment IS NULL OR metric IS NULL OR point IS NULL THEN
    RAISE EXCEPTION 'gobbo line 3: assignment, metric and point are required';
  END IF;
  RETURN gobbo._field_line('pathInt', gobbo._check_address_3(path_int, depth)::text)
    || E'\n' || gobbo._field_line('depth', depth::text)
    || E'\n' || gobbo._field_line('temporal', gobbo._check_time_3('temporal', temporal_ms))
    || E'\n' || gobbo._field_line('assignment', gobbo._text_3('assignment', assignment))
    || E'\n' || gobbo._field_line('metric', gobbo._text_3('metric', metric))
    || E'\n' || gobbo._field_line('point', gobbo._text_3('point', point));
END $$;

-- The stampv:3 canonical string (6.1). position_error NULL means "not stated".
CREATE OR REPLACE FUNCTION gobbo.stamp3_canonical(
  path_int numeric, depth integer, temporal_ms numeric,
  assignment text, metric text, point text, source text, created_at_ms numeric,
  fact_kind text,
  position_error double precision DEFAULT NULL, point_value text DEFAULT NULL,
  lat double precision DEFAULT NULL, lon double precision DEFAULT NULL,
  alt double precision DEFAULT NULL,
  lat_text text DEFAULT NULL, lon_text text DEFAULT NULL, alt_text text DEFAULT NULL,
  point_error double precision DEFAULT NULL)
RETURNS text
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  pos text := 'not stated';
BEGIN
  IF fact_kind IS NULL OR fact_kind NOT IN
     ('raw_measurement', 'derived_measurement', 'estimate', 'label', 'correction') THEN
    RAISE EXCEPTION 'gobbo line 3: factKind must be one of raw_measurement, derived_measurement, estimate, label, correction';
  END IF;
  IF source IS NULL THEN
    RAISE EXCEPTION 'gobbo line 3: source is required';
  END IF;
  IF position_error IS NOT NULL THEN
    PERFORM gobbo.error_radius_pm(position_error);
    pos := gobbo.js_number(position_error);
  END IF;
  IF point_error IS NOT NULL AND (point_error = 'NaN'::float8 OR point_error = 'Infinity'::float8 OR point_error < 0) THEN
    RAISE EXCEPTION 'gobbo line 3: pointError must be finite and 0 or greater';
  END IF;
  RETURN 'stampv:3'
    || E'\n' || gobbo._field_line('datumId', 'gobbo:v1')
    || E'\n' || gobbo._field_line('epoch', '3')
    || E'\n' || gobbo._shared_lines_3(path_int, depth, temporal_ms, assignment, metric, point)
    || E'\n' || gobbo._field_line('pointValue', gobbo._text_3('pointValue', point_value))
    || E'\n' || gobbo._field_line('lat', gobbo._number_3('lat', lat))
    || E'\n' || gobbo._field_line('lon', gobbo._number_3('lon', lon))
    || E'\n' || gobbo._field_line('alt', gobbo._number_3('alt', alt))
    || E'\n' || gobbo._field_line('latText', gobbo._text_3('latText', lat_text))
    || E'\n' || gobbo._field_line('lonText', gobbo._text_3('lonText', lon_text))
    || E'\n' || gobbo._field_line('altText', gobbo._text_3('altText', alt_text))
    || E'\n' || gobbo._field_line('positionError', pos)
    || E'\n' || gobbo._field_line('pointError', gobbo._number_3('pointError', point_error))
    || E'\n' || gobbo._field_line('factKind', fact_kind)
    || E'\n' || gobbo._field_line('source', gobbo._text_3('source', source))
    || E'\n' || gobbo._field_line('createdAt', gobbo._check_time_3('createdAt', created_at_ms));
END $$;

-- The record ID: SHA-256 of the stampv:3 canonical string (6.4).
CREATE OR REPLACE FUNCTION gobbo.stamp3_id(
  path_int numeric, depth integer, temporal_ms numeric,
  assignment text, metric text, point text, source text, created_at_ms numeric,
  fact_kind text,
  position_error double precision DEFAULT NULL, point_value text DEFAULT NULL,
  lat double precision DEFAULT NULL, lon double precision DEFAULT NULL,
  alt double precision DEFAULT NULL,
  lat_text text DEFAULT NULL, lon_text text DEFAULT NULL, alt_text text DEFAULT NULL,
  point_error double precision DEFAULT NULL)
RETURNS text
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS
$$ SELECT encode(sha256(convert_to(gobbo.stamp3_canonical(
     path_int, depth, temporal_ms, assignment, metric, point, source, created_at_ms, fact_kind,
     position_error, point_value, lat, lon, alt, lat_text, lon_text, alt_text, point_error), 'UTF8')), 'hex') $$;

-- The STAMP vector of a record of the exactitude line (spec section 10):
-- the stampvec:1 vector unchanged. The record must be valid for the record
-- ID first. Index 7 is the time in milliseconds and index 8 is 0; a position
-- error that is not stated stays not stated (index 14 is 0).
CREATE OR REPLACE FUNCTION gobbo.stamp3_vector(
  path_int numeric, depth integer, temporal_ms numeric,
  assignment text, metric text, point text, source text, created_at_ms numeric,
  fact_kind text,
  position_error double precision DEFAULT NULL, point_value text DEFAULT NULL,
  lat double precision DEFAULT NULL, lon double precision DEFAULT NULL,
  alt double precision DEFAULT NULL,
  lat_text text DEFAULT NULL, lon_text text DEFAULT NULL, alt_text text DEFAULT NULL,
  point_error double precision DEFAULT NULL)
RETURNS double precision[]
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
BEGIN
  PERFORM gobbo.stamp3_canonical(
    path_int, depth, temporal_ms, assignment, metric, point, source, created_at_ms, fact_kind,
    position_error, point_value, lat, lon, alt, lat_text, lon_text, alt_text, point_error);
  -- 27 digits: read by stampvec:1 as femtoseconds, so index 7 is the
  -- milliseconds and index 8 is 0 for every time of this line.
  RETURN gobbo.stamp_vector(
    path_int, depth, lpad(trunc(temporal_ms)::text, 15, '0') || '000000000000',
    assignment, metric, point, trunc(created_at_ms)::bigint, source, fact_kind, point_value,
    lat, lon, alt, NULL, point_error, position_error);
END $$;

-- The factv:1 canonical string (section 7) and the fact ID: the same for
-- every record of the same fact.
CREATE OR REPLACE FUNCTION gobbo.fact_canonical(
  path_int numeric, depth integer, temporal_ms numeric, assignment text, metric text, point text)
RETURNS text
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS
$$ SELECT 'factv:1' || E'\n' || gobbo._field_line('datumId', 'gobbo:v1')
     || E'\n' || gobbo._shared_lines_3(path_int, depth, temporal_ms, assignment, metric, point) $$;

CREATE OR REPLACE FUNCTION gobbo.fact_id(
  path_int numeric, depth integer, temporal_ms numeric, assignment text, metric text, point text)
RETURNS text
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS
$$ SELECT encode(sha256(convert_to(gobbo.fact_canonical(
     path_int, depth, temporal_ms, assignment, metric, point), 'UTF8')), 'hex') $$;

CREATE OR REPLACE FUNCTION gobbo._check_digits_3(path_int numeric, depth integer) RETURNS text
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS
$$ SELECT lpad((98 - mod((lpad(depth::text, 2, '0') || path_int::text)::numeric * 100, 97))::text, 2, '0') $$;

-- The written address gv1:<depth>:<pathInt>:<check> (section 8).
CREATE OR REPLACE FUNCTION gobbo.format_address(path_int numeric, depth integer) RETURNS text
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  p numeric := gobbo._check_address_3(path_int, depth);
BEGIN
  RETURN 'gv1:' || depth::text || ':' || p::text || ':' || gobbo._check_digits_3(p, depth);
END $$;

-- Reads a written address back; anything invalid is refused.
CREATE OR REPLACE FUNCTION gobbo.parse_address(t text, OUT path_int numeric, OUT depth_out integer)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  parts text[];
  d text; p text; c text;
BEGIN
  parts := string_to_array(t, ':');
  IF t IS NULL OR array_length(parts, 1) IS DISTINCT FROM 4 OR parts[1] <> 'gv1' THEN
    RAISE EXCEPTION 'gobbo line 3: not a written Gobbo Voxel address';
  END IF;
  d := parts[2]; p := parts[3]; c := parts[4];
  IF d = '' OR p = '' OR translate(d || p || c, '0123456789', '') <> ''
     OR octet_length(d) > 2 OR octet_length(c) <> 2
     OR (octet_length(d) > 1 AND left(d, 1) = '0') OR (octet_length(p) > 1 AND left(p, 1) = '0') THEN
    RAISE EXCEPTION 'gobbo line 3: not a written Gobbo Voxel address';
  END IF;
  depth_out := d::integer;
  path_int := gobbo._check_address_3(p::numeric, depth_out);
  IF c <> gobbo._check_digits_3(path_int, depth_out) THEN
    RAISE EXCEPTION 'gobbo line 3: the check digits of the address do not match';
  END IF;
END $$;

-- ---------------------------------------------------------------------------
-- The size line (spec/STAMP_LINE_4.md): identity epoch 4, stampv:4, factv:2
-- and stampvec:2. The Gobbo Voxel is the stated position at the size the
-- stated error calls for; every cell can enter as letters; time is a nested
-- UTC cell; text is kept exactly as written. Nothing above changes. Every
-- function gives the one answer the standard defines or raises an error;
-- none substitutes a default.
--
-- A table here is the database's own table: one call of gobbo.make_record_4
-- for every value cell (spec section 12).
-- ---------------------------------------------------------------------------

-- 10^n as an exact whole number.
CREATE OR REPLACE FUNCTION gobbo._pow10(n integer) RETURNS numeric
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS
$$ SELECT ('1' || repeat('0', n))::numeric $$;

-- A number written as decimal text, at the 10^30 scale (3.1).
CREATE OR REPLACE FUNCTION gobbo.decimal_fx(t text) RETURNS numeric
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  s text := btrim(coalesce(t, ''), ' ');
  m text[];
  frac text;
  digits text;
  e integer := 0;
  shift integer;
  unscaled numeric;
  mag numeric;
BEGIN
  IF length(s) BETWEEN 1 AND 64 THEN
    m := regexp_match(s, '^([+-]?)(?:([0-9]+)\.?([0-9]*)|\.([0-9]+))(?:[eE]([+-]?[0-9]+))?$');
  END IF;
  IF m IS NULL THEN
    RAISE EXCEPTION 'gobbo line 4: not a decimal number as this line reads it';
  END IF;
  frac := coalesce(m[4], m[3], '');
  IF m[5] IS NOT NULL THEN
    digits := ltrim(ltrim(m[5], '+-'), '0');
    IF length(digits) > 2 THEN
      RAISE EXCEPTION 'gobbo line 4: the exponent of a decimal text must be from -99 to 99';
    END IF;
    e := ('0' || digits)::integer * CASE WHEN left(m[5], 1) = '-' THEN -1 ELSE 1 END;
  END IF;
  unscaled := (coalesce(m[2], '') || frac)::numeric;
  shift := e - length(frac) + 30;
  IF shift >= 0 THEN
    mag := unscaled * gobbo._pow10(shift);
  ELSE
    mag := gobbo._round_div(unscaled, gobbo._pow10(-shift));
  END IF;
  RETURN CASE WHEN m[1] = '-' THEN -mag ELSE mag END;
END $$;

-- The float8 nearest to fx / 10^30, ties to even, by whole numbers (3.2).
-- The mantissa and the exponent come from whole-number division; the float8
-- is then put together from exact powers of two. No text is read as a number.
CREATE OR REPLACE FUNCTION gobbo.float8_from_fx(fx numeric) RETURNS double precision
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE AS $$
DECLARE
  one_fx CONSTANT numeric := 1000000000000000000000000000000;
  top CONSTANT numeric := 9007199254740992;
  low CONSTANT numeric := 4503599627370496;
  n numeric;
  e integer;
  num numeric;
  den numeric;
  m numeric;
  rem numeric;
  r double precision;
  b double precision;
  k integer;
BEGIN
  IF fx = 'NaN'::numeric OR fx <> trunc(fx) THEN
    RAISE EXCEPTION 'gobbo line 4: a value at the 10^30 scale must be a whole number';
  END IF;
  n := trunc(abs(fx));
  IF n = 0 THEN
    RETURN 0;
  END IF;
  -- A first guess from the count of digits; the loop settles it.
  e := floor((length(n::text) - 31) * 3.3219280948873623)::integer - 52;
  LOOP
    IF e >= 0 THEN
      num := n;
      den := one_fx * gobbo._pow2(e);
    ELSE
      num := n * gobbo._pow2(-e);
      den := one_fx;
    END IF;
    m := div(num, den);
    rem := num - m * den;
    IF m >= top THEN
      e := e + 1;
    ELSIF m < low THEN
      e := e - 1;
    ELSE
      EXIT;
    END IF;
  END LOOP;
  IF 2 * rem > den OR (2 * rem = den AND m % 2 = 1) THEN
    m := m + 1;
  END IF;
  IF m = top THEN
    m := low;
    e := e + 1;
  END IF;
  -- m is below 2^53 and every factor is a power of two, so each step is exact.
  r := m::float8;
  b := CASE WHEN e < 0 THEN 0.5 ELSE 2 END;
  k := abs(e);
  WHILE k > 0 LOOP
    IF k % 2 = 1 THEN
      r := r * b;
    END IF;
    k := k / 2;
    IF k > 0 THEN
      b := b * b;
    END IF;
  END LOOP;
  RETURN CASE WHEN fx < 0 THEN -r ELSE r END;
END $$;

-- The float8 of a decimal text (3.2).
CREATE OR REPLACE FUNCTION gobbo.decimal_float8(t text) RETURNS double precision
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS
$$ SELECT gobbo.float8_from_fx(gobbo.decimal_fx(t)) $$;

-- Deepest depth whose Gobbo Voxel edge is at least the width of the error (4.2).
CREATE OR REPLACE FUNCTION gobbo.size_depth(r_pm numeric) RETURNS integer
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  root CONSTANT numeric := 1000000000000000000000;
  d integer := 0;
BEGIN
  IF r_pm IS NULL OR r_pm = 'NaN'::numeric OR r_pm <> trunc(r_pm) OR r_pm < 1 THEN
    RAISE EXCEPTION 'gobbo line 4: error radius must be at least one picometre';
  END IF;
  WHILE d < 60 AND 2 * r_pm * gobbo._pow2(d + 1) <= root LOOP
    d := d + 1;
  END LOOP;
  RETURN d;
END $$;

-- The depth of a stated error in metres; NULL means not stated: depth 60.
CREATE OR REPLACE FUNCTION gobbo._depth_4(error_m double precision) RETURNS integer
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
BEGIN
  IF error_m IS NULL THEN
    RETURN 60;
  END IF;
  RETURN gobbo.size_depth(gobbo.error_radius_pm(error_m));
END $$;

-- A position given as numbers to Gobbo grid picometres. A NULL height means
-- the height is not stated: the point on the ellipsoid.
CREATE OR REPLACE FUNCTION gobbo._grid_numbers_4(
  lat double precision, lon double precision, alt double precision,
  OUT gx numeric, OUT gy numeric, OUT gz numeric)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  e record;
BEGIN
  IF lat IS NULL OR lon IS NULL
     OR alt = 'NaN'::float8 OR alt = 'Infinity'::float8 OR alt = '-Infinity'::float8 THEN
    RAISE EXCEPTION 'gobbo line 4: latitude, longitude and height must be finite numbers';
  END IF;
  -- NaN sorts above every number here, so it is refused by the range checks.
  IF lat < -90 OR lat > 90 THEN
    RAISE EXCEPTION 'gobbo line 4: latitude must be from -90 to 90';
  END IF;
  IF lon < -180 OR lon > 180 THEN
    RAISE EXCEPTION 'gobbo line 4: longitude must be from -180 to 180';
  END IF;
  SELECT * INTO e FROM gobbo.lla_to_ecef_pm(lat, lon, coalesce(alt, 0));
  gx := gobbo._g_pm(e.x_pm); gy := gobbo._g_pm(e.y_pm); gz := gobbo._g_pm(e.z_pm);
END $$;

-- A position given as letters to Gobbo grid picometres. A NULL height means
-- the height is not stated: the point on the ellipsoid.
CREATE OR REPLACE FUNCTION gobbo._grid_text_4(
  lat_text text, lon_text text, alt_text text,
  OUT gx numeric, OUT gy numeric, OUT gz numeric)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  fx CONSTANT numeric := 1000000000000000000000000000000;
  per_pm CONSTANT numeric := 1000000000000000000;
  lat_fx numeric := gobbo.decimal_fx(lat_text);
  lon_fx numeric := gobbo.decimal_fx(lon_text);
  alt_fx numeric := 0;
  t record;
BEGIN
  IF alt_text IS NOT NULL THEN
    alt_fx := gobbo.decimal_fx(alt_text);
  END IF;
  IF abs(lat_fx) > 90 * fx THEN
    RAISE EXCEPTION 'gobbo line 4: latitude must be from -90 to 90';
  END IF;
  IF abs(lon_fx) > 180 * fx THEN
    RAISE EXCEPTION 'gobbo line 4: longitude must be from -180 to 180';
  END IF;
  -- Nothing farther than the datum edge from the ellipsoid can be inside the datum.
  IF abs(alt_fx) > 1000000000 * fx THEN
    RAISE EXCEPTION 'gobbo line 4: the position is outside the datum';
  END IF;
  SELECT * INTO t FROM gobbo._lla_fx_trace(lat_fx, lon_fx, alt_fx);
  gx := gobbo._g_pm(gobbo._round_div(t.x_fx, per_pm));
  gy := gobbo._g_pm(gobbo._round_div(t.y_fx, per_pm));
  gz := gobbo._g_pm(gobbo._round_div(t.z_fx, per_pm));
END $$;

-- The Gobbo Voxel of a position given as numbers: the stated position at the
-- size the stated error calls for. A NULL alt means the height is not stated;
-- a NULL error_m means the error is not stated (read as exact, depth 60).
CREATE OR REPLACE FUNCTION gobbo.voxel_for_error_4(
  lat double precision, lon double precision, alt double precision DEFAULT NULL,
  error_m double precision DEFAULT NULL,
  OUT path_int numeric, OUT depth_out integer)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  g record;
BEGIN
  SELECT * INTO g FROM gobbo._grid_numbers_4(lat, lon, alt);
  depth_out := gobbo._depth_4(error_m);
  path_int := gobbo._path_from_cell(
    gobbo._axis_index(g.gx, depth_out), gobbo._axis_index(g.gy, depth_out),
    gobbo._axis_index(g.gz, depth_out), depth_out);
END $$;

-- The Gobbo Voxel of a position given as letters. A NULL height or error
-- means "not stated".
CREATE OR REPLACE FUNCTION gobbo.voxel_for_text(
  lat_text text, lon_text text, alt_text text DEFAULT NULL, error_text text DEFAULT NULL,
  OUT path_int numeric, OUT depth_out integer)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  g record;
BEGIN
  SELECT * INTO g FROM gobbo._grid_text_4(lat_text, lon_text, alt_text);
  IF error_text IS NULL THEN
    depth_out := 60;
  ELSE
    depth_out := gobbo._depth_4(gobbo.decimal_float8(error_text));
  END IF;
  path_int := gobbo._path_from_cell(
    gobbo._axis_index(g.gx, depth_out), gobbo._axis_index(g.gy, depth_out),
    gobbo._axis_index(g.gz, depth_out), depth_out);
END $$;

-- The time cell a text names; anything else is refused (5.1). level is 1 year,
-- 2 month, 3 day, 4 hour, 5 minute, 6 second, 6 + n for n decimals of a
-- second. start_fs and end_fs are femtoseconds from 1970-01-01T00:00:00 UTC.
CREATE OR REPLACE FUNCTION gobbo.time_cell(
  t text, OUT canonical text, OUT level integer, OUT start_fs numeric, OUT end_fs numeric)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  fs CONSTANT numeric := 1000000000000000;
  day_fs CONSTANT numeric := 86400 * fs;
  m text[];
  y bigint; mo bigint; d bigint; h bigint; mi bigint; s bigint;
  frac text;
  dim bigint;
BEGIN
  IF t IS NOT NULL THEN
    m := regexp_match(t, '^([0-9]{4})(?:-([0-9]{2})(?:-([0-9]{2})(?:[T ]([0-9]{2})(?::([0-9]{2})(?::([0-9]{2})(?:\.([0-9]{1,15}))?)?)?(Z)?)?)?)?$');
  END IF;
  IF m IS NULL THEN
    RAISE EXCEPTION 'gobbo line 4: not a time as this line reads it';
  END IF;
  y := m[1]::bigint;
  mo := coalesce(m[2], '1')::bigint;
  d := coalesce(m[3], '1')::bigint;
  h := coalesce(m[4], '0')::bigint;
  mi := coalesce(m[5], '0')::bigint;
  s := coalesce(m[6], '0')::bigint;
  frac := m[7];
  dim := CASE WHEN mo = 2 THEN CASE WHEN y % 4 = 0 AND (y % 100 <> 0 OR y % 400 = 0) THEN 29 ELSE 28 END
              WHEN mo IN (4, 6, 9, 11) THEN 30
              ELSE 31 END;
  IF mo < 1 OR mo > 12 OR d < 1 OR d > dim OR h > 23 OR mi > 59 OR s > 59 THEN
    RAISE EXCEPTION 'gobbo line 4: not a time as this line reads it';
  END IF;
  level := 1 + (m[2] IS NOT NULL)::integer + (m[3] IS NOT NULL)::integer + (m[4] IS NOT NULL)::integer
             + (m[5] IS NOT NULL)::integer + (m[6] IS NOT NULL)::integer + coalesce(length(frac), 0);
  start_fs := (gobbo._days_from_civil(y, mo, d)::numeric * 86400 + h * 3600 + mi * 60 + s) * fs;
  IF frac IS NOT NULL THEN
    start_fs := start_fs + frac::numeric * gobbo._pow10(15 - length(frac));
  END IF;
  IF level = 1 THEN
    end_fs := gobbo._days_from_civil(y + 1, 1, 1) * day_fs;
  ELSIF level = 2 THEN
    end_fs := (CASE WHEN mo = 12 THEN gobbo._days_from_civil(y + 1, 1, 1)
                    ELSE gobbo._days_from_civil(y, mo + 1, 1) END) * day_fs;
  ELSIF level = 3 THEN
    end_fs := start_fs + day_fs;
  ELSIF level = 4 THEN
    end_fs := start_fs + 3600 * fs;
  ELSIF level = 5 THEN
    end_fs := start_fs + 60 * fs;
  ELSE
    end_fs := start_fs + gobbo._pow10(15 - (level - 6));
  END IF;
  canonical := m[1] || coalesce('-' || m[2], '') || coalesce('-' || m[3], '') || coalesce('T' || m[4], '')
    || coalesce(':' || m[5], '') || coalesce(':' || m[6], '') || coalesce('.' || frac, '');
END $$;

-- The time cell (its canonical text) of a Unix count in a stated unit:
-- s, ms, us, ns or fs (5.3).
CREATE OR REPLACE FUNCTION gobbo.time_cell_from_unix(count numeric, unit text) RETURNS text
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  n integer := CASE unit WHEN 's' THEN 0 WHEN 'ms' THEN 3 WHEN 'us' THEN 6 WHEN 'ns' THEN 9 WHEN 'fs' THEN 15 END;
  scale numeric;
  seconds numeric;
  frac numeric;
  days numeric;
  sod bigint;
  c record;
  txt text;
BEGIN
  IF n IS NULL THEN
    RAISE EXCEPTION 'gobbo line 4: the unit of a Unix count must be s, ms, us, ns or fs';
  END IF;
  IF count IS NULL OR count = 'NaN'::numeric OR count <> trunc(count) THEN
    RAISE EXCEPTION 'gobbo line 4: a Unix count must be a whole number';
  END IF;
  scale := gobbo._pow10(n);
  seconds := gobbo._floor_div(trunc(count), scale);
  frac := trunc(count) - seconds * scale;
  days := gobbo._floor_div(seconds, 86400::numeric);
  IF days < -800000 OR days > 3000000 THEN
    RAISE EXCEPTION 'gobbo line 4: the year of a time must be from 0000 to 9999';
  END IF;
  sod := (seconds - days * 86400)::bigint;
  SELECT * INTO c FROM gobbo._civil_from_days(days::bigint);
  IF c.y < 0 OR c.y > 9999 THEN
    RAISE EXCEPTION 'gobbo line 4: the year of a time must be from 0000 to 9999';
  END IF;
  txt := lpad(c.y::text, 4, '0') || '-' || lpad(c.m::text, 2, '0') || '-' || lpad(c.d::text, 2, '0')
    || 'T' || lpad((sod / 3600)::text, 2, '0') || ':' || lpad((sod % 3600 / 60)::text, 2, '0')
    || ':' || lpad((sod % 60)::text, 2, '0');
  IF n > 0 THEN
    txt := txt || '.' || lpad(frac::text, n, '0');
  END IF;
  RETURN (gobbo.time_cell(txt)).canonical;
END $$;

-- Whether time cell A contains time cell B (5.4).
CREATE OR REPLACE FUNCTION gobbo.time_contains(a text, b text) RETURNS boolean
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS
$$ SELECT ca.start_fs <= cb.start_fs AND cb.end_fs <= ca.end_fs
     FROM gobbo.time_cell(a) ca, gobbo.time_cell(b) cb $$;

-- Text exactly as written (6.2): no control character, nothing changed. A
-- text value in a UTF-8 database is always well-formed.
CREATE OR REPLACE FUNCTION gobbo._text_4(field text, value text) RETURNS text
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  v text := coalesce(value, '');
BEGIN
  IF v ~ '[\x01-\x1F\x7F]' THEN
    RAISE EXCEPTION 'gobbo line 4: % holds a control character', field;
  END IF;
  RETURN v;
END $$;

CREATE OR REPLACE FUNCTION gobbo._shared_lines_4(
  path_int numeric, depth integer, temporal text, assignment text, metric text, point text)
RETURNS text
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
BEGIN
  IF assignment IS NULL OR metric IS NULL OR point IS NULL THEN
    RAISE EXCEPTION 'gobbo line 4: assignment, metric and point are required';
  END IF;
  RETURN gobbo._field_line('pathInt', gobbo._check_address_3(path_int, depth)::text)
    || E'\n' || gobbo._field_line('depth', depth::text)
    || E'\n' || gobbo._field_line('temporal', (gobbo.time_cell(temporal)).canonical)
    || E'\n' || gobbo._field_line('assignment', gobbo._text_4('assignment', assignment))
    || E'\n' || gobbo._field_line('metric', gobbo._text_4('metric', metric))
    || E'\n' || gobbo._field_line('point', gobbo._text_4('point', point));
END $$;

-- The stampv:4 canonical string (6.1). temporal is a time cell as text.
-- position_error NULL means "not stated"; alt NULL means the height is not
-- stated.
CREATE OR REPLACE FUNCTION gobbo.stamp4_canonical(
  path_int numeric, depth integer, temporal text,
  assignment text, metric text, point text, source text, created_at_ms numeric,
  fact_kind text,
  position_error double precision DEFAULT NULL, point_value text DEFAULT NULL,
  lat double precision DEFAULT NULL, lon double precision DEFAULT NULL,
  alt double precision DEFAULT NULL,
  lat_text text DEFAULT NULL, lon_text text DEFAULT NULL, alt_text text DEFAULT NULL,
  point_error double precision DEFAULT NULL)
RETURNS text
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  pos text := 'not stated';
BEGIN
  IF fact_kind IS NULL OR fact_kind NOT IN
     ('raw_measurement', 'derived_measurement', 'estimate', 'label', 'correction') THEN
    RAISE EXCEPTION 'gobbo line 4: factKind must be one of raw_measurement, derived_measurement, estimate, label, correction';
  END IF;
  IF source IS NULL THEN
    RAISE EXCEPTION 'gobbo line 4: source is required';
  END IF;
  IF position_error IS NOT NULL THEN
    PERFORM gobbo.error_radius_pm(position_error);
    pos := gobbo.js_number(position_error);
  END IF;
  IF point_error IS NOT NULL AND (point_error = 'NaN'::float8 OR point_error = 'Infinity'::float8 OR point_error < 0) THEN
    RAISE EXCEPTION 'gobbo line 4: pointError must be finite and 0 or greater';
  END IF;
  RETURN 'stampv:4'
    || E'\n' || gobbo._field_line('datumId', 'gobbo:v1')
    || E'\n' || gobbo._field_line('epoch', '4')
    || E'\n' || gobbo._shared_lines_4(path_int, depth, temporal, assignment, metric, point)
    || E'\n' || gobbo._field_line('pointValue', gobbo._text_4('pointValue', point_value))
    || E'\n' || gobbo._field_line('lat', gobbo._number_3('lat', lat))
    || E'\n' || gobbo._field_line('lon', gobbo._number_3('lon', lon))
    || E'\n' || gobbo._field_line('alt', gobbo._number_3('alt', alt))
    || E'\n' || gobbo._field_line('latText', gobbo._text_4('latText', lat_text))
    || E'\n' || gobbo._field_line('lonText', gobbo._text_4('lonText', lon_text))
    || E'\n' || gobbo._field_line('altText', gobbo._text_4('altText', alt_text))
    || E'\n' || gobbo._field_line('positionError', pos)
    || E'\n' || gobbo._field_line('pointError', gobbo._number_3('pointError', point_error))
    || E'\n' || gobbo._field_line('factKind', fact_kind)
    || E'\n' || gobbo._field_line('source', gobbo._text_4('source', source))
    || E'\n' || gobbo._field_line('createdAt', gobbo._check_time_3('createdAt', created_at_ms));
END $$;

-- The record ID: SHA-256 of the stampv:4 canonical string (6.4).
CREATE OR REPLACE FUNCTION gobbo.stamp4_id(
  path_int numeric, depth integer, temporal text,
  assignment text, metric text, point text, source text, created_at_ms numeric,
  fact_kind text,
  position_error double precision DEFAULT NULL, point_value text DEFAULT NULL,
  lat double precision DEFAULT NULL, lon double precision DEFAULT NULL,
  alt double precision DEFAULT NULL,
  lat_text text DEFAULT NULL, lon_text text DEFAULT NULL, alt_text text DEFAULT NULL,
  point_error double precision DEFAULT NULL)
RETURNS text
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS
$$ SELECT encode(sha256(convert_to(gobbo.stamp4_canonical(
     path_int, depth, temporal, assignment, metric, point, source, created_at_ms, fact_kind,
     position_error, point_value, lat, lon, alt, lat_text, lon_text, alt_text, point_error), 'UTF8')), 'hex') $$;

-- The factv:2 canonical string (section 7) and the fact ID: the same for
-- every record of the same fact.
CREATE OR REPLACE FUNCTION gobbo.fact2_canonical(
  path_int numeric, depth integer, temporal text, assignment text, metric text, point text)
RETURNS text
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS
$$ SELECT 'factv:2' || E'\n' || gobbo._field_line('datumId', 'gobbo:v1')
     || E'\n' || gobbo._shared_lines_4(path_int, depth, temporal, assignment, metric, point) $$;

CREATE OR REPLACE FUNCTION gobbo.fact2_id(
  path_int numeric, depth integer, temporal text, assignment text, metric text, point text)
RETURNS text
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS
$$ SELECT encode(sha256(convert_to(gobbo.fact2_canonical(
     path_int, depth, temporal, assignment, metric, point), 'UTF8')), 'hex') $$;

-- The STAMP vector of a record of the size line (stampvec:2, section 10): the
-- stampvec:1 vector with the time read from the time cell (indices 7, 8 and
-- 27) and the letters hashed exactly as written. The record must be valid
-- for the record ID first.
CREATE OR REPLACE FUNCTION gobbo.stamp4_vector(
  path_int numeric, depth integer, temporal text,
  assignment text, metric text, point text, source text, created_at_ms numeric,
  fact_kind text,
  position_error double precision DEFAULT NULL, point_value text DEFAULT NULL,
  lat double precision DEFAULT NULL, lon double precision DEFAULT NULL,
  alt double precision DEFAULT NULL,
  lat_text text DEFAULT NULL, lon_text text DEFAULT NULL, alt_text text DEFAULT NULL,
  point_error double precision DEFAULT NULL)
RETURNS double precision[]
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  per_ms CONSTANT numeric := 1000000000000;
  c record;
  vec double precision[];
  start_ms numeric;
BEGIN
  PERFORM gobbo.stamp4_canonical(
    path_int, depth, temporal, assignment, metric, point, source, created_at_ms, fact_kind,
    position_error, point_value, lat, lon, alt, lat_text, lon_text, alt_text, point_error);
  SELECT * INTO c FROM gobbo.time_cell(temporal);
  vec := gobbo._stamp_vector_any(
    path_int, depth, '0', assignment, metric, point, trunc(created_at_ms)::bigint, source, fact_kind,
    point_value, lat, lon, alt, NULL, point_error, position_error, true);
  start_ms := gobbo._floor_div(c.start_fs, per_ms);
  vec[8] := start_ms::float8;
  vec[9] := (c.start_fs - start_ms * per_ms)::float8;
  vec[28] := c.level;
  RETURN vec;
END $$;

-- Compare two Gobbo Voxels by whole numbers (section 11). relation is same,
-- a_holds_b, b_holds_a or apart: two records in the same Gobbo Voxel are at
-- the same location. Otherwise the distance is centre to centre, and each
-- edge says how far a fact may sit from its centre. Nothing else is worked
-- out here. All three lengths are whole picometres, rounded down.
CREATE OR REPLACE FUNCTION gobbo.compare_voxels(
  path_a numeric, depth_a integer, path_b numeric, depth_b integer,
  OUT relation text, OUT centre_pm numeric, OUT edge_a_pm numeric, OUT edge_b_pm numeric)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  root CONSTANT numeric := 1000000000000000000000;
  a_holds boolean := gobbo.voxel_contains(path_a, depth_a, path_b, depth_b);
  b_holds boolean := gobbo.voxel_contains(path_b, depth_b, path_a, depth_a);
  ca record;
  cb record;
  ua numeric := gobbo._pow2(60 - depth_a);
  ub numeric := gobbo._pow2(60 - depth_b);
  dx numeric; dy numeric; dz numeric;
BEGIN
  relation := CASE WHEN a_holds AND b_holds THEN 'same' WHEN a_holds THEN 'a_holds_b'
                   WHEN b_holds THEN 'b_holds_a' ELSE 'apart' END;
  SELECT * INTO ca FROM gobbo._cell_from_path(path_a, depth_a);
  SELECT * INTO cb FROM gobbo._cell_from_path(path_b, depth_b);
  dx := (2 * cb.ix::numeric + 1) * ub - (2 * ca.ix::numeric + 1) * ua;
  dy := (2 * cb.iy::numeric + 1) * ub - (2 * ca.iy::numeric + 1) * ua;
  dz := (2 * cb.iz::numeric + 1) * ub - (2 * ca.iz::numeric + 1) * ua;
  centre_pm := gobbo._isqrt(div((dx * dx + dy * dy + dz * dz) * root * root, gobbo._pow2(122)));
  edge_a_pm := div(root, gobbo._pow2(depth_a));
  edge_b_pm := div(root, gobbo._pow2(depth_b));
END $$;

-- The level table (spec/LEVELS.md): for one level from 0 to 60, the edge of
-- the Gobbo Voxel in whole picometres (rounded down) and the fewest written
-- digits of a latitude or longitude that reach it. dms_unit is the smallest
-- unit that must be written in degrees, minutes and seconds (degree, minute
-- or second) and dms_decimals its decimals; dm_unit and dm_decimals are the
-- same for degrees and decimal minutes; dd_decimals is the decimals of a
-- degree; height_decimals is the decimals of a metre. Whole numbers only.
-- The level of a record comes from its stated error, never from its digits.
CREATE OR REPLACE FUNCTION gobbo._level_decimals(width numeric, unit_edges numeric) RETURNS integer
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  n integer := 0;
  reach numeric := unit_edges;
BEGIN
  WHILE width > reach LOOP
    reach := reach * 10;
    n := n + 1;
  END LOOP;
  RETURN n;
END $$;

CREATE OR REPLACE FUNCTION gobbo.level_row(
  voxel_level integer,
  OUT level integer, OUT edge_pm numeric, OUT dms_unit text, OUT dms_decimals integer,
  OUT dm_unit text, OUT dm_decimals integer, OUT dd_decimals integer, OUT height_decimals integer)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  root CONSTANT numeric := 1000000000000000000000;
  degree_pm CONSTANT numeric := 111319490793273573;
  width numeric;
BEGIN
  IF voxel_level IS NULL OR voxel_level < 0 OR voxel_level > 60 THEN
    RAISE EXCEPTION 'gobbo levels: level must be a whole number from 0 to 60';
  END IF;
  width := degree_pm * gobbo._pow2(voxel_level);
  level := voxel_level;
  edge_pm := div(root, gobbo._pow2(voxel_level));
  dms_unit := 'degree';
  dms_decimals := 0;
  dm_unit := 'degree';
  dm_decimals := 0;
  IF width > root THEN
    dm_unit := 'minute';
    dm_decimals := gobbo._level_decimals(width, root * 60);
    IF width <= root * 60 THEN
      dms_unit := 'minute';
    ELSE
      dms_unit := 'second';
      dms_decimals := gobbo._level_decimals(width, root * 3600);
    END IF;
  END IF;
  dd_decimals := gobbo._level_decimals(width, root);
  height_decimals := gobbo._level_decimals(1000000000000::numeric * gobbo._pow2(voxel_level), root);
END $$;

-- All 61 rows of the level table, level 0 first.
CREATE OR REPLACE FUNCTION gobbo.level_table()
RETURNS TABLE (level integer, edge_pm numeric, dms_unit text, dms_decimals integer,
               dm_unit text, dm_decimals integer, dd_decimals integer, height_decimals integer)
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
  SELECT r.level, r.edge_pm, r.dms_unit, r.dms_decimals, r.dm_unit, r.dm_decimals, r.dd_decimals, r.height_decimals
    FROM generate_series(0, 60) AS l(n), LATERAL gobbo.level_row(l.n) AS r
   ORDER BY l.n
$$;

-- A record of the size line from what a producer states (section 9): one
-- cell of a table. The position is numbers (lat, lon and, when it is stated,
-- alt) or letters (lat_text, lon_text and, when it is stated, alt_text),
-- never both. The position error is a number or letters, or neither when
-- none was recorded. point is text as written.
CREATE OR REPLACE FUNCTION gobbo.make_record_4(
  time_text text, assignment text, metric text, point text, source text, created_at_ms numeric,
  fact_kind text,
  lat double precision DEFAULT NULL, lon double precision DEFAULT NULL,
  alt double precision DEFAULT NULL,
  lat_text text DEFAULT NULL, lon_text text DEFAULT NULL, alt_text text DEFAULT NULL,
  position_error double precision DEFAULT NULL, position_error_text text DEFAULT NULL,
  point_error double precision DEFAULT NULL, point_value text DEFAULT NULL,
  OUT path_int numeric, OUT depth_out integer, OUT temporal text,
  OUT lat_out double precision, OUT lon_out double precision, OUT alt_out double precision,
  OUT position_error_out double precision, OUT stamp_id text, OUT fact_id text, OUT address text)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  numbers boolean := lat IS NOT NULL OR lon IS NOT NULL OR alt IS NOT NULL;
  letters boolean := lat_text IS NOT NULL OR lon_text IS NOT NULL OR alt_text IS NOT NULL;
  g record;
BEGIN
  IF numbers = letters THEN
    RAISE EXCEPTION 'gobbo line 4: the position is given as numbers or as letters, one of the two';
  END IF;
  IF position_error IS NOT NULL AND position_error_text IS NOT NULL THEN
    RAISE EXCEPTION 'gobbo line 4: the position error is given as a number or as letters, not both';
  END IF;
  position_error_out := position_error;
  IF position_error_text IS NOT NULL THEN
    position_error_out := gobbo.decimal_float8(position_error_text);
  END IF;
  IF position_error_out IS NOT NULL THEN
    PERFORM gobbo.error_radius_pm(position_error_out);
  END IF;
  IF letters THEN
    IF lat_text IS NULL OR lon_text IS NULL THEN
      RAISE EXCEPTION 'gobbo line 4: latitude and longitude are both needed';
    END IF;
    SELECT * INTO g FROM gobbo._grid_text_4(lat_text, lon_text, alt_text);
    lat_out := gobbo.decimal_float8(lat_text);
    lon_out := gobbo.decimal_float8(lon_text);
    IF alt_text IS NOT NULL THEN
      alt_out := gobbo.decimal_float8(alt_text);
    END IF;
  ELSE
    IF lat IS NULL OR lon IS NULL THEN
      RAISE EXCEPTION 'gobbo line 4: latitude and longitude are both needed';
    END IF;
    SELECT * INTO g FROM gobbo._grid_numbers_4(lat, lon, alt);
    lat_out := lat; lon_out := lon; alt_out := alt;
  END IF;
  depth_out := gobbo._depth_4(position_error_out);
  path_int := gobbo._path_from_cell(
    gobbo._axis_index(g.gx, depth_out), gobbo._axis_index(g.gy, depth_out),
    gobbo._axis_index(g.gz, depth_out), depth_out);
  temporal := (gobbo.time_cell(time_text)).canonical;
  stamp_id := gobbo.stamp4_id(
    path_int, depth_out, temporal, assignment, metric, point, source, created_at_ms, fact_kind,
    position_error_out, point_value, lat_out, lon_out, alt_out, lat_text, lon_text, alt_text, point_error);
  fact_id := gobbo.fact2_id(path_int, depth_out, temporal, assignment, metric, point);
  address := gobbo.format_address(path_int, depth_out);
END $$;

-- ---------------------------------------------------------------------------
-- Directions by whole numbers (spec/DIRECTIONS.md)
--
-- The G-Line, the H-Plane and the N-Line of a place, the North, East, Down a
-- drone uses there, and the turns between them and Gobbo Azimuth and Gobbo
-- Tilt. Every value is a whole number: lengths are whole picometres (_pm), a
-- unit direction is three whole numbers in parts of 10^30, an angle is whole
-- picodegrees (_pdeg, 10^12 to the degree). kind is 'gobbo' (Down is the
-- G-Line, North is the N-Line; North and East span the H-Plane) or 'drone'
-- (Down is straight down through the WGS 84 ellipsoid, North is true north).
-- Every function gives the one answer the standard defines or raises an
-- exception. A NULL is refused, except a height that is not stated.
-- ---------------------------------------------------------------------------

-- A whole number no larger than lim, or refused. NaN sorts above every number
-- here, so the limit refuses it.
CREATE OR REPLACE FUNCTION gobbo._dir_whole(name text, v numeric, lim numeric) RETURNS numeric
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
BEGIN
  IF v IS NULL OR v <> trunc(v) OR abs(v) > lim THEN
    RAISE EXCEPTION 'gobbo directions: % must be a whole number in range', name;
  END IF;
  RETURN trunc(v);
END $$;

-- A displacement: each part and the whole length no more than 2 x 10^21 pm.
CREATE OR REPLACE FUNCTION gobbo._dir_lengths(a numeric, b numeric, c numeric) RETURNS void
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  lim CONSTANT numeric := 2000000000000000000000;
BEGIN
  PERFORM gobbo._dir_whole('a displacement', a, lim), gobbo._dir_whole('a displacement', b, lim),
          gobbo._dir_whole('a displacement', c, lim);
  IF a * a + b * b + c * c > lim * lim THEN
    RAISE EXCEPTION 'gobbo directions: the displacement is too long';
  END IF;
END $$;

-- true for 'drone', false for 'gobbo', anything else refused.
CREATE OR REPLACE FUNCTION gobbo._dir_drone(kind text) RETURNS boolean
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
BEGIN
  IF kind = 'gobbo' THEN
    RETURN false;
  ELSIF kind = 'drone' THEN
    RETURN true;
  END IF;
  RAISE EXCEPTION 'gobbo directions: the frame is ''gobbo'' or ''drone''';
END $$;

-- An angle in picodegrees from low to high, or refused.
CREATE OR REPLACE FUNCTION gobbo._dir_angle_in(name text, v numeric, low numeric, high numeric) RETURNS numeric
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
BEGIN
  IF v IS NULL OR v <> trunc(v) OR v < low OR v > high THEN
    RAISE EXCEPTION 'gobbo directions: % is out of range', name;
  END IF;
  RETURN trunc(v);
END $$;

-- A distance from 0 to 2 x 10^21 pm, or refused.
CREATE OR REPLACE FUNCTION gobbo._dir_distance(v numeric) RETURNS numeric
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
BEGIN
  IF v IS NULL OR v <> trunc(v) OR v < 0 OR v > 2000000000000000000000::numeric THEN
    RAISE EXCEPTION 'gobbo directions: distance is out of range';
  END IF;
  RETURN trunc(v);
END $$;

-- The direction of (a, b, c) at length 10^30, each part cut toward zero (section 4).
CREATE OR REPLACE FUNCTION gobbo._dir_unit(
  a numeric, b numeric, c numeric, OUT ux numeric, OUT uy numeric, OUT uz numeric)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  scale CONSTANT numeric := 1000000000000000000000000000000000000000000000000000000000000;
  m numeric := a * a + b * b + c * c;
BEGIN
  ux := sign(a) * gobbo._isqrt(div(a * a * scale, m));
  uy := sign(b) * gobbo._isqrt(div(b * b * scale, m));
  uz := sign(c) * gobbo._isqrt(div(c * c * scale, m));
END $$;

-- T(K) of section 3, with c1 = (x^2 + y^2) F^2 and c2 = G z^2 F.
CREATE OR REPLACE FUNCTION gobbo._dir_k_test(c1 numeric, c2 numeric, k numeric) RETURNS numeric
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  u numeric := 1000000000000000000000000000000::numeric + k;
  v numeric := 993305620009802586453218014333::numeric + k;
BEGIN
  u := u * u;
  v := v * v;
  RETURN c1 * v + c2 * u - 40680631590769000000000000000000000000::numeric * u * v;
END $$;

-- The whole number K that fixes straight down through the ellipsoid at the
-- point (section 3): the largest K above -G with T(K) >= 0. Refused on the
-- plane of the equator within about 42.7 km of the Earth's centre, where
-- straight down has no one answer.
CREATE OR REPLACE FUNCTION gobbo.ellipsoid_k(x_pm numeric, y_pm numeric, z_pm numeric) RETURNS numeric
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  fx CONSTANT numeric := 1000000000000000000000000000000;
  g CONSTANT numeric := 993305620009802586453218014333;
  a2 CONSTANT numeric := 40680631590769000000000000000000000000;
  lim CONSTANT numeric := 500000000000000000000;
  x numeric := gobbo._dir_whole('the point', x_pm, lim);
  y numeric := gobbo._dir_whole('the point', y_pm, lim);
  z numeric := gobbo._dir_whole('the point', z_pm, lim);
  p2 numeric := x * x + y * y;
  z2 numeric := z * z;
  c1 numeric := p2 * fx * fx;
  c2 numeric := g * z2 * fx;
  k numeric;
  t numeric;
  u numeric;
  v numeric;
  step numeric;
  d numeric := 1;
BEGIN
  k := greatest(gobbo._isqrt(div((p2 * fx + g * z2) * fx, a2)) - fx, gobbo._isqrt(div(c2, a2)) - g, 1 - g);
  t := gobbo._dir_k_test(c1, c2, k);
  IF t < 0 THEN
    RAISE EXCEPTION 'gobbo directions: straight down has no one answer this close to the Earth''s centre';
  END IF;
  LOOP
    u := fx + k;
    v := g + k;
    step := div(t * u * v, 2 * (c1 * v * v * v + c2 * u * u * u));
    EXIT WHEN step <= 0;
    k := k + step;
    t := gobbo._dir_k_test(c1, c2, k);
  END LOOP;
  WHILE gobbo._dir_k_test(c1, c2, k + d) >= 0 LOOP
    k := k + d;
    d := d * 2;
  END LOOP;
  WHILE d > 1 LOOP
    d := div(d, 2);
    IF gobbo._dir_k_test(c1, c2, k + d) >= 0 THEN
      k := k + d;
    END IF;
  END LOOP;
  RETURN k;
END $$;

-- The frame at a point already checked (sections 2 to 4).
CREATE OR REPLACE FUNCTION gobbo._dir_frame(
  x numeric, y numeric, z numeric, drone boolean,
  OUT north_x numeric, OUT north_y numeric, OUT north_z numeric,
  OUT east_x numeric, OUT east_y numeric, OUT east_z numeric,
  OUT down_x numeric, OUT down_y numeric, OUT down_z numeric)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  one CONSTANT numeric := 1000000000000000000000000000000;
  g CONSTANT numeric := 993305620009802586453218014333;
  wh numeric := 1;
  wv numeric := 1;
  k numeric;
  p2 numeric;
  s numeric;
  u record;
BEGIN
  north_x := 0; north_y := 0; north_z := 0;
  east_x := 0;  east_y := 0;  east_z := 0;
  down_x := 0;  down_y := 0;  down_z := 0;
  IF x = 0 AND y = 0 THEN
    IF z = 0 THEN
      IF drone THEN
        RAISE EXCEPTION 'gobbo directions: straight down has no one answer this close to the Earth''s centre';
      END IF;
      north_z := one; east_y := one; down_z := -one;
      RETURN;
    END IF;
    s := sign(z);
    north_y := s * one; east_x := one; down_z := -s * one;
    RETURN;
  END IF;
  IF drone THEN
    k := gobbo.ellipsoid_k(x, y, z);
    wh := g + k;
    wv := one + k;
  END IF;
  p2 := x * x + y * y;
  SELECT * INTO u FROM gobbo._dir_unit(-x * z * wv, -y * z * wv, p2 * wh);
  north_x := u.ux; north_y := u.uy; north_z := u.uz;
  SELECT * INTO u FROM gobbo._dir_unit(-y, x, 0);
  east_x := u.ux; east_y := u.uy; east_z := u.uz;
  SELECT * INTO u FROM gobbo._dir_unit(-x * wh, -y * wh, -z * wv);
  down_x := u.ux; down_y := u.uy; down_z := u.uz;
END $$;

-- North, East and Down at the point, as unit directions in parts of 10^30
-- (sections 2 to 4).
CREATE OR REPLACE FUNCTION gobbo.direction_frame(
  x_pm numeric, y_pm numeric, z_pm numeric, kind text,
  OUT north_x numeric, OUT north_y numeric, OUT north_z numeric,
  OUT east_x numeric, OUT east_y numeric, OUT east_z numeric,
  OUT down_x numeric, OUT down_y numeric, OUT down_z numeric)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  lim CONSTANT numeric := 500000000000000000000;
  f record;
BEGIN
  SELECT * INTO f FROM gobbo._dir_frame(
    gobbo._dir_whole('the point', x_pm, lim), gobbo._dir_whole('the point', y_pm, lim),
    gobbo._dir_whole('the point', z_pm, lim), gobbo._dir_drone(kind));
  north_x := f.north_x; north_y := f.north_y; north_z := f.north_z;
  east_x := f.east_x;   east_y := f.east_y;   east_z := f.east_z;
  down_x := f.down_x;   down_y := f.down_y;   down_z := f.down_z;
END $$;

-- A displacement from the point, given along the Earth's axes, as North,
-- East and Down (section 5).
CREATE OR REPLACE FUNCTION gobbo.to_ned(
  x_pm numeric, y_pm numeric, z_pm numeric, dx_pm numeric, dy_pm numeric, dz_pm numeric, kind text,
  OUT north_pm numeric, OUT east_pm numeric, OUT down_pm numeric)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  one CONSTANT numeric := 1000000000000000000000000000000;
  f record;
BEGIN
  PERFORM gobbo._dir_lengths(dx_pm, dy_pm, dz_pm);
  SELECT * INTO f FROM gobbo.direction_frame(x_pm, y_pm, z_pm, kind);
  north_pm := gobbo._round_div(f.north_x * dx_pm + f.north_y * dy_pm + f.north_z * dz_pm, one);
  east_pm := gobbo._round_div(f.east_x * dx_pm + f.east_y * dy_pm + f.east_z * dz_pm, one);
  down_pm := gobbo._round_div(f.down_x * dx_pm + f.down_y * dy_pm + f.down_z * dz_pm, one);
END $$;

-- A displacement given as North, East and Down at the point, along the
-- Earth's axes (section 5).
CREATE OR REPLACE FUNCTION gobbo.from_ned(
  x_pm numeric, y_pm numeric, z_pm numeric, north_pm numeric, east_pm numeric, down_pm numeric, kind text,
  OUT dx_pm numeric, OUT dy_pm numeric, OUT dz_pm numeric)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  one CONSTANT numeric := 1000000000000000000000000000000;
  f record;
BEGIN
  PERFORM gobbo._dir_lengths(north_pm, east_pm, down_pm);
  SELECT * INTO f FROM gobbo.direction_frame(x_pm, y_pm, z_pm, kind);
  dx_pm := gobbo._round_div(north_pm * f.north_x + east_pm * f.east_x + down_pm * f.down_x, one);
  dy_pm := gobbo._round_div(north_pm * f.north_y + east_pm * f.east_y + down_pm * f.down_y, one);
  dz_pm := gobbo._round_div(north_pm * f.north_z + east_pm * f.east_z + down_pm * f.down_z, one);
END $$;

-- The angle whose tangent is t / 10^30, for 0 <= t <= 10^30, in radians at
-- 10^30 (section 6.1).
CREATE OR REPLACE FUNCTION gobbo._dir_atan(t0 numeric) RETURNS numeric
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  fx CONSTANT numeric := 1000000000000000000000000000000;
  t numeric := t0;
  t2 numeric;
  pw numeric;
  total numeric;
  term numeric;
  k integer := 1;
BEGIN
  FOR i IN 1..3 LOOP
    t := gobbo._round_div(t * fx, fx + gobbo._isqrt(fx * fx + t * t));
  END LOOP;
  t2 := gobbo._round_div(t * t, fx);
  pw := t;
  total := t;
  LOOP
    pw := gobbo._round_div(pw * t2, fx);
    EXIT WHEN pw = 0;
    term := gobbo._round_div(pw, (2 * k + 1)::numeric);
    IF k % 2 = 1 THEN
      total := total - term;
    ELSE
      total := total + term;
    END IF;
    k := k + 1;
  END LOOP;
  RETURN 8 * total;
END $$;

-- The angle of the direction (x, y) from the x axis toward the y axis, -pi to
-- pi (section 6.2).
CREATE OR REPLACE FUNCTION gobbo._dir_angle(y numeric, x numeric) RETURNS numeric
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  fx CONSTANT numeric := 1000000000000000000000000000000;
  pi CONSTANT numeric := 3141592653589793238462643383280;
  half_pi CONSTANT numeric := 1570796326794896619231321691640;
  a numeric := abs(y);
  b numeric := abs(x);
  angle numeric;
BEGIN
  IF a <= b THEN
    angle := gobbo._dir_atan(gobbo._round_div(a * fx, b));
  ELSE
    angle := half_pi - gobbo._dir_atan(gobbo._round_div(b * fx, a));
  END IF;
  IF x < 0 THEN
    angle := pi - angle;
  END IF;
  RETURN CASE WHEN y < 0 THEN -angle ELSE angle END;
END $$;

-- The angle of the direction (x, sqrt(y2)) from the x axis, 0 to pi (section 6.2).
CREATE OR REPLACE FUNCTION gobbo._dir_angle_root(y2 numeric, x numeric) RETURNS numeric
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  scale CONSTANT numeric := 1000000000000000000000000000000000000000000000000000000000000;
  pi CONSTANT numeric := 3141592653589793238462643383280;
  half_pi CONSTANT numeric := 1570796326794896619231321691640;
  x2 numeric := x * x;
  angle numeric;
BEGIN
  IF y2 <= x2 THEN
    angle := gobbo._dir_atan(gobbo._isqrt(div(y2 * scale, x2)));
  ELSE
    angle := half_pi - gobbo._dir_atan(gobbo._isqrt(div(x2 * scale, y2)));
  END IF;
  RETURN CASE WHEN x < 0 THEN pi - angle ELSE angle END;
END $$;

-- Radians at 10^30 to picodegrees (section 6.3).
CREATE OR REPLACE FUNCTION gobbo._dir_pdeg(angle numeric) RETURNS numeric
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS
$$ SELECT gobbo._round_div(angle * 180000000000000::numeric, 3141592653589793238462643383280::numeric) $$;

-- Sine ('s') or cosine ('c') of an angle in picodegrees, at 10^30 (section 6.3).
CREATE OR REPLACE FUNCTION gobbo._dir_trig(pdeg numeric, which "char") RETURNS numeric
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
  SELECT gobbo._trig_fx(
    gobbo._round_div(pdeg * 3141592653589793238462643383280::numeric, 180000000000000::numeric), which)
$$;

-- An angle in picodegrees brought to 0 up to 360 degrees.
CREATE OR REPLACE FUNCTION gobbo._dir_turn(pdeg numeric) RETURNS numeric
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS
$$ SELECT ((pdeg % 360000000000000::numeric) + 360000000000000::numeric) % 360000000000000::numeric $$;

CREATE OR REPLACE FUNCTION gobbo._dir_azimuth_tilt(
  dx numeric, dy numeric, dz numeric,
  OUT azimuth numeric, OUT tilt numeric, OUT distance numeric)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  h2 numeric := dx * dx + dy * dy;
  d2 numeric := h2 + dz * dz;
BEGIN
  azimuth := 0; tilt := 0; distance := 0;
  IF d2 = 0 THEN
    RETURN;
  END IF;
  IF h2 <> 0 THEN
    azimuth := gobbo._dir_turn(gobbo._dir_pdeg(gobbo._dir_angle(dy, -dx)));
  END IF;
  tilt := gobbo._dir_pdeg(gobbo._dir_angle_root(h2, -dz));
  distance := gobbo._isqrt(d2);
END $$;

CREATE OR REPLACE FUNCTION gobbo._dir_from_azimuth_tilt(
  azimuth numeric, tilt numeric, distance numeric,
  OUT dx numeric, OUT dy numeric, OUT dz numeric)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  fx CONSTANT numeric := 1000000000000000000000000000000;
  turn numeric := gobbo._dir_turn(azimuth);
  sa numeric := gobbo._dir_trig(turn, 's');
  ca numeric := gobbo._dir_trig(turn, 'c');
  st numeric := gobbo._dir_trig(tilt, 's');
  ct numeric := gobbo._dir_trig(tilt, 'c');
BEGIN
  dx := gobbo._round_div(-distance * st * ca, fx * fx);
  dy := gobbo._round_div(distance * st * sa, fx * fx);
  dz := gobbo._round_div(-distance * ct, fx);
END $$;

CREATE OR REPLACE FUNCTION gobbo._dir_heading_pitch(
  n numeric, e numeric, d numeric,
  OUT heading numeric, OUT pitch numeric, OUT distance numeric)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  h2 numeric := n * n + e * e;
  d2 numeric := h2 + d * d;
BEGIN
  heading := 0; pitch := 0; distance := 0;
  IF d2 = 0 THEN
    RETURN;
  END IF;
  IF h2 <> 0 THEN
    heading := gobbo._dir_turn(gobbo._dir_pdeg(gobbo._dir_angle(e, n)));
  END IF;
  pitch := 90000000000000::numeric - gobbo._dir_pdeg(gobbo._dir_angle_root(h2, -d));
  distance := gobbo._isqrt(d2);
END $$;

CREATE OR REPLACE FUNCTION gobbo._dir_from_heading_pitch(
  heading numeric, pitch numeric, distance numeric,
  OUT n numeric, OUT e numeric, OUT d numeric)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  fx CONSTANT numeric := 1000000000000000000000000000000;
  turn numeric := gobbo._dir_turn(heading);
  sh numeric := gobbo._dir_trig(turn, 's');
  ch numeric := gobbo._dir_trig(turn, 'c');
  sp numeric := gobbo._dir_trig(pitch, 's');
  cp numeric := gobbo._dir_trig(pitch, 'c');
BEGIN
  n := gobbo._round_div(distance * cp * ch, fx * fx);
  e := gobbo._round_div(distance * cp * sh, fx * fx);
  d := gobbo._round_div(-distance * sp, fx);
END $$;

-- Gobbo Azimuth, Gobbo Tilt and distance of a displacement along the Earth's
-- axes (section 7): azimuth 0 up to 360 degrees and tilt 0 to 180 degrees in
-- picodegrees, distance in whole picometres cut down. No length gives 0, 0, 0.
CREATE OR REPLACE FUNCTION gobbo.azimuth_tilt(
  dx_pm numeric, dy_pm numeric, dz_pm numeric,
  OUT azimuth_pdeg numeric, OUT tilt_pdeg numeric, OUT distance_pm numeric)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
BEGIN
  PERFORM gobbo._dir_lengths(dx_pm, dy_pm, dz_pm);
  SELECT r.azimuth, r.tilt, r.distance INTO azimuth_pdeg, tilt_pdeg, distance_pm
    FROM gobbo._dir_azimuth_tilt(trunc(dx_pm), trunc(dy_pm), trunc(dz_pm)) AS r;
END $$;

-- The displacement along the Earth's axes with this Gobbo Azimuth, Gobbo Tilt
-- and distance (section 7).
CREATE OR REPLACE FUNCTION gobbo.from_azimuth_tilt(
  azimuth_pdeg numeric, tilt_pdeg numeric, distance_pm numeric,
  OUT dx_pm numeric, OUT dy_pm numeric, OUT dz_pm numeric)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
BEGIN
  SELECT r.dx, r.dy, r.dz INTO dx_pm, dy_pm, dz_pm
    FROM gobbo._dir_from_azimuth_tilt(
      gobbo._dir_angle_in('azimuth', azimuth_pdeg, 0, 360000000000000),
      gobbo._dir_angle_in('tilt', tilt_pdeg, 0, 180000000000000),
      gobbo._dir_distance(distance_pm)) AS r;
END $$;

-- Heading, pitch and distance of a displacement given as North, East and Down
-- (section 8): heading 0 up to 360 degrees from North toward East, pitch -90
-- to 90 degrees up from level, both in picodegrees. In the drone frame these
-- are the true heading and the pitch; in the Gobbo frame they are the local
-- azimuth from the N-Line and the local tilt from the H-Plane.
CREATE OR REPLACE FUNCTION gobbo.heading_pitch(
  north_pm numeric, east_pm numeric, down_pm numeric,
  OUT heading_pdeg numeric, OUT pitch_pdeg numeric, OUT distance_pm numeric)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
BEGIN
  PERFORM gobbo._dir_lengths(north_pm, east_pm, down_pm);
  SELECT r.heading, r.pitch, r.distance INTO heading_pdeg, pitch_pdeg, distance_pm
    FROM gobbo._dir_heading_pitch(trunc(north_pm), trunc(east_pm), trunc(down_pm)) AS r;
END $$;

-- The North, East and Down of a displacement with this heading, pitch and
-- distance (section 8).
CREATE OR REPLACE FUNCTION gobbo.from_heading_pitch(
  heading_pdeg numeric, pitch_pdeg numeric, distance_pm numeric,
  OUT north_pm numeric, OUT east_pm numeric, OUT down_pm numeric)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
BEGIN
  SELECT r.n, r.e, r.d INTO north_pm, east_pm, down_pm
    FROM gobbo._dir_from_heading_pitch(
      gobbo._dir_angle_in('heading', heading_pdeg, 0, 360000000000000),
      gobbo._dir_angle_in('pitch', pitch_pdeg, -90000000000000, 90000000000000),
      gobbo._dir_distance(distance_pm)) AS r;
END $$;

-- A heading and pitch at the point, as Gobbo Azimuth and Gobbo Tilt (section
-- 9). With 'drone' the heading is from true north; with 'gobbo' it is from
-- the N-Line.
CREATE OR REPLACE FUNCTION gobbo.heading_to_gobbo(
  x_pm numeric, y_pm numeric, z_pm numeric, heading_pdeg numeric, pitch_pdeg numeric, kind text,
  OUT azimuth_pdeg numeric, OUT tilt_pdeg numeric)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  one CONSTANT numeric := 1000000000000000000000000000000;
  f record;
  v record;
BEGIN
  SELECT * INTO f FROM gobbo.direction_frame(x_pm, y_pm, z_pm, kind);
  SELECT * INTO v FROM gobbo._dir_from_heading_pitch(
    gobbo._dir_angle_in('heading', heading_pdeg, 0, 360000000000000),
    gobbo._dir_angle_in('pitch', pitch_pdeg, -90000000000000, 90000000000000), one);
  SELECT r.azimuth, r.tilt INTO azimuth_pdeg, tilt_pdeg
    FROM gobbo._dir_azimuth_tilt(
      gobbo._round_div(v.n * f.north_x + v.e * f.east_x + v.d * f.down_x, one),
      gobbo._round_div(v.n * f.north_y + v.e * f.east_y + v.d * f.down_y, one),
      gobbo._round_div(v.n * f.north_z + v.e * f.east_z + v.d * f.down_z, one)) AS r;
END $$;

-- A Gobbo Azimuth and Gobbo Tilt, as the heading and pitch at the point
-- (section 9). With 'drone' the heading is from true north; with 'gobbo' it
-- is from the N-Line.
CREATE OR REPLACE FUNCTION gobbo.gobbo_to_heading(
  x_pm numeric, y_pm numeric, z_pm numeric, azimuth_pdeg numeric, tilt_pdeg numeric, kind text,
  OUT heading_pdeg numeric, OUT pitch_pdeg numeric)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  one CONSTANT numeric := 1000000000000000000000000000000;
  f record;
  v record;
BEGIN
  SELECT * INTO f FROM gobbo.direction_frame(x_pm, y_pm, z_pm, kind);
  SELECT * INTO v FROM gobbo._dir_from_azimuth_tilt(
    gobbo._dir_angle_in('azimuth', azimuth_pdeg, 0, 360000000000000),
    gobbo._dir_angle_in('tilt', tilt_pdeg, 0, 180000000000000), one);
  SELECT r.heading, r.pitch INTO heading_pdeg, pitch_pdeg
    FROM gobbo._dir_heading_pitch(
      gobbo._round_div(f.north_x * v.dx + f.north_y * v.dy + f.north_z * v.dz, one),
      gobbo._round_div(f.east_x * v.dx + f.east_y * v.dy + f.east_z * v.dz, one),
      gobbo._round_div(f.down_x * v.dx + f.down_y * v.dy + f.down_z * v.dz, one)) AS r;
END $$;

-- The centre of a Gobbo Voxel in whole picometres from the Earth's centre.
CREATE OR REPLACE FUNCTION gobbo.point_of_voxel(
  path_int numeric, depth integer, OUT x_pm numeric, OUT y_pm numeric, OUT z_pm numeric)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
BEGIN
  IF path_int IS NULL OR depth IS NULL THEN
    RAISE EXCEPTION 'gobbo directions: a Gobbo Voxel is a path and a depth';
  END IF;
  SELECT c.x_pm, c.y_pm, c.z_pm INTO x_pm, y_pm, z_pm FROM gobbo.voxel_center_ecef_pm(path_int, depth) AS c;
END $$;

-- A stated latitude, longitude and height in whole picometres from the
-- Earth's centre. The height is metres above the WGS 84 ellipsoid; NULL puts
-- the point on the ellipsoid. Out of range values are refused, as the size
-- line refuses them.
CREATE OR REPLACE FUNCTION gobbo.point_of_position(
  lat double precision, lon double precision, alt double precision DEFAULT NULL,
  OUT x_pm numeric, OUT y_pm numeric, OUT z_pm numeric)
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
DECLARE
  offset_pm CONSTANT numeric := 500000000000000000000;
  g record;
BEGIN
  SELECT * INTO g FROM gobbo._grid_numbers_4(lat, lon, alt);
  x_pm := g.gx - offset_pm;
  y_pm := g.gy - offset_pm;
  z_pm := g.gz - offset_pm;
END $$;
