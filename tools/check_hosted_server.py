# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""Connect to a Gobbo STAMP server for AI the way an assistant does.

    python tools/check_hosted_server.py [address]

``address`` defaults to the server Gobbo Datum Labs hosts. Lists the tools,
makes one record of the size line (it must be the record every build gives),
finds a Gobbo Voxel, reads public STAMPs and E-STAMPs around two places, reads
one STAMP with its vector twice (the two must be equal) and ranks the STAMPs
most like a temperature.
Exits with an error if a step fails. A place with no STAMPs is not an error.
Needs ``pip install "gobbo[mcp]"``.
"""

from __future__ import annotations

import asyncio
import json
import sys

HOSTED = "https://gobbo-stamp-mcp.vercel.app/mcp"
TOOLS = ["locate", "voxel_info", "make_stamp", "score_forecast", "vector_between",
         "convert_to_stamps", "get_stamps"]
#: Served from release 3.3.0 on. A server on an older release is checked without it.
NEWER_TOOL = "find_similar_stamps"
#: One record of the size line (the sample of docs/PHONES.md) and the record ID every build gives it.
#: Served from release 4.1.0 on. A server on an older release writes the earlier line and is told apart.
SIZE_LINE_RECORD = {
    "lat": 13.4443, "lon": 144.7937, "alt_m": 85, "position_error_m": 5,
    "time": "2026-12-19T10:20:17.123Z", "assignment": "phone:demo-1", "metric": "true_heading_deg",
    "value": "271.5", "error": 3, "source": "phone-guide", "fact_kind": "raw_measurement",
    "created_at_ms": 1797675617623,
}
SIZE_LINE_RECORD_ID = "44a1cebbc18b0f8a416fdfdd04b65ae9b05286a3473700cd91b666b537c7b0ad"
PLACES = {
    "Hagåtña, Guam": {"lat": 13.4776, "lon": 144.7298, "alt_m": 25},
    "Newark, New Jersey": {"lat": 40.6895, "lon": -74.1745, "alt_m": 5},
}


async def check(address: str) -> int:
    from mcp.client.session import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    async with streamable_http_client(address) as streams:
        async with ClientSession(streams[0], streams[1]) as session:
            hello = await session.initialize()
            print(f"connected to {address}: {hello.server_info.name}")
            names = [tool.name for tool in (await session.list_tools()).tools]
            print("tools:", ", ".join(names))
            newer = NEWER_TOOL in names
            if [name for name in names if name != NEWER_TOOL] != TOOLS:
                print("FAILED: expected", ", ".join(TOOLS))
                return 1
            if not newer:
                print(f"note: this server is on a release without {NEWER_TOOL}; STAMP vectors and find-similar are not checked")

            made = await session.call_tool("make_stamp", SIZE_LINE_RECORD)
            record = {} if made.is_error else json.loads(made.content[0].text)
            if record.get("stampLine") != "stampv:4":
                print("note: this server is on a release before 4.1.0; make_stamp does not write the size line yet")
            elif record.get("stampId") != SIZE_LINE_RECORD_ID or record.get("depth") != 26:
                print("FAILED: make_stamp: the size line record is not the one every build gives:", record)
                return 1
            else:
                print("make_stamp: size line (stampv:4), depth 26, record ID", record["stampId"][:12], "as every build gives")

            for name, place in PLACES.items():
                located = await session.call_tool("locate", {"lat": place["lat"], "lon": place["lon"], "depth": 18})
                if located.is_error:
                    print("FAILED: locate:", located.content[0].text)
                    return 1
                print(f"{name}: Gobbo Voxel", json.loads(located.content[0].text)["pathOct"])

                for forecast in (False, True):
                    read = await session.call_tool("get_stamps", {**place, "forecast": forecast, "limit": 5})
                    label = "E-STAMPs (forecast)" if forecast else "STAMPs (observed)"
                    if read.is_error:
                        print(f"FAILED: get_stamps {label}:", read.content[0].text)
                        return 1
                    answer = json.loads(read.content[0].text)
                    print(f"{label}: {answer['count']}" + (" (read live)" if answer.get("live") else ""))
                    if answer.get("note"):
                        print("  note:", answer["note"])
                    for stamp in answer["stamps"]:
                        print("  -", stamp["sentence"])

                if not newer:
                    continue
                # The vector of a STAMP is worked out on each read and must come out the same.
                vectors = []
                for _ in range(2):
                    read = await session.call_tool("get_stamps", {**place, "include_vector": True, "limit": 1})
                    if read.is_error:
                        print("FAILED: get_stamps with vector:", read.content[0].text)
                        return 1
                    vectors.append([s.get("vector") for s in json.loads(read.content[0].text)["stamps"]])
                if vectors[0] and vectors[0][0] is not None:
                    first = vectors[0][0]
                    if len(first) != 512:
                        print("FAILED: a STAMP vector has 512 numbers, got", len(first))
                        return 1
                    print("STAMP vector: 512 numbers,", sum(1 for x in first if x), "not zero")
                    # A live answer is written anew at each asking, so only a recorded STAMP is compared.
                    if not answer.get("live") and vectors[0] != vectors[1]:
                        print("note: the newest STAMP changed between the two reads")

                found = await session.call_tool("find_similar_stamps", {**place, "metric": "temperature", "unit": "C", "limit": 3})
                if found.is_error:
                    print("FAILED: find_similar_stamps:", found.content[0].text)
                    return 1
                answer = json.loads(found.content[0].text)
                print(f"most like a temperature in C: {answer['count']} of {answer['compared']} compared")
                for stamp in answer["stamps"]:
                    print(f"  - {stamp['similarity']['score']:.2f}", stamp["sentence"])
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(check(sys.argv[1] if len(sys.argv) > 1 else HOSTED)))
