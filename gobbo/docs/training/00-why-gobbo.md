# Lesson 0 — Why Gobbo

*Beginner track · no code yet · ~5 minutes*

## The problem with a pin on a map

Every mainstream way of describing "where" gives you a **point**:

- **Latitude / longitude / altitude (LLA)** — two angles and a height.
- **ECEF (Earth-Centered, Earth-Fixed)** — X, Y, Z meters from Earth's center.
- **UTM / MGRS** — flattened map grids.

Points are great for navigation, but they have a problem when you want to
**attach facts to places and share them**:

1. **A point has no size.** Real measurements never happen at an
   infinitely small point — a GPS fix has meters of uncertainty, a radar
   beam samples a whole volume of sky, a soil probe samples a patch of dirt.
2. **Two people never get the same point.** Your GPS says
   `39.7392061, -104.9902999`; mine says `39.7392066, -104.9903003`. Are we
   talking about the same place? How close is "the same"?
3. **Points don't nest.** There is no natural way to say "this city block
   contains these rooms contains these shelf positions" with raw coordinates.

## The Gobbo idea: a shared address book for volume

The **Gobbo 9D Voxel Datum** starts with one giant cube — 1,000,000 km on a
side, centered exactly at Earth's center, aligned to the ECEF axes. That cube
splits into 8 children, each child splits into 8 again, and so on, up to
60 levels deep. Every cube at every level is a **voxel** (a volume pixel) with
a permanent, computable identity.

- Nobody "creates" voxels. They all already exist, defined by pure math.
  Encoding a position just **discovers** which voxel contains it.
- The same input always produces the same voxel — on your phone, my laptop,
  a server, forever. (Lesson 7 explains how this is guaranteed to the bit.)
- Voxels **nest perfectly**: every depth-30 voxel sits inside exactly one
  depth-29 parent, and contains exactly 8 depth-31 children.

An analogy: latitude/longitude is a GPS pin. Gobbo is a **postal system for
three-dimensional space** — every volume of the world (and the space around
it, out to beyond the Moon's distance in the cube's corners) already has an
address, at every size scale from ~1,000,000 km down to less than a
nanometer.

## Why this matters

Once places have stable, shared, nestable identities, you can:

- **Attach facts to places** — that is STAMP Technology (Lesson 4): immutable,
  hash-fingerprinted observations bound to a voxel and a time.
- **Merge data from anyone** — two sensors that observed the same voxel
  produce records that land in the same "bucket" without coordination.
- **Choose honesty about uncertainty** — a fuzzy GPS fix gets a bigger voxel,
  a survey-grade fix gets a tiny one. The rule (Sphere-in-Cube, Lesson 3) is:
  the cube must fully contain your uncertainty sphere. The cube encapsulates
  the sphere — never the reverse.
- **Feed AI systems** — a STAMP reads as one plain sentence
  (`At {voxel}@{depth} at {time}, {assignment}'s {metric} of {value}.`),
  so language models and vector databases can consume space-time facts
  without bespoke schemas.

## What Gobbo is *not*

- It does **not** replace latitude/longitude — it is built *on top of* the
  WGS-84 ellipsoid and ECEF. You will keep using LLA as input.
- It is **not** a map projection. Nothing is flattened or distorted; the cube
  lives in true 3D Earth-fixed space.
- It is **not** a blockchain or ledger. Determinism does the work that a
  ledger would: identical facts hash to identical IDs, no consensus needed.

## Key vocabulary you now know

| Term | Meaning |
|------|---------|
| **Voxel** | A cube of space with a permanent computable identity |
| **Datum** | The reference definition everyone shares (the root cube + rules) |
| **Depth** | How many times the root cube was split to reach your voxel |
| **STAMP** | An immutable fact attached to a voxel + time (Lesson 4) |

---

**Next:** [Lesson 1 — The Nine Dimensions](01-nine-dimensions.md)
