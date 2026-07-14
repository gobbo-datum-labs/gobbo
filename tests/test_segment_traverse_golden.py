"""P1.10: segment traversal path_int sequence matches TS golden JSON."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from gobbo.core.voxel_traverse import traverse_voxels_between_ecef

_REPO_ROOT = Path(__file__).resolve().parents[4]
_GOLDEN = _REPO_ROOT / "lib" / "__tests__" / "fixtures" / "segment-traverse-golden.json"


@pytest.fixture(scope="module")
def golden_cases():
    if not _GOLDEN.is_file():
        # TS golden fixtures live in the private monorepo; standalone SDK
        # checkouts skip this cross-implementation parity test.
        pytest.skip(f"TS golden fixture not present outside the monorepo: {_GOLDEN}")
    data = json.loads(_GOLDEN.read_text(encoding="utf-8"))
    assert data.get("version") == 1
    return data["cases"]


@pytest.mark.parametrize("case_id", ["degenerate-bixby", "coast-coast-d10", "ok-multi-d18"])
def test_segment_traverse_matches_ts_golden(golden_cases, case_id):
    case = next(c for c in golden_cases if c["id"] == case_id)
    depth = case["depth"]
    sx, sy, sz = case["start"]
    ex, ey, ez = case["end"]
    steps = traverse_voxels_between_ecef((sx, sy, sz), (ex, ey, ez), depth)
    assert [str(s.path_int) for s in steps] == case["path_ints"]


def test_max_voxels_cap(golden_cases):
    case = next(c for c in golden_cases if c["id"] == "ok-multi-d18")
    depth = case["depth"]
    sx, sy, sz = case["start"]
    ex, ey, ez = case["end"]
    steps = traverse_voxels_between_ecef((sx, sy, sz), (ex, ey, ez), depth, max_voxels=3)
    assert len(steps) == 3
    assert [str(s.path_int) for s in steps] == case["path_ints"][:3]
