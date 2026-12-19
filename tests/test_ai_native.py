# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""Converters, give-to-get coarsening, meaning vectors and the assistant tools."""

import json
import math
import unittest

from gobbo import create_estamp, create_stamp
from gobbo.contribute import coarsen_stamp, depth_for_min_edge, prepare_contribution, voxel_edge_m
from gobbo.convert import stamps_from_adsb, stamps_from_csv, stamps_from_geojson, time_to_ms
from gobbo.meaning import cosine_similarity, geometric_vector, meaning_vectors, stamp_vectors
from gobbo import mcp_server

T = 1797562800000  # 2026-12-18T03:00:00Z

ADSB = {
    "now": 1797562800.5,
    "aircraft": [
        {
            "hex": "A1B2C3", "flight": "GDL1    ", "lat": 13.48, "lon": 144.79,
            "alt_baro": 35000, "alt_geom": 36100, "gs": 452.3, "track": 271.5,
            "baro_rate": -64, "squawk": "7700", "seen_pos": 0.4,
        },
        {"hex": "abc123", "alt_baro": "ground"},  # no position: skipped
    ],
}


class TimeTests(unittest.TestCase):
    def test_forms(self):
        self.assertEqual(time_to_ms("2026-12-18T03:00:00Z"), T)
        self.assertEqual(time_to_ms("2026-12-18T13:00:00+10:00"), T)
        self.assertEqual(time_to_ms("2026-12-18T03:00:00"), T)
        self.assertEqual(time_to_ms(1797562800), T)
        self.assertEqual(time_to_ms("1797562800000"), T)
        self.assertEqual(time_to_ms(T), T)


class ConverterTests(unittest.TestCase):
    def test_adsb(self):
        stamps = stamps_from_adsb(ADSB, source="adsb.lol")
        by_metric = {s.metric: s for s in stamps}
        self.assertEqual(
            set(by_metric),
            {"ground_speed", "track", "baro_altitude", "geometric_altitude",
             "vertical_rate", "squawk", "callsign"},
        )
        gs = by_metric["ground_speed"]
        self.assertEqual(gs.assignment, "icao:a1b2c3")
        self.assertEqual(gs.temporal_ms, 1797562800100)
        self.assertAlmostEqual(gs.alt, 36100 * 0.3048)
        self.assertTrue(gs.sentence.endswith("icao:a1b2c3's ground_speed of 452.3 kt, per adsb.lol."))
        self.assertEqual(by_metric["squawk"].point, "7700")
        self.assertEqual(by_metric["callsign"].point, "GDL1")

    def test_geojson(self):
        doc = {
            "type": "FeatureCollection",
            "features": [
                {"type": "Feature", "id": "PGUM",
                 "geometry": {"type": "Point", "coordinates": [144.79, 13.48, 91]},
                 "properties": {"temperature": 29.4, "obs": "2026-12-18T03:00:00Z", "note": None}},
                {"type": "Feature", "geometry": {"type": "LineString", "coordinates": []},
                 "properties": {"x": 1}},
            ],
        }
        stamps = stamps_from_geojson(
            doc, source="noaa.metar", time_property="obs", assignment="metar:PGUM",
            units={"temperature": "Cel"}, errors={"temperature": 0.5},
        )
        self.assertEqual(len(stamps), 1)
        self.assertTrue(
            stamps[0].sentence.endswith(
                "at 2026-12-18T03:00:00.000Z, metar:PGUM's temperature of 29.4 Cel ±0.5, per noaa.metar."
            )
        )
        self.assertEqual(stamps[0].alt, 91.0)

    def test_csv(self):
        text = "lat,lon,time,id,wind\n13.48,144.79,1797562800,PGUM,12\n,,,,\n"
        stamps = stamps_from_csv(text, source="test", assignment_column="id", units={"wind": "kt"})
        self.assertEqual(len(stamps), 1)
        self.assertTrue(stamps[0].sentence.endswith("PGUM's wind of 12 kt, per test."))

    def test_same_input_same_stamp_id(self):
        a = stamps_from_adsb(ADSB, source="adsb.lol")
        b = stamps_from_adsb(ADSB, source="adsb.lol")
        self.assertEqual([s.stamp_id for s in a], [s.stamp_id for s in b])


class ContributeTests(unittest.TestCase):
    def setUp(self):
        self.stamp = create_stamp(
            lat=13.4812345, lon=144.7912345, alt=91.0, temporal=T, assignment="phone:1",
            metric="turbulence_g", point=0.31, point_unit="g", point_error=0.02,
            source="phone", created_at=T,
        )

    def test_depth_for_min_edge(self):
        d = depth_for_min_edge(1000.0)
        self.assertGreaterEqual(voxel_edge_m(d), 1000.0)
        self.assertLess(voxel_edge_m(d + 1), 1000.0)

    def test_coarsen_hides_the_exact_place(self):
        coarse = coarsen_stamp(self.stamp, min_edge_m=1000.0)
        self.assertEqual(coarse.depth, depth_for_min_edge(1000.0))
        self.assertEqual(int(coarse.path_int), int(self.stamp.path_int) >> (3 * (self.stamp.depth - coarse.depth)))
        self.assertNotEqual((coarse.lat, coarse.lon, coarse.alt), (self.stamp.lat, self.stamp.lon, self.stamp.alt))
        self.assertNotEqual(coarse.stamp_id, self.stamp.stamp_id)
        self.assertAlmostEqual(coarse.position_error_m, voxel_edge_m(coarse.depth) * math.sqrt(3) / 2)
        self.assertEqual((coarse.point, coarse.point_unit, coarse.point_error), ("0.31", "g", 0.02))
        # Two different places in the same coarse voxel share one address and centre.
        other = create_stamp(
            lat=13.4812999, lon=144.7912999, alt=95.0, temporal=T, assignment="phone:1",
            metric="turbulence_g", point=0.31, point_unit="g", point_error=0.02,
            source="phone", created_at=T,
        )
        self.assertEqual(coarsen_stamp(other, min_edge_m=1000.0).stamp_id, coarse.stamp_id)

    def test_coarsen_keeps_estamp_future_tense(self):
        e = create_estamp(
            lat=13.48, lon=144.79, valid_at=T, issued_at=T - 3600000, assignment="a",
            metric="wind", point=12, point_unit="kt", source="gdl.forecast",
        )
        coarse = coarsen_stamp(e)
        self.assertIn("will be 12 kt", coarse.sentence)
        self.assertIn("issued 2026-12-18T02:00:00.000Z", coarse.sentence)

    def test_prepare_contribution_carries_credit(self):
        pack = prepare_contribution([self.stamp], contributor="feeder:guam-01")
        self.assertEqual(pack["contributor"], "feeder:guam-01")
        self.assertEqual(pack["licence"], "CC-BY-4.0")
        self.assertTrue(pack["stamps"][0]["sentence"].endswith("per feeder:guam-01."))
        with self.assertRaises(ValueError):
            prepare_contribution([self.stamp], contributor=" ")


class MeaningTests(unittest.TestCase):
    def test_vectors(self):
        a = create_stamp(lat=13.48, lon=144.79, temporal=T, assignment="a", metric="m", point=1, created_at=T)
        b = create_stamp(lat=13.49, lon=144.79, temporal=T + 2000, assignment="a", metric="m", point=2, created_at=T)
        g = geometric_vector(a, b)
        self.assertTrue(1000 < g["distance_m"] < 1200)
        self.assertEqual(g["delta_t_s"], 2.0)
        seen = []

        def embed(texts):
            seen.extend(texts)
            return [[1.0, 0.0], [0.0, 1.0]]

        both = stamp_vectors(a, b, embed)
        self.assertEqual(seen, [a.sentence, b.sentence])
        self.assertEqual(both["meaning"]["similarity"], 0.0)
        self.assertAlmostEqual(cosine_similarity([1, 1], [2, 2]), 1.0)
        with self.assertRaises(ValueError):
            meaning_vectors([a, b], lambda t: [[1.0]])


class AssistantToolTests(unittest.TestCase):
    """The tool functions behind the MCP server (no MCP SDK needed)."""

    def test_locate_and_voxel_info(self):
        v = mcp_server.locate(13.48, 144.79, depth=22)
        self.assertEqual(v["depth"], 22)
        self.assertEqual(len(v["pathOct"]), 22)
        info = mcp_server.voxel_info(v["pathInt"], 22)
        self.assertEqual(info["centre"], v["centre"])
        self.assertEqual(info["parent"]["depth"], 21)
        with self.assertRaises(ValueError):
            mcp_server.locate(0, 0, depth=10, precision_m=5)

    def test_locate_sizes_from_the_stated_error(self):
        # The size line: a 5 m error is depth 26 everywhere, the equator included.
        for lat, lon in ((0.0, 10.0), (0.0, 0.0), (13.48, 144.79), (-89.9, 179.9)):
            self.assertEqual(mcp_server.locate(lat, lon, precision_m=5)["depth"], 26)
        # No error stated: the position is read as exact.
        self.assertEqual(mcp_server.locate(13.48, 144.79)["depth"], 60)
        # No height stated: the point on the ellipsoid, not a made-up height.
        self.assertEqual(
            mcp_server.locate(13.48, 144.79, precision_m=5),
            mcp_server.locate(13.48, 144.79, 0.0, precision_m=5),
        )
        for bad in (0, -1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                mcp_server.locate(13.48, 144.79, precision_m=bad)

    #: The sample record of docs/PHONES.md, as the assistant tool is given it.
    PHONE = dict(
        lat=13.4443, lon=144.7937, alt_m=85, position_error_m=5, time="2026-12-19T10:20:17.123Z",
        assignment="phone:demo-1", metric="true_heading_deg", value="271.5", error=3,
        source="phone-guide", fact_kind="raw_measurement", created_at_ms=1797675617623,
    )

    def test_make_stamp_writes_the_size_line(self):
        s = mcp_server.make_stamp(**self.PHONE)
        self.assertEqual(s["stampLine"], "stampv:4")
        self.assertEqual(s["depth"], 26)
        self.assertEqual(s["temporal"], "2026-12-19T10:20:17.123")
        self.assertEqual(s["address"], "gv1:26:134924688922145116500449:50")
        self.assertEqual(s["stampId"], "44a1cebbc18b0f8a416fdfdd04b65ae9b05286a3473700cd91b666b537c7b0ad")
        self.assertEqual(s["factId"], "d089e1da89f23277c790afe5293d8edbf3e2c40665671f83967260a50bd85bf6")
        self.assertEqual(len(s["pathOct"]), 26)
        self.assertNotIn("vector", s)
        self.assertNotIn("sentence", s)
        # The same record through the library gives the same answer.
        from gobbo.core import line4

        direct = line4.make_record(
            time="2026-12-19T10:20:17.123", assignment="phone:demo-1", metric="true_heading_deg",
            point="271.5", source="phone-guide", created_at_ms=1797675617623, fact_kind="raw_measurement",
            lat=13.4443, lon=144.7937, alt=85.0, position_error=5.0, point_error=3.0,
        )
        self.assertEqual({k: s[k] for k in direct.to_dict()}, direct.to_dict())
        # A Unix count is read only with its unit.
        counted = mcp_server.make_stamp(**{**self.PHONE, "time": "1797675617123", "time_unit": "ms"})
        self.assertEqual(counted["stampId"], s["stampId"])
        # Made a second time: a new record, the same fact.
        later = mcp_server.make_stamp(**{**self.PHONE, "created_at_ms": 1797675699000})
        self.assertNotEqual(later["stampId"], s["stampId"])
        self.assertEqual(later["factId"], s["factId"])
        now = mcp_server.make_stamp(**{k: v for k, v in self.PHONE.items() if k != "created_at_ms"})
        self.assertEqual(now["factId"], s["factId"])

    def test_make_stamp_invents_nothing(self):
        stated = {k: v for k, v in self.PHONE.items() if k not in ("alt_m", "position_error_m", "error")}
        s = mcp_server.make_stamp(**stated)
        self.assertEqual(s["depth"], 60)
        self.assertEqual(s["positionError"], "not stated")
        for absent in ("alt", "altText", "pointError", "pointUnit"):
            self.assertNotIn(absent, s)
        # Letters stay letters: 007 is not 7, and a year is the whole year.
        a = mcp_server.make_stamp(**{**stated, "lat": "13.4443", "lon": "144.7937", "value": "007", "time": "2026"})
        b = mcp_server.make_stamp(**{**stated, "lat": "13.4443", "lon": "144.7937", "value": "7", "time": "2026"})
        self.assertEqual((a["point"], a["latText"], a["temporal"]), ("007", "13.4443", "2026"))
        self.assertNotEqual(a["factId"], b["factId"])
        # The source and the kind of fact are stated by the caller, never filled in.
        import inspect

        required = {
            name for name, p in inspect.signature(mcp_server.make_stamp).parameters.items()
            if p.default is inspect.Parameter.empty
        }
        self.assertEqual(required, {"lat", "lon", "time", "assignment", "metric", "value", "source", "fact_kind"})
        for change in (
            {"time": "2026-12-19T10:20:17+10:00"},      # not UTC as written
            {"time": "1797675617123"},                  # a count with no unit
            {"time": "1797675617123", "time_unit": "min"},
            {"fact_kind": "guess"},
            {"position_error_m": 0},
            {"position_error_m": -5},
            {"lat": "13.4443"},                         # letters and numbers mixed
            {"lat": 95.0},
            {"value": 7},                               # the value is passed as written
        ):
            with self.assertRaises(ValueError, msg=str(change)):
                mcp_server.make_stamp(**{**self.PHONE, **change})

    def test_make_stamp_vector(self):
        from gobbo.core import line4

        v1 = mcp_server.make_stamp(**self.PHONE, include_vector=True)
        v2 = mcp_server.make_stamp(**self.PHONE, include_vector=True)
        self.assertEqual(v1["vectorLine"], line4.VECTOR_LINE_2)
        self.assertEqual(len(v1["vector"]), 512)
        self.assertEqual(v1["vector"], v2["vector"])

    def test_score_forecast(self):
        r = mcp_server.score_forecast(
            13.48, 144.79, "2026-12-18T03:00:00Z", "2026-12-18T02:00:00Z", "callsign:GDL1",
            "ground_speed", 450, 452, unit="kt", forecast_error=5, observed_error=3,
            forecast_source="gdl.forecast", observed_source="adsb.lol",
        )
        self.assertEqual((r["error"], r["leadTimeS"], r["withinError"]), (2.0, 3600.0, True))
        self.assertIn("will be 450 kt ±5", r["estampSentence"])
        self.assertEqual(r["stampLine"], "stampv:2")

    def test_convert_and_vector(self):
        import json

        out = mcp_server.convert_to_stamps("adsb", json.dumps(ADSB), "adsb.lol", limit=3)
        self.assertEqual((out["count"], out["returned"]), (7, 3))
        self.assertEqual(out["stampLine"], "stampv:2")
        v = mcp_server.vector_between(13.48, 144.79, 13.49, 144.79)
        self.assertTrue(1000 < v["distanceM"] < 1200)
        with self.assertRaises(ValueError):
            mcp_server.convert_to_stamps("xml", "", "x")
        metar = mcp_server.convert_to_stamps(
            "metar", "PGUM 180254Z 07012KT 10SM FEW020 27/24 A2992", "noaa.metar",
            time="2026-12-18T03:00:00Z", lat=13.4834, lon=144.796, alt_m=91.0,
        )
        self.assertEqual(metar["count"], 7)
        with self.assertRaises(ValueError):
            mcp_server.convert_to_stamps("metar", "PGUM 180254Z 07012KT", "noaa.metar")

    def test_voxel_block(self):
        from gobbo.core.gobbo import gobbo_center_ecef_m, gobbo_from_lla, lla_to_ecef_display_m

        for lat, lon, alt in [(13.4839, 144.7971, 91.0), (40.6895, -74.1745, 5.0), (-33.9, 18.4, 0.0), (89.9, 0.0, 0.0)]:
            for depth in (18, 22, 26):
                block = mcp_server.voxel_block(lat, lon, alt, depth)
                self.assertEqual(len(block), 8)
                self.assertEqual(len(set(block)), 8)
                # The Gobbo Voxel that contains the place is first.
                self.assertEqual(block[0], int(gobbo_from_lla(lat, lon, alt, depth=depth)[0]))
                # Every Gobbo Voxel of the block is within one edge of the place on each axis,
                # and the place is no more than half an edge from the block's middle.
                edge = voxel_edge_m(depth)
                place = lla_to_ecef_display_m(lat, lon, alt)
                centres = [gobbo_center_ecef_m(p, depth) for p in block]
                for axis in range(3):
                    values = [c[axis] for c in centres]
                    self.assertAlmostEqual(max(values) - min(values), edge, delta=1e-3)
                    middle = (max(values) + min(values)) / 2
                    self.assertLessEqual(abs(place[axis] - middle), edge / 2 + 0.01)

    def _public_rows(self, own):
        base = {"pathOct": own, "depth": 18, "timeMs": T, "time": "2026-12-18T03:00:00.000Z",
                "factKind": "raw_measurement", "source": "NOAA AWC", "createdAtMs": T + 5000}
        return [
            {**base, "stampId": "aa", "assignment": "awc_metar:metar:PGUM", "metric": "temperature_2m_c",
             "point": 29.4, "pointUnit": "C"},
            {**base, "stampId": "bb", "assignment": "awc_metar:metar:PGUM", "metric": "dew_point_2m_c",
             "point": 24.0, "pointUnit": "C"},
            {**base, "stampId": "cc", "assignment": "awc_metar:metar:PGUM", "metric": "wind_speed_10m_kt",
             "point": 12, "pointUnit": "kt", "pointError": 1.5},
            {**base, "stampId": None, "pathOct": own[:16], "depth": 16, "timeMs": T - 3600000,
             "assignment": "model:surface_gfs", "metric": "temperature_2m_c", "point": 27.0, "pointUnit": "C",
             "factKind": "derived_measurement", "source": "NOAA NCEP"},
            {**base, "stampId": "dd", "assignment": "noaa_coops:water_level_tides:1630000:predictions",
             "metric": "tide_prediction_m", "point": "L", "pointNumber": 0.334, "pointValue": "L",
             "pointUnit": "m", "source": "NOAA CO-OPS"},
            # No createdAtMs: an older host. It has no vector and is not ranked.
            {"stampId": "ee", "pathOct": own, "depth": 18, "timeMs": T, "assignment": "awc_metar:metar:PGUM",
             "metric": "temperature_2m_c", "point": 1.0, "pointUnit": "C", "factKind": "raw_measurement",
             "source": "NOAA AWC"},
        ]

    def test_public_stamp_vector_is_the_vector_of_the_served_record(self):
        from gobbo.core.stamp_vector import build_stamp_vector, compare_stamp_vectors

        own = mcp_server.locate(13.4776, 144.7298, 25.0, depth=18)["pathOct"]
        rows = self._public_rows(own)
        wind = mcp_server.public_stamp_vector(rows[2])
        self.assertEqual(wind, build_stamp_vector(
            path_int=int(own, 8), depth=18, temporal=str(T), assignment="awc_metar:metar:PGUM",
            metric="wind_speed_10m_kt", point="12", source="NOAA AWC", created_at_ms=T + 5000,
            fact_kind="raw_measurement", point_unit="kt", point_error=1.5,
        ))
        self.assertEqual(len(wind), 512)
        self.assertEqual(wind[16:22], [0.0] * 6)  # the public read gives no latitude or longitude
        self.assertEqual(wind, mcp_server.public_stamp_vector(dict(rows[2])))
        # The number of the Point is kept beside its text.
        tide = mcp_server.public_stamp_vector(rows[4])
        self.assertEqual(tide[10:12], [1.0, 0.334])
        self.assertAlmostEqual(compare_stamp_vectors(tide, tide)["point_similarity"], 1.0)
        self.assertIsNone(mcp_server.public_stamp_vector(rows[5]))

    def test_get_stamps_can_carry_each_vector(self):
        from unittest import mock

        from gobbo.http_client import GobboClient

        place = (13.4776, 144.7298, 25.0)
        own = mcp_server.locate(*place, depth=18)["pathOct"]
        answer = {"ok": True, "stamps": self._public_rows(own)}
        with mock.patch.object(GobboClient, "get_public_stamps", return_value=answer) as read, \
                mock.patch.object(mcp_server, "_now_ms", return_value=T + 60000):
            out = mcp_server.get_stamps(*place, include_vector=True, limit=200)
            plain = mcp_server.get_stamps(*place)
        self.assertEqual(read.call_args_list[0].kwargs["limit"], 20)
        self.assertEqual(out["vectorVersion"], "stampvec:1")
        self.assertEqual([len(s.get("vector", [])) for s in out["stamps"]], [512, 512, 512, 512, 512, 0])
        self.assertEqual(out["stamps"][0]["vector"], mcp_server.public_stamp_vector(answer["stamps"][0]))
        self.assertNotIn("vectorVersion", plain)
        self.assertTrue(all("vector" not in s for s in plain["stamps"]))

    def test_find_similar_stamps_ranks_by_the_stamp_vector(self):
        from unittest import mock

        from gobbo.http_client import GobboClient

        place = (13.4776, 144.7298, 25.0)
        own = mcp_server.locate(*place, depth=18)["pathOct"]
        answer = {"ok": True, "t0": "a", "t1": "b", "stamps": self._public_rows(own)}

        def find(**kwargs):
            with mock.patch.object(GobboClient, "get_public_stamps", return_value=answer) as read, \
                    mock.patch.object(mcp_server, "_now_ms", return_value=T + 60000):
                out = mcp_server.find_similar_stamps(*place[:2], alt_m=place[2], **kwargs)
            return out, read

        out, read = find(metric="temperature", value=28, unit="C", time="2026-12-18T03:00:00Z")
        self.assertEqual(len(read.call_args.args[0]), 8)
        self.assertEqual(read.call_args.kwargs["limit"], 200)
        self.assertIsNone(read.call_args.kwargs["metric"])
        self.assertEqual(out["compared"], 6)
        # Both temperatures first (the one nearer in value leads), then the STAMPs that share only the unit.
        self.assertEqual([s["metric"] for s in out["stamps"]],
                         ["temperature_2m_c", "temperature_2m_c", "dew_point_2m_c"])
        first, second, third = out["stamps"]
        self.assertEqual(first["assignment"], "model:surface_gfs")
        self.assertEqual(first["similarity"]["valueDifference"], -1.0)
        self.assertEqual(first["similarity"]["timeDifferenceS"], -3600.0)
        self.assertAlmostEqual(second["similarity"]["valueDifference"], 1.4)
        self.assertEqual(second["similarity"]["distanceM"], 0.0)
        self.assertEqual(first["similarity"]["score"], second["similarity"]["score"])
        self.assertGreater(second["similarity"]["score"], third["similarity"]["score"])
        self.assertEqual(third["similarity"]["metric"], 0.0)
        self.assertEqual(third["similarity"]["unit"], 1.0)
        self.assertIn("sentence", first)
        self.assertNotIn("vector", first)
        self.assertIn("stampvec:1", out["method"])
        self.assertEqual(out["like"]["value"], 28.0)

        # The same question gives the same answer.
        again, _ = find(metric="temperature", value=28, unit="C", time="2026-12-18T03:00:00Z")
        self.assertEqual(out, again)

        # A part that is not given is not counted; the exact metric scores 1.
        exact, _ = find(metric="wind_speed_10m_kt")
        self.assertEqual(exact["stamps"][0]["metric"], "wind_speed_10m_kt")
        self.assertEqual(exact["stamps"][0]["similarity"]["score"], 1.0)
        self.assertNotIn("unit", exact["stamps"][0]["similarity"])
        self.assertNotIn("valueDifference", exact["stamps"][0]["similarity"])

        # A text value is matched as text; the subject and the source count when given.
        text, _ = find(metric="tide", value="L", source="NOAA CO-OPS", limit=1)
        self.assertEqual([s["stampId"] for s in text["stamps"]], ["dd"])
        self.assertEqual(text["stamps"][0]["similarity"]["value"], 1.0)
        self.assertEqual(text["stamps"][0]["similarity"]["source"], 1.0)

        nothing, _ = find(metric="breeze")
        self.assertEqual(nothing["stamps"], [])
        with self.assertRaises(ValueError):
            find(metric="  ")
        with self.assertRaises(ValueError):
            find(metric="temperature", depth=12)

    def test_get_stamps_reads_the_public_collection(self):
        from unittest import mock

        from gobbo.http_client import GobboClient

        place = (13.4776, 144.7298, 25.0)
        own = mcp_server.locate(*place, depth=18)["pathOct"]
        answer = {
            "ok": True,
            "t0": "2026-12-17T22:00:00.000Z",
            "t1": "2026-12-18T04:00:00.000Z",
            "stamps": [
                {"stampId": "aa", "pathOct": own, "depth": 18, "timeMs": T, "time": "2026-12-18T03:00:00.000Z",
                 "assignment": "awc_metar:metar:PGUM", "metric": "temperature_c", "point": 29.4,
                 "pointUnit": "C", "factKind": "raw_measurement", "source": "NOAA AWC"},
                {"stampId": "bb", "pathOct": own[:16], "depth": 16, "timeMs": T + 3600000,
                 "time": "2026-12-18T04:00:00.000Z", "assignment": "open_meteo_surface:surface_gfs",
                 "metric": "wind_speed_10m_kt", "point": 17, "pointUnit": "kt", "factKind": "estimate",
                 "source": "NOAA NCEP"},
                {"stampId": None, "pathOct": own, "depth": 18, "timeMs": T, "time": "2026-12-18T03:00:00.000Z",
                 "assignment": "awc_metar:metar:PGUM", "metric": "sky_cover", "point": "BKN",
                 "pointUnit": None, "factKind": "raw_measurement", "source": "NOAA AWC"},
            ],
        }
        with mock.patch.object(GobboClient, "get_public_stamps", return_value=answer) as read, \
                mock.patch.object(mcp_server, "_now_ms", return_value=T + 60000):
            out = mcp_server.get_stamps(*place, metric="temperature_c", start_time="2026-12-17T22:00:00Z", limit=999)
        voxels = read.call_args.args[0]
        self.assertEqual(len(voxels), 8)
        self.assertEqual(voxels[0], own)
        self.assertTrue(all(len(v) == 18 and set(v) <= set("01234567") for v in voxels))
        self.assertEqual(
            read.call_args.kwargs,
            {"kind": "observed", "t0_ms": T - 5 * 3600000, "t1_ms": None, "metric": "temperature_c",
             "series": False, "limit": 200},
        )
        self.assertEqual(out["count"], 3)
        self.assertEqual(out["place"]["pathOct"], own)
        self.assertEqual(out["searched"]["voxels"], voxels)
        first, second, third = out["stamps"]
        self.assertEqual(
            first["sentence"],
            f"At {own}@18 at 2026-12-18T03:00:00.000Z, awc_metar:metar:PGUM's temperature_c of 29.4 C, per NOAA AWC.",
        )
        self.assertEqual(first["kind"], "STAMP")
        self.assertEqual(first["voxel"]["centre"], {k: round(v, 6 if k != "altM" else 1) for k, v in out["place"]["centre"].items()})
        self.assertEqual(second["kind"], "E-STAMP")
        self.assertEqual(
            second["sentence"],
            f"At {own[:16]}@16 at 2026-12-18T04:00:00.000Z, open_meteo_surface:surface_gfs' wind_speed_10m_kt will be 17 kt, per NOAA NCEP.",
        )
        self.assertNotIn("stampId", third)
        self.assertIn("sky_cover of BKN, per NOAA AWC.", third["sentence"])
        self.assertIn("NOAA", out["attribution"])

    def test_get_stamps_tells_a_time_still_to_come_in_the_future_tense(self):
        from unittest import mock

        from gobbo.http_client import GobboClient

        place = (40.6895, -74.1745, 5.0)
        own = mcp_server.locate(*place, depth=18)["pathOct"]

        def hourly(time_ms, iso):
            return {"stampId": "cc", "pathOct": own, "depth": 18, "timeMs": time_ms, "time": iso,
                    "assignment": "nws_api:hourly", "metric": "temperature_2m_c", "point": 4,
                    "pointUnit": "C", "factKind": "derived_measurement", "source": "NOAA NWS"}

        answer = {
            "ok": True,
            "live": True,
            "note": "Read from NOAA at the time of asking.",
            "stamps": [hourly(T, "2026-12-18T03:00:00.000Z"), hourly(T + 3600000, "2026-12-18T04:00:00.000Z")],
        }
        with mock.patch.object(GobboClient, "get_public_stamps", return_value=answer), \
                mock.patch.object(mcp_server, "_now_ms", return_value=T + 60000):
            out = mcp_server.get_stamps(*place)
        now, later = out["stamps"]
        self.assertEqual(now["kind"], "STAMP")
        self.assertIn("temperature_2m_c of 4 C, per NOAA NWS.", now["sentence"])
        self.assertEqual(later["kind"], "E-STAMP")
        self.assertIn("temperature_2m_c will be 4 C, per NOAA NWS.", later["sentence"])
        self.assertIs(out["live"], True)
        self.assertEqual(out["note"], "Read from NOAA at the time of asking.")

        with mock.patch.object(GobboClient, "get_public_stamps", return_value={"stamps": answer["stamps"]}), \
                mock.patch.object(mcp_server, "_now_ms", return_value=T + 2 * 3600000):
            out = mcp_server.get_stamps(*place)
        self.assertEqual([s["kind"] for s in out["stamps"]], ["STAMP", "STAMP"])
        self.assertNotIn("live", out)
        self.assertNotIn("note", out)

    def test_get_stamps_forecast_and_limits(self):
        from unittest import mock

        from gobbo.http_client import GobboClient

        with mock.patch.object(GobboClient, "get_public_stamps", return_value={"stamps": []}) as read:
            out = mcp_server.get_stamps(13.48, 144.79, depth=22, forecast=True, series=True)
        self.assertEqual(read.call_args.kwargs["kind"], "forecast")
        self.assertTrue(read.call_args.kwargs["series"])
        self.assertEqual((out["kind"], out["count"], out["stamps"]), ("forecast", 0, []))
        for depth in (17, 27):
            with self.assertRaises(ValueError):
                mcp_server.get_stamps(13.48, 144.79, depth=depth)

        class Busy(Exception):
            response = type("R", (), {"status_code": 429})()

        with mock.patch.object(GobboClient, "get_public_stamps", side_effect=Busy()):
            with self.assertRaises(RuntimeError) as caught:
                mcp_server.get_stamps(13.48, 144.79)
        self.assertIn("busy", str(caught.exception))

    def test_public_read_request(self):
        from gobbo.http_client import GobboClient

        calls = []

        class Session:
            def get(self, url, params=None, headers=None, timeout=None):
                calls.append((url, params, headers))
                return type("R", (), {"raise_for_status": lambda self: None, "json": lambda self: {"ok": True}})()

            def close(self):
                pass

        client = GobboClient(base_url="https://example.test/", session=Session())
        self.assertEqual(
            client.get_public_stamps(["3447", " 3446 "], kind="forecast", t0_ms=1, t1_ms=2, metric="m", series=True, limit=5),
            {"ok": True},
        )
        url, params, headers = calls[0]
        self.assertEqual(url, "https://example.test/api/stamps/public")
        self.assertEqual(
            params,
            {"voxels": "3447,3446", "kind": "forecast", "t0": 1, "t1": 2, "metric": "m", "series": "1", "limit": 5},
        )
        self.assertNotIn("Authorization", headers)
        client.get_public_stamps(["3447"])
        self.assertEqual(calls[1][1], {"voxels": "3447", "kind": "observed"})
        with self.assertRaises(ValueError):
            client.get_public_stamps([" "])

    def test_http_app_answers_an_assistant(self):
        try:
            import mcp.server.mcpserver  # noqa: F401
            from starlette.testclient import TestClient
        except (ImportError, RuntimeError):
            self.skipTest("MCP SDK not installed")
        headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
        with TestClient(mcp_server.create_http_app(), base_url="https://gobbodatumlabs.com") as http:
            card = http.get("/")
            self.assertEqual(card.status_code, 200)
            self.assertEqual(card.json()["endpoint"], "/mcp")
            self.assertEqual(len(card.json()["tools"]), 8)
            # No session is kept, so there is no event stream to hold open.
            stream = http.get("/mcp", headers={"Accept": "text/event-stream"})
            self.assertEqual(stream.status_code, 405)
            self.assertEqual(stream.headers["allow"], "POST")
            hello = http.post("/mcp", headers=headers, json={
                "jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                           "clientInfo": {"name": "test", "version": "1"}},
            })
            self.assertEqual(hello.status_code, 200, hello.text)
            self.assertEqual(hello.json()["result"]["serverInfo"]["name"], "gobbo-stamp")
            # No session is kept: a tool call stands alone.
            self.assertNotIn("mcp-session-id", {k.lower() for k in hello.headers})
            call = http.post("/mcp", headers=headers, json={
                "jsonrpc": "2.0", "id": 2, "method": "tools/call",
                "params": {"name": "locate", "arguments": {"lat": 13.48, "lon": 144.79, "depth": 22}},
            })
            self.assertEqual(call.status_code, 200, call.text)
            result = call.json()["result"]
            self.assertFalse(result.get("isError", False))
            self.assertEqual(json.loads(result["content"][0]["text"])["depth"], 22)
            listed = http.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
            self.assertEqual(len(listed.json()["result"]["tools"]), 8)
            # The value of a fact may be a number or text.
            from unittest import mock

            from gobbo.http_client import GobboClient

            own = mcp_server.locate(13.4776, 144.7298, 25.0, depth=18)["pathOct"]
            with mock.patch.object(GobboClient, "get_public_stamps", return_value={"stamps": self._public_rows(own)}):
                for value in (28, "28", 28.5):
                    found = http.post("/mcp", headers=headers, json={
                        "jsonrpc": "2.0", "id": 5, "method": "tools/call",
                        "params": {"name": "find_similar_stamps", "arguments": {
                            "lat": 13.4776, "lon": 144.7298, "alt_m": 25, "metric": "temperature", "value": value}},
                    }).json()["result"]
                    self.assertFalse(found.get("isError", False), found)
                    self.assertEqual(json.loads(found["content"][0]["text"])["stamps"][0]["metric"], "temperature_2m_c")
            # A call the tool cannot use is refused with the reason, so the assistant can correct it.
            refused = http.post("/mcp", headers=headers, json={
                "jsonrpc": "2.0", "id": 4, "method": "tools/call",
                "params": {"name": "get_stamps", "arguments": {"lat": 13.48, "lon": 144.79, "depth": 12}},
            }).json()["result"]
            self.assertTrue(refused["isError"])
            self.assertIn("depth must be 18 to 26", refused["content"][0]["text"])

    def test_http_app_limits_one_address(self):
        try:
            import mcp.server.mcpserver  # noqa: F401
            from starlette.testclient import TestClient
        except (ImportError, RuntimeError):
            self.skipTest("MCP SDK not installed")
        headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
        ask = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        app = mcp_server.create_http_app(requests_per_minute=3, address_header="X-Real-IP")
        with TestClient(app, base_url="https://gobbodatumlabs.com") as http:
            one = {**headers, "x-real-ip": "203.0.113.7"}
            answers = [http.post("/mcp", headers=one, json=ask) for _ in range(8)]
            self.assertEqual(answers[0].status_code, 200)
            # Eight requests span at most two minutes, so at most six are let through.
            refused = [a for a in answers if a.status_code == 429]
            self.assertGreaterEqual(len(refused), 2)
            self.assertEqual({a.status_code for a in answers}, {200, 429})
            self.assertTrue(1 <= int(refused[0].headers["retry-after"]) <= 60)
            # The page about the server is not counted.
            self.assertEqual(http.get("/", headers=one).status_code, 200)

    def test_door_counts_each_address_by_the_minute(self):
        door = mcp_server._Door(None, requests_per_minute=2, address_header="X-Real-IP")
        one = {"headers": [(b"x-real-ip", b"203.0.113.7, 10.0.0.1")], "client": ("10.0.0.9", 1)}
        other = {"headers": [], "client": ("203.0.113.8", 1)}
        self.assertEqual([door._over_limit(one, 120.0 + i) for i in range(3)], [False, False, True])
        self.assertFalse(door._over_limit(other, 125.0))   # its own count, by connection address
        self.assertTrue(door._over_limit(one, 179.9))      # still the same minute
        self.assertFalse(door._over_limit(one, 180.0))     # a new minute starts the count again

    def test_server_lists_tools_when_sdk_installed(self):
        try:
            import mcp.server.mcpserver  # noqa: F401
        except ImportError:
            self.skipTest("MCP SDK not installed")
        import asyncio

        server = mcp_server.build_server()
        names = [t.name for t in asyncio.run(server.list_tools())]
        self.assertEqual(
            names,
            ["locate", "voxel_info", "make_stamp", "score_forecast", "vector_between",
             "convert_to_stamps", "get_stamps", "find_similar_stamps"],
        )


if __name__ == "__main__":
    unittest.main()
