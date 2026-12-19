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
    {
        /* The way back: the centre of the depth 22 Gobbo Voxel as a place
         * (the value the Python reference gives), and it lies in that voxel. */
        double lla[3] = {0, 0, 0};
        int rc = gobbo_voxel_center_lla("48752105195416256316", 22, lla);
        int near = rc == 0 && lla[0] > 38.871419317 && lla[0] < 38.871419320 &&
                   lla[1] > -77.056244870 && lla[1] < -77.056244868 &&
                   lla[2] > 30.110288 && lla[2] < 30.110289;
        printf("%s voxel centre as latitude, longitude, altitude\n", near ? "ok  " : "FAIL");
        if (!near) failed++;
        failed += check("centre lies in its own Gobbo Voxel",
            gobbo_voxel_path_int(lla[0], lla[1], lla[2], 22), "48752105195416256316");
    }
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

    /* The exactitude line (spec/STAMP_LINE_3.md); values from the Python
     * reference. The full pack runs in the Rust tests over the same code. */
    {
        double e5 = 5, pe = 3, zero = 0;
        double la = 38.5, lo = -77.25, al = 100.5;
        int64_t ms = 0;
        failed += check("line 3 voxel, error 5 m",
            gobbo_voxel_for_error(la, lo, al, &e5), "24961077860043419834183@25");
        failed += check("line 3 voxel, error not stated",
            gobbo_voxel_for_error(la, lo, al, NULL),
            "1012541610612083489266064261621341771985117742678865819@60");
        char *r = gobbo_voxel_for_error(la, lo, al, &zero);
        printf("%s line 3 zero error refused\n", r == NULL ? "ok  " : "FAIL");
        if (r != NULL) { failed++; gobbo_string_free(r); }
        r = gobbo_voxel_for_error(91, lo, al, NULL);
        printf("%s line 3 latitude 91 refused\n", r == NULL ? "ok  " : "FAIL");
        if (r != NULL) { failed++; gobbo_string_free(r); }
        failed += check("line 3 record ID",
            gobbo_stamp_id_3("24961077860043419834183", 25, 1752444000000LL,
                "callsign:GDL1", "ground_speed_kt", "452", "452", &la, &lo,
                &al, "38.5", "-77.25", "100.5", &e5, &pe, "raw_measurement",
                "adsb.lol", 1752444000123LL),
            "0f0ec2f8bc48b53c714e7846c27dbc91953289bb20e5fa09840a3383f7e4dc3f");
        failed += check("line 3 fact ID",
            gobbo_fact_id("24961077860043419834183", 25, 1752444000000LL,
                "callsign:GDL1", "ground_speed_kt", "452"),
            "fe74bde4512f03f544b7fd22575c11893ca2460dc4eb6da40ffa8b8b8ed84a42");
        failed += check("line 3 written address",
            gobbo_format_address("24961077860043419834183", 25),
            "gv1:25:24961077860043419834183:96");
        failed += check("line 3 written address read back",
            gobbo_parse_address("gv1:25:24961077860043419834183:96"),
            "24961077860043419834183@25");
        r = gobbo_parse_address("gv1:25:24961077860043419834184:96");
        printf("%s line 3 wrong check digits refused\n", r == NULL ? "ok  " : "FAIL");
        if (r != NULL) { failed++; gobbo_string_free(r); }
        {
            static double v3[512];
            int nz = 0, i;
            int vr = gobbo_stamp_vector_3("24961077860043419834183", 25,
                1752444000000LL, "callsign:GDL1", "ground_speed_kt", "452",
                "452", &la, &lo, &al, "38.5", "-77.25", "100.5", &e5, NULL,
                "raw_measurement", "adsb.lol", 1752444000123LL, v3);
            for (i = 0; i < 512; i++) if (v3[i] != 0.0) nz++;
            int good = vr == 0 && v3[0] == 1103088.0 && v3[1] == 259696960450.0
                && v3[6] == 25.0 && v3[7] == 1752444000000.0 && v3[8] == 0.0
                && v3[9] == 1752444000123.0 && v3[11] == 452.0
                && v3[14] == 1.0 && v3[15] == 5.0 && nz == 32;
            printf("%s line 3 vector\n", good ? "ok  " : "FAIL");
            if (!good) failed++;
            vr = gobbo_stamp_vector_3("24961077860043419834183", 25,
                1752444000000LL, "callsign:GDL1", "ground_speed_kt", "452",
                "452", &la, &lo, &al, "38.5", "-77.25", "100.5", NULL, NULL,
                "raw_measurement", "adsb.lol", 1752444000123LL, v3);
            good = vr == 0 && v3[14] == 0.0 && v3[15] == 0.0;
            printf("%s line 3 vector, error not stated\n", good ? "ok  " : "FAIL");
            if (!good) failed++;
            vr = gobbo_stamp_vector_3("24961077860043419834183", 25,
                1752444000000LL, "callsign:GDL1", "ground_speed_kt", "452",
                "452", &la, &lo, &al, "38.5", "-77.25", "100.5", &e5, NULL,
                "guess", "adsb.lol", 1752444000123LL, v3);
            printf("%s line 3 vector unknown fact kind refused\n", vr == -1 ? "ok  " : "FAIL");
            if (vr != -1) failed++;
        }
        int c = gobbo_voxel_contains("24961077860043419834183", 25,
            "1012541610612083489266064261621341771985117742678865819", 60);
        printf("%s line 3 containment\n", c == 1 ? "ok  " : "FAIL");
        if (c != 1) failed++;
        int t = gobbo_time_ms_from_text("1752444000", &ms);
        int tok = t == 0 && ms == 1752444000000LL
            && gobbo_time_ms_from_text(" 1752444000", &ms) == -1;
        printf("%s line 3 time text\n", tok ? "ok  " : "FAIL");
        if (!tok) failed++;
    }

    /* The size line (spec/STAMP_LINE_4.md); values from the Python
     * reference. The full pack runs in the Rust tests over the same code. */
    {
        double la = 13.4443, lo = 144.7937, al = 85, e5 = 5, zero = 0, twenty = 20;
        double d = 0;
        const char *sid = "3cf54dcfe26c263c51b5f5794ed6cc820b98fbc912a1c518914def09981b8f19";
        const char *fid = "f41801e082b8313e9f313a76989ed5a6c1fdcd251eaa3dc25b8aa033087b5303";
        failed += check("line 4 voxel from letters",
            gobbo_voxel_for_text("13.4443", "144.7937", "85", "5"),
            "134924688922145116500449@26");
        failed += check("line 4 voxel from numbers, same size on the equator",
            gobbo_voxel_for_error_4(0, 10, &zero, &e5), "264452604689373567934896@26");
        failed += check("line 4 two phones on the equator are apart",
            gobbo_compare_voxels("264452604689373567934896", 26, "264452608612547116542992", 26),
            "apart|1111777696190892222|14901161193847|14901161193847");
        failed += check("level table, level 0",
            gobbo_level_row(0), "0|1000000000000000000000|degree|0|degree|0|0|0");
        failed += check("level table, level 26",
            gobbo_level_row(26), "26|14901161193847|second|1|minute|3|4|0");
        failed += check("level table, level 60",
            gobbo_level_row(60), "60|867|second|11|minute|13|15|10");
        {
            char *r = gobbo_level_row(61);
            printf("%s level table refuses level 61\n", r == NULL ? "ok  " : "FAIL");
            if (r != NULL) { failed++; gobbo_string_free(r); }
            r = gobbo_level_row(-1);
            printf("%s level table refuses level -1\n", r == NULL ? "ok  " : "FAIL");
            if (r != NULL) { failed++; gobbo_string_free(r); }
        }
        failed += check("line 4 same Gobbo Voxel is the same location",
            gobbo_compare_voxels("264452604689373567934896", 26, "264452604689373567934896", 26),
            "same|0|14901161193847|14901161193847");
        {
            char *a = gobbo_voxel_for_error_4(0, twenty, &zero, &e5);
            int ok = a != NULL && strcmp(a, "264452608612547116542992@26") == 0;
            printf("%s line 4 second phone\n", ok ? "ok  " : "FAIL");
            if (!ok) failed++;
            gobbo_string_free(a);
        }
        {
            char *with_zero = gobbo_voxel_for_text("13.4443", "144.7937", "0", NULL);
            char *without = gobbo_voxel_for_text("13.4443", "144.7937", NULL, NULL);
            int ok = with_zero != NULL && without != NULL && strcmp(with_zero, without) == 0;
            printf("%s line 4 height not stated is the ellipsoid point\n", ok ? "ok  " : "FAIL");
            if (!ok) failed++;
            gobbo_string_free(with_zero);
            gobbo_string_free(without);
        }
        {
            char *r = gobbo_voxel_for_text("13,4443", "144.7937", NULL, NULL);
            printf("%s line 4 comma refused\n", r == NULL ? "ok  " : "FAIL");
            if (r != NULL) { failed++; gobbo_string_free(r); }
            r = gobbo_voxel_for_text("13.4443", "144.7937", NULL, "0");
            printf("%s line 4 zero error refused\n", r == NULL ? "ok  " : "FAIL");
            if (r != NULL) { failed++; gobbo_string_free(r); }
        }
        {
            int ok = gobbo_decimal_float64(" 007 ", &d) == 0 && d == 7.0
                && gobbo_decimal_float64("13.4443", &d) == 0 && d == 13.4443
                && gobbo_decimal_float64("1_000", &d) == -1;
            printf("%s line 4 decimal text\n", ok ? "ok  " : "FAIL");
            if (!ok) failed++;
        }
        failed += check("line 4 a year is the whole year",
            gobbo_time_cell("2026"), "2026|1|1767225600000000000000000|1798761600000000000000000");
        failed += check("line 4 Unix count with its unit",
            gobbo_time_cell_from_unix("1797640000000", "ms"), "2026-12-19T00:26:40.000");
        {
            char *r = gobbo_time_cell("1797640000000");
            int ok = r == NULL && gobbo_time_contains("2026", "2026-12-19") == 1
                && gobbo_time_contains("2026-12-19", "2026") == 0
                && gobbo_time_contains("2026", "12/19/2026") == -1;
            printf("%s line 4 time cells\n", ok ? "ok  " : "FAIL");
            if (!ok) failed++;
            if (r != NULL) gobbo_string_free(r);
        }
        failed += check("line 4 record from letters",
            gobbo_make_record_4("2026-12-19", "station:guam-1", "air_temperature_celsius", "29.5",
                "release-check", 1797653100000LL, "raw_measurement", NULL, NULL, NULL,
                "13.4443", "144.7937", "85", NULL, "5", NULL, NULL),
            "3cf54dcfe26c263c51b5f5794ed6cc820b98fbc912a1c518914def09981b8f19\n"
            "f41801e082b8313e9f313a76989ed5a6c1fdcd251eaa3dc25b8aa033087b5303\n"
            "gv1:26:134924688922145116500449:50\n2026-12-19\n13.4443\n144.7937\n85\n5");
        failed += check("line 4 record ID",
            gobbo_stamp_id_4("134924688922145116500449", 26, "2026-12-19", "station:guam-1",
                "air_temperature_celsius", "29.5", NULL, &la, &lo, &al, "13.4443", "144.7937", "85",
                &e5, NULL, "raw_measurement", "release-check", 1797653100000LL), sid);
        failed += check("line 4 fact ID",
            gobbo_fact_id_4("134924688922145116500449", 26, "2026-12-19", "station:guam-1",
                "air_temperature_celsius", "29.5"), fid);
        {
            static double v4[512];
            int vr = gobbo_stamp_vector_4("134924688922145116500449", 26, "2026-12-19", "station:guam-1",
                "air_temperature_celsius", "29.5", NULL, &la, &lo, &al, "13.4443", "144.7937", "85",
                &e5, NULL, "raw_measurement", "release-check", 1797653100000LL, v4);
            int good = vr == 0 && v4[6] == 26.0 && v4[7] == 1797638400000.0 && v4[8] == 0.0
                && v4[27] == 3.0 && v4[11] == 29.5 && v4[15] == 5.0;
            printf("%s line 4 vector\n", good ? "ok  " : "FAIL");
            if (!good) failed++;
        }
        {
            char *r = gobbo_make_record_4("2026-12-19", "a", "m", "x", "s", 0, "label", &la, &lo, NULL,
                "13.4443", "144.7937", NULL, NULL, NULL, NULL, NULL);
            printf("%s line 4 numbers and letters together refused\n", r == NULL ? "ok  " : "FAIL");
            if (r != NULL) { failed++; gobbo_string_free(r); }
        }
    }

    /* Directions by whole numbers (conformance/direction-vectors.json). */
    {
        double al = 85;
        failed += check("directions: point of a Gobbo Voxel",
            gobbo_point_of_voxel("134924688922145116500449", 26),
            "-5069635808467864990|3577060997486114502|1473270356655120850");
        failed += check("directions: point of a position",
            gobbo_point_of_position(13.4443, 144.7937, &al),
            "-5069630037603235347|3577065484337975281|1473275779545235632");
        failed += check("directions: K",
            gobbo_ellipsoid_k("-5069630037603235347", "3577065484337975281", "1473275779545235632"),
            "13324363996425992368539629");
        failed += check("directions: drone frame",
            gobbo_direction_frame("-5069630037603235347", "3577065484337975281", "1473275779545235632", "drone"),
            "189971423475821218162822432641|-134041383076382962704904552135|972596404417341323966282487978|-576522162459335829390841126827|-817081511351964923959826052939|0|794690540056808143113460375239|-560723382274860346470573008742|-232499965837544677187229690365");
        failed += check("directions: Gobbo frame",
            gobbo_direction_frame("-5069630037603235347", "3577065484337975281", "1473275779545235632", "gobbo"),
            "188767792217458703784376184110|-133192116404412097056548491779|972947367923393826976393269229|-576522162459335829390841126827|-817081511351964923959826052939|0|794977305848762906762014183834|-560925720514314045704612128169|-231026879931622079693058867022");
        failed += check("directions: to North, East, Down",
            gobbo_to_ned("-5069630037603235347", "3577065484337975281", "1473275779545235632", "1000000000000000", "-2000000000000000", "500000000000000", "drone"),
            "944352391837258|1057640860244594|1799887321687756");
        failed += check("directions: from North, East, Down",
            gobbo_from_ned("-5069630037603235347", "3577065484337975281", "1473275779545235632", "1000000000000000", "-2000000000000000", "500000000000000", "drone"),
            "1740361018422897|1219759948490117|856346421498569");
        failed += check("directions: Gobbo Azimuth and Tilt",
            gobbo_azimuth_tilt("1000000000000000", "-2000000000000000", "500000000000000"),
            "243434948822922|102604382648379|2291287847477920");
        failed += check("directions: from Gobbo Azimuth and Tilt",
            gobbo_from_azimuth_tilt("271500000000000", "60000000000000", "1000000000000000"),
            "-22669902228170|-865728638508029|-500000000000000");
        failed += check("directions: heading and pitch",
            gobbo_heading_pitch("1000000000000000", "-2000000000000000", "500000000000000"),
            "296565051177078|-12604382648379|2291287847477920");
        failed += check("directions: from heading and pitch",
            gobbo_from_heading_pitch("271500000000000", "-10000000000000", "1000000000000000"),
            "25779261643793|-984470283991373|173648177666930");
        failed += check("directions: true heading to Gobbo Azimuth and Tilt",
            gobbo_heading_to_gobbo("-5069630037603235347", "3577065484337975281", "1473275779545235632", "271500000000000", "-10000000000000", "drone"),
            "135279356683213|89123318696962");
        failed += check("directions: Gobbo Azimuth and Tilt to true heading",
            gobbo_gobbo_to_heading("-5069630037603235347", "3577065484337975281", "1473275779545235632", "135279356683213", "89123318696962", "drone"),
            "271500000000000|-10000000000000");
        failed += check("directions: the North Pole axis rule",
            gobbo_direction_frame("0", "0", "6356752314245000000", "drone"),
            "0|1000000000000000000000000000000|0|1000000000000000000000000000000|0|0|0|0|-1000000000000000000000000000000");
        {
            const char *names[] = {"frame name not gobbo or drone", "drone frame at the Earth's centre",
                "a number that is not whole", "a point outside the datum", "a displacement that is too long",
                "a heading above 360 degrees", "a pitch above 90 degrees"};
            char *r[7];
            int i;
            r[0] = gobbo_direction_frame("1", "2", "3", "ned");
            r[1] = gobbo_direction_frame("0", "0", "0", "drone");
            r[2] = gobbo_azimuth_tilt("1.5", "0", "0");
            r[3] = gobbo_ellipsoid_k("500000000000000000001", "0", "0");
            r[4] = gobbo_azimuth_tilt("2000000000000000000000", "1", "0");
            r[5] = gobbo_from_heading_pitch("360000000000001", "0", "1");
            r[6] = gobbo_from_heading_pitch("0", "90000000000001", "1");
            for (i = 0; i < 7; i++) {
                printf("%s directions refuse %s\n", r[i] == NULL ? "ok  " : "FAIL", names[i]);
                if (r[i] != NULL) { failed++; gobbo_string_free(r[i]); }
            }
        }
    }

    return failed;
}
