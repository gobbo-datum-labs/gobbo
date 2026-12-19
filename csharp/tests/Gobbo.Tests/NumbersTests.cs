// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

using System;
using System.Globalization;
using Xunit;

namespace GobboDatumLabs.Tests
{
    /// <summary>
    /// The SDK formats and reads numbers itself so that every runtime gives the
    /// same bits. These tests hold that code to the modern .NET runtime, whose
    /// own shortest round-trip formatting and parsing are exact.
    /// </summary>
    public class NumbersTests
    {
        private static readonly double[] Edges =
        {
            0.0, -0.0, 1.0, -1.0, 0.1, 0.5, 1e21, 1e-7, 123456789012345680000.0, 5e-324, 2.2250738585072014e-308,
            2.225073858507201e-308, 1.7976931348623157e308, 4.35, 0.000001, 9007199254740993.0, 1.0000000000000002,
            0.30000000000000004, 100.0, 1e22, 123.456, 2.5e-5, 4.9406564584124654e-324, 8.41e21, 5e-7,
        };

        [Fact]
        public void ReadsBackEveryNumberItWrites()
        {
            var random = new Random(20261219);
            var bytes = new byte[8];
            int checkedCount = 0;
            for (int i = 0; i < 200_000 + Edges.Length; i++)
            {
                double v;
                if (i < Edges.Length)
                {
                    v = Edges[i];
                }
                else
                {
                    random.NextBytes(bytes);
                    v = BitConverter.ToDouble(bytes, 0);
                    if (double.IsNaN(v) || double.IsInfinity(v)) continue;
                }
                string text = Gobbo.JsNumberString(v);
                // Same digits as the runtime's shortest round-trip form.
                double runtime = double.Parse(text, NumberStyles.Float, CultureInfo.InvariantCulture);
                Assert.Equal(BitConverter.DoubleToInt64Bits(v + 0.0), BitConverter.DoubleToInt64Bits(runtime + 0.0));
                Assert.Equal(DigitsOf(v.ToString("R", CultureInfo.InvariantCulture)), DigitsOf(text));
                // The SDK's own reader gives the same bits as the runtime.
                Assert.True(Numbers.IsNumberText(text));
                Assert.Equal(BitConverter.DoubleToInt64Bits(runtime), BitConverter.DoubleToInt64Bits(Numbers.ParseNumberText(text) + 0.0));
                checkedCount++;
            }
            Assert.True(checkedCount > 190_000);
        }

        /// <summary>The significant digits of a number text, without sign, point, exponent or outer zeros.</summary>
        private static string DigitsOf(string s)
        {
            int e = s.IndexOfAny(new[] { 'e', 'E' });
            string mantissa = (e < 0 ? s : s.Substring(0, e)).Replace("-", "").Replace(".", "");
            string trimmed = mantissa.Trim('0');
            return trimmed.Length == 0 ? "0" : trimmed;
        }

        [Theory]
        [InlineData("1e400")]
        [InlineData("1e-400")]
        [InlineData("0.000000000000000000000000000001e31")]
        [InlineData("123456789012345678901234567890.5")]
        [InlineData("1.7976931348623158e308")]
        [InlineData("1.7976931348623159e308")]
        [InlineData("2.4703282292062327e-324")]
        [InlineData("2.4703282292062328e-324")]
        [InlineData("9007199254740993")]
        [InlineData("-.5E+2")]
        [InlineData("7.")]
        [InlineData("1e99999999999999999999")]
        [InlineData("0e99999999999999999999")]
        [InlineData("1e-99999999999999999999")]
        public void ReadsNumbersLikeTheRuntime(string text)
        {
            Assert.True(Numbers.IsNumberText(text));
            double want = double.Parse(text, NumberStyles.Float, CultureInfo.InvariantCulture);
            Assert.Equal(BitConverter.DoubleToInt64Bits(want), BitConverter.DoubleToInt64Bits(Numbers.ParseNumberText(text)));
        }

        [Theory]
        [InlineData("")]
        [InlineData(".")]
        [InlineData("e5")]
        [InlineData("1e")]
        [InlineData("1e+")]
        [InlineData("١٢٣")]
        [InlineData("1 ")]
        [InlineData("0x10")]
        [InlineData("NaN")]
        [InlineData("Infinity")]
        [InlineData("1_000")]
        public void RefusesWhatIsNotANumber(string text) => Assert.False(Numbers.IsNumberText(text));

        [Theory]
        [InlineData("1797562800", "2026-12-18T03:00:00.000Z")]
        [InlineData("1797562800000", "2026-12-18T03:00:00.000Z")]
        [InlineData("1797562800000123", "2026-12-18T03:00:00.000Z")]
        [InlineData("0", "1970-01-01T00:00:00.000Z")]
        [InlineData("2026-12-18T03:00", "2026-12-18T03:00:00.000Z")]
        [InlineData("2026-12-18T03:00:00.5+10:00", "2026-12-17T17:00:00.500Z")]
        [InlineData("2024-02-29T23:59:59.999Z", "2024-02-29T23:59:59.999Z")]
        [InlineData("2023-02-29T00:00:00Z", "2023-02-29T00:00:00Z")]
        [InlineData("1969-12-31T23:59:59.999Z", "1969-12-31T23:59:59.999Z")]
        [InlineData("0000-01-01T00:00:00+01:00", "-000001-12-31T23:00:00.000Z")]
        [InlineData("  noon  ", "noon")]
        [InlineData("99999999999999999999999999999999999999", "99999999999999999999999999999999999999")]
        public void WritesTheTime(string input, string want) => Assert.Equal(want, Gobbo.FormatTimePhrase(input));

        [Fact]
        public void IsTheSameUnderAnyCulture()
        {
            CultureInfo before = CultureInfo.CurrentCulture;
            try
            {
                CultureInfo.CurrentCulture = new CultureInfo("de-DE");
                Assert.Equal("1234.5", Gobbo.JsNumberString(1234.5));
                Assert.Equal(
                    "At 52@22 at 2026-12-18T03:00:00.000Z, callsign:GDL1's ground_speed of 452 kt ±3.5, per adsb.lol.",
                    Gobbo.BuildStampSentence(new SentenceInput
                    {
                        PathOct = "52", Depth = 22, Time = "1797562800000", Assignment = "callsign:GDL1",
                        Metric = "ground_speed", Point = "452", PointUnit = "kt", PointError = 3.5, Source = "adsb.lol",
                    }));
                Voxel voxel = GobboDatum.ComputeGobbo(38.870996167380284, -77.05597707092063, 0.0, 22);
                Assert.Equal("48752105195416256316", voxel.PathInt.ToString(CultureInfo.InvariantCulture));
                Assert.Equal("5222222126004120577474", voxel.PathOct);
            }
            finally
            {
                CultureInfo.CurrentCulture = before;
            }
        }
    }
}
