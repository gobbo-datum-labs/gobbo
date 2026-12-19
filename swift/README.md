# Gobbo for Swift

> **Terms:** by downloading, installing or using this SDK you agree to the [Gobbo SDK Supplemental End User License Agreement](https://github.com/gobbo-datum-labs/gobbo/blob/main/EULA.md), which sets the permitted Gobbo names and the naming of STAMP, STAMP Format and E-STAMP. The code is licensed under Apache-2.0.

The same `stamp_id`, the same STAMP sentence, the same STAMP vector and the same E-STAMP scoring as
every other Gobbo SDK, held to the shared [conformance pack](../conformance).
No dependencies; works on iOS, macOS and Linux.

Add the package by the repository URL
(`https://github.com/gobbo-datum-labs/gobbo`); the manifest is `Package.swift`
at the repository root.

In Xcode: File, Add Package Dependencies, paste the address. In a
`Package.swift`:

```swift
.package(url: "https://github.com/gobbo-datum-labs/gobbo", from: "3.3.0")
```

```swift
import Gobbo

let sentence = try Gobbo.buildStampSentence(SentenceInput(
    pathOct: "52", depth: 22, time: "1797562800000",
    assignment: "callsign:GDL1", metric: "ground_speed",
    point: "452", pointUnit: "kt", pointError: 3, source: "adsb.lol"))
// At 52@22 at 2026-12-18T03:00:00.000Z, callsign:GDL1's ground_speed of 452 kt ±3, per adsb.lol.

let id = try Gobbo.stampIdV2(CanonicalStampInput(/* ... */))
let score = try Gobbo.scoreEStamp(estamp, observed)
```

The Gobbo Voxel that holds a point, exact on every machine:

```swift
let voxel = try Gobbo.computeGobbo(lat: 38.870996167380284, lon: -77.05597707092063, alt: 0, depth: 22)
// voxel.pathInt.description == "48752105195416256316", voxel.pathOct == "5222222126004120577474"

let fit = try Gobbo.computeGobboHigh(lat: 38.870996167380284, lon: -77.05597707092063, alt: 0, precisionM: 5)
let centre = Gobbo.voxelCenterEcefPm(voxel.pathInt, depth: voxel.depth)  // integer picometres
```

Paths and picometre values are `GobboInt`, a whole number of any size that
ships with the package (no dependency). Also here: exact bounds, the GHN
frame, Gobbo Azimuth and Tilt (`ecefOffsetToTwoTd`) and the Gobbo Voxels
along a segment (`traverseVoxelsBetweenEcef`).

Test: `swift test` from the repository root. Licence: Apache-2.0. Please
credit "Gobbo 9D Voxel Datum and Gobbo STAMP Technology"
([ATTRIBUTION](../ATTRIBUTION.md)).
