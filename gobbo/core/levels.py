# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.
"""The level table: the edge of the Gobbo Voxel at every level and the fewest
written digits of a latitude, a longitude and a height that reach it.

Normative text: ``spec/LEVELS.md``. Conformance vectors:
``conformance/level-table-vectors.json`` (all 61 levels; ``tools/level_table.py``
writes them from this module).

The table is whole-number arithmetic only. It defines no identity and changes
no answer of any line. The datum never reads written digits as an error: the
level of a record comes from its stated error (``spec/STAMP_LINE_4.md``
section 4). The table says how many digits a writing must carry to tell apart
neighbouring Gobbo Voxels of a level.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List

from .gobbo_exact import ROOT_PICOMETERS

MAX_LEVEL = 60
#: One degree of arc along the equator of WGS 84, to the nearest picometre
#: (2 x pi x 6,378,137 m / 360).
DEGREE_PM = 111_319_490_793_273_573
#: One metre in picometres.
METRE_PM = 10 ** 12

DEGREE = "degree"
MINUTE = "minute"
SECOND = "second"


class LevelError(ValueError):
    """A level the table does not have."""


@dataclass(frozen=True)
class LevelRow:
    """One row of the level table (``spec/LEVELS.md`` section 3)."""

    #: The level (depth), 0 to 60.
    level: int
    #: Edge of the Gobbo Voxel, whole picometres rounded down.
    edge_pm: int
    #: Degrees, minutes, seconds: the smallest unit that must be written.
    dms_unit: str
    #: Degrees, minutes, seconds: decimals of that unit.
    dms_decimals: int
    #: Degrees and decimal minutes: the smallest unit that must be written.
    dm_unit: str
    #: Degrees and decimal minutes: decimals of that unit.
    dm_decimals: int
    #: Decimal degrees: decimals of a degree.
    dd_decimals: int
    #: Height: decimals of a metre.
    height_decimals: int


def _decimals(width: int, unit_edges: int) -> int:
    """Smallest n >= 0 with ``width <= unit_edges * 10**n``."""
    n = 0
    while width > unit_edges * 10 ** n:
        n += 1
    return n


def level_row(level: int) -> LevelRow:
    """The row of one level, 0 to 60; any other level is refused."""
    if isinstance(level, bool) or not isinstance(level, int) or not 0 <= level <= MAX_LEVEL:
        raise LevelError("level must be a whole number from 0 to 60")
    # One degree, counted in edges of this level, is width / ROOT_PICOMETERS.
    width = DEGREE_PM << level
    if width <= ROOT_PICOMETERS:
        dms_unit, dms_decimals = DEGREE, 0
        dm_unit, dm_decimals = DEGREE, 0
    else:
        dm_unit, dm_decimals = MINUTE, _decimals(width, ROOT_PICOMETERS * 60)
        if width <= ROOT_PICOMETERS * 60:
            dms_unit, dms_decimals = MINUTE, 0
        else:
            dms_unit, dms_decimals = SECOND, _decimals(width, ROOT_PICOMETERS * 3600)
    return LevelRow(
        level=level,
        edge_pm=ROOT_PICOMETERS >> level,
        dms_unit=dms_unit,
        dms_decimals=dms_decimals,
        dm_unit=dm_unit,
        dm_decimals=dm_decimals,
        dd_decimals=_decimals(width, ROOT_PICOMETERS),
        height_decimals=_decimals(METRE_PM << level, ROOT_PICOMETERS),
    )


def level_table() -> List[LevelRow]:
    """All 61 rows, level 0 first."""
    return [level_row(level) for level in range(MAX_LEVEL + 1)]
