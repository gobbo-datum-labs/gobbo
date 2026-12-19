# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

# The shared conformance pack, one case per line, made from ../../../conformance.
set(pack "${CMAKE_CURRENT_LIST_DIR}/pack.jsonl")
execute_process(
    COMMAND python3 "${CMAKE_CURRENT_LIST_DIR}/../split_pack.py"
            "${CMAKE_CURRENT_LIST_DIR}/../../../../conformance" "${pack}"
    RESULT_VARIABLE split_result)
if(NOT split_result EQUAL 0)
    message(FATAL_ERROR "split_pack.py failed")
endif()

# cJSON reads each line. It is fetched at a fixed version and checked by hash;
# it is used by this test program only and is not part of the Gobbo library.
set(cjson_dir "${CMAKE_BINARY_DIR}/cjson")
set(cjson_url "https://raw.githubusercontent.com/DaveGamble/cJSON/v1.7.19")
file(DOWNLOAD "${cjson_url}/cJSON.c" "${cjson_dir}/cJSON.c"
     EXPECTED_HASH SHA256=298581a04a36c0165da4b0aade235c23088cb2faa58651d720ea2f3706ed0b0d)
file(DOWNLOAD "${cjson_url}/cJSON.h" "${cjson_dir}/cJSON.h"
     EXPECTED_HASH SHA256=25b0145150d500498e4d209cec69c18c42cf818bffcc54690be3b895a2a16dee)

idf_component_register(SRCS "main.c" "${cjson_dir}/cJSON.c"
                       INCLUDE_DIRS "${cjson_dir}"
                       PRIV_REQUIRES gobbo heap
                       EMBED_TXTFILES "${pack}")

# Count the memory the Gobbo library takes from the heap.
target_link_libraries(${COMPONENT_LIB} INTERFACE "-Wl,--wrap=malloc" "-Wl,--wrap=free")
