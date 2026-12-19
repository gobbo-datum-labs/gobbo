// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

using System;
using System.Globalization;
using System.Numerics;
using System.Text.Json;
using Xunit;

namespace GobboDatumLabs.Tests
{
    /// <summary>The exactitude line (spec/STAMP_LINE_3.md) against conformance/stamp-line-3-vectors.json.</summary>
    public class Line3Tests
    {
        private static readonly JsonElement P = Pack.Load("stamp-line-3-vectors.json");

        private static double? F(JsonElement o, string k) =>
            o.Has(k) ? BitConverter.Int64BitsToDouble(unchecked((long)ulong.Parse(o.Str(k), NumberStyles.HexNumber, CultureInfo.InvariantCulture))) : (double?)null;

        private static BigInteger Big(JsonElement o, string k) => BigInteger.Parse(o.Str(k), CultureInfo.InvariantCulture);

        private static bool Refused(JsonElement o) => o.TryGetProperty("refused", out JsonElement r) && r.GetBoolean();

        [Fact]
        public void Containment()
        {
            Assert.Equal(Line3.StampLine3, P.Str("versionLine"));
            Assert.Equal(Line3.FactLine1, P.Str("factLine"));
            int count = 0;
            foreach (JsonElement c in P.Items("containment"))
            {
                Func<Voxel> run = () => Line3.VoxelForError(F(c, "lat")!.Value, F(c, "lon")!.Value, F(c, "alt")!.Value, F(c, "error"));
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
            Assert.True(count >= 1000);
        }

        [Fact]
        public void Time()
        {
            foreach (JsonElement c in P.Items("time"))
            {
                if (Refused(c)) Assert.Throws<GobboException>(() => Line3.TimeMsFromText(c.Str("text")));
                else Assert.Equal(c.Str("ms"), Line3.TimeMsFromText(c.Str("text")).ToString(CultureInfo.InvariantCulture));
            }
        }

        [Fact]
        public void Stamps()
        {
            foreach (JsonElement c in P.Items("stamps"))
            {
                JsonElement i = c.GetProperty("input");
                if (!long.TryParse(i.Str("temporalMs"), NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out long tm) ||
                    !long.TryParse(i.Str("createdAtMs"), NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out long cr))
                {
                    Assert.True(Refused(c));
                    continue;
                }
                var s = new Stamp3
                {
                    PathInt = Big(i, "pathInt"), Depth = i.Long("depth"), TemporalMs = tm,
                    Assignment = i.Str("assignment"), Metric = i.Str("metric"), Point = i.Str("point"),
                    PointValue = i.StrOrNull("pointValue"), Lat = F(i, "lat"), Lon = F(i, "lon"), Alt = F(i, "alt"),
                    LatText = i.StrOrNull("latText"), LonText = i.StrOrNull("lonText"), AltText = i.StrOrNull("altText"),
                    PositionError = F(i, "positionError"), PointError = F(i, "pointError"),
                    FactKind = i.Str("factKind"), Source = i.Str("source"), CreatedAtMs = cr,
                };
                if (Refused(c))
                {
                    Assert.Throws<GobboException>(() => Line3.StampId(s));
                }
                else
                {
                    Assert.Equal(c.Str("canonical"), Line3.CanonicalString(s));
                    Assert.Equal(c.Str("stampId"), Line3.StampId(s));
                    Assert.Equal(c.Str("factCanonical"), Line3.FactCanonicalString(s));
                    Assert.Equal(c.Str("factId"), Line3.FactId(s));
                    var bytes = new byte[512 * 8];
                    double[] vec = Line3.StampVector3(s);
                    for (int k = 0; k < vec.Length; k++)
                    {
                        System.Buffers.Binary.BinaryPrimitives.WriteInt64BigEndian(bytes.AsSpan(k * 8), BitConverter.DoubleToInt64Bits(vec[k]));
                    }
                    Assert.Equal(c.Str("vectorSha256"), Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(bytes)).ToLowerInvariant());
                }
            }
        }

        [Fact]
        public void AddressesAndContains()
        {
            JsonElement a = P.GetProperty("addresses");
            foreach (JsonElement c in a.Items("valid"))
            {
                Assert.Equal(c.Str("text"), Line3.FormatAddress(Big(c, "pathInt"), c.Long("depth")));
                Voxel v = Line3.ParseAddress(c.Str("text"));
                Assert.Equal(c.Str("pathInt"), v.PathInt.ToString(CultureInfo.InvariantCulture));
                Assert.Equal(c.Int("depth"), v.Depth);
            }
            foreach (JsonElement t in a.Items("invalid")) Assert.Throws<GobboException>(() => Line3.ParseAddress(t.GetString()!));
            foreach (JsonElement c in P.Items("contains"))
            {
                Assert.Equal(c.GetProperty("contains").GetBoolean(),
                    Line3.VoxelContains(Big(c, "pathA"), c.Long("depthA"), Big(c, "pathB"), c.Long("depthB")));
            }
        }
    }
}
