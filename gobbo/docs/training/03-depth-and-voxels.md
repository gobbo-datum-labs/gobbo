# Lesson 3 — Voxels, Depth, and Paths

*Beginner track · ~12 minutes*

This lesson explains how a position becomes a voxel **identity** — the
`(pathInt, depth)` pair you saw in Lesson 1 — and how to choose depth
honestly.

## The octree: 8 children, every time

Start with the root cube (edge 1,000,000 km, centered at Earth's center,
axes aligned with ECEF). Cut it in half along X, along Y, and along Z. That
produces **8 children** — like slicing a cube of cheese once each way.

Each child is labeled **0 through 7**. The label packs three yes/no answers —
"is the point in the upper half of X? of Y? of Z?"
(child 0 = lower half on all three axes, child 7 = upper half on all three) — into
one number:

```
label = (x_bit << 2) | (y_bit << 1) | z_bit      → 0..7
```

Split each child into 8 again, and again — up to **depth 60**.

## The path: an address you can read

Encoding a point at depth `d` records which child was chosen at every level.
The result is a string of `d` octal digits called **`pathOct`**, e.g.

```
"52722563034052042"        (depth 17 — one digit per level)
```

Read left to right, it is literally driving directions: "from the root, enter
child 5; within it, child 2; within that, child 7; ..." Every prefix of the
path is the address of an **ancestor** voxel — chop off the last digit and
you get the parent. That is what "voxels nest perfectly" means in practice.

For storage and math, the same path is folded into a single integer,
**`pathInt`** (base-8). The pair **`(pathInt, depth)`** is the complete,
permanent spatial identity of a voxel. Convert freely:

```python
import gobbo
oct_str = gobbo.path_int_to_path_oct(path_int, depth)
```

**Why depth matters in the identity:** path `"5"` at depth 1 and path `"50"`
at depth 2 are different voxels (parent vs child) even though `5` and `50`
octal could look related — depth removes all ambiguity, including for paths
with leading zeros.

## Encoding is discovery, not creation

The encode formula at any depth is a single exact expression (per axis):

```
index = floor(gPm · 2^d / 10^21)
```

where `gPm` is the Gobbo coordinate in integer **picometers** (10⁻¹² m) and
`10^21` pm is the root edge. Three axis indices interleave into the path.
Nothing is stored or allocated — the voxel already "existed," and the formula
finds it. A point is either **IN** a voxel or **NOT IN**; no partial cases.

Decoding inverts this exactly: every voxel has half-open bounds
`[min, min + edge)` per axis, so voxels tile space with no gaps and no
overlaps — every point belongs to exactly one voxel per depth.

## Choosing depth honestly: the Sphere-in-Cube Rule

Fixed depths are fine when you know your scale (`depth=30` for ~93 cm is a
common working default). But real position fixes carry uncertainty — a GPS
receiver might be sure only to ±5 m. Claiming a millimeter voxel from a
±5 m fix would be a lie.

The **Sphere-in-Cube Rule** picks depth for you, honestly:

> Model the uncertainty as a sphere around your point (radius = your
> precision, with a fixed 1.15 safety margin). Select the **deepest** voxel
> that **fully contains** that sphere. The cube encapsulates the sphere —
> never the reverse.

Better instrument → smaller sphere → deeper (smaller) voxel. Worse fix →
shallower (bigger) voxel. The voxel size *is* the honesty statement.

```python
import gobbo

# Excellent RTK fix (±2 cm) → deep voxel
d1 = gobbo.gobbo_depth_for_precision_lla(39.7392, -104.9903, 1609.0, 0.02)

# Ordinary phone GPS (±5 m) → shallower voxel
d2 = gobbo.gobbo_depth_for_precision_lla(39.7392, -104.9903, 1609.0, 5.0)

print("RTK depth:", d1, "  phone depth:", d2)   # d1 > d2
path_int, depth = gobbo.gobbo_from_lla(39.7392, -104.9903, 1609.0, depth=d2)
```

A subtle guarantee worth knowing: the containment test is *literally the
encode formula applied to the sphere's edges*, so the selected depth can
never disagree with the encoded voxel. This is proven, not hoped for
(formal spec §9.4).

## The centre (the centre doctrine)

A Gobbo Voxel has exactly **one** reference point, its **centre**: the seam
point inside the voxel where all eight children meet. On every axis, each
child either starts or ends there.

- All voxel-to-voxel vectors (Lesson 6) measure **centre → centre**.
- The voxel's own GHN frame (dims 7–9) and its LLA are evaluated at the centre.
- The centre is computed *exactly* as the lowest lattice point of child
  octant **7** (append digit `7` to the path, depth+1) — the one child that
  starts at the seam on every axis. This keeps the centre on the exact
  integer lattice — no floating-point midpoints.

Rule of thumb: **identities travel as (path, depth), coordinates travel as
centres.** A cell face lies exactly between two voxels, so converting a
face point through LLA and back could flip it into the neighbouring voxel;
the centre has half a cell of protection on every side and round-trips
safely.

## Try it

```python
import gobbo

path_int, depth = gobbo.gobbo_from_lla(40.6413, -73.7781, 4.0, depth=30)  # JFK
oct_path = gobbo.path_int_to_path_oct(path_int, depth)

print("pathInt:", path_int)
print("pathOct:", oct_path)
print("parent pathOct:", oct_path[:-1], "at depth", depth - 1)

lat, lon, alt = gobbo.gobbo_to_lla(path_int, depth)
print("decoded center ≈", round(lat, 6), round(lon, 6), round(alt, 2), "m")
```

---

**Next:** [Lesson 4 — STAMP Technology](04-stamp-technology.md)
