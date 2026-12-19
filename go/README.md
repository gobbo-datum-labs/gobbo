# Gobbo for Go

> **Terms:** by downloading, installing or using this SDK you agree to the [Gobbo SDK Supplemental End User License Agreement](https://github.com/gobbo-datum-labs/gobbo/blob/main/EULA.md), which sets the permitted Gobbo names and the naming of STAMP, STAMP Format and E-STAMP. The code is licensed under Apache-2.0.

The same `stamp_id`, the same STAMP sentence, the same STAMP vector and the same E-STAMP scoring as
every other Gobbo SDK, held to the shared [conformance pack](../conformance).

```sh
go get github.com/gobbo-datum-labs/gobbo/go@v1.3.0
```

The Go module is numbered on its own (1.x); `v1.3.0` is SDK release 4.1.0.

```go
import gobbo "github.com/gobbo-datum-labs/gobbo/go"

e := 3.0
sentence, err := gobbo.BuildStampSentence(gobbo.SentenceInput{
	PathOct: "52", Depth: 22, Time: "1797562800000",
	Assignment: "callsign:GDL1", Metric: "ground_speed",
	Point: "452", PointUnit: "kt", PointError: &e, Source: "adsb.lol",
})
// At 52@22 at 2026-12-18T03:00:00.000Z, callsign:GDL1's ground_speed of 452 kt ±3, per adsb.lol.

id, err := gobbo.StampIDV2(gobbo.CanonicalStampInput{ /* ... */ })
score, err := gobbo.ScoreEStamp(estamp, observed, 0)
```

The Gobbo Voxel that holds a point, exact on every machine:

```go
voxel, err := gobbo.ComputeGobbo(38.870996167380284, -77.05597707092063, 0, 22)
// voxel.PathInt.String() == "48752105195416256316", voxel.PathOct() == "5222222126004120577474"

fit, err := gobbo.ComputeGobboHigh(38.870996167380284, -77.05597707092063, 0, 5) // 5 m precision
centre := gobbo.VoxelCenterEcefPm(voxel.PathInt, voxel.Depth)                    // integer picometres
```

Also here: exact bounds, the GHN frame, Gobbo Azimuth and Tilt
(`EcefOffsetToTwoTd`) and the Gobbo Voxels along a segment
(`TraverseVoxelsBetweenEcef`).

Directions by whole numbers: the frame of a place (`DirectionFrameAt`), North, East,
Down of a displacement (`ToNed`, `FromNed`) and a true heading and pitch
as Gobbo Azimuth and Gobbo Tilt (`HeadingToGobbo`, `GobboToHeading`), in the Gobbo frame
(`"gobbo"`, the G-Line, H-Plane and N-Line) or the drone frame (`"drone"`,
true north and straight down through the ellipsoid). Whole picometres and
picodegrees, the same answer in every language
([`spec/DIRECTIONS.md`](../spec/DIRECTIONS.md)).

Test: `go test ./...`. Licence: Apache-2.0. Please credit "Gobbo 9D Voxel
Datum and Gobbo STAMP Technology" ([ATTRIBUTION](../ATTRIBUTION.md)).
