# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""Lesson 2/6 companion — the GHN local frame vs global Gobbo 2TD angles.

Run:  python 03_ghn_and_2td.py        (requires: pip install gobbo)
"""

import gobbo

# --- The GHN frame (dims 7–9) at a voxel center ---------------------------
path_int, depth = gobbo.gobbo_from_lla(39.7392, -104.9903, 1609.0, depth=20)
north, east, down = gobbo.gobbo_ghn_basis(path_int, depth)

print("GHN frame at the voxel center (unit vectors, ECEF):")
print("  N-Line (Grid North):", tuple(round(float(v), 6) for v in north))
print("  East:               ", tuple(round(float(v), 6) for v in east))
print("  G-Line (down):      ", tuple(round(float(v), 6) for v in down))

dot_ne = sum(float(a) * float(b) for a, b in zip(north, east))
print(f"  north · east = {dot_ne:.2e}  (perpendicular ✓)")

# --- System A: global 2TD (Gobbo Azimuth / Gobbo Tilt / Distance) ---------
# A displacement of 1000 m along +Y ECEF and 500 m along +Z ECEF:
az, tilt, dist = gobbo.gobbo_azimuth_tilt_distance_m(0.0, 1000.0, 500.0)
print("\n2TD (global ECEF axes — no observer, no local frame):")
print(f"  Gobbo Azimuth: {az:6.1f}°   (+Y ECEF = 90°, from the -X reference)")
print(f"  Gobbo Tilt:    {tilt:6.1f}°   (0° = -Z, 90° = horizontal, 180° = +Z)")
print(f"  Distance:      {dist:6.1f} m (Euclidean)")

# --- System B: GHN local — the same KIND of question, asked locally -------
# Voxel-to-voxel vectors are centre → centre (each centre is the seam point
# where all eight children meet), and the GHN frame for a SEGMENT is evaluated
# at the segment origin — the reference voxel's centre, the same point where
# its own dims 7–9 above were evaluated.
ref_path, d = gobbo.gobbo_from_lla(39.7392, -104.9903, 1609.0, depth=26)
tgt_path, _ = gobbo.gobbo_from_lla(39.7482, -104.9903, 1609.0, depth=26)  # ~1 km N

n, e, dn = gobbo.gobbo_voxel_to_ned(ref_path, d, tgt_path, d)
print("\nGHN local NED components, ref centre → target centre (frame at the ref centre):")
print(f"  North: {float(n):8.1f} m   East: {float(e):8.1f} m   Down: {float(dn):8.1f} m")
print("  → the target sits almost due Grid North of the reference. Note this")
print("    used the LOCAL frame; the 2TD numbers above used the GLOBAL frame.")
print("    Never report one system's angles under the other's name.")
