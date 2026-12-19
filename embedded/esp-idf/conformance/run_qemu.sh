#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.
#
# Builds the conformance program for one chip with ESP-IDF and runs it in
# Espressif's QEMU. Run inside an ESP-IDF environment that has QEMU (the
# espressif/idf Docker image does), after embedded/build.sh <chip>.
#
#   ./run_qemu.sh esp32c3     (QEMU machines: esp32, esp32c3, esp32s3)
#
# Exit status 0 only when the program printed its last line with failed=0.
set -eu
chip=${1:?chip}
cd "$(dirname "$0")"
b="build-$chip"
idf.py -B "$b" -DIDF_TARGET="$chip" -DSDKCONFIG="$b/sdkconfig" build
idf.py -B "$b" size-components > "$b/size-components.txt" 2>&1 || true

log="$b/qemu.log"
: > "$log"
idf.py -B "$b" qemu > "$log" 2>&1 &
waited=0
until grep -q "^GOBBO-CONFORMANCE passed=" "$log"; do
    sleep 2
    waited=$((waited + 2))
    if [ "$waited" -ge "${GOBBO_QEMU_TIMEOUT:-900}" ]; then
        echo "no result after $waited s" >&2
        break
    fi
done
pkill -f qemu-system || true
grep "GOBBO-\|^FAIL\|^  got\|^  want\|pack lines" "$log" || tail -40 "$log"
grep -q "^GOBBO-CONFORMANCE passed=[1-9][0-9]* failed=0 " "$log"
