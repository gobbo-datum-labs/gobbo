import math
import unittest

from gobbo.core.gobbo import (
    HAS_DEPS,
    gobbo_from_lla,
    gobbo_from_mgrs,
    gobbo_from_utm,
    gobbo_horizon_plane,
    gobbo_ned_basis,
    gobbo_radial_vector,
    gobbo_to_ecef,
    gobbo_to_lla,
    gobbo_to_mgrs,
    gobbo_to_utm,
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


if __name__ == "__main__":
    unittest.main()
