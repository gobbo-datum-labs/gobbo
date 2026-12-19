// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

using System;
using System.Globalization;
using System.Linq;
using System.Numerics;
using System.Text.Json;
using Xunit;

namespace GobboDatumLabs.Tests
{
    /// <summary>Directions by whole numbers (spec/DIRECTIONS.md) against conformance/direction-vectors.json.</summary>
    public class DirectionsTests
    {
        private static readonly JsonElement P = Pack.Load("direction-vectors.json");

        private static BigInteger Big(JsonElement c, string k) => BigInteger.Parse(c.Str(k), CultureInfo.InvariantCulture);

        private static BigInteger[] Three(JsonElement c, string k) =>
            c.Items(k).Select(v => BigInteger.Parse(v.GetString()!, CultureInfo.InvariantCulture)).ToArray();

        private static string Texts(JsonElement c, string k) => string.Join("|", c.Items(k).Select(v => v.GetString()));

        private static string Texts(params BigInteger[] v) =>
            string.Join("|", v.Select(x => x.ToString(CultureInfo.InvariantCulture)));

        private static double? Bits(JsonElement c, string k) =>
            c.Has(k)
                ? BitConverter.Int64BitsToDouble(unchecked((long)ulong.Parse(c.Str(k), NumberStyles.HexNumber, CultureInfo.InvariantCulture)))
                : (double?)null;

        /// <summary>Every case of a section: the stated answer, or a refusal with nothing in its place.</summary>
        private static void Check(string section, Func<JsonElement, string> want, Func<JsonElement, string> run)
        {
            int n = 0;
            foreach (JsonElement c in P.Items(section))
            {
                n++;
                if (c.TryGetProperty("refused", out JsonElement r) && r.ValueKind == JsonValueKind.True)
                {
                    Assert.Throws<GobboException>(() => run(c));
                }
                else
                {
                    Assert.Equal(want(c), run(c));
                }
            }
            Assert.True(n > 0);
        }

        [Fact]
        public void Units()
        {
            Assert.Equal(P.Str("one"), Texts(Directions.One));
            Assert.Equal(P.Str("degree"), Texts(Directions.Degree));
            Assert.Equal(P.Str("maxPointPm"), Texts(Directions.MaxPointPm));
            Assert.Equal(P.Str("maxLengthPm"), Texts(Directions.MaxLengthPm));
        }

        [Fact]
        public void Points()
        {
            Check("voxelPoints", c => Texts(c, "point"), c => Texts(Directions.PointOfVoxel(Big(c, "pathInt"), c.Long("depth"))));
            Check("positionPoints", c => Texts(c, "point"),
                c => Texts(Directions.PointOfPosition(Bits(c, "lat")!.Value, Bits(c, "lon")!.Value, Bits(c, "alt"))));
        }

        [Fact]
        public void K()
        {
            Check("k", c => c.Str("k"), c => Texts(Directions.EllipsoidK(Three(c, "point"))));
        }

        [Fact]
        public void Frames()
        {
            Check("frames", c => Texts(c, "north") + "/" + Texts(c, "east") + "/" + Texts(c, "down"), c =>
            {
                DirectionFrame f = Directions.Frame(Three(c, "point"), c.Str("kind"));
                return Texts(f.North) + "/" + Texts(f.East) + "/" + Texts(f.Down);
            });
        }

        [Fact]
        public void NorthEastDown()
        {
            Check("toNed", c => Texts(c, "ned"), c => Texts(Directions.ToNed(Three(c, "point"), Three(c, "delta"), c.Str("kind"))));
            Check("fromNed", c => Texts(c, "delta"), c => Texts(Directions.FromNed(Three(c, "point"), Three(c, "ned"), c.Str("kind"))));
        }

        [Fact]
        public void Angles()
        {
            Check("azimuthTilt", c => c.Str("azimuth") + "|" + c.Str("tilt") + "|" + c.Str("distance"),
                c => Texts(Directions.AzimuthTilt(Three(c, "delta"))));
            Check("fromAzimuthTilt", c => Texts(c, "delta"),
                c => Texts(Directions.FromAzimuthTilt(Big(c, "azimuth"), Big(c, "tilt"), Big(c, "distance"))));
            Check("headingPitch", c => c.Str("heading") + "|" + c.Str("pitch") + "|" + c.Str("distance"),
                c => Texts(Directions.HeadingPitch(Three(c, "ned"))));
            Check("fromHeadingPitch", c => Texts(c, "ned"),
                c => Texts(Directions.FromHeadingPitch(Big(c, "heading"), Big(c, "pitch"), Big(c, "distance"))));
        }

        [Fact]
        public void HeadingAndGobbo()
        {
            Check("headingToGobbo", c => c.Str("azimuth") + "|" + c.Str("tilt"),
                c => Texts(Directions.HeadingToGobbo(Three(c, "point"), Big(c, "heading"), Big(c, "pitch"), c.Str("kind"))));
            Check("gobboToHeading", c => c.Str("heading") + "|" + c.Str("pitch"),
                c => Texts(Directions.GobboToHeading(Three(c, "point"), Big(c, "azimuth"), Big(c, "tilt"), c.Str("kind"))));
        }
    }
}
