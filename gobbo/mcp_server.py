# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""Gobbo STAMP server for AI assistants (Model Context Protocol).

Lets any assistant that speaks MCP use the Gobbo 9D Voxel Datum and STAMP:
find the Gobbo Voxel for a place, write a STAMP as an exact record, score a
forecast against what happened, measure between two places, turn GeoJSON,
CSV or ADS-B into STAMPs, read public STAMPs recorded around a place, and
find the public STAMPs most like a fact from any dataset.

``make_stamp`` and ``locate`` follow the size line (``stampv:4``,
``spec/STAMP_LINE_4.md``): the Gobbo Voxel is the stated point at the size
the stated error calls for, and nothing is filled in that the data does not
state. ``score_forecast`` and ``convert_to_stamps`` write the earlier line
(``stampv:2``) and say so in their answer.

Every tool is read-only: nothing is stored or sent, except ``get_stamps``
and ``find_similar_stamps``, which read from the API named by
``GOBBO_API_URL`` (default: the Gobbo STAMP API run by Gobbo Datum Labs).

Use the hosted server (nothing to install): ``https://gobbo-stamp-mcp.vercel.app/mcp``

Or run it::

    pip install "gobbo[mcp]"
    gobbo-mcp                                  # stdio, for desktop assistants
    gobbo-mcp --http                           # streamable HTTP on 127.0.0.1:8000/mcp
    gobbo-mcp --http --host 0.0.0.0 --port 80  # for hosting

To host it behind an ASGI server, serve ``gobbo.mcp_server:create_http_app``.

Optional environment: ``GOBBO_API_URL``, ``GOBBO_API_KEY``, ``PORT``.
"""

from __future__ import annotations

import math
import os
import sys
import time
from dataclasses import asdict
from typing import Any, Dict, List, Optional, Union

from gobbo.contribute import voxel_edge_m
from gobbo.convert import (
    stamps_from_adsb,
    stamps_from_csv,
    stamps_from_geojson,
    stamps_from_gpx,
    stamps_from_kml,
    stamps_from_metar,
    time_to_ms,
)
from gobbo.core.create_stamp import GobboStampRecord, create_stamp
from gobbo.core.estamp import create_estamp, score_estamp
from gobbo.core.gobbo import (
    gobbo_center_ecef_m,
    gobbo_depth_for_precision_lla,
    gobbo_from_lla,
    gobbo_to_lla,
    path_int_to_path_oct,
)
from gobbo.core import line4
from gobbo.core.gobbo_exact import (
    axis_index_pm,
    ecef_pm_to_gobbo_pm,
    lla_to_ecef_pm,
    max_pm_exclusive,
    min_pm,
)
from gobbo.core.pairwise_stamp import gobbo_azimuth_tilt_distance_m
from gobbo.core.stamp_canonical import js_number_string
from gobbo.core.stamp_sentence import TENSE_FUTURE, TENSE_PRESENT, build_stamp_sentence
from gobbo.core.stamp_canonical import normalize_string_field_v2
from gobbo.core.stamp_vector import _tokens as _vector_tokens
from gobbo.core.stamp_vector import (
    STAMP_VECTOR_VERSION,
    StampVectorError,
    build_stamp_vector,
    compare_stamp_vectors,
)
from gobbo.core.voxel_traverse import path_int_from_grid_cell

DEFAULT_DEPTH = 30
MAX_ITEMS = 200

#: The line ``score_forecast`` and ``convert_to_stamps`` write; ``make_stamp`` writes ``stampv:4``.
EARLIER_LINE = "stampv:2"

#: ``get_stamps`` looks in Gobbo Voxels of these depths (18 is about 3.8 km, 26 about 15 m).
SEARCH_DEPTH_DEFAULT = 18
SEARCH_DEPTH_MIN = 18
SEARCH_DEPTH_MAX = 26

#: Most STAMPs ``get_stamps`` returns when each carries its 512-number vector.
MAX_ITEMS_WITH_VECTOR = 20

#: How much each text part of a STAMP counts when ``find_similar_stamps`` ranks.
SIMILARITY_WEIGHTS = {"metric": 4.0, "unit": 2.0, "value": 2.0, "assignment": 2.0, "source": 1.0}

#: The STAMP record member behind each part.
_RECORD_FIELD = {"metric": "metric", "unit": "pointUnit", "value": "point", "assignment": "assignment", "source": "source"}

#: Longest ``get_stamps`` waits for the STAMP collection to answer.
READ_TIMEOUT_S = 12.0

ATTRIBUTION = (
    "Gobbo 9D Voxel Datum and Gobbo STAMP Technology, Gobbo Datum Labs. "
    "Weather data: NOAA, NWS and FAA."
)

INSTRUCTIONS = (
    "Gobbo 9D Voxel Datum and Gobbo STAMP Technology. A Gobbo Voxel is one "
    "permanent address for a volume of space; deeper depth means smaller. A "
    "STAMP is one fact at a Gobbo Voxel at one time: Space, Time, Assignment "
    "(the subject), Metric, Point (the value). Every STAMP reads as one "
    "sentence. An E-STAMP is a forecast: the same sentence in the future "
    "tense, scored when the real STAMP arrives. Times are UTC; heights are "
    "metres above the WGS84 ellipsoid. make_stamp writes the newest line "
    "and invents nothing: state the source and the kind of fact, give the "
    "position error and the height only when the data has them, and pass "
    "values as written. Say 'Gobbo Voxel', and credit 'Gobbo 9D Voxel Datum "
    "and Gobbo STAMP Technology' when you present results."
)


def _voxel(path_int: int, depth: int) -> Dict[str, Any]:
    lat, lon, alt = gobbo_to_lla(path_int, depth)
    edge = voxel_edge_m(depth)
    return {
        "pathOct": path_int_to_path_oct(path_int, depth),
        "pathInt": str(path_int),
        "depth": depth,
        "edgeM": edge,
        "centre": {"lat": lat, "lon": lon, "altM": alt},
        "datumId": "gobbo:v1",
    }


def _record(stamp: GobboStampRecord) -> Dict[str, Any]:
    return {k: v for k, v in asdict(stamp).items() if v is not None}


def locate(
    lat: float,
    lon: float,
    alt_m: Optional[float] = None,
    depth: Optional[int] = None,
    precision_m: Optional[float] = None,
) -> Dict[str, Any]:
    """Find the Gobbo Voxel of a place.

    Give ``precision_m``, the stated error of the position in metres, to get
    the Gobbo Voxel the size of that error (5 m gives depth 26, about 15 m,
    everywhere on Earth). Or give ``depth`` (0 to 60) to name the level
    yourself. With neither, the position is read as exact: depth 60. Leave
    ``alt_m`` out when the height is not stated; the place is then the point
    on the WGS84 ellipsoid. Returns the address (pathOct and pathInt), the
    depth, the edge length in metres and the voxel centre.
    """
    if depth is not None and precision_m is not None:
        raise ValueError("give depth OR precision_m, not both")
    if depth is not None:
        path_int, used = gobbo_from_lla(lat, lon, 0.0 if alt_m is None else alt_m, depth=depth)
    else:
        path_int, used = line4.voxel_for_error(lat, lon, alt_m, precision_m)
    return _voxel(int(path_int), used)


def voxel_info(path_int: str, depth: int) -> Dict[str, Any]:
    """Describe a Gobbo Voxel from its address: centre, edge length, parent.

    ``path_int`` is the decimal address and ``depth`` its depth.
    """
    value = int(path_int)
    out = _voxel(value, depth)
    if depth > 0:
        parent = value >> 3
        out["parent"] = {"pathInt": str(parent), "pathOct": path_int_to_path_oct(parent, depth - 1), "depth": depth - 1}
    return out


_TIME_HELP = (
    "time must be UTC as written: 2026 (the whole year), 2026-12-19 (the whole day), "
    "2026-12-19T10:20:17.123Z; or a whole Unix count with time_unit s, ms, us, ns or fs"
)


def _stated(name: str, value: Any) -> tuple:
    """A stated number as ``(number, letters)``: one of the two, or neither when it was not stated."""
    if value is None:
        return None, None
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number or text")
    if isinstance(value, str):
        return None, value
    if isinstance(value, (int, float)):
        return float(value), None
    raise ValueError(f"{name} must be a number or text")


def make_stamp(
    lat: Union[float, str],
    lon: Union[float, str],
    time: str,
    assignment: str,
    metric: str,
    value: str,
    source: str,
    fact_kind: str,
    alt_m: Optional[Union[float, str]] = None,
    position_error_m: Optional[Union[float, str]] = None,
    error: Optional[float] = None,
    time_unit: Optional[str] = None,
    created_at_ms: Optional[int] = None,
    include_vector: bool = False,
) -> Dict[str, Any]:
    """Write one STAMP: a fact at a place and time, as an exact record.

    Nothing is invented. State only what the data states.

    ``lat`` and ``lon`` are degrees, both as numbers or both as text exactly
    as written (text keeps every digit). ``time`` is UTC as written: ``2026``
    is the whole year, ``2026-12-19`` the whole day,
    ``2026-12-19T10:20:17.123Z`` that millisecond; a Unix count needs
    ``time_unit`` (``s``, ``ms``, ``us``, ``ns`` or ``fs``). ``assignment``
    is the subject (for example ``callsign:GDL1``), ``metric`` what was
    measured with its unit in the name (``ground_speed_kt``), ``value`` the
    value as written (``007`` is not ``7``), ``source`` who produced it.
    ``fact_kind`` is ``raw_measurement``, ``derived_measurement``,
    ``estimate``, ``label`` or ``correction``.

    Give ``position_error_m`` only when the data states the error of the
    position: the Gobbo Voxel is then the size of that error (5 m gives
    depth 26, about 15 m). Without it the position is read as exact (depth
    60) and the record says "not stated". Give ``alt_m`` (metres above the
    WGS84 ellipsoid) only when the height is stated; without it the record
    is the point on the ellipsoid and carries no height. ``error`` is the
    stated error of the value, in the value's unit.

    Returns the record with its record ID (``stampId``), its fact ID
    (``factId``, the same for every producer of the same fact) and the
    written address of its Gobbo Voxel. ``created_at_ms`` is when the record
    was made (default: now), so the record ID differs between two calls and
    the fact ID does not. The STAMP is returned, not stored.
    ``include_vector`` adds the STAMP vector: 512 numbers that are the same
    for the same record on every system.
    """
    lat_n, lat_t = _stated("lat", lat)
    lon_n, lon_t = _stated("lon", lon)
    if (lat_n is None) != (lon_n is None):
        raise ValueError("give lat and lon both as numbers or both as text")
    alt_n, alt_t = _stated("alt_m", alt_m)
    if lat_t is not None and alt_n is not None:
        alt_n, alt_t = None, js_number_string(alt_n)
    elif lat_n is not None and alt_t is not None:
        alt_n, alt_t = line4.decimal_float64(alt_t), None
    err_n, err_t = _stated("position_error_m", position_error_m)
    if not isinstance(value, str):
        raise ValueError("value must be text, exactly as written")
    try:
        if time_unit is not None:
            if not isinstance(time, str) or not time.lstrip("-").isascii() or not time.lstrip("-").isdigit():
                raise ValueError("with time_unit, time must be a whole Unix count")
            cell = line4.time_cell_from_unix(int(time), time_unit).text
        else:
            cell = line4.time_cell(time).text
    except line4.Line4Error as exc:
        raise ValueError(f"{exc}. {_TIME_HELP}") from exc
    record = line4.make_record(
        time=cell, assignment=assignment, metric=metric, point=value, source=source,
        created_at_ms=_now_ms() if created_at_ms is None else created_at_ms, fact_kind=fact_kind,
        lat=lat_n, lon=lon_n, alt=alt_n, lat_text=lat_t, lon_text=lon_t, alt_text=alt_t,
        position_error=err_n, position_error_text=err_t, point_error=error,
    )
    out = record.to_dict()
    out["pathOct"] = path_int_to_path_oct(record.stamp.path_int, record.stamp.depth)
    out["edgeM"] = voxel_edge_m(record.stamp.depth)
    out["datumId"] = "gobbo:v1"
    if include_vector:
        out["vectorLine"] = line4.VECTOR_LINE_2
        out["vector"] = line4.vector(record.stamp)
    return out


def _number_or_text(value: Any) -> Any:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    return number if math.isfinite(number) else str(value)


def score_forecast(
    lat: float,
    lon: float,
    valid_time: str,
    issued_time: str,
    assignment: str,
    metric: str,
    forecast_value: float,
    observed_value: float,
    alt_m: float = 0.0,
    unit: Optional[str] = None,
    forecast_error: Optional[float] = None,
    observed_error: Optional[float] = None,
    forecast_source: str = "forecaster",
    observed_source: str = "observer",
    depth: Optional[int] = None,
) -> Dict[str, Any]:
    """Score a forecast (E-STAMP) against what was observed (STAMP).

    Both are for the same place, ``valid_time``, subject and metric. Returns
    the E-STAMP sentence (future tense), the STAMP sentence, the error
    (observed minus forecast), the lead time, and whether the forecast's
    stated ± held. The two are written in the earlier line (``stampv:2``);
    the answer names it in ``stampLine``.
    """
    valid_ms = time_to_ms(valid_time)
    issued_ms = time_to_ms(issued_time)
    common = dict(lat=lat, lon=lon, alt=alt_m, assignment=assignment, metric=metric, depth=depth, point_unit=unit)
    estamp = create_estamp(
        valid_at=valid_ms, issued_at=issued_ms, point=forecast_value,
        point_error=forecast_error, source=forecast_source, **common,
    )
    observed = create_stamp(
        temporal=valid_ms, point=observed_value, point_error=observed_error,
        source=observed_source, created_at=valid_ms, **common,
    )
    score = score_estamp(estamp, observed)
    return {
        "stampLine": EARLIER_LINE,
        "estampSentence": estamp.sentence,
        "stampSentence": observed.sentence,
        "estampId": score.estamp_id,
        "stampId": score.stamp_id,
        "error": score.error,
        "absError": score.abs_error,
        "leadTimeS": score.lead_time_s,
        "combinedSigma": score.combined_sigma,
        "z": score.z,
        "withinError": score.within_error,
        "sentence": score.sentence,
    }


def vector_between(
    from_lat: float,
    from_lon: float,
    to_lat: float,
    to_lon: float,
    from_alt_m: float = 0.0,
    to_alt_m: float = 0.0,
    depth: int = DEFAULT_DEPTH,
) -> Dict[str, Any]:
    """Distance and direction from one place to another, voxel centre to voxel centre.

    Returns straight-line distance in metres, Gobbo Azimuth and Gobbo Tilt in
    degrees (Earth-fixed directions, the same everywhere on Earth), and both
    Gobbo Voxels.
    """
    a, da = gobbo_from_lla(from_lat, from_lon, from_alt_m, depth=depth)
    b, db = gobbo_from_lla(to_lat, to_lon, to_alt_m, depth=depth)
    ax, ay, az = gobbo_center_ecef_m(int(a), da)
    bx, by, bz = gobbo_center_ecef_m(int(b), db)
    azimuth, tilt, distance = gobbo_azimuth_tilt_distance_m(bx - ax, by - ay, bz - az)
    return {
        "distanceM": distance,
        "gobboAzimuthDeg": azimuth,
        "gobboTiltDeg": tilt,
        "from": _voxel(int(a), da),
        "to": _voxel(int(b), db),
    }


def convert_to_stamps(
    format: str,
    data: str,
    source: str,
    time: Optional[str] = None,
    time_field: Optional[str] = None,
    assignment: Optional[str] = None,
    assignment_field: Optional[str] = None,
    depth: Optional[int] = None,
    limit: int = 50,
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    alt_m: float = 0.0,
) -> Dict[str, Any]:
    """Turn GeoJSON, CSV, ADS-B, GPX, KML or METAR text into STAMPs.

    ``format`` is ``geojson`` (Point features), ``csv`` (header line with
    ``lat``, ``lon`` and a time column), ``adsb`` (an aircraft.json
    document), ``gpx`` (tracks and waypoints), ``kml`` (placemarks and
    tracks) or ``metar`` (one raw airport weather report). ``data`` is the
    text. For GeoJSON give ``time`` or ``time_field``; for CSV ``time_field``
    names the time column (default ``time``). A METAR does not say where its
    station is, so give ``lat``, ``lon`` and ``alt_m``; ``time`` is a date
    near the report (default now). Returns up to ``limit`` STAMPs with their
    sentences. These converters write the earlier line (``stampv:2``); the
    answer names it in ``stampLine``. For a record of the newest line, pass
    one fact to ``make_stamp``.
    """
    kind = format.strip().lower()
    if kind == "geojson":
        stamps = stamps_from_geojson(
            data, source=source, time=time, time_property=time_field,
            assignment=assignment, assignment_property=assignment_field, depth=depth,
        )
    elif kind == "csv":
        stamps = stamps_from_csv(
            data, source=source, time=time_field or "time",
            assignment=assignment, assignment_column=assignment_field, depth=depth,
        )
    elif kind == "adsb":
        stamps = stamps_from_adsb(data, source=source, depth=depth)
    elif kind == "gpx":
        stamps = stamps_from_gpx(data, source=source, assignment=assignment, depth=depth)
    elif kind == "kml":
        stamps = stamps_from_kml(data, source=source, time=time, assignment=assignment, depth=depth)
    elif kind == "metar":
        if lat is None or lon is None:
            raise ValueError("a METAR needs the station's lat and lon")
        stamps = stamps_from_metar(
            data, lat=lat, lon=lon, alt=alt_m, source=source, reference=time, depth=depth,
        )
    else:
        raise ValueError("format must be 'geojson', 'csv', 'adsb', 'gpx', 'kml' or 'metar'")
    shown = stamps[: max(1, min(int(limit), MAX_ITEMS))]
    return {
        "stampLine": EARLIER_LINE,
        "count": len(stamps),
        "returned": len(shown),
        "stamps": [_record(s) for s in shown],
    }


class StampReadError(RuntimeError):
    """The public STAMP collection could not be read; the text is safe to show."""


def voxel_block(lat: float, lon: float, alt_m: float, depth: int) -> List[int]:
    """The 2 x 2 x 2 block of Gobbo Voxels nearest a place, as ``pathInt``s.

    The Gobbo Voxel that contains the place comes first. On each axis the
    block adds the neighbour on the side the place is nearer to, so the block
    holds everything within half an edge of the place in every direction.
    """
    size = 2 ** depth
    axes = []
    for g_pm in ecef_pm_to_gobbo_pm(*lla_to_ecef_pm(float(lat), float(lon), float(alt_m))):
        own = axis_index_pm(g_pm, depth)
        twice_middle = min_pm(own, depth) + max_pm_exclusive(own, depth)
        near = own + 1 if 2 * g_pm >= twice_middle else own - 1
        axes.append((own, near) if 0 <= near < size else (own,))
    return [
        path_int_from_grid_cell(ix, iy, iz, depth)
        for ix in axes[0]
        for iy in axes[1]
        for iz in axes[2]
    ]


def _now_ms() -> int:
    return int(time.time() * 1000)


def _public_stamp(row: Dict[str, Any], now_ms: int) -> Dict[str, Any]:
    """One STAMP from the public read, with its sentence and Gobbo Voxel centre.

    A forecast is told in the future tense: an E-STAMP, or any STAMP about a
    time that is still to come at ``now_ms``.
    """
    path_oct = str(row["pathOct"])
    depth = int(row["depth"])
    lat, lon, alt = gobbo_to_lla(int(path_oct, 8), depth)
    point = row.get("point")
    is_number = isinstance(point, (int, float)) and not isinstance(point, bool) and math.isfinite(point)
    forecast = row.get("factKind") == "estimate" or int(row["timeMs"]) > now_ms
    out: Dict[str, Any] = {
        "sentence": build_stamp_sentence(
            depth=depth,
            time=str(int(row["timeMs"])),
            assignment=str(row.get("assignment") or ""),
            metric=str(row.get("metric") or ""),
            point=js_number_string(float(point)) if is_number else str(point if point is not None else "unknown"),
            path_oct=path_oct,
            point_unit=row.get("pointUnit"),
            source=row.get("source"),
            tense=TENSE_FUTURE if forecast else TENSE_PRESENT,
        ),
        "kind": "E-STAMP" if forecast else "STAMP",
        "time": row.get("time"),
        "assignment": row.get("assignment"),
        "metric": row.get("metric"),
        "value": point,
        "unit": row.get("pointUnit"),
        "source": row.get("source"),
        "voxel": {
            "pathOct": path_oct,
            "depth": depth,
            "edgeM": voxel_edge_m(depth),
            "centre": {"lat": round(lat, 6), "lon": round(lon, 6), "altM": round(alt, 1)},
        },
        "stampId": row.get("stampId"),
    }
    return {k: v for k, v in out.items() if v is not None}


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def public_stamp_vector(row: Dict[str, Any]) -> Optional[List[float]]:
    """The STAMP vector (``stampvec:1``) of one STAMP from the public read.

    It is worked out here, from the record as the public read serves it, each
    time it is asked for; it is not stored anywhere. The public read never
    gives the producer's latitude, longitude or altitude, so those places of
    the vector are zero: the Gobbo Voxel is the place. Anyone who holds the
    same served record gets the same 512 numbers. ``None`` when the record
    lacks a member the vector needs (``createdAtMs`` or ``factKind``).
    """
    created = row.get("createdAtMs")
    if not _is_number(created) or not row.get("factKind"):
        return None
    point = row.get("point")
    number = row.get("pointNumber") if _is_number(row.get("pointNumber")) else point if _is_number(point) else None
    try:
        return build_stamp_vector(
            path_int=int(str(row["pathOct"]), 8),
            depth=int(row["depth"]),
            temporal=str(int(row["timeMs"])),
            assignment=str(row.get("assignment") or ""),
            metric=str(row.get("metric") or ""),
            point=js_number_string(float(number)) if number is not None else str(point if point is not None else ""),
            source=str(row.get("source") or ""),
            created_at_ms=int(created),
            fact_kind=str(row["factKind"]),
            point_value=row.get("pointValue") or None,
            point_unit=row.get("pointUnit") or None,
            point_error=row.get("pointError") if _is_number(row.get("pointError")) else None,
            position_error_m=row.get("positionErrorM") if _is_number(row.get("positionErrorM")) else None,
        )
    except (StampVectorError, ValueError, KeyError, TypeError):
        return None


def _read_public(
    block: List[int],
    depth: int,
    *,
    forecast: bool,
    start_time: Optional[str],
    end_time: Optional[str],
    metric: Optional[str],
    series: bool,
    limit: int,
) -> Dict[str, Any]:
    """One read of the public STAMP collection for a block of Gobbo Voxels."""
    from gobbo.http_client import DEFAULT_BASE_URL, GobboClient

    client = GobboClient(
        base_url=os.environ.get("GOBBO_API_URL") or DEFAULT_BASE_URL,
        api_key=os.environ.get("GOBBO_API_KEY"),
        connect_timeout=5.0,
        read_timeout=READ_TIMEOUT_S,
    )
    try:
        return client.get_public_stamps(
            [path_int_to_path_oct(p, depth) for p in block],
            kind="forecast" if forecast else "observed",
            t0_ms=time_to_ms(start_time) if start_time else None,
            t1_ms=time_to_ms(end_time) if end_time else None,
            metric=metric,
            series=bool(series),
            limit=limit,
        )
    except Exception as exc:
        raise StampReadError(_read_failure(exc)) from exc
    finally:
        client.close()


def _search_depth(depth: int) -> int:
    depth = int(depth)
    if not SEARCH_DEPTH_MIN <= depth <= SEARCH_DEPTH_MAX:
        raise ValueError(f"depth must be {SEARCH_DEPTH_MIN} to {SEARCH_DEPTH_MAX}")
    return depth


def get_stamps(
    lat: float,
    lon: float,
    alt_m: float = 0.0,
    depth: int = SEARCH_DEPTH_DEFAULT,
    metric: Optional[str] = None,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
    forecast: bool = False,
    series: bool = False,
    limit: int = 50,
    include_vector: bool = False,
) -> Dict[str, Any]:
    """Read public STAMPs recorded around a place: live weather as STAMP sentences.

    Reads the Gobbo STAMP collection run by Gobbo Datum Labs. It holds weather
    from NOAA, NWS and FAA (station reports, radar, model winds and
    temperatures, tides) for places that are being refreshed. For any other
    place the answer is read from NOAA at the time of asking: airport weather
    reports within 50 NM, anywhere in the world, or the hourly National
    Weather Service forecast in the United States. Such an answer carries
    ``live`` and a ``note``; its STAMPs are not recorded in the collection.
    Looks in the 2 x 2 x 2 block of Gobbo Voxels of ``depth``
    nearest the place (18 is about 3.8 km and the widest; up to 26), and
    returns every STAMP whose Gobbo Voxel is inside or contains that block.

    By default returns the newest STAMP per subject and metric from the last
    six hours. ``forecast=True`` returns E-STAMPs instead: the next forecast
    per subject and metric in the next 24 hours. ``start_time`` and
    ``end_time`` (ISO-8601) pick another window of up to 48 hours within a
    week of now. ``series=True`` returns every STAMP in the window.
    ``metric`` keeps one metric, for example ``temperature_2m_c``.

    A STAMP about a time still to come is told in the future tense, as an
    E-STAMP. In a ``live`` answer each airport report is at its own Gobbo
    Voxel, nearest airport first.

    ``include_vector=True`` adds each STAMP's vector (``stampvec:1``): 512
    numbers that are the same for the same STAMP data on every system. It is
    worked out from the STAMP when asked for, and at most 20 STAMPs are
    returned with it. To rank STAMPs by likeness use ``find_similar_stamps``.
    """
    depth = _search_depth(depth)
    block = voxel_block(lat, lon, alt_m, depth)
    most = MAX_ITEMS_WITH_VECTOR if include_vector else MAX_ITEMS
    result = _read_public(
        block, depth, forecast=forecast, start_time=start_time, end_time=end_time,
        metric=metric, series=series, limit=max(1, min(int(limit), most)),
    )
    now_ms = _now_ms()
    stamps = []
    for row in result.get("stamps", []):
        stamp = _public_stamp(row, now_ms)
        if include_vector:
            vector = public_stamp_vector(row)
            if vector is not None:
                stamp["vector"] = vector
        stamps.append(stamp)
    live = {"live": True, "note": result.get("note")} if result.get("live") is True else {}
    return {
        "place": _voxel(block[0], depth),
        "searched": {
            "depth": depth,
            "edgeM": voxel_edge_m(depth),
            "voxels": [path_int_to_path_oct(p, depth) for p in block],
        },
        "kind": "forecast" if forecast else "observed",
        "from": result.get("t0"),
        "to": result.get("t1"),
        "count": len(stamps),
        "stamps": stamps,
        **{k: v for k, v in live.items() if v is not None},
        **({"vectorVersion": STAMP_VECTOR_VERSION} if include_vector else {}),
        "attribution": result.get("attribution") or ATTRIBUTION,
    }


def find_similar_stamps(
    lat: float,
    lon: float,
    metric: str,
    value: Optional[Union[float, str]] = None,
    unit: Optional[str] = None,
    assignment: Optional[str] = None,
    source: Optional[str] = None,
    time: Optional[str] = None,
    alt_m: float = 0.0,
    depth: int = SEARCH_DEPTH_DEFAULT,
    forecast: bool = False,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
    series: bool = False,
    limit: int = 10,
) -> Dict[str, Any]:
    """Find the public STAMPs around a place that are most like a STAMP you describe.

    Describe a fact the way ``make_stamp`` does: where (``lat``, ``lon``,
    ``alt_m``), what was measured (``metric``, for example ``temperature`` or
    ``wind_speed_10m_kt``), and optionally its ``value``, ``unit``, subject
    (``assignment``), ``source`` and ``time`` (default now). The fact can come
    from any dataset; it is not stored.

    The public STAMPs around the place are read exactly as ``get_stamps``
    reads them (same ``depth``, ``forecast``, ``start_time``, ``end_time`` and
    ``series``; up to 200). Each one's STAMP vector (``stampvec:1``) is worked
    out at the time of asking and read beside the vector of your fact, part
    by part: place, time and value from the vector's numbers, and wording by
    the vector's own word rule. Nothing is stored and no AI model is used, so
    the same question over the same STAMPs always gives the same ranking.

    ``score`` is 0 to 1: how much of the wording of your metric, unit, text
    value, subject and source a STAMP also carries (the metric counts most; a
    part you leave out is not counted; 1 means every part is the same text). STAMPs with equal scores come nearest in
    value first, then nearest in time. Each result also says how far away it
    is (``distanceM``), how far apart in time (``timeDifferenceS``, positive
    when the STAMP is later) and the difference in value
    (``valueDifference``, the STAMP minus yours).

    It matches shared words, not meanings: ``wind_speed`` finds
    ``wind_speed_10m_kt`` and ``wind_gust_kt``, but not ``breeze``.
    """
    if not str(metric or "").strip():
        raise ValueError("metric is required: what was measured, for example 'temperature'")
    depth = _search_depth(depth)
    block = voxel_block(lat, lon, alt_m, depth)
    now_ms = _now_ms()
    time_ms = time_to_ms(time) if time else now_ms
    given = {
        "metric": str(metric).strip(),
        "unit": (unit or "").strip(),
        "assignment": (assignment or "").strip(),
        "source": (source or "").strip(),
    }
    point = "" if value is None else str(value).strip()
    reference = _number_or_text(point) if point else None
    try:
        mine = build_stamp_vector(
            path_int=block[0], depth=depth, temporal=str(time_ms), assignment=given["assignment"],
            metric=given["metric"], point=js_number_string(reference) if _is_number(reference) else point,
            source=given["source"], created_at_ms=time_ms,
            fact_kind="estimate" if forecast else "raw_measurement", point_unit=given["unit"] or None,
        )
    except StampVectorError as exc:
        raise ValueError(str(exc)) from exc
    if point and not _is_number(reference):
        given["value"] = point
    weights = {part: SIMILARITY_WEIGHTS[part] for part, text in given.items() if text}
    wording = {part: _wording(_RECORD_FIELD[part], given[part]) for part in weights}

    result = _read_public(
        block, depth, forecast=forecast, start_time=start_time, end_time=end_time,
        metric=None, series=series, limit=MAX_ITEMS,
    )
    rows = result.get("stamps", [])
    ranked = []
    for row in rows:
        vector = public_stamp_vector(row)
        if vector is None:
            continue
        compared = compare_stamp_vectors(mine, vector)
        theirs = {
            "metric": row.get("metric"), "unit": row.get("pointUnit"), "assignment": row.get("assignment"),
            "source": row.get("source"), "value": row.get("pointValue") or (None if _is_number(row.get("point")) else row.get("point")),
        }
        parts = {
            part: _shared_wording(wording[part], _wording(_RECORD_FIELD[part], None if theirs[part] is None else str(theirs[part])))
            for part in weights
        }
        score = sum(weights[part] * parts[part] for part in weights) / sum(weights.values())
        if score <= 0:
            continue
        difference = compared["delta_point"] if _is_number(reference) else None
        ranked.append((
            (-score, abs(difference) if difference is not None else math.inf, abs(compared["delta_t_s"]), compared["distance_m"]),
            {
                **_public_stamp(row, now_ms),
                "similarity": {
                    "score": round(score, 4),
                    **parts,
                    "distanceM": round(compared["distance_m"], 1),
                    "timeDifferenceS": compared["delta_t_s"],
                    **({"valueDifference": difference} if difference is not None else {}),
                },
            },
        ))
    ranked.sort(key=lambda item: item[0])
    shown = [stamp for _key, stamp in ranked[: max(1, min(int(limit), MAX_ITEMS))]]
    live = {"live": True, "note": result.get("note")} if result.get("live") is True else {}
    return {
        "like": {k: v for k, v in {
            "metric": given["metric"], "value": reference, "unit": given["unit"] or None,
            "assignment": given["assignment"] or None, "source": given["source"] or None,
            "time": _iso(time_ms), "voxel": _voxel(block[0], depth),
        }.items() if v is not None},
        "searched": {
            "depth": depth,
            "edgeM": voxel_edge_m(depth),
            "voxels": [path_int_to_path_oct(p, depth) for p in block],
        },
        "kind": "forecast" if forecast else "observed",
        "from": result.get("t0"),
        "to": result.get("t1"),
        "compared": len(rows),
        **({"more": "Only the first 200 STAMPs of this window were compared. Narrow the time window or raise depth to compare the rest."} if len(rows) >= MAX_ITEMS else {}),
        "count": len(shown),
        "stamps": shown,
        "method": (
            f"Each STAMP's vector ({STAMP_VECTOR_VERSION}, 512 numbers, the same for the same STAMP data "
            "on every system) is worked out at the time of asking and read part by part: place, time and value "
            "from its numbers, wording by its word rule. Nothing is stored."
        ),
        **{k: v for k, v in live.items() if v is not None},
        "attribution": result.get("attribution") or ATTRIBUTION,
    }


def _wording(field: str, text: Optional[str]) -> List[bytes]:
    """The whole text and each of its words, by the rule of the STAMP vector.

    These are the features that ``spec/STAMP_VECTOR.md`` section 6 hashes
    into the text block of a vector. They are counted here before hashing,
    because two different words can land on the same number of a block and
    would then read as shared.
    """
    if not text:
        return []
    data = normalize_string_field_v2(field, text).encode("utf-8")
    return [b"=" + data] + [b"~" + token for token in _vector_tokens(data)]


def _shared_wording(mine: List[bytes], other: List[bytes]) -> float:
    """How much of the wording of ``mine`` is also in ``other``: 0 to 1."""
    if not mine:
        return 0.0
    left = list(other)
    shared = 0
    for feature in mine:
        if feature in left:
            left.remove(feature)
            shared += 1
    return round(shared / len(mine), 4)


def _iso(time_ms: int) -> str:
    from datetime import datetime, timezone

    return datetime.fromtimestamp(time_ms / 1000, tz=timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _read_failure(exc: Exception) -> str:
    """A short reason an assistant can act on, with no address or key in it."""
    response = getattr(exc, "response", None)
    status = getattr(response, "status_code", None)
    if status == 429:
        return "The Gobbo STAMP collection is busy. Try again in a minute."
    if status == 400:
        try:
            return f"The Gobbo STAMP collection refused the request: {response.json().get('error')}"
        except Exception:
            return "The Gobbo STAMP collection refused the request."
    if status is not None:
        return f"The Gobbo STAMP collection did not answer (HTTP {status}). Try again shortly."
    return "The Gobbo STAMP collection could not be reached. Try again shortly."


TOOLS = [
    locate, voxel_info, make_stamp, score_forecast, vector_between, convert_to_stamps, get_stamps,
    find_similar_stamps,
]

#: Tools that read the public STAMP collection over the network.
READING_TOOLS = (get_stamps, find_similar_stamps)


def build_server() -> Any:
    """Build the MCP server (needs the ``mcp`` extra)."""
    try:
        from mcp.server.mcpserver import MCPServer
        from mcp.types import ToolAnnotations
    except ImportError as exc:  # pragma: no cover - exercised without the extra
        raise SystemExit('The Gobbo STAMP server needs the MCP SDK: pip install "gobbo[mcp]"') from exc

    server = MCPServer(
        "gobbo-stamp",
        title="Gobbo STAMP",
        instructions=INSTRUCTIONS,
        website_url="https://gobbodatumlabs.com",
    )
    for fn in TOOLS:
        server.tool(
            annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=fn in READING_TOOLS)
        )(_as_tool(fn, in_thread=fn in READING_TOOLS))
    return server


def _as_tool(fn: Any, in_thread: bool = False) -> Any:
    """Wrap a tool so the assistant is told why a call was refused.

    A ``ValueError`` (an input the tool cannot use) or a ``StampReadError``
    reaches the assistant with its text, so it can correct the call. Anything
    else stays hidden behind the MCP SDK's general message.

    ``in_thread`` runs a tool that waits on the network in a worker thread: a
    hosted server answers many assistants from one process, and one read that
    is waiting on the STAMP collection must not hold up the others.
    """
    import functools

    from mcp.server.mcpserver.exceptions import ToolError

    if in_thread:
        import anyio

        @functools.wraps(fn)
        async def run_in_thread(*args: Any, **kwargs: Any) -> Any:
            try:
                return await anyio.to_thread.run_sync(functools.partial(fn, *args, **kwargs))
            except (ValueError, StampReadError) as exc:
                raise ToolError(str(exc)) from exc

        return run_in_thread

    @functools.wraps(fn)
    def run(*args: Any, **kwargs: Any) -> Any:
        try:
            return fn(*args, **kwargs)
        except (ValueError, StampReadError) as exc:
            raise ToolError(str(exc)) from exc

    return run


def server_card(path: str = "/mcp") -> Dict[str, Any]:
    """What the hosted server says about itself to a person or a crawler."""
    return {
        "name": "Gobbo STAMP",
        "description": (
            "Gobbo 9D Voxel Datum and Gobbo STAMP Technology for AI assistants: "
            "Gobbo Voxel addresses, STAMP sentences, STAMP vectors, forecast scoring, "
            "public weather STAMPs and find-similar search."
        ),
        "protocol": "Model Context Protocol (streamable HTTP)",
        "endpoint": path,
        "tools": [fn.__name__ for fn in TOOLS],
        "readOnly": True,
        "signIn": "none",
        "source": "https://github.com/gobbo-datum-labs/gobbo",
        "attribution": ATTRIBUTION,
    }


def create_http_app(
    path: str = "/mcp",
    *,
    requests_per_minute: Optional[int] = None,
    address_header: Optional[str] = None,
) -> Any:
    """The server as an ASGI app, for hosting.

    Each request stands alone (no session is kept) and is answered with JSON,
    so any number of copies can run behind a load balancer or as a serverless
    function. ``GET /`` describes the server.

    ``requests_per_minute`` limits how many requests one address may send in
    a minute; more are refused with 429. The count is kept in memory by each
    copy of the server. ``address_header`` names the request header in which
    the host puts the caller's address (for example ``x-real-ip``); without
    it the address of the connection is used. Only name a header your host
    sets itself, because a caller can send any other.
    """
    from starlette.responses import JSONResponse

    server = build_server()

    @server.custom_route("/", methods=["GET"], include_in_schema=False)
    async def describe(_request: Any) -> Any:  # pragma: no cover - exercised over HTTP
        return JSONResponse(server_card(path), headers={"Cache-Control": "public, max-age=300"})

    app = server.streamable_http_app(
        streamable_http_path=path,
        json_response=True,
        stateless_http=True,
        # Not a loopback address, so the SDK does not limit which host names may call.
        host="0.0.0.0",
    )
    app.add_middleware(
        _Door,
        path=path,
        requests_per_minute=requests_per_minute,
        address_header=address_header,
    )
    return app


class _Door:
    """What the hosted server refuses before a request reaches a tool.

    Anything but POST on the server's address gets 405. A server that keeps
    no session has nothing to push to an assistant, so it offers no event
    stream; left open, such a stream would hold a serverless function for as
    long as the host allows and send nothing.

    With ``requests_per_minute`` set, one address may send that many requests
    in a minute and the rest get 429.
    """

    #: Addresses remembered before the oldest minute is forgotten.
    MAX_ADDRESSES = 10_000

    def __init__(
        self,
        app: Any,
        path: str = "/mcp",
        requests_per_minute: Optional[int] = None,
        address_header: Optional[str] = None,
    ) -> None:
        self.app = app
        self.path = path.rstrip("/") or "/"
        self.limit = int(requests_per_minute) if requests_per_minute else None
        self.header = address_header.lower().encode("latin-1") if address_header else None
        self.minute = 0
        self.counts: Dict[str, int] = {}

    def _address(self, scope: Dict[str, Any]) -> str:
        if self.header:
            for name, value in scope.get("headers") or ():
                if name == self.header:
                    return value.decode("latin-1").split(",")[0].strip()
        client = scope.get("client")
        return str(client[0]) if client else ""

    def _over_limit(self, scope: Dict[str, Any], now_s: float) -> bool:
        minute = int(now_s // 60)
        if minute != self.minute or len(self.counts) > self.MAX_ADDRESSES:
            self.minute, self.counts = minute, {}
        address = self._address(scope)
        self.counts[address] = self.counts.get(address, 0) + 1
        return self.counts[address] > (self.limit or 0)

    async def __call__(self, scope: Dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http" or (scope.get("path", "").rstrip("/") or "/") != self.path:
            await self.app(scope, receive, send)
            return
        from starlette.responses import JSONResponse

        if scope.get("method") not in ("POST", "OPTIONS"):
            refusal = JSONResponse(
                {"error": "Send each request as a POST. This server keeps no session and offers no event stream."},
                status_code=405,
                headers={"Allow": "POST"},
            )
            await refusal(scope, receive, send)
            return
        if self.limit and scope.get("method") == "POST":
            import time

            now_s = time.time()
            if self._over_limit(scope, now_s):
                refusal = JSONResponse(
                    {"error": "Too many requests from this address. Try again in a minute."},
                    status_code=429,
                    headers={"Retry-After": str(60 - int(now_s % 60))},
                )
                await refusal(scope, receive, send)
                return
        await self.app(scope, receive, send)


def _option(args: List[str], name: str, default: str) -> str:
    if name in args:
        index = args.index(name)
        if index + 1 >= len(args):
            raise SystemExit(f"{name} needs a value")
        return args[index + 1]
    return default


def main(argv: Optional[List[str]] = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    import logging

    # Standard output carries the protocol on stdio; keep library logs quiet.
    logging.getLogger("gobbo").setLevel(logging.WARNING)
    if "--http" not in args:
        build_server().run("stdio")
        return
    import uvicorn

    host = _option(args, "--host", "127.0.0.1")
    port = int(_option(args, "--port", os.environ.get("PORT") or "8000"))
    uvicorn.run(create_http_app(), host=host, port=port, log_level="warning")


if __name__ == "__main__":
    main()
