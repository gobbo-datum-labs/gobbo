# Lesson 2 — G-Line, H-Plane, N-Line (the GHN Frame)

*Beginner track · ~10 minutes*

Dimensions 7–9 of a Gobbo voxel are the **GHN frame**: three mutually
perpendicular directions that answer, at any point on or near Earth:

1. Which way is **down**? → the **G-Line**
2. What counts as **level**? → the **H-Plane**
3. Which way is **north**? → the **N-Line**

All three are computed from pure geometry. No compass. No gravity sensor. No
lookup tables. Given the same point, everyone on Earth derives the identical
frame.

## G-Line: down is toward Earth's center

**The G-Line is the straight line from Earth's geometric center (ECEF origin,
`(0,0,0)`) through your point.**

If your point is `P` (in ECEF meters), then:

```
up   =  P / |P|         (unit vector pointing away from Earth's center)
down = -P / |P|         (unit vector pointing at Earth's center)
```

This deserves emphasis because it is where most people's intuition (and most
other systems) differ. The G-Line is:

- **NOT** the WGS-84 ellipsoid normal (the "surface perpendicular" used by
  most mapping software) — Earth is slightly squashed, so the ellipsoid
  normal generally misses Earth's center.
- **NOT** the plumb-bob / gravity direction — local mountains and density
  anomalies bend actual gravity slightly.
- **NOT** anything magnetic.

It **is** the pure geometric radial. That choice makes it exactly computable
from position alone, identical for every implementation, and stable forever.

One more property: G-Lines at different places are **not parallel** to each
other — they all converge at Earth's center. Each point gets its own true
vertical.

## H-Plane: the local level

The **H-Plane** at `P` is simply the plane through `P` perpendicular to the
G-Line. It is the mathematical version of "level ground" or an aircraft's
zero-pitch, zero-bank attitude plane.

Any displacement from `P` splits cleanly into:

- a **vertical** part (along the G-Line), and
- a **horizontal** part (in the H-Plane),

and the ordinary Pythagorean rule holds:
`total² = horizontal² + vertical²`.

## N-Line: Grid North (not magnetic!)

On a level plane you still need a reference direction to measure bearings
from. Gobbo uses **Grid North**:

> Take the ECEF **+Z axis** (the line from Earth's center out through the
> North Pole). Project that direction flat onto your H-Plane. Normalize it.
> That is the **N-Line**.

```
k     = (0, 0, 1)                      (ECEF +Z direction)
n_raw = k - (k · up) up                (remove the vertical component)
north = n_raw / |n_raw|                (normalize)
east  = north × up                     (right-hand rule)
```

Why Grid North instead of magnetic north?

| Property | Grid North | Magnetic north |
|----------|-----------|----------------|
| Changes over time | Never | Constantly (pole wanders ~50 km/yr) |
| Needs lookup data | No | Yes (declination models) |
| Same on all devices | Yes, exactly | Only approximately |

When an application genuinely needs magnetic heading (a pilot's compass),
convert explicitly: `grid heading = magnetic heading + declination` (WMM,
east-positive), i.e. `magnetic heading = grid heading − declination`.
The core geometry never bakes magnetism in.

**Edge case, for completeness:** exactly at the North or South Pole the
projection of +Z onto the H-Plane vanishes (every horizontal direction is
equally "north"). The datum freezes a specific fallback (projecting the ECEF
+Y axis, sign-flipped in the southern hemisphere) so all implementations
still agree bit-for-bit even there. You will likely never hit this; the
library handles it.

## Together: a ready-made NED frame

`{north, east, down}` is exactly the **NED frame** used across aerospace:

| Axis | Gobbo name | Meaning |
|------|-----------|---------|
| N | N-Line | Grid North on the H-Plane |
| E | (derived) | 90° right of North, still level |
| D | G-Line | Straight toward Earth's center |

Reorder to `{east, north, up}` and you have **ENU**, the radar convention.
Same geometry, different bookkeeping. This is what lets a drone's IMU, a
ground radar's beam, and a satellite's look-angle all be expressed in one
consistent system.

## Try it

```python
import gobbo

path_int, depth = gobbo.gobbo_from_lla(39.7392, -104.9903, 1609.0, depth=20)

# The GHN basis at the voxel center: (north, east, down) unit vectors
north, east, down = gobbo.gobbo_ghn_basis(path_int, depth)
print("N-Line (Grid North):", north)
print("East:               ", east)
print("G-Line (down):      ", down)

# Sanity checks you can verify yourself:
dot = sum(a * b for a, b in zip(north, east))
print("north · east ≈ 0 (perpendicular):", round(dot, 12))
```

---

**Next:** [Lesson 3 — Voxels, Depth, and Paths](03-depth-and-voxels.md)
