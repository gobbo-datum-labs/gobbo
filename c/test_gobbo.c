/* SPDX-License-Identifier: Apache-2.0 */
/* Copyright Gobbo Datum Labs. */

/* Checks the C interface against values from the conformance pack
 * (conformance/gobbo-golden-vectors.json, stamp-canonical-v2-vectors.json,
 * stamp-sentence-vectors.json, stamp-vector-vectors.json).
 * The full pack runs in the Rust tests over the same code. */
#include <stdio.h>
#include <string.h>

#include "gobbo.h"

static int check(const char *name, char *got, const char *want) {
    int ok = got != NULL && strcmp(got, want) == 0;
    printf("%s %s\n", ok ? "ok  " : "FAIL", name);
    if (!ok) printf("  got:  %s\n  want: %s\n", got ? got : "(null)", want);
    gobbo_string_free(got);
    return ok ? 0 : 1;
}

int main(void) {
    int failed = 0;
    double lat = 38.5, lon = -77.25, alt = 100.5, err = 3;

    failed += check("stamp_id gobbosa-motion-basic",
        gobbo_stamp_id("5222222126004010350053", "48752105195397304363", 22,
                       1752444000000LL, "callsign:GDL1", "motion.delta_g_peak",
                       "0.42", "", &lat, &lon, &alt, "gobbosa.motion",
                       1752444000123LL),
        "c246154f38cfd7b0942f66902cee13bb866473913449ca1417296e4cb6bca2f9");

    failed += check("sentence with unit, error and source",
        gobbo_stamp_sentence("52", NULL, 22, "1797562800000", "callsign:GDL1",
                             "ground_speed", "452", "kt", &err, "adsb.lol", 0,
                             NULL),
        "At 52@22 at 2026-12-18T03:00:00.000Z, callsign:GDL1's ground_speed of 452 kt \xC2\xB1" "3, per adsb.lol.");

    err = 5;
    failed += check("E-STAMP future tense",
        gobbo_stamp_sentence("52", NULL, 22, "1797562800000", "callsign:GDL1",
                             "ground_speed", "450", "kt", &err, "gdl.forecast",
                             1, "1797559200000"),
        "At 52@22 at 2026-12-18T03:00:00.000Z, callsign:GDL1's ground_speed will be 450 kt \xC2\xB1" "5, per gdl.forecast, issued 2026-12-18T02:00:00.000Z.");

    char *refused = gobbo_stamp_id(NULL, "1", 1, 0, "a\nb", "m", "1", NULL,
                                   NULL, NULL, NULL, "s", 0);
    printf("%s control character refused\n", refused == NULL ? "ok  " : "FAIL");
    if (refused != NULL) { failed++; gobbo_string_free(refused); }

    /* Datum: the "pentagon" point of gobbo-golden-vectors.json. */
    double plat = 38.870996167380284, plon = -77.05597707092063;
    failed += check("voxel path_int at depth 22",
        gobbo_voxel_path_int(plat, plon, 0, 22), "48752105195416256316");
    failed += check("voxel path_oct at depth 60",
        gobbo_voxel_path_oct(plat, plon, 0, 60),
        "522222212600412057747443266326471106065276701515240207452372");
    failed += check("ECEF picometres",
        gobbo_lla_to_ecef_pm(plat, plon, 0),
        "1113796394652687890,-4845977508123475344,3981177173667379825");
    failed += check("voxel centre at depth 22",
        gobbo_voxel_center_ecef_pm("48752105195416256316", 22),
        "1113772392272949219,-4845976829528808593,3981232643127441407");
    int d = gobbo_depth_for_precision(plat, plon, 0, 5);
    printf("%s depth for 5 m precision\n", d == 22 ? "ok  " : "FAIL");
    if (d != 22) failed++;
    char *bad = gobbo_voxel_path_int(plat, plon, 0, 61);
    printf("%s depth 61 refused\n", bad == NULL ? "ok  " : "FAIL");
    if (bad != NULL) { failed++; gobbo_string_free(bad); }

    /* STAMP vector: the "full-record" case of stamp-vector-vectors.json. */
    {
        static const int idx[] = {0, 1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14,
            15, 16, 17, 18, 19, 20, 21, 22, 34, 109, 144, 253, 298, 308, 364,
            374, 419, 435, 463, 479, 491};
        static const double val[] = {1103043.0, 556213378907.0, -4874825.0,
            -477600097656.0, 3949046.0, 134948730469.0, 22.0, 1752444000000.0,
            1752444000123.0, 1.0, 452.0, 1.0, 3.0, 1.0, 7.5, 1.0, 29.98, 1.0,
            -95.34, 1.0, 30.0, 1.0, -1.0, 1.0, 1.0, 1.0, -1.0, -1.0, 2.0, 1.0,
            -1.0, -1.0, 1.0, -1.0, 1.0};
        double want[GOBBO_STAMP_VECTOR_LENGTH] = {0};
        double got[GOBBO_STAMP_VECTOR_LENGTH];
        double vlat = 29.98, vlon = -95.34, valt = 30, verr = 3, vpos = 7.5;
        size_t k;
        for (k = 0; k < sizeof idx / sizeof idx[0]; k++) want[idx[k]] = val[k];
        int rc = gobbo_stamp_vector("48752105195397304363", 22, "1752444000000",
            "callsign:GDL1", "ground_speed", "452", "452.0", &vlat, &vlon,
            &valt, "adsb.lol", 1752444000123LL, "kt", &verr, &vpos,
            "raw_measurement", got);
        int same = rc == 0 && memcmp(got, want, sizeof want) == 0;
        printf("%s STAMP vector full-record\n", same ? "ok  " : "FAIL");
        if (!same) failed++;
        rc = gobbo_stamp_vector("48752105195397304363", 22, "1752444000000",
            "callsign:GDL1", "ground_speed", "452", NULL, NULL, NULL, NULL,
            "adsb.lol", 1752444000123LL, NULL, NULL, NULL, "guess", got);
        printf("%s STAMP vector unknown fact kind refused\n", rc == -1 ? "ok  " : "FAIL");
        if (rc != -1) failed++;
    }

    return failed;
}
