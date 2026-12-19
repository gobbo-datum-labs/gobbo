// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Numerics;
using System.Text.Json;
using Xunit;

namespace GobboDatumLabs.Tests
{
    /// <summary>Runs the STAMP level of the shared conformance pack in ../conformance.</summary>
    public class ConformanceTests
    {
        private static CanonicalStampInput Canonical(JsonElement o) => new CanonicalStampInput
        {
            PathOct = o.StrOrNull("pathOct"), PathInt = o.Str("pathInt"), Depth = o.Long("depth"),
            TemporalMs = o.Long("temporalMs"), Assignment = o.Str("assignment"), Metric = o.Str("metric"),
            Point = o.Str("point"), PointValue = o.StrOrNull("pointValue"),
            Lat = o.NumOrNull("lat"), Lon = o.NumOrNull("lon"), Alt = o.NumOrNull("alt"),
            Source = o.Str("source"), CreatedAtMs = o.Long("createdAtMs"),
        };

        [Fact]
        public void StampCanonicalV2()
        {
            JsonElement p = Pack.Load("stamp-canonical-v2-vectors.json");
            int count = 0;
            foreach (JsonElement c in p.Items("cases"))
            {
                CanonicalStampInput input = Canonical(c.GetProperty("input"));
                Assert.Equal(c.Str("canonical"), Gobbo.ToCanonicalStringV2(input));
                Assert.Equal(c.Str("stampId"), Gobbo.StampIdV2(input));
                count++;
            }
            Assert.True(count > 0);
            foreach (JsonElement c in p.Items("nfcPairs"))
            {
                string a = Gobbo.StampIdV2(Canonical(c.GetProperty("inputNfc")));
                Assert.Equal(a, Gobbo.StampIdV2(Canonical(c.GetProperty("inputNfd"))));
                Assert.Equal(c.Str("stampId"), a);
            }
            foreach (JsonElement c in p.Items("rejected"))
            {
                Assert.Throws<GobboException>(() => Gobbo.ToCanonicalStringV2(Canonical(c.GetProperty("input"))));
            }
            int numbers = 0;
            foreach (JsonElement c in p.Items("jsNumberString"))
            {
                double v = double.Parse(c.Str("valueRepr"), NumberStyles.Float, CultureInfo.InvariantCulture);
                Assert.Equal(c.Str("expected"), Gobbo.JsNumberString(v));
                numbers++;
            }
            Assert.True(numbers > 0);
        }

        private static SentenceInput Sentence(JsonElement o) => new SentenceInput
        {
            PathOct = o.StrOrNull("pathOct"), PathInt = o.StrOrNull("pathInt"), Depth = o.Long("depth"),
            Time = o.Str("time"), Assignment = o.Str("assignment"), Metric = o.Str("metric"), Point = o.Str("point"),
            PointUnit = o.StrOrNull("pointUnit"), PointError = o.NumOrNull("pointError"), Source = o.StrOrNull("source"),
            Tense = o.StrOrNull("tense") switch
            {
                null or "present" => Tense.Present,
                "future" => Tense.Future,
                _ => throw new GobboException("bad tense"),
            },
            IssuedAt = o.StrOrNull("issuedAt"),
        };

        [Fact]
        public void StampSentence()
        {
            JsonElement p = Pack.Load("stamp-sentence-vectors.json");
            int count = 0;
            foreach (JsonElement c in p.Items("cases"))
            {
                Assert.Equal(c.Str("sentence"), Gobbo.BuildStampSentence(Sentence(c.GetProperty("input"))));
                count++;
            }
            Assert.True(count > 0);
            foreach (JsonElement c in p.Items("rejected"))
            {
                Assert.Throws<GobboException>(() => Gobbo.BuildStampSentence(Sentence(c.GetProperty("input"))));
            }
        }

        private static ScorableStamp Scorable(JsonElement o) => new ScorableStamp
        {
            StampId = o.Str("stampId"), PathInt = o.Str("pathInt"), Depth = o.Int("depth"),
            TemporalMs = o.Long("temporalMs"), Assignment = o.Str("assignment"), Metric = o.Str("metric"),
            Point = o.Str("point"), PointUnit = o.StrOrNull("pointUnit"), PointError = o.NumOrNull("pointError"),
            Source = o.Str("source"), CreatedAtMs = o.Long("createdAtMs"),
            IssuedAtMs = o.Has("issuedAtMs") ? o.Long("issuedAtMs") : (long?)null, FactKind = o.Str("factKind"),
        };

        private static string? F(double? x) => x.HasValue ? Gobbo.JsNumberString(x.Value) : null;

        [Fact]
        public void EStampScore()
        {
            JsonElement p = Pack.Load("estamp-score-vectors.json");
            int count = 0;
            foreach (JsonElement c in p.Items("cases"))
            {
                long tolerance = c.Has("timeToleranceMs") ? c.Long("timeToleranceMs") : 0;
                EStampScore r = Gobbo.ScoreEStamp(Scorable(c.GetProperty("estamp")), Scorable(c.GetProperty("observed")), tolerance);
                JsonElement e = c.GetProperty("expected");
                Assert.Equal(e.StrOrNull("error"), F(r.Error));
                Assert.Equal(e.StrOrNull("absError"), F(r.AbsError));
                Assert.Equal(e.StrOrNull("leadTimeS"), F(r.LeadTimeS));
                Assert.Equal(e.StrOrNull("combinedSigma"), F(r.CombinedSigma));
                Assert.Equal(e.StrOrNull("z"), F(r.Z));
                Assert.Equal(e.Has("withinError") ? e.GetProperty("withinError").GetBoolean() : (bool?)null, r.WithinError);
                Assert.Equal(e.Str("commonPathInt"), r.CommonPathInt);
                Assert.Equal(e.Int("commonDepth"), r.CommonDepth);
                Assert.Equal(e.Str("sentence"), r.Sentence);
                count++;
            }
            Assert.True(count > 0);
            foreach (JsonElement c in p.Items("rejected"))
            {
                long tolerance = c.Has("timeToleranceMs") ? c.Long("timeToleranceMs") : 0;
                Assert.Throws<GobboException>(() =>
                    Gobbo.ScoreEStamp(Scorable(c.GetProperty("estamp")), Scorable(c.GetProperty("observed")), tolerance));
            }
        }

        // -- Datum level --------------------------------------------------------

        private static readonly string[] Axes = { "x", "y", "z" };

        [Fact]
        public void DatumGoldenVectors()
        {
            JsonElement p = Pack.Load("gobbo-golden-vectors.json");
            Assert.Equal("gobbo:v1", p.Str("datumId"));
            Assert.Equal(2, p.Int("identityEpoch"));
            int points = 0;
            foreach (JsonElement pt in p.Items("points"))
            {
                points++;
                double lat = pt.Num("lat"), lon = pt.Num("lon"), alt = pt.Num("alt");

                double[] e = GobboDatum.LlaToEcef(lat, lon, alt);
                double[] g = GobboDatum.EcefToGobbo(e[0], e[1], e[2]);
                for (int i = 0; i < 3; i++)
                {
                    Assert.Equal(pt.GetProperty("ecef").Str(Axes[i]), Pack.Fixed(e[i], 6));
                    Assert.Equal(pt.GetProperty("gobbo").Str("g" + Axes[i]), Pack.Fixed(g[i], 6));
                }

                EcefPm pm = GobboDatum.LlaToEcefPm(lat, lon, alt);
                JsonElement want = pt.GetProperty("ecefPm");
                Assert.Equal(want.Str("x"), pm.X.ToString());
                Assert.Equal(want.Str("y"), pm.Y.ToString());
                Assert.Equal(want.Str("z"), pm.Z.ToString());

                if (pt.Has("fxTrace"))
                {
                    JsonElement tr = pt.GetProperty("fxTrace");
                    BigInteger la = GobboDatum.Float64ToFx(lat), lo = GobboDatum.Float64ToFx(lon), al = GobboDatum.Float64ToFx(alt);
                    Assert.Equal(tr.Str("latFx"), la.ToString());
                    Assert.Equal(tr.Str("lonFx"), lo.ToString());
                    Assert.Equal(tr.Str("altFx"), al.ToString());
                    EcefFxTrace t = GobboDatum.LlaToEcefFxTrace(la, lo, al);
                    var got = new Dictionary<string, BigInteger>
                    {
                        ["phiFx"] = t.PhiFx, ["lambdaFx"] = t.LambdaFx, ["sinPhiFx"] = t.SinPhiFx, ["cosPhiFx"] = t.CosPhiFx,
                        ["sinLambdaFx"] = t.SinLambdaFx, ["cosLambdaFx"] = t.CosLambdaFx, ["wFx"] = t.WFx, ["nFx"] = t.NFx,
                        ["nReducedFx"] = t.NReducedFx, ["xFx"] = t.XFx, ["yFx"] = t.YFx, ["zFx"] = t.ZFx,
                    };
                    foreach (KeyValuePair<string, BigInteger> kv in got) Assert.Equal(tr.Str(kv.Key), kv.Value.ToString());
                }

                var exact = new EcefPm(BigInteger.Parse(want.Str("x")), BigInteger.Parse(want.Str("y")), BigInteger.Parse(want.Str("z")));
                foreach (JsonElement v in pt.Items("voxels"))
                {
                    int depth = v.Int("depth");
                    Voxel r = GobboDatum.ComputeGobbo(lat, lon, alt, depth);
                    Assert.Equal(depth, r.Depth);
                    Assert.Equal(v.Str("pathInt"), r.PathInt.ToString());
                    Assert.Equal(v.Str("pathOct"), r.PathOct);
                    Assert.Equal(r.PathInt, GobboDatum.PathOctToPathInt(v.Str("pathOct")));
                    Assert.Equal(r.PathInt, GobboDatum.PathIntFromEcefPm(exact, depth));
                    BoundsPm b = GobboDatum.VoxelBoundsPm(r.PathInt, depth);
                    EcefPm c = GobboDatum.VoxelCenterEcefPm(r.PathInt, depth);
                    BigInteger[] centre = { c.X, c.Y, c.Z };
                    for (int i = 0; i < 3; i++)
                    {
                        Assert.Equal(v.GetProperty("minGPm").Str(Axes[i]), b.Min[i].ToString());
                        Assert.Equal(v.GetProperty("maxGPm").Str(Axes[i]), b.Max[i].ToString());
                        Assert.Equal(v.GetProperty("centerEcefPm").Str(Axes[i]), centre[i].ToString());
                    }
                }

                foreach (JsonElement b in pt.Items("boundsX"))
                {
                    int depth = b.Int("depth");
                    Voxel r = GobboDatum.ComputeGobbo(lat, lon, alt, depth);
                    double[] m = GobboDatum.VoxelBoundsM(r.PathInt, depth);
                    Assert.Equal(b.Str("minGx"), Pack.Fixed(m[0], 3));
                    Assert.Equal(b.Str("maxGx"), Pack.Fixed(m[1], 3));
                }

                GhnBasis basis = GobboDatum.GhnBasisFromEcef(e[0], e[1], e[2]);
                var frame = new Dictionary<string, IReadOnlyList<double>>
                {
                    ["north"] = basis.North, ["east"] = basis.East, ["down"] = basis.Down,
                };
                foreach (KeyValuePair<string, IReadOnlyList<double>> kv in frame)
                {
                    for (int i = 0; i < 3; i++)
                    {
                        Assert.Equal(pt.GetProperty("ghn").GetProperty(kv.Key).Str(Axes[i]), Pack.Fixed(kv.Value[i], 12));
                    }
                }

                foreach (JsonElement c in pt.Items("sphereInVoxel"))
                {
                    Assert.Equal(c.Int("depth"), GobboDatum.ComputeGobboHigh(lat, lon, alt, c.Num("radiusM")).Depth);
                }
            }
            Assert.True(points >= 6);

            foreach (JsonElement t in p.Items("twoTd"))
            {
                TwoTd r = GobboDatum.EcefOffsetToTwoTd(t.Num("dx"), t.Num("dy"), t.Num("dz"));
                Assert.Equal(t.Str("traverseDeg"), Pack.Fixed(r.TraverseDeg, 9));
                Assert.Equal(t.Str("tiltDeg"), Pack.Fixed(r.TiltDeg, 9));
                Assert.Equal(t.Str("distanceM"), Pack.Fixed(r.DistanceM, 6));
            }

            foreach (JsonElement c in p.Items("stampHash"))
            {
                var input = new CanonicalV1Input
                {
                    PathOct = c.StrOrNull("pathOct"), PathInt = c.Str("pathInt"), Depth = c.Long("depth"),
                    Temporal = c.Str("temporal"), Assignment = c.Str("assignment"), Metric = c.Str("metric"),
                    Point = c.Str("point"), PointValue = c.StrOrNull("pointValue"),
                    Lat = c.NumOrNull("lat"), Lon = c.NumOrNull("lon"), Alt = c.NumOrNull("alt"),
                    Source = c.Str("source"), CreatedAtMs = c.Long("createdAt"),
                };
                Assert.Equal(c.Str("canonical"), GobboDatum.ToCanonicalStringV1(input));
                Assert.Equal(c.Str("stampId"), GobboDatum.StampIdV1(input));
            }
        }

        [Fact]
        public void SegmentTraverse()
        {
            int count = 0;
            foreach (JsonElement c in Pack.Load("segment-traverse-golden.json").Items("cases"))
            {
                double[] Xyz(string k) => c.Items(k).Select(v => v.GetDouble()).ToArray();
                string[] got = GobboDatum.TraverseVoxelsBetweenEcef(Xyz("start"), Xyz("end"), c.Int("depth"))
                    .Select(v => v.ToString()).ToArray();
                string[] want = c.Items("path_ints").Select(v => v.GetString()!).ToArray();
                Assert.Equal(want, got);
                count++;
            }
            Assert.True(count > 0);
        }

        // -- The STAMP vector ---------------------------------------------------

        private static StampVectorInput Vector(JsonElement o) => new StampVectorInput
        {
            PathInt = o.Str("pathInt"), Depth = o.Long("depth"), Temporal = o.Str("temporal"),
            Assignment = o.Str("assignment"), Metric = o.Str("metric"), Point = o.Str("point"),
            PointValue = o.StrOrNull("pointValue"), Lat = o.NumOrNull("lat"), Lon = o.NumOrNull("lon"), Alt = o.NumOrNull("alt"),
            Source = o.StrOrNull("source"), CreatedAtMs = o.Long("createdAt"), PointUnit = o.StrOrNull("pointUnit"),
            PointError = o.NumOrNull("pointError"), PositionErrorM = o.NumOrNull("positionErrorM"),
            FactKind = o.Str("factKind"),
        };

        private static long[] Bits(double[] v) => v.Select(BitConverter.DoubleToInt64Bits).ToArray();
        private static long[] Bits(JsonElement a) => a.EnumerateArray().Select(v => BitConverter.DoubleToInt64Bits(v.GetDouble())).ToArray();

        [Fact]
        public void StampVectorPack()
        {
            JsonElement p = Pack.Load("stamp-vector-vectors.json");
            Assert.Equal(StampVector.Version, p.Str("version"));
            Assert.Equal(StampVector.Length, p.Int("length"));
            int count = 0;
            foreach (JsonElement c in p.Items("cases"))
            {
                Assert.Equal(Bits(c.GetProperty("vector")), Bits(StampVector.Build(Vector(c.GetProperty("input")))));
                count++;
            }
            Assert.True(count >= 40);
            foreach (JsonElement c in p.Items("nfcPairs"))
            {
                long[] want = Bits(c.GetProperty("vector"));
                Assert.Equal(want, Bits(StampVector.Build(Vector(c.GetProperty("inputNfc")))));
                Assert.Equal(want, Bits(StampVector.Build(Vector(c.GetProperty("inputNfd")))));
            }
            foreach (JsonElement c in p.Items("rejected"))
            {
                Assert.Throws<GobboException>(() => StampVector.Build(Vector(c.GetProperty("input"))));
            }
        }
    }
}
