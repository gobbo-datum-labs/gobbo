# Gobbo STAMP for AI

Four pieces that let AI systems read, write and share STAMPs.

## 1. STAMP server for AI assistants

A Model Context Protocol (MCP) server. Any assistant that speaks MCP can use
the Gobbo 9D Voxel Datum and STAMP through it.

### Use the hosted server

Gobbo Datum Labs runs it for everyone, free and with no sign-in (one address
may send 120 requests a minute):

```
https://gobbo-stamp-mcp.vercel.app/mcp
```

Add that address as a remote MCP server (a "custom connector") in your
assistant. For an assistant that reads an MCP configuration file:

```json
{ "mcpServers": { "gobbo-stamp": { "type": "http", "url": "https://gobbo-stamp-mcp.vercel.app/mcp" } } }
```

### Or run your own

```sh
pip install "gobbo[mcp]"     # Python 3.10 or newer
gobbo-mcp                    # stdio, for desktop assistants
gobbo-mcp --http             # streamable HTTP on 127.0.0.1:8000/mcp
gobbo-mcp --http --host 0.0.0.0 --port 8080    # for hosting
```

```json
{ "mcpServers": { "gobbo-stamp": { "command": "gobbo-mcp" } } }
```

To host it behind any ASGI server, serve `gobbo.mcp_server:create_http_app`.
Each request stands alone (no session is kept), so it runs as a serverless
function or as any number of copies. It answers POST only and offers no event
stream. [`deploy/vercel/`](../deploy/vercel/) holds the files the hosted
server is deployed from, and `python tools/check_hosted_server.py [address]`
connects to a server as an assistant would.

### Tools

| Tool | What it does |
|---|---|
| `locate` | The Gobbo Voxel of a latitude and longitude (and a height, when one is stated): at the size the stated position error calls for (5 m is depth 26 everywhere), at a depth you name, or at depth 60 when no error is stated |
| `voxel_info` | Centre, edge length and parent of a Gobbo Voxel address |
| `make_stamp` | One STAMP as an exact record of the size line (`stampv:4`): its record ID, its fact ID and the written address of its Gobbo Voxel, and its STAMP vector on request |
| `score_forecast` | An E-STAMP scored against the STAMP that arrived (earlier line, `stampv:2`) |
| `vector_between` | Distance, Gobbo Azimuth and Gobbo Tilt between two places |
| `convert_to_stamps` | GeoJSON, CSV, ADS-B, GPX, KML or METAR text turned into STAMPs (earlier line, `stampv:2`) |
| `get_stamps` | Public STAMPs recorded around a place: live NOAA, NWS and FAA weather, each as a STAMP sentence. `forecast=true` returns E-STAMPs. `include_vector=true` adds each STAMP's vector |
| `find_similar_stamps` | The public STAMPs around a place that are most like a fact you describe, ranked by the STAMP vector |

Every tool is read-only. Only `get_stamps` and `find_similar_stamps` use the
network; they read the public STAMP collection at `GOBBO_API_URL` (default
`https://gobbodatumlabs.com`), with `GOBBO_API_KEY` if the host needs one.

#### `make_stamp` invents nothing

`make_stamp` writes the size line ([`spec/STAMP_LINE_4.md`](../spec/STAMP_LINE_4.md))
and fills in nothing the data does not state:

| You give | What the record holds |
|---|---|
| `lat`, `lon` | Degrees, both as numbers or both as text exactly as written (text keeps every digit) |
| `time` | UTC as written: `2026` is the whole year, `2026-12-19` the whole day, `2026-12-19T10:20:17.123Z` that millisecond. A Unix count needs `time_unit` (`s`, `ms`, `us`, `ns` or `fs`) |
| `assignment`, `metric`, `value` | The subject, what was measured (with its unit in the name, such as `ground_speed_kt`) and the value as written: `007` is not `7` |
| `source`, `fact_kind` | Who produced it, and `raw_measurement`, `derived_measurement`, `estimate`, `label` or `correction`. Both must be stated |
| `position_error_m` (only if stated) | The Gobbo Voxel is the size of that error: 5 m is depth 26, about 15 m, everywhere on Earth. Left out, the position is read as exact (depth 60) and the record says `"not stated"` |
| `alt_m` (only if stated) | Metres above the WGS84 ellipsoid. Left out, the record is the point on the ellipsoid and holds no height |
| `error` (only if stated) | The stated error of the value, in the value's unit |

The answer is the record with `stampId` (the record ID), `factId` (the same
for every producer of the same fact) and `address` (`gv1:<depth>:<pathInt>:<check>`).
A time with an offset such as `+10:00`, a Unix count with no unit, a position
error of zero or less, and a latitude or longitude out of range are refused.
The size line defines no sentence, so the answer has none.

### What `get_stamps` returns

```
At 3444444063742064@16 at 2026-12-18T04:00:00.000Z, awc_metar:metar:PGUM's pressure_msl_hpa of 1012.2 hPa, per NOAA AWC.
At 344444406374242033@18 at 2026-12-18T05:00:00.000Z, model:surface_gfs' temperature_2m_c will be 27.24 C, per NOAA NCEP.
```

- It looks in the 2 x 2 x 2 block of Gobbo Voxels nearest the place (depth 18,
  about 3.8 km, is the default and the widest; down to depth 26) and returns
  every public STAMP whose Gobbo Voxel is inside that block or contains it.
- By default: the newest STAMP per subject and metric from the last six
  hours. `forecast=true`: the next E-STAMP per subject and metric in the next
  24 hours. `start_time` and `end_time` pick another window of up to 48
  hours, within a week of now. `series=true` returns every STAMP in the
  window.
- A STAMP about a time still to come is told in the future tense, as an
  E-STAMP.
- The collection holds weather for places that are being refreshed. For any
  other place the answer is read from NOAA at the time of asking: airport
  weather reports within 50 NM, anywhere in the world (nearest airport first,
  each at its own Gobbo Voxel), or the hourly National Weather Service
  forecast in the United States. Such an answer carries `live: true` and a
  `note`, and its STAMPs are not recorded in the collection. A forecast
  outside the United States can still return nothing.
- Public means STAMPs minted by Gobbo Datum Labs from NOAA, NWS and FAA data.
  STAMPs contributed by a person's device are not in the public read. The
  place of a STAMP is its Gobbo Voxel; no other coordinates are returned.
- A call the server cannot use (a depth outside 18 to 26, a window that is
  too long) is refused with the reason, so the assistant can correct it.

### What `find_similar_stamps` returns

Describe a fact from any dataset (where, what was measured, and optionally
its value, unit, subject, source and time). The tool reads the public STAMPs
around the place exactly as `get_stamps` does, works out the
[STAMP vector](../spec/STAMP_VECTOR.md) of each at the time of asking, reads
it part by part beside the vector of your fact, and returns the closest
first:

```
find_similar_stamps(lat=13.4776, lon=144.7298, metric="temperature", value=28, unit="C")

score 0.67  At …@18 at 2026-12-18T03:00:00.000Z, awc_metar:metar:PGUM's temperature_2m_c of 29.4 C, per NOAA AWC.
            valueDifference 1.4, timeDifferenceS -1200, distanceM 0
```

- `score` is 0 to 1: how much of the wording of your metric, unit, text
  value, subject and source the STAMP also carries. The metric counts most,
  and a part you leave out is not counted. Equal scores come nearest in value
  first, then nearest in time.
- Place, time and value are read from the numbers of the two vectors.
  Wording is counted by the vector's own word rule before hashing, because
  two different words can land on the same number of a text block.
- Nothing is stored and no AI model is used: the vector of a STAMP is worked
  out from the STAMP each time. The same question over the same STAMPs always
  gives the same ranking, on any copy of the server.
- The vector is that of the STAMP as the public read serves it. The public
  read gives no latitude or longitude, so those places of the vector are
  zero and the Gobbo Voxel is the place.
- It matches shared words, not meanings: `wind_speed` finds
  `wind_speed_10m_kt` and `wind_gust_kt`, but not `breeze`.
- One call compares up to 200 STAMPs: those around one place in one time
  window. It does not search the whole collection at once.

## 2. Converters

```python
from gobbo.convert import stamps_from_adsb, stamps_from_csv, stamps_from_geojson

stamps = stamps_from_adsb(aircraft_json, source="adsb.lol")
stamps[0].sentence
# At …@30 at 2026-12-18T03:00:00.100Z, icao:a1b2c3's ground_speed of 452.3 kt, per adsb.lol.

stamps_from_geojson(doc, source="noaa.metar", time_property="obs",
                    units={"temperature": "Cel"}, errors={"temperature": 0.5})
stamps_from_csv(text, source="my.sensor", lat="lat", lon="lon", time="time")
```

One STAMP per value. The same input always gives the same `stamp_id`s.

| Format | Function | Needs |
| --- | --- | --- |
| GeoJSON points | `stamps_from_geojson` | nothing |
| CSV rows | `stamps_from_csv` | nothing |
| ADS-B `aircraft.json` | `stamps_from_adsb` | nothing |
| GPX tracks and waypoints (phones, watches) | `stamps_from_gpx` | nothing |
| KML placemarks and tracks | `stamps_from_kml` | nothing |
| METAR airport weather report | `stamps_from_metar` | nothing |
| Any latitude / longitude grid | `stamps_from_grid` | nothing |
| GRIB2 and NetCDF (GFS, HRRR, ECMWF, satellite) | `stamps_from_dataset` | `gobbo[grids]` |
| GeoTIFF and other rasters | `stamps_from_raster` | `gobbo[geospatial]` |
| LAS / LAZ point clouds | `stamps_from_las` | `gobbo[geospatial]` |

```python
import xarray as xr
from gobbo.convert import stamps_from_dataset, stamps_from_metar

# A forecast file becomes E-STAMPs: the file says when it was issued.
gfs = xr.open_dataset("gfs.t00z.pgrb2.0p25.f006", engine="cfgrib",
                      filter_by_keys={"typeOfLevel": "heightAboveGround", "level": 2})
forecast = stamps_from_dataset(gfs, source="noaa.gfs", alt=2.0, step=4)
forecast[0].sentence
# At …@30 at 2026-12-18T06:00:00.000Z, grid:noaa.gfs's t2m will be 300.4 K, per noaa.gfs, issued …

stamps_from_metar("PGUM 180254Z 07012G20KT 10SM BKN015 27/24 A2992",
                  lat=13.4834, lon=144.7960, alt=91.0, source="noaa.metar")
```

Grids, rasters and point clouds can be very large, so these converters stop
at `max_stamps` (100,000 by default) and take `step` to keep every Nth cell.
A grid or dataset valid after its `issued_at` is minted as E-STAMPs, ready
for `score_estamp` when the real STAMP arrives.

## 3. The STAMP vector

Every STAMP has one standard vector: 512 numbers worked out from all the data
of the STAMP (place, time, subject, metric, value, unit, ± error, position
error, source, fact kind). There is no model and no setting, so two developers
with the same STAMP data hold the same vector, bit for bit, in Python,
TypeScript, Rust, C, Go, Kotlin and Swift. The rule is
[`spec/STAMP_VECTOR.md`](../spec/STAMP_VECTOR.md) and every language is held
to `conformance/stamp-vector-vectors.json`.

```python
from gobbo import create_stamp, compare_stamp_vectors

a = create_stamp(lat=29.98, lon=-95.34, alt=30, depth=22, temporal=1752444000000,
                 assignment="callsign:GDL1", metric="ground_speed", point=452,
                 point_unit="kt", point_error=3, source="adsb.lol", created_at=1752444000123)
a.vector                      # 512 numbers, the same on every system
compare_stamp_vectors(a.vector, b.vector)
# identical, distance_m, delta_t_s, delta_point, same_fact_kind,
# assignment_similarity, metric_similarity, point_similarity, unit_similarity, source_similarity
```

Store the vector beside the STAMP in any vector database. Each part has a
fixed place (centre of the Gobbo Voxel, time, value, then the text parts), so
a search can weight place, time, subject or metric as it needs. The
`make_stamp` tool returns the vector of its record (`stampvec:2`, the same
layout with the time taken from the time cell) when `include_vector` is true.

Two more vectors are in `gobbo.meaning`:

```python
from gobbo.meaning import geometric_vector, meaning_vectors, stamp_vectors

geometric_vector(a, b)   # distance_m, gobbo_azimuth_deg, gobbo_tilt_deg, delta_t_s
meaning_vectors(stamps, embed)   # embed: list of sentences -> list of vectors
stamp_vectors(a, b, embed)       # geometry, both STAMP vectors compared, and the learned similarity
```

The geometric vector runs from the centre of one Gobbo Voxel to the centre of
the other. `meaning_vectors` is a learned embedding of the STAMP sentence by a
model you pass in. It can tell that "wind" and "breeze" are close, which the
STAMP vector does not, but two systems get the same one only when they use the
same model. This package does not ship or call a model.

## 4. Give-to-get: share without giving away where you are

```python
from gobbo.contribute import coarsen_stamp, prepare_contribution

shared = coarsen_stamp(stamp, min_edge_m=1000)   # a Gobbo Voxel about 1.9 km wide
batch = prepare_contribution(stamps, contributor="feeder:guam-01")
```

`coarsen_stamp` re-mints a STAMP at a coarser Gobbo Voxel. The shared STAMP
holds the coarse address and that voxel's centre; the original coordinates
are not in it. `prepare_contribution` does that for a batch and sets the
source of every STAMP to the contributor, so each sentence ends
`per feeder:guam-01` and the credit travels with the data. It returns a plain
dictionary; nothing is sent by this package.

Coarsening hides the place. It does not hide the subject: a STAMP about
`icao:a1b2c3` still names that aircraft. Choose the subject you share with
the same care as the depth.
