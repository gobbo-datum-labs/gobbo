/* SPDX-License-Identifier: Apache-2.0 */
/* Copyright Gobbo Datum Labs. */

/*
 * Runs the shared conformance pack on the board, through gobbo.h.
 *
 * The pack arrives as one case per line (split_pack.py copies the files in
 * conformance/ without changing a value). Every answer the C interface can
 * give is compared exactly: stamp_id, the STAMP sentence, the Gobbo Voxel
 * address from latitude, longitude and altitude, its exact centre, the
 * Sphere-in-Voxel depth and all 512 numbers of the STAMP vector, bit for
 * bit. The last line printed is
 *
 *     GOBBO-CONFORMANCE passed=<n> failed=<n> skipped=<n>
 *
 * The same file builds on a desktop for checking the program itself:
 *     cc -DGOBBO_HOST main.c cJSON.c -I<cJSON> -I../../../../c <libgobbo.a> -lm
 *     ./a.out pack.jsonl
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "gobbo.h"

#ifdef GOBBO_HOST
#include "cJSON.h"
#else
#include "cJSON.h"
#include "esp_heap_caps.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#endif

static int passed, failed, skipped;

/* ---- heap taken by the Gobbo library --------------------------------- */

#ifndef GOBBO_HOST
extern void *__real_malloc(size_t n);
extern void __real_free(void *p);

static int counting;
static size_t live_bytes, peak_bytes;

void *__wrap_malloc(size_t n) {
    void *p = __real_malloc(n);
    if (counting && p != NULL) {
        live_bytes += heap_caps_get_allocated_size(p);
        if (live_bytes > peak_bytes) peak_bytes = live_bytes;
    }
    return p;
}

void __wrap_free(void *p) {
    if (counting && p != NULL) {
        size_t n = heap_caps_get_allocated_size(p);
        live_bytes = live_bytes > n ? live_bytes - n : 0;
    }
    __real_free(p);
}

static void count_start(void) { live_bytes = 0; peak_bytes = 0; counting = 1; }
static size_t count_stop(void) { counting = 0; return peak_bytes; }
#else
static void count_start(void) {}
static size_t count_stop(void) { return 0; }
#endif

/* Largest heap use of one library call, by kind of call. */
static size_t peak_id, peak_sentence, peak_voxel, peak_vector;

static void note(size_t *slot) {
    size_t n = count_stop();
    if (n > *slot) *slot = n;
}

/* ---- reading a case -------------------------------------------------- */

static const char *text(const cJSON *o, const char *key) {
    const cJSON *v = cJSON_GetObjectItemCaseSensitive(o, key);
    return cJSON_IsString(v) ? v->valuestring : NULL;
}

static const double *number(const cJSON *o, const char *key, double *slot) {
    const cJSON *v = cJSON_GetObjectItemCaseSensitive(o, key);
    if (!cJSON_IsNumber(v)) return NULL;
    *slot = v->valuedouble;
    return slot;
}

static int64_t whole(const cJSON *o, const char *key) {
    const cJSON *v = cJSON_GetObjectItemCaseSensitive(o, key);
    return cJSON_IsNumber(v) ? (int64_t)v->valuedouble : 0;
}

static void result(int ok, const char *kind, const char *name, const char *got, const char *want) {
    if (ok) {
        passed++;
        return;
    }
    failed++;
    printf("FAIL %s %s\n  got:  %s\n  want: %s\n", kind, name ? name : "", got ? got : "(refused)", want ? want : "(refused)");
}

/* Compares a returned string with the expected one and releases it. */
static void same(const char *kind, const char *name, char *got, const char *want) {
    int ok = want == NULL ? got == NULL : (got != NULL && strcmp(got, want) == 0);
    result(ok, kind, name, got, want);
    gobbo_string_free(got);
}

/* ---- the calls ------------------------------------------------------- */

static char *stamp_id(const cJSON *in) {
    double lat, lon, alt;
    const char *path_int = text(in, "pathInt"), *assignment = text(in, "assignment");
    const char *metric = text(in, "metric"), *point = text(in, "point"), *source = text(in, "source");
    count_start();
    char *id = gobbo_stamp_id(text(in, "pathOct"), path_int ? path_int : "", whole(in, "depth"),
                              whole(in, "temporalMs"), assignment ? assignment : "", metric ? metric : "",
                              point ? point : "", text(in, "pointValue"), number(in, "lat", &lat),
                              number(in, "lon", &lon), number(in, "alt", &alt), source ? source : "",
                              whole(in, "createdAtMs"));
    note(&peak_id);
    return id;
}

/* tense: 0 present, 1 future, -1 a tense the standard does not have. */
static int tense_of(const cJSON *in) {
    const char *t = text(in, "tense");
    if (t == NULL || strcmp(t, "present") == 0) return 0;
    return strcmp(t, "future") == 0 ? 1 : -1;
}

static char *sentence(const cJSON *in, int future) {
    double err;
    count_start();
    char *s = gobbo_stamp_sentence(text(in, "pathOct"), text(in, "pathInt"), whole(in, "depth"), text(in, "time"),
                                   text(in, "assignment"), text(in, "metric"), text(in, "point"),
                                   text(in, "pointUnit"), number(in, "pointError", &err), text(in, "source"),
                                   future, text(in, "issuedAt"));
    note(&peak_sentence);
    return s;
}

static int vector(const cJSON *in, double *out) {
    double lat, lon, alt, err, pos;
    const char *kind = text(in, "factKind");
    count_start();
    int rc = gobbo_stamp_vector(text(in, "pathInt"), whole(in, "depth"), text(in, "temporal"),
                                text(in, "assignment"), text(in, "metric"), text(in, "point"),
                                text(in, "pointValue"), number(in, "lat", &lat), number(in, "lon", &lon),
                                number(in, "alt", &alt), text(in, "source"), whole(in, "createdAt"),
                                text(in, "pointUnit"), number(in, "pointError", &err),
                                number(in, "positionErrorM", &pos), kind ? kind : "", out);
    note(&peak_vector);
    return rc;
}

static double got_vec[GOBBO_STAMP_VECTOR_LENGTH];
static double want_vec[GOBBO_STAMP_VECTOR_LENGTH];

/* Reads the expected vector; returns 0 when it is not 512 numbers. */
static int expected_vector(const cJSON *c) {
    const cJSON *arr = cJSON_GetObjectItemCaseSensitive(c, "vector"), *x;
    int n = 0;
    cJSON_ArrayForEach(x, arr) {
        if (n < GOBBO_STAMP_VECTOR_LENGTH) want_vec[n] = x->valuedouble;
        n++;
    }
    return n == GOBBO_STAMP_VECTOR_LENGTH;
}

static void vector_same(const char *kind, const char *name, const cJSON *in) {
    int rc = vector(in, got_vec);
    /* Bit for bit: memcmp tells 0.0 from -0.0 as the standard requires. */
    int ok = rc == 0 && memcmp(got_vec, want_vec, sizeof want_vec) == 0;
    if (!ok && rc == 0) {
        int i;
        for (i = 0; i < GOBBO_STAMP_VECTOR_LENGTH; i++) {
            if (memcmp(&got_vec[i], &want_vec[i], sizeof(double)) != 0) {
                printf("  first difference at %d: got %.17g want %.17g\n", i, got_vec[i], want_vec[i]);
                break;
            }
        }
    }
    result(ok, kind, name, rc == 0 ? "a different vector" : NULL, "the expected vector");
}

static void xyz(const cJSON *o, char *buf, size_t n) {
    snprintf(buf, n, "%s,%s,%s", text(o, "x"), text(o, "y"), text(o, "z"));
}

static void run_case(const char *kind, const cJSON *c) {
    const char *name = text(c, "name");
    const cJSON *in = cJSON_GetObjectItemCaseSensitive(c, "input");
    char buf[200];

    if (strcmp(kind, "id") == 0) {
        same(kind, name, stamp_id(in), text(c, "stampId"));
    } else if (strcmp(kind, "id_pair") == 0) {
        same(kind, name, stamp_id(cJSON_GetObjectItemCaseSensitive(c, "inputNfc")), text(c, "stampId"));
        same(kind, name, stamp_id(cJSON_GetObjectItemCaseSensitive(c, "inputNfd")), text(c, "stampId"));
    } else if (strcmp(kind, "id_refused") == 0) {
        same(kind, name, stamp_id(in), NULL);
    } else if (strcmp(kind, "number") == 0) {
        /* The ECMAScript number rule, seen through the ± of a sentence.
         * A ± below zero is refused, so negative cases cannot be asked here. */
        double x = strtod(text(c, "valueRepr"), NULL);
        if (x < 0) {
            skipped++;
            return;
        }
        count_start();
        char *s = gobbo_stamp_sentence("7", NULL, 1, "1797562800000", "a", "m", "1", NULL, &x, NULL, 0, NULL);
        note(&peak_sentence);
        snprintf(buf, sizeof buf, "At 7@1 at 2026-12-18T03:00:00.000Z, a's m of 1 \xC2\xB1%s.", text(c, "expected"));
        same(kind, text(c, "valueRepr"), s, buf);
    } else if (strcmp(kind, "sentence") == 0) {
        same(kind, name, sentence(in, tense_of(in)), text(c, "sentence"));
    } else if (strcmp(kind, "sentence_refused") == 0) {
        if (tense_of(in) < 0) {
            skipped++; /* gobbo.h has only present and future; nothing to ask */
            return;
        }
        same(kind, name, sentence(in, tense_of(in)), NULL);
    } else if (strcmp(kind, "point") == 0) {
        double lat = 0, lon = 0, alt = 0;
        const cJSON *s;
        number(c, "lat", &lat);
        number(c, "lon", &lon);
        number(c, "alt", &alt);
        xyz(cJSON_GetObjectItemCaseSensitive(c, "ecefPm"), buf, sizeof buf);
        count_start();
        char *pm = gobbo_lla_to_ecef_pm(lat, lon, alt);
        note(&peak_voxel);
        same("point ecef picometres", name, pm, buf);
        cJSON_ArrayForEach(s, cJSON_GetObjectItemCaseSensitive(c, "sphereInVoxel")) {
            double radius = 0;
            number(s, "radiusM", &radius);
            count_start();
            int depth = gobbo_depth_for_precision(lat, lon, alt, radius);
            note(&peak_voxel);
            result(depth == (int)whole(s, "depth"), "point sphere-in-voxel depth", name, "another depth", "the expected depth");
        }
    } else if (strcmp(kind, "voxel") == 0) {
        double lat = 0, lon = 0, alt = 0;
        int depth = (int)whole(c, "depth");
        number(c, "lat", &lat);
        number(c, "lon", &lon);
        number(c, "alt", &alt);
        count_start();
        char *path_int = gobbo_voxel_path_int(lat, lon, alt, depth);
        note(&peak_voxel);
        same("voxel pathInt", name, path_int, text(c, "pathInt"));
        count_start();
        char *path_oct = gobbo_voxel_path_oct(lat, lon, alt, depth);
        note(&peak_voxel);
        same("voxel pathOct", name, path_oct, text(c, "pathOct"));
        xyz(cJSON_GetObjectItemCaseSensitive(c, "centerEcefPm"), buf, sizeof buf);
        count_start();
        char *centre = gobbo_voxel_center_ecef_pm(text(c, "pathInt"), depth);
        note(&peak_voxel);
        same("voxel centre", name, centre, buf);
        if (depth <= 50) {
            /* The way back: the centre as a place lies in the same voxel. */
            double lla[3] = {0, 0, 0};
            count_start();
            int rc = gobbo_voxel_center_lla(text(c, "pathInt"), depth, lla);
            char *back = rc == 0 ? gobbo_voxel_path_int(lla[0], lla[1], lla[2], depth) : NULL;
            note(&peak_voxel);
            same("voxel and back", name, back, text(c, "pathInt"));
        }
    } else if (strcmp(kind, "vector") == 0) {
        if (!expected_vector(c)) {
            result(0, kind, name, "a pack line without 512 numbers", "512 numbers");
            return;
        }
        vector_same(kind, name, in);
    } else if (strcmp(kind, "vector_pair") == 0) {
        if (!expected_vector(c)) {
            result(0, kind, name, "a pack line without 512 numbers", "512 numbers");
            return;
        }
        vector_same(kind, name, cJSON_GetObjectItemCaseSensitive(c, "inputNfc"));
        vector_same(kind, name, cJSON_GetObjectItemCaseSensitive(c, "inputNfd"));
    } else if (strcmp(kind, "vector_refused") == 0) {
        got_vec[0] = 12345.0;
        int rc = vector(in, got_vec);
        result(rc == -1 && got_vec[0] == 12345.0, kind, name, "a vector", NULL);
    } else if (strcmp(kind, "not_in_c") == 0) {
        skipped++; /* a text with U+0000 inside: C text cannot carry it */
    } else {
        result(0, "unknown kind", kind, NULL, NULL);
    }
}

static void run_pack(const char *start, const char *end) {
    const char *line = start;
    int lines = 0;
    while (line < end && *line != '\0') {
        const char *eol = memchr(line, '\n', (size_t)(end - line));
        size_t len = eol ? (size_t)(eol - line) : (size_t)(end - line);
        if (len > 0) {
            cJSON *root = cJSON_ParseWithLength(line, len);
            const char *kind = root ? text(root, "k") : NULL;
            if (kind == NULL) {
                result(0, "pack line", "not readable", NULL, NULL);
            } else {
                run_case(kind, cJSON_GetObjectItemCaseSensitive(root, "c"));
            }
            cJSON_Delete(root);
            lines++;
        }
        if (eol == NULL) break;
        line = eol + 1;
    }
    printf("pack lines read: %d\n", lines);
}

static void report(void) {
    printf("GOBBO-HEAP-PEAK-BYTES stamp_id=%u sentence=%u voxel=%u vector=%u\n", (unsigned)peak_id,
           (unsigned)peak_sentence, (unsigned)peak_voxel, (unsigned)peak_vector);
    printf("GOBBO-CONFORMANCE passed=%d failed=%d skipped=%d\n", passed, failed, skipped);
}

#ifdef GOBBO_HOST
int main(int argc, char **argv) {
    FILE *f = fopen(argc > 1 ? argv[1] : "pack.jsonl", "rb");
    if (f == NULL) return 2;
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    fseek(f, 0, SEEK_SET);
    char *data = malloc((size_t)n + 1);
    if (data == NULL || fread(data, 1, (size_t)n, f) != (size_t)n) return 2;
    data[n] = '\0';
    fclose(f);
    run_pack(data, data + n);
    report();
    return failed == 0 && passed > 0 ? 0 : 1;
}
#else
extern const char pack_start[] asm("_binary_pack_jsonl_start");
extern const char pack_end[] asm("_binary_pack_jsonl_end");

void app_main(void) {
    printf("GOBBO-CONFORMANCE start\n");
    run_pack(pack_start, pack_end);
    printf("GOBBO-STACK-USED-BYTES %u of %u (this program and the library together)\n",
           (unsigned)(CONFIG_ESP_MAIN_TASK_STACK_SIZE - uxTaskGetStackHighWaterMark(NULL)),
           (unsigned)CONFIG_ESP_MAIN_TASK_STACK_SIZE);
    report();
    fflush(stdout);
    for (;;) vTaskDelay(pdMS_TO_TICKS(1000));
}
#endif
