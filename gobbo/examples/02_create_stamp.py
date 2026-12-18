# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""Lesson 5 companion — mint your first STAMP: LLA → voxel → stamp → sentence.

Run:  python 02_create_stamp.py        (requires: pip install gobbo)
"""

import gobbo

LAT, LON, ALT = 40.6413, -73.7781, 4.0

# Mint one immutable fact: a 22.5 °C reading from a rooftop sensor.
stamp = gobbo.create_stamp(
    lat=LAT,
    lon=LON,
    alt=ALT,
    depth=30,                        # or precision_m=5.0 for Sphere-in-Voxel
    temporal=1752444000,             # Unix seconds (when the reading happened)
    assignment="sensor:jfk-roof-1",  # who/what the fact is about
    metric="temperature_c",          # what is measured
    point=22.5,                      # how much
    source="gobbo-examples",         # producer label
    created_at=1752444000123,        # fixed so this script is reproducible
)

print("stamp_id:", stamp.stamp_id)
print("voxel:   ", stamp.path_oct, "@ depth", stamp.depth)
print("sentence:", stamp.sentence)

# Determinism: identical inputs → identical fingerprint.
again = gobbo.create_stamp(
    lat=LAT, lon=LON, alt=ALT, depth=30,
    temporal=1752444000, assignment="sensor:jfk-roof-1",
    metric="temperature_c", point=22.5,
    source="gobbo-examples", created_at=1752444000123,
)
assert again.stamp_id == stamp.stamp_id
print("re-mint of identical fact → identical stamp_id ✓")

# Any change → a completely different fingerprint.
changed = gobbo.create_stamp(
    lat=LAT, lon=LON, alt=ALT, depth=30,
    temporal=1752444000, assignment="sensor:jfk-roof-1",
    metric="temperature_c", point=22.6,          # ← 0.1 degree different
    source="gobbo-examples", created_at=1752444000123,
)
assert changed.stamp_id != stamp.stamp_id
print("changed value → different stamp_id ✓")

# Corrections are NEW stamps — the original is never edited.
correction = gobbo.create_stamp(
    lat=LAT, lon=LON, alt=ALT, depth=30,
    temporal=1752444000, assignment="sensor:jfk-roof-1",
    metric="temperature_c", point=22.2,
    source="gobbo-examples", created_at=1752444060000,
    fact_kind="correction",
)
print("correction:", correction.fact_kind, correction.stamp_id[:16], "…")
