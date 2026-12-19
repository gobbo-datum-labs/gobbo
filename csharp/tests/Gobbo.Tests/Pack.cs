// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

using System;
using System.Globalization;
using System.IO;
using System.Numerics;
using System.Text.Json;

namespace GobboDatumLabs.Tests
{
    /// <summary>Reads the shared conformance pack in ../conformance.</summary>
    internal static class Pack
    {
        internal static JsonElement Load(string name)
        {
            var dir = new DirectoryInfo(AppContext.BaseDirectory);
            while (dir != null && !File.Exists(Path.Combine(dir.FullName, "conformance", name))) dir = dir.Parent;
            if (dir == null) throw new FileNotFoundException("conformance/" + name);
            using JsonDocument doc = JsonDocument.Parse(File.ReadAllText(Path.Combine(dir.FullName, "conformance", name)));
            return doc.RootElement.Clone();
        }

        internal static bool Has(this JsonElement o, string k) =>
            o.TryGetProperty(k, out JsonElement v) && v.ValueKind != JsonValueKind.Null;

        internal static string Str(this JsonElement o, string k) => o.GetProperty(k).GetString()!;
        internal static string? StrOrNull(this JsonElement o, string k) => o.Has(k) ? o.GetProperty(k).GetString() : null;
        internal static double? NumOrNull(this JsonElement o, string k) => o.Has(k) ? o.GetProperty(k).GetDouble() : (double?)null;
        internal static double Num(this JsonElement o, string k) => o.GetProperty(k).GetDouble();
        internal static long Long(this JsonElement o, string k) => o.GetProperty(k).GetInt64();
        internal static int Int(this JsonElement o, string k) => o.GetProperty(k).GetInt32();
        internal static JsonElement.ArrayEnumerator Items(this JsonElement o, string k) => o.GetProperty(k).EnumerateArray();

        /// <summary>Fixed decimals of the exact double, half away from zero; a value that rounds to zero has no minus sign.</summary>
        internal static string Fixed(double v, int dp)
        {
            long bits = BitConverter.DoubleToInt64Bits(Math.Abs(v));
            int rawExp = (int)((bits >> 52) & 0x7ff);
            long frac = bits & 0x000fffffffffffffL;
            BigInteger m = rawExp == 0 ? frac : frac | (1L << 52);
            int e = rawExp == 0 ? -1074 : rawExp - 1075;
            BigInteger scaled = m * BigInteger.Pow(10, dp);
            BigInteger q = e >= 0
                ? scaled << e
                : ((scaled << 1) + (BigInteger.One << -e)) / (BigInteger.One << (-e + 1));
            string digits = q.ToString(CultureInfo.InvariantCulture).PadLeft(dp + 1, '0');
            string s = digits.Substring(0, digits.Length - dp) + (dp > 0 ? "." + digits.Substring(digits.Length - dp) : "");
            return v < 0 && !q.IsZero ? "-" + s : s;
        }
    }
}
