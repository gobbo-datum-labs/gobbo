# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""Turn common data formats into STAMPs.

Each converter reads one familiar shape of data and returns a list of
:class:`~gobbo.GobboStampRecord`, one STAMP per value: a place, a time, a
subject, a metric and its value, with unit, error and source where known.

- :func:`stamps_from_geojson`: GeoJSON ``Point`` features
- :func:`stamps_from_csv`: rows with latitude, longitude and time columns
- :func:`stamps_from_adsb`: ADS-B ``aircraft.json`` (readsb / tar1090 / adsb.lol)
- :func:`stamps_from_gpx`: GPX tracks, routes and waypoints (phones, watches, GPS units)
- :func:`stamps_from_kml`: KML placemarks and ``gx:Track`` (Google Earth)
- :func:`stamps_from_metar`: a raw METAR airport weather report
- :func:`stamps_from_grid`: any latitude / longitude grid of values
- :func:`stamps_from_dataset`: weather model and satellite files (GRIB2, NetCDF) opened with xarray
- :func:`stamps_from_raster`: GeoTIFF and other rasters (needs ``rasterio``)
- :func:`stamps_from_las`: LAS / LAZ point clouds (needs ``laspy`` and ``pyproj``)

A grid or dataset that speaks about the future becomes E-STAMPs: give
``issued_at`` and every value valid after it is minted as a forecast.

The first seven are pure standard library. Nothing is sent anywhere.
"""

from __future__ import annotations

import csv
import io
import json
import math
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from numbers import Real
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Union

from gobbo.core.create_stamp import GobboStampRecord, create_stamp

FT_TO_M = 0.3048

__all__ = [
    "time_to_ms",
    "stamps_from_geojson",
    "stamps_from_csv",
    "stamps_from_adsb",
    "stamps_from_gpx",
    "stamps_from_kml",
    "stamps_from_metar",
    "stamps_from_grid",
    "stamps_from_dataset",
    "stamps_from_raster",
    "stamps_from_las",
]


def time_to_ms(value: Union[str, int, float, datetime]) -> int:
    """Unix milliseconds from an ISO-8601 string, a datetime or an epoch number.

    Epoch numbers follow the standard's digit-count rule (seconds through
    femtoseconds). A time with no zone is taken as UTC.
    """
    if isinstance(value, datetime):
        dt = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return int(dt.timestamp() * 1000)
    if isinstance(value, bool):
        raise ValueError("time must be a string, number or datetime")
    if isinstance(value, Real):
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"time must be a non-negative finite number, got {value!r}")
        # A float is taken as seconds when small, milliseconds when large.
        return int(value) if value >= 1e11 else int(value * 1000)
    text = str(value).strip()
    from gobbo.core.stamp_canonical import temporal_ms_from_temporal

    ms = temporal_ms_from_temporal(text)
    if ms is not None:
        return ms
    iso = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
    dt = datetime.fromisoformat(iso)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp() * 1000)


def _is_value(v: Any) -> bool:
    if v is None or isinstance(v, (bool, dict, list)):
        return False
    if isinstance(v, Real):
        return math.isfinite(v)
    return bool(str(v).strip())


def _as_point(v: Any) -> Union[float, str]:
    if isinstance(v, Real):
        return float(v)
    text = str(v).strip()
    try:
        number = float(text)
    except ValueError:
        return text
    return number if math.isfinite(number) else text


def _mint(
    out: List[GobboStampRecord],
    *,
    lat: float,
    lon: float,
    alt: float,
    time_ms: int,
    assignment: str,
    values: Mapping[str, Any],
    units: Optional[Mapping[str, str]],
    errors: Optional[Mapping[str, float]],
    source: str,
    depth: Optional[int],
    precision_m: Optional[float],
    created_at: Optional[int],
) -> None:
    for metric, raw in values.items():
        if not _is_value(raw):
            continue
        out.append(
            create_stamp(
                lat=lat,
                lon=lon,
                alt=alt,
                temporal=time_ms,
                assignment=assignment,
                metric=str(metric),
                point=_as_point(raw),
                depth=depth,
                precision_m=precision_m,
                point_unit=(units or {}).get(metric),
                point_error=(errors or {}).get(metric),
                source=source,
                created_at=created_at if created_at is not None else time_ms,
            )
        )


def stamps_from_geojson(
    geojson: Union[str, Mapping[str, Any]],
    *,
    source: str,
    time: Optional[Union[str, int, float, datetime]] = None,
    time_property: Optional[str] = None,
    assignment: Optional[str] = None,
    assignment_property: Optional[str] = None,
    metrics: Optional[Sequence[str]] = None,
    units: Optional[Mapping[str, str]] = None,
    errors: Optional[Mapping[str, float]] = None,
    depth: Optional[int] = None,
    precision_m: Optional[float] = None,
) -> List[GobboStampRecord]:
    """One STAMP per property of each GeoJSON ``Point`` feature.

    ``time`` gives one time for every feature, or ``time_property`` names the
    property that holds it. The subject comes from ``assignment`` or
    ``assignment_property`` (else the feature ``id``). ``metrics`` limits which
    properties become STAMPs; by default every property with a value does.
    Features that are not Points, or have no time, are skipped.
    """
    data = json.loads(geojson) if isinstance(geojson, str) else geojson
    if data.get("type") == "FeatureCollection":
        features = data.get("features") or []
    elif data.get("type") == "Feature":
        features = [data]
    else:
        raise ValueError("expected a GeoJSON Feature or FeatureCollection")
    out: List[GobboStampRecord] = []
    for index, feature in enumerate(features):
        geometry = feature.get("geometry") or {}
        if geometry.get("type") != "Point":
            continue
        coords = geometry.get("coordinates") or []
        if len(coords) < 2:
            continue
        props: Dict[str, Any] = dict(feature.get("properties") or {})
        raw_time = props.get(time_property) if time_property else time
        if raw_time is None:
            continue
        subject = assignment
        if subject is None and assignment_property:
            subject = props.get(assignment_property)
        if subject is None:
            subject = feature.get("id", f"feature:{index}")
        skip = {time_property, assignment_property}
        names = metrics if metrics is not None else [k for k in props if k not in skip]
        _mint(
            out,
            lat=float(coords[1]),
            lon=float(coords[0]),
            alt=float(coords[2]) if len(coords) > 2 else 0.0,
            time_ms=time_to_ms(raw_time),
            assignment=str(subject),
            values={k: props.get(k) for k in names},
            units=units,
            errors=errors,
            source=source,
            depth=depth,
            precision_m=precision_m,
            created_at=None,
        )
    return out


def stamps_from_csv(
    rows: Union[str, Iterable[Mapping[str, Any]]],
    *,
    source: str,
    lat: str = "lat",
    lon: str = "lon",
    time: str = "time",
    alt: Optional[str] = None,
    assignment: Optional[str] = None,
    assignment_column: Optional[str] = None,
    metrics: Optional[Sequence[str]] = None,
    units: Optional[Mapping[str, str]] = None,
    errors: Optional[Mapping[str, float]] = None,
    depth: Optional[int] = None,
    precision_m: Optional[float] = None,
) -> List[GobboStampRecord]:
    """One STAMP per value column of each row.

    ``rows`` is CSV text with a header line, or any iterable of dictionaries.
    ``lat``, ``lon``, ``time`` and ``alt`` name the columns that hold the place
    and time (altitude in metres). Rows with no position or time are skipped.
    """
    if isinstance(rows, str):
        rows = csv.DictReader(io.StringIO(rows))
    skip = {lat, lon, time, alt, assignment_column}
    out: List[GobboStampRecord] = []
    for index, row in enumerate(rows):
        try:
            lat_v, lon_v = float(row[lat]), float(row[lon])
        except (KeyError, TypeError, ValueError):
            continue
        if not _is_value(row.get(time)):
            continue
        alt_v = 0.0
        if alt and _is_value(row.get(alt)):
            alt_v = float(row[alt])
        subject = assignment
        if subject is None and assignment_column:
            subject = row.get(assignment_column)
        if subject is None or not str(subject).strip():
            subject = f"row:{index}"
        names = metrics if metrics is not None else [k for k in row if k not in skip]
        _mint(
            out,
            lat=lat_v,
            lon=lon_v,
            alt=alt_v,
            time_ms=time_to_ms(row[time]),
            assignment=str(subject).strip(),
            values={k: row.get(k) for k in names},
            units=units,
            errors=errors,
            source=source,
            depth=depth,
            precision_m=precision_m,
            created_at=None,
        )
    return out


#: ADS-B fields turned into STAMPs: field -> (metric, unit)
ADSB_METRICS = {
    "gs": ("ground_speed", "kt"),
    "track": ("track", "deg"),
    "alt_baro": ("baro_altitude", "ft"),
    "alt_geom": ("geometric_altitude", "ft"),
    "baro_rate": ("vertical_rate", "ft/min"),
    "squawk": ("squawk", None),
    "flight": ("callsign", None),
    "t": ("aircraft_type", None),
}


def stamps_from_adsb(
    aircraft_json: Union[str, Mapping[str, Any]],
    *,
    source: str = "adsb",
    depth: Optional[int] = None,
    precision_m: Optional[float] = None,
) -> List[GobboStampRecord]:
    """STAMPs from an ADS-B ``aircraft.json`` document.

    This is the format written by readsb and tar1090 and served by adsb.lol:
    ``{"now": <seconds>, "aircraft": [{"hex", "flight", "lat", "lon",
    "alt_baro", "alt_geom", "gs", "track", "baro_rate", "squawk", ...}]}``.
    Each aircraft with a position becomes one STAMP per field it reports, with
    the subject ``icao:<hex>``. The time of each STAMP is ``now`` minus
    ``seen_pos``. The position uses geometric altitude when present, otherwise
    barometric altitude, converted from feet to metres.
    """
    data = json.loads(aircraft_json) if isinstance(aircraft_json, str) else aircraft_json
    aircraft = data.get("aircraft")
    if aircraft is None:
        aircraft = data.get("ac") or []
    now = data.get("now")
    if now is None:
        raise ValueError("ADS-B document has no 'now' time")
    now_ms = int(float(now) * 1000) if float(now) < 1e11 else int(float(now))
    out: List[GobboStampRecord] = []
    for ac in aircraft:
        hex_id = str(ac.get("hex", "")).strip().lower()
        if not hex_id or ac.get("lat") is None or ac.get("lon") is None:
            continue
        alt_ft = ac.get("alt_geom")
        if not isinstance(alt_ft, Real):
            alt_ft = ac.get("alt_baro")
        alt_m = float(alt_ft) * FT_TO_M if isinstance(alt_ft, Real) else 0.0
        seen = ac.get("seen_pos", ac.get("seen", 0)) or 0
        time_ms = now_ms - int(float(seen) * 1000)
        values: Dict[str, Any] = {}
        units: Dict[str, str] = {}
        for field, (metric, unit) in ADSB_METRICS.items():
            value = ac.get(field)
            if field == "alt_baro" and value == "ground":
                continue
            if _is_value(value):
                values[metric] = value.strip() if isinstance(value, str) else value
                if unit:
                    units[metric] = unit
        # A squawk is a code, not a quantity: keep it as text.
        if "squawk" in values:
            values["squawk"] = str(values["squawk"])
        for metric, raw in values.items():
            point: Union[float, str] = raw if metric in ("squawk", "callsign", "aircraft_type") else _as_point(raw)
            out.append(
                create_stamp(
                    lat=float(ac["lat"]),
                    lon=float(ac["lon"]),
                    alt=alt_m,
                    temporal=time_ms,
                    assignment=f"icao:{hex_id}",
                    metric=metric,
                    point=point,
                    depth=depth,
                    precision_m=precision_m,
                    point_unit=units.get(metric),
                    source=source,
                    created_at=now_ms,
                )
            )
    return out


# --------------------------------------------------------------------------
# GPX and KML
# --------------------------------------------------------------------------


def _local(tag: str) -> str:
    """XML tag name without its namespace."""
    return tag.rsplit("}", 1)[-1]


def _child_text(element: ET.Element, name: str) -> Optional[str]:
    for child in element:
        if _local(child.tag) == name and child.text and child.text.strip():
            return child.text.strip()
    return None


#: GPX point fields and extension fields turned into STAMPs: field -> (metric, unit)
GPX_METRICS = {
    "ele": ("elevation", "m"),
    "speed": ("speed", "m/s"),
    "course": ("course", "deg"),
    "hr": ("heart_rate", "/min"),
    "cad": ("cadence", "/min"),
    "atemp": ("air_temperature", "Cel"),
    "power": ("power", "W"),
}

_GPX_POINTS = {"trkpt": "track", "rtept": "route", "wpt": "waypoint"}


def stamps_from_gpx(
    gpx: str,
    *,
    source: str,
    assignment: Optional[str] = None,
    depth: Optional[int] = None,
    precision_m: Optional[float] = None,
) -> List[GobboStampRecord]:
    """STAMPs from a GPX file: one per value of each timed point.

    Track points, route points and waypoints that carry a ``<time>`` become
    STAMPs for their elevation and, when present, speed, course, heart rate,
    cadence, air temperature and power. A timed point with no values becomes
    one ``fix`` STAMP saying which kind of point it was, so the path is kept.
    The subject is ``assignment``, else the track or waypoint name, else
    ``gpx``. Points with no time are skipped.
    """
    root = ET.fromstring(gpx)
    out: List[GobboStampRecord] = []

    def walk(element: ET.Element, name: Optional[str]) -> None:
        tag = _local(element.tag)
        if tag in ("trk", "rte"):
            name = _child_text(element, "name") or name
        if tag in _GPX_POINTS:
            when = _child_text(element, "time")
            if when is None or element.get("lat") is None or element.get("lon") is None:
                return
            values: Dict[str, Any] = {}
            units: Dict[str, str] = {}
            for node in element.iter():
                field = _local(node.tag)
                if field in GPX_METRICS and node.text and node.text.strip():
                    metric, unit = GPX_METRICS[field]
                    values[metric] = node.text.strip()
                    units[metric] = unit
            ele = values.get("elevation")
            subject = assignment or (_child_text(element, "name") if tag == "wpt" else name) or "gpx"
            if not values:
                values = {"fix": _GPX_POINTS[tag]}
            _mint(
                out,
                lat=float(element.get("lat")),
                lon=float(element.get("lon")),
                alt=float(ele) if ele is not None else 0.0,
                time_ms=time_to_ms(when),
                assignment=str(subject),
                values=values,
                units=units,
                errors=None,
                source=source,
                depth=depth,
                precision_m=precision_m,
                created_at=None,
            )
            return
        for child in element:
            walk(child, name)

    walk(root, None)
    return out


def stamps_from_kml(
    kml: str,
    *,
    source: str,
    time: Optional[Union[str, int, float, datetime]] = None,
    assignment: Optional[str] = None,
    units: Optional[Mapping[str, str]] = None,
    errors: Optional[Mapping[str, float]] = None,
    depth: Optional[int] = None,
    precision_m: Optional[float] = None,
) -> List[GobboStampRecord]:
    """STAMPs from KML placemarks.

    A ``Placemark`` with a ``Point`` becomes one STAMP per ``ExtendedData``
    value, at the placemark's ``TimeStamp`` (or ``time`` when it has none). A
    ``gx:Track`` becomes one ``fix`` STAMP per timed position. The subject is
    ``assignment``, else the placemark name. Placemarks with no time, and
    lines and polygons, are skipped.
    """
    root = ET.fromstring(kml)
    out: List[GobboStampRecord] = []
    for mark in root.iter():
        if _local(mark.tag) != "Placemark":
            continue
        subject = assignment or _child_text(mark, "name") or "kml"
        when: Any = None
        point: Optional[str] = None
        values: Dict[str, Any] = {}
        track_whens: List[str] = []
        track_coords: List[str] = []
        for node in mark.iter():
            tag = _local(node.tag)
            text = (node.text or "").strip()
            if tag == "TimeStamp":
                when = _child_text(node, "when") or when
            elif tag == "Point":
                point = _child_text(node, "coordinates") or point
            elif tag == "Data" and node.get("name"):
                value = _child_text(node, "value")
                if value is not None:
                    values[node.get("name")] = value
            elif tag == "SimpleData" and node.get("name") and text:
                values[node.get("name")] = text
            elif tag == "Track":
                for part in node:
                    part_text = (part.text or "").strip()
                    if _local(part.tag) == "when" and part_text:
                        track_whens.append(part_text)
                    elif _local(part.tag) == "coord" and part_text:
                        track_coords.append(part_text)
        common = dict(
            assignment=str(subject), units=units, errors=errors, source=source,
            depth=depth, precision_m=precision_m, created_at=None,
        )
        for t, coord in zip(track_whens, track_coords):
            parts = coord.split()
            if len(parts) < 2:
                continue
            _mint(
                out, lon=float(parts[0]), lat=float(parts[1]),
                alt=float(parts[2]) if len(parts) > 2 else 0.0,
                time_ms=time_to_ms(t), values={"fix": "track"}, **common,
            )
        if point is None:
            continue
        when = when if when is not None else time
        if when is None:
            continue
        parts = point.split(",")
        if len(parts) < 2:
            continue
        _mint(
            out, lon=float(parts[0]), lat=float(parts[1]),
            alt=float(parts[2]) if len(parts) > 2 and parts[2].strip() else 0.0,
            time_ms=time_to_ms(when), values=values or {"fix": "placemark"}, **common,
        )
    return out


# --------------------------------------------------------------------------
# METAR
# --------------------------------------------------------------------------

_METAR_TIME = re.compile(r"^(\d{2})(\d{2})(\d{2})Z$")
_METAR_WIND = re.compile(r"^(\d{3}|VRB)(\d{2,3})(?:G(\d{2,3}))?(KT|MPS)$")
_METAR_VIS_SM = re.compile(r"^(?:(\d+)|(\d+)/(\d+))SM$")
_METAR_TEMP = re.compile(r"^(M?\d{2})/(M?\d{2})?$")
_METAR_CLOUD = re.compile(r"^(FEW|SCT|BKN|OVC|VV)(\d{3})")


def _metar_time_ms(day: int, hour: int, minute: int, reference: datetime) -> int:
    """The latest matching day/hour/minute not more than a day after ``reference``."""
    limit = reference + timedelta(days=1)
    year, month = limit.year, limit.month
    for _ in range(13):
        try:
            candidate = datetime(year, month, day, hour, minute, tzinfo=timezone.utc)
        except ValueError:
            candidate = None
        if candidate is not None and candidate <= limit:
            return int(candidate.timestamp() * 1000)
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    raise ValueError("METAR time does not fit the reference date")


def stamps_from_metar(
    metar: str,
    *,
    lat: float,
    lon: float,
    alt: float = 0.0,
    source: str = "metar",
    reference: Optional[Union[str, int, float, datetime]] = None,
    depth: Optional[int] = None,
    precision_m: Optional[float] = None,
) -> List[GobboStampRecord]:
    """STAMPs from one raw METAR airport weather report.

    A METAR names its station but not where the station is, so ``lat``,
    ``lon`` and ``alt`` (metres) give the place. It carries only day, hour and
    minute, so ``reference`` (default: now) supplies the month and year: the
    report is dated at the latest matching time not more than a day after it.

    One STAMP each for wind direction, wind speed, gust, visibility,
    temperature, dewpoint, altimeter setting and ceiling (the lowest broken or
    overcast layer, or vertical visibility), plus the raw report text. The
    subject is ``station:<ICAO>``. Remarks after ``RMK`` are not decoded.
    """
    tokens = metar.replace("=", " ").split()
    while tokens and tokens[0] in ("METAR", "SPECI"):
        tokens.pop(0)
    if len(tokens) < 2:
        raise ValueError("not a METAR report")
    station = tokens[0].upper()
    when = _METAR_TIME.match(tokens[1])
    if not re.fullmatch(r"[A-Z][A-Z0-9]{3}", station) or not when:
        raise ValueError("METAR must start with a station and a DDHHMMZ time")
    if reference is None:
        ref = datetime.now(timezone.utc)
    else:
        ref = datetime.fromtimestamp(time_to_ms(reference) / 1000, tz=timezone.utc)
    time_ms = _metar_time_ms(int(when[1]), int(when[2]), int(when[3]), ref)

    values: Dict[str, Any] = {}
    units: Dict[str, str] = {}

    def put(metric: str, value: Any, unit: Optional[str]) -> None:
        if metric not in values:
            values[metric] = value
            if unit:
                units[metric] = unit

    whole_miles = 0
    for token in tokens[2:]:
        if token == "RMK":
            break
        m = _METAR_WIND.match(token)
        if m:
            unit = "kt" if m[4] == "KT" else "m/s"
            if m[1] != "VRB":
                put("wind_direction", int(m[1]), "deg")
            put("wind_speed", int(m[2]), unit)
            if m[3]:
                put("wind_gust", int(m[3]), unit)
            continue
        if token.isdigit() and len(token) == 1:
            whole_miles = int(token)  # "1 1/2SM": whole part comes first
            continue
        m = _METAR_VIS_SM.match(token)
        if m:
            miles = float(m[1]) if m[1] else int(m[2]) / int(m[3])
            put("visibility", miles + (whole_miles if not m[1] else 0), "SM")
            continue
        if token == "CAVOK":
            put("visibility", 10000, "m")
            continue
        if re.fullmatch(r"\d{4}", token) and "wind_speed" in values:
            put("visibility", int(token), "m")
            continue
        m = _METAR_TEMP.match(token)
        if m:
            put("temperature", int(m[1].replace("M", "-")), "Cel")
            if m[2]:
                put("dewpoint", int(m[2].replace("M", "-")), "Cel")
            continue
        if re.fullmatch(r"A\d{4}", token):
            put("altimeter", int(token[1:]) / 100.0, "inHg")
            continue
        if re.fullmatch(r"Q\d{4}", token):
            put("altimeter", int(token[1:]), "hPa")
            continue
        m = _METAR_CLOUD.match(token)
        if m and m[1] in ("BKN", "OVC", "VV"):
            put("ceiling", int(m[2]) * 100, "ft")
    values["report"] = " ".join(tokens)

    out: List[GobboStampRecord] = []
    _mint(
        out, lat=lat, lon=lon, alt=alt, time_ms=time_ms,
        assignment=f"station:{station}", values=values, units=units, errors=None,
        source=source, depth=depth, precision_m=precision_m, created_at=None,
    )
    return out


# --------------------------------------------------------------------------
# Grids, model files, rasters and point clouds
# --------------------------------------------------------------------------


def _mint_one(
    out: List[GobboStampRecord],
    *,
    lat: float,
    lon: float,
    alt: float,
    time_ms: int,
    issued_ms: Optional[int],
    assignment: str,
    metric: str,
    value: float,
    unit: Optional[str],
    error: Optional[float],
    source: str,
    depth: Optional[int],
    precision_m: Optional[float],
) -> None:
    """One value as a STAMP, or as an E-STAMP when it is valid after ``issued_ms``."""
    if issued_ms is not None and time_ms > issued_ms:
        from gobbo.core.estamp import create_estamp

        out.append(
            create_estamp(
                lat=lat, lon=lon, alt=alt, valid_at=time_ms, issued_at=issued_ms,
                assignment=assignment, metric=metric, point=value, point_unit=unit,
                point_error=error, depth=depth, precision_m=precision_m, source=source,
            )
        )
        return
    out.append(
        create_stamp(
            lat=lat, lon=lon, alt=alt, temporal=time_ms, assignment=assignment,
            metric=metric, point=value, point_unit=unit, point_error=error,
            depth=depth, precision_m=precision_m, source=source,
            created_at=issued_ms if issued_ms is not None else time_ms,
        )
    )


def _check_room(count: int, max_stamps: Optional[int]) -> None:
    if max_stamps is not None and count > max_stamps:
        raise ValueError(
            f"this would make {count} STAMPs, more than max_stamps={max_stamps}; "
            "raise max_stamps, use a larger step, or pass max_stamps=None"
        )


def _plain_float(x: Any) -> float:
    """A NumPy number as a Python float that prints the way its own type does.

    A 32-bit 300.23645 stays 300.23645 instead of 300.2364501953125.
    """
    kind = getattr(getattr(x, "dtype", None), "kind", None)
    if kind == "f" and x.dtype.itemsize < 8:
        return float(str(x))
    return float(x)


def _wrap_lon(lon: float) -> float:
    return lon - 360.0 if lon > 180.0 else lon


def stamps_from_grid(
    lats: Sequence[float],
    lons: Sequence[float],
    values: Sequence[Sequence[Any]],
    *,
    time: Union[str, int, float, datetime],
    metric: str,
    source: str,
    unit: Optional[str] = None,
    error: Optional[float] = None,
    alt: float = 0.0,
    assignment: Optional[str] = None,
    issued_at: Optional[Union[str, int, float, datetime]] = None,
    step: int = 1,
    depth: Optional[int] = None,
    precision_m: Optional[float] = None,
    max_stamps: Optional[int] = 100_000,
) -> List[GobboStampRecord]:
    """One STAMP per cell of a latitude / longitude grid.

    ``values[i][j]`` is the value at ``lats[i]``, ``lons[j]``. Longitudes may
    run 0 to 360. Empty cells (``None`` or not-a-number) are skipped. ``step``
    keeps every Nth row and column. ``alt`` is the height of the whole grid in
    metres. When ``issued_at`` is given and ``time`` is later, each cell is
    minted as an E-STAMP (a forecast) instead of a STAMP.
    """
    if step < 1:
        raise ValueError("step must be 1 or more")
    time_ms = time_to_ms(time)
    issued_ms = time_to_ms(issued_at) if issued_at is not None else None
    rows = range(0, len(lats), step)
    cols = range(0, len(lons), step)
    _check_room(len(rows) * len(cols), max_stamps)
    subject = assignment or f"grid:{source}"
    out: List[GobboStampRecord] = []
    for i in rows:
        row = values[i]
        for j in cols:
            v = row[j]
            if v is None:
                continue
            v = float(v)
            if not math.isfinite(v):
                continue
            _mint_one(
                out, lat=float(lats[i]), lon=_wrap_lon(float(lons[j])), alt=alt,
                time_ms=time_ms, issued_ms=issued_ms, assignment=subject, metric=metric,
                value=v, unit=unit, error=error, source=source, depth=depth,
                precision_m=precision_m,
            )
    return out


_LAT_NAMES = ("latitude", "lat", "y")
_LON_NAMES = ("longitude", "lon", "x")
_VALID_TIME_NAMES = ("valid_time", "time")
_ISSUED_NAMES = ("time", "forecast_reference_time", "reference_time")


def _datetime64_ms(value: Any) -> int:
    import numpy as np

    return int(np.datetime64(value, "ms").astype("int64"))


def stamps_from_dataset(
    dataset: Any,
    *,
    source: str,
    variables: Optional[Sequence[str]] = None,
    time: Optional[Union[str, int, float, datetime]] = None,
    issued_at: Optional[Union[str, int, float, datetime]] = None,
    alt: float = 0.0,
    assignment: Optional[str] = None,
    step: int = 1,
    depth: Optional[int] = None,
    precision_m: Optional[float] = None,
    max_stamps: Optional[int] = 100_000,
) -> List[GobboStampRecord]:
    """STAMPs from a gridded dataset opened with xarray.

    This is the shape of weather model and satellite files: GRIB2 (GFS, HRRR,
    ECMWF open data, opened with the ``cfgrib`` engine) and NetCDF. Pass the
    result of ``xarray.open_dataset(...)``. Each variable on a one-dimensional
    latitude / longitude grid becomes one STAMP per cell, named by the
    variable, with its ``units`` attribute as the unit.

    Time comes from the dataset: a ``valid_time`` or ``time`` coordinate, one
    value or one per step. ``time`` overrides it for a dataset with none.
    When the dataset says when it was issued (a scalar ``time`` beside
    ``valid_time``, as GRIB files do), or ``issued_at`` is given, every value
    valid after that moment is an E-STAMP. Variables with other dimensions
    (levels, members) are refused: select one level first.
    ``alt`` is the height of the grid in metres.
    """
    import numpy as np

    if step < 1:
        raise ValueError("step must be 1 or more")
    coords = dataset.coords
    lat_name = next((n for n in _LAT_NAMES if n in coords), None)
    lon_name = next((n for n in _LON_NAMES if n in coords), None)
    if lat_name is None or lon_name is None:
        raise ValueError("dataset has no latitude / longitude coordinates")
    lats = np.asarray(coords[lat_name].values, dtype="float64")
    lons = np.asarray(coords[lon_name].values, dtype="float64")
    if lats.ndim != 1 or lons.ndim != 1:
        raise ValueError("latitude and longitude must each be one-dimensional")

    issued_ms = time_to_ms(issued_at) if issued_at is not None else None
    valid_name = next((n for n in _VALID_TIME_NAMES if n in coords), None)
    if issued_ms is None and valid_name == "valid_time":
        for name in _ISSUED_NAMES:
            if name in coords and np.asarray(coords[name].values).ndim == 0:
                issued_ms = _datetime64_ms(coords[name].values)
                break

    names = list(variables) if variables is not None else list(dataset.data_vars)
    subject = assignment or f"grid:{source}"
    rows = range(0, len(lats), step)
    cols = range(0, len(lons), step)
    out: List[GobboStampRecord] = []
    planned = 0
    for name in names:
        var = dataset[name]
        dims = list(var.dims)
        extra = [d for d in dims if d not in (lat_name, lon_name)]
        if lat_name not in dims or lon_name not in dims:
            if variables is not None:
                raise ValueError(f"variable {name!r} is not on the latitude / longitude grid")
            continue
        if len(extra) > 1:
            raise ValueError(
                f"variable {name!r} has extra dimensions {extra}; select one level or member first"
            )
        if extra:
            time_dim = extra[0]
            if time_dim not in coords or not np.issubdtype(
                np.asarray(coords[time_dim].values).dtype, np.datetime64
            ):
                # A step dimension whose valid time is a coordinate along it.
                if valid_name and list(coords[valid_name].dims) == [time_dim]:
                    step_times = [_datetime64_ms(t) for t in coords[valid_name].values]
                else:
                    raise ValueError(
                        f"variable {name!r} has dimension {time_dim!r} that is not a time; "
                        "select one level or member first"
                    )
            else:
                step_times = [_datetime64_ms(t) for t in coords[time_dim].values]
            data = np.asarray(var.transpose(time_dim, lat_name, lon_name).values)
        else:
            if time is not None:
                step_times = [time_to_ms(time)]
            elif valid_name and np.asarray(coords[valid_name].values).ndim == 0:
                step_times = [_datetime64_ms(coords[valid_name].values)]
            else:
                raise ValueError(f"variable {name!r} has no time; pass time=")
            data = np.asarray(var.transpose(lat_name, lon_name).values)[None]
        planned += len(step_times) * len(rows) * len(cols)
        _check_room(planned, max_stamps)
        unit = var.attrs.get("units") or None
        for k, time_ms in enumerate(step_times):
            for i in rows:
                for j in cols:
                    v = _plain_float(data[k, i, j])
                    if not math.isfinite(v):
                        continue
                    _mint_one(
                        out, lat=float(lats[i]), lon=_wrap_lon(float(lons[j])), alt=alt,
                        time_ms=time_ms, issued_ms=issued_ms, assignment=subject,
                        metric=str(name), value=v, unit=unit, error=None, source=source,
                        depth=depth, precision_m=precision_m,
                    )
    return out


def stamps_from_raster(
    path: Any,
    *,
    time: Union[str, int, float, datetime],
    metric: str,
    source: str,
    unit: Optional[str] = None,
    error: Optional[float] = None,
    band: int = 1,
    alt: float = 0.0,
    value_is_altitude: bool = False,
    assignment: Optional[str] = None,
    step: int = 1,
    depth: Optional[int] = None,
    precision_m: Optional[float] = None,
    max_stamps: Optional[int] = 100_000,
) -> List[GobboStampRecord]:
    """One STAMP per pixel of a GeoTIFF or other georeferenced raster.

    Needs ``rasterio`` (``pip install "gobbo[geospatial]"``). Each pixel of
    ``band`` becomes a STAMP at the centre of the pixel, moved from the
    raster's own map projection to latitude and longitude. No-data pixels are
    skipped. A raster does not say when it was measured, so ``time`` is
    required. For an elevation model pass ``value_is_altitude=True`` (values
    in metres) and each STAMP sits at its own height instead of at ``alt``.
    """
    try:
        import rasterio
        from rasterio.warp import transform as warp_transform
    except ImportError as exc:  # pragma: no cover - exercised without the extra
        raise ImportError('stamps_from_raster needs rasterio: pip install "gobbo[geospatial]"') from exc

    if step < 1:
        raise ValueError("step must be 1 or more")
    time_ms = time_to_ms(time)
    subject = assignment or f"raster:{source}"
    out: List[GobboStampRecord] = []
    with rasterio.open(path) as src:
        if src.crs is None:
            raise ValueError("raster has no coordinate reference system")
        import numpy as np

        band_data = src.read(band, masked=True)
        empty = np.ma.getmaskarray(band_data)
        data = np.ma.getdata(band_data)
        rows = list(range(0, src.height, step))
        cols = list(range(0, src.width, step))
        _check_room(len(rows) * len(cols), max_stamps)
        for i in rows:
            xs, ys = [], []
            for j in cols:
                x, y = src.xy(i, j)
                xs.append(x)
                ys.append(y)
            lons, lats = warp_transform(src.crs, "EPSG:4326", xs, ys)
            for n, j in enumerate(cols):
                if empty[i, j]:
                    continue
                v = _plain_float(data[i, j])
                if not math.isfinite(v):
                    continue
                _mint_one(
                    out, lat=float(lats[n]), lon=float(lons[n]),
                    alt=v if value_is_altitude else alt, time_ms=time_ms, issued_ms=None,
                    assignment=subject, metric=metric, value=v, unit=unit, error=error,
                    source=source, depth=depth, precision_m=precision_m,
                )
    return out


#: LAS point fields turned into STAMPs: field -> metric
LAS_METRICS = {"intensity": "intensity", "classification": "classification"}


def stamps_from_las(
    path: Any,
    *,
    time: Union[str, int, float, datetime],
    source: str,
    crs: Optional[Any] = None,
    metrics: Sequence[str] = ("intensity", "classification"),
    assignment: Optional[str] = None,
    step: int = 1,
    depth: Optional[int] = None,
    precision_m: Optional[float] = None,
    max_stamps: Optional[int] = 100_000,
) -> List[GobboStampRecord]:
    """STAMPs from a LAS / LAZ point cloud: one per value of each point.

    Needs ``laspy`` and ``pyproj`` (``pip install "gobbo[geospatial]"``). Each
    point is moved from the file's map projection to latitude, longitude and
    height, and becomes one STAMP per name in ``metrics`` (``intensity``,
    ``classification``) at that exact place. The projection is read from the
    file; pass ``crs`` (for example ``"EPSG:32655"``) when the file does not
    carry one. ``time`` is the time of the survey. ``step`` keeps every Nth
    point.
    """
    try:
        import laspy
        from pyproj import CRS, Transformer
    except ImportError as exc:  # pragma: no cover - exercised without the extra
        raise ImportError('stamps_from_las needs laspy and pyproj: pip install "gobbo[geospatial]"') from exc

    if step < 1:
        raise ValueError("step must be 1 or more")
    unknown = [m for m in metrics if m not in LAS_METRICS]
    if unknown:
        raise ValueError(f"unknown LAS metrics {unknown}; choose from {sorted(LAS_METRICS)}")
    las = laspy.read(path)
    file_crs = crs if crs is not None else las.header.parse_crs()
    if file_crs is None:
        raise ValueError("LAS file has no coordinate reference system; pass crs=")
    to_wgs84 = Transformer.from_crs(CRS.from_user_input(file_crs), "EPSG:4326", always_xy=True)
    index = range(0, len(las.x), step)
    _check_room(len(index) * len(metrics), max_stamps)
    time_ms = time_to_ms(time)
    subject = assignment or f"pointcloud:{source}"
    xs, ys, zs = las.x, las.y, las.z
    columns = {m: getattr(las, m) for m in metrics}
    out: List[GobboStampRecord] = []
    for i in index:
        lon, lat = to_wgs84.transform(float(xs[i]), float(ys[i]))
        for m in metrics:
            _mint_one(
                out, lat=lat, lon=lon, alt=float(zs[i]), time_ms=time_ms, issued_ms=None,
                assignment=subject, metric=LAS_METRICS[m], value=float(columns[m][i]),
                unit=None, error=None, source=source, depth=depth, precision_m=precision_m,
            )
    return out
