#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.
"""Writes the shared conformance pack as one case per line.

A small board cannot hold a whole pack file in memory as a parsed tree, so
the board reads one case at a time. Nothing is recomputed here: every value
is copied from the pack as it is.
"""
import json
import sys

src, out = sys.argv[1], sys.argv[2]


def load(name):
    with open(f"{src}/{name}", encoding="utf-8") as f:
        return json.load(f)


lines = []


def add(kind, case):
    # C text ends at the first NUL, so gobbo.h cannot be handed a text with
    # U+0000 inside it. Such a case is counted as skipped, by name.
    if "\\u0000" in json.dumps(case):
        kind, case = "not_in_c", {"name": case.get("name", "")}
    lines.append(json.dumps({"k": kind, "c": case}, ensure_ascii=False, separators=(",", ":")))


p = load("stamp-canonical-v2-vectors.json")
for c in p["cases"]:
    add("id", c)
for c in p["nfcPairs"]:
    add("id_pair", c)
for c in p["rejected"]:
    add("id_refused", c)
for c in p["jsNumberString"]:
    add("number", c)

p = load("stamp-sentence-vectors.json")
for c in p["cases"]:
    add("sentence", c)
for c in p["rejected"]:
    add("sentence_refused", c)

p = load("gobbo-golden-vectors.json")
for pt in p["points"]:
    add("point", {k: pt[k] for k in ("name", "lat", "lon", "alt", "ecefPm", "sphereInVoxel")})
    for v in pt["voxels"]:
        add("voxel", {"name": pt["name"], "lat": pt["lat"], "lon": pt["lon"], "alt": pt["alt"],
                      "depth": v["depth"], "pathInt": v["pathInt"], "pathOct": v["pathOct"],
                      "centerEcefPm": v["centerEcefPm"]})

p = load("stamp-vector-vectors.json")
for c in p["cases"]:
    add("vector", c)
for c in p["nfcPairs"]:
    add("vector_pair", c)
for c in p["rejected"]:
    add("vector_refused", c)

with open(out, "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(lines) + "\n")
