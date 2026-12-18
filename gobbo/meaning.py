# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""The vectors of a STAMP.

- The **STAMP vector** (``stamp_vector``, ``spec/STAMP_VECTOR.md``) is the one
  standard vector of a STAMP: 512 numbers worked out from all the data of the
  STAMP, with no model. The same STAMP data gives the same vector in every
  language and on every machine. ``compare_stamp_vectors`` reads two of them.
- The **geometric vector** between two STAMPs runs from the centre of one
  Gobbo Voxel to the centre of the other: distance, Gobbo Azimuth, Gobbo Tilt.
- A **learned meaning vector** is an embedding of the STAMP sentence by a
  model you choose. It is optional and depends on that model: two systems get
  the same one only when they use the same model. This module does not ship
  or call a model. You pass ``embed``, any function that turns a list of
  strings into a list of vectors.
"""

from __future__ import annotations

import math
from typing import Any, Callable, Dict, List, Optional, Sequence

from gobbo.core.create_stamp import GobboStampRecord
from gobbo.core.gobbo import gobbo_center_ecef_m
from gobbo.core.pairwise_stamp import gobbo_azimuth_tilt_distance_m
from gobbo.core.stamp_vector import compare_stamp_vectors, stamp_vector

Embed = Callable[[List[str]], Sequence[Sequence[float]]]

__all__ = [
    "stamp_vector",
    "compare_stamp_vectors",
    "meaning_text",
    "meaning_vectors",
    "cosine_similarity",
    "geometric_vector",
    "stamp_vectors",
]


def meaning_text(stamp: GobboStampRecord) -> str:
    """The text to embed for a STAMP: its sentence."""
    return stamp.sentence


def meaning_vectors(stamps: Sequence[GobboStampRecord], embed: Embed) -> List[List[float]]:
    """Meaning vectors for ``stamps``, one per STAMP, from one ``embed`` call."""
    texts = [meaning_text(s) for s in stamps]
    if not texts:
        return []
    vectors = [list(map(float, v)) for v in embed(texts)]
    if len(vectors) != len(texts):
        raise ValueError(f"embed returned {len(vectors)} vectors for {len(texts)} sentences")
    return vectors


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    """Cosine of the angle between two vectors (0.0 when either is all zeros)."""
    if len(a) != len(b):
        raise ValueError("vectors must have the same length")
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def geometric_vector(a: GobboStampRecord, b: GobboStampRecord) -> Dict[str, float]:
    """From the centre of ``a``'s Gobbo Voxel to the centre of ``b``'s."""
    ax, ay, az = gobbo_center_ecef_m(int(a.path_int), a.depth)
    bx, by, bz = gobbo_center_ecef_m(int(b.path_int), b.depth)
    azimuth, tilt, distance = gobbo_azimuth_tilt_distance_m(bx - ax, by - ay, bz - az)
    return {
        "distance_m": distance,
        "gobbo_azimuth_deg": azimuth,
        "gobbo_tilt_deg": tilt,
        "delta_t_s": (b.temporal_ms - a.temporal_ms) / 1000.0,
    }


def stamp_vectors(
    a: GobboStampRecord, b: GobboStampRecord, embed: Optional[Embed] = None
) -> Dict[str, Any]:
    """The vectors of a pair: geometry and the two STAMP vectors always, a
    learned meaning vector when ``embed`` is given."""
    va_std, vb_std = stamp_vector(a), stamp_vector(b)
    out: Dict[str, Any] = {
        "geometric": geometric_vector(a, b),
        "stamp_vector": {"a": va_std, "b": vb_std, "compare": compare_stamp_vectors(va_std, vb_std)},
    }
    if embed is not None:
        va, vb = meaning_vectors([a, b], embed)
        out["meaning"] = {"similarity": cosine_similarity(va, vb), "a": va, "b": vb}
    return out
