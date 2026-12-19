# gobbo (TypeScript / JavaScript)

> **Terms:** by downloading, installing or using this SDK you agree to the [Gobbo SDK Supplemental End User License Agreement](https://github.com/gobbo-datum-labs/gobbo/blob/main/EULA.md), which sets the permitted Gobbo names and the naming of STAMP, STAMP Format and E-STAMP. The code is licensed under Apache-2.0.

The **Gobbo 9D Voxel Datum** and **Gobbo STAMP** for TypeScript and JavaScript.
Same math, same ids and same sentences as the Python package `gobbo`, proven
by the shared [conformance pack](../conformance/README.md).

```bash
npm install @gobbodatumlabs/gobbo
```

```ts
import { createStamp, createEStamp, scoreEStamp, computeGobbo, computePathOct } from "@gobbodatumlabs/gobbo";

// Position → Gobbo Voxel (exact on every platform)
const voxel = computeGobbo(40.6413, -73.7781, 4.0, 30);
console.log(computePathOct(40.6413, -73.7781, 4.0, 30), voxel.depth);

// One fact, one checkable sentence, one content-addressed id
const seen = createStamp({
  latStr: "13.4834", lonStr: "144.7967", alt: 10668,
  temporal: 1797562800000,
  assignment: "callsign:GDL1", metric: "ground_speed",
  point: 452, pointUnit: "kt", pointError: 3, source: "adsb.lol",
});
console.log(seen.sentence);
// At …@… at 2026-12-18T03:00:00.000Z, callsign:GDL1's ground_speed of 452 kt ±3, per adsb.lol.
console.log(seen.stampId);

// A forecast is the same sentence in the future tense (an E-STAMP) …
const forecast = createEStamp({
  latStr: "13.4834", lonStr: "144.7967", alt: 10668,
  temporal: 1797562800000, issuedAt: 1797559200000,
  assignment: "callsign:GDL1", metric: "ground_speed",
  point: 450, pointUnit: "kt", pointError: 5, source: "gdl.forecast",
});
// … and it is scored when the real STAMP arrives.
console.log(scoreEStamp(forecast, seen).sentence);
```

## What is in it

| Import | Contents |
|---|---|
| `gobbo` | everything below |
| `gobbo/gobbo` | voxel encode/decode, centres, GHN basis, Sphere-in-Voxel depth |
| `gobbo/gobbo-exact` | the exact integer transform (BigInt, picometres) |
| `gobbo/stamp-canonical` | `stampv:2` canonical string and `stamp_id` |
| `gobbo/stamp-sentence` | the frozen sentence, present and future tense |
| `gobbo/estamp` | `scoreEStamp` |
| `gobbo/stamp-vector` | `buildStampVector`: the STAMP vector, the same 512 numbers for the same STAMP data in every language |
| `gobbo/collection` | `createStamp`, `createEStamp`, `CollectionClient` (Gobbo STAMP API) |
| `gobbo/gobbo-voxel-traverse`, `gobbo/gobbo-traverse-tilt` | voxels along a segment; Gobbo Azimuth / Tilt / distance |
| `gobbo/directions` | directions by whole numbers (`bigint`): `directionFrame`, `toNed`, `fromNed`, `headingToGobbo`, `gobboToHeading` and the rest, in the Gobbo frame (`"gobbo"`: G-Line, H-Plane, N-Line) or the drone frame (`"drone"`: true north, straight down through the ellipsoid); whole picometres and picodegrees ([`spec/DIRECTIONS.md`](../spec/DIRECTIONS.md)) |

No runtime dependencies. Node 18 or later; hashing uses `node:crypto`.

## Develop

```bash
cd ts
npm ci
npm test        # runs the shared conformance pack in ../conformance
npm run build
```

## Licence and attribution

Apache-2.0. Copyright 2026 Gobbo Datum Labs. The Gobbo 9D Voxel Datum and Gobbo
STAMP Technology were invented by Adam Gobbo. See [`../ATTRIBUTION.md`](../ATTRIBUTION.md).
