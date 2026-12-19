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

void gobbo_string_free(char *s);

#ifdef __cplusplus
}
#endif

#endif /* GOBBO_H */
