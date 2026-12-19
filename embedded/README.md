# Gobbo for ESP32 and other small boards

> **Terms:** by downloading, installing or using this SDK you agree to the [Gobbo SDK Supplemental End User License Agreement](https://github.com/gobbo-datum-labs/gobbo/blob/main/EULA.md), which sets the permitted Gobbo names and the naming of STAMP, STAMP Format and E-STAMP. The code is licensed under Apache-2.0.

The Gobbo 9D Voxel Datum and Gobbo STAMP on a microcontroller, with the same
answers as every other Gobbo SDK:

- latitude, longitude and altitude to the Gobbo Voxel, and the centre of a
  Gobbo Voxel back to latitude, longitude and altitude
- `stamp_id` and the STAMP sentence (and its E-STAMP future tense)
- the STAMP vector (`stampvec:1`, 512 numbers)

It is the same code as [`../rust`](../rust), built without the Rust standard
library, behind the same C header as [`../c`](../c/gobbo.h). It needs no
operating system and no files: only `malloc`, `free` and `abort` from the
board's C library.

## What it costs on the board

Measured with ESP-IDF 6.1.1, built for size.

| | ESP32, ESP32-S2, ESP32-S3 (Xtensa) | ESP32-C2, -C3, -C5, -C6, -C61, -H2 (RISC-V) |
|---|---|---|
| Flash | 292 KB (150 KB code, 141 KB tables) | 311 KB (162 KB code, 150 KB tables) |
| Fixed RAM (`.data` + `.bss`) | 0 | 0 |
| Heap at the peak of one call | `stamp_id` 0.8 KB, sentence 0.5 KB, Gobbo Voxel 0.8 KB, STAMP vector 5.2 KB | the same |
| Stack | under 4 KB for the whole test program | under 3 KB |

The heap is given back when the call returns. The 512 numbers of a STAMP
vector are written to the caller's own 4 KB buffer, which is not in the
figure above. About half of the flash is the Unicode table that makes the
same text give the same `stamp_id` however it was typed (NFC).

## What was run, and what was not

No physical board has run this code yet. What has been run:

| Check | Result |
|---|---|
| The whole conformance pack, in the Rust tests, in the small-board (`no_std`) build on a desktop | passes |
| The conformance pack through `gobbo.h` on an **emulated** ESP32, ESP32-S3 and ESP32-C3 (ESP-IDF 6.1.1, Espressif's QEMU 9.2.2) | 247 of 247 checks pass on each |
| Built and linked into an ESP-IDF 6.1.1 program, not run (the emulator has no such machine) | ESP32-S2, ESP32-C2, ESP32-C5, ESP32-C6, ESP32-C61, ESP32-H2 |
| Arduino example, compiled and linked with the Arduino ESP32 core 2.0.9, not run | ESP32, ESP32-S3 |
| Compiled only | ARM Cortex-M0/M0+ (`thumbv6m`), Cortex-M4F/M7F (`thumbv7em`) |

The 247 checks are every case of the pack that `gobbo.h` can be asked:
every `stamp_id` (and the NFC/NFD pair), every sentence, the Gobbo Voxel
address of every pack point at depths 22 to 60 with its exact centre and
Sphere-in-Voxel depths, and all 512 numbers of every STAMP vector, compared
bit for bit, plus the records that must be refused. Four pack cases cannot
be put to a C interface and are counted as skipped: one text holding U+0000
(C text ends there), one tense `gobbo.h` has no argument for, and two
negative numbers of the number-format list. E-STAMP scoring, the segment
walk, the float GHN frame and the float Gobbo Azimuth and Tilt are in the
Rust interface but not in `gobbo.h`; they are covered by the first row.
Directions by whole numbers are in `gobbo.h`, tested through it on a desktop
(`c/`, `make test`) and in the small-board build by the first row; they are
not among the 247 checks run on the emulated boards.

Known gaps: the Arduino example does not link for the RISC-V chips with the
2021 compiler of Arduino ESP32 core 2.0.9 (the ESP-IDF 6.1.1 compiler links
them); current Arduino cores (3.x) have not been tried. 8-bit boards
(Arduino Uno and other AVR) are out of reach: their `double` is 32 bits.

## Build the library

```sh
rustup component add llvm-tools
rustup target add riscv32imc-unknown-none-elf riscv32imac-unknown-none-elf \
    thumbv6m-none-eabi thumbv7em-none-eabihf
embedded/build.sh                 # every chip, or name them: embedded/build.sh esp32c3
```

The Xtensa chips (ESP32, ESP32-S2, ESP32-S3) also need Espressif's Rust
toolchain, installed as the rustup toolchain `esp`
([espup](https://github.com/esp-rs/espup)). The RISC-V and ARM chips need
only stable Rust.

`build.sh` writes `embedded/dist/<chip>/libgobbo.a` and `gobbo.h`, fills the
ESP-IDF component in `esp-idf/gobbo` and makes the Arduino library in
`dist/arduino/Gobbo`. Each library shows only the `gobbo_*` functions.

## ESP-IDF

Add the component directory to your project and call the functions of
[`gobbo.h`](../c/gobbo.h):

```cmake
set(EXTRA_COMPONENT_DIRS "path/to/embedded/esp-idf/gobbo")
```

```c
#include "gobbo.h"

char *voxel = gobbo_voxel_path_int(38.870996167380284, -77.05597707092063, 0, 22);
/* 48752105195416256316 */
double place[3];
gobbo_voxel_center_lla(voxel, 22, place);   /* latitude, longitude, altitude of its centre */
gobbo_string_free(voxel);
```

Run the conformance pack yourself (inside an ESP-IDF environment with QEMU,
for example the `espressif/idf` Docker image):

```sh
embedded/build.sh esp32c3
embedded/esp-idf/conformance/run_qemu.sh esp32c3     # also esp32, esp32s3
```

To run it on a real board: `idf.py -B build-esp32c3 flash monitor` in
`esp-idf/conformance` after the build, and read the last line,
`GOBBO-CONFORMANCE passed=247 failed=0 skipped=4`.

## Arduino (ESP32 boards)

Copy `embedded/dist/arduino/Gobbo` into your Arduino `libraries` folder and
open the example `GobboVoxel`.

## Other boards, and Rust on a board

For another 32-bit board, link `dist/<chip>/libgobbo.a` with `gobbo.h`; the
board's C library must provide `malloc`, `free` and `abort`.

In a Rust program for a board, use the crate directly; it needs an
allocator and nothing else:

```toml
gobbo = { version = "3", default-features = false }
```

Licence: Apache-2.0. Please credit "Gobbo 9D Voxel Datum and Gobbo STAMP
Technology" ([ATTRIBUTION](../ATTRIBUTION.md)).
