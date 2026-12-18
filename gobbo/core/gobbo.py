# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

import math
import logging
import json
import struct
import os
import re
import warnings

from gobbo.core.constants import (
    CENTER_KM,
    CENTER_METERS,
    CONTAINMENT_MARGIN_FACTOR,
    MAX_HIGH_DEPTH,
    ROOT_KM,
    ROOT_METERS,
    WGS84_A,
    WGS84_B,
)
from gobbo.core.gobbo_exact import (
    GOBBO_OFFSET_PM,
    axis_index_pm,
    choose_depth_for_precision_pm,
    ecef_float_to_pm,
    ecef_pm_to_gobbo_pm,
    lla_to_ecef_pm,
    max_pm_exclusive,
    min_pm,
)
from gobbo.core.voxel_traverse import (
    path_int_from_grid_cell,
    path_int_to_path_oct as _pad_path_int_to_path_oct,
    path_oct_to_path_int,
)

# Library code must not configure the root logger; consumers control handlers.
logger = logging.getLogger("gobbo")

try:
    from pyproj import Transformer, Proj
    from mgrs import MGRS
    import laspy
    import rasterio
    from shapely.geometry import Polygon, Point
    HAS_DEPS = True
except ImportError:
    HAS_DEPS = False
    logger.info(
        "gobbo core is fully functional (exact voxel identity, STAMP, GHN). "
        "Optional geospatial extras (UTM/MGRS conversion, LAS/GeoTIFF parsers) "
        "are not installed; add them with: pip install \"gobbo[geospatial]\""
    )

class GobboError(Exception):
    pass

# No mpmath anywhere in this module: every geometric output (GHN basis,
# radial, decode, LLA) is pure float64 so results are platform-independent
# and bit-identical to the TS reference regardless of installed extras.

WGS84_E2 = 1.0 - (WGS84_B ** 2) / (WGS84_A ** 2)  # first eccentricity squared


def lla_to_ecef_display_m(lat, lon, alt_m=0.0):
    """WGS-84 LLA -> ECEF in METERS, float64 — DISPLAY/VISUALIZATION ONLY.

    Identity epoch v2: NOT in the voxel identity path (platform libm sin/cos
    differ by ULPs across systems). Voxel identity goes through the exact
    fixed-point transform in ``gobbo_exact`` (lla_to_ecef_pm), which this
    float version agrees with to within a few nanometers. Matches the TS
    reference ``llaToEcef`` operation-for-operation, including its input
    canonicalization: latitude clamped to [-90, 90], longitude wrapped to
    [-180, 180).
    """
    lat = max(-90.0, min(90.0, float(lat)))
    lon = ((float(lon) + 180.0) % 360.0) - 180.0
    lat_rad = math.radians(lat)
    lon_rad = math.radians(lon)
    sin_lat = math.sin(lat_rad)
    cos_lat = math.cos(lat_rad)
    n = WGS84_A / math.sqrt(1.0 - WGS84_E2 * sin_lat * sin_lat)
    x = (n + alt_m) * cos_lat * math.cos(lon_rad)
    y = (n + alt_m) * cos_lat * math.sin(lon_rad)
    z = (n * (1.0 - WGS84_E2) + alt_m) * sin_lat
    return x, y, z


def _lla_to_ecef_km(lat, lon, alt_m=0.0):
    """Display-path WGS-84 LLA -> ECEF in km (see lla_to_ecef_display_m)."""
    x, y, z = lla_to_ecef_display_m(lat, lon, alt_m)
    return x / 1000.0, y / 1000.0, z / 1000.0


# ---------------------------------------------------------------------------
# Exact grid-index octree encode/decode (gobbo:v1, identity epoch v2)
#
# Identity epoch v2 (spec/GOBBO_DATUM_V2_EXACT_TRANSFORM.md): the voxel
# identity path is EXACT integer arithmetic end to end. LLA inputs run through
# the frozen fixed-point WGS-84 transform in ``gobbo_exact`` (no libm in the
# identity path); float64 ECEF inputs are canonicalized exactly (dyadic → pm).
# The per-axis grid index is ONE formula at every depth 0–60:
#     ix = floor(g_pm * 2^depth / 10^21)   (clamped to [0, 2^depth))
# and the octant labels are read from the index bits. This is bit-identical to
# the TypeScript reference SDK (`ts/src/gobbo-exact.ts`)
# and the Kotlin port at every depth through 60.
#
# Changed in 2.0.0 (identity epoch v2): the v1 pipeline rounded to integer
# MILLIMETERS and used platform trig (pyproj/libm) — parity was emergent
# (mm rounding absorbed libm ULP drift) and real resolution capped near
# depth 40. v2 quantizes to integer PICOMETERS after an exact fixed-point
# transform, so parity holds by construction at full depth 60.
# ---------------------------------------------------------------------------

ROOT_MILLIMETERS = 10 ** 12  # 10^9 m root Gobbo Voxel in integer millimeters (legacy v1 unit)
MIN_PRECISION_METERS = 0.001


def _gobbo_pm_from_ecef_meters(x_m, y_m, z_m):
    """Float64 ECEF meters -> Gobbo integer picometers (exact canonicalization).

    Raises GobboError outside [0, 10^21) pm per axis (half-open bound, A.19).
    """
    try:
        return ecef_pm_to_gobbo_pm(
            ecef_float_to_pm(x_m), ecef_float_to_pm(y_m), ecef_float_to_pm(z_m)
        )
    except ValueError as exc:
        raise GobboError(
            "Coordinates out of Gobbo root bounds (must satisfy 0 <= g < root)."
        ) from exc


def _resolve_depth(depth: int, error_threshold) -> int:
    """Effective depth: requested depth, optionally capped by the legacy error_threshold (km) rule.

    .. deprecated:: 2.0.2
        ``error_threshold`` is a legacy heuristic (half cell size vs 2x the
        threshold, no containment test) and is NOT the canonical depth law.
        The canonical rule is Sphere-in-Voxel: use
        :func:`gobbo_depth_for_precision` / :func:`gobbo_depth_for_precision_lla`
        (deepest depth whose single cell fully contains the uncertainty
        sphere, r = 1.15 x accuracy). Behaviour is preserved for callers that
        still pass it.

    Preserves the historical break condition (stop descending once the child
    cell half-size in km drops below 2x the threshold).
    """
    if depth < 0 or depth > MAX_HIGH_DEPTH:
        raise GobboError(
            f"Depth must be between 0 and {MAX_HIGH_DEPTH} (frozen under gobbo:v1)."
        )
    if not error_threshold:
        return depth
    warnings.warn(
        "error_threshold is deprecated and is not the canonical depth rule; "
        "use gobbo_depth_for_precision / gobbo_depth_for_precision_lla "
        "(Sphere-in-Voxel).",
        DeprecationWarning,
        stacklevel=3,
    )
    effective = 0
    size = float(ROOT_KM)
    while effective < depth:
        if size / 2 < error_threshold * 2:
            break
        size /= 2
        effective += 1
    return effective


def _encode_path_int_from_gobbo_pm(gx_pm: int, gy_pm: int, gz_pm: int, depth: int) -> int:
    """Gobbo integer picometers -> exact pathInt at depth (identity epoch v2)."""
    if depth <= 0:
        return 0
    return path_int_from_grid_cell(
        axis_index_pm(gx_pm, depth),
        axis_index_pm(gy_pm, depth),
        axis_index_pm(gz_pm, depth),
        depth,
    )


def _encode_path_int_from_ecef_meters(x_m, y_m, z_m, depth: int) -> int:
    """Float64 ECEF meters -> exact pathInt at depth (pm canonicalization, v2)."""
    gx_pm, gy_pm, gz_pm = _gobbo_pm_from_ecef_meters(x_m, y_m, z_m)
    return _encode_path_int_from_gobbo_pm(gx_pm, gy_pm, gz_pm, depth)


def gobbo_from_ecef_pm(x_pm: int, y_pm: int, z_pm: int, depth: int = 10, error_threshold=None):
    """Exact ECEF integer picometers -> (path_int, depth). Identity epoch v2.

    The canonical identity input: no float involved at all. Raises GobboError
    outside the root Gobbo Voxel.
    """
    current_depth = _resolve_depth(depth, error_threshold)
    try:
        gx_pm, gy_pm, gz_pm = ecef_pm_to_gobbo_pm(x_pm, y_pm, z_pm)
    except ValueError as exc:
        raise GobboError(
            "Coordinates out of Gobbo root bounds (must satisfy 0 <= g < root)."
        ) from exc
    return _encode_path_int_from_gobbo_pm(gx_pm, gy_pm, gz_pm, current_depth), current_depth


def _grid_cell_from_path_int(path_int: int, depth: int):
    """Inverse of path_int_from_grid_cell: per-axis indices in [0, 2^depth)."""
    labels = []
    temp = path_int
    for _ in range(depth):
        labels.append(temp % 8)
        temp //= 8
    labels.reverse()
    ix = iy = iz = 0
    for label in labels:
        ix = ix * 2 + (1 if label & 4 else 0)
        iy = iy * 2 + (1 if label & 2 else 0)
        iz = iz * 2 + (1 if label & 1 else 0)
    return ix, iy, iz


def _grid_index_to_gobbo_meters(index: int, depth: int) -> float:
    """Exact index -> meters: index * (ROOT / 2^depth), split high/low so each
    float conversion is exact even at depth 60 (indices can exceed 2^53).
    Matches TS `gridIndexToGobboMeters` bit-for-bit."""
    cell = ROOT_METERS / float(2 ** depth)  # exact in float64 (power-of-two divide)
    low = index & 0xFFF
    high = index >> 12
    return float(high) * (cell * 4096.0) + float(low) * cell


def path_int_to_path_oct(path_int: int, depth: int = None) -> str:
    """Convert path_int to pathOct string (TS ``pathIntToPathOct`` semantics).

    With ``depth`` given, the result is exactly ``depth`` octal digits
    (left-padded with zeros; a pathInt that needs more digits than ``depth``
    is an identity error and raises). Without ``depth`` the bare octal digits
    are returned ("0" for pathInt 0). Single implementation lives in
    ``gobbo.core.voxel_traverse``; this is the public alias.
    """
    if depth is None:
        return _pad_path_int_to_path_oct(path_int, 0)
    return _pad_path_int_to_path_oct(path_int, depth)


def gobbo_path_oct(x, y, z, depth=10, error_threshold=None):
    """Like gobbo_path but returns pathOct string (0-7 digits, no slashes). Canonical nested octree representation."""
    path_oct, current_depth = _build_path_oct(x, y, z, depth, error_threshold)
    return path_oct, current_depth


def _build_path_oct(x, y, z, depth, error_threshold=None):
    """Build pathOct from ECEF XYZ (km). Returns (path_oct_str, current_depth).

    Changed in 1.0.1: exact grid-index encode (see module note above); the
    upper root bound is now EXCLUSIVE (half-open, Law A.19).
    """
    path_int, current_depth = gobbo_path(x, y, z, depth, error_threshold)
    if current_depth <= 0:
        return "", current_depth
    return _pad_path_int_to_path_oct(path_int, current_depth), current_depth


def gobbo_from_lla_path_oct(lat, lon, alt=0, depth=10, error_threshold=None):
    """Convert LLA to pathOct. Returns (path_oct_str, current_depth)."""
    path_int, current_depth = gobbo_from_lla(lat, lon, alt, depth, error_threshold)
    if current_depth <= 0:
        return "", current_depth
    return _pad_path_int_to_path_oct(path_int, current_depth), current_depth


def gobbo_path(x, y, z, depth=10, error_threshold=None):
    """Generate Gobbo path from ECEF XYZ (km). Supports fixed depth or auto-depth via error_threshold.

    Changed in 1.0.1 (universality fix — bit-identical to the TS reference SDK):
    - Exact grid-index octree encode (integer millimeters, single floor per
      axis) instead of float-km repeated halving.
    - EXCLUSIVE upper bound at the root edge and at every cell edge
      (half-open [min, max) per axis, Law A.19). Points that previously sat
      exactly on an upper edge now encode into the next cell.
    - Depth 0 (root voxel) is accepted; previously the minimum was 1.
    """
    current_depth = _resolve_depth(depth, error_threshold)
    path_int = _encode_path_int_from_ecef_meters(x * 1000.0, y * 1000.0, z * 1000.0, current_depth)
    logger.info("Generated path at depth {}.".format(current_depth))
    return path_int, current_depth


def gobbo_from_ecef(x, y, z, depth=10, error_threshold=None):
    return gobbo_path(x, y, z, depth, error_threshold)


def gobbo_from_lla(lat, lon, alt=0, depth=10, error_threshold=None):
    """Convert LLA to Gobbo path — identity epoch v2 exact pipeline.

    Changed in 2.0.0: voxel identity NEVER uses pyproj or platform libm.
    Float64 LLA is canonicalized exactly and transformed with the frozen
    fixed-point WGS-84 formulas (gobbo_exact.lla_to_ecef_pm), so the same
    float64 inputs produce the same voxel on every platform, by construction.
    pyproj remains in use for the non-identity conversions (UTM/MGRS inputs).
    """
    x_pm, y_pm, z_pm = lla_to_ecef_pm(float(lat), float(lon), float(alt))
    current_depth = _resolve_depth(depth, error_threshold)
    try:
        gx_pm, gy_pm, gz_pm = ecef_pm_to_gobbo_pm(x_pm, y_pm, z_pm)
    except ValueError as exc:
        raise GobboError(
            "Coordinates out of Gobbo root bounds (must satisfy 0 <= g < root)."
        ) from exc
    path_int = _encode_path_int_from_gobbo_pm(gx_pm, gy_pm, gz_pm, current_depth)
    logger.info("Generated path at depth {}.".format(current_depth))
    return path_int, current_depth


def gobbo_depth_for_precision(x, y, z, precision_meters):
    """Sphere-in-Voxel depth selection (Law A.12): deepest depth whose voxel fully
    contains the uncertainty sphere of radius ``precision_meters`` (with the
    1.15 containment margin) around ECEF point (x, y, z) in KILOMETERS.

    Identity epoch v2: the containment test IS the encode formula in integer
    picometers (gobbo_exact.choose_depth_for_precision_pm) — depth d contains
    the sphere iff floor((p−r)·2^d/10^21) == floor((p+r)·2^d/10^21) on every
    axis, so the selected voxel can never disagree with the encoded voxel
    (theorem, spec §9.4). Matches TS ``computeGobboHigh`` bit-for-bit.
    """
    gx_pm, gy_pm, gz_pm = _gobbo_pm_from_ecef_meters(x * 1000.0, y * 1000.0, z * 1000.0)
    return choose_depth_for_precision_pm(gx_pm, gy_pm, gz_pm, precision_meters)


def gobbo_depth_for_precision_lla(lat, lon, alt, precision_meters):
    """Sphere-in-Voxel depth from LLA — full exact pipeline (matches TS computeGobboHigh)."""
    x_pm, y_pm, z_pm = lla_to_ecef_pm(float(lat), float(lon), float(alt))
    try:
        gx_pm, gy_pm, gz_pm = ecef_pm_to_gobbo_pm(x_pm, y_pm, z_pm)
    except ValueError as exc:
        raise GobboError(
            "Coordinates out of Gobbo root bounds (must satisfy 0 <= g < root)."
        ) from exc
    return choose_depth_for_precision_pm(gx_pm, gy_pm, gz_pm, precision_meters)


def gobbo_from_utm(zone, easting, northing, hemisphere='N', alt=0, depth=10, error_threshold=None):
    """Convert UTM to Gobbo path. Uses pyproj for precision."""
    if HAS_DEPS:
        utm_crs = Proj(proj='utm', zone=zone, ellps='WGS84', south=(hemisphere == 'S'))
        lla_crs = Proj(proj='latlong', datum='WGS84')
        transformer = Transformer.from_proj(utm_crs, lla_crs)
        lon, lat = transformer.transform(easting, northing)
        return gobbo_from_lla(lat, lon, alt, depth, error_threshold)
    else:
        # No pure-Python fallback: an approximate inverse UTM projection would
        # silently place the point in the wrong voxel (km-scale error), which
        # violates Gobbo determinism (a point is IN or NOT IN). Fail loudly.
        raise GobboError(
            "gobbo_from_utm requires pyproj for an exact UTM inverse projection. "
            "Install dependencies from requirements.txt, or convert to lat/lon "
            "yourself and call gobbo_from_lla (exact WGS-84, no extra deps)."
        )


def gobbo_from_mgrs(mgrs_str, alt=0, depth=10, error_threshold=None):
    """Convert MGRS string to Gobbo path. Uses mgrs lib for precision."""
    if HAS_DEPS:
        m = MGRS()
        lat, lon = m.toLatLon(mgrs_str)
        return gobbo_from_lla(lat, lon, alt, depth, error_threshold)
    else:
        # Fallback simplified
        mgrs_str = mgrs_str.replace(' ', '')
        match = re.match(r'^(\d{1,2})([C-HJ-NP-X])([A-HJ-NP-Z][A-V])(\d{2,10})$', mgrs_str.upper())
        if not match:
            raise GobboError("Invalid MGRS format. Example: '10SFJ51000418000'")
        zone_str, band, square, numeric_part = match.groups()
        zone = int(zone_str)
        hemisphere = 'N' if band >= 'N' else 'S'
        east_letter, north_letter = square
        alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZ'
        east_index = alphabet.index(east_letter)
        east_offset = (east_index % 8 + 1) * 100000
        north_alphabet = 'ABCDEFGHJKLMNPQRSTUV'
        north_index = north_alphabet.index(north_letter)
        if zone % 2 == 0:
            north_index = (north_index + 5) % 20
        north_offset = north_index * 100000
        num_len = len(numeric_part)
        if num_len % 2 != 0:
            raise GobboError("Numeric part must have even length.")
        half = num_len // 2
        easting = east_offset + int(numeric_part[:half]) * (10 ** (5 - half))
        northing = north_offset + int(numeric_part[half:]) * (10 ** (5 - half))
        return gobbo_from_utm(zone, easting, northing, hemisphere, alt, depth, error_threshold)


def gobbo_to_utm(path_int, depth):
    """Convert Gobbo voxel center to UTM tuple: (zone, easting_m, northing_m, hemisphere, alt_m)."""
    lat, lon, alt = gobbo_to_lla(path_int, depth)
    if not HAS_DEPS:
        raise GobboError("gobbo_to_utm requires geospatial dependencies for precise conversion.")
    zone = int((lon + 180) / 6) + 1
    zone = max(1, min(60, zone))
    hemisphere = 'N' if lat >= 0 else 'S'
    utm_crs = Proj(proj='utm', zone=zone, ellps='WGS84', south=(hemisphere == 'S'))
    lla_crs = Proj(proj='latlong', datum='WGS84')
    transformer = Transformer.from_proj(lla_crs, utm_crs)
    easting, northing = transformer.transform(lon, lat)
    return zone, easting, northing, hemisphere, alt


def gobbo_to_mgrs(path_int, depth, precision=5):
    """Convert Gobbo voxel center to MGRS string using requested precision digits (0-5)."""
    if precision < 0 or precision > 5:
        raise GobboError("MGRS precision must be in range 0..5.")
    lat, lon, _ = gobbo_to_lla(path_int, depth)
    if not HAS_DEPS:
        raise GobboError("gobbo_to_mgrs requires geospatial dependencies for precise conversion.")
    mgrs_value = MGRS().toMGRS(lat, lon, MGRSPrecision=precision)
    if isinstance(mgrs_value, bytes):
        return mgrs_value.decode("utf-8")
    return mgrs_value


def gobbo_from_las(las_file, depth=10, error_threshold=None):
    if HAS_DEPS:
        las = laspy.read(las_file)
        xyz = las.xyz / 1000  # m to km
        set_voxels = set()
        for point in xyz:
            try:
                path, d = gobbo_path(point[0], point[1], point[2], depth, error_threshold)
                set_voxels.add((path, d))
            except GobboError:
                pass
        voxels = [{"path_int": p, "depth": d} for p, d in set_voxels]
        logger.info("Parsed {} unique voxels from {} points.".format(len(voxels), len(las.points)))
        return voxels
    else:
        # Fallback
        with open(las_file, 'rb') as f:
            header = f.read(227)
            if struct.unpack('<4s', header[:4])[0] != b'LASF':
                raise GobboError("Not a valid LAS file.")
            offset_to_points = struct.unpack('<I', header[96:100])[0]
            point_format = struct.unpack('<B', header[104:105])[0]
            num_points = struct.unpack('<I', header[107:111])[0]
            scale_x, scale_y, scale_z = struct.unpack('<3d', header[131:155])
            offset_x, offset_y, offset_z = struct.unpack('<3d', header[155:179])
            point_record_length = struct.unpack('<H', header[105:107])[0]

            f.seek(offset_to_points)
            set_voxels = set()
            for i in range(num_points):
                point_data = f.read(point_record_length)
                if len(point_data) != point_record_length:
                    logger.warning("Unexpected end of file at point {}".format(i))
                    break
                try:
                    if point_format < 6:
                        X, Y, Z = struct.unpack('<3i', point_data[0:12])
                    else:
                        X, Y, Z = struct.unpack('<3q', point_data[0:24])
                    real_x = X * scale_x + offset_x
                    real_y = Y * scale_y + offset_y
                    real_z = Z * scale_z + offset_z
                    path, d = gobbo_path(real_x / 1000, real_y / 1000, real_z / 1000, depth, error_threshold)
                    set_voxels.add((path, d))
                except GobboError:
                    pass
                except struct.error:
                    logger.warning("Struct unpack error at point {}".format(i))
                    continue
        voxels = [{"path_int": p, "depth": d} for p, d in set_voxels]
        logger.info("Parsed {} unique voxels from {} points.".format(len(voxels), num_points))
        return voxels


def gobbo_from_geojson(geojson_file, depth=10, error_threshold=None, solid=False):
    with open(geojson_file, 'r') as f:
        data = json.load(f)

    set_voxels = set()
    for feature in data.get('features', []):
        geom = feature.get('geometry', {})
        geom_type = geom.get('type', '')
        coords = geom.get('coordinates', [])

        if geom_type == 'Point':
            lon, lat = coords[:2]
            alt = coords[2] if len(coords) > 2 else 0
            try:
                path, d = gobbo_from_lla(lat, lon, alt, depth, error_threshold)
                set_voxels.add((path, d))
            except GobboError:
                pass

        elif geom_type in ('LineString', 'MultiPoint'):
            pts = coords if geom_type == 'LineString' else coords
            for pt in pts:
                lon, lat = pt[:2]
                alt = pt[2] if len(pt) > 2 else 0
                try:
                    path, d = gobbo_from_lla(lat, lon, alt, depth, error_threshold)
                    set_voxels.add((path, d))
                except GobboError:
                    pass

        elif geom_type in ('Polygon', 'MultiLineString'):
            if geom_type == 'MultiLineString':
                pts = [pt for line in coords for pt in line]
            else:
                pts = [pt for ring in coords for pt in ring]
            for pt in pts:
                lon, lat = pt[:2]
                alt = pt[2] if len(pt) > 2 else 0
                try:
                    path, d = gobbo_from_lla(lat, lon, alt, depth, error_threshold)
                    set_voxels.add((path, d))
                except GobboError:
                    pass

            if solid and geom_type == 'Polygon' and HAS_DEPS:
                poly = Polygon(coords[0])  # Exterior ring
                minx, miny, maxx, maxy = poly.bounds
                res = ROOT_KM / (2 ** depth)  # km res
                for gx in range(int(minx / res), int(maxx / res) + 1):
                    for gy in range(int(miny / res), int(maxy / res) + 1):
                        point = Point(gx * res, gy * res)
                        if poly.contains(point):
                            try:
                                path, d = gobbo_from_lla(gy * res, gx * res, alt, depth, error_threshold)
                                set_voxels.add((path, d))
                            except GobboError:
                                pass
            elif solid:
                logger.warning("Solid fill requires shapely; using boundary only.")

    voxels = [{"path_int": p, "depth": d} for p, d in set_voxels]
    logger.info("Parsed {} unique voxels from GeoJSON.".format(len(voxels)))
    return voxels


def gobbo_from_srtm(file_path, depth=10, error_threshold=None):
    ext = os.path.splitext(file_path)[1].lower()
    if ext == '.tif' and HAS_DEPS:
        with rasterio.open(file_path) as src:
            band = src.read(1)
            height, width = band.shape
            voxels = []
            for row in range(height):
                for col in range(width):
                    elev = band[row, col]
                    if elev == src.nodata:
                        continue
                    lon, lat = src.xy(row, col)  # rasterio: xy(row, col) → (x, y) = (lon, lat) in WGS84
                    path, d = gobbo_from_lla(lat, lon, elev, depth, error_threshold)
                    voxels.append({"path_int": path, "depth": d})
            logger.info("Parsed {} voxels from SRTM TIFF.".format(len(voxels)))
            return voxels
    else:
        # Fallback for .hgt
        base_name = os.path.basename(file_path).upper().replace('.HGT', '')
        if len(base_name) != 7 or base_name[0] not in 'NS' or base_name[3] not in 'EW':
            raise GobboError("Invalid SRTM .hgt filename format (e.g., N37W122.hgt)")
        lat_sign = 1 if base_name[0] == 'N' else -1
        lon_sign = 1 if base_name[3] == 'E' else -1
        base_lat = lat_sign * int(base_name[1:3])
        base_lon = lon_sign * int(base_name[4:7])

        with open(file_path, 'rb') as f:
            data = f.read()

        bytes_per_value = 2
        possible_sizes = [1201, 3601]
        grid_size = next((s for s in possible_sizes if len(data) == s * s * bytes_per_value), None)
        if not grid_size:
            raise GobboError("Invalid .hgt file size; expected SRTM1 or SRTM3 format.")

        voxels = []
        for row in range(grid_size):
            for col in range(grid_size):
                offset = (row * grid_size + col) * bytes_per_value
                elev = struct.unpack('>h', data[offset:offset + bytes_per_value])[0]
                if elev == -32768:
                    continue
                lat = base_lat + (grid_size - 1 - row) / (grid_size - 1.0)
                lon = base_lon + col / (grid_size - 1.0)
                path, d = gobbo_from_lla(lat, lon, elev, depth, error_threshold)
                voxels.append({"path_int": path, "depth": d})
        logger.info("Parsed {} voxels from SRTM .hgt file.".format(len(voxels)))
        return voxels


def gobbo_min_max_pm(path_int, depth):
    """pm-exact voxel bounds (identity epoch v2, spec §8.2).

    Returns ((min_gx_pm, min_gy_pm, min_gz_pm), (max_gx_pm, max_gy_pm, max_gz_pm))
    in GOBBO integer picometers, half-open per axis. Cell boundaries are defined
    BY the encoder: pm value p is in cell i at depth d iff floor(p·2^d/10^21) = i,
    so min = ceil(i·10^21/2^d) (integer ceiling, not floor).

    Root is ``depth <= 0`` ONLY. pathInt 0 at depth d > 0 is the valid
    all-zeros cell "00…0" (identity = (pathInt, depth)), not the root.
    """
    if depth <= 0:
        root = 10 ** 21
        return (0, 0, 0), (root, root, root)
    ix, iy, iz = _grid_cell_from_path_int(path_int, depth)
    mins = tuple(min_pm(i, depth) for i in (ix, iy, iz))
    maxs = tuple(max_pm_exclusive(i, depth) for i in (ix, iy, iz))
    return mins, maxs


def gobbo_center_ecef_pm(path_int, depth):
    """Centre doctrine (normative — v3 spec, "Centre doctrine" section): a
    Gobbo Voxel's CENTRE is the seam point inside the parent where all eight
    children meet — an exact integer lattice point, never a float
    (min+max)/2. It is computed as the lowest lattice point of child octant 7
    (child_path = path·8 + 7, child_depth = depth + 1), the one child whose
    every axis starts at the seam. Returns (x_pm, y_pm, z_pm) in ECEF integer
    picometers. The centre is the ONLY reference point for a Gobbo Voxel: its
    own dims 7–9, LLA, and every voxel-to-voxel vector.
    Root (``depth <= 0`` only) is the ECEF origin; pathInt 0 at depth d > 0
    is the ordinary all-zeros cell and decodes like any other cell.
    """
    if depth <= 0:
        return 0, 0, 0
    child_path_int = path_int * 8 + 7
    child_depth = depth + 1
    ix, iy, iz = _grid_cell_from_path_int(child_path_int, child_depth)
    return (
        min_pm(ix, child_depth) - GOBBO_OFFSET_PM,
        min_pm(iy, child_depth) - GOBBO_OFFSET_PM,
        min_pm(iz, child_depth) - GOBBO_OFFSET_PM,
    )


def _pm_to_meters(pm: int) -> float:
    """Exact-pm -> float64 meters (display), split whole/fraction so each float
    conversion stays exact even when |pm| exceeds the 2^53 mantissa. Matches
    the TS reference ``pmToMeters`` bit-for-bit (int() truncates toward zero,
    like BigInt division)."""
    whole = pm // 10 ** 12 if pm >= 0 else -((-pm) // 10 ** 12)  # truncate toward zero
    frac = pm - whole * 10 ** 12  # same sign as pm, |frac| < 10^12
    return float(whole) + float(frac) / 1e12


def gobbo_to_ecef_meters(path_int, depth):
    """Inverse: path to ECEF (center, min_bounds, max_bounds) in METERS.

    Bounds: exact decode — per-axis grid indices from the octant bits, then
    min bound = index * (root / 2^depth) as float64. Matches the TS reference SDK
    ``decodeGobboCode`` bit-for-bit.

    Center (centre doctrine): the exact seam point where all eight children
    meet (``gobbo_center_ecef_pm``) converted to meters — never a
    float (min+max)/2 average. The values are mathematically identical to the
    real-number midpoint (bounds are dyadic); the integer path is normative.

    Root is ``depth <= 0`` only (pathInt 0 at depth > 0 is cell "00…0").
    """
    if depth <= 0:
        min_m = (-CENTER_METERS, -CENTER_METERS, -CENTER_METERS)
        max_m = (CENTER_METERS, CENTER_METERS, CENTER_METERS)
        return (0.0, 0.0, 0.0), min_m, max_m
    ix, iy, iz = _grid_cell_from_path_int(path_int, depth)
    min_m = tuple(_grid_index_to_gobbo_meters(i, depth) - CENTER_METERS for i in (ix, iy, iz))
    max_m = tuple(_grid_index_to_gobbo_meters(i + 1, depth) - CENTER_METERS for i in (ix, iy, iz))
    center = tuple(_pm_to_meters(pm) for pm in gobbo_center_ecef_pm(path_int, depth))
    return center, min_m, max_m


def gobbo_to_ecef(path_int, depth):
    """Inverse: Path to ECEF center and bounds (km). See gobbo_to_ecef_meters."""
    center_m, min_m, max_m = gobbo_to_ecef_meters(path_int, depth)
    return (
        tuple(v / 1000.0 for v in center_m),
        tuple(v / 1000.0 for v in min_m),
        tuple(v / 1000.0 for v in max_m),
    )

def gobbo_radial_vector_from_ecef(x_m, y_m, z_m):
    """G-Line (down) unit vector at an ECEF point: the pure ECEF radial toward
    Earth centre, -P/|P|. NOT the gravity/plumb vector, NOT the ellipsoidal
    normal (formal geometry doc, section 2.1). Pure float64 — matches the TS
    reference ``gobboRadialVectorFromEcef`` bit-for-bit, including the origin
    convention: |P| < 1e-10 returns (0, 0, -1).
    """
    mag = math.sqrt(x_m * x_m + y_m * y_m + z_m * z_m)
    if mag < 1e-10:
        return (0.0, 0.0, -1.0)
    return (-x_m / mag, -y_m / mag, -z_m / mag)


def gobbo_radial_vector(path_int, depth):
    """G-Line (down) unit vector at the voxel CENTRE (dims 7–9 are evaluated at
    the centre = the seam point where all eight children meet). See ``gobbo_radial_vector_from_ecef``.
    Returns: tuple (dx, dy, dz) normalized to unit length; origin -> (0, 0, -1).
    """
    center, _, _ = gobbo_to_ecef_meters(path_int, depth)
    return gobbo_radial_vector_from_ecef(*center)


def gobbo_ghn_basis_from_ecef(x_m, y_m, z_m):
    """GHN local NED (North, East, Down) unit vectors in the ECEF frame at an
    arbitrary ECEF point (meters). Pure float64; matches the TS reference
    ``gobboGhnBasisFromEcef`` bit-for-bit.

    - Down: G-Line — geocentric ECEF radial toward Earth centre (NOT the
      ellipsoid normal, NOT gravity).
    - North: N-Line — ECEF +Z projected onto the H-Plane, normalized (Grid
      North). Varies with position; it is not the constant (0, 0, 1).
    - East: down x north (right-hand rule); east_z is exactly 0 off the poles.
    - Pole fallback: when |projection of +Z| < 1e-10, project ECEF +Y instead
      and flip for the south pole.
    - Origin: |P| < 1e-10 returns north (0,0,1), east (0,1,0), down (0,0,-1).

    Returns: (north, east, down) as tuples of (x, y, z).
    """
    r_mag = math.sqrt(x_m * x_m + y_m * y_m + z_m * z_m)
    if r_mag < 1e-10:
        return ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0), (0.0, 0.0, -1.0))
    up = (x_m / r_mag, y_m / r_mag, z_m / r_mag)
    down = (-up[0], -up[1], -up[2])
    z_unit = (0.0, 0.0, 1.0)
    dot = z_unit[2] * up[2]
    proj = (dot * up[0], dot * up[1], dot * up[2])
    north = (z_unit[0] - proj[0], z_unit[1] - proj[1], z_unit[2] - proj[2])
    n_mag = math.sqrt(north[0] ** 2 + north[1] ** 2 + north[2] ** 2)
    if n_mag < 1e-10:
        y_unit = (0.0, 1.0, 0.0)
        dot_y = y_unit[1] * up[1]
        proj_y = (dot_y * up[0], dot_y * up[1], dot_y * up[2])
        north = (y_unit[0] - proj_y[0], y_unit[1] - proj_y[1], y_unit[2] - proj_y[2])
        n_mag = math.sqrt(north[0] ** 2 + north[1] ** 2 + north[2] ** 2)
        if up[2] < 0:
            north = (-north[0], -north[1], -north[2])
    north = (north[0] / n_mag, north[1] / n_mag, north[2] / n_mag)
    east = (
        down[1] * north[2] - down[2] * north[1],
        down[2] * north[0] - down[0] * north[2],
        down[0] * north[1] - down[1] * north[0],
    )
    e_mag = math.sqrt(east[0] ** 2 + east[1] ** 2 + east[2] ** 2)
    east = (east[0] / e_mag, east[1] / e_mag, east[2] / e_mag)
    return north, east, down


def gobbo_ned_basis(path_int, depth):
    """GHN local NED basis at the voxel CENTRE (the voxel's own dims 7–9).

    Pure float64 (the former mpmath branch is gone so the output is identical
    on every platform and matches the TS SDK). See ``gobbo_ghn_basis_from_ecef``
    for the formulas. A voxel-to-voxel segment's frame is this same basis
    (the segment origin is the origin voxel's centre).
    Returns: (north, east, down) as tuples of (x, y, z).
    """
    center, _, _ = gobbo_to_ecef_meters(path_int, depth)
    return gobbo_ghn_basis_from_ecef(*center)


def gobbo_ghn_basis(path_int, depth):
    """GHN local frame at voxel center (N-Line, east on H-Plane, down); same as gobbo_ned_basis."""
    return gobbo_ned_basis(path_int, depth)


def gobbo_horizon_plane(path_int, depth):
    """Compute horizon plane (H plane) at voxel center: normal (down) and point (center).
    Returns: (normal_x, normal_y, normal_z), (point_x, point_y, point_z)
    """
    center, _, _ = gobbo_to_ecef(path_int, depth)
    down = gobbo_radial_vector(path_int, depth)  # Normal to plane (down)
    return down, center

def gobbo_ecef_to_lla(x, y, z):
    """Convert ECEF (km) to LLA (deg, deg, m). DISPLAY path — not identity.

    Centre doctrine support: accurate to a few nanometers so that
    voxel-center → LLA → re-encode round-trips exactly at deep depths (half a
    cell at depth 55 is ~14 nm). Iterates to the full float64 fixed point and
    uses the pole-stable altitude form alt = p·cosφ + z·sinφ − a·√(1−e²sin²φ)
    (p/cosφ − N is catastrophically ill-conditioned near the polar axis).
    Pure float64 — matches the TS reference ``ecefToLla``; the previous mpmath
    branch is intentionally gone so display output is platform-independent.
    """
    x, y, z = x * 1000.0, y * 1000.0, z * 1000.0  # to m
    p = math.sqrt(x * x + y * y)
    lon = math.atan2(y, x)
    lat = math.atan2(z, p * (1 - WGS84_E2))
    alt = 0.0
    for _ in range(50):
        sin_lat = math.sin(lat)
        cos_lat = math.cos(lat)
        w = math.sqrt(1 - WGS84_E2 * sin_lat * sin_lat)
        n = WGS84_A / w
        alt = p * cos_lat + z * sin_lat - WGS84_A * w  # stable at every latitude
        new_lat = math.atan2(z, p * (1 - WGS84_E2 * n / (n + alt)))
        if new_lat == lat:
            break  # converged to the float64 fixed point
        lat = new_lat
    return math.degrees(lat), math.degrees(lon), alt if alt else 0.0

def gobbo_to_lla(path_int, depth):
    """Convert voxel to LLA (lat deg, lon deg, alt m)."""
    center, _, _ = gobbo_to_ecef(path_int, depth)
    return gobbo_ecef_to_lla(*center)

def gobbo_center_ecef_m(path_int, depth):
    """Gobbo Voxel centre in ECEF meters: the seam point where all eight
    children meet, decoded exactly from the pm lattice
    (``gobbo_center_ecef_pm``) and converted with the exact ``_pm_to_meters``
    split. This is the one reference point for every voxel-to-voxel vector
    (distance, 2TD, pairwise lines, NED decomposition).
    """
    return tuple(_pm_to_meters(p) for p in gobbo_center_ecef_pm(path_int, depth))


def _center_delta_ecef_m(ref_path, ref_depth, target_path, target_depth):
    """centre(target) - centre(ref) in ECEF meters, differenced in exact pm first."""
    ref_c = gobbo_center_ecef_pm(ref_path, ref_depth)
    tgt_c = gobbo_center_ecef_pm(target_path, target_depth)
    return tuple(_pm_to_meters(t - r) for r, t in zip(ref_c, tgt_c))


def gobbo_voxel_to_ned(ref_path, ref_depth, target_path, target_depth):
    """Target voxel in GHN local NED meters relative to the ref voxel — centre to centre.

    Voxel-to-voxel vectors run **centre → centre** (centre doctrine: the
    centre is the seam point inside the parent where all eight children
    meet). The displacement centre(target) − centre(ref) is decomposed in the
    GHN frame at the ref voxel's centre (``gobbo_ned_basis``): N-Line = ECEF
    +Z projected onto the H-Plane, Down = G-Line = geocentric ECEF radial
    toward Earth centre.

    Changed in 3.0.1: the centre is the only reference point; centre →
    centre, differenced in exact pm.
    Changed in 1.0.1: GHN (geocentric) frame instead of the geodetic tangent
    frame. Matches TS ``gobboGhnBasisFromEcef``.
    """
    d_x, d_y, d_z = _center_delta_ecef_m(ref_path, ref_depth, target_path, target_depth)
    north, east, down = gobbo_ghn_basis_from_ecef(*gobbo_center_ecef_m(ref_path, ref_depth))
    n = d_x * north[0] + d_y * north[1] + d_z * north[2]
    e = d_x * east[0] + d_y * east[1] + d_z * east[2]
    d = d_x * down[0] + d_y * down[1] + d_z * down[2]
    return float(n), float(e), float(d)

def gobbo_voxels_to_ned(ref_path, ref_depth, targets):
    """Batch convert list of (path, depth) to GHN local NED relative to ref (centre → centre, frame at ref centre)."""
    return [gobbo_voxel_to_ned(ref_path, ref_depth, p, d) for p, d in targets]

def gobbo_to_nmea_ggga(path_int, depth, utc_time='123456.00', hdop=1.0, fix_quality=1, num_sat=8, age=1.0, station_id=0):
    """Generate NMEA $GPGGA sentence from voxel LLA."""
    lat, lon, alt = gobbo_to_lla(path_int, depth)
    lat_abs = abs(lat)
    lon_abs = abs(lon)
    lat_deg = int(lat_abs)
    lat_min = (lat_abs - lat_deg) * 60
    lon_deg = int(lon_abs)
    lon_min = (lon_abs - lon_deg) * 60
    lat_str = "{:02d}{:010.7f}".format(lat_deg, lat_min)
    lon_str = "{:03d}{:010.7f}".format(lon_deg, lon_min)
    ns = 'N' if lat >= 0 else 'S'
    ew = 'E' if lon >= 0 else 'W'
    sentence = "$GPGGA,{},{},{},{},{},{},{},{},{:.1f},M,0.0,M,{},{:04d}".format(utc_time, lat_str, ns, lon_str, ew, fix_quality, num_sat, hdop, alt, age, station_id)
    checksum = 0
    for c in sentence[1:]:
        checksum ^= ord(c)
    return "{}*{:02X}".format(sentence, checksum)

def gobbo_overlap(path1, depth1, path2, depth2):
    """Overlap ratio (intersect vol / vol1) 0-1."""
    _, min1, max1 = gobbo_to_ecef(path1, depth1)
    _, min2, max2 = gobbo_to_ecef(path2, depth2)
    ix = max(0, min(max1[0], max2[0]) - max(min1[0], min2[0]))
    iy = max(0, min(max1[1], max2[1]) - max(min1[1], min2[1]))
    iz = max(0, min(max1[2], max2[2]) - max(min1[2], min2[2]))
    vol_inter = ix * iy * iz
    vol1 = (max1[0] - min1[0]) ** 3
    return vol_inter / vol1 if vol1 > 0 else 0


def gobbo_diff(vox1, vox2):
    """Volume change (km³) and ratio for lists of voxels."""
    vol1 = sum((ROOT_KM / 2 ** d) ** 3 for p, d in [(v['path_int'], v['depth']) for v in vox1])
    vol2 = sum((ROOT_KM / 2 ** d) ** 3 for p, d in [(v['path_int'], v['depth']) for v in vox2])
    change = abs(vol2 - vol1)
    ratio = change / vol1 if vol1 > 0 else 0
    return change, ratio


def gobbo_fuse(vox1, vox2, cutoff=0.7):
    """Fuse voxels if overlap > cutoff; simple merge."""
    fused = list(vox1)
    for v2 in vox2:
        overlap_max = max(gobbo_overlap(v2['path_int'], v2['depth'], v['path_int'], v['depth']) for v in fused)
        if overlap_max > cutoff:
            continue
        fused.append(v2)
    return fused


def gobbo_distance(path1, depth1, path2, depth2):
    """Euclidean km between the two Gobbo Voxel centres (centre → centre),
    differenced in exact pm.
    """
    d_x, d_y, d_z = _center_delta_ecef_m(path1, depth1, path2, depth2)
    return math.sqrt(d_x * d_x + d_y * d_y + d_z * d_z) / 1000.0

def gobbo_auto_scale(parent_path, parent_d, child_path, child_d, thresh=0.95, max_ascent=5):
    """
    Ascend child depth until overlap with parent >= thresh (handles drift/bleed).
    Returns scaled (path, d); raises if max_ascent exceeded.
    """
    current_d = child_d
    current_path = child_path
    ascent = 0
    while gobbo_overlap(parent_path, parent_d, current_path, current_d) < thresh and ascent < max_ascent:
        current_d -= 1
        current_path //= 8  # Truncate to parent label
        ascent += 1
    if ascent == max_ascent:
        raise GobboError("Drift exceeds ascent limit; precision lost (max_ascent reached)")
    return current_path, current_d