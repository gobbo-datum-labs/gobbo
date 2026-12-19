# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.
#
# ESP-IDF component "gobbo": gobbo.h and the static library for the chip
# being built. Run embedded/build.sh first; it places both here.
idf_component_register(INCLUDE_DIRS "include")

set(gobbo_lib "${CMAKE_CURRENT_LIST_DIR}/lib/${IDF_TARGET}/libgobbo.a")
if(NOT EXISTS "${gobbo_lib}")
    message(FATAL_ERROR "Gobbo library for ${IDF_TARGET} not found at ${gobbo_lib}. Run embedded/build.sh ${IDF_TARGET} first.")
endif()
add_prebuilt_library(gobbo_prebuilt "${gobbo_lib}")
target_link_libraries(${COMPONENT_LIB} INTERFACE gobbo_prebuilt)
