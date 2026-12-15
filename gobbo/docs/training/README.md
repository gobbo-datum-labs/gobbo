# Gobbo 9D Voxel Datum + STAMP — Training Course

**Copyright 2026 Gobbo Datum Labs. Inventor: Adam Gobbo.**

Welcome. This course teaches you — from zero — what the **Gobbo 9D Voxel Datum**
is, why it matters, and how to use **STAMP Technology** with the `gobbo` Python
library. No prior geospatial or math background is assumed.

```bash
pip install gobbo
```

```python
import gobbo
```

## The course

| Lesson | Title | You will learn |
|--------|-------|----------------|
| [00](00-why-gobbo.md) | Why Gobbo | Why the world needs a voxel datum, not just lat/lon |
| [01](01-nine-dimensions.md) | The Nine Dimensions | What "9D" actually means, dimension by dimension |
| [02](02-ghn-frame.md) | G-Line, H-Plane, N-Line | The local orientation frame (dims 7–9) |
| [03](03-depth-and-voxels.md) | Voxels, Depth, and Paths | The octree, `pathInt`, depth 30, Sphere-in-Cube |
| [04](04-stamp-technology.md) | STAMP Technology | S/T/A/M/P, immutability, `stamp_id` fingerprints |
| [05](05-first-stamp-tutorial.md) | Your First STAMP | Hands-on: LLA → voxel → stamp → sentence |
| [06](06-angles-2td-vs-ghn.md) | Two Angle Systems | Gobbo Azimuth/Tilt (2TD) vs GHN local — never mix them |
| [07](07-identity-and-rounding.md) | Identity Epoch | Why every computer on Earth gets the same voxel ID |
| [08](08-collections-and-next.md) | Collections and Next Steps | HTTP push/query, offline bundles, formal specs |

Runnable example scripts live in [`../../examples/`](../../examples/).

## How to study

- Lessons 0–5 are the **beginner track**: read in order, run the code.
- Lessons 6–8 are the **practitioner track**: read before building anything
  that computes angles, mints stamps in production, or shares data.
- The **formal track** is the short primer at
  [`../formal/PRIMER.md`](../formal/PRIMER.md), which bridges to the frozen
  normative specifications.

## Ground rules (the truths this course never bends)

These invariants come from the formal geometry specification and are frozen:

1. **G-Line** is the pure radial line from Earth's center (ECEF origin) through
   your point. It is *not* magnetic down, *not* the plumb line, *not* the
   ellipsoid normal.
2. **N-Line** is **Grid North**: ECEF +Z projected onto the local horizontal
   plane. It is *not* magnetic north.
3. **Gobbo Azimuth / Gobbo Tilt (2TD)** are *global* ECEF-cube angles.
   **GHN local angles** are *local*. They are different systems, both valid,
   never interchangeable without an explicit conversion.
4. **Distance** is always the Euclidean length
   sqrt(dx² + dy² + dz²) of the ECEF displacement.
5. A **STAMP** is an immutable 5-part fact: Spatial, Temporal, Assignment,
   Metric, Point. Corrections are *new* stamps — never edits.

If any explanation in a lesson ever seems to contradict these rules, the rules
win, and the full detail is in the formal docs listed in the primer.
