# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""Run the shared conformance pack against the Gobbo functions in a database.

    python sql/test/run_conformance.py postgresql "postgresql://user:pw@host:5432/db"
    python sql/test/run_conformance.py oracle "user/pw@host:1521/FREEPDB1"

The functions must already be installed (sql/postgresql/gobbo.sql or
sql/oracle/gobbo.sql). Every expected value comes from ../../conformance, the
same files every other language of the Gobbo SDK is held to. Integers are
compared as integers, text byte for byte, and the numbers of a STAMP vector
as float64 bit patterns. Exit status 0 means every check passed.

Needs `pip install "psycopg[binary]"` for PostgreSQL or `pip install oracledb`
for Oracle.
"""

from __future__ import annotations

import hashlib
import json
import random
import struct
import sys
from pathlib import Path

PACK = Path(__file__).resolve().parents[2] / "conformance"

TRACE_KEYS = [
    "latFx", "lonFx", "altFx", "phiFx", "lambdaFx", "sinPhiFx", "cosPhiFx",
    "sinLambdaFx", "cosLambdaFx", "wFx", "nFx", "nReducedFx", "xFx", "yFx", "zFx",
]


def bits(x: float) -> bytes:
    return struct.pack(">d", float(x))


# --------------------------------------------------------------------------
# PostgreSQL
# --------------------------------------------------------------------------


class PostgreSQL:
    name = "PostgreSQL"

    def __init__(self, dsn: str):
        import psycopg

        self.conn = psycopg.connect(dsn, autocommit=True)

    def server(self) -> str:
        return self.conn.execute("select version()").fetchone()[0]

    def _row(self, sql: str, args=()):
        return self.conn.execute(sql, args).fetchone()

    def version(self):
        return self._row("select gobbo.version()")[0]

    def ecef_pm(self, lat, lon, alt):
        return tuple(int(v) for v in self._row(
            "select x_pm, y_pm, z_pm from gobbo.lla_to_ecef_pm(%s::float8, %s::float8, %s::float8)",
            (lat, lon, alt)))

    def fx_trace(self, lat, lon, alt):
        row = self._row(
            "select lat_fx, lon_fx, gobbo._float8_to_fx(%(alt)s::float8), phi_fx, lambda_fx,"
            " sin_phi_fx, cos_phi_fx, sin_lambda_fx, cos_lambda_fx, w_fx, n_fx, n_reduced_fx,"
            " x_fx, y_fx, z_fx from gobbo._lla_fx_trace(gobbo._float8_to_fx(%(lat)s::float8),"
            " gobbo._float8_to_fx(%(lon)s::float8), gobbo._float8_to_fx(%(alt)s::float8))",
            {"lat": lat, "lon": lon, "alt": alt})
        return {k: int(v) for k, v in zip(TRACE_KEYS, row)}

    def voxel(self, lat, lon, alt, depth):
        r = self._row("select path_int, path_oct, depth_out from gobbo.voxel(%s::float8, %s::float8, %s::float8, %s)",
                      (lat, lon, alt, depth))
        return int(r[0]), r[1], r[2]

    def path_scalars(self, lat, lon, alt, depth):
        r = self._row("select gobbo.path_int(%(a)s::float8, %(b)s::float8, %(c)s::float8, %(d)s),"
                      " gobbo.path_oct(%(a)s::float8, %(b)s::float8, %(c)s::float8, %(d)s)",
                      {"a": lat, "b": lon, "c": alt, "d": depth})
        return int(r[0]), r[1]

    def voxel_from_ecef_pm(self, x, y, z, depth):
        r = self._row("select path_int, path_oct, depth_out from gobbo.voxel_from_ecef_pm(%s::numeric, %s::numeric, %s::numeric, %s)",
                      (str(x), str(y), str(z), depth))
        return int(r[0]), r[1], r[2]

    def voxel_for_precision(self, lat, lon, alt, radius):
        r = self._row("select path_int, path_oct, depth_out from gobbo.voxel_for_precision(%s::float8, %s::float8, %s::float8, %s::float8)",
                      (lat, lon, alt, radius))
        return int(r[0]), r[1], r[2]

    def bounds_pm(self, path_int, depth):
        return tuple(int(v) for v in self._row(
            "select * from gobbo.voxel_bounds_pm(%s::numeric, %s)", (str(path_int), depth)))

    def center_pm(self, path_int, depth):
        return tuple(int(v) for v in self._row(
            "select * from gobbo.voxel_center_ecef_pm(%s::numeric, %s)", (str(path_int), depth)))

    def center_lla(self, path_int, depth):
        return tuple(self._row("select * from gobbo.voxel_center_lla(%s::numeric, %s)", (str(path_int), depth)))

    def oct_int(self, path_int, depth):
        r = self._row("select gobbo.path_int_to_oct(%(p)s::numeric, %(d)s),"
                      " gobbo.path_oct_to_int(gobbo.path_int_to_oct(%(p)s::numeric, %(d)s))",
                      {"p": str(path_int), "d": depth})
        return r[0], int(r[1])

    def ancestor(self, path_int, depth, to_depth):
        return int(self._row("select gobbo.voxel_ancestor(%s::numeric, %s, %s)", (str(path_int), depth, to_depth))[0])

    def js_number(self, x):
        return self._row("select gobbo.js_number(%s::float8)", (x,))[0]

    def temporal_ms(self, text):
        v = self._row("select gobbo.temporal_ms(%s)", (text,))[0]
        return None if v is None else int(v)

    _CANON = ("%(pathInt)s::numeric, %(depth)s, %(temporalMs)s, %(assignment)s, %(metric)s, %(point)s,"
              " %(source)s, %(createdAtMs)s, %(pathOct)s, %(pointValue)s,"
              " %(lat)s::float8, %(lon)s::float8, %(alt)s::float8")

    def canonical(self, i):
        return self._row(f"select gobbo.stamp_canonical({self._CANON})", i)[0]

    def stamp_id(self, i):
        return self._row(f"select gobbo.stamp_id({self._CANON})", i)[0]

    def sentence(self, i):
        return self._row(
            "select gobbo.stamp_sentence(depth => %(depth)s, temporal => %(time)s, assignment => %(assignment)s,"
            " metric => %(metric)s, point => %(point)s, path_oct => %(pathOct)s, path_int => %(pathInt)s::numeric,"
            " point_unit => %(pointUnit)s, point_error => %(pointError)s::float8, source => %(source)s,"
            " tense => %(tense)s, issued_at => %(issuedAt)s)", i)[0]

    def vector(self, i):
        return list(self._row(
            "select gobbo.stamp_vector(path_int => %(pathInt)s::numeric, depth => %(depth)s, temporal => %(temporal)s,"
            " assignment => %(assignment)s, metric => %(metric)s, point => %(point)s,"
            " created_at_ms => %(createdAt)s, source => %(source)s, fact_kind => %(factKind)s,"
            " point_value => %(pointValue)s, lat => %(lat)s::float8, lon => %(lon)s::float8, alt => %(alt)s::float8,"
            " point_unit => %(pointUnit)s, point_error => %(pointError)s::float8,"
            " position_error_m => %(positionErrorM)s::float8)", i)[0])

    # ---- the exactitude line (spec/STAMP_LINE_3.md) ----

    def l3_voxel(self, lat, lon, alt, error):
        r = self._row("select path_int, depth_out from gobbo.voxel_for_error(%s::float8, %s::float8, %s::float8, %s::float8)",
                      (lat, lon, alt, error))
        return int(r[0]), r[1]

    def l3_time(self, text):
        return int(self._row("select gobbo.time_ms_from_text(%s)", (text,))[0])

    _L3 = ("%(pathInt)s::numeric, %(depth)s, %(temporalMs)s::numeric, %(assignment)s, %(metric)s, %(point)s,"
           " %(source)s, %(createdAtMs)s::numeric, %(factKind)s, %(positionError)s::float8, %(pointValue)s,"
           " %(lat)s::float8, %(lon)s::float8, %(alt)s::float8, %(latText)s, %(lonText)s, %(altText)s,"
           " %(pointError)s::float8")
    _L3F = "%(pathInt)s::numeric, %(depth)s, %(temporalMs)s::numeric, %(assignment)s, %(metric)s, %(point)s"

    def l3_stamp(self, i):
        return tuple(self._row(
            f"select gobbo.stamp3_canonical({self._L3}), gobbo.stamp3_id({self._L3}),"
            f" gobbo.fact_canonical({self._L3F}), gobbo.fact_id({self._L3F})", i))

    def l3_vector(self, i):
        return list(self._row(f"select gobbo.stamp3_vector({self._L3})", i)[0])

    def l3_format(self, path_int, depth):
        return self._row("select gobbo.format_address(%s::numeric, %s)", (str(path_int), depth))[0]

    def l3_parse(self, text):
        r = self._row("select path_int, depth_out from gobbo.parse_address(%s)", (text,))
        return int(r[0]), r[1]

    def l3_contains(self, pa, da, pb, db):
        return self._row("select gobbo.voxel_contains(%s::numeric, %s, %s::numeric, %s)", (str(pa), da, str(pb), db))[0]

    def decimal_as_float(self, text):
        """A decimal column value read as the float the functions will see."""
        return self._row("select (%s::numeric)::float8", (text,))[0]

    # ---- the size line (spec/STAMP_LINE_4.md) ----

    def l4_decimal(self, text):
        r = self._row("select d.fx::text, gobbo.float8_from_fx(d.fx) from (select gobbo.decimal_fx(%s) fx) d", (text,))
        return int(r[0]), r[1]

    def l4_size(self, r_pm):
        return self._row("select gobbo.size_depth(%s::numeric)", (str(r_pm),))[0]

    def l4_voxel_numbers(self, lat, lon, alt, error):
        r = self._row("select path_int, depth_out from gobbo.voxel_for_error_4(%s::float8, %s::float8, %s::float8, %s::float8)",
                      (lat, lon, alt, error))
        return int(r[0]), r[1]

    def l4_voxel_text(self, lat, lon, alt, error):
        r = self._row("select path_int, depth_out from gobbo.voxel_for_text(%s, %s, %s, %s)", (lat, lon, alt, error))
        return int(r[0]), r[1]

    def l4_time(self, text):
        r = self._row("select canonical, level, start_fs, end_fs from gobbo.time_cell(%s)", (text,))
        return r[0], r[1], int(r[2]), int(r[3])

    def l4_unix(self, count, unit):
        return self._row("select gobbo.time_cell_from_unix(%s::numeric, %s)", (str(count), unit))[0]

    def l4_time_contains(self, a, b):
        return self._row("select gobbo.time_contains(%s, %s)", (a, b))[0]

    _L4 = ("%(pathInt)s::numeric, %(depth)s, %(temporal)s, %(assignment)s, %(metric)s, %(point)s,"
           " %(source)s, %(createdAtMs)s::numeric, %(factKind)s, %(positionError)s::float8, %(pointValue)s,"
           " %(lat)s::float8, %(lon)s::float8, %(alt)s::float8, %(latText)s, %(lonText)s, %(altText)s,"
           " %(pointError)s::float8")
    _L4F = "%(pathInt)s::numeric, %(depth)s, %(temporal)s, %(assignment)s, %(metric)s, %(point)s"

    def l4_stamp(self, i):
        return tuple(self._row(
            f"select gobbo.stamp4_canonical({self._L4}), gobbo.stamp4_id({self._L4}),"
            f" gobbo.fact2_canonical({self._L4F}), gobbo.fact2_id({self._L4F})", i))

    def l4_vector(self, i):
        return list(self._row(f"select gobbo.stamp4_vector({self._L4})", i)[0])

    def l4_record(self, i):
        r = self._row(
            "select path_int, depth_out, temporal, lat_out, lon_out, alt_out, position_error_out, stamp_id, fact_id, address"
            " from gobbo.make_record_4(%(time)s, %(assignment)s, %(metric)s, %(point)s, %(source)s,"
            " %(createdAtMs)s::numeric, %(factKind)s, %(lat)s::float8, %(lon)s::float8, %(alt)s::float8,"
            " %(latText)s, %(lonText)s, %(altText)s, %(positionError)s::float8, %(positionErrorText)s,"
            " %(pointError)s::float8, %(pointValue)s)", i)
        return {"pathInt": str(r[0]), "depth": r[1], "temporal": r[2], "lat": r[3], "lon": r[4], "alt": r[5],
                "positionError": r[6], "stampId": r[7], "factId": r[8], "address": r[9]}

    def l4_compare(self, pa, da, pb, db):
        r = self._row("select relation, centre_pm, edge_a_pm, edge_b_pm from gobbo.compare_voxels(%s::numeric, %s, %s::numeric, %s)",
                      (str(pa), da, str(pb), db))
        return r[0], int(r[1]), int(r[2]), int(r[3])

    _LEVEL = "level, edge_pm, dms_unit, dms_decimals, dm_unit, dm_decimals, dd_decimals, height_decimals"

    def level_row(self, level):
        r = self._row(f"select {self._LEVEL} from gobbo.level_row(%s)", (level,))
        return (r[0], int(r[1])) + tuple(r[2:])

    def level_table(self):
        rows = self.conn.execute(f"select {self._LEVEL} from gobbo.level_table()").fetchall()
        return [(r[0], int(r[1])) + tuple(r[2:]) for r in rows]


    # Directions by whole numbers (spec/DIRECTIONS.md). Whole numbers travel as text.

    def _ints(self, sql: str, args):
        return tuple(int(v) for v in self._row(sql, tuple(str(a) for a in args)))

    def dir_point_of_voxel(self, path_int, depth):
        r = self._row("select x_pm, y_pm, z_pm from gobbo.point_of_voxel(%s::numeric, %s)", (str(path_int), depth))
        return tuple(int(v) for v in r)

    def dir_point_of_position(self, lat, lon, alt):
        r = self._row("select x_pm, y_pm, z_pm from gobbo.point_of_position(%s::float8, %s::float8, %s::float8)",
                      (lat, lon, alt))
        return tuple(int(v) for v in r)

    def dir_k(self, p):
        return self._ints("select gobbo.ellipsoid_k(%s::numeric, %s::numeric, %s::numeric)", p)[0]

    def dir_frame(self, p, kind):
        return self._ints("select north_x, north_y, north_z, east_x, east_y, east_z, down_x, down_y, down_z"
                          " from gobbo.direction_frame(%s::numeric, %s::numeric, %s::numeric, %s)", (*p, kind))

    def dir_to_ned(self, p, d, kind):
        return self._ints("select north_pm, east_pm, down_pm from gobbo.to_ned(%s::numeric, %s::numeric,"
                          " %s::numeric, %s::numeric, %s::numeric, %s::numeric, %s)", (*p, *d, kind))

    def dir_from_ned(self, p, ned, kind):
        return self._ints("select dx_pm, dy_pm, dz_pm from gobbo.from_ned(%s::numeric, %s::numeric,"
                          " %s::numeric, %s::numeric, %s::numeric, %s::numeric, %s)", (*p, *ned, kind))

    def dir_azimuth_tilt(self, d):
        return self._ints("select azimuth_pdeg, tilt_pdeg, distance_pm from gobbo.azimuth_tilt("
                          "%s::numeric, %s::numeric, %s::numeric)", d)

    def dir_from_azimuth_tilt(self, azimuth, tilt, distance):
        return self._ints("select dx_pm, dy_pm, dz_pm from gobbo.from_azimuth_tilt("
                          "%s::numeric, %s::numeric, %s::numeric)", (azimuth, tilt, distance))

    def dir_heading_pitch(self, ned):
        return self._ints("select heading_pdeg, pitch_pdeg, distance_pm from gobbo.heading_pitch("
                          "%s::numeric, %s::numeric, %s::numeric)", ned)

    def dir_from_heading_pitch(self, heading, pitch, distance):
        return self._ints("select north_pm, east_pm, down_pm from gobbo.from_heading_pitch("
                          "%s::numeric, %s::numeric, %s::numeric)", (heading, pitch, distance))

    def dir_heading_to_gobbo(self, p, heading, pitch, kind):
        return self._ints("select azimuth_pdeg, tilt_pdeg from gobbo.heading_to_gobbo(%s::numeric, %s::numeric,"
                          " %s::numeric, %s::numeric, %s::numeric, %s)", (*p, heading, pitch, kind))

    def dir_gobbo_to_heading(self, p, azimuth, tilt, kind):
        return self._ints("select heading_pdeg, pitch_pdeg from gobbo.gobbo_to_heading(%s::numeric, %s::numeric,"
                          " %s::numeric, %s::numeric, %s::numeric, %s)", (*p, azimuth, tilt, kind))


# --------------------------------------------------------------------------
# Oracle
# --------------------------------------------------------------------------


class Oracle:
    name = "Oracle"

    def __init__(self, dsn: str):
        import oracledb

        self.db = oracledb
        user, rest = dsn.split("/", 1)
        password, target = rest.split("@", 1)
        self.conn = oracledb.connect(user=user, password=password, dsn=target)
        self.cur = self.conn.cursor()

    def server(self) -> str:
        return self._row("select banner_full from v$version")[0].replace("\n", " ")

    def _row(self, sql: str, args=None):
        self.cur.execute(sql, args or {})
        return self.cur.fetchone()

    def _bd(self, **values):
        """Bind floats as BINARY_DOUBLE so their bits arrive unchanged."""
        self.cur.setinputsizes(**{k: self.db.DB_TYPE_BINARY_DOUBLE for k in values})
        return values

    def version(self):
        return self._row("select gobbo.version from dual")[0]

    def ecef_pm(self, lat, lon, alt):
        r = self._row("select to_char(t.v.x_pm), to_char(t.v.y_pm), to_char(t.v.z_pm) from"
                      " (select gobbo.lla_to_ecef_pm(:a, :b, :c) v from dual) t", self._bd(a=lat, b=lon, c=alt))
        return tuple(int(v) for v in r)

    def fx_trace(self, lat, lon, alt):
        text = self._row("select gobbo.fx_trace(:a, :b, :c) from dual", self._bd(a=lat, b=lon, c=alt))[0]
        return {k: int(v) for k, v in zip(TRACE_KEYS, text.split("|"))}

    def _voxel(self, call, args):
        r = self._row(f"select t.v.path_int, t.v.path_oct, t.v.depth from (select {call} v from dual) t", args)
        return int(r[0]), r[1] or "", int(r[2])

    def voxel(self, lat, lon, alt, depth):
        args = self._bd(a=lat, b=lon, c=alt)
        args["d"] = depth
        return self._voxel("gobbo.voxel(:a, :b, :c, :d)", args)

    def path_scalars(self, lat, lon, alt, depth):
        args = self._bd(a=lat, b=lon, c=alt)
        args["d"] = depth
        r = self._row("select gobbo.path_int(:a, :b, :c, :d), gobbo.path_oct(:a, :b, :c, :d) from dual", args)
        return int(r[0]), r[1]

    def voxel_from_ecef_pm(self, x, y, z, depth):
        return self._voxel("gobbo.voxel_from_ecef_pm(to_number(:x), to_number(:y), to_number(:z), :d)",
                           {"x": str(x), "y": str(y), "z": str(z), "d": depth})

    def voxel_for_precision(self, lat, lon, alt, radius):
        return self._voxel("gobbo.voxel_for_precision(:a, :b, :c, :r)", self._bd(a=lat, b=lon, c=alt, r=radius))

    def bounds_pm(self, path_int, depth):
        r = self._row("select to_char(t.v.min_gx_pm), to_char(t.v.min_gy_pm), to_char(t.v.min_gz_pm),"
                      " to_char(t.v.max_gx_pm), to_char(t.v.max_gy_pm), to_char(t.v.max_gz_pm) from"
                      " (select gobbo.voxel_bounds_pm(:p, :d) v from dual) t", {"p": str(path_int), "d": depth})
        return tuple(int(v) for v in r)

    def center_pm(self, path_int, depth):
        r = self._row("select to_char(t.v.x_pm), to_char(t.v.y_pm), to_char(t.v.z_pm) from"
                      " (select gobbo.voxel_center_ecef_pm(:p, :d) v from dual) t", {"p": str(path_int), "d": depth})
        return tuple(int(v) for v in r)

    def center_lla(self, path_int, depth):
        return tuple(self._row("select t.v.lat, t.v.lon, t.v.alt from"
                               " (select gobbo.voxel_center_lla(:p, :d) v from dual) t",
                               {"p": str(path_int), "d": depth}))

    def oct_int(self, path_int, depth):
        r = self._row("select gobbo.path_int_to_oct(:p, :d), gobbo.path_oct_to_int(gobbo.path_int_to_oct(:p, :d)) from dual",
                      {"p": str(path_int), "d": depth})
        return r[0], int(r[1])

    def ancestor(self, path_int, depth, to_depth):
        return int(self._row("select gobbo.voxel_ancestor(:p, :d, :t) from dual",
                             {"p": str(path_int), "d": depth, "t": to_depth})[0])

    def js_number(self, x):
        return self._row("select gobbo.js_number(:x) from dual", self._bd(x=x))[0]

    def temporal_ms(self, text):
        v = self._row("select to_char(gobbo.temporal_ms(:t)) from dual", {"t": text})[0]
        return None if v is None else int(v)

    def _canon_args(self, i):
        floats = {k: i[k] for k in ("lat", "lon", "alt")}
        args = self._bd(**floats)
        for k in ("pathInt", "depth", "temporalMs", "assignment", "metric", "point", "source",
                  "createdAtMs", "pathOct", "pointValue"):
            args[k] = i[k]
        return args

    _CANON = (":pathInt, :depth, :temporalMs, :assignment, :metric, :point, :source, :createdAtMs,"
              " :pathOct, :pointValue, :lat, :lon, :alt")

    def canonical(self, i):
        return self._row(f"select gobbo.stamp_canonical({self._CANON}) from dual", self._canon_args(i))[0]

    def stamp_id(self, i):
        return self._row(f"select gobbo.stamp_id({self._CANON}) from dual", self._canon_args(i))[0]

    def sentence(self, i):
        args = self._bd(pointError=i["pointError"])
        for k in ("depth", "time", "assignment", "metric", "point", "pathOct", "pathInt", "pointUnit",
                  "source", "tense", "issuedAt"):
            args[k] = i[k]
        return self._row(
            "select gobbo.stamp_sentence(depth => :depth, temporal => :time, assignment => :assignment,"
            " metric => :metric, point => :point, path_oct => :pathOct, path_int => :pathInt,"
            " point_unit => :pointUnit, point_error => :pointError, source => :source,"
            " tense => :tense, issued_at => :issuedAt) from dual", args)[0]

    _VECTOR = ("path_int => :pathInt, depth => :depth, temporal => :temporal, assignment => :assignment,"
               " metric => :metric, point => :point, created_at_ms => :createdAt, source => :source,"
               " fact_kind => :factKind, point_value => :pointValue, lat => :lat, lon => :lon, alt => :alt,"
               " point_unit => :pointUnit, point_error => :pointError, position_error_m => :positionErrorM")

    def _vector_args(self, i):
        args = self._bd(**{k: i[k] for k in ("lat", "lon", "alt", "pointError", "positionErrorM")})
        for k in ("pathInt", "depth", "temporal", "assignment", "metric", "point", "createdAt", "source",
                  "factKind", "pointValue", "pointUnit"):
            args[k] = i[k]
        return args

    def vector(self, i):
        self.cur.execute(f"select column_value from table(gobbo.stamp_vector({self._VECTOR}))",
                         self._vector_args(i))
        return [row[0] for row in self.cur.fetchall()]

    def vector_json(self, i):
        text = self._row(f"select gobbo.stamp_vector_json({self._VECTOR}) from dual", self._vector_args(i))[0]
        return json.loads(text if isinstance(text, str) else text.read())

    def vector_native(self, i):
        """The vector stored in Oracle's own VECTOR type (23ai and later) and read back."""
        text = self._row(f"select from_vector(to_vector(gobbo.stamp_vector_json({self._VECTOR}), 512, float64)"
                         " returning clob) from dual", self._vector_args(i))[0]
        return json.loads(text if isinstance(text, str) else text.read())

    def has_native_vector(self):
        try:
            self._row("select to_vector('[1]', 1, float64) from dual")
            return True
        except Exception:
            return False

    def decimal_as_float(self, text):
        return self._row("select to_binary_double(to_number(:t)) from dual", {"t": text})[0]


# --------------------------------------------------------------------------
# The checks
# --------------------------------------------------------------------------


    # ---- the exactitude line (spec/STAMP_LINE_3.md) ----

    def l3_voxel(self, lat, lon, alt, error):
        r = self._row("select t.v.path_int, t.v.depth from (select gobbo.voxel_for_error(:a, :b, :c, :e) v from dual) t",
                      self._bd(a=lat, b=lon, c=alt, e=error))
        return int(r[0]), int(r[1])

    def l3_time(self, text):
        return int(self._row("select to_char(gobbo.time_ms_from_text(:t)) from dual", {"t": text})[0])

    _L3 = (":pathInt, :depth, :temporalMs, :assignment, :metric, :point, :source, :createdAtMs, :factKind,"
           " :positionError, :pointValue, :lat, :lon, :alt, :latText, :lonText, :altText, :pointError")
    _L3F = ":pathInt, :depth, :temporalMs, :assignment, :metric, :point"

    def _l3_args(self, i):
        floats = {k: i[k] for k in ("positionError", "lat", "lon", "alt", "pointError")}
        args = self._bd(**floats)
        for k in ("pathInt", "depth", "assignment", "metric", "point", "source", "factKind", "pointValue",
                  "latText", "lonText", "altText"):
            args[k] = i[k]
        args["temporalMs"] = int(i["temporalMs"])
        args["createdAtMs"] = int(i["createdAtMs"])
        return args

    def l3_stamp(self, i):
        args = self._l3_args(i)
        return tuple(self._row(
            f"select gobbo.stamp3_canonical({self._L3}), gobbo.stamp3_id({self._L3}),"
            f" gobbo.fact_canonical({self._L3F}), gobbo.fact_id({self._L3F}) from dual", args))

    def l3_vector(self, i):
        self.cur.execute(f"select column_value from table(gobbo.stamp3_vector({self._L3}))", self._l3_args(i))
        return [row[0] for row in self.cur.fetchall()]

    def l3_format(self, path_int, depth):
        return self._row("select gobbo.format_address(:p, :d) from dual", {"p": str(path_int), "d": depth})[0]

    def l3_parse(self, text):
        r = self._row("select t.v.path_int, t.v.depth from (select gobbo.parse_address(:t) v from dual) t", {"t": text})
        return int(r[0]), int(r[1])

    def l3_contains(self, pa, da, pb, db):
        return bool(self._row("select gobbo.voxel_contains(:a, :b, :c, :d) from dual",
                              {"a": str(pa), "b": da, "c": str(pb), "d": db})[0])

    # ---- the size line (spec/STAMP_LINE_4.md) ----

    # Oracle has no empty text: '' is NULL. An empty height or error text
    # therefore reaches the functions as "not stated", which is rule 4 of the
    # table (spec section 12) applied by the database itself. The pack cases
    # that expect an empty optional text to be refused cannot be put to Oracle.
    empty_text_is_null = True

    def l4_decimal(self, text):
        r = self._row("select gobbo.decimal_fx(:t), gobbo.float8_from_fx(gobbo.decimal_fx(:t)),"
                      " gobbo.decimal_float8(:t) from dual", {"t": text})
        if bits(r[1]) != bits(r[2]):
            raise AssertionError("decimal_float8 and float8_from_fx disagree")
        return int(r[0]), r[1]

    def l4_size(self, r_pm):
        return int(self._row("select gobbo.size_depth(to_number(:r)) from dual", {"r": str(r_pm)})[0])

    def l4_voxel_numbers(self, lat, lon, alt, error):
        r = self._row("select t.v.path_int, t.v.depth from"
                      " (select gobbo.voxel_for_error_4(:a, :b, :c, :e) v from dual) t",
                      self._bd(a=lat, b=lon, c=alt, e=error))
        return int(r[0]), int(r[1])

    def l4_voxel_text(self, lat, lon, alt, error):
        r = self._row("select t.v.path_int, t.v.depth from"
                      " (select gobbo.voxel_for_text(:a, :b, :c, :e) v from dual) t",
                      {"a": lat, "b": lon, "c": alt, "e": error})
        return int(r[0]), int(r[1])

    def l4_time(self, text):
        r = self._row("select t.v.canonical, t.v.time_level, to_char(t.v.start_fs), to_char(t.v.end_fs) from"
                      " (select gobbo.time_cell(:t) v from dual) t", {"t": text})
        return r[0], int(r[1]), int(r[2]), int(r[3])

    def l4_unix(self, count, unit):
        return self._row("select gobbo.time_cell_from_unix(to_number(:c), :u) from dual",
                         {"c": str(count), "u": unit})[0]

    def l4_time_contains(self, a, b):
        return bool(self._row("select gobbo.time_contains(:a, :b) from dual", {"a": a, "b": b})[0])

    _L4 = (":pathInt, :depth, :temporal, :assignment, :metric, :point, :source, :createdAtMs, :factKind,"
           " :positionError, :pointValue, :lat, :lon, :alt, :latText, :lonText, :altText, :pointError")
    _L4F = ":pathInt, :depth, :temporal, :assignment, :metric, :point"

    def _l4_args(self, i):
        args = self._bd(**{k: i[k] for k in ("positionError", "lat", "lon", "alt", "pointError")})
        for k in ("pathInt", "depth", "temporal", "assignment", "metric", "point", "source", "factKind",
                  "pointValue", "latText", "lonText", "altText"):
            args[k] = i[k]
        args["createdAtMs"] = int(i["createdAtMs"])
        return args

    def l4_stamp(self, i):
        return tuple(self._row(
            f"select gobbo.stamp4_canonical({self._L4}), gobbo.stamp4_id({self._L4}),"
            f" gobbo.fact2_canonical({self._L4F}), gobbo.fact2_id({self._L4F}) from dual", self._l4_args(i)))

    def l4_vector(self, i):
        self.cur.execute(f"select column_value from table(gobbo.stamp4_vector({self._L4}))", self._l4_args(i))
        vec = [row[0] for row in self.cur.fetchall()]
        text = self._row(f"select gobbo.stamp4_vector_json({self._L4}) from dual", self._l4_args(i))[0]
        as_json = json.loads(text if isinstance(text, str) else text.read())
        if [bits(v) for v in vec] != [bits(v) for v in as_json]:
            raise AssertionError("stamp4_vector and stamp4_vector_json disagree")
        return vec

    def l4_record(self, i):
        args = self._bd(**{k: i[k] for k in ("lat", "lon", "alt", "positionError", "pointError")})
        for k in ("time", "assignment", "metric", "point", "source", "factKind", "latText", "lonText",
                  "altText", "positionErrorText", "pointValue"):
            args[k] = i[k]
        args["createdAtMs"] = int(i["createdAtMs"])
        r = self._row(
            "select t.v.path_int, t.v.depth, t.v.temporal, t.v.lat, t.v.lon, t.v.alt, t.v.position_error,"
            " t.v.stamp_id, t.v.fact_id, t.v.address from (select gobbo.make_record_4(:time, :assignment,"
            " :metric, :point, :source, :createdAtMs, :factKind, :lat, :lon, :alt, :latText, :lonText,"
            " :altText, :positionError, :positionErrorText, :pointError, :pointValue) v from dual) t", args)
        return {"pathInt": r[0], "depth": int(r[1]), "temporal": r[2], "lat": r[3], "lon": r[4], "alt": r[5],
                "positionError": r[6], "stampId": r[7], "factId": r[8], "address": r[9]}

    def l4_compare(self, pa, da, pb, db):
        r = self._row("select t.v.relation, to_char(t.v.centre_pm), to_char(t.v.edge_a_pm),"
                      " to_char(t.v.edge_b_pm) from (select gobbo.compare_voxels(:a, :b, :c, :d) v from dual) t",
                      {"a": str(pa), "b": da, "c": str(pb), "d": db})
        return r[0], int(r[1]), int(r[2]), int(r[3])

    @staticmethod
    def _level(r):
        return (int(r[0]), int(r[1]), r[2], int(r[3]), r[4], int(r[5]), int(r[6]), int(r[7]))

    def level_row(self, level):
        return self._level(self._row(
            "select t.v.voxel_level, to_char(t.v.edge_pm), t.v.dms_unit, t.v.dms_decimals, t.v.dm_unit,"
            " t.v.dm_decimals, t.v.dd_decimals, t.v.height_decimals"
            " from (select gobbo.level_row(:a) v from dual) t", {"a": level}))

    def level_table(self):
        self.cur.execute(
            "select voxel_level, to_char(edge_pm), dms_unit, dms_decimals, dm_unit, dm_decimals, dd_decimals,"
            " height_decimals from table(gobbo.level_table) order by voxel_level")
        return [self._level(r) for r in self.cur.fetchall()]


    # Directions by whole numbers (spec/DIRECTIONS.md). Whole numbers travel as text.

    def _dir(self, call: str, fields: str, args):
        names = "abcdefghij"
        binds = {names[i]: (str(a) if isinstance(a, int) else a) for i, a in enumerate(args)}
        marks = ", ".join(f"to_number(:{names[i]})" if isinstance(a, int) else f":{names[i]}"
                          for i, a in enumerate(args))
        cols = ", ".join(f"to_char(t.v.{f})" for f in fields.split())
        r = self._row(f"select {cols} from (select gobbo.{call}({marks}) v from dual) t", binds)
        return tuple(int(v) for v in r)

    def dir_point_of_voxel(self, path_int, depth):
        r = self._row("select to_char(t.v.x_pm), to_char(t.v.y_pm), to_char(t.v.z_pm) from"
                      " (select gobbo.point_of_voxel(:a, :b) v from dual) t", {"a": str(path_int), "b": depth})
        return tuple(int(v) for v in r)

    def dir_point_of_position(self, lat, lon, alt):
        r = self._row("select to_char(t.v.x_pm), to_char(t.v.y_pm), to_char(t.v.z_pm) from"
                      " (select gobbo.point_of_position(:a, :b, :c) v from dual) t", self._bd(a=lat, b=lon, c=alt))
        return tuple(int(v) for v in r)

    def dir_k(self, p):
        r = self._row("select to_char(gobbo.ellipsoid_k(to_number(:a), to_number(:b), to_number(:c))) from dual",
                      {"a": str(p[0]), "b": str(p[1]), "c": str(p[2])})
        return int(r[0])

    def dir_frame(self, p, kind):
        return self._dir("direction_frame", "north_x north_y north_z east_x east_y east_z down_x down_y down_z",
                         (*p, kind))

    def dir_to_ned(self, p, d, kind):
        return self._dir("to_ned", "north_pm east_pm down_pm", (*p, *d, kind))

    def dir_from_ned(self, p, ned, kind):
        return self._dir("from_ned", "x_pm y_pm z_pm", (*p, *ned, kind))

    def dir_azimuth_tilt(self, d):
        return self._dir("azimuth_tilt", "azimuth_pdeg tilt_pdeg distance_pm", d)

    def dir_from_azimuth_tilt(self, azimuth, tilt, distance):
        return self._dir("from_azimuth_tilt", "x_pm y_pm z_pm", (azimuth, tilt, distance))

    def dir_heading_pitch(self, ned):
        return self._dir("heading_pitch", "heading_pdeg pitch_pdeg distance_pm", ned)

    def dir_from_heading_pitch(self, heading, pitch, distance):
        return self._dir("from_heading_pitch", "north_pm east_pm down_pm", (heading, pitch, distance))

    def dir_heading_to_gobbo(self, p, heading, pitch, kind):
        return self._dir("heading_to_gobbo", "azimuth_pdeg tilt_pdeg", (*p, heading, pitch, kind))

    def dir_gobbo_to_heading(self, p, azimuth, tilt, kind):
        return self._dir("gobbo_to_heading", "heading_pdeg pitch_pdeg", (*p, azimuth, tilt, kind))


class Report:
    def __init__(self):
        self.passed = 0
        self.failed = []

    def check(self, group: str, name: str, got, want):
        if got == want:
            self.passed += 1
        else:
            self.failed.append(f"{group} / {name}: got {str(got)[:200]!r}, want {str(want)[:200]!r}")

    def refused(self, group: str, name: str, fn):
        try:
            got = fn()
        except Exception:
            self.passed += 1
        else:
            self.failed.append(f"{group} / {name}: was accepted ({str(got)[:80]!r}) but must be refused")


def load(name: str):
    return json.loads((PACK / name).read_text(encoding="utf-8"))


def xyz(d):
    return int(d["x"]), int(d["y"]), int(d["z"])


def run_datum(db, rep: Report):
    g = load("gobbo-golden-vectors.json")
    for p in g["points"]:
        lat, lon, alt = float(p["lat"]), float(p["lon"]), float(p["alt"])
        n = p["name"]
        rep.check("ecefPm", n, db.ecef_pm(lat, lon, alt), xyz(p["ecefPm"]))
        if "fxTrace" in p:
            got = db.fx_trace(lat, lon, alt)
            for k in TRACE_KEYS:
                rep.check("fxTrace", f"{n}.{k}", got[k], int(p["fxTrace"][k]))
        for v in p["voxels"]:
            d, want = int(v["depth"]), (int(v["pathInt"]), v["pathOct"], int(v["depth"]))
            tag = f"{n}@{d}"
            rep.check("voxel from lat/lon/alt", tag, db.voxel(lat, lon, alt, d), want)
            rep.check("path_int / path_oct", tag, db.path_scalars(lat, lon, alt, d), want[:2])
            rep.check("voxel from ECEF pm", tag, db.voxel_from_ecef_pm(*xyz(p["ecefPm"]), d), want)
            rep.check("bounds pm", tag, db.bounds_pm(want[0], d), xyz(v["minGPm"]) + xyz(v["maxGPm"]))
            rep.check("centre ECEF pm", tag, db.center_pm(want[0], d), xyz(v["centerEcefPm"]))
            rep.check("octal and back", tag, db.oct_int(want[0], d), (v["pathOct"], want[0]))
            if d <= 55:
                back = db.center_lla(want[0], d)
                rep.check("centre to lat/lon/alt and back", tag, db.voxel(*back, d), want)
        shallow = p["voxels"][0]
        deep = p["voxels"][-1]
        rep.check("ancestor", n, db.ancestor(int(deep["pathInt"]), int(deep["depth"]), int(shallow["depth"])),
                  int(shallow["pathInt"]))
        for s in p["sphereInVoxel"]:
            got = db.voxel_for_precision(lat, lon, alt, float(s["radiusM"]))
            rep.check("Sphere-in-Voxel depth", f"{n} r={s['radiusM']}", got[2], int(s["depth"]))
            rep.check("Sphere-in-Voxel voxel", f"{n} r={s['radiusM']}", got, db.voxel(lat, lon, alt, got[2]))


def canon_input(i):
    out = {k: i.get(k) for k in ("pathOct", "pathInt", "depth", "temporalMs", "assignment", "metric", "point",
                                 "pointValue", "lat", "lon", "alt", "source", "createdAtMs")}
    for k in ("lat", "lon", "alt"):
        if out[k] is not None:
            out[k] = float(out[k])
    return out


def run_stamp_id(db, rep: Report):
    c = load("stamp-canonical-v2-vectors.json")
    for case in c["cases"]:
        i = canon_input(case["input"])
        rep.check("canonical string", case["name"], db.canonical(i), case["canonical"])
        rep.check("stamp_id", case["name"], db.stamp_id(i), case["stampId"])
    for pair in c["nfcPairs"]:
        for key in ("inputNfc", "inputNfd"):
            i = canon_input(pair[key])
            rep.check("canonical string (NFC/NFD)", f"{pair['name']}.{key}", db.canonical(i), pair["canonical"])
            rep.check("stamp_id (NFC/NFD)", f"{pair['name']}.{key}", db.stamp_id(i), pair["stampId"])
    for case in c["rejected"]:
        i = canon_input(case["input"])
        rep.refused("stamp_id must refuse", case["name"], lambda: db.stamp_id(i))
    for case in c["jsNumberString"]:
        rep.check("number rule", case["valueRepr"], db.js_number(float(case["valueRepr"])), case["expected"])
    for text, want in (("1752444000", 1752444000000), ("1752444000000", 1752444000000),
                       ("1752444000000123", 1752444000000), ("1752444000000123456", 1752444000000),
                       ("1752444000000123456789012", 1752444000000), ("1752444000.75", 1752444000000),
                       ("last tuesday", None)):
        rep.check("temporal to milliseconds", text, db.temporal_ms(text), want)


def run_sentence(db, rep: Report):
    s = load("stamp-sentence-vectors.json")

    def args(i):
        out = {k: i.get(k) for k in ("depth", "time", "assignment", "metric", "point", "pathOct", "pathInt",
                                     "pointUnit", "pointError", "source", "issuedAt")}
        out["tense"] = i.get("tense", "present")
        if out["pointError"] is not None:
            out["pointError"] = float(out["pointError"])
        return out

    for case in s["cases"]:
        rep.check("sentence", case["name"], db.sentence(args(case["input"])), case["sentence"])
    for case in s["rejected"]:
        i = args(case["input"])
        rep.refused("sentence must refuse", case["name"], lambda: db.sentence(i))


def run_vector(db, rep: Report):
    v = load("stamp-vector-vectors.json")

    def args(i):
        out = {k: i.get(k) for k in ("pathInt", "depth", "temporal", "assignment", "metric", "point", "createdAt",
                                     "factKind", "pointValue", "lat", "lon", "alt", "pointUnit", "pointError",
                                     "positionErrorM")}
        out["source"] = i.get("source", "")
        for k in ("lat", "lon", "alt", "pointError", "positionErrorM"):
            if out[k] is not None:
                out[k] = float(out[k])
        return out

    def same(group, name, got, want):
        ok = len(got) == len(want) and all(bits(a) == bits(b) for a, b in zip(got, want))
        where = next((k for k, (a, b) in enumerate(zip(got, want)) if bits(a) != bits(b)), None)
        rep.check(group, name, ok, True) if ok else rep.check(
            group, name, f"{len(got)} numbers, first difference at index {where}", "512 identical numbers")

    native = hasattr(db, "has_native_vector") and db.has_native_vector()
    for case in v["cases"]:
        i = args(case["input"])
        same("STAMP vector", case["name"], db.vector(i), case["vector"])
        if hasattr(db, "vector_json"):
            same("STAMP vector as JSON text", case["name"], db.vector_json(i), case["vector"])
        if native:
            same("STAMP vector in a VECTOR column", case["name"], db.vector_native(i), case["vector"])
    for pair in v["nfcPairs"]:
        for key in ("inputNfc", "inputNfd"):
            same("STAMP vector (NFC/NFD)", f"{pair['name']}.{key}", db.vector(args(pair[key])), pair["vector"])
    for case in v["rejected"]:
        i = args(case["input"])
        rep.refused("STAMP vector must refuse", case["name"], lambda: db.vector(i))


def run_decimal_columns(db, rep: Report):
    """A latitude kept in a decimal column must reach the functions as the
    same float64 every other language reads from the same digits."""
    rng = random.Random(20261219)
    texts = ["38.870996167380284", "-77.05597707092063", "0.1", "-0.000001", "151.209", "89.999999999",
             "0.30000000000000004", "123456789.123", "-179.9999999"]
    for _ in range(300):
        whole = rng.randint(-180, 180)
        texts.append(f"{whole}.{rng.randint(0, 10 ** rng.randint(1, 15) - 1)}")
    bad = [t for t in texts if bits(db.decimal_as_float(t)) != bits(float(t))]
    rep.check("decimal column to float64", f"{len(texts)} values", bad[:5], [])


def run_line3(db, rep: Report):
    p = load("stamp-line-3-vectors.json")

    def f(h):
        return None if h is None else struct.unpack(">d", bytes.fromhex(h))[0]

    for n, c in enumerate(p["containment"]):
        call = lambda c=c: db.l3_voxel(f(c["lat"]), f(c["lon"]), f(c["alt"]), f(c["error"]))
        if c.get("refused"):
            rep.refused("line 3 containment", str(n), call)
        else:
            rep.check("line 3 containment", str(n), call(), (int(c["pathInt"]), c["depth"]))
    for c in p["time"]:
        if c.get("refused"):
            rep.refused("line 3 time", c["text"], lambda c=c: db.l3_time(c["text"]))
        else:
            rep.check("line 3 time", c["text"], db.l3_time(c["text"]), int(c["ms"]))
    for n, c in enumerate(p["stamps"]):
        i = dict(c["input"])
        for k in ("positionError", "lat", "lon", "alt", "pointError"):
            i[k] = f(i[k])
        if c.get("refused"):
            rep.refused("line 3 stamp", str(n), lambda i=i: db.l3_stamp(i))
        else:
            rep.check("line 3 stamp", str(n), db.l3_stamp(i),
                      (c["canonical"], c["stampId"], c["factCanonical"], c["factId"]))
            sha = hashlib.sha256(b"".join(struct.pack(">d", v) for v in db.l3_vector(i))).hexdigest()
            rep.check("line 3 vector", str(n), sha, c["vectorSha256"])
    for c in p["addresses"]["valid"]:
        want = (int(c["pathInt"]), c["depth"])
        rep.check("line 3 address", c["text"], db.l3_format(*want), c["text"])
        rep.check("line 3 address back", c["text"], db.l3_parse(c["text"]), want)
    for t in p["addresses"]["invalid"]:
        rep.refused("line 3 address", repr(t), lambda t=t: db.l3_parse(t))
    for n, c in enumerate(p["contains"]):
        rep.check("line 3 contains", str(n),
                  db.l3_contains(int(c["pathA"]), c["depthA"], int(c["pathB"]), c["depthB"]), c["contains"])


def run_line4(db, rep: Report):
    p = load("stamp-line-4-vectors.json")

    def f(h):
        return None if h is None else struct.unpack(">d", bytes.fromhex(h))[0]

    def h(x):
        return None if x is None else bits(x).hex()

    def sha(vec):
        return hashlib.sha256(b"".join(struct.pack(">d", v) for v in vec)).hexdigest()

    # A database with no empty text (Oracle: '' is NULL) cannot be given an
    # empty optional text, so it cannot be asked to refuse one.
    no_empty = getattr(db, "empty_text_is_null", False)
    not_put = 0

    for c in p["decimal"]:
        if c.get("refused"):
            rep.refused("line 4 decimal", repr(c["text"]), lambda c=c: db.l4_decimal(c["text"]))
        else:
            fx, x = db.l4_decimal(c["text"])
            rep.check("line 4 decimal", repr(c["text"]), (str(fx), h(x)), (c["fx"], c["float"]))
    for c in p["size"]:
        rep.check("line 4 size", c["rPm"], db.l4_size(int(c["rPm"])), c["depth"])
    for n, c in enumerate(p["voxelNumbers"]):
        call = lambda c=c: db.l4_voxel_numbers(f(c["lat"]), f(c["lon"]), f(c["alt"]), f(c["error"]))
        if c.get("refused"):
            rep.refused("line 4 voxel from numbers", str(n), call)
        else:
            rep.check("line 4 voxel from numbers", str(n), call(), (int(c["pathInt"]), c["depth"]))
    for n, c in enumerate(p["voxelText"]):
        call = lambda c=c: db.l4_voxel_text(c["lat"], c["lon"], c["alt"], c["error"])
        if no_empty and c.get("refused") and "" in (c["alt"], c["error"]):
            not_put += 1
        elif c.get("refused"):
            rep.refused("line 4 voxel from letters", str(n), call)
        else:
            rep.check("line 4 voxel from letters", str(n), call(), (int(c["pathInt"]), c["depth"]))
    for c in p["time"]:
        if c.get("refused"):
            rep.refused("line 4 time", repr(c["text"]), lambda c=c: db.l4_time(c["text"]))
        else:
            rep.check("line 4 time", c["text"], db.l4_time(c["text"]),
                      (c["canonical"], c["level"], int(c["startFs"]), int(c["endFs"])))
    for c in p["unix"]:
        call = lambda c=c: db.l4_unix(int(c["count"]), c["unit"])
        if c.get("refused"):
            rep.refused("line 4 Unix count", f"{c['count']} {c['unit']}", call)
        else:
            rep.check("line 4 Unix count", f"{c['count']} {c['unit']}", call(), c["text"])
    for c in p["timeContains"]:
        rep.check("line 4 time contains", f"{c['a']} / {c['b']}", db.l4_time_contains(c["a"], c["b"]), c["contains"])
    for n, c in enumerate(p["stamps"]):
        i = dict(c["input"])
        for k in ("positionError", "lat", "lon", "alt", "pointError"):
            i[k] = f(i[k])
        if c.get("refused"):
            rep.refused("line 4 stamp", str(n), lambda i=i: db.l4_stamp(i))
            rep.refused("line 4 vector", str(n), lambda i=i: db.l4_vector(i))
        else:
            rep.check("line 4 stamp", str(n), db.l4_stamp(i),
                      (c["canonical"], c["stampId"], c["factCanonical"], c["factId"]))
            rep.check("line 4 vector", str(n), sha(db.l4_vector(i)), c["vectorSha256"])

    def record_input(i):
        i = dict(i)
        for k in ("lat", "lon", "alt", "positionError", "pointError"):
            i[k] = f(i[k])
        return i

    def stamp_of(i, r):
        """The record as the stamp functions take it, for its vector."""
        return {"pathInt": r["pathInt"], "depth": r["depth"], "temporal": r["temporal"],
                "assignment": i["assignment"], "metric": i["metric"], "point": i["point"], "source": i["source"],
                "createdAtMs": i["createdAtMs"], "factKind": i["factKind"], "positionError": r["positionError"],
                "pointValue": i["pointValue"], "lat": r["lat"], "lon": r["lon"], "alt": r["alt"],
                "latText": i["latText"], "lonText": i["lonText"], "altText": i["altText"],
                "pointError": i["pointError"]}

    for n, c in enumerate(p["records"]):
        i = record_input(c["input"])
        if no_empty and c.get("refused") and "" in (i["altText"], i["positionErrorText"]):
            not_put += 1
            continue
        if c.get("refused"):
            rep.refused("line 4 record", str(n), lambda i=i: db.l4_record(i))
            continue
        r = db.l4_record(i)
        w = c["record"]
        got = (r["pathInt"], r["depth"], r["temporal"], h(r["lat"]), h(r["lon"]), h(r["alt"]), h(r["positionError"]),
               r["stampId"], r["factId"], r["address"])
        want = (w["pathInt"], w["depth"], w["temporal"], w["lat"], w["lon"], w["alt"], w["positionError"],
                w["stampId"], w["factId"], w["address"])
        rep.check("line 4 record", str(n), got, want)
        rep.check("line 4 record vector", str(n), sha(db.l4_vector(stamp_of(i, r))), w["vectorSha256"])
    for n, c in enumerate(p["compare"]):
        rep.check("line 4 compare", str(n),
                  db.l4_compare(int(c["pathA"]), c["depthA"], int(c["pathB"]), c["depthB"]),
                  (c["relation"], int(c["centrePm"]), int(c["edgeAPm"]), int(c["edgeBPm"])))

    # A table in a database is the database's own table: every value cell goes
    # through the record maker (spec section 12). Tables the reader refuses as
    # a whole (their headers) are a reader matter and are not run here.
    for n, c in enumerate(p["tables"]):
        if c.get("refused"):
            continue
        header = c["header"]
        at = {name: k for k, name in enumerate(header)}
        roles = [c["lat"], c["lon"], c["time"], c["assignment"]] + [x for x in (c["height"], c["error"]) if x is not None]
        values = c["metrics"] if c["metrics"] is not None else [name for name in header if name not in roles]
        stamp_ids, fact_ids, addresses, refused_rows = [], [], [], []
        for index, row in enumerate(c["rows"]):
            try:
                if len(row) != len(header) or any(row[at[r]] == "" for r in roles[:4]):
                    raise ValueError("the row is refused")

                def made(metric, point, row=row):
                    return db.l4_record({
                        "time": row[at[c["time"]]], "assignment": row[at[c["assignment"]]], "metric": metric,
                        "point": point, "source": c["source"], "createdAtMs": c["createdAtMs"],
                        "factKind": c["factKind"], "lat": None, "lon": None, "alt": None,
                        "latText": row[at[c["lat"]]], "lonText": row[at[c["lon"]]],
                        "altText": (row[at[c["height"]]] or None) if c["height"] is not None else None,
                        "positionError": None,
                        "positionErrorText": (row[at[c["error"]]] or None) if c["error"] is not None else None,
                        "pointError": None, "pointValue": None})

                made("", "")
                made_row = [made(name, row[at[name]]) for name in values if row[at[name]] != ""]
            except Exception:
                refused_rows.append(index)
                continue
            stamp_ids += [r["stampId"] for r in made_row]
            fact_ids += [r["factId"] for r in made_row]
            addresses += [r["address"] for r in made_row]
        rep.check("line 4 table", str(n), (stamp_ids, fact_ids, addresses, refused_rows),
                  (c["stampIds"], c["factIds"], c["addresses"], c["refusedRows"]))
    if not_put:
        print(f"  ({not_put} refusals of an empty height or error text not put: this database has no empty text)")


def run_levels(db, rep: Report):
    p = load("level-table-vectors.json")
    want = [(c["level"], int(c["edgePm"]), c["dmsUnit"], c["dmsDecimals"], c["dmUnit"], c["dmDecimals"],
             c["ddDecimals"], c["heightDecimals"]) for c in p["rows"]]
    for w in want:
        rep.check("level row", str(w[0]), db.level_row(w[0]), w)
    rep.check("level table", "all rows", db.level_table(), want)
    for level in p["refused"]:
        rep.refused("level row", str(level), lambda level=level: db.level_row(level))


def run_directions(db, rep: Report):
    p = load("direction-vectors.json")

    def three(c, k):
        return tuple(int(v) for v in c[k])

    def f(h):
        return None if h is None else struct.unpack(">d", bytes.fromhex(h))[0]

    def each(section, want, run):
        for n, c in enumerate(p[section]):
            if c.get("refused"):
                rep.refused(section, str(n), lambda c=c: run(c))
            else:
                try:
                    got = run(c)
                except Exception as exc:  # a refusal where an answer is due
                    got = f"refused: {exc}"
                rep.check(section, str(n), got, want(c))

    each("voxelPoints", lambda c: three(c, "point"), lambda c: db.dir_point_of_voxel(int(c["pathInt"]), c["depth"]))
    each("positionPoints", lambda c: three(c, "point"),
         lambda c: db.dir_point_of_position(f(c["lat"]), f(c["lon"]), f(c["alt"])))
    each("k", lambda c: int(c["k"]), lambda c: db.dir_k(three(c, "point")))
    each("frames", lambda c: three(c, "north") + three(c, "east") + three(c, "down"),
         lambda c: db.dir_frame(three(c, "point"), c["kind"]))
    each("toNed", lambda c: three(c, "ned"), lambda c: db.dir_to_ned(three(c, "point"), three(c, "delta"), c["kind"]))
    each("fromNed", lambda c: three(c, "delta"),
         lambda c: db.dir_from_ned(three(c, "point"), three(c, "ned"), c["kind"]))
    each("azimuthTilt", lambda c: (int(c["azimuth"]), int(c["tilt"]), int(c["distance"])),
         lambda c: db.dir_azimuth_tilt(three(c, "delta")))
    each("fromAzimuthTilt", lambda c: three(c, "delta"),
         lambda c: db.dir_from_azimuth_tilt(int(c["azimuth"]), int(c["tilt"]), int(c["distance"])))
    each("headingPitch", lambda c: (int(c["heading"]), int(c["pitch"]), int(c["distance"])),
         lambda c: db.dir_heading_pitch(three(c, "ned")))
    each("fromHeadingPitch", lambda c: three(c, "ned"),
         lambda c: db.dir_from_heading_pitch(int(c["heading"]), int(c["pitch"]), int(c["distance"])))
    each("headingToGobbo", lambda c: (int(c["azimuth"]), int(c["tilt"])),
         lambda c: db.dir_heading_to_gobbo(three(c, "point"), int(c["heading"]), int(c["pitch"]), c["kind"]))
    each("gobboToHeading", lambda c: (int(c["heading"]), int(c["pitch"])),
         lambda c: db.dir_gobbo_to_heading(three(c, "point"), int(c["azimuth"]), int(c["tilt"]), c["kind"]))


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[1] not in ("postgresql", "oracle"):
        print(__doc__)
        return 2
    db = PostgreSQL(sys.argv[2]) if sys.argv[1] == "postgresql" else Oracle(sys.argv[2])
    print(f"{db.name}: {db.server()}")
    print(f"Gobbo functions version {db.version()}")
    rep = Report()
    for title, fn in (("Gobbo Voxel address (gobbo-golden-vectors.json)", run_datum),
                      ("stamp_id (stamp-canonical-v2-vectors.json)", run_stamp_id),
                      ("STAMP sentence (stamp-sentence-vectors.json)", run_sentence),
                      ("STAMP vector (stamp-vector-vectors.json)", run_vector),
                      ("decimal columns", run_decimal_columns),
                      ("the exactitude line (stamp-line-3-vectors.json)", run_line3),
                      ("the size line (stamp-line-4-vectors.json)", run_line4),
                      ("the level table (level-table-vectors.json)", run_levels),
                      ("directions by whole numbers (direction-vectors.json)", run_directions)):
        before, failed_before = rep.passed, len(rep.failed)
        fn(db, rep)
        print(f"  {title}: {rep.passed - before} passed, {len(rep.failed) - failed_before} failed")
    for line in rep.failed:
        print("FAIL", line)
    print(f"{rep.passed} checks passed, {len(rep.failed)} failed")
    return 1 if rep.failed else 0


if __name__ == "__main__":
    sys.exit(main())
