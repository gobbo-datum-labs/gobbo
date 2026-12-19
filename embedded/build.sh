#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.
#
# Builds the Gobbo library for small boards as a static library, one per
# chip family, and places each where the ESP-IDF component expects it.
#
#   embedded/build.sh                 every target below
#   embedded/build.sh esp32c3 esp32   only these
#
# RISC-V and ARM targets need only stable Rust:
#   rustup component add llvm-tools
#   rustup target add riscv32imc-unknown-none-elf riscv32imac-unknown-none-elf \
#       thumbv6m-none-eabi thumbv7em-none-eabihf
# The Xtensa chips (esp32, esp32s2, esp32s3) need Espressif's Rust toolchain,
# installed as the rustup toolchain "esp" (https://github.com/esp-rs/espup).
set -eu

here=$(cd "$(dirname "$0")" && pwd)
rust="$here/../rust"
out="$here/esp-idf/gobbo/lib"
dist="$here/dist"

rust_target() {
    case "$1" in
        esp32) echo xtensa-esp32-none-elf ;;
        esp32s2) echo xtensa-esp32s2-none-elf ;;
        esp32s3) echo xtensa-esp32s3-none-elf ;;
        esp32c2 | esp32c3) echo riscv32imc-unknown-none-elf ;;
        esp32c5 | esp32c6 | esp32c61 | esp32h2) echo riscv32imac-unknown-none-elf ;;
        cortex-m0) echo thumbv6m-none-eabi ;;
        cortex-m4f) echo thumbv7em-none-eabihf ;;
        *) echo "unknown target $1" >&2; exit 2 ;;
    esac
}

host=$(rustc -vV | sed -n 's/^host: //p')
llvm_bin=$(rustc --print sysroot)/lib/rustlib/$host/bin
[ -x "$llvm_bin/llvm-ar" ] || { echo "run: rustup component add llvm-tools" >&2; exit 2; }

[ $# -gt 0 ] || set -- esp32 esp32s2 esp32s3 esp32c2 esp32c3 esp32c5 esp32c6 esp32c61 esp32h2 cortex-m0 cortex-m4f

for chip in "$@"; do
    target=$(rust_target "$chip")
    case "$target" in
        xtensa-*) tools=$(rustc +esp --print sysroot)/lib/rustlib/$host/bin ;;
        *) tools=$llvm_bin ;;
    esac
    case "$target" in
        xtensa-*) (cd "$rust" && cargo +esp build -Zbuild-std=core,alloc --profile small --locked \
            --no-default-features --features c-embedded --target "$target") ;;
        *) (cd "$rust" && cargo build --profile small --locked \
            --no-default-features --features c-embedded --target "$target") ;;
    esac
    raw="$rust/target/$target/small/libgobbo.a"

    # Rust's own runtime carries weak copies of C runtime functions (memcpy,
    # the float helpers, sqrt, ...). Left visible they can take the place of
    # the board's own. So: link the archive into one object and keep only
    # the gobbo_* names visible.
    work="$rust/target/$target/small/gobbo-one"
    mkdir -p "$work/members"
    (cd "$work/members" && "$llvm_bin/llvm-ar" x "$raw")
    "$tools/rust-lld" -flavor gnu -r -o "$work/gobbo.o" "$work"/members/*.o
    "$tools/rust-objcopy" --strip-debug --wildcard --keep-global-symbol='gobbo_*' "$work/gobbo.o"
    lib="$work/libgobbo.a"
    "$llvm_bin/llvm-ar" rcs "$lib.new" "$work/gobbo.o" && mv "$lib.new" "$lib"
    case "$chip" in
        esp32*) mkdir -p "$out/$chip" && cp "$lib" "$out/$chip/libgobbo.a" ;;
    esac
    mkdir -p "$dist/$chip" && cp "$lib" "$dist/$chip/libgobbo.a"
    echo "built $chip ($target)"
done

mkdir -p "$here/esp-idf/gobbo/include"
cp "$here/../c/gobbo.h" "$here/esp-idf/gobbo/include/gobbo.h"
cp "$here/../c/gobbo.h" "$dist/gobbo.h"

# The Arduino library for the ESP32 core: gobbo.h and one library per chip.
ard="$dist/arduino/Gobbo"
mkdir -p "$ard/src"
cp -R "$here/arduino/Gobbo/examples" "$ard/"
version=$(sed -n 's/^version = "\(.*\)"/\1/p' "$rust/Cargo.toml" | head -1)
sed "s/@VERSION@/$version/" "$here/arduino/Gobbo/library.properties.in" > "$ard/library.properties"
cp "$here/../c/gobbo.h" "$ard/src/gobbo.h"
cp "$here/../LICENSE" "$here/../NOTICE" "$here/../EULA.md" "$ard/" 2>/dev/null || true
for chip in "$@"; do
    case "$chip" in
        esp32*) mkdir -p "$ard/src/$chip" && cp "$dist/$chip/libgobbo.a" "$ard/src/$chip/libgobbo.a" ;;
    esac
done
