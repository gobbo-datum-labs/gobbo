# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.
cmake_minimum_required(VERSION 3.16)
set(EXTRA_COMPONENT_DIRS "${CMAKE_CURRENT_LIST_DIR}/../gobbo")
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
# Build only the ESP-IDF parts this program needs. (With every part built in,
# the emulated ESP32-S3 stops in start-up before any program runs.)
idf_build_set_property(MINIMAL_BUILD ON)
project(gobbo_conformance)
