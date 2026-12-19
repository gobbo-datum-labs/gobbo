# Gobbo for C# and .NET

> **Terms:** by downloading, installing or using this SDK you agree to the [Gobbo SDK Supplemental End User License Agreement](https://github.com/gobbo-datum-labs/gobbo/blob/main/EULA.md), which sets the permitted Gobbo names and the naming of STAMP, STAMP Format and E-STAMP. The code is licensed under Apache-2.0.

The same Gobbo Voxel, the same `stamp_id`, the same STAMP sentence, the same
STAMP vector and the same E-STAMP scoring as every other Gobbo SDK, held to the
shared [conformance pack](https://github.com/gobbo-datum-labs/gobbo/tree/main/conformance).
Written in C# from the ground up: no native library and no dependencies.

One package, `Gobbo`, for:

- .NET 8 and later (servers, cloud, desktop)
- .NET Standard 2.0: .NET Framework 4.6.1 and later, Mono, Xamarin and Unity

```sh
dotnet add package Gobbo
```

In Unity, add `lib/netstandard2.0/Gobbo.dll` from the package to `Assets/Plugins`.

## The Gobbo Voxel that holds a point

Exact on every machine. The address is worked out in integer arithmetic.

```csharp
using GobboDatumLabs;

Voxel voxel = GobboDatum.ComputeGobbo(38.870996167380284, -77.05597707092063, 0.0, 22);
// voxel.PathInt.ToString() == "48752105195416256316", voxel.PathOct == "5222222126004120577474"

Voxel fit = GobboDatum.ComputeGobboHigh(38.870996167380284, -77.05597707092063, 0.0, 5.0); // 5 m precision
EcefPm centre = GobboDatum.VoxelCenterEcefPm(voxel.PathInt, voxel.Depth);                   // integer picometres
BoundsPm bounds = GobboDatum.VoxelBoundsPm(voxel.PathInt, voxel.Depth);                     // exact edges
```

## A STAMP: its id, its sentence, its vector

```csharp
string sentence = Gobbo.BuildStampSentence(new SentenceInput
{
    PathOct = "52", Depth = 22, Time = "1797562800000",
    Assignment = "callsign:GDL1", Metric = "ground_speed",
    Point = "452", PointUnit = "kt", PointError = 3.0, Source = "adsb.lol",
});
// At 52@22 at 2026-12-18T03:00:00.000Z, callsign:GDL1's ground_speed of 452 kt ±3, per adsb.lol.

string id = Gobbo.StampIdV2(new CanonicalStampInput { /* ... */ });
double[] vector = StampVector.Build(new StampVectorInput { /* ... */ }); // 512 numbers, stampvec:1
EStampScore score = Gobbo.ScoreEStamp(estamp, observed);                 // an E-STAMP against the real STAMP
```

Also here: the GHN frame, Gobbo Azimuth and Tilt (`EcefOffsetToTwoTd`) and the
Gobbo Voxels along a segment (`TraverseVoxelsBetweenEcef`).

Directions by whole numbers: the frame of a place (`Directions.Frame`), North, East,
Down of a displacement (`Directions.ToNed`, `Directions.FromNed`) and a true heading and pitch
as Gobbo Azimuth and Gobbo Tilt (`Directions.HeadingToGobbo`, `Directions.GobboToHeading`), in the Gobbo frame
(`"gobbo"`, the G-Line, H-Plane and N-Line) or the drone frame (`"drone"`,
true north and straight down through the ellipsoid). Whole picometres and
picodegrees, the same answer in every language
([`spec/DIRECTIONS.md`](../spec/DIRECTIONS.md)).

## The same answer everywhere

Numbers are written and read by the SDK's own exact code, never by the
runtime's formatting, so the result does not change with the .NET version, the
operating system or the user's language settings. Text outside ASCII is
normalised to NFC by the runtime; on .NET 5 and later that needs ICU, which is
there unless the application turns on invariant globalization.

Any input the standard refuses raises `GobboException`.

## Test

```sh
dotnet test csharp/tests/Gobbo.Tests
```

runs every file of the conformance pack. The .NET Standard 2.0 build has also
been run against the pack on Mono.

Licence: Apache-2.0. Please credit "Gobbo 9D Voxel Datum and Gobbo STAMP
Technology" ([ATTRIBUTION](https://github.com/gobbo-datum-labs/gobbo/blob/main/ATTRIBUTION.md)).
Gobbo Datum Labs; invented by Adam Gobbo.
