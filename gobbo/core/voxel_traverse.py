# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""
Voxel traversal along an ECEF segment — parity target: lib/gobbo-voxel-traverse.ts

Uses WGS84 ECEF meters and the same Gobbo offset as TypeScript (g = 500_000_000 + ecef).
Stdlib only; no dependency on legacy Python gobbo km helpers.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Tuple

from gobbo.core.constants import CENTER_METERS, ROOT_METERS
from gobbo.core.gobbo_exact import GOBBO_OFFSET_PM, axis_index_pm, ecef_float_to_pm

EPS = 1e-9
INF = float("inf")


class VoxelTraverseError(ValueError):
    pass


def ecef_to_gobbo(x: float, y: float, z: float) -> Tuple[float, float, float]:
    gx = CENTER_METERS + x
    gy = CENTER_METERS + y
    gz = CENTER_METERS + z
    if gx < 0 or gy < 0 or gz < 0 or gx >= ROOT_METERS or gy >= ROOT_METERS or gz >= ROOT_METERS:
        raise VoxelTraverseError("Point outside the root Gobbo Voxel")
    return gx, gy, gz


def path_oct_to_path_int(path_oct: str) -> int:
    """Canonical pathOct (octal digits 0-7) -> pathInt. Mirrors TS ``pathOctToPathInt``.

    Non-octal characters are an identity error and raise (never silently
    coerced to a different voxel).
    """
    if not path_oct:
        return 0
    n = 0
    for c in path_oct:
        if c < "0" or c > "7":
            raise VoxelTraverseError(f"pathOct contains a non-octal character: {c!r}")
        n = n * 8 + (ord(c) - 48)
    return n


def path_int_to_path_oct(path_int: int, depth: int) -> str:
    """pathInt -> pathOct, exactly ``depth`` digits (left-padded with zeros).

    Mirrors TS ``pathIntToPathOct``: the voxel identity is (pathInt, depth),
    so a pathInt that needs more than ``depth`` octal digits is NOT a voxel at
    that depth and raises instead of being silently truncated. ``depth <= 0``
    returns the bare digits ("0" for the root / pathInt 0).
    """
    if path_int < 0:
        raise VoxelTraverseError("pathInt must be non-negative")
    digits: List[int] = []
    n = path_int
    while n > 0:
        digits.append(n % 8)
        n //= 8
    digits.reverse()
    s = "".join(str(d) for d in digits)
    if depth <= 0:
        return s if s else "0"
    if len(s) > depth:
        raise VoxelTraverseError(
            f"pathInt {path_int} needs {len(s)} octal digits but depth is {depth}"
        )
    if len(s) < depth:
        s = "0" * (depth - len(s)) + s
    return s


def path_int_from_grid_cell(ix: int, iy: int, iz: int, depth: int) -> int:
    path_int = 0
    n = 1 << depth
    x, y, z = ix, iy, iz
    for _ in range(depth):
        half = n >> 1
        label = 0
        if x >= half:
            label += 4
            x -= half
        if y >= half:
            label += 2
            y -= half
        if z >= half:
            label += 1
            z -= half
        n = half
        path_int = path_int * 8 + label
    return path_int


def _grid_indices_from_ecef_exact(x: float, y: float, z: float, depth: int) -> Tuple[int, int, int]:
    """Start-cell seed via the EXACT encoder (identity epoch v2).

    The segment's first voxel must be the same voxel ``gobbo_from_ecef`` names
    for the start point, so the seed index is the canonical formula
    floor(g_pm * 2^depth / 10^21) on the exactly-canonicalized pm value — not
    a float ``floor(g/h + EPS)`` (which can shift a point sitting within
    EPS*h below a cut into the next cell). Only the DDA stepping stays float.
    Mirrors the TS SDK ``gobbo-voxel-traverse.ts``.
    """
    return (
        axis_index_pm(ecef_float_to_pm(x) + GOBBO_OFFSET_PM, depth),
        axis_index_pm(ecef_float_to_pm(y) + GOBBO_OFFSET_PM, depth),
        axis_index_pm(ecef_float_to_pm(z) + GOBBO_OFFSET_PM, depth),
    )


@dataclass(frozen=True)
class TraversalStep:
    path_oct: str
    path_int: int
    depth: int
    t0: float
    t1: float


def _step(ix: int, iy: int, iz: int, depth: int, t0: float, t1: float) -> TraversalStep:
    pi = path_int_from_grid_cell(ix, iy, iz, depth)
    po = path_int_to_path_oct(pi, depth)
    return TraversalStep(
        path_oct=po,
        path_int=pi,
        depth=depth,
        t0=t0,
        t1=t1,
    )


def traverse_voxels_between_ecef(
    start: Tuple[float, float, float],
    end: Tuple[float, float, float],
    depth: int,
    *,
    max_voxels: Optional[int] = None,
) -> List[TraversalStep]:
    """
    Ordered leaf voxels along segment start->end in ECEF meters.
    P(t) = g0 + t * (g1 - g0), t in [0,1], in Gobbo meters.
    """
    if depth < 1 or depth > 60:
        raise VoxelTraverseError("depth must be 1–60")

    if max_voxels == 0:
        return []

    sx, sy, sz = start
    ex, ey, ez = end
    g0 = ecef_to_gobbo(sx, sy, sz)
    g1 = ecef_to_gobbo(ex, ey, ez)

    dx = g1[0] - g0[0]
    dy = g1[1] - g0[1]
    dz = g1[2] - g0[2]

    n = 1 << depth
    h = ROOT_METERS / n

    if abs(dx) < EPS and abs(dy) < EPS and abs(dz) < EPS:
        ix, iy, iz = _grid_indices_from_ecef_exact(sx, sy, sz, depth)
        return [_step(ix, iy, iz, depth, 0.0, 1.0)]

    ix, iy, iz = _grid_indices_from_ecef_exact(sx, sy, sz, depth)

    step_x = 1 if dx > EPS else (-1 if dx < -EPS else 0)
    step_y = 1 if dy > EPS else (-1 if dy < -EPS else 0)
    step_z = 1 if dz > EPS else (-1 if dz < -EPS else 0)

    t_delta_x = h / abs(dx) if abs(dx) > EPS else INF
    t_delta_y = h / abs(dy) if abs(dy) > EPS else INF
    t_delta_z = h / abs(dz) if abs(dz) > EPS else INF

    if step_x > 0:
        t_max_x = ((ix + 1) * h - g0[0]) / dx
    elif step_x < 0:
        t_max_x = (ix * h - g0[0]) / dx
    else:
        t_max_x = INF

    if step_y > 0:
        t_max_y = ((iy + 1) * h - g0[1]) / dy
    elif step_y < 0:
        t_max_y = (iy * h - g0[1]) / dy
    else:
        t_max_y = INF

    if step_z > 0:
        t_max_z = ((iz + 1) * h - g0[2]) / dz
    elif step_z < 0:
        t_max_z = (iz * h - g0[2]) / dz
    else:
        t_max_z = INF

    out: List[TraversalStep] = []
    t = 0.0
    t_stop = 1.0
    max_steps = n * 4 + 32

    for _ in range(max_steps):
        if ix < 0 or iy < 0 or iz < 0 or ix >= n or iy >= n or iz >= n:
            break

        t_next = min(t_max_x, t_max_y, t_max_z, t_stop)
        t1 = min(t_next, t_stop)
        if t1 > t + EPS:
            if max_voxels is not None and len(out) >= max_voxels:
                break
            out.append(_step(ix, iy, iz, depth, t, t1))
            if max_voxels is not None and len(out) >= max_voxels:
                break

        if t_next >= t_stop - EPS:
            break

        t = t_next

        def eq_t(a: float, b: float) -> bool:
            return abs(a - b) <= EPS * (1 + abs(b))

        if eq_t(t_max_x, t_next) and step_x != 0:
            ix += step_x
            t_max_x += t_delta_x
        if eq_t(t_max_y, t_next) and step_y != 0:
            iy += step_y
            t_max_y += t_delta_y
        if eq_t(t_max_z, t_next) and step_z != 0:
            iz += step_z
            t_max_z += t_delta_z

    return out
