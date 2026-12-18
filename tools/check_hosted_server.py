# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""Connect to a Gobbo STAMP server for AI the way an assistant does.

    python tools/check_hosted_server.py [address]

``address`` defaults to the server Gobbo Datum Labs hosts. Lists the tools,
finds a Gobbo Voxel, and reads public STAMPs and E-STAMPs around two places.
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
            if names != TOOLS:
                print("FAILED: expected", ", ".join(TOOLS))
                return 1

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
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(check(sys.argv[1] if len(sys.argv) > 1 else HOSTED)))
