# Gobbo for C

> **Terms:** by downloading, installing or using this SDK you agree to the [Gobbo SDK Supplemental End User License Agreement](https://github.com/gobbo-datum-labs/gobbo/blob/main/EULA.md), which sets the permitted Gobbo names and the naming of STAMP, STAMP Format and E-STAMP. The code is licensed under Apache-2.0.

`gobbo.h` gives C, C++ and any language with a C foreign-function interface
the same Gobbo Voxel address, the same `stamp_id` and the same STAMP sentence
as every other Gobbo SDK. It
is the C interface to the Rust library in [`../rust`](../rust).

```sh
cd ../rust && cargo build --release     # builds libgobbo.a and libgobbo.so
cc -I. your_program.c ../rust/target/release/libgobbo.a -lpthread -ldl -lm
```

```c
#include "gobbo.h"

double err = 3;
char *s = gobbo_stamp_sentence("52", NULL, 22, "1797562800000", "callsign:GDL1",
                               "ground_speed", "452", "kt", &err, "adsb.lol", 0, NULL);
/* At 52@22 at 2026-12-18T03:00:00.000Z, callsign:GDL1's ground_speed of 452 kt ±3, per adsb.lol. */
gobbo_string_free(s);
```

The Gobbo Voxel that holds a point:

```c
char *path = gobbo_voxel_path_int(38.870996167380284, -77.05597707092063, 0, 22);
/* 48752105195416256316 */
gobbo_string_free(path);
int depth = gobbo_depth_for_precision(38.870996167380284, -77.05597707092063, 0, 5); /* 22 */
```

Back from a Gobbo Voxel to a place:

```c
double place[3];   /* latitude, longitude in degrees, altitude in metres */
gobbo_voxel_center_lla("48752105195416256316", 22, place);
```

Directions by whole numbers
([`spec/DIRECTIONS.md`](../spec/DIRECTIONS.md)). Whole numbers go in and
come out as decimal text; an answer of several numbers is joined by `|`, and
`NULL` means the input was refused:

```c
char *p = gobbo_point_of_position(-33.9461, 151.1772, NULL);   /* x|y|z in picometres */
/* x, y and z are the three numbers of p, as text. True heading 045 and
   pitch 10 up, in picodegrees, at that point: */
char *g = gobbo_heading_to_gobbo(x, y, z, "45000000000000", "10000000000000", "drone");
/* Gobbo Azimuth|Gobbo Tilt in picodegrees */
gobbo_string_free(p);
gobbo_string_free(g);
```

The frame name is `"gobbo"` (G-Line, H-Plane, N-Line) or `"drone"` (true
north, straight down through the ellipsoid). Also `gobbo_direction_frame`,
`gobbo_to_ned`, `gobbo_from_ned`, `gobbo_azimuth_tilt`,
`gobbo_heading_pitch` and their ways back.

**ESP32 and other small boards:** the same header over a build with no
operating system underneath, see [`../embedded`](../embedded).

Test: `make test`. Licence: Apache-2.0.
