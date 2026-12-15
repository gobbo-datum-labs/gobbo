# Lesson 6 — Two Angle Systems: 2TD vs GHN Local

*Practitioner track · ~12 minutes*

The Gobbo Datum defines **two separate angle systems**, and both are always
valid for the same displacement. The single most common implementation error
in Gobbo-based software is mixing them up — so this lesson exists to make
the distinction unforgettable.

## System A — Gobbo Azimuth & Gobbo Tilt (2TD): the global system

**2TD** (Traverse, Tilt, Distance) describes a displacement in the **fixed
global ECEF cube axes**. No local frame. No observer. Same formula at the
North Pole, the equator, and everywhere else.

For an ECEF displacement `(dx, dy, dz)`:

```
Gobbo Azimuth = atan2(dy, -dx)                     → [0°, 360°)
Gobbo Tilt    = atan2(sqrt(dx² + dy²), -dz)        → [0°, 180°]
Distance      = sqrt(dx² + dy² + dz²)              (Euclidean, meters)
```

Reference directions (memorize these, they are frozen):

| Direction | Gobbo Azimuth | | Direction | Gobbo Tilt |
|-----------|---------------|---|-----------|-----------|
| −X ECEF | 0° / 360° | | −Z ECEF (toward south pole axis) | 0° |
| +Y ECEF | 90° | | any horizontal-in-ECEF direction | 90° |
| +X ECEF | 180° | | +Z ECEF (toward north pole axis) | 180° |
| −Y ECEF | 270° | | | |

Notes that trip people up:

- Angles are **always positive** — no negatives anywhere in 2TD.
- Speak in **axis language** ("y-positive, horizontal"), never compass
  language ("eastward") — 2TD has no concept of local east.
- The anchor point for voxel-to-voxel 2TD vectors is each voxel's **centre**,
  the seam point where all eight children meet (Lesson 3).
- Use 2TD for: global deterministic indexing, voxel-to-voxel vectors,
  movement-pattern search, cross-hemisphere comparisons.

## System B — GHN local direction: the observer's system

GHN local angles use the **local frame from Lesson 2** at a specific origin:

```
local azimuth = atan2(ΔE, ΔN)                       → [0°, 360°)  from the N-Line
local tilt    = atan2(ΔU, sqrt(ΔN² + ΔE²))          → [−90°, +90°] from the H-Plane
```

where ΔN, ΔE, ΔU are the displacement's components along the local north,
east, and up directions.

- Local azimuth 0° = **Grid North at that spot**; 90° = local east.
- Local tilt is **signed**: positive above the horizon, negative below.
- The frame **changes with position** — the same physical displacement has
  different GHN angles from different origins.
- Use GHN local for: what an observer sees, sensor pointing, aircraft
  track/climb, anything "relative to here."

## Side by side

| Property | 2TD (System A) | GHN local (System B) |
|----------|----------------|----------------------|
| Frame | Global ECEF axes | Local G-Line/H-Plane/N-Line |
| Azimuth zero | −X ECEF axis | N-Line (Grid North here) |
| Tilt zero | −Z ECEF (nadir axis) | H-Plane (local horizontal) |
| Tilt range | 0°–180°, unsigned | −90°–+90°, signed |
| Depends on observer? | No | Yes |
| Distance | Euclidean | Euclidean (identical value) |

**Distance is the one thing they share.** Both systems measure the same
Euclidean length — there is no separate "Gobbo distance." Only the angle
bookkeeping differs, and the two are exactly interconvertible at any origin.

## The naming rule (frozen)

Code and documents must never return one system's angles under the other
system's name. `gobbo_azimuth` / `gobbo_tilt` always mean System A. Local
track, bearing, or elevation always mean System B. If you convert, say so
explicitly.

## Try it

```python
import gobbo

# Displacement: 1000 m in +Y ECEF, 500 m in +Z ECEF
az, tilt, dist = gobbo.gobbo_azimuth_tilt_distance_m(0.0, 1000.0, 500.0)
print(f"2TD: azimuth {az:.1f}°, tilt {tilt:.1f}°, {dist:.1f} m")
# azimuth 90.0° (pure +Y), tilt > 90° (has +Z component), 1118.0 m

# The same style of question, asked LOCALLY between two voxels:
ref, d = gobbo.gobbo_from_lla(39.7392, -104.9903, 1609.0, depth=26)
tgt, _ = gobbo.gobbo_from_lla(39.7482, -104.9903, 1609.0, depth=26)  # ~1 km north
n, e, dn = gobbo.gobbo_voxel_to_ned(ref, d, tgt, d)
print(f"GHN local NED from ref voxel: N={n:.0f} m, E={e:.0f} m, Down={dn:.0f} m")
# N ≈ +1000 m: the target is almost due Grid North of the reference
```

The runnable version is
[`examples/03_ghn_and_2td.py`](../../examples/03_ghn_and_2td.py).

---

**Next:** [Lesson 7 — Identity Epoch](07-identity-and-rounding.md)
