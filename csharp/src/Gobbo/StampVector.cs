// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.Numerics;
using System.Text;

namespace GobboDatumLabs
{
    /// <summary>The members of a STAMP record that the vector reads (spec/STAMP.md section 1.1).</summary>
    public sealed class StampVectorInput
    {
        /// <summary>The Gobbo Voxel path as a decimal integer.</summary>
        public string PathInt { get; set; } = "";
        /// <summary>Depth of the Gobbo Voxel, 0 to 60.</summary>
        public long Depth { get; set; }
        /// <summary>The lossless time, decimal digits.</summary>
        public string Temporal { get; set; } = "";
        /// <summary>Who or what the fact is about.</summary>
        public string Assignment { get; set; } = "";
        /// <summary>What was measured.</summary>
        public string Metric { get; set; } = "";
        /// <summary>The value, as text.</summary>
        public string Point { get; set; } = "";
        /// <summary>The full value when the Point is a summary of it.</summary>
        public string? PointValue { get; set; }
        /// <summary>Latitude in degrees.</summary>
        public double? Lat { get; set; }
        /// <summary>Longitude in degrees.</summary>
        public double? Lon { get; set; }
        /// <summary>Altitude in metres.</summary>
        public double? Alt { get; set; }
        /// <summary>Where the fact came from.</summary>
        public string? Source { get; set; }
        /// <summary>When the record was made, integer milliseconds since the Unix epoch.</summary>
        public long CreatedAtMs { get; set; }
        /// <summary>The unit of the Point.</summary>
        public string? PointUnit { get; set; }
        /// <summary>One-sigma uncertainty of the Point.</summary>
        public double? PointError { get; set; }
        /// <summary>One-sigma uncertainty of the position, in metres.</summary>
        public double? PositionErrorM { get; set; }
        /// <summary>One of the five fact kinds.</summary>
        public string FactKind { get; set; } = "raw_measurement";
    }

    /// <summary>One hashed text block of the STAMP vector.</summary>
    public readonly struct StampVectorTextBlock
    {
        /// <summary>Create a block.</summary>
        public StampVectorTextBlock(string field, int start, int length) { Field = field; Start = start; Length = length; }
        /// <summary>The record member the block is hashed from.</summary>
        public string Field { get; }
        /// <summary>The first index of the block.</summary>
        public int Start { get; }
        /// <summary>How many numbers the block holds.</summary>
        public int Length { get; }
    }

    /// <summary>
    /// The STAMP vector: one fixed vector for one STAMP (stampvec:1,
    /// spec/STAMP_VECTOR.md). Every number is an exact integer or a value the
    /// record already carries; nothing is rounded.
    /// </summary>
    public static class StampVector
    {
        /// <summary>The version of the vector layout.</summary>
        public const string Version = "stampvec:1";
        /// <summary>How many numbers a STAMP vector holds.</summary>
        public const int Length = 512;

        /// <summary>Fact kinds in the order of their places (indices 22 to 26).</summary>
        public static IReadOnlyList<string> FactKinds { get; } = Array.AsReadOnly(new[]
        {
            "raw_measurement", "derived_measurement", "estimate", "label", "correction",
        });

        /// <summary>The five hashed text blocks.</summary>
        public static IReadOnlyList<StampVectorTextBlock> TextBlocks { get; } = Array.AsReadOnly(new[]
        {
            new StampVectorTextBlock("assignment", 32, 160),
            new StampVectorTextBlock("metric", 192, 160),
            new StampVectorTextBlock("point", 352, 64),
            new StampVectorTextBlock("pointUnit", 416, 32),
            new StampVectorTextBlock("source", 448, 64),
        });

        private const long MaxSafeInteger = 9007199254740991L;
        private static readonly BigInteger PmPerM = new BigInteger(1_000_000_000_000L);

        private static long ParseLong(string digits) =>
            long.Parse(digits, NumberStyles.None, CultureInfo.InvariantCulture);

        private static void SplitTime(string temporal, out double ms, out double restFs)
        {
            string digits = Numbers.BeforeDot(Numbers.TrimSpaces(temporal));
            int n = digits.Length;
            if (n > 30 || !Numbers.AllDigits(digits))
            {
                throw new GobboException("temporal must be a non-negative integer epoch time, got \"" + temporal + "\"");
            }
            string msText;
            long rest;
            if (n >= 22) { msText = digits.Substring(0, n - 12); rest = ParseLong(digits.Substring(n - 12)); }
            else if (n >= 17) { msText = digits.Substring(0, n - 6); rest = ParseLong(digits.Substring(n - 6)) * 1_000_000L; }
            else if (n >= 15) { msText = digits.Substring(0, n - 3); rest = ParseLong(digits.Substring(n - 3)) * 1_000_000_000L; }
            else if (n >= 12) { msText = digits; rest = 0; }
            else { msText = digits + "000"; rest = 0; }
            long v = ParseLong(msText); // at most 18 digits
            if (v > MaxSafeInteger) throw new GobboException("temporal is out of range: \"" + temporal + "\"");
            ms = v;
            restFs = rest;
        }

        private static double? PointNumber(string point)
        {
            string t = Numbers.TrimSpaces(point);
            if (!Numbers.IsNumberText(t)) return null;
            double v = Numbers.ParseNumberText(t);
            return Numbers.IsFinite(v) ? v + 0.0 : (double?)null;
        }

        private static double? Optional(string name, double? value, bool nonNegative)
        {
            if (!value.HasValue) return null;
            double v = value.Value;
            if (!Numbers.IsFinite(v) || (nonNegative && v < 0))
            {
                throw new GobboException(name + " must be a finite number" + (nonNegative ? " >= 0" : ""));
            }
            return v + 0.0;
        }

        private static List<byte[]> Tokens(byte[] data)
        {
            var result = new List<byte[]>();
            var cur = new List<byte>();
            foreach (byte b in data)
            {
                if (b >= 0x41 && b <= 0x5A) cur.Add((byte)(b + 0x20));
                else if ((b >= 0x30 && b <= 0x39) || (b >= 0x61 && b <= 0x7A) || b >= 0x80) cur.Add(b);
                else if (cur.Count != 0) { result.Add(cur.ToArray()); cur = new List<byte>(); }
            }
            if (cur.Count != 0) result.Add(cur.ToArray());
            return result;
        }

        private static byte[] Feature(byte[] prefix, byte mark, byte[] body)
        {
            var buffer = new byte[prefix.Length + 1 + body.Length];
            Buffer.BlockCopy(prefix, 0, buffer, 0, prefix.Length);
            buffer[prefix.Length] = mark;
            Buffer.BlockCopy(body, 0, buffer, prefix.Length + 1, body.Length);
            return buffer;
        }

        private static void HashText(double[] vec, StampVectorTextBlock block, string? text, bool asWritten)
        {
            if (string.IsNullOrEmpty(text)) return;
            // asWritten is the size line (spec/STAMP_LINE_4.md): the letters are
            // hashed exactly as written. Every earlier line normalises them first.
            byte[] data = Gobbo.Utf8Bytes(asWritten ? text! : Gobbo.NormalizeField(block.Field, text!));
            byte[] prefix = Encoding.ASCII.GetBytes(Version + "|" + block.Field + "|");
            var features = new List<byte[]> { Feature(prefix, (byte)'=', data) };
            foreach (byte[] token in Tokens(data)) features.Add(Feature(prefix, (byte)'~', token));
            foreach (byte[] feature in features)
            {
                byte[] d = Gobbo.Sha256(feature);
                uint first = ((uint)d[0] << 24) | ((uint)d[1] << 16) | ((uint)d[2] << 8) | d[3];
                int index = (int)(first % (uint)block.Length);
                vec[block.Start + index] += (d[4] & 1) == 0 ? 1.0 : -1.0;
            }
        }

        /// <summary>The STAMP vector (stampvec:1) from the members of a STAMP record.</summary>
        public static double[] Build(StampVectorInput i) => Build(i, false);

        /// <summary>asWritten is used only by the size line (stampvec:2).</summary>
        internal static double[] Build(StampVectorInput i, bool asWritten)
        {
            if (i == null) throw new ArgumentNullException(nameof(i));
            if (i.Depth < 0 || i.Depth > 60)
            {
                throw new GobboException("depth must be an integer 0 to 60, got " + i.Depth.ToString(CultureInfo.InvariantCulture));
            }
            int depth = (int)i.Depth;
            if (!Numbers.AllDigits(i.PathInt))
            {
                throw new GobboException("pathInt is not a non-negative integer: \"" + i.PathInt + "\"");
            }
            BigInteger path = Numbers.ParseDigits(i.PathInt);
            if (path >= BigInteger.One << (3 * depth))
            {
                throw new GobboException("pathInt " + i.PathInt + " is outside depth " + depth.ToString(CultureInfo.InvariantCulture));
            }
            SplitTime(i.Temporal, out double temporalMs, out double temporalRestFs);
            if (i.CreatedAtMs < 0 || i.CreatedAtMs > MaxSafeInteger)
            {
                throw new GobboException("createdAt is out of range: " + i.CreatedAtMs.ToString(CultureInfo.InvariantCulture));
            }
            int kindIndex = -1;
            for (int k = 0; k < FactKinds.Count; k++)
            {
                if (string.Equals(FactKinds[k], i.FactKind, StringComparison.Ordinal)) { kindIndex = k; break; }
            }
            if (kindIndex < 0) throw new GobboException("factKind \"" + i.FactKind + "\" is not one of the five kinds");

            var vec = new double[Length];
            EcefPm centre = GobboDatum.VoxelCenterEcefPm(path, depth);
            BigInteger[] axes = { centre.X, centre.Y, centre.Z };
            for (int axis = 0; axis < 3; axis++)
            {
                BigInteger metres = BigInteger.DivRem(axes[axis], PmPerM, out BigInteger rest); // toward zero
                vec[2 * axis] = (double)(long)metres;
                vec[2 * axis + 1] = (double)(long)rest;
            }
            vec[6] = depth;
            vec[7] = temporalMs;
            vec[8] = temporalRestFs;
            vec[9] = i.CreatedAtMs;

            double? number = PointNumber(i.Point);
            if (number.HasValue) { vec[10] = 1.0; vec[11] = number.Value; }
            Set(vec, 12, Optional("pointError", i.PointError, true));
            Set(vec, 14, Optional("positionErrorM", i.PositionErrorM, true));
            Set(vec, 16, Optional("lat", i.Lat, false));
            Set(vec, 18, Optional("lon", i.Lon, false));
            Set(vec, 20, Optional("alt", i.Alt, false));
            vec[22 + kindIndex] = 1.0;

            string pointText = string.IsNullOrEmpty(i.PointValue) ? i.Point : i.PointValue!;
            string?[] texts = { i.Assignment, i.Metric, pointText, i.PointUnit, i.Source };
            for (int k = 0; k < TextBlocks.Count; k++) HashText(vec, TextBlocks[k], texts[k], asWritten);
            return vec;
        }

        private static void Set(double[] vec, int index, double? value)
        {
            if (value.HasValue) { vec[index] = 1.0; vec[index + 1] = value.Value; }
        }
    }
}
