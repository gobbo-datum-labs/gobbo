# Lesson 1 — The Nine Dimensions

*Beginner track · ~10 minutes*

"9D" is not marketing. A Gobbo voxel state carries exactly nine numbers, in
three groups: **where** (1–3), **when** (4), **scale** (5–6), and
**orientation** (7–9).

| # | Symbol | Group | Plain-English meaning |
|---|--------|-------|----------------------|
| 1 | Gx | Position | Gobbo X = ECEF X + 500,000,000 m |
| 2 | Gy | Position | Gobbo Y = ECEF Y + 500,000,000 m |
| 3 | Gz | Position | Gobbo Z = ECEF Z + 500,000,000 m |
| 4 | t | Time | Unix timestamp (seconds) of the event |
| 5 | d | Scale | Octree depth — how fine the voxel is |
| 6 | V | Scale | Voxel volume in m³ at that depth |
| 7 | θ | Orientation | G-Line — local "down" (radial to Earth center) |
| 8 | φ | Orientation | H-Plane — local "level" plane |
| 9 | ψ | Orientation | N-Line — Grid North on the H-Plane |

## Dimensions 1–3: Position (the offset trick)

ECEF coordinates run negative and positive (Earth's center is `(0,0,0)`, so
half of all coordinates are negative). Gobbo shifts everything by
**+500,000,000 meters per axis** so every position inside the root cube is a
non-negative number between 0 and 1,000,000,000 meters:

```
G = ECEF + 500,000,000 m        (each axis; no rotation, no scaling)
```

That is the *entire* relationship between Gobbo space and ECEF. Same axes,
same orientation, same units — just slid so the math of cube-splitting works
with clean non-negative numbers.

## Dimension 4: Time

A voxel address alone answers "where." Almost every real fact also needs
"when." Dimension 4 is the standard Unix timestamp. In STAMP Technology
(Lesson 4) time gets hashed at **millisecond** precision, while producers may
keep even finer strings alongside.

## Dimensions 5–6: Scale

Depth `d` says how many times the root cube was halved:

```
edge(d)   = 1,000,000,000 m / 2^d
volume(d) = edge(d)³
```

| Depth | Edge length | Rough scale |
|-------|-------------|-------------|
| 0 | 1,000,000 km | The whole root cube (Earth + cis-lunar space) |
| 10 | ~976 km | A large region |
| 16 | ~15.3 km | A city |
| 20 | ~954 m | A neighborhood |
| 26 | ~14.9 m | A house |
| 30 | ~93 cm | **A person / common working depth** |
| 36 | ~14.6 mm | A coin |
| 40 | ~0.91 mm | A grain of sand |
| 50 | ~0.89 µm | A bacterium |
| 60 | ~0.87 nm | A molecule (maximum depth) |

Volume (dimension 6) is fully determined by depth, but it is carried
explicitly because analysis often needs it directly (density = value/volume,
beam-volume comparisons, and so on).

## Dimensions 7–9: Orientation (the GHN frame)

The last three dimensions are **not another location**. They describe the
**local orientation frame** at the voxel center — which way is down, what
counts as level, and which way is north *at that spot*:

- **θ, G-Line** — the local vertical: the straight line from Earth's center
  through the voxel center.
- **φ, H-Plane** — the local horizontal: the plane perpendicular to the
  G-Line.
- **ψ, N-Line** — Grid North: the direction toward the ECEF +Z axis (North
  Pole), projected flat onto the H-Plane.

Together they define a local **NED frame** (North-East-Down) — the same kind
of frame drones, aircraft, and radars use — except derived purely from
geometry, with no compass and no gravity sensor. Lesson 2 builds each one
carefully.

Why include orientation in the voxel state at all? Because real observations
have direction: a radar beam points somewhere, a drone has attitude, wind has
a bearing. Dims 7–9 give every voxel a *built-in, deterministic* local frame
so directional data from any source can be expressed consistently.

## Try it

```python
import gobbo

# A point in Denver, encoded at depth 30 (~93 cm voxel)
path_int, depth = gobbo.gobbo_from_lla(39.7392, -104.9903, 1609.0, depth=30)
print("Dim 5 (depth):", depth)
print("Voxel identity (pathInt):", path_int)

# Decode back: center + bounds in ECEF kilometers
center, vmin, vmax = gobbo.gobbo_to_ecef(path_int, depth)
print("Dims 1–3 (voxel center, ECEF km):", center)

# Dim 6 (volume) from depth
edge_m = 1_000_000_000 / (2 ** depth)
print("Dim 6 (volume m³):", edge_m ** 3)
```

---

**Next:** [Lesson 2 — G-Line, H-Plane, N-Line](02-ghn-frame.md)
