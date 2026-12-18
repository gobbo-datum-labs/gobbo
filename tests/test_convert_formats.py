# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""Converters for GPX, KML, METAR, grids, model datasets, rasters and point clouds."""

import os
import tempfile
import unittest

from gobbo.convert import (
    stamps_from_dataset,
    stamps_from_gpx,
    stamps_from_grid,
    stamps_from_kml,
    stamps_from_las,
    stamps_from_metar,
    stamps_from_raster,
)

T = 1797562800000  # 2026-12-18T03:00:00Z
H = 3600 * 1000

GPX = """<?xml version="1.0"?>
<gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1"
     xmlns:gpxtpx="http://www.garmin.com/xmlschemas/TrackPointExtension/v1">
  <wpt lat="13.50" lon="144.80"><time>2026-12-18T03:00:00Z</time><name>Ramp</name></wpt>
  <trk><name>Morning run</name><trkseg>
    <trkpt lat="13.48" lon="144.79"><ele>12.5</ele><time>2026-12-18T03:00:00Z</time>
      <extensions><gpxtpx:TrackPointExtension><gpxtpx:hr>142</gpxtpx:hr>
      </gpxtpx:TrackPointExtension></extensions></trkpt>
    <trkpt lat="13.49" lon="144.79"><time>2026-12-18T03:00:10Z</time></trkpt>
    <trkpt lat="13.50" lon="144.79"><ele>14</ele></trkpt>
  </trkseg></trk>
</gpx>"""

KML = """<?xml version="1.0"?>
<kml xmlns="http://www.opengis.net/kml/2.2" xmlns:gx="http://www.google.com/kml/ext/2.2">
 <Document>
  <Placemark><name>Buoy 7</name><TimeStamp><when>2026-12-18T03:00:00Z</when></TimeStamp>
   <ExtendedData><Data name="wave_height"><value>1.8</value></Data></ExtendedData>
   <Point><coordinates>144.79,13.48,0</coordinates></Point></Placemark>
  <Placemark><name>No time</name><Point><coordinates>144.80,13.50</coordinates></Point></Placemark>
  <Placemark><name>Flight</name><gx:Track>
   <when>2026-12-18T03:00:00Z</when><when>2026-12-18T03:00:05Z</when>
   <gx:coord>144.79 13.48 900</gx:coord><gx:coord>144.80 13.48 910</gx:coord>
  </gx:Track></Placemark>
 </Document>
</kml>"""


def by_metric(stamps):
    return {s.metric: s for s in stamps}


class GpxKmlTests(unittest.TestCase):
    def test_gpx(self):
        stamps = stamps_from_gpx(GPX, source="my.watch")
        self.assertEqual(
            [(s.assignment, s.metric, s.point) for s in stamps],
            [
                ("Ramp", "fix", "waypoint"),
                ("Morning run", "elevation", "12.5"),
                ("Morning run", "heart_rate", "142"),
                ("Morning run", "fix", "track"),
            ],
        )
        self.assertEqual(stamps[1].temporal_ms, T)
        self.assertEqual(stamps[3].temporal_ms, T + 10000)
        self.assertIn("elevation of 12.5 m, per my.watch.", stamps[1].sentence)
        self.assertEqual(stamps, stamps_from_gpx(GPX, source="my.watch"))

    def test_kml(self):
        stamps = stamps_from_kml(KML, source="buoys")
        self.assertEqual(
            [(s.assignment, s.metric, s.point) for s in stamps],
            [("Buoy 7", "wave_height", "1.8"), ("Flight", "fix", "track"), ("Flight", "fix", "track")],
        )
        self.assertEqual(stamps[2].temporal_ms, T + 5000)
        with_time = stamps_from_kml(KML, source="buoys", time="2026-12-18T03:00:00Z")
        self.assertEqual(len(with_time), 4)


class MetarTests(unittest.TestCase):
    def test_us_report(self):
        stamps = by_metric(
            stamps_from_metar(
                "METAR PGUM 180254Z 07012G20KT 1 1/2SM -RA BKN015 OVC030 27/M02 A2992 RMK AO2 SLP132",
                lat=13.4834, lon=144.7960, alt=91.0, source="noaa.metar",
                reference="2026-12-18T03:00:00Z",
            )
        )
        self.assertEqual(stamps["wind_speed"].temporal_ms, T - 6 * 60000)
        self.assertEqual(stamps["wind_speed"].assignment, "station:PGUM")
        got = {m: (s.point, s.point_unit) for m, s in stamps.items() if m != "report"}
        self.assertEqual(
            got,
            {
                "wind_direction": ("70", "deg"),
                "wind_speed": ("12", "kt"),
                "wind_gust": ("20", "kt"),
                "visibility": ("1.5", "SM"),
                "ceiling": ("1500", "ft"),
                "temperature": ("27", "Cel"),
                "dewpoint": ("-2", "Cel"),
                "altimeter": ("29.92", "inHg"),
            },
        )
        self.assertTrue(stamps["report"].point.startswith("PGUM 180254Z"))

    def test_metric_report_and_month_rollover(self):
        stamps = by_metric(
            stamps_from_metar(
                "EGLL 302350Z VRB03KT 9999 SCT040 M01/M03 Q1013",
                lat=51.4775, lon=-0.4614, reference="2026-12-01T00:30:00Z",
            )
        )
        # Day 30 seen on 1 December is 30 November.
        self.assertEqual(stamps["temperature"].temporal_ms, 1796082600000)
        self.assertNotIn("wind_direction", stamps)
        self.assertNotIn("ceiling", stamps)
        self.assertEqual((stamps["visibility"].point, stamps["visibility"].point_unit), ("9999", "m"))
        self.assertEqual((stamps["altimeter"].point, stamps["altimeter"].point_unit), ("1013", "hPa"))

    def test_rejects_other_text(self):
        with self.assertRaises(ValueError):
            stamps_from_metar("hello world", lat=0, lon=0)


class GridTests(unittest.TestCase):
    LATS = [13.0, 13.5, 14.0]
    LONS = [144.0, 144.5, 215.0]
    VALUES = [[1.0, 2.0, 3.0], [4.0, None, float("nan")], [7.0, 8.0, 9.0]]

    def test_observed_grid(self):
        stamps = stamps_from_grid(
            self.LATS, self.LONS, self.VALUES, time=T, metric="reflectivity",
            source="noaa.mrms", unit="dBZ", error=1.0, alt=3000.0,
        )
        self.assertEqual(len(stamps), 7)
        self.assertTrue(all(s.fact_kind != "estimate" for s in stamps))
        self.assertIn("reflectivity of 1 dBZ ±1, per noaa.mrms.", stamps[0].sentence)
        self.assertEqual(stamps[2].lon, -145.0)
        thin = stamps_from_grid(self.LATS, self.LONS, self.VALUES, time=T, metric="r", source="s", step=2)
        self.assertEqual([s.point for s in thin], ["1", "3", "7", "9"])

    def test_forecast_grid_is_estamps(self):
        stamps = stamps_from_grid(
            self.LATS, self.LONS, self.VALUES, time=T + 6 * H, issued_at=T,
            metric="temperature", source="noaa.gfs", unit="K",
        )
        self.assertTrue(all(s.fact_kind == "estimate" for s in stamps))
        self.assertEqual(stamps[0].issued_at_ms, T)
        self.assertIn("temperature will be 1 K", stamps[0].sentence)

    def test_limit(self):
        with self.assertRaises(ValueError):
            stamps_from_grid(self.LATS, self.LONS, self.VALUES, time=T, metric="r", source="s", max_stamps=5)


class DatasetTests(unittest.TestCase):
    def setUp(self):
        try:
            import numpy as np
            import xarray as xr
        except ImportError:
            self.skipTest("xarray not installed")
        self.np, self.xr = np, xr

    def test_grib_shaped_forecast(self):
        np, xr = self.np, self.xr
        ds = xr.Dataset(
            {"t2m": (("latitude", "longitude"), np.array([[300.0, 301.0], [np.nan, 303.0]]), {"units": "K"})},
            coords={
                "latitude": [14.0, 13.0],
                "longitude": [144.0, 145.0],
                "time": np.datetime64("2026-12-18T03:00:00"),
                "valid_time": np.datetime64("2026-12-18T09:00:00"),
            },
        )
        stamps = stamps_from_dataset(ds, source="noaa.gfs", alt=2.0)
        self.assertEqual(len(stamps), 3)
        s = stamps[0]
        self.assertEqual((s.metric, s.point, s.point_unit, s.fact_kind), ("t2m", "300", "K", "estimate"))
        self.assertEqual((s.temporal_ms, s.issued_at_ms), (T + 6 * H, T))

    def test_netcdf_time_series_is_observed(self):
        np, xr = self.np, self.xr
        ds = xr.Dataset(
            {
                "sst": (("time", "lat", "lon"), np.arange(8.0).reshape(2, 2, 2), {"units": "Cel"}),
                "crs": ((), 0),
            },
            coords={
                "time": np.array(["2026-12-18T03:00:00", "2026-12-18T04:00:00"], dtype="datetime64[ns]"),
                "lat": [13.0, 14.0],
                "lon": [144.0, 145.0],
            },
        )
        stamps = stamps_from_dataset(ds, source="noaa.oisst")
        self.assertEqual(len(stamps), 8)
        self.assertEqual(sorted({s.temporal_ms for s in stamps}), [T, T + H])
        self.assertTrue(all(s.fact_kind != "estimate" for s in stamps))
        future = stamps_from_dataset(ds, source="model", issued_at=T)
        self.assertEqual([s.fact_kind == "estimate" for s in future], [False] * 4 + [True] * 4)

    def test_refuses_levels(self):
        np, xr = self.np, self.xr
        ds = xr.Dataset(
            {"t": (("isobaricInhPa", "latitude", "longitude"), np.zeros((2, 2, 2)))},
            coords={"isobaricInhPa": [850, 500], "latitude": [13.0, 14.0], "longitude": [144.0, 145.0]},
        )
        with self.assertRaises(ValueError):
            stamps_from_dataset(ds, source="x", time=T)
        one = stamps_from_dataset(ds.sel(isobaricInhPa=500), source="x", time=T)
        self.assertEqual(len(one), 4)


class RasterTests(unittest.TestCase):
    def test_geotiff(self):
        try:
            import numpy as np
            import rasterio
            from rasterio.transform import from_origin
        except ImportError:
            self.skipTest("rasterio not installed")
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "dem.tif")
            data = np.array([[10.0, 20.0], [-9999.0, 40.0]], dtype="float32")
            with rasterio.open(
                path, "w", driver="GTiff", height=2, width=2, count=1, dtype="float32",
                crs="EPSG:32655", transform=from_origin(260000.0, 1492000.0, 30.0, 30.0), nodata=-9999.0,
            ) as dst:
                dst.write(data, 1)
            stamps = stamps_from_raster(
                path, time=T, metric="elevation", unit="m", source="usgs.3dep", value_is_altitude=True,
            )
        self.assertEqual([s.point for s in stamps], ["10", "20", "40"])
        self.assertAlmostEqual(stamps[0].lat, 13.4857, places=3)
        self.assertAlmostEqual(stamps[0].lon, 144.7829, places=3)
        self.assertEqual(stamps[1].alt, 20.0)


class LasTests(unittest.TestCase):
    def test_point_cloud(self):
        try:
            import laspy
            import numpy as np
            import pyproj  # noqa: F401
        except ImportError:
            self.skipTest("laspy or pyproj not installed")
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "scan.las")
            header = laspy.LasHeader(point_format=3, version="1.2")
            header.scales = np.array([0.01, 0.01, 0.01])
            las = laspy.LasData(header)
            las.x = np.array([260015.0, 260045.0, 260075.0])
            las.y = np.array([1491985.0, 1491985.0, 1491985.0])
            las.z = np.array([5.0, 6.0, 7.0])
            las.intensity = np.array([100, 200, 300])
            las.classification = np.array([2, 2, 6])
            las.write(path)
            with self.assertRaises(ValueError):
                stamps_from_las(path, time=T, source="survey")
            stamps = stamps_from_las(path, time=T, source="survey", crs="EPSG:32655")
            thin = stamps_from_las(path, time=T, source="survey", crs="EPSG:32655", step=2, metrics=["intensity"])
        self.assertEqual(len(stamps), 6)
        self.assertEqual((stamps[0].metric, stamps[0].point), ("intensity", "100"))
        self.assertEqual((stamps[5].metric, stamps[5].point, stamps[5].alt), ("classification", "6", 7.0))
        self.assertAlmostEqual(stamps[0].lat, 13.4857, places=3)
        self.assertEqual([s.point for s in thin], ["100", "300"])


if __name__ == "__main__":
    unittest.main()
