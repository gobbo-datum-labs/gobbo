// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

using System;
using System.Collections.Generic;
using System.Globalization;
using System.Numerics;
using System.Text.RegularExpressions;

namespace GobboDatumLabs
{
    /// <summary>
    /// Everything a producer states about one fact (spec/STAMP_LINE_3.md 6.1).
    /// A null <see cref="PositionError"/> means "not stated".
    /// </summary>
    public sealed class Stamp3
    {
        /// <summary>The Gobbo Voxel as its integer path.</summary>
        public BigInteger PathInt { get; set; }
        /// <summary>Depth of the Gobbo Voxel, 0 to 60.</summary>
        public long Depth { get; set; }
        /// <summary>Time of the fact: whole milliseconds since 1970-01-01T00:00:00Z.</summary>
        public long TemporalMs { get; set; }
        /// <summary>What the fact is about.</summary>
        public string Assignment { get; set; } = "";
        /// <summary>What was measured, unit included.</summary>
        public string Metric { get; set; } = "";
        /// <summary>The value, as written.</summary>
        public string Point { get; set; } = "";
        /// <summary>A label for the value, if any.</summary>
        public string? PointValue { get; set; }
        /// <summary>Latitude in degrees, if stated.</summary>
        public double? Lat { get; set; }
        /// <summary>Longitude in degrees, if stated.</summary>
        public double? Lon { get; set; }
        /// <summary>Height in metres above the WGS 84 ellipsoid, if stated.</summary>
        public double? Alt { get; set; }
        /// <summary>Latitude as the source wrote it.</summary>
        public string? LatText { get; set; }
        /// <summary>Longitude as the source wrote it.</summary>
        public string? LonText { get; set; }
        /// <summary>Height as the source wrote it.</summary>
        public string? AltText { get; set; }
        /// <summary>Stated position error in metres; null means "not stated".</summary>
        public double? PositionError { get; set; }
        /// <summary>Stated error of the Point, if any.</summary>
        public double? PointError { get; set; }
        /// <summary>One of the five fact kinds.</summary>
        public string FactKind { get; set; } = "";
        /// <summary>Who or what stated the fact.</summary>
        public string Source { get; set; } = "";
        /// <summary>When the record was made: whole milliseconds since 1970-01-01T00:00:00Z.</summary>
        public long CreatedAtMs { get; set; }
    }

    /// <summary>
    /// The exactitude line: identity epoch 3, <c>stampv:3</c>, <c>factv:1</c>
    /// and the written address <c>gv1</c>. Normative text:
    /// spec/STAMP_LINE_3.md. Conformance vectors:
    /// conformance/stamp-line-3-vectors.json.
    /// Nothing here changes the frozen lines. Every method gives the one
    /// answer the standard defines or throws <see cref="GobboException"/>;
    /// none substitutes a default.
    /// </summary>
    public static class Line3
    {
        /// <summary>Version line of the record ID.</summary>
        public const string StampLine3 = "stampv:3";
        /// <summary>Version line of the fact ID.</summary>
        public const string FactLine1 = "factv:1";
        /// <summary>The positionError value of a record whose source states no position error.</summary>
        public const string NotStated = "not stated";
        /// <summary>Deepest level of the Gobbo Voxel tree.</summary>
        public const int MaxDepth = 60;
        /// <summary>The last millisecond of the year 9999.</summary>
        public const long MaxTimeMs = 253402300799999L;
        /// <summary>The fact kinds stampv:3 accepts.</summary>
        public static readonly IReadOnlyList<string> FactKinds =
            new[] { "raw_measurement", "derived_measurement", "estimate", "label", "correction" };

        private static GobboException Refuse(string msg) => new GobboException("gobbo line 3: " + msg);

        private static bool Finite(double v) => !double.IsNaN(v) && !double.IsInfinity(v);

        /// <summary>The stated position error in whole picometres, rounded up (4.1).</summary>
        public static BigInteger ErrorRadiusPm(double errorM)
        {
            if (!Finite(errorM) || errorM <= 0.0) throw Refuse("position error must be finite and greater than 0");
            return GobboDatum.CeilDiv(GobboDatum.Float64ToFx(errorM), GobboDatum.FxPerPm);
        }

        internal static BigInteger[] GridPm(double lat, double lon, double alt)
        {
            if (!Finite(lat) || !Finite(lon) || !Finite(alt)) throw Refuse("latitude, longitude and height must be finite numbers");
            if (lat < -90.0 || lat > 90.0) throw Refuse("latitude must be from -90 to 90");
            if (lon < -180.0 || lon > 180.0) throw Refuse("longitude must be from -180 to 180");
            try
            {
                return GobboDatum.GobboPm(GobboDatum.LlaToEcefPm(lat, lon, alt));
            }
            catch (GobboException)
            {
                throw Refuse("the position is outside the datum");
            }
        }

        private static int ContainmentDepth(BigInteger[] g, BigInteger r)
        {
            if (r.Sign < 1) throw Refuse("error radius must be at least one picometre");
            BigInteger root = GobboDatum.RootPm;
            foreach (BigInteger v in g)
            {
                if ((v - r).Sign < 0 || v + r >= root) throw Refuse("the error volume is not inside the datum");
            }
            for (int depth = MaxDepth; depth >= 0; depth--)
            {
                BigInteger scale = BigInteger.One << depth;
                bool same = true;
                foreach (BigInteger v in g)
                {
                    if (GobboDatum.FloorDiv((v - r) * scale, root) != GobboDatum.FloorDiv((v + r) * scale, root)) { same = false; break; }
                }
                if (same) return depth;
            }
            throw Refuse("the error volume is not inside the datum");
        }

        /// <summary>
        /// The Gobbo Voxel of a position under identity epoch 3.
        /// <paramref name="errorM"/> is the stated position error in metres
        /// (strict containment, factor 1.0); null means the error is not
        /// stated: the depth is then 60 and no weight is claimed (4.3).
        /// </summary>
        public static Voxel VoxelForError(double lat, double lon, double alt, double? errorM)
        {
            BigInteger[] g = GridPm(lat, lon, alt);
            int depth = errorM.HasValue ? ContainmentDepth(g, ErrorRadiusPm(errorM.Value)) : MaxDepth;
            return new Voxel(GobboDatum.PathIntFromGobboPm(g, depth), depth);
        }

        internal static void CheckAddress(BigInteger pathInt, long depth)
        {
            if (depth < 0 || depth > MaxDepth) throw Refuse("depth must be a whole number from 0 to 60");
            if (pathInt.Sign < 0 || pathInt >= (BigInteger.One << (int)(3 * depth)))
            {
                throw Refuse("pathInt must be a whole number from 0 to 8^depth - 1");
            }
        }

        /// <summary>Whether voxel A contains voxel B (4.5).</summary>
        public static bool VoxelContains(BigInteger pathA, long depthA, BigInteger pathB, long depthB)
        {
            CheckAddress(pathA, depthA);
            CheckAddress(pathB, depthB);
            return depthA <= depthB && (pathB >> (int)(3 * (depthB - depthA))) == pathA;
        }

        internal static string CheckTime(string name, long ms)
        {
            if (ms < 0 || ms > MaxTimeMs) throw Refuse(name + " must be whole milliseconds from 0 to 253402300799999");
            return ms.ToString(CultureInfo.InvariantCulture);
        }

        /// <summary>Whole milliseconds from a time text of 1 to 31 ASCII digits; anything else is refused (section 5).</summary>
        public static long TimeMsFromText(string text)
        {
            int n = text == null ? 0 : text.Length;
            if (n < 1 || n > 31) throw Refuse("time text must be 1 to 31 ASCII digits");
            foreach (char c in text!) if (c < '0' || c > '9') throw Refuse("time text must be 1 to 31 ASCII digits");
            BigInteger v = BigInteger.Parse(text, NumberStyles.None, CultureInfo.InvariantCulture);
            BigInteger ms = n >= 22 ? v / BigInteger.Pow(10, 12)
                : n >= 17 ? v / BigInteger.Pow(10, 6)
                : n >= 15 ? v / BigInteger.Pow(10, 3)
                : n >= 12 ? v
                : v * 1000;
            if (ms > MaxTimeMs) throw Refuse("time must be whole milliseconds from 0 to 253402300799999");
            return (long)ms;
        }

        private static string Text(string name, string? value)
        {
            if (value == null) return "";
            try
            {
                return Gobbo.NormalizeField(name, value);
            }
            catch (GobboException)
            {
                throw Refuse(name + " holds a control character or is not valid text");
            }
        }

        internal static string Number(string name, double? value)
        {
            if (!value.HasValue) return "";
            if (!Finite(value.Value)) throw Refuse(name + " must be finite");
            return Gobbo.JsNumberString(value.Value);
        }

        private static void Shared(List<string> lines, Stamp3 s)
        {
            CheckAddress(s.PathInt, s.Depth);
            if (s.Assignment == null || s.Metric == null || s.Point == null) throw Refuse("assignment, metric and point must be text");
            lines.Add(Gobbo.Line("pathInt", s.PathInt.ToString(CultureInfo.InvariantCulture)));
            lines.Add(Gobbo.Line("depth", s.Depth.ToString(CultureInfo.InvariantCulture)));
            lines.Add(Gobbo.Line("temporal", CheckTime("temporal", s.TemporalMs)));
            lines.Add(Gobbo.Line("assignment", Text("assignment", s.Assignment)));
            lines.Add(Gobbo.Line("metric", Text("metric", s.Metric)));
            lines.Add(Gobbo.Line("point", Text("point", s.Point)));
        }

        /// <summary>The <c>stampv:3</c> canonical string (6.1).</summary>
        public static string CanonicalString(Stamp3 s)
        {
            bool known = false;
            foreach (string k in FactKinds) known |= k == s.FactKind;
            if (!known) throw Refuse("factKind must be one of " + string.Join(", ", FactKinds));
            if (s.Source == null) throw Refuse("source must be text");
            string positionError = NotStated;
            if (s.PositionError.HasValue)
            {
                ErrorRadiusPm(s.PositionError.Value);
                positionError = Gobbo.JsNumberString(s.PositionError.Value);
            }
            if (s.PointError.HasValue && (!Finite(s.PointError.Value) || s.PointError.Value < 0.0))
            {
                throw Refuse("pointError must be finite and 0 or greater");
            }
            var lines = new List<string> { StampLine3, Gobbo.Line("datumId", Gobbo.DatumId), Gobbo.Line("epoch", "3") };
            Shared(lines, s);
            lines.Add(Gobbo.Line("pointValue", Text("pointValue", s.PointValue)));
            lines.Add(Gobbo.Line("lat", Number("lat", s.Lat)));
            lines.Add(Gobbo.Line("lon", Number("lon", s.Lon)));
            lines.Add(Gobbo.Line("alt", Number("alt", s.Alt)));
            lines.Add(Gobbo.Line("latText", Text("latText", s.LatText)));
            lines.Add(Gobbo.Line("lonText", Text("lonText", s.LonText)));
            lines.Add(Gobbo.Line("altText", Text("altText", s.AltText)));
            lines.Add(Gobbo.Line("positionError", positionError));
            lines.Add(Gobbo.Line("pointError", Number("pointError", s.PointError)));
            lines.Add(Gobbo.Line("factKind", s.FactKind));
            lines.Add(Gobbo.Line("source", Text("source", s.Source)));
            lines.Add(Gobbo.Line("createdAt", CheckTime("createdAt", s.CreatedAtMs)));
            return string.Join("\n", lines);
        }

        /// <summary>The record ID: SHA-256 of the <c>stampv:3</c> canonical string (6.4).</summary>
        public static string StampId(Stamp3 s) => Gobbo.ComputeStampId(CanonicalString(s));

        /// <summary>
        /// The STAMP vector of a record of this line (spec section 10): the
        /// <c>stampvec:1</c> vector unchanged. The record must be valid for the
        /// record ID first. Index 7 is the time in milliseconds and index 8 is 0;
        /// a position error that is not stated stays not stated (index 14 is 0).
        /// </summary>
        public static double[] StampVector3(Stamp3 s)
        {
            CanonicalString(s);
            return StampVector.Build(new StampVectorInput
            {
                PathInt = s.PathInt.ToString(CultureInfo.InvariantCulture),
                Depth = s.Depth,
                // 27 digits: read by stampvec:1 as femtoseconds, so index 7 is the
                // milliseconds and index 8 is 0 for every time of this line.
                Temporal = s.TemporalMs.ToString("D15", CultureInfo.InvariantCulture) + "000000000000",
                Assignment = s.Assignment,
                Metric = s.Metric,
                Point = s.Point,
                PointValue = s.PointValue,
                Lat = s.Lat,
                Lon = s.Lon,
                Alt = s.Alt,
                Source = s.Source,
                CreatedAtMs = s.CreatedAtMs,
                PointError = s.PointError,
                PositionErrorM = s.PositionError,
                FactKind = s.FactKind,
            });
        }

        /// <summary>The <c>factv:1</c> canonical string (section 7). Reads only the address, the time and the Assignment, Metric and Point.</summary>
        public static string FactCanonicalString(Stamp3 s)
        {
            var lines = new List<string> { FactLine1, Gobbo.Line("datumId", Gobbo.DatumId) };
            Shared(lines, s);
            return string.Join("\n", lines);
        }

        /// <summary>The fact ID: the same for every record of the same fact.</summary>
        public static string FactId(Stamp3 s) => Gobbo.ComputeStampId(FactCanonicalString(s));

        private static string CheckDigits(BigInteger pathInt, long depth)
        {
            BigInteger n = BigInteger.Parse(
                depth.ToString("00", CultureInfo.InvariantCulture) + pathInt.ToString(CultureInfo.InvariantCulture),
                NumberStyles.None, CultureInfo.InvariantCulture);
            return (98 - (int)((n * 100) % 97)).ToString("00", CultureInfo.InvariantCulture);
        }

        /// <summary>The written address <c>gv1:&lt;depth&gt;:&lt;pathInt&gt;:&lt;check&gt;</c> (section 8).</summary>
        public static string FormatAddress(BigInteger pathInt, long depth)
        {
            CheckAddress(pathInt, depth);
            return "gv1:" + depth.ToString(CultureInfo.InvariantCulture) + ":" +
                pathInt.ToString(CultureInfo.InvariantCulture) + ":" + CheckDigits(pathInt, depth);
        }

        private static readonly Regex Address = new Regex(
            @"\Agv1:(0|[1-9][0-9]?):(0|[1-9][0-9]*):([0-9]{2})\z", RegexOptions.CultureInvariant);

        /// <summary>Reads a written address back to a <see cref="Voxel"/>; anything invalid is refused.</summary>
        public static Voxel ParseAddress(string text)
        {
            Match m = text == null ? Match.Empty : Address.Match(text);
            if (!m.Success) throw Refuse("not a written Gobbo Voxel address");
            long depth = long.Parse(m.Groups[1].Value, CultureInfo.InvariantCulture);
            BigInteger pathInt = BigInteger.Parse(m.Groups[2].Value, NumberStyles.None, CultureInfo.InvariantCulture);
            CheckAddress(pathInt, depth);
            if (m.Groups[3].Value != CheckDigits(pathInt, depth)) throw Refuse("the check digits of the address do not match");
            return new Voxel(pathInt, (int)depth);
        }
    }
}
