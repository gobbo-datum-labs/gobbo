/* SPDX-License-Identifier: Apache-2.0 */
/* Copyright Gobbo Datum Labs. */

/*
 * Gobbo for C: the Gobbo Voxel address from latitude, longitude and
 * altitude, stamp_id and the STAMP sentence.
 *
 * This is the C interface to the Rust implementation in ../rust (built as
 * libgobbo.a / libgobbo.so with `cargo build --release`, or for ESP32 and
 * other small boards with ../embedded/build.sh). It gives C, C++
 * and any language with a C foreign-function interface the same stamp_id
 * the same sentence and the same Gobbo Voxel as every other Gobbo SDK.
 *
 * Text is NUL-terminated UTF-8. Optional text and optional numbers may be
 * NULL. A returned string belongs to the caller: release it with
 * gobbo_string_free. A NULL return means the input was refused.
 *
 * Licensed under the Apache License, Version 2.0.
 */
#ifndef GOBBO_H
#define GOBBO_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* stamp_id: 64 lowercase hex characters (spec/STAMP_CANONICAL_V2.md). */
char *gobbo_stamp_id(const char *path_oct,    /* optional */
                     const char *path_int,
                     int64_t depth,
                     int64_t temporal_ms,
                     const char *assignment,
                     const char *metric,
                     const char *point,
                     const char *point_value, /* optional */
                     const double *lat,       /* optional */
                     const double *lon,       /* optional */
                     const double *alt,       /* optional */
                     const char *source,
                     int64_t created_at_ms);

/* The STAMP sentence (spec/STAMP.md sections 2 and 4).
 * future != 0 gives the E-STAMP future tense. */
char *gobbo_stamp_sentence(const char *path_oct,    /* optional */
                           const char *path_int,    /* optional */
                           int64_t depth,
                           const char *time,
                           const char *assignment,
                           const char *metric,
                           const char *point,
                           const char *point_unit,  /* optional */
                           const double *point_error, /* optional */
                           const char *source,      /* optional */
                           int future,
                           const char *issued_at);  /* optional */

/* The Gobbo Voxel at depth (0 to 60) that holds a point: latitude and
 * longitude in degrees (WGS 84), altitude in metres above the ellipsoid
 * (spec/GOBBO_DATUM_V2_EXACT_TRANSFORM.md). Returned as the integer path in
 * decimal digits, or as octal digits, one per level. */
char *gobbo_voxel_path_int(double lat, double lon, double alt, int depth);
char *gobbo_voxel_path_oct(double lat, double lon, double alt, int depth);

/* Depth of the deepest Gobbo Voxel that fully holds a sphere of radius
 * precision_m metres around a point. -1 when the point is refused. */
int gobbo_depth_for_precision(double lat, double lon, double alt,
                              double precision_m);

/* A point in ECEF integer picometres, as "x,y,z" in decimal digits. */
char *gobbo_lla_to_ecef_pm(double lat, double lon, double alt);

/* The centre of a Gobbo Voxel in ECEF integer picometres, as "x,y,z". */
char *gobbo_voxel_center_ecef_pm(const char *path_int, int depth);

/* The way back from a Gobbo Voxel to a place: the centre of the Gobbo Voxel
 * as latitude and longitude in degrees and altitude in metres above the
 * ellipsoid. The centre is exact; the last step to degrees is float64, for
 * display. Writes three doubles to out_lla and returns 0; returns -1 when
 * the address is refused. */
int gobbo_voxel_center_lla(const char *path_int, int depth, double *out_lla);

/* The STAMP vector (spec/STAMP_VECTOR.md): the same 512 numbers for the same
 * STAMP data in every language. Writes GOBBO_STAMP_VECTOR_LENGTH doubles to
 * out and returns 0; returns -1 and writes nothing when the record is
 * refused. fact_kind NULL means "raw_measurement". */
#define GOBBO_STAMP_VECTOR_LENGTH 512
int gobbo_stamp_vector(const char *path_int,
                       int64_t depth,
                       const char *temporal,
                       const char *assignment,
                       const char *metric,
                       const char *point,
                       const char *point_value,        /* optional */
                       const double *lat,              /* optional */
                       const double *lon,              /* optional */
                       const double *alt,              /* optional */
                       const char *source,             /* optional */
                       int64_t created_at_ms,
                       const char *point_unit,         /* optional */
                       const double *point_error,      /* optional */
                       const double *position_error_m, /* optional */
                       const char *fact_kind,          /* optional */
                       double *out);

/* ---- The exactitude line (spec/STAMP_LINE_3.md) ---- */

/* The Gobbo Voxel of a position under identity epoch 3, as "pathInt@depth".
 * error_m is the stated position error in metres (strict containment, factor
 * 1.0). error_m NULL means the error is not stated: the depth-60 address of
 * the number as written, with no weight claimed. NULL return when refused
 * (latitude outside +-90, longitude outside +-180, error not finite or not
 * above 0, error box leaving the root voxel). */
char *gobbo_voxel_for_error(double lat, double lon, double alt,
                            const double *error_m /* optional */);

/* 1 when voxel A holds voxel B, 0 when not, -1 when an address is refused. */
int gobbo_voxel_contains(const char *path_a, int64_t depth_a,
                         const char *path_b, int64_t depth_b);

/* Time text (1 to 31 ASCII digits; scale by digit count) to integer
 * milliseconds. Returns 0 and writes out_ms, or -1 when refused. */
int gobbo_time_ms_from_text(const char *text, int64_t *out_ms);

/* The stampv:3 record ID. position_error NULL means "not stated". */
char *gobbo_stamp_id_3(const char *path_int,
                       int64_t depth,
                       int64_t temporal_ms,
                       const char *assignment,
                       const char *metric,
                       const char *point,
                       const char *point_value,      /* optional */
                       const double *lat,            /* optional */
                       const double *lon,            /* optional */
                       const double *alt,            /* optional */
                       const char *lat_text,         /* optional */
                       const char *lon_text,         /* optional */
                       const char *alt_text,         /* optional */
                       const double *position_error, /* optional */
                       const double *point_error,    /* optional */
                       const char *fact_kind,
                       const char *source,
                       int64_t created_at_ms);

/* The STAMP vector of a record of the exactitude line (the stampvec:1
 * vector unchanged): writes 512 doubles to out and returns 0, or returns -1
 * when the record is refused. Same arguments as gobbo_stamp_id_3. */
int gobbo_stamp_vector_3(const char *path_int,
                         int64_t depth,
                         int64_t temporal_ms,
                         const char *assignment,
                         const char *metric,
                         const char *point,
                         const char *point_value,      /* optional */
                         const double *lat,            /* optional */
                         const double *lon,            /* optional */
                         const double *alt,            /* optional */
                         const char *lat_text,         /* optional */
                         const char *lon_text,         /* optional */
                         const char *alt_text,         /* optional */
                         const double *position_error, /* optional */
                         const double *point_error,    /* optional */
                         const char *fact_kind,
                         const char *source,
                         int64_t created_at_ms,
                         double *out);

/* The factv:1 fact ID: the same for every record of the same fact. */
char *gobbo_fact_id(const char *path_int, int64_t depth, int64_t temporal_ms,
                    const char *assignment, const char *metric,
                    const char *point);

/* The written address "gv1:<depth>:<pathInt>:<cc>" and the way back
 * ("pathInt@depth"; NULL when the text or its check digits are wrong). */
char *gobbo_format_address(const char *path_int, int64_t depth);
char *gobbo_parse_address(const char *text);

/* ---- The size line (spec/STAMP_LINE_4.md) ---- */

/* The Gobbo Voxel of a position, as "pathInt@depth": the stated position at
 * the size the stated error calls for (the same error gives the same size
 * everywhere). alt NULL means the height is not stated (the point of the
 * ellipsoid). error NULL means the error is not stated: the position is read
 * as exact, depth 60. NULL return when refused. The position is given as
 * numbers, or as letters read by whole numbers with no float between. */
char *gobbo_voxel_for_error_4(double lat, double lon,
                              const double *alt,     /* optional */
                              const double *error_m  /* optional */);
char *gobbo_voxel_for_text(const char *lat, const char *lon,
                           const char *alt,   /* optional */
                           const char *error  /* optional */);

/* The float64 of a decimal text ("13.4443", "1e5", " 007 "), read by whole
 * numbers. Returns 0 and writes out_value, or -1 when refused. */
int gobbo_decimal_float64(const char *text, double *out_value);

/* A time text names a whole UTC cell: "2026" is the whole year, "2026-12-19"
 * the whole day, "2026-12-19T07:52:11.123" that millisecond. Returns
 * "canonical|level|startFs|endFs" (femtoseconds from 1970), NULL when
 * refused. */
char *gobbo_time_cell(const char *text);

/* The canonical time text of a Unix count (decimal digits) in a stated
 * unit: "s", "ms", "us", "ns" or "fs". */
char *gobbo_time_cell_from_unix(const char *count, const char *unit);

/* 1 when time cell A contains time cell B, 0 when not, -1 when refused. */
int gobbo_time_contains(const char *a, const char *b);

/* The stampv:4 record ID. temporal is the time text. position_error NULL
 * means "not stated"; alt NULL means the height is not stated. Text is
 * hashed exactly as written. */
char *gobbo_stamp_id_4(const char *path_int,
                       int64_t depth,
                       const char *temporal,
                       const char *assignment,
                       const char *metric,
                       const char *point,
                       const char *point_value,      /* optional */
                       const double *lat,            /* optional */
                       const double *lon,            /* optional */
                       const double *alt,            /* optional */
                       const char *lat_text,         /* optional */
                       const char *lon_text,         /* optional */
                       const char *alt_text,         /* optional */
                       const double *position_error, /* optional */
                       const double *point_error,    /* optional */
                       const char *fact_kind,
                       const char *source,
                       int64_t created_at_ms);

/* The STAMP vector of a record of the size line (stampvec:2): writes 512
 * doubles to out and returns 0, or returns -1 when the record is refused.
 * Same arguments as gobbo_stamp_id_4. */
int gobbo_stamp_vector_4(const char *path_int,
                         int64_t depth,
                         const char *temporal,
                         const char *assignment,
                         const char *metric,
                         const char *point,
                         const char *point_value,      /* optional */
                         const double *lat,            /* optional */
                         const double *lon,            /* optional */
                         const double *alt,            /* optional */
                         const char *lat_text,         /* optional */
                         const char *lon_text,         /* optional */
                         const char *alt_text,         /* optional */
                         const double *position_error, /* optional */
                         const double *point_error,    /* optional */
                         const char *fact_kind,
                         const char *source,
                         int64_t created_at_ms,
                         double *out);

/* The factv:2 fact ID: the same for every record of the same fact. */
char *gobbo_fact_id_4(const char *path_int, int64_t depth,
                      const char *temporal, const char *assignment,
                      const char *metric, const char *point);

/* Two Gobbo Voxels compared, as "relation|centrePm|edgeAPm|edgeBPm".
 * relation is "same", "a_holds_b", "b_holds_a" or "apart". Two records in
 * the same Gobbo Voxel are at the same location. The distance is centre to
 * centre in whole picometres; each edge says how far a fact may sit from
 * its centre. */
char *gobbo_compare_voxels(const char *path_a, int64_t depth_a,
                           const char *path_b, int64_t depth_b);

/* One row of the level table (spec/LEVELS.md), as
 * "level|edgePm|dmsUnit|dmsDecimals|dmUnit|dmDecimals|ddDecimals|heightDecimals".
 * edgePm is the edge of the Gobbo Voxel in whole picometres. The three
 * written forms of a latitude or longitude each name the smallest unit that
 * must be written ("degree", "minute" or "second") and its decimals;
 * heightDecimals is decimals of a metre. Levels run from 0 to 60; NULL for
 * any other level. */
char *gobbo_level_row(int64_t level);

/* A record of the size line from what a producer states. The position is
 * numbers (lat, lon, and alt when stated) or letters (lat_text, lon_text,
 * and alt_text when stated), never both. The position error is a number or
 * letters, or neither when none was recorded. Returns eight lines joined by
 * a line feed: stampId, factId, address, the canonical time text, lat, lon,
 * alt (empty when the height is not stated) and positionError ("not stated"
 * when there is none). NULL when refused. */
char *gobbo_make_record_4(const char *time,
                          const char *assignment,
                          const char *metric,
                          const char *point,
                          const char *source,
                          int64_t created_at_ms,
                          const char *fact_kind,
                          const double *lat,               /* optional */
                          const double *lon,               /* optional */
                          const double *alt,               /* optional */
                          const char *lat_text,            /* optional */
                          const char *lon_text,            /* optional */
                          const char *alt_text,            /* optional */
                          const double *position_error,    /* optional */
                          const char *position_error_text, /* optional */
                          const double *point_error,       /* optional */
                          const char *point_value);        /* optional */

/* ---- Directions by whole numbers (spec/DIRECTIONS.md) ----
 *
 * The G-Line, the H-Plane and the N-Line of a place, the North, East, Down
 * a drone uses there, and the turns between them and Gobbo Azimuth and
 * Gobbo Tilt, by whole-number maths. Whole numbers travel as decimal text,
 * with a leading "-" when below zero; answers are joined by "|". A point
 * and a displacement are whole picometres from the Earth's centre along the
 * Earth's axes; an angle is whole picodegrees (10^12 to the degree); a unit
 * direction is three numbers in parts of 10^30. kind is "gobbo" (Down is
 * the G-Line, North is the N-Line) or "drone" (Down is straight down
 * through the WGS 84 ellipsoid, North is true north). NULL when refused. */

/* The centre of a Gobbo Voxel, as "x|y|z". */
char *gobbo_point_of_voxel(const char *path_int, int64_t depth);

/* A stated position, as "x|y|z". alt NULL means the height is not stated. */
char *gobbo_point_of_position(double lat, double lon, const double *alt);

/* The whole number K that fixes straight down through the ellipsoid. */
char *gobbo_ellipsoid_k(const char *x, const char *y, const char *z);

/* North, East and Down at a point: nine numbers, North x, y, z, then East,
 * then Down. */
char *gobbo_direction_frame(const char *x, const char *y, const char *z,
                            const char *kind);

/* A displacement along the Earth's axes, as "north|east|down". */
char *gobbo_to_ned(const char *x, const char *y, const char *z,
                   const char *dx, const char *dy, const char *dz,
                   const char *kind);

/* A displacement given as North, East and Down, as "dx|dy|dz". */
char *gobbo_from_ned(const char *x, const char *y, const char *z,
                     const char *north, const char *east, const char *down,
                     const char *kind);

/* Gobbo Azimuth, Gobbo Tilt and distance, as "azimuth|tilt|distance". */
char *gobbo_azimuth_tilt(const char *dx, const char *dy, const char *dz);

/* The displacement with this Gobbo Azimuth, Tilt and distance, "dx|dy|dz". */
char *gobbo_from_azimuth_tilt(const char *azimuth, const char *tilt,
                              const char *distance);

/* Heading, pitch and distance of a displacement given as North, East and
 * Down, as "heading|pitch|distance". */
char *gobbo_heading_pitch(const char *north, const char *east,
                          const char *down);

/* The displacement with this heading, pitch and distance,
 * "north|east|down". */
char *gobbo_from_heading_pitch(const char *heading, const char *pitch,
                               const char *distance);

/* A heading and pitch at a point as Gobbo Azimuth and Tilt, "azimuth|tilt". */
char *gobbo_heading_to_gobbo(const char *x, const char *y, const char *z,
                             const char *heading, const char *pitch,
                             const char *kind);

/* A Gobbo Azimuth and Tilt as the heading and pitch at a point,
 * "heading|pitch". */
char *gobbo_gobbo_to_heading(const char *x, const char *y, const char *z,
                             const char *azimuth, const char *tilt,
                             const char *kind);

void gobbo_string_free(char *s);

#ifdef __cplusplus
}
#endif

#endif /* GOBBO_H */
