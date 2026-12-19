# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.
"""The level table against the shared pack (spec/LEVELS.md)."""
import json
import os
import sys

import pytest

import gobbo
from gobbo.core import levels as V
from gobbo.core import line4

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import level_table as tool  # noqa: E402

PACK_PATH = os.path.join(ROOT, "conformance", "level-table-vectors.json")
PACK = json.load(open(PACK_PATH, encoding="utf-8"))


def as_case(r):
    return {
        "level": r.level, "edgePm": str(r.edge_pm), "dmsUnit": r.dms_unit, "dmsDecimals": r.dms_decimals,
        "dmUnit": r.dm_unit, "dmDecimals": r.dm_decimals, "ddDecimals": r.dd_decimals,
        "heightDecimals": r.height_decimals,
    }


def test_every_row():
    assert len(PACK["rows"]) == 61
    assert str(V.DEGREE_PM) == PACK["degreePm"]
    for case in PACK["rows"]:
        assert as_case(V.level_row(case["level"])) == case
    assert [as_case(r) for r in V.level_table()] == PACK["rows"]


def test_refused():
    for level in PACK["refused"] + [True, 26.0, "26", None]:
        with pytest.raises(V.LevelError):
            V.level_row(level)


def test_edge_is_the_edge_of_the_size_line():
    for r in V.level_table():
        assert r.edge_pm == line4.edge_pm(r.level) == 10 ** 21 >> r.level


def test_same_table_with_the_longest_degree_of_latitude(monkeypatch):
    table = V.level_table()
    monkeypatch.setattr(V, "DEGREE_PM", 111_693_979_559_127_503)
    assert V.level_table() == table


def test_package_exports():
    assert gobbo.level_row(26) == V.level_row(26)
    assert gobbo.level_table() == V.level_table()
    row = gobbo.level_row(26)
    assert (row.edge_pm, row.dms_unit, row.dms_decimals, row.dm_unit, row.dm_decimals, row.dd_decimals) == (
        14901161193847, "second", 1, "minute", 3, 4)


def test_pack_file_is_what_the_tool_writes():
    assert open(PACK_PATH, encoding="utf-8").read() == tool.pack_text()


def between(path):
    text = open(os.path.join(ROOT, path), encoding="utf-8").read()
    start, end = "<!-- level-table:start -->\n", "<!-- level-table:end -->"
    assert text.count(start) == 1 and text.count(end) == 1
    return text.split(start)[1].split(end)[0]


def test_readme_and_spec_print_the_table():
    assert between("README.md") == tool.readme_table()
    assert between(os.path.join("spec", "LEVELS.md")) == tool.spec_table()
