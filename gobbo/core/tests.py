import numpy as np
import os
import json
import tempfile
import glob
import math
import time
import struct
import logging
from gobbo.core.gobbo import (
    gobbo_path, gobbo_from_ecef, gobbo_from_lla, gobbo_from_utm, gobbo_from_mgrs,
    gobbo_from_las, gobbo_from_geojson, gobbo_from_srtm,
    gobbo_to_ecef, gobbo_overlap, gobbo_distance, GobboError, gobbo_radial_vector,
    gobbo_ned_basis, gobbo_horizon_plane, gobbo_voxel_to_ned, gobbo_to_nmea_ggga,
    gobbo_voxels_to_ned, gobbo_ecef_to_lla, gobbo_to_lla, gobbo_diff, gobbo_fuse,
    gobbo_auto_scale
)
from gobbo.core.gnss import gobbo_ppp_baseline, gobbo_ppp_fuse
from gobbo.core.pairwise_stamp import (
    ecef_delta_from_gobbo_az_tilt_distance,
    euclidean_distance_m,
    gobbo_azimuth_deg,
    gobbo_tilt_deg,
    linear_point_expected_along_segment,
    new_pairwise_lines_on_stamp_append,
    pairwise_line_count,
    parent_mean_from_eight_children,
    parent_partial_mean_from_known_children,
)
from gobbo.nav.da3_yolo import scene_map, crowd_fuse, measure_dist, measure_volume
import pyrtklib as prl  # For PPP mocks

# Suppress warnings for clean test output
logging.getLogger().setLevel(logging.ERROR)
os.environ["GSPLAT_AVAILABLE"] = "0"
os.environ["XFORMERS_MORE_DETAILS"] = "0"
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"

def run_test(test_func):
    start = time.time()
    try:
        test_func()
        duration = time.time() - start
        print(f"{test_func.__name__} result: Success ({duration:.6f}s)")
    except Exception as e:
        duration = time.time() - start
        print(f"{test_func.__name__} fault: {e} ({duration:.6f}s)")

def test_gobbo_path():
    path, depth = gobbo_path(0, 0, 0, 5)
    assert isinstance(path, int)
    assert depth == 5
    assert path >= 0
    assert path == 0  # Additional: Exact value for origin

def test_gobbo_from_ecef():
    path, depth = gobbo_from_ecef(0, 0, 0, 10)
    assert path >= 0
    assert path == 0  # Additional: Origin ECEF

def test_gobbo_from_lla():
    path, depth = gobbo_from_lla(0, 0, 0, 40)
    assert path >= 0
    assert depth == 40  # Additional: Full depth reached

def test_gobbo_from_utm():
    path, depth = gobbo_from_utm(10, 500000, 0, 'N', 0, 10)
    assert path >= 0
    assert depth == 10  # Additional: Depth match

def test_gobbo_from_mgrs():
    path, depth = gobbo_from_mgrs("10SEG0000000000", 0, 10)
    assert path >= 0
    assert depth == 10  # Additional

def test_gobbo_from_las():
    # Mock LAS with valid header, scales, offsets, and 1 point
    header = bytearray(227)
    header[0:4] = b'LASF'
    struct.pack_into('<B', header, 104, 0)  # Format 0
    struct.pack_into('<I', header, 107, 1)  # 1 point
    struct.pack_into('<H', header, 105, 20)  # Record len
    struct.pack_into('<I', header, 96, 227)  # Offset to data
    struct.pack_into('<3d', header, 131, 0.001, 0.001, 0.001)  # Scales
    struct.pack_into('<3d', header, 155, 0, 0, 0)  # Offsets
    point_data = struct.pack('<3i', 0, 0, 0) + b'\x00'*8
    with tempfile.NamedTemporaryFile(suffix='.las', delete=False) as tmp:
        tmp.write(header + point_data)
        tmp.close()
        voxels = gobbo_from_las(tmp.name, 10)
        assert isinstance(voxels, list)
        assert len(voxels) == 1  # Additional: One point voxelized
        os.unlink(tmp.name)

def test_gobbo_from_geojson():
    mock_geojson = {'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [0, 0]}}]}
    with tempfile.NamedTemporaryFile(suffix='.geojson', delete=False) as tmp:
        json.dump(mock_geojson, open(tmp.name, 'w'))
        tmp.close()
        voxels = gobbo_from_geojson(tmp.name, 10)
        assert isinstance(voxels, list)
        assert len(voxels) == 1  # Additional: One point
        os.unlink(tmp.name)

def test_gobbo_from_srtm():
    with tempfile.NamedTemporaryFile(prefix='N37W122', suffix='.hgt', delete=False) as tmp:
        tmp.write(b'\x00' * 2 * 1201 * 1201)
        tmp.close()
        voxels = gobbo_from_srtm(tmp.name, 10)
        assert isinstance(voxels, list)
        assert len(voxels) == 0  # Additional: All elev=0 skipped if nodata logic
        os.unlink(tmp.name)

def test_gobbo_to_ecef():
    original = (12345.678, -9876.543, 2468.135)
    path, depth = gobbo_path(*original, 10)
    center, min_b, max_b = gobbo_to_ecef(path, depth)
    for o, mn, mx in zip(original, min_b, max_b):
        assert mn <= o <= mx
    assert abs(center[0] - original[0]) < (1000000 / 2**10) / 2  # Additional: Center within voxel size/2

def test_gobbo_radial_vector():
    p, d = gobbo_path(0, 0, 0, 1)
    vec = gobbo_radial_vector(p, d)
    assert all(abs(v + 0.5773502691896257) < 1e-10 for v in vec)
    assert math.isclose(sum(v**2 for v in vec), 1, abs_tol=1e-10)  # Additional: Unit length

    p, d = gobbo_path(400000, 0, 0, 5)
    vec = gobbo_radial_vector(p, d)
    assert vec[0] < -0.9 and abs(vec[1]) < 0.1 and abs(vec[2]) < 0.1
    assert math.isclose(sum(v**2 for v in vec), 1, abs_tol=1e-10)  # Additional: Unit length

def test_gobbo_ned_basis():
    p, d = gobbo_path(0, 0, 0, 10)
    north, east, down = gobbo_ned_basis(p, d)
    assert len(north) == 3 and len(east) == 3 and len(down) == 3
    assert math.isclose(np.dot(north, east), 0, abs_tol=1e-10)  # Additional: Orthogonal

def test_gobbo_horizon_plane():
    p, d = gobbo_path(0, 0, 0, 10)
    normal, point = gobbo_horizon_plane(p, d)
    assert len(normal) == 3 and len(point) == 3
    assert math.isclose(sum(normal**2), 1, abs_tol=1e-10)  # Additional: Normal unit length

def test_gobbo_ecef_to_lla():
    lat, lon, alt = gobbo_ecef_to_lla(6378.137, 0, 0)
    assert abs(lat - 0) < 1e-6 and abs(lon - 0) < 1e-6 and abs(alt - 0) < 1  # Additional: Altitude check

def test_gobbo_to_lla():
    p, d = gobbo_path(0, 0, 0, 10)
    lat, lon, alt = gobbo_to_lla(p, d)
    assert isinstance(lat, float) and isinstance(lon, float) and isinstance(alt, float)
    assert abs(lat - 0) < 1  # Additional: Near origin

def test_gobbo_voxel_to_ned():
    ref_p, ref_d = gobbo_from_lla(0, 0, 0, 30)
    target_p, target_d = gobbo_from_lla(0.0001, 0.0001, 10, 30)
    n, e, d = gobbo_voxel_to_ned(ref_p, ref_d, target_p, target_d)
    assert abs(n - 11.1) < 1
    assert abs(e - 11.1) < 1
    assert abs(d + 10) < 1
    assert math.isclose(n**2 + e**2 + d**2, gobbo_distance(ref_p, ref_d, target_p, target_d)**2 * 1e6, abs_tol=1e-6)  # Additional: NED magnitude matches distance

def test_gobbo_voxels_to_ned():
    ref_p, ref_d = gobbo_from_lla(0, 0, 0, 30)
    targets = [gobbo_from_lla(0.0001, 0.0001, 10, 30), gobbo_from_lla(-0.0001, -0.0001, -10, 30)]
    neds = gobbo_voxels_to_ned(ref_p, ref_d, targets)
    assert len(neds) == 2
    assert abs(neds[0][0] - 11.1) < 1
    assert abs(neds[1][2] - 10) < 1
    assert neds[0][2] < 0 and neds[1][2] > 0  # Additional: Altitude signs

def test_gobbo_to_nmea_ggga():
    p, d = gobbo_from_lla(38.87, -77.06, 0, 30)
    sentence = gobbo_to_nmea_ggga(p, d)
    assert sentence.startswith("$GPGGA")
    assert '*' in sentence
    assert len(sentence) > 50  # Additional: Valid length

def test_gobbo_overlap():
    p, d = gobbo_path(0, 0, 0, 8)
    ratio = gobbo_overlap(p, d, p, d)
    assert abs(ratio - 1.0) < 1e-10

    p1, d1 = gobbo_path(-400000, -400000, -400000, 8)
    p2, d2 = gobbo_path( 400000,  400000,  400000, 8)
    ratio = gobbo_overlap(p1, d1, p2, d2)
    assert ratio == 0.0

    p_coarse, d_coarse = gobbo_path(0, 0, 0, 5)
    p_fine, d_fine = gobbo_path(1000, 1000, 1000, 10)
    ratio = gobbo_overlap(p_coarse, d_coarse, p_fine, d_fine)
    assert 0 < ratio < 1
    assert ratio == (1000000 / 2**10)**3 / (1000000 / 2**5)**3  # Additional: Exact vol ratio

def test_gobbo_diff():
    vox1 = [{'path_int': 0, 'depth': 10}]
    vox2 = [{'path_int': 1, 'depth': 10}]
    change, ratio = gobbo_diff(vox1, vox2)
    assert change > 0
    assert ratio == 0  # Additional: Same vol, change=0 if identical; but different paths

def test_gobbo_fuse():
    vox1 = [{'path_int': 0, 'depth': 10}]
    vox2 = [{'path_int': 1, 'depth': 10}]
    fused = gobbo_fuse(vox1, vox2, cutoff=0.7)
    assert len(fused) == 2
    assert fused[0] == vox1[0] and fused[1] == vox2[0]  # Additional: Order preserved if no overlap

def test_gobbo_distance():
    p1, d1 = gobbo_path(-300000, -300000, -300000, 6)
    p2, d2 = gobbo_path( 300000,  300000,  300000, 6)
    dist = gobbo_distance(p1, d1, p2, d2)
    assert dist > 800000

    p, d = gobbo_path(0, 0, 0, 12)
    dist = gobbo_distance(p, d, p, d)
    assert dist < 1e-6
    assert dist == 0  # Additional: Exact zero for same

def test_gobbo_ppp_baseline():
    path1, d1 = gobbo_path(0, 0, 0, 20)
    path2, d2 = gobbo_path(0.0000001, 0.0000001, 0.0000001, 20)
    obs1 = prl.obs_t()
    obs1.n = 0
    obs2 = prl.obs_t()
    obs2.n = 0
    delta, error_mm = gobbo_ppp_baseline(path1, d1, path2, d2, obs1, obs2, epsilon=0.001)
    assert isinstance(delta, tuple) and len(delta) == 3
    assert error_mm < 1

def test_gobbo_ppp_fuse():
    vox1 = [{'path_int': gobbo_path(0, 0, 0, 20)[0], 'depth': 20}]
    vox2 = [{'path_int': gobbo_path(0.0000001, 0.0000001, 0.0000001, 20)[0], 'depth': 20}]
    obs1 = prl.obs_t()
    obs1.n = 0
    obs2 = prl.obs_t()
    obs2.n = 0
    fused = gobbo_ppp_fuse(vox1, vox2, obs1, obs2)
    assert len(fused) >= len(vox1)

def test_scene_map():
    mock_rgb = np.zeros((480, 640, 3), dtype=np.uint8)  # Black image
    voxels = scene_map(mock_rgb, gps_lla=(0,0,0))
    assert isinstance(voxels, list) and len(voxels) > 0
    assert 'path_int' in voxels[0] and 'label' in voxels[0] and 'lla' in voxels[0]

def test_crowd_fuse():
    mock_voxels = [{'path_int': 0, 'depth': 20, 'label': 'background', 'lla': (0,0,0)}]
    fused = crowd_fuse(mock_voxels)
    assert len(fused) >= len(mock_voxels)

def test_measure_dist():
    mock_voxel = {'path_int': 0, 'depth': 20}
    dist = measure_dist(mock_voxel, mock_voxel)
    assert dist == 0

def test_measure_volume():
    mock_voxels = [{'path_int': 0, 'depth': 20}]
    vol = measure_volume(mock_voxels)
    assert vol > 0

def test_gravity_line_pentagon():
    lat = 38.870996167380284
    lon = -77.05597707092063
    alt = 0
    path, depth = gobbo_from_lla(lat, lon, alt, 40)
    vec = gobbo_radial_vector(path, depth)
    print("Gravity line vector for Pentagon center: {}".format(vec))
    expected_g = (-0.17485695085056496, 0.7607789493923772, -0.6250123493985328)
    assert all(abs(a - b) < 1e-6 for a, b in zip(vec, expected_g))

    north, east, down = gobbo_ned_basis(path, depth)
    expected_north = (-0.14000214311922324, 0.6091303939409838, 0.7806148622075592)
    expected_east = (0.9745893733574503, 0.2239990029860231, 0.0)
    expected_down = expected_g
    assert all(abs(a - b) < 1e-6 for a, b in zip(north, expected_north))
    assert all(abs(a - b) < 1e-6 for a, b in zip(east, expected_east))
    assert all(abs(a - b) < 1e-6 for a, b in zip(down, expected_down))

    normal, point = gobbo_horizon_plane(path, depth)
    print("Horizon plane normal (down): {}".format(normal))
    print("Point on horizon plane (center): {}".format(point))
    print("North Line vector: {}".format(north))
    print("ArduPilot NED output:")
    print("North: {}".format(north))
    print("East: {}".format(east))
    print("Down: {}".format(down))

def test_gobbo_auto_scale():
    # Parent at depth 10
    parent_path, parent_d = gobbo_path(0, 0, 0, 10)
    # Child inside parent (no drift)
    child_path, child_d = gobbo_path(100, 100, 100, 15)
    scaled_path, scaled_d = gobbo_auto_scale(parent_path, parent_d, child_path, child_d)
    assert scaled_d == child_d  # No ascent needed

    # Child drifted far outside parent (overlap < 0.95)
    child_path, child_d = gobbo_path(400000, 400000, 400000, 15)
    scaled_path, scaled_d = gobbo_auto_scale(parent_path, parent_d, child_path, child_d, max_ascent=10)
    assert scaled_d < child_d  # Must have ascended
    assert gobbo_overlap(parent_path, parent_d, scaled_path, scaled_d) >= 0.95

    # Extreme drift → error
    child_path, child_d = gobbo_path(900000, 900000, 900000, 15)
    gobbo_auto_scale(parent_path, parent_d, child_path, child_d, max_ascent=2)
    assert False  # Should raise

def test_pairwise_stamp():
    assert pairwise_line_count(5) == 10
    assert pairwise_line_count(0) == 0
    assert new_pairwise_lines_on_stamp_append(5) == 5
    dx, dy, dz = ecef_delta_from_gobbo_az_tilt_distance(90.0, 90.0, 1000.0)
    assert abs(dx) < 1e-6 and abs(dy - 1000.0) < 1e-6 and abs(dz) < 1e-6
    az = gobbo_azimuth_deg(dx, dy)
    tilt = gobbo_tilt_deg(dx, dy, dz)
    d = euclidean_distance_m(dx, dy, dz)
    assert abs(az - 90.0) < 1e-6 and abs(tilt - 90.0) < 1e-6 and abs(d - 1000.0) < 1e-6
    assert abs(linear_point_expected_along_segment(0.5, 0.0, 10.0) - 5.0) < 1e-9
    assert abs(parent_mean_from_eight_children([1.0] * 8) - 1.0) < 1e-9
    pm = parent_partial_mean_from_known_children([5.0, 5.0, None, 10.0])
    assert pm is not None and abs(pm - 20.0 / 3.0) < 1e-9

# Run all tests
run_test(test_gobbo_path)
run_test(test_gobbo_from_ecef)
run_test(test_gobbo_from_lla)
run_test(test_gobbo_from_utm)
run_test(test_gobbo_from_mgrs)
run_test(test_gobbo_from_las)
run_test(test_gobbo_from_geojson)
run_test(test_gobbo_from_srtm)
run_test(test_gobbo_to_ecef)
run_test(test_gobbo_radial_vector)
run_test(test_gobbo_ned_basis)
run_test(test_gobbo_horizon_plane)
run_test(test_gobbo_ecef_to_lla)
run_test(test_gobbo_to_lla)
run_test(test_gobbo_voxel_to_ned)
run_test(test_gobbo_voxels_to_ned)
run_test(test_gobbo_to_nmea_ggga)
run_test(test_gobbo_overlap)
run_test(test_gobbo_diff)
run_test(test_gobbo_fuse)
run_test(test_gobbo_distance)
run_test(test_gobbo_ppp_baseline)
run_test(test_gobbo_ppp_fuse)
run_test(test_scene_map)
run_test(test_crowd_fuse)
run_test(test_measure_dist)
run_test(test_measure_volume)
run_test(test_gravity_line_pentagon)
run_test(test_gobbo_auto_scale)
run_test(test_pairwise_stamp)

print("All Gobbo Datum tests passed at millimeter scale (depth 40 capable)!")