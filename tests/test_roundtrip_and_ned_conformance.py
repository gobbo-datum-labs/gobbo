# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

import math
import unittest

from gobbo.core.gobbo import (
    HAS_DEPS,
    gobbo_distance,
    gobbo_from_lla,
    gobbo_from_mgrs,
    gobbo_from_utm,
    gobbo_ghn_basis_from_ecef,
    gobbo_horizon_plane,
    gobbo_center_ecef_m,
    gobbo_ned_basis,
    gobbo_radial_vector,
    gobbo_radial_vector_from_ecef,
    gobbo_to_ecef,
    gobbo_to_lla,
    gobbo_to_mgrs,
    gobbo_to_utm,
    gobbo_voxel_to_ned,
    gobbo_voxels_to_ned,
    path_int_to_path_oct,
    path_oct_to_path_int,
)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _norm(a):
    return math.sqrt(_dot(a, a))


def _cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


class TestGobboRoundTripConformance(unittest.TestCase):
    @unittest.skipUnless(HAS_DEPS, "Precise round-trip conformance requires geospatial dependencies.")
    def test_legacy_round_trip_preserves_voxel_identity(self):
        seeds = [
            (37.7749, -122.4194, 30.0, 12),  # San Francisco
            (51.5074, -0.1278, 15.0, 12),    # London
            (-33.8688, 151.2093, 25.0, 12),  # Sydney
        ]
        for lat, lon, alt, depth in seeds:
            with self.subTest(lat=lat, lon=lon, depth=depth):
                base_path, base_depth = gobbo_from_lla(lat, lon, alt, depth)

                # Gobbo -> LLA -> Gobbo should preserve voxel identity.
                lla_lat, lla_lon, lla_alt = gobbo_to_lla(base_path, base_depth)
                lla_path, lla_depth = gobbo_from_lla(lla_lat, lla_lon, lla_alt, depth)
                self.assertEqual((lla_path, lla_depth), (base_path, base_depth))

                # Gobbo -> UTM -> Gobbo should preserve voxel identity.
                zone, easting, northing, hemisphere, utm_alt = gobbo_to_utm(base_path, base_depth)
                utm_path, utm_depth = gobbo_from_utm(
                    zone, easting, northing, hemisphere, utm_alt, depth
                )
                self.assertEqual((utm_path, utm_depth), (base_path, base_depth))

                # Gobbo -> MGRS -> Gobbo should preserve voxel identity.
                mgrs_value = gobbo_to_mgrs(base_path, base_depth, precision=5)
                mgrs_path, mgrs_depth = gobbo_from_mgrs(mgrs_value, alt=lla_alt, depth=depth)
                self.assertEqual((mgrs_path, mgrs_depth), (base_path, base_depth))


class TestGobboNedInvariantConformance(unittest.TestCase):
    def test_ned_basis_is_orthonormal_and_consistent(self):
        probes = [
            (0.0, 0.0, 0.0, 10),
            (37.7749, -122.4194, 30.0, 10),
            (-33.8688, 151.2093, 25.0, 10),
        ]
        for lat, lon, alt, depth in probes:
            with self.subTest(lat=lat, lon=lon, depth=depth):
                path_int, path_depth = gobbo_from_lla(lat, lon, alt, depth)
                north, east, down = gobbo_ned_basis(path_int, path_depth)

                self.assertAlmostEqual(_norm(north), 1.0, delta=1e-9)
                self.assertAlmostEqual(_norm(east), 1.0, delta=1e-9)
                self.assertAlmostEqual(_norm(down), 1.0, delta=1e-9)

                self.assertAlmostEqual(_dot(north, east), 0.0, delta=1e-9)
                self.assertAlmostEqual(_dot(north, down), 0.0, delta=1e-9)
                self.assertAlmostEqual(_dot(east, down), 0.0, delta=1e-9)

                right_hand_down = _cross(north, east)
                self.assertAlmostEqual(right_hand_down[0], down[0], delta=1e-9)
                self.assertAlmostEqual(right_hand_down[1], down[1], delta=1e-9)
                self.assertAlmostEqual(right_hand_down[2], down[2], delta=1e-9)

    def test_g_line_and_h_plane_match_radial_direction(self):
        path_int, depth = gobbo_from_lla(37.7749, -122.4194, 30.0, 10)
        center, _, _ = gobbo_to_ecef(path_int, depth)
        radial = gobbo_radial_vector(path_int, depth)
        h_plane_normal, h_plane_point = gobbo_horizon_plane(path_int, depth)

        self.assertEqual(h_plane_point, center)
        self.assertAlmostEqual(h_plane_normal[0], radial[0], delta=1e-9)
        self.assertAlmostEqual(h_plane_normal[1], radial[1], delta=1e-9)
        self.assertAlmostEqual(h_plane_normal[2], radial[2], delta=1e-9)

        # Down direction must point toward the ECEF origin.
        self.assertLess(_dot(radial, center), 0.0)

    def test_origin_conventions_match_ts_reference(self):
        # |P| < 1e-10: radial (G-Line) is (0,0,-1); basis is n=(0,0,1) e=(0,1,0) d=(0,0,-1).
        self.assertEqual(gobbo_radial_vector_from_ecef(0.0, 0.0, 0.0), (0.0, 0.0, -1.0))
        self.assertEqual(gobbo_radial_vector_from_ecef(1e-11, -1e-11, 0.0), (0.0, 0.0, -1.0))
        self.assertEqual(
            gobbo_ghn_basis_from_ecef(0.0, 0.0, 0.0),
            ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0), (0.0, 0.0, -1.0)),
        )
        # Root voxel (depth 0) centre is the origin -> same conventions.
        self.assertEqual(gobbo_radial_vector(0, 0), (0.0, 0.0, -1.0))
        self.assertEqual(
            gobbo_ned_basis(0, 0), ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0), (0.0, 0.0, -1.0))
        )

    def test_radial_is_the_down_vector_of_the_basis_at_the_same_point(self):
        for x, y, z in ((-5068944.867, 3576277.262, 1477537.951), (0.0, 0.0, 6356752.3), (6378137.0, 0.0, 0.0)):
            _, _, down = gobbo_ghn_basis_from_ecef(x, y, z)
            radial = gobbo_radial_vector_from_ecef(x, y, z)
            for i in range(3):
                self.assertAlmostEqual(radial[i], down[i], delta=1e-15)


class TestCenterToCenterVoxelVectors(unittest.TestCase):
    """Voxel-to-voxel vectors are centre -> centre; the segment frame is the GHN
    basis at the origin voxel's centre (centre doctrine, SDK 3.0)."""

    def test_distance_is_between_centers(self):
        a, d = gobbo_from_lla(13.4839, 144.796, 91.0, 20)
        b, _ = gobbo_from_lla(13.5839, 144.796, 91.0, 20)
        ca = gobbo_center_ecef_m(a, d)
        cb = gobbo_center_ecef_m(b, d)
        expected_km = _norm(tuple(cb[i] - ca[i] for i in range(3))) / 1000.0
        self.assertAlmostEqual(gobbo_distance(a, d, b, d), expected_km, places=9)

    def test_center_ecef_m_equals_decoded_center(self):
        for lat, lon, alt, depth in ((13.4839, 144.796, 91.0, 20), (-33.865, 151.209, 100.0, 40), (78.22, 15.63, 50.0, 8)):
            p, d = gobbo_from_lla(lat, lon, alt, depth)
            c_km, _, _ = gobbo_to_ecef(p, d)
            c_m = gobbo_center_ecef_m(p, d)
            for i in range(3):
                self.assertAlmostEqual(c_m[i], c_km[i] * 1000.0, delta=1e-6)

    def test_distance_across_depths_is_centre_to_centre(self):
        # Parent and child: the vector runs from the parent's centre (the seam
        # where its eight children meet) to the child's centre.
        child, d = gobbo_from_lla(13.4839, 144.796, 91.0, 22)
        parent = child // 8
        cc = gobbo_center_ecef_m(child, d)
        cp = gobbo_center_ecef_m(parent, d - 1)
        expected_km = _norm(tuple(cc[i] - cp[i] for i in range(3))) / 1000.0
        self.assertAlmostEqual(gobbo_distance(parent, d - 1, child, d), expected_km, places=12)
        # A child's centre is a quarter parent edge from the parent's centre on
        # each axis: |v| = sqrt(3) * edge_parent / 4.
        _, pmin, pmax = gobbo_to_ecef(parent, d - 1)
        edge_km = pmax[0] - pmin[0]
        self.assertAlmostEqual(gobbo_distance(parent, d - 1, child, d), math.sqrt(3) * edge_km / 4.0, places=9)

    def test_voxel_to_ned_is_center_delta_in_the_basis_at_ref_center(self):
        ref, d = gobbo_from_lla(39.7392, -104.9903, 1609.0, 26)
        tgt, _ = gobbo_from_lla(39.7482, -104.9903, 1609.0, 26)
        cr = gobbo_center_ecef_m(ref, d)
        ct = gobbo_center_ecef_m(tgt, d)
        delta = tuple(ct[i] - cr[i] for i in range(3))
        north, east, down = gobbo_ned_basis(ref, d)
        n, e, dn = gobbo_voxel_to_ned(ref, d, tgt, d)
        self.assertAlmostEqual(n, _dot(delta, north), delta=1e-6)
        self.assertAlmostEqual(e, _dot(delta, east), delta=1e-6)
        self.assertAlmostEqual(dn, _dot(delta, down), delta=1e-6)
        # ~1 km almost due Grid North, and Euclidean length is preserved (E1).
        self.assertGreater(n, 900.0)
        self.assertLess(abs(e), 50.0)
        self.assertAlmostEqual(math.sqrt(n * n + e * e + dn * dn), _norm(delta), delta=1e-6)
        self.assertEqual(gobbo_voxel_to_ned(ref, d, ref, d), (0.0, 0.0, 0.0))

    def test_voxels_to_ned_batch_matches_single(self):
        ref, d = gobbo_from_lla(39.7392, -104.9903, 1609.0, 26)
        tgt, _ = gobbo_from_lla(39.7482, -104.9903, 1609.0, 26)
        self.assertEqual(gobbo_voxels_to_ned(ref, d, [(tgt, d)]), [gobbo_voxel_to_ned(ref, d, tgt, d)])


class TestPathOctSingleImplementation(unittest.TestCase):
    def test_depth_padding_and_bare_digits(self):
        self.assertEqual(path_int_to_path_oct(0, 3), "000")
        self.assertEqual(path_int_to_path_oct(9, 3), "011")
        self.assertEqual(path_int_to_path_oct(100, 3), "144")
        self.assertEqual(path_int_to_path_oct(100), "144")
        self.assertEqual(path_int_to_path_oct(0), "0")
        self.assertEqual(path_oct_to_path_int("011"), 9)

    def test_more_digits_than_depth_raises_instead_of_truncating(self):
        with self.assertRaises(ValueError):
            path_int_to_path_oct(100, 1)

    def test_non_octal_character_raises_instead_of_coercing(self):
        with self.assertRaises(ValueError):
            path_oct_to_path_int("18")


if __name__ == "__main__":
    unittest.main()
