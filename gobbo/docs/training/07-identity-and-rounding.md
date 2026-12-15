# Lesson 7 — Identity Epoch: Why Every Machine Agrees

*Practitioner track · ~10 minutes*

The entire value of a shared datum rests on one promise:

> **The same input produces the same voxel identity on every machine on
> Earth. Bit for bit. Forever.**

This lesson explains, in plain language, how that promise is kept — and why
it is harder than it sounds.

## The problem: computers disagree about math

Ordinary floating-point math (`float64`) is deterministic *per machine* but
not *across machines*: the `sin`, `cos`, and `sqrt` functions come from each
platform's math library, and different libraries legitimately differ in the
last binary digit. A sub-nanometer disagreement sounds harmless — until a
point sits a sub-nanometer from a voxel face. Then your laptop says voxel A
and my phone says voxel B, and our stamp fingerprints diverge for the same
fact. For a system whose whole point is worldwide agreement, "almost always
the same" is failure.

## The solution: exact integer arithmetic, frozen everywhere

The Gobbo identity pipeline (**Identity Epoch v2**, the current one) removes
floating-point from every step that determines identity:

1. **Your float64 input is captured exactly.** Every finite float64 is, by
   definition, an exact binary fraction. The library reads its raw bits and
   converts it to an exact fixed-point integer (30 decimal places). No
   parsing, no rounding surprises — the same input bits always become the
   same integer.
2. **All math is arbitrary-precision integer math.** The WGS-84
   latitude/longitude → ECEF conversion runs in exact fixed point with
   **one** frozen rounding rule. Even `sin` and `cos` are computed by a
   frozen Taylor-series recipe (and `sqrt` by integer Newton iteration) —
   the platform's math library is never consulted on the identity path.
3. **Coordinates land on a picometer grid.** The final position is an
   integer count of **picometers** (10⁻¹² m). The root cube is 10²¹ pm, so
   even the deepest voxels (depth 60, ~0.87 nm) are ~870 grid units across —
   the grid always out-resolves the voxels.
4. **The encode formula is one exact integer expression** —
   `floor(gPm · 2^d / 10^21)` per axis — with no room for platform
   variation.

The result is agreement **by construction**, not by testing luck: Python,
TypeScript, Kotlin (Android), and Swift (iOS) implementations reproduce a
shared set of **golden vectors** — published input/output pairs, down to
every intermediate integer — and any port that matches them is conformant.

## What "epoch" means

The arithmetic recipe itself is versioned. Epoch v1 rounded inputs to
millimeters and leaned on platform math libraries; epoch v2 (2026) replaced
that with the exact pipeline above. Old records remain decodable forever;
the epoch number marks which recipe minted an identity. Any future change to
the recipe — however small — would be a new epoch, never a silent edit.
The same freeze discipline applies to the STAMP serialization (`stampv:2`,
Lesson 4).

## What you should do about all this

Almost nothing — that is the point. But three practices matter:

1. **Pass coordinates as the numbers you actually have.** Don't round or
   reformat "for neatness" — different input bits are a different input.
2. **Round-trip through centers, not corners.** If you convert a voxel back
   to lat/lon and re-encode, use the voxel center (the library's default
   decode), never a point on a face (Lesson 3's centre doctrine).
3. **Display math may be float; identity math never is.** Functions that
   produce coordinates *for humans or screens* (like `gobbo_to_lla`) use
   ordinary floats and that's fine. The voxel and stamp identities were
   already fixed by the exact pipeline before display got involved.

## Try it

```python
import gobbo

# Encode the same coordinates 3 times — trivially identical:
runs = {gobbo.gobbo_from_lla(38.870996167380284, -77.05597707092063, 0.0, depth=40)
        for _ in range(3)}
print(len(runs))   # 1

# The deeper claim — that EVERY platform yields this same pathInt —
# is pinned by the shared golden vectors that all four SDKs must reproduce.
```

For the full frozen recipe (constants, rounding rule, Taylor recurrences,
proofs), see the formal spec pointer in
[`../formal/PRIMER.md`](../formal/PRIMER.md).

---

**Next:** [Lesson 8 — Collections and Next Steps](08-collections-and-next.md)
