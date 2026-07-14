# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.
# Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

"""Gobbo Datum identity epoch v2 — exact fixed-point transform core (Python port).

NORMATIVE SPEC: docs/spec/GOBBO_DATUM_V2_EXACT_TRANSFORM.md (monorepo).
Reference implementation: packages/gobbo-datum-ts-sdk/src/gobbo-exact.ts.

This module is a clean port of the frozen v2 algorithms: the rounding rule,
float64 canonicalization, deterministic sin/cos/sqrt, the LLA→ECEF operation
order, the picometer quantum, the pm voxel encode/decode, and the
sphere-in-cube containment law. Every function here MUST reproduce the
TypeScript reference bit-for-bit (see tests/test_golden_vectors.py); changing
anything is an identity-epoch break.

Python notes (spec §12.1):
- ``int`` is arbitrary precision natively — no BigInt shim needed.
- ``//`` is floor division for any sign, so ``roundDiv(n, d) =
  (2n + d) // (2d)`` holds for negative ``n`` exactly as in the spec
  (e.g. ``round_div(-3, 2) == -1``, ``round_div(-1, 2) == 0``).
- Float64 canonicalization extracts the exact IEEE-754 bits via ``struct``
  (never ``repr``/string formatting).

Stdlib only. No mpmath, no numpy — determinism by construction.
"""

from __future__ import annotations

import math
import re
import struct
from typing import Dict, Tuple

# ---------------------------------------------------------------------------
# Frozen scale and rounding rule (spec §3)
# ---------------------------------------------------------------------------

#: Fixed-point scale: 1.0 (SI unit) = 10^30 fixed-point units. FROZEN.
FX = 10 ** 30

#: pm quantum: FX units per picometer (10^30 / 10^12). FROZEN.
FX_PER_PICOMETER = 10 ** 18


def floor_div(n: int, d: int) -> int:
    """Floor division, d > 0. Python ``//`` already floors for negative n."""
    if d <= 0:
        raise ValueError("floor_div: divisor must be > 0")
    return n // d


def round_div(n: int, d: int) -> int:
    """THE one frozen rounding rule (spec §3.2): round-half-up with floor
    semantics. round_div(n, d) = floor((2n + d) / (2d)), d > 0. Ties (exact .5)
    always round toward +infinity, for negative n too:
    round_div(-3, 2) == -1;  round_div(3, 2) == 2;  round_div(-1, 2) == 0."""
    if d <= 0:
        raise ValueError("round_div: divisor must be > 0")
    return (2 * n + d) // (2 * d)


def ceil_div(n: int, d: int) -> int:
    """Ceiling division, d > 0. Used only for pm cell bounds and margin radii."""
    if d <= 0:
        raise ValueError("ceil_div: divisor must be > 0")
    return (n + d - 1) // d


def mul_fx(a: int, b: int) -> int:
    """Fixed-point multiply: (a·b) rescaled to FX with the frozen rounding rule."""
    return round_div(a * b, FX)


# ---------------------------------------------------------------------------
# Frozen constants (decimal strings are the normative source, spec §4)
# ---------------------------------------------------------------------------

#: π to 40 significant digits. FROZEN decimal string (normative).
PI_STRING = "3.141592653589793238462643383279502884197"
#: WGS-84 semi-major axis A in meters — exact integer. FROZEN.
WGS84_A_STRING = "6378137"
#: WGS-84 semi-minor axis B in meters — exact to 6 decimals. FROZEN.
WGS84_B_STRING = "6356752.314245"

_DECIMAL_RE = re.compile(r"^([+-]?)(\d+)(?:\.(\d+))?$")


def parse_decimal_to_fx(s: str) -> int:
    """Parse a plain decimal string ("-123.456", "42") to FX fixed point.
    Digits are exact; more than 30 fractional digits are rounded once with
    round_div. No exponent notation (identity inputs are plain decimal)."""
    m = _DECIMAL_RE.match(s.strip())
    if not m:
        raise ValueError(f'parse_decimal_to_fx: invalid decimal string "{s}"')
    sign = -1 if m.group(1) == "-" else 1
    int_part = int(m.group(2))
    frac_digits = m.group(3) or ""
    f = len(frac_digits)
    unscaled = int_part * 10 ** f + (int(frac_digits) if frac_digits else 0)
    if f <= 30:
        magnitude = unscaled * 10 ** (30 - f)  # exact
    else:
        magnitude = round_div(unscaled, 10 ** (f - 30))  # one frozen rounding
    return sign * magnitude


#: π at FX scale. Frozen check value: 3141592653589793238462643383280.
PI_FX = parse_decimal_to_fx(PI_STRING)
#: π/2 at FX scale = round_div(PI_FX, 2). Frozen check: 1570796326794896619231321691640.
HALF_PI_FX = round_div(PI_FX, 2)
#: A at FX scale (exact).
WGS84_A_FX = parse_decimal_to_fx(WGS84_A_STRING)
#: B at FX scale (exact).
WGS84_B_FX = parse_decimal_to_fx(WGS84_B_STRING)
#: E2 at FX scale, frozen operation order (spec §4.1). Check value:
#: 6694379990197413546781985667 (E2 = 0.006694379990197413546781985667).
WGS84_E2_FX = FX - round_div(WGS84_B_FX * WGS84_B_FX, round_div(WGS84_A_FX * WGS84_A_FX, FX))
#: (1 − E2) at FX scale, derived once from the frozen E2.
ONE_MINUS_E2_FX = FX - WGS84_E2_FX

_DEG_180_FX = 180 * FX
_DEG_360_FX = 360 * FX
_DEG_90_FX = 90 * FX

# ---------------------------------------------------------------------------
# Float64 canonicalization (exact dyadic → fixed point, spec §5.1)
# ---------------------------------------------------------------------------


def float64_to_fx(v: float) -> int:
    """Convert a float64 to FX fixed point EXACTLY (spec §5.1).

    A finite float64 is the exact dyadic rational M·2^E; the raw IEEE-754 bits
    are extracted with ``struct`` and one frozen round_div is applied (only
    when E < 0). Same bits in → same int out, on every platform."""
    v = float(v)
    if not math.isfinite(v):
        raise ValueError(f"float64_to_fx: non-finite input {v!r}")
    if v == 0.0:  # covers -0.0 too
        return 0
    bits = struct.unpack(">Q", struct.pack(">d", v))[0]
    sign = -1 if (bits >> 63) else 1
    raw_exp = (bits >> 52) & 0x7FF
    frac = bits & ((1 << 52) - 1)
    if raw_exp == 0:
        mantissa = frac  # subnormal
        e = -1074
    else:
        mantissa = frac | (1 << 52)
        e = raw_exp - 1023 - 52
    if e >= 0:
        magnitude = mantissa * FX << e  # exact
    else:
        magnitude = round_div(mantissa * FX, 1 << (-e))  # one frozen rounding
    return sign * magnitude


def fx_to_pm(fx: int) -> int:
    """FX (meters) → integer picometers: pm = round_div(fx, 10^18). FROZEN (spec §7.1)."""
    return round_div(fx, FX_PER_PICOMETER)


def ecef_float_to_pm(v: float) -> int:
    """Exact float64 meters → integer picometers (single frozen rounding per step)."""
    return fx_to_pm(float64_to_fx(v))


# ---------------------------------------------------------------------------
# Deterministic integer square root (spec §6.1)
# ---------------------------------------------------------------------------


def isqrt(n: int) -> int:
    """Monotone integer square root: floor(sqrt(n)), n >= 0. Newton iteration
    with the frozen termination (spec §6.1). Output is identical to
    ``math.isqrt``; the explicit recurrence is kept for spec fidelity."""
    if n < 0:
        raise ValueError("isqrt: negative input")
    if n < 2:
        return n
    x = 1 << ((n.bit_length() + 1) // 2)  # power-of-two upper bound >= sqrt(n)
    while True:
        nxt = (x + n // x) >> 1
        if nxt >= x:
            return x
        x = nxt


def isqrt_fx(v: int) -> int:
    """Fixed-point square root: floor(sqrt(v·FX)) — FX-scale sqrt of an FX-scale value."""
    if v < 0:
        raise ValueError("isqrt_fx: negative input")
    return isqrt(v * FX)


# ---------------------------------------------------------------------------
# Deterministic sin/cos (frozen range reduction + Taylor recurrence, spec §6.2–6.5)
# ---------------------------------------------------------------------------


def _sin_taylor_fx(x: int) -> int:
    """Taylor sine on the reduced range. FROZEN recurrence and accumulation
    order (spec §6.3): sine accumulates the term, then tests for 0."""
    x2 = mul_fx(x, x)
    t = x
    total = x
    k = 1
    while t != 0:
        t = mul_fx(t, x2)
        t = round_div(t, (2 * k) * (2 * k + 1))
        t = -t
        total += t
        k += 1
    return total


def _cos_taylor_fx(x: int) -> int:
    """Taylor cosine on the reduced range. FROZEN recurrence and accumulation
    order (spec §6.4): cosine tests for 0 BEFORE accumulating (asymmetry is
    intentional and frozen)."""
    x2 = mul_fx(x, x)
    t = FX
    total = FX
    k = 1
    while True:
        t = mul_fx(t, x2)
        t = round_div(t, (2 * k - 1) * (2 * k))
        t = -t
        if t == 0:
            break
        total += t
        k += 1
    return total


def _reduce_angle(rad: int) -> Tuple[int, int]:
    """FROZEN range reduction (spec §6.2): k = round_div(rad, π/2), r = rad − k·(π/2),
    q = k mod 4 (floor mod, always 0..3)."""
    k = round_div(rad, HALF_PI_FX)
    r = rad - k * HALF_PI_FX
    q = k % 4  # Python % is floor-mod: already 0..3
    return r, q


def sin_fx(rad: int) -> int:
    """Deterministic fixed-point sine of an FX-scale angle in radians."""
    r, q = _reduce_angle(rad)
    if q == 0:
        return _sin_taylor_fx(r)
    if q == 1:
        return _cos_taylor_fx(r)
    if q == 2:
        return -_sin_taylor_fx(r)
    return -_cos_taylor_fx(r)


def cos_fx(rad: int) -> int:
    """Deterministic fixed-point cosine of an FX-scale angle in radians."""
    r, q = _reduce_angle(rad)
    if q == 0:
        return _cos_taylor_fx(r)
    if q == 1:
        return -_sin_taylor_fx(r)
    if q == 2:
        return -_cos_taylor_fx(r)
    return _sin_taylor_fx(r)


# ---------------------------------------------------------------------------
# LLA → ECEF (frozen operation order, spec §5.3–§7)
# ---------------------------------------------------------------------------


def clamp_lat_fx(lat_fx: int) -> int:
    """Clamp an FX-scale latitude (degrees) to [−90, 90]. FROZEN."""
    if lat_fx < -_DEG_90_FX:
        return -_DEG_90_FX
    if lat_fx > _DEG_90_FX:
        return _DEG_90_FX
    return lat_fx


def normalize_lon_fx(lon_fx: int) -> int:
    """Normalize an FX-scale longitude (degrees) to [−180, 180). FROZEN:
    lon' = floorMod(lon + 180, 360) − 180 (so −181 → 179; +180 → −180)."""
    n = (lon_fx + _DEG_180_FX) % _DEG_360_FX  # Python % is non-negative here
    return n - _DEG_180_FX


def deg_fx_to_rad_fx(deg_fx: int) -> int:
    """Degrees (FX) → radians (FX): round_div(deg·π_FX, 180·FX). FROZEN."""
    return round_div(deg_fx * PI_FX, _DEG_180_FX)


def lla_to_ecef_fx_trace(lat_fx: int, lon_fx: int, alt_fx: int) -> Dict[str, int]:
    """FROZEN OPERATION ORDER (spec §7), returning every intermediate.

    Keys use the golden-fixture names (``phiFx`` … ``zFx``) so ports can be
    verified step by step against ``lib/__tests__/fixtures/gobbo-golden-vectors.json``."""
    lat = clamp_lat_fx(lat_fx)
    lon = normalize_lon_fx(lon_fx)
    phi = deg_fx_to_rad_fx(lat)
    lam = deg_fx_to_rad_fx(lon)
    s = sin_fx(phi)
    c = cos_fx(phi)
    sin_lambda = sin_fx(lam)
    cos_lambda = cos_fx(lam)
    t = FX - mul_fx(WGS84_E2_FX, mul_fx(s, s))
    w = isqrt_fx(t)
    n = round_div(WGS84_A_FX * FX, w)
    n_plus_alt = n + alt_fx
    x_fx = mul_fx(mul_fx(n_plus_alt, c), cos_lambda)
    y_fx = mul_fx(mul_fx(n_plus_alt, c), sin_lambda)
    n_reduced = mul_fx(n, ONE_MINUS_E2_FX)
    z_fx = mul_fx(n_reduced + alt_fx, s)
    return {
        "phiFx": phi,
        "lambdaFx": lam,
        "sinPhiFx": s,
        "cosPhiFx": c,
        "sinLambdaFx": sin_lambda,
        "cosLambdaFx": cos_lambda,
        "wFx": w,
        "nFx": n,
        "nReducedFx": n_reduced,
        "xFx": x_fx,
        "yFx": y_fx,
        "zFx": z_fx,
    }


def lla_to_ecef_fx(lat_fx: int, lon_fx: int, alt_fx: int) -> Tuple[int, int, int]:
    """LLA → ECEF entirely in FX fixed point (frozen operation order, spec §7)."""
    t = lla_to_ecef_fx_trace(lat_fx, lon_fx, alt_fx)
    return t["xFx"], t["yFx"], t["zFx"]


def lla_to_ecef_pm(lat: float, lon: float, alt: float) -> Tuple[int, int, int]:
    """Canonical identity transform: float64 LLA → integer-picometer ECEF
    (exact canonicalization → frozen FX transform → one pm quantization per axis)."""
    x_fx, y_fx, z_fx = lla_to_ecef_fx(float64_to_fx(lat), float64_to_fx(lon), float64_to_fx(alt))
    return fx_to_pm(x_fx), fx_to_pm(y_fx), fx_to_pm(z_fx)


def lla_strings_to_ecef_pm(lat: str, lon: str, alt: str) -> Tuple[int, int, int]:
    """Decimal-string LLA → integer-picometer ECEF (exact digit parse, same transform)."""
    x_fx, y_fx, z_fx = lla_to_ecef_fx(
        parse_decimal_to_fx(lat), parse_decimal_to_fx(lon), parse_decimal_to_fx(alt)
    )
    return fx_to_pm(x_fx), fx_to_pm(y_fx), fx_to_pm(z_fx)


# ---------------------------------------------------------------------------
# Picometer voxel core (spec §8)
# ---------------------------------------------------------------------------

#: Root cube edge in picometers: 10^9 m = 10^21 pm. FROZEN.
ROOT_PICOMETERS = 10 ** 21
#: Gobbo offset (cube center) in picometers: 5·10^20 pm = 5·10^8 m. FROZEN.
GOBBO_OFFSET_PM = 5 * 10 ** 20
#: Maximum octree depth (frozen; unchanged from v1).
MAX_DEPTH_PM = 60


def ecef_pm_to_gobbo_pm(x_pm: int, y_pm: int, z_pm: int) -> Tuple[int, int, int]:
    """ECEF pm → Gobbo pm (pure +offset). Raises outside [0, 10^21) per axis."""
    gx = GOBBO_OFFSET_PM + x_pm
    gy = GOBBO_OFFSET_PM + y_pm
    gz = GOBBO_OFFSET_PM + z_pm
    if (
        gx < 0 or gy < 0 or gz < 0
        or gx >= ROOT_PICOMETERS or gy >= ROOT_PICOMETERS or gz >= ROOT_PICOMETERS
    ):
        raise ValueError("Point outside Gobbo cube")
    return gx, gy, gz


def axis_index_pm(g_pm: int, depth: int) -> int:
    """THE encode formula (spec §8.1, one formula at every depth 0–60):
    index = floor(g_pm·2^depth / 10^21), clamped to [0, 2^depth)."""
    total = 1 << depth
    ix = (g_pm * total) // ROOT_PICOMETERS
    if ix < 0:
        return 0
    if ix >= total:
        return total - 1
    return ix


def min_pm(index: int, depth: int) -> int:
    """pm-exact cell lower bound (spec §8.2): ceil(index·10^21 / 2^depth) —
    definitionally consistent with the encoder (half-open cells)."""
    return ceil_div(index * ROOT_PICOMETERS, 1 << depth)


def max_pm_exclusive(index: int, depth: int) -> int:
    """Exclusive pm upper bound of cell i at depth d: min_pm(i+1, d)."""
    return min_pm(index + 1, depth)


# ---------------------------------------------------------------------------
# Sphere-in-cube = the encoder's own formula (spec §9)
# ---------------------------------------------------------------------------

#: Sphere-in-cube margin: 1.15·r as the exact integer form ceil_div(23·r, 20). FROZEN.
CONTAINMENT_MARGIN_NUM = 23
CONTAINMENT_MARGIN_DEN = 20


def margin_radius_pm(precision_meters: float) -> int:
    """Margin radius in integer picometers from a float64 precision in meters
    (spec §9.1). Pre-clamp stays in float64: non-finite → 5 m; minimum 0.001 m."""
    try:
        p = float(precision_meters)
    except (TypeError, ValueError):
        p = 5.0
    safe = max(p, 0.001) if math.isfinite(p) else 5.0
    p_fx = float64_to_fx(safe)
    return ceil_div(CONTAINMENT_MARGIN_NUM * p_fx, CONTAINMENT_MARGIN_DEN * FX_PER_PICOMETER)


def deepest_candidate_depth(r_pm: int) -> int:
    """Deepest candidate depth (spec §9.2): largest d in [0, 60] with
    2^d·(2·r_pm) ≤ 10^21, by integer doubling. −1 when even the root is too small."""
    if r_pm <= 0:
        return MAX_DEPTH_PM
    d = -1
    cell_needs = 2 * r_pm
    while d < MAX_DEPTH_PM and cell_needs <= ROOT_PICOMETERS:
        d += 1
        cell_needs <<= 1
    return d


def choose_depth_for_precision_pm(
    gx_pm: int, gy_pm: int, gz_pm: int, precision_meters: float
) -> int:
    """Sphere-in-cube depth selection (spec §9.3, normative): deepest d such
    that on every axis floor((p−r)·2^d/10^21) == floor((p+r)·2^d/10^21).
    Because the containment test IS the encode formula, containment can never
    disagree with encoding (theorem, spec §9.4). Returns 0 as root fallback."""
    r_pm = margin_radius_pm(precision_meters)
    for depth in range(deepest_candidate_depth(r_pm), -1, -1):
        total = 1 << depth
        if (
            ((gx_pm - r_pm) * total) // ROOT_PICOMETERS == ((gx_pm + r_pm) * total) // ROOT_PICOMETERS
            and ((gy_pm - r_pm) * total) // ROOT_PICOMETERS == ((gy_pm + r_pm) * total) // ROOT_PICOMETERS
            and ((gz_pm - r_pm) * total) // ROOT_PICOMETERS == ((gz_pm + r_pm) * total) // ROOT_PICOMETERS
        ):
            return depth
    return 0
