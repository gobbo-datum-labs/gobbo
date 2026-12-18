# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""Lesson 1/3 companion — encode LLA into a Gobbo voxel and decode it back.

Run:  python 01_lla_to_voxel.py        (requires: pip install gobbo)
"""

import gobbo

LAT, LON, ALT = 40.6413, -73.7781, 4.0  # JFK airport, meters MSL

# --- Fixed depth: depth 30 is the common working depth (~93 cm cells) ---
path_int, depth = gobbo.gobbo_from_lla(LAT, LON, ALT, depth=30)
path_oct = gobbo.path_int_to_path_oct(path_int, depth)
print(f"depth 30 voxel: pathInt={path_int}")
print(f"                pathOct={path_oct}")

# Every prefix of pathOct is an ancestor voxel:
print(f"parent voxel:   pathOct={path_oct[:-1]} @ depth {depth - 1}")

# --- Honest depth: let the Sphere-in-Voxel rule pick from GPS precision ---
for precision_m in (0.02, 5.0, 50.0):
    d = gobbo.gobbo_depth_for_precision_lla(LAT, LON, ALT, precision_m)
    edge = 1_000_000_000 / (2**d)
    print(f"precision ±{precision_m:>5} m → depth {d:2d} (cell edge ≈ {edge:.3f} m)")

# --- Decode: voxel center back to LLA (display path) ---
lat, lon, alt = gobbo.gobbo_to_lla(path_int, depth)
print(f"decoded center ≈ lat {lat:.6f}, lon {lon:.6f}, alt {alt:.2f} m")

# --- Dimension 6: the voxel volume at this depth ---
edge_m = 1_000_000_000 / (2**depth)
print(f"volume at depth {depth}: {edge_m ** 3:.6f} m³")
