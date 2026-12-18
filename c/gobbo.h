/* SPDX-License-Identifier: Apache-2.0 */
/* Copyright Gobbo Datum Labs. */

/*
 * Gobbo for C: the Gobbo Voxel address from latitude, longitude and
 * altitude, stamp_id and the STAMP sentence.
 *
 * This is the C interface to the Rust implementation in ../rust (built as
 * libgobbo.a / libgobbo.so with `cargo build --release`). It gives C, C++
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

void gobbo_string_free(char *s);

#ifdef __cplusplus
}
#endif

#endif /* GOBBO_H */
