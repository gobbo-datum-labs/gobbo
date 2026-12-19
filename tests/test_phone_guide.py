# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.
"""Every number docs/PHONES.md states, worked out again by the reference."""
import math
import os
import struct

import pytest

from gobbo.core import levels as V
from gobbo.core import line4 as L

GUIDE = open(os.path.join(os.path.dirname(__file__), "..", "docs", "PHONES.md"), encoding="utf-8").read()
FACT_MS = 1797675617123


def record(**changes):
    values = dict(
        time=L.time_cell_from_unix(FACT_MS, "ms").text, assignment="phone:demo-1", metric="true_heading_deg",
        point="271.5", source="phone-guide", created_at_ms=FACT_MS + 500, fact_kind="raw_measurement",
        lat=13.4443, lon=144.7937, alt=85.0, position_error=5.0, point_error=3.0)
    values.update(changes)
    return L.make_record(**values)


def test_the_record_of_the_guide():
    r = record()
    assert r.stamp.temporal == "2026-12-19T10:20:17.123"
    assert (r.address, r.stamp_id, r.fact_id) == (
        "gv1:26:134924688922145116500449:50",
        "44a1cebbc18b0f8a416fdfdd04b65ae9b05286a3473700cd91b666b537c7b0ad",
        "d089e1da89f23277c790afe5293d8edbf3e2c40665671f83967260a50bd85bf6")
    for text in (r.address, r.stamp_id, r.fact_id, str(FACT_MS), str(FACT_MS + 500), "2026-12-19T10:20:17.123"):
        assert text in GUIDE


def test_height_or_error_not_stated():
    no_height = record(alt=None)
    assert no_height.address == "gv1:26:134924688922145116502118:87" and no_height.stamp.alt is None
    no_error = record(position_error=None)
    assert no_error.address == "gv1:60:684149451591057564874781497421753188775863075318050044:29"
    assert no_height.address in GUIDE and no_error.address in GUIDE


def test_an_error_that_is_not_above_zero_is_refused():
    for bad in (0.0, -1.0):
        with pytest.raises(L.Line4Error):
            record(position_error=bad)


def test_a_32_bit_accuracy_keeps_its_exact_value():
    widened = struct.unpack(">f", struct.pack(">f", 3.9))[0]
    r = record(position_error=widened)
    assert r.stamp.position_error == 3.9000000953674316 and r.address == record().address


@pytest.mark.parametrize("low, level, step, edge", [(128.0, 58, "3.2 nm", "3.47 nm"), (64.0, 59, "1.6 nm", "1.73 nm"),
                                                    (32.0, 60, "0.8 nm", "0.87 nm")])
def test_how_far_a_64_bit_degree_reaches(low, level, step, edge):
    # The smallest step of a float64 from `low` up to twice `low`, as a length on the equator.
    step_pm = math.ulp(low) * V.DEGREE_PM
    reached = max(n for n in range(61) if step_pm * 2 ** n <= 10 ** 21)
    assert reached == level
    assert f"{step_pm / 1000:.1f} nm" == step
    assert f"| {step} | {level} | {edge} |" in GUIDE or f"| {step} or finer | {level} | {edge} |" in GUIDE


@pytest.mark.parametrize("error_m, level, edge", [(1, 28, "3.73 m"), (3, 27, "7.45 m"), (5, 26, "14.9 m"),
                                                  (10, 25, "29.8 m"), (30, 23, "119 m"), (65, 22, "238 m"),
                                                  (1000, 18, "3.81 km")])
def test_the_level_the_stated_error_gives(error_m, level, edge):
    assert L.size_depth(L.error_radius_pm(float(error_m))) == level
    assert f"| {error_m:,} m | {level} | {edge} |" in GUIDE
