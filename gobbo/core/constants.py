# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""
Frozen ``gobbo:v1`` constants — single Python source (parity with ``lib/gobbo.ts`` / ``lib/datum-conformance.ts``).

Importing this module asserts SHA-256 of the pipe-delimited fingerprint matches ``DATUM_PARAMS_HASH``.
"""

from __future__ import annotations

import hashlib

# WGS-84 ellipsoid (meters)
WGS84_A = 6378137.0
WGS84_B = 6356752.314245

# Root Gobbo Voxel (meters) — frozen
ROOT_METERS = 1_000_000_000.0
CENTER_METERS = ROOT_METERS / 2.0

# Legacy ``gobbo.py`` octree fold uses ECEF expressed in **kilometers** after ``/ 1000``.
ROOT_KM = ROOT_METERS / 1000.0
CENTER_KM = CENTER_METERS / 1000.0

MILLIMETER_FACTOR = 1000
MAX_HIGH_DEPTH = 60
CONTAINMENT_MARGIN_FACTOR = 0.15

DATUM_ID = "gobbo:v1"

# Must match the TypeScript reference (``ts/src/stamp-canonical.ts``)
DATUM_PARAMS_HASH = "4314894cc5878ba496064f57444fc74b2dcb950a59c30939c00824ddb49a5e3e"


def _gobbo_v1_datum_params_fingerprint() -> str:
    return "|".join(
        [
            "6378137.0",
            "6356752.314245",
            f"{ROOT_METERS:.1f}",
            f"{CENTER_METERS:.1f}",
            str(MAX_HIGH_DEPTH),
            str(MILLIMETER_FACTOR),
            str(CONTAINMENT_MARGIN_FACTOR),
        ]
    )


_computed = hashlib.sha256(_gobbo_v1_datum_params_fingerprint().encode("utf-8")).hexdigest()
if _computed != DATUM_PARAMS_HASH:
    raise RuntimeError(
        f"gobbo:v1 frozen-constant drift: expected datum_params_hash {DATUM_PARAMS_HASH}, "
        f"computed {_computed}. Fingerprint was: {_gobbo_v1_datum_params_fingerprint()}"
    )


def assert_gobbo_v1_datum_params_conformant() -> None:
    """No-op at runtime; module import already validated. For explicit tests."""
    return None
