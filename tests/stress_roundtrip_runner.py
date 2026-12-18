# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

import json
import logging
import math
import os
import random
import time
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

# Guarded so test_stress_roundtrip_runner can import this module (and then
# skip via HAS_DEPS) in environments without geospatial dependencies.
try:
    from pyproj import Transformer
except ImportError:
    Transformer = None

from gobbo.core.gobbo import (
    HAS_DEPS,
    gobbo_from_ecef,
    gobbo_from_lla,
    gobbo_from_mgrs,
    gobbo_from_utm,
    gobbo_ned_basis,
    gobbo_to_ecef,
    gobbo_to_lla,
    gobbo_to_mgrs,
    gobbo_to_utm,
)


@dataclass(frozen=True)
class StressConfig:
    depth: int
    random_points: int
    seed: int
    ned_sample_every: int
    lat_step: int
    lon_step: int
    altitudes: Tuple[float, ...]


def _band_of_alt(alt_m: float) -> str:
    if alt_m < 0:
        return "subsurface"
    if alt_m <= 12000:
        return "surface_air"
    if 160000 <= alt_m <= 2000000:
        return "leo"
    return "upper_atmosphere"


def _dot(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _norm(v: Tuple[float, float, float]) -> float:
    return math.sqrt(_dot(v, v))


def _cross(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> Tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _build_points(cfg: StressConfig) -> List[Tuple[float, float, float, str]]:
    altitudes = list(cfg.altitudes)
    latitudes = list(range(-90, 91, cfg.lat_step))
    longitudes = list(range(-180, 181, cfg.lon_step))

    points = []
    for lat in latitudes:
        for lon in longitudes:
            for alt in altitudes:
                points.append((float(lat), float(lon), float(alt), "grid"))

    random.seed(cfg.seed)
    for _ in range(cfg.random_points):
        lat = random.uniform(-90, 90)
        lon = random.uniform(-180, 180)
        alt = random.choice(altitudes) + random.uniform(-250, 250)
        points.append((lat, lon, alt, "random"))
    return points


def _default_config(mode: str) -> StressConfig:
    if mode == "full":
        return StressConfig(
            depth=14,
            random_points=10000,
            seed=42,
            ned_sample_every=97,
            lat_step=5,
            lon_step=5,
            altitudes=(
                -11000, -5000, -1000, -100, 0, 10, 100, 1000, 8848,
                20000, 100000, 160000, 400000, 550000, 1200000, 2000000,
            ),
        )
    # quick mode for regular CI
    return StressConfig(
        depth=14,
        random_points=1000,
        seed=42,
        ned_sample_every=41,
        lat_step=15,
        lon_step=15,
        altitudes=(-11000, -100, 0, 1000, 8848, 20000, 400000, 1200000),
    )


def run_stress(mode: str = "quick", output_path: Optional[str] = None) -> Dict:
    logging.getLogger().setLevel(logging.ERROR)
    cfg = _default_config(mode)
    points = _build_points(cfg)
    transformer = Transformer.from_crs("EPSG:4326", "EPSG:4978", always_xy=True)

    stats = defaultdict(int)
    band_stats = defaultdict(lambda: defaultdict(int))
    failures = []
    max_quantization_ratio = 0.0
    max_quantization_case = None
    start = time.time()

    for i, (lat, lon, alt, source) in enumerate(points, start=1):
        band = _band_of_alt(alt)
        stats["total_points"] += 1
        band_stats[band]["total"] += 1

        try:
            base_path, base_depth = gobbo_from_lla(lat, lon, alt, depth=cfg.depth)
            stats["lla_to_gobbo_ok"] += 1
            band_stats[band]["lla_to_gobbo_ok"] += 1

            # LLA identity roundtrip
            lla_lat, lla_lon, lla_alt = gobbo_to_lla(base_path, base_depth)
            rt_path, rt_depth = gobbo_from_lla(lla_lat, lla_lon, lla_alt, depth=cfg.depth)
            if (rt_path, rt_depth) != (base_path, base_depth):
                raise AssertionError("LLA roundtrip voxel identity mismatch")
            stats["roundtrip_lla_identity_ok"] += 1
            band_stats[band]["roundtrip_lla_identity_ok"] += 1

            # ECEF center roundtrip
            center, _, _ = gobbo_to_ecef(base_path, base_depth)
            ecef_path, ecef_depth = gobbo_from_ecef(center[0], center[1], center[2], depth=cfg.depth)
            if (ecef_path, ecef_depth) != (base_path, base_depth):
                raise AssertionError("ECEF center roundtrip voxel identity mismatch")
            stats["roundtrip_ecef_identity_ok"] += 1
            band_stats[band]["roundtrip_ecef_identity_ok"] += 1

            # Quantization bound check from source point to voxel center
            x_m, y_m, z_m = transformer.transform(lon, lat, alt)
            x_km, y_km, z_km = x_m / 1000.0, y_m / 1000.0, z_m / 1000.0
            dist = math.sqrt((x_km - center[0]) ** 2 + (y_km - center[1]) ** 2 + (z_km - center[2]) ** 2)
            edge_km = 1000000.0 / (2 ** cfg.depth)
            half_diag_km = math.sqrt(3.0) * edge_km / 2.0
            ratio = dist / half_diag_km if half_diag_km > 0 else 0.0
            if ratio > max_quantization_ratio:
                max_quantization_ratio = ratio
                max_quantization_case = {
                    "lat": lat,
                    "lon": lon,
                    "alt_m": alt,
                    "distance_km": dist,
                    "half_diagonal_km": half_diag_km,
                    "ratio": ratio,
                }
            if dist > half_diag_km + 1e-9:
                raise AssertionError("Point-to-center exceeds half-diagonal quantization bound")
            stats["quantization_bound_ok"] += 1
            band_stats[band]["quantization_bound_ok"] += 1

            # UTM / MGRS coverage where conventionally valid
            if -80.0 <= lat <= 84.0:
                zone, easting, northing, hemisphere, utm_alt = gobbo_to_utm(base_path, base_depth)
                utm_path, utm_depth = gobbo_from_utm(zone, easting, northing, hemisphere, utm_alt, depth=cfg.depth)
                if (utm_path, utm_depth) != (base_path, base_depth):
                    raise AssertionError("UTM roundtrip voxel identity mismatch")
                stats["roundtrip_utm_identity_ok"] += 1
                band_stats[band]["roundtrip_utm_identity_ok"] += 1

                mgrs_value = gobbo_to_mgrs(base_path, base_depth, precision=5)
                mgrs_path, mgrs_depth = gobbo_from_mgrs(mgrs_value, alt=lla_alt, depth=cfg.depth)
                if (mgrs_path, mgrs_depth) != (base_path, base_depth):
                    raise AssertionError("MGRS roundtrip voxel identity mismatch")
                stats["roundtrip_mgrs_identity_ok"] += 1
                band_stats[band]["roundtrip_mgrs_identity_ok"] += 1
            else:
                stats["utm_mgrs_skipped_lat_outside_domain"] += 1
                band_stats[band]["utm_mgrs_skipped_lat_outside_domain"] += 1

            # NED invariant spot checks
            if i % cfg.ned_sample_every == 0:
                north, east, down = gobbo_ned_basis(base_path, base_depth)
                eps = 1e-9
                if abs(_norm(north) - 1.0) > eps or abs(_norm(east) - 1.0) > eps or abs(_norm(down) - 1.0) > eps:
                    raise AssertionError("NED unit-length invariant failed")
                if abs(_dot(north, east)) > eps or abs(_dot(north, down)) > eps or abs(_dot(east, down)) > eps:
                    raise AssertionError("NED orthogonality invariant failed")
                nxe = _cross(north, east)
                if abs(nxe[0] - down[0]) > 1e-8 or abs(nxe[1] - down[1]) > 1e-8 or abs(nxe[2] - down[2]) > 1e-8:
                    raise AssertionError("NED right-handed invariant failed")
                stats["ned_invariant_samples_ok"] += 1
                band_stats[band]["ned_invariant_samples_ok"] += 1

        except Exception as exc:
            stats["failures"] += 1
            band_stats[band]["failures"] += 1
            if len(failures) < 100:
                failures.append(
                    {
                        "lat": lat,
                        "lon": lon,
                        "alt_m": alt,
                        "band": band,
                        "source": source,
                        "error": str(exc),
                    }
                )

    elapsed_seconds = time.time() - start
    summary = {
        "mode": mode,
        "has_deps": HAS_DEPS,
        "config": {
            "depth": cfg.depth,
            "random_points": cfg.random_points,
            "seed": cfg.seed,
            "ned_sample_every": cfg.ned_sample_every,
        },
        "elapsed_seconds": elapsed_seconds,
        "stats": dict(stats),
        "band_breakdown": {band: dict(values) for band, values in band_stats.items()},
        "max_quantization_ratio": max_quantization_ratio,
        "max_quantization_case": max_quantization_case,
        "failure_samples": failures,
    }
    if output_path:
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2, sort_keys=True)
    return summary


def _format_summary(summary: Dict) -> str:
    stats = summary["stats"]
    lines = [
        "STRESS_TEST_SUMMARY",
        f"mode={summary['mode']}",
        f"has_deps={summary['has_deps']}",
        f"elapsed_seconds={summary['elapsed_seconds']:.2f}",
        f"total_points={stats.get('total_points', 0)}",
        f"failures={stats.get('failures', 0)}",
        f"lla_to_gobbo_ok={stats.get('lla_to_gobbo_ok', 0)}",
        f"roundtrip_lla_identity_ok={stats.get('roundtrip_lla_identity_ok', 0)}",
        f"roundtrip_ecef_identity_ok={stats.get('roundtrip_ecef_identity_ok', 0)}",
        f"roundtrip_utm_identity_ok={stats.get('roundtrip_utm_identity_ok', 0)}",
        f"roundtrip_mgrs_identity_ok={stats.get('roundtrip_mgrs_identity_ok', 0)}",
        f"utm_mgrs_skipped_lat_outside_domain={stats.get('utm_mgrs_skipped_lat_outside_domain', 0)}",
        f"quantization_bound_ok={stats.get('quantization_bound_ok', 0)}",
        f"ned_invariant_samples_ok={stats.get('ned_invariant_samples_ok', 0)}",
        f"max_quantization_ratio={summary['max_quantization_ratio']:.6f}",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    mode = os.getenv("GOBBO_STRESS_MODE", "quick").strip().lower() or "quick"
    output_path = os.getenv("GOBBO_STRESS_OUTPUT")
    result = run_stress(mode=mode, output_path=output_path)
    print(_format_summary(result))
