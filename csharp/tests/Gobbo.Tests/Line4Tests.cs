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
    /// <summary>The size line (spec/STAMP_LINE_4.md) against conformance/stamp-line-4-vectors.json.</summary>
    public class Line4Tests
    {
        private static readonly JsonElement P = Pack.Load("stamp-line-4-vectors.json");

        private static double? F(JsonElement o, string k) =>
            o.Has(k) ? BitConverter.Int64BitsToDouble(unchecked((long)ulong.Parse(o.Str(k), NumberStyles.HexNumber, CultureInfo.InvariantCulture))) : (double?)null;

        private static string? Bits(double? v) =>
            v.HasValue ? BitConverter.DoubleToInt64Bits(v.Value).ToString("x16", CultureInfo.InvariantCulture) : null;

        private static BigInteger Big(JsonElement o, string k) => BigInteger.Parse(o.Str(k), CultureInfo.InvariantCulture);

        private static bool Refused(JsonElement o) => o.TryGetProperty("refused", out JsonElement r) && r.GetBoolean();

        private static List<string> Strings(JsonElement a) => a.EnumerateArray().Select(e => e.GetString()!).ToList();

        private static string VectorSha(double[] vec)
        {
            var bytes = new byte[vec.Length * 8];
            for (int k = 0; k < vec.Length; k++)
            {
                System.Buffers.Binary.BinaryPrimitives.WriteInt64BigEndian(bytes.AsSpan(k * 8), BitConverter.DoubleToInt64Bits(vec[k]));
            }
            return Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(bytes)).ToLowerInvariant();
        }

        [Fact]
        public void DecimalAndSize()
        {
            Assert.Equal(Line4.StampLine4, P.Str("versionLine"));
            Assert.Equal(Line4.FactLine2, P.Str("factLine"));
            Assert.Equal(Line4.VectorLine2, P.Str("vectorLine"));
            int count = 0;
            foreach (JsonElement c in P.Items("decimal"))
            {
                if (Refused(c))
                {
                    Assert.Throws<GobboException>(() => Line4.DecimalFx(c.Str("text")));
                }
                else
                {
                    BigInteger fx = Line4.DecimalFx(c.Str("text"));
                    Assert.Equal(c.Str("fx"), fx.ToString(CultureInfo.InvariantCulture));
                    Assert.Equal(c.Str("float"), Bits(Line4.Float64FromFx(fx)));
                }
                count++;
            }
            Assert.True(count > 500);
            count = 0;
            foreach (JsonElement c in P.Items("size"))
            {
                Assert.Equal(c.Int("depth"), Line4.SizeDepth(Big(c, "rPm")));
                count++;
            }
            Assert.True(count > 100);
        }

        [Fact]
        public void Voxels()
        {
            int count = 0;
            foreach (JsonElement c in P.Items("voxelNumbers"))
            {
                Func<Voxel> run = () => Line4.VoxelForError(F(c, "lat")!.Value, F(c, "lon")!.Value, F(c, "alt"), F(c, "error"));
                if (Refused(c))
                {
                    Assert.Throws<GobboException>(() => run());
                }
                else
                {
                    Voxel v = run();
                    Assert.Equal(c.Str("pathInt"), v.PathInt.ToString(CultureInfo.InvariantCulture));
                    Assert.Equal(c.Int("depth"), v.Depth);
                }
                count++;
            }
            Assert.True(count > 500);
            count = 0;
            foreach (JsonElement c in P.Items("voxelText"))
            {
                Func<Voxel> run = () => Line4.VoxelForText(c.Str("lat"), c.Str("lon"), c.StrOrNull("alt"), c.StrOrNull("error"));
                if (Refused(c))
                {
                    Assert.Throws<GobboException>(() => run());
                }
                else
                {
                    Voxel v = run();
                    Assert.Equal(c.Str("pathInt"), v.PathInt.ToString(CultureInfo.InvariantCulture));
                    Assert.Equal(c.Int("depth"), v.Depth);
                }
                count++;
            }
            Assert.True(count > 500);
        }

        [Fact]
        public void Time()
        {
            int count = 0;
            foreach (JsonElement c in P.Items("time"))
            {
                if (Refused(c))
                {
                    Assert.Throws<GobboException>(() => Line4.ParseTimeCell(c.Str("text")));
                }
                else
                {
                    TimeCell t = Line4.ParseTimeCell(c.Str("text"));
                    Assert.Equal(c.Str("canonical"), t.Text);
                    Assert.Equal(c.Int("level"), t.Level);
                    Assert.Equal(c.Str("startFs"), t.StartFs.ToString(CultureInfo.InvariantCulture));
                    Assert.Equal(c.Str("endFs"), t.EndFs.ToString(CultureInfo.InvariantCulture));
                }
                count++;
            }
            Assert.True(count > 200);
            foreach (JsonElement c in P.Items("unix"))
            {
                Func<TimeCell> run = () => Line4.TimeCellFromUnix(Big(c, "count"), c.Str("unit"));
                if (Refused(c)) Assert.Throws<GobboException>(() => run());
                else Assert.Equal(c.Str("text"), run().Text);
            }
            foreach (JsonElement c in P.Items("timeContains"))
            {
                Assert.Equal(c.GetProperty("contains").GetBoolean(), Line4.TimeContains(c.Str("a"), c.Str("b")));
            }
        }

        [Fact]
        public void Stamps()
        {
            int count = 0;
            foreach (JsonElement c in P.Items("stamps"))
            {
                count++;
                JsonElement i = c.GetProperty("input");
                if (!long.TryParse(i.Str("createdAtMs"), NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out long cr))
                {
                    Assert.True(Refused(c));
                    continue;
                }
                var s = new Stamp4
                {
                    PathInt = Big(i, "pathInt"), Depth = i.Long("depth"), Temporal = i.Str("temporal"),
                    Assignment = i.Str("assignment"), Metric = i.Str("metric"), Point = i.Str("point"),
                    PointValue = i.StrOrNull("pointValue"), Lat = F(i, "lat"), Lon = F(i, "lon"), Alt = F(i, "alt"),
                    LatText = i.StrOrNull("latText"), LonText = i.StrOrNull("lonText"), AltText = i.StrOrNull("altText"),
                    PositionError = F(i, "positionError"), PointError = F(i, "pointError"),
                    FactKind = i.Str("factKind"), Source = i.Str("source"), CreatedAtMs = cr,
                };
                if (Refused(c))
                {
                    Assert.Throws<GobboException>(() => Line4.StampId(s));
                    Assert.Throws<GobboException>(() => Line4.StampVector4(s));
                }
                else
                {
                    Assert.Equal(c.Str("canonical"), Line4.CanonicalString(s));
                    Assert.Equal(c.Str("stampId"), Line4.StampId(s));
                    Assert.Equal(c.Str("factCanonical"), Line4.FactCanonicalString(s));
                    Assert.Equal(c.Str("factId"), Line4.FactId(s));
                    Assert.Equal(c.Str("vectorSha256"), VectorSha(Line4.StampVector4(s)));
                }
            }
            Assert.True(count > 300);
        }

        [Fact]
        public void Records()
        {
            int count = 0;
            foreach (JsonElement c in P.Items("records"))
            {
                count++;
                JsonElement i = c.GetProperty("input");
                Func<Record4> run = () => Line4.MakeRecord(new RecordInput4
                {
                    Time = i.Str("time"), Assignment = i.Str("assignment"), Metric = i.Str("metric"), Point = i.Str("point"),
                    Source = i.Str("source"), CreatedAtMs = long.Parse(i.Str("createdAtMs"), CultureInfo.InvariantCulture),
                    FactKind = i.Str("factKind"), Lat = F(i, "lat"), Lon = F(i, "lon"), Alt = F(i, "alt"),
                    LatText = i.StrOrNull("latText"), LonText = i.StrOrNull("lonText"), AltText = i.StrOrNull("altText"),
                    PositionError = F(i, "positionError"), PositionErrorText = i.StrOrNull("positionErrorText"),
                    PointError = F(i, "pointError"), PointValue = i.StrOrNull("pointValue"),
                });
                if (Refused(c))
                {
                    Assert.Throws<GobboException>(() => run());
                    continue;
                }
                Record4 r = run();
                Stamp4 s = r.Stamp;
                JsonElement w = c.GetProperty("record");
                Assert.Equal(w.Str("pathInt"), s.PathInt.ToString(CultureInfo.InvariantCulture));
                Assert.Equal(w.Long("depth"), s.Depth);
                Assert.Equal(w.Str("temporal"), s.Temporal);
                Assert.Equal(w.StrOrNull("lat"), Bits(s.Lat));
                Assert.Equal(w.StrOrNull("lon"), Bits(s.Lon));
                Assert.Equal(w.StrOrNull("alt"), Bits(s.Alt));
                Assert.Equal(w.StrOrNull("positionError"), Bits(s.PositionError));
                Assert.Equal(w.Str("stampId"), r.StampId);
                Assert.Equal(w.Str("factId"), r.FactId);
                Assert.Equal(w.Str("address"), r.Address);
                Assert.Equal(w.Str("vectorSha256"), VectorSha(Line4.StampVector4(s)));
            }
            Assert.True(count > 150);
        }

        [Fact]
        public void CompareAndTables()
        {
            int count = 0;
            foreach (JsonElement c in P.Items("compare"))
            {
                VoxelComparison got = Line4.CompareVoxels(Big(c, "pathA"), c.Long("depthA"), Big(c, "pathB"), c.Long("depthB"));
                Assert.Equal(c.Str("relation"), got.Relation);
                Assert.Equal(c.Str("centrePm"), got.CentrePm.ToString(CultureInfo.InvariantCulture));
                Assert.Equal(c.Str("edgeAPm"), got.EdgeAPm.ToString(CultureInfo.InvariantCulture));
                Assert.Equal(c.Str("edgeBPm"), got.EdgeBPm.ToString(CultureInfo.InvariantCulture));
                count++;
            }
            Assert.True(count > 300);
            count = 0;
            foreach (JsonElement c in P.Items("tables"))
            {
                count++;
                List<List<string>> rows = c.GetProperty("rows").EnumerateArray().Select(Strings).ToList();
                var roles = new TableRoles
                {
                    Lat = c.Str("lat"), Lon = c.Str("lon"), Time = c.Str("time"), Assignment = c.Str("assignment"),
                    Source = c.Str("source"), CreatedAtMs = long.Parse(c.Str("createdAtMs"), CultureInfo.InvariantCulture),
                    FactKind = c.Str("factKind"), Height = c.StrOrNull("height"), Error = c.StrOrNull("error"),
                    Metrics = c.Has("metrics") ? Strings(c.GetProperty("metrics")) : null,
                };
                Func<TableResult> run = () => Line4.RecordsFromTable(Strings(c.GetProperty("header")), rows, roles);
                if (Refused(c))
                {
                    Assert.Throws<GobboException>(() => run());
                    continue;
                }
                TableResult t = run();
                Assert.Equal(Strings(c.GetProperty("stampIds")), t.Records.Select(r => r.StampId).ToList());
                Assert.Equal(Strings(c.GetProperty("factIds")), t.Records.Select(r => r.FactId).ToList());
                Assert.Equal(Strings(c.GetProperty("addresses")), t.Records.Select(r => r.Address).ToList());
                Assert.Equal(c.GetProperty("refusedRows").EnumerateArray().Select(e => e.GetInt32()).ToList(), t.Refused.Select(r => r.Row).ToList());
            }
            Assert.True(count > 10);
        }

        [Fact]
        public void LettersAreKeptAsWritten()
        {
            Record4 Make(string point) => Line4.MakeRecord(new RecordInput4
            {
                Time = "2026-12-19", Assignment = "guam-1", Metric = "code", Point = point, Source = "sheet.csv",
                CreatedAtMs = 1797638400000, FactKind = "label", LatText = "13.4443", LonText = "144.7937",
            });
            string[] points = { "007", "7", "07", "7.0", "+7", " 7", "7e0", "caf\u00e9", "cafe\u0301" };
            Assert.Equal(9, points.Select(p => Make(p).FactId).Distinct().Count());
            Assert.Equal("007", Make("007").Stamp.Point);
            Assert.Throws<GobboException>(() => Make("\ud800"));
            Assert.Throws<GobboException>(() => Make("a\udc00b"));
            Assert.Equal("\ud83d\ude00", Make("\ud83d\ude00").Stamp.Point);
        }
    }
}
