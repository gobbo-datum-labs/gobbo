// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

using System;
using System.Collections.Generic;
using System.Globalization;
using System.Numerics;
using System.Text;
using System.Text.RegularExpressions;

namespace GobboDatumLabs
{
    /// <summary>One UTC time cell: the whole year, month, day, hour, minute, second or decimal of a second.</summary>
    public sealed class TimeCell
    {
        internal TimeCell(string text, int level, BigInteger startFs, BigInteger endFs)
        {
            Text = text;
            Level = level;
            StartFs = startFs;
            EndFs = endFs;
        }

        /// <summary>The canonical text, as hashed.</summary>
        public string Text { get; }
        /// <summary>1 year, 2 month, 3 day, 4 hour, 5 minute, 6 second, 6 + n for n decimals of a second.</summary>
        public int Level { get; }
        /// <summary>First instant of the cell, in femtoseconds from 1970-01-01T00:00:00 UTC.</summary>
        public BigInteger StartFs { get; }
        /// <summary>First instant after the cell, in the same count.</summary>
        public BigInteger EndFs { get; }
    }

    /// <summary>
    /// Everything a producer states about one fact (spec/STAMP_LINE_4.md 6.1).
    /// <see cref="Temporal"/> is the time cell as text. A null
    /// <see cref="PositionError"/> means "not stated"; a null
    /// <see cref="Alt"/> means the height is not stated.
    /// </summary>
    public sealed class Stamp4
    {
        /// <summary>The Gobbo Voxel as its integer path.</summary>
        public BigInteger PathInt { get; set; }
        /// <summary>Depth of the Gobbo Voxel, 0 to 60.</summary>
        public long Depth { get; set; }
        /// <summary>Time of the fact: a UTC time cell as text.</summary>
        public string Temporal { get; set; } = "";
        /// <summary>What the fact is about, as written.</summary>
        public string Assignment { get; set; } = "";
        /// <summary>What was measured, unit included, as written.</summary>
        public string Metric { get; set; } = "";
        /// <summary>The value, as written.</summary>
        public string Point { get; set; } = "";
        /// <summary>A label for the value, if any.</summary>
        public string? PointValue { get; set; }
        /// <summary>Latitude in degrees.</summary>
        public double? Lat { get; set; }
        /// <summary>Longitude in degrees.</summary>
        public double? Lon { get; set; }
        /// <summary>Height in metres above the WGS 84 ellipsoid; null means not stated.</summary>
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

    /// <summary>Two Gobbo Voxels side by side: the sure fact first, then the distance.</summary>
    public sealed class VoxelComparison
    {
        internal VoxelComparison(string relation, BigInteger centrePm, BigInteger edgeAPm, BigInteger edgeBPm)
        {
            Relation = relation;
            CentrePm = centrePm;
            EdgeAPm = edgeAPm;
            EdgeBPm = edgeBPm;
        }

        /// <summary><c>same</c>, <c>a_holds_b</c>, <c>b_holds_a</c> or <c>apart</c>.</summary>
        public string Relation { get; }
        /// <summary>Centre to centre, whole picometres (rounded down).</summary>
        public BigInteger CentrePm { get; }
        /// <summary>Edge of Gobbo Voxel A, whole picometres (rounded down).</summary>
        public BigInteger EdgeAPm { get; }
        /// <summary>Edge of Gobbo Voxel B, whole picometres (rounded down).</summary>
        public BigInteger EdgeBPm { get; }
    }

    /// <summary>
    /// What a producer states about one fact. The position is numbers
    /// (<see cref="Lat"/>, <see cref="Lon"/> and, when it is stated,
    /// <see cref="Alt"/>) or letters (<see cref="LatText"/>,
    /// <see cref="LonText"/> and, when it is stated, <see cref="AltText"/>),
    /// never both. The position error is a number or letters, or neither when
    /// none was recorded. <see cref="Point"/> is text as written; a double is
    /// first written with <see cref="Gobbo.JsNumberString"/> and a whole
    /// number as its digits.
    /// </summary>
    public sealed class RecordInput4
    {
        /// <summary>Time of the fact: a UTC time cell as text.</summary>
        public string Time { get; set; } = "";
        /// <summary>What the fact is about, as written.</summary>
        public string Assignment { get; set; } = "";
        /// <summary>What was measured, unit included, as written.</summary>
        public string Metric { get; set; } = "";
        /// <summary>The value, as written.</summary>
        public string Point { get; set; } = "";
        /// <summary>Who or what stated the fact.</summary>
        public string Source { get; set; } = "";
        /// <summary>When the record was made: whole milliseconds since 1970-01-01T00:00:00Z.</summary>
        public long CreatedAtMs { get; set; }
        /// <summary>One of the five fact kinds.</summary>
        public string FactKind { get; set; } = "";
        /// <summary>Latitude in degrees, as a number.</summary>
        public double? Lat { get; set; }
        /// <summary>Longitude in degrees, as a number.</summary>
        public double? Lon { get; set; }
        /// <summary>Height in metres above the WGS 84 ellipsoid, as a number; null means not stated.</summary>
        public double? Alt { get; set; }
        /// <summary>Latitude as letters.</summary>
        public string? LatText { get; set; }
        /// <summary>Longitude as letters.</summary>
        public string? LonText { get; set; }
        /// <summary>Height as letters; null means not stated.</summary>
        public string? AltText { get; set; }
        /// <summary>Stated position error in metres, as a number.</summary>
        public double? PositionError { get; set; }
        /// <summary>Stated position error in metres, as letters.</summary>
        public string? PositionErrorText { get; set; }
        /// <summary>Stated error of the Point, if any.</summary>
        public double? PointError { get; set; }
        /// <summary>A label for the value, if any.</summary>
        public string? PointValue { get; set; }
    }

    /// <summary>One fact with its identities: what a producer stores and sends.</summary>
    public sealed class Record4
    {
        internal Record4(Stamp4 stamp, string stampId, string factId, string address)
        {
            Stamp = stamp;
            StampId = stampId;
            FactId = factId;
            Address = address;
        }

        /// <summary>The record.</summary>
        public Stamp4 Stamp { get; }
        /// <summary>The record ID (<c>stampv:4</c>).</summary>
        public string StampId { get; }
        /// <summary>The fact ID (<c>factv:2</c>).</summary>
        public string FactId { get; }
        /// <summary>The written address of the Gobbo Voxel (<c>gv1</c>).</summary>
        public string Address { get; }
    }

    /// <summary>
    /// How the columns of a table are read. Columns are named by their exact
    /// header text. A null <see cref="Metrics"/> means every column that is
    /// not a role.
    /// </summary>
    public sealed class TableRoles
    {
        /// <summary>Header of the latitude column.</summary>
        public string Lat { get; set; } = "";
        /// <summary>Header of the longitude column.</summary>
        public string Lon { get; set; } = "";
        /// <summary>Header of the time column.</summary>
        public string Time { get; set; } = "";
        /// <summary>Header of the Assignment column.</summary>
        public string Assignment { get; set; } = "";
        /// <summary>Who or what stated the table.</summary>
        public string Source { get; set; } = "";
        /// <summary>When the records are made: whole milliseconds since 1970-01-01T00:00:00Z.</summary>
        public long CreatedAtMs { get; set; }
        /// <summary>One of the five fact kinds.</summary>
        public string FactKind { get; set; } = "";
        /// <summary>Header of the height column, if there is one.</summary>
        public string? Height { get; set; }
        /// <summary>Header of the position error column, if there is one.</summary>
        public string? Error { get; set; }
        /// <summary>Headers of the value columns; null means every column that is not a role.</summary>
        public IReadOnlyList<string>? Metrics { get; set; }
    }

    /// <summary>A row that made no record: its number (from 0) and why.</summary>
    public sealed class RefusedRow
    {
        internal RefusedRow(int row, string reason)
        {
            Row = row;
            Reason = reason;
        }

        /// <summary>The row number, from 0.</summary>
        public int Row { get; }
        /// <summary>Why the row was refused.</summary>
        public string Reason { get; }
    }

    /// <summary>What a table gives: its records in order, and every row it refused.</summary>
    public sealed class TableResult
    {
        internal TableResult(IReadOnlyList<Record4> records, IReadOnlyList<RefusedRow> refused)
        {
            Records = records;
            Refused = refused;
        }

        /// <summary>One record for every value cell, in row then column order.</summary>
        public IReadOnlyList<Record4> Records { get; }
        /// <summary>Every row that made no record.</summary>
        public IReadOnlyList<RefusedRow> Refused { get; }
    }

    /// <summary>
    /// The size line: identity epoch 4, <c>stampv:4</c>, <c>factv:2</c> and
    /// <c>stampvec:2</c>. Normative text: spec/STAMP_LINE_4.md. Conformance
    /// vectors: conformance/stamp-line-4-vectors.json.
    /// Nothing here changes an earlier line. Every method gives the one
    /// answer the standard defines or throws <see cref="GobboException"/>;
    /// none substitutes a default.
    /// </summary>
    public static class Line4
    {
        /// <summary>Version line of the record ID.</summary>
        public const string StampLine4 = "stampv:4";
        /// <summary>Version line of the fact ID.</summary>
        public const string FactLine2 = "factv:2";
        /// <summary>Version line of the vector.</summary>
        public const string VectorLine2 = "stampvec:2";
        /// <summary>Index of the time level in the vector (<c>stampvec:2</c>).</summary>
        public const int VectorTimeLevelIndex = 27;
        /// <summary>The two Gobbo Voxels are the same Gobbo Voxel.</summary>
        public const string RelationSame = "same";
        /// <summary>Gobbo Voxel A holds Gobbo Voxel B.</summary>
        public const string RelationAHoldsB = "a_holds_b";
        /// <summary>Gobbo Voxel B holds Gobbo Voxel A.</summary>
        public const string RelationBHoldsA = "b_holds_a";
        /// <summary>Neither Gobbo Voxel holds the other.</summary>
        public const string RelationApart = "apart";

        private static readonly BigInteger Fx = BigInteger.Pow(10, 30);
        private static readonly BigInteger FsPerSecond = BigInteger.Pow(10, 15);
        private static readonly BigInteger FsPerMs = BigInteger.Pow(10, 12);
        private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;

        private static GobboException Refuse(string msg) => new GobboException("gobbo line 4: " + msg);

        // ---- Decimal text (section 3) ----

        private static readonly Regex DecimalText = new Regex(
            @"\A([+-]?)(?:([0-9]+)\.?([0-9]*)|\.([0-9]+))(?:[eE]([+-]?[0-9]+))?\z", RegexOptions.CultureInvariant);

        /// <summary>A number written as decimal text, at the 10^30 scale (3.1).</summary>
        public static BigInteger DecimalFx(string text)
        {
            string t = text == null ? "" : text.Trim(' ');
            Match m = t.Length >= 1 && t.Length <= 64 ? DecimalText.Match(t) : Match.Empty;
            if (!m.Success) throw Refuse("not a decimal number as this line reads it");
            bool bare = m.Groups[4].Success;
            string whole = bare ? "" : m.Groups[2].Value;
            string frac = bare ? m.Groups[4].Value : m.Groups[3].Value;
            BigInteger exp = m.Groups[5].Success
                ? BigInteger.Parse(m.Groups[5].Value, NumberStyles.AllowLeadingSign, Inv)
                : BigInteger.Zero;
            if (exp < -99 || exp > 99) throw Refuse("the exponent of a decimal text must be from -99 to 99");
            BigInteger unscaled = BigInteger.Parse(whole + frac, NumberStyles.None, Inv);
            int shift = (int)exp - frac.Length + 30;
            BigInteger magnitude = shift >= 0
                ? unscaled * BigInteger.Pow(10, shift)
                : GobboDatum.RoundDiv(unscaled, BigInteger.Pow(10, -shift));
            return m.Groups[1].Value == "-" ? -magnitude : magnitude;
        }

        /// <summary>The float64 nearest to <c>fx / 10^30</c>, ties to even, by whole numbers (3.2).</summary>
        public static double Float64FromFx(BigInteger fx)
        {
            if (fx.IsZero) return 0.0;
            BigInteger n = BigInteger.Abs(fx);
            BigInteger top = BigInteger.One << 53;
            BigInteger low = BigInteger.One << 52;
            int e = Numbers.BitLength(n) - Numbers.BitLength(Fx) - 53;
            BigInteger m;
            BigInteger rem;
            BigInteger den;
            while (true)
            {
                BigInteger num = e >= 0 ? n : n << -e;
                den = e >= 0 ? Fx << e : Fx;
                m = BigInteger.DivRem(num, den, out rem);
                if (m >= top) e += 1;
                else if (m < low) e -= 1;
                else break;
            }
            BigInteger twice = rem << 1;
            if (twice > den || (twice == den && !m.IsEven)) m += BigInteger.One;
            if (m == top)
            {
                m = low;
                e += 1;
            }
            long bits = (fx.Sign < 0 ? long.MinValue : 0L) | ((long)(e + 52 + 1023) << 52) | (long)(m - low);
            return BitConverter.Int64BitsToDouble(bits);
        }

        /// <summary>The float64 of a decimal text (3.2).</summary>
        public static double DecimalFloat64(string text) => Float64FromFx(DecimalFx(text));

        // ---- Identity epoch 4: the size of the stated error (section 4) ----

        /// <summary>Deepest depth whose Gobbo Voxel edge is at least the width of the error (4.2).</summary>
        public static int SizeDepth(BigInteger rPm)
        {
            if (rPm.Sign < 1) throw Refuse("error radius must be at least one picometre");
            BigInteger width = rPm << 1;
            int depth = 0;
            while (depth < Line3.MaxDepth && (width << (depth + 1)) <= GobboDatum.RootPm) depth++;
            return depth;
        }

        private static BigInteger[] GridText(string latText, string lonText, string? altText)
        {
            BigInteger latFx = DecimalFx(latText);
            BigInteger lonFx = DecimalFx(lonText);
            BigInteger altFx = altText == null ? BigInteger.Zero : DecimalFx(altText);
            if (BigInteger.Abs(latFx) > 90 * Fx) throw Refuse("latitude must be from -90 to 90");
            if (BigInteger.Abs(lonFx) > 180 * Fx) throw Refuse("longitude must be from -180 to 180");
            // Nothing farther than the datum edge from the ellipsoid can be inside the datum.
            if (BigInteger.Abs(altFx) > 1_000_000_000 * Fx) throw Refuse("the position is outside the datum");
            EcefFxTrace t = GobboDatum.LlaToEcefFxTrace(latFx, lonFx, altFx);
            try
            {
                return GobboDatum.GobboPm(new EcefPm(
                    GobboDatum.FxToPm(t.XFx), GobboDatum.FxToPm(t.YFx), GobboDatum.FxToPm(t.ZFx)));
            }
            catch (GobboException)
            {
                throw Refuse("the position is outside the datum");
            }
        }

        private static int DepthFor(double? errorM) =>
            errorM.HasValue ? SizeDepth(Line3.ErrorRadiusPm(errorM.Value)) : Line3.MaxDepth;

        /// <summary>
        /// The Gobbo Voxel of a position given as numbers: the stated position
        /// at the size the stated error calls for. A null
        /// <paramref name="alt"/> means the height is not stated; a null
        /// <paramref name="errorM"/> means the error is not stated (the
        /// position is read as exact, depth 60).
        /// </summary>
        public static Voxel VoxelForError(double lat, double lon, double? alt, double? errorM)
        {
            BigInteger[] g = Line3.GridPm(lat, lon, alt ?? 0.0);
            int depth = DepthFor(errorM);
            return new Voxel(GobboDatum.PathIntFromGobboPm(g, depth), depth);
        }

        /// <summary>The Gobbo Voxel of a position given as letters. A null height or error means "not stated".</summary>
        public static Voxel VoxelForText(string latText, string lonText, string? altText, string? errorText)
        {
            BigInteger[] g = GridText(latText, lonText, altText);
            int depth = DepthFor(errorText == null ? (double?)null : DecimalFloat64(errorText));
            return new Voxel(GobboDatum.PathIntFromGobboPm(g, depth), depth);
        }

        // ---- Time: nested UTC cells (section 5) ----

        private static readonly Regex TimeText = new Regex(
            @"\A([0-9]{4})(?:-([0-9]{2})(?:-([0-9]{2})(?:[T ]([0-9]{2})(?::([0-9]{2})(?::([0-9]{2})(?:\.([0-9]{1,15}))?)?)?(Z)?)?)?)?\z",
            RegexOptions.CultureInvariant);

        private static long FloorDiv(long n, long d)
        {
            long q = n / d;
            return (n % d != 0 && (n < 0) != (d < 0)) ? q - 1 : q;
        }

        private static long DaysFromCivil(long year, long m, long d)
        {
            long y = m <= 2 ? year - 1 : year;
            long era = FloorDiv(y, 400);
            long yoe = y - era * 400;
            long doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
            long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
            return era * 146097 + doe - 719468;
        }

        private static void CivilFromDays(long days, out long year, out long month, out long day)
        {
            long z = days + 719468;
            long era = FloorDiv(z, 146097);
            long doe = z - era * 146097;
            long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
            long doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
            long mp = (5 * doy + 2) / 153;
            day = doy - (153 * mp + 2) / 5 + 1;
            month = mp < 10 ? mp + 3 : mp - 9;
            year = yoe + era * 400 + (month <= 2 ? 1 : 0);
        }

        private static long DaysInMonth(long y, long m)
        {
            if (m == 2) return (y % 4 == 0 && (y % 100 != 0 || y % 400 == 0)) ? 29 : 28;
            return (m == 4 || m == 6 || m == 9 || m == 11) ? 30 : 31;
        }

        /// <summary>The time cell a text names; anything else is refused (5.1).</summary>
        public static TimeCell ParseTimeCell(string text)
        {
            Match m = text == null ? Match.Empty : TimeText.Match(text);
            if (!m.Success) throw Refuse("not a time as this line reads it");
            var parts = new string?[7];
            for (int k = 0; k < 7; k++) parts[k] = m.Groups[k + 1].Success ? m.Groups[k + 1].Value : null;
            long Part(int k, long missing) => parts[k] == null ? missing : long.Parse(parts[k]!, NumberStyles.None, Inv);
            long y = Part(0, 0);
            long mo = Part(1, 1);
            long d = Part(2, 1);
            long h = Part(3, 0);
            long mi = Part(4, 0);
            long s = Part(5, 0);
            string? frac = parts[6];
            if (mo < 1 || mo > 12 || d < 1 || d > DaysInMonth(y, mo) || h > 23 || mi > 59 || s > 59)
            {
                throw Refuse("not a time as this line reads it");
            }
            int level = 1 + (frac == null ? 0 : frac.Length);
            for (int k = 1; k <= 5; k++) if (parts[k] != null) level++;
            BigInteger dayFs = 86400 * FsPerSecond;
            BigInteger seconds = new BigInteger(DaysFromCivil(y, mo, d)) * 86400 + (h * 3600 + mi * 60 + s);
            BigInteger start = seconds * FsPerSecond;
            if (frac != null) start += BigInteger.Parse(frac, NumberStyles.None, Inv) * BigInteger.Pow(10, 15 - frac.Length);
            BigInteger end;
            switch (level)
            {
                case 1: end = DaysFromCivil(y + 1, 1, 1) * dayFs; break;
                case 2: end = (mo == 12 ? DaysFromCivil(y + 1, 1, 1) : DaysFromCivil(y, mo + 1, 1)) * dayFs; break;
                case 3: end = start + dayFs; break;
                case 4: end = start + 3600 * FsPerSecond; break;
                case 5: end = start + 60 * FsPerSecond; break;
                default: end = start + BigInteger.Pow(10, 15 - (level - 6)); break;
            }
            var canonical = new StringBuilder(parts[0]!);
            string[] separators = { "-", "-", "T", ":", ":" };
            for (int k = 0; k < 5; k++) if (parts[k + 1] != null) canonical.Append(separators[k]).Append(parts[k + 1]);
            if (frac != null) canonical.Append('.').Append(frac);
            return new TimeCell(canonical.ToString(), level, start, end);
        }

        /// <summary>The time cell of a Unix count in a stated unit: s, ms, us, ns or fs (5.3).</summary>
        public static TimeCell TimeCellFromUnix(BigInteger count, string unit)
        {
            int n;
            switch (unit)
            {
                case "s": n = 0; break;
                case "ms": n = 3; break;
                case "us": n = 6; break;
                case "ns": n = 9; break;
                case "fs": n = 15; break;
                default: throw Refuse("the unit of a Unix count must be s, ms, us, ns or fs");
            }
            BigInteger scale = BigInteger.Pow(10, n);
            BigInteger seconds = GobboDatum.FloorDiv(count, scale);
            BigInteger frac = count - seconds * scale;
            BigInteger days = GobboDatum.FloorDiv(seconds, 86400);
            if (days < -800000 || days > 3000000) throw Refuse("the year of a time must be from 0000 to 9999");
            long sod = (long)(seconds - days * 86400);
            CivilFromDays((long)days, out long y, out long mo, out long d);
            if (y < 0 || y > 9999) throw Refuse("the year of a time must be from 0000 to 9999");
            string text = y.ToString("D4", Inv) + "-" + mo.ToString("D2", Inv) + "-" + d.ToString("D2", Inv) + "T" +
                (sod / 3600).ToString("D2", Inv) + ":" + (sod % 3600 / 60).ToString("D2", Inv) + ":" +
                (sod % 60).ToString("D2", Inv);
            if (n > 0) text += "." + frac.ToString(Inv).PadLeft(n, '0');
            return ParseTimeCell(text);
        }

        /// <summary>Whether time cell A contains time cell B (5.4).</summary>
        public static bool TimeContains(string a, string b)
        {
            TimeCell ca = ParseTimeCell(a);
            TimeCell cb = ParseTimeCell(b);
            return ca.StartFs <= cb.StartFs && cb.EndFs <= ca.EndFs;
        }

        // ---- stampv:4 and factv:2 (sections 6 and 7) ----

        /// <summary>Text exactly as written (6.2): well-formed, no control character, nothing changed.</summary>
        private static string Text(string name, string? value)
        {
            if (value == null) return "";
            for (int k = 0; k < value.Length; k++)
            {
                char c = value[k];
                if (c <= 0x1F || c == 0x7F) throw Refuse(name + " holds a control character");
                if (char.IsHighSurrogate(c))
                {
                    if (k + 1 >= value.Length || !char.IsLowSurrogate(value[k + 1])) throw Refuse(name + " is not well-formed text");
                    k++;
                }
                else if (char.IsLowSurrogate(c))
                {
                    throw Refuse(name + " is not well-formed text");
                }
            }
            return value;
        }

        private static void CheckFactKind(string factKind)
        {
            bool known = false;
            foreach (string k in Line3.FactKinds) known |= string.Equals(k, factKind, StringComparison.Ordinal);
            if (!known) throw Refuse("factKind must be one of " + string.Join(", ", Line3.FactKinds));
        }

        private static void Shared(List<string> lines, Stamp4 s)
        {
            Line3.CheckAddress(s.PathInt, s.Depth);
            if (s.Assignment == null || s.Metric == null || s.Point == null) throw Refuse("assignment, metric and point must be text");
            lines.Add(Gobbo.Line("pathInt", s.PathInt.ToString(Inv)));
            lines.Add(Gobbo.Line("depth", s.Depth.ToString(Inv)));
            lines.Add(Gobbo.Line("temporal", ParseTimeCell(s.Temporal).Text));
            lines.Add(Gobbo.Line("assignment", Text("assignment", s.Assignment)));
            lines.Add(Gobbo.Line("metric", Text("metric", s.Metric)));
            lines.Add(Gobbo.Line("point", Text("point", s.Point)));
        }

        /// <summary>The <c>stampv:4</c> canonical string (6.1).</summary>
        public static string CanonicalString(Stamp4 s)
        {
            if (s == null) throw new ArgumentNullException(nameof(s));
            CheckFactKind(s.FactKind);
            if (s.Source == null) throw Refuse("source must be text");
            string positionError = Line3.NotStated;
            if (s.PositionError.HasValue)
            {
                Line3.ErrorRadiusPm(s.PositionError.Value);
                positionError = Gobbo.JsNumberString(s.PositionError.Value);
            }
            if (s.PointError.HasValue && (!Numbers.IsFinite(s.PointError.Value) || s.PointError.Value < 0.0))
            {
                throw Refuse("pointError must be finite and 0 or greater");
            }
            var lines = new List<string> { StampLine4, Gobbo.Line("datumId", Gobbo.DatumId), Gobbo.Line("epoch", "4") };
            Shared(lines, s);
            lines.Add(Gobbo.Line("pointValue", Text("pointValue", s.PointValue)));
            lines.Add(Gobbo.Line("lat", Line3.Number("lat", s.Lat)));
            lines.Add(Gobbo.Line("lon", Line3.Number("lon", s.Lon)));
            lines.Add(Gobbo.Line("alt", Line3.Number("alt", s.Alt)));
            lines.Add(Gobbo.Line("latText", Text("latText", s.LatText)));
            lines.Add(Gobbo.Line("lonText", Text("lonText", s.LonText)));
            lines.Add(Gobbo.Line("altText", Text("altText", s.AltText)));
            lines.Add(Gobbo.Line("positionError", positionError));
            lines.Add(Gobbo.Line("pointError", Line3.Number("pointError", s.PointError)));
            lines.Add(Gobbo.Line("factKind", s.FactKind));
            lines.Add(Gobbo.Line("source", Text("source", s.Source)));
            lines.Add(Gobbo.Line("createdAt", Line3.CheckTime("createdAt", s.CreatedAtMs)));
            return string.Join("\n", lines);
        }

        /// <summary>The record ID: SHA-256 of the <c>stampv:4</c> canonical string (6.4).</summary>
        public static string StampId(Stamp4 s) => Gobbo.ComputeStampId(CanonicalString(s));

        /// <summary>The <c>factv:2</c> canonical string (section 7). Reads only the address, the time and the Assignment, Metric and Point.</summary>
        public static string FactCanonicalString(Stamp4 s)
        {
            if (s == null) throw new ArgumentNullException(nameof(s));
            var lines = new List<string> { FactLine2, Gobbo.Line("datumId", Gobbo.DatumId) };
            Shared(lines, s);
            return string.Join("\n", lines);
        }

        /// <summary>The fact ID: the same for every record of the same fact.</summary>
        public static string FactId(Stamp4 s) => Gobbo.ComputeStampId(FactCanonicalString(s));

        /// <summary>
        /// The STAMP vector of a record of this line (<c>stampvec:2</c>,
        /// section 10): the <c>stampvec:1</c> vector with the time read from
        /// the time cell (indices 7, 8 and 27) and the letters hashed exactly
        /// as written.
        /// </summary>
        public static double[] StampVector4(Stamp4 s)
        {
            CanonicalString(s);
            TimeCell cell = ParseTimeCell(s.Temporal);
            double[] v = StampVector.Build(new StampVectorInput
            {
                PathInt = s.PathInt.ToString(Inv),
                Depth = s.Depth,
                Temporal = "0",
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
            }, true);
            BigInteger startMs = GobboDatum.FloorDiv(cell.StartFs, FsPerMs);
            v[7] = (double)(long)startMs;
            v[8] = (double)(long)(cell.StartFs - startMs * FsPerMs);
            v[VectorTimeLevelIndex] = cell.Level;
            return v;
        }

        // ---- Comparing two Gobbo Voxels (section 11) ----

        private static BigInteger[] CentreUnits(BigInteger pathInt, int depth)
        {
            var index = new[] { BigInteger.Zero, BigInteger.Zero, BigInteger.Zero };
            for (int level = 0; level < depth; level++)
            {
                int at = 3 * (depth - 1 - level);
                for (int axis = 0; axis < 3; axis++)
                {
                    index[axis] = (index[axis] << 1) + ((pathInt >> (at + 2 - axis)) & BigInteger.One);
                }
            }
            for (int axis = 0; axis < 3; axis++) index[axis] = ((index[axis] << 1) + BigInteger.One) << (Line3.MaxDepth - depth);
            return index;
        }

        /// <summary>
        /// Compare two Gobbo Voxels by whole numbers (section 11). Two records
        /// in the same Gobbo Voxel are at the same location. Otherwise the
        /// distance is centre to centre, and each edge says how far a fact may
        /// sit from its centre. Nothing else is worked out here.
        /// </summary>
        public static VoxelComparison CompareVoxels(BigInteger pathA, long depthA, BigInteger pathB, long depthB)
        {
            bool aHoldsB = Line3.VoxelContains(pathA, depthA, pathB, depthB);
            bool bHoldsA = Line3.VoxelContains(pathB, depthB, pathA, depthA);
            string relation = aHoldsB && bHoldsA ? RelationSame
                : aHoldsB ? RelationAHoldsB
                : bHoldsA ? RelationBHoldsA
                : RelationApart;
            BigInteger[] a = CentreUnits(pathA, (int)depthA);
            BigInteger[] b = CentreUnits(pathB, (int)depthB);
            BigInteger squared = BigInteger.Zero;
            for (int axis = 0; axis < 3; axis++)
            {
                BigInteger d = b[axis] - a[axis];
                squared += d * d;
            }
            BigInteger root = GobboDatum.RootPm;
            return new VoxelComparison(
                relation, GobboDatum.Isqrt((squared * root * root) >> 122), root >> (int)depthA, root >> (int)depthB);
        }

        // ---- Making a record (section 9) ----

        /// <summary>A record of the size line from what a producer states (section 9).</summary>
        public static Record4 MakeRecord(RecordInput4 i)
        {
            if (i == null) throw new ArgumentNullException(nameof(i));
            bool numbers = i.Lat.HasValue || i.Lon.HasValue || i.Alt.HasValue;
            bool letters = i.LatText != null || i.LonText != null || i.AltText != null;
            if (numbers == letters) throw Refuse("the position is given as numbers or as letters, one of the two");
            if (i.PositionError.HasValue && i.PositionErrorText != null)
            {
                throw Refuse("the position error is given as a number or as letters, not both");
            }
            double? error = i.PositionErrorText != null ? DecimalFloat64(i.PositionErrorText) : i.PositionError;
            if (error.HasValue) Line3.ErrorRadiusPm(error.Value);
            BigInteger[] g;
            double lat;
            double lon;
            double? alt;
            if (letters)
            {
                if (i.LatText == null || i.LonText == null) throw Refuse("latitude and longitude are both needed");
                g = GridText(i.LatText, i.LonText, i.AltText);
                lat = DecimalFloat64(i.LatText);
                lon = DecimalFloat64(i.LonText);
                alt = i.AltText == null ? (double?)null : DecimalFloat64(i.AltText);
            }
            else
            {
                if (!i.Lat.HasValue || !i.Lon.HasValue) throw Refuse("latitude and longitude are both needed");
                g = Line3.GridPm(i.Lat.Value, i.Lon.Value, i.Alt ?? 0.0);
                lat = i.Lat.Value;
                lon = i.Lon.Value;
                alt = i.Alt;
            }
            int depth = DepthFor(error);
            BigInteger pathInt = GobboDatum.PathIntFromGobboPm(g, depth);
            var stamp = new Stamp4
            {
                PathInt = pathInt,
                Depth = depth,
                Temporal = ParseTimeCell(i.Time).Text,
                Assignment = i.Assignment,
                Metric = i.Metric,
                Point = i.Point,
                Source = i.Source,
                CreatedAtMs = i.CreatedAtMs,
                FactKind = i.FactKind,
                PositionError = error,
                PointValue = i.PointValue,
                Lat = lat,
                Lon = lon,
                Alt = alt,
                LatText = i.LatText,
                LonText = i.LonText,
                AltText = i.AltText,
                PointError = i.PointError,
            };
            return new Record4(stamp, StampId(stamp), FactId(stamp), Line3.FormatAddress(pathInt, depth));
        }

        // ---- A table (section 12) ----

        /// <summary>One record for every value cell of a table of letters (section 12).</summary>
        public static TableResult RecordsFromTable(
            IReadOnlyList<string> header, IReadOnlyList<IReadOnlyList<string>> rows, TableRoles roles)
        {
            if (header == null) throw new ArgumentNullException(nameof(header));
            if (rows == null) throw new ArgumentNullException(nameof(rows));
            if (roles == null) throw new ArgumentNullException(nameof(roles));
            var at = new Dictionary<string, int>(StringComparer.Ordinal);
            for (int k = 0; k < header.Count; k++)
            {
                if (header[k] == null) throw Refuse("a header cell must be text");
                Text("a header cell", header[k]);
                if (at.ContainsKey(header[k])) throw Refuse("two columns have the same header");
                at[header[k]] = k;
            }
            if (roles.Lat == null || roles.Lon == null || roles.Time == null || roles.Assignment == null)
            {
                throw Refuse("the latitude, longitude, time and Assignment columns must be named");
            }
            var roleNames = new List<string> { roles.Lat, roles.Lon, roles.Time, roles.Assignment };
            if (roles.Height != null) roleNames.Add(roles.Height);
            if (roles.Error != null) roleNames.Add(roles.Error);
            var roleSet = new HashSet<string>(roleNames, StringComparer.Ordinal);
            if (roleSet.Count != roleNames.Count) throw Refuse("one column is named for two roles");
            var named = new List<string>(roleNames);
            if (roles.Metrics != null) named.AddRange(roles.Metrics);
            foreach (string name in named)
            {
                if (name == null || !at.ContainsKey(name)) throw Refuse("the table has no column with the header \"" + name + "\"");
            }
            var valueNames = new List<string>();
            if (roles.Metrics != null)
            {
                valueNames.AddRange(roles.Metrics);
            }
            else
            {
                foreach (string name in header) if (!roleSet.Contains(name)) valueNames.Add(name);
            }
            var valueSet = new HashSet<string>(valueNames, StringComparer.Ordinal);
            if (valueSet.Count != valueNames.Count || valueSet.Overlaps(roleSet))
            {
                throw Refuse("a value column is named twice or is also a role");
            }
            if (roles.Source == null) throw Refuse("source must be text");
            Text("source", roles.Source);
            Line3.CheckTime("createdAt", roles.CreatedAtMs);
            CheckFactKind(roles.FactKind);

            var records = new List<Record4>();
            var refused = new List<RefusedRow>();
            for (int index = 0; index < rows.Count; index++)
            {
                IReadOnlyList<string> row = rows[index];
                try
                {
                    bool whole = row != null && row.Count == header.Count;
                    if (whole) foreach (string cell in row!) whole &= cell != null;
                    if (!whole) throw Refuse("the row does not have one text cell for every column");
                    foreach (string role in new[] { roles.Lat, roles.Lon, roles.Time, roles.Assignment })
                    {
                        if (row![at[role]].Length == 0) throw Refuse("the cell under \"" + role + "\" is empty");
                    }
                    string? Optional(string? name)
                    {
                        if (name == null) return null;
                        string value = row![at[name]];
                        return value.Length == 0 ? null : value;
                    }
                    Record4 Made(string metric, string point) => MakeRecord(new RecordInput4
                    {
                        Time = row![at[roles.Time]],
                        Assignment = row[at[roles.Assignment]],
                        Metric = metric,
                        Point = point,
                        Source = roles.Source,
                        CreatedAtMs = roles.CreatedAtMs,
                        FactKind = roles.FactKind,
                        LatText = row[at[roles.Lat]],
                        LonText = row[at[roles.Lon]],
                        AltText = Optional(roles.Height),
                        PositionErrorText = Optional(roles.Error),
                    });
                    // The place, the time and the Assignment of the row are valid, whatever its values.
                    Made("", "");
                    var made = new List<Record4>();
                    foreach (string name in valueNames)
                    {
                        string value = row![at[name]];
                        if (value.Length != 0) made.Add(Made(name, value));
                    }
                    records.AddRange(made);
                }
                catch (GobboException e)
                {
                    refused.Add(new RefusedRow(index, e.Message));
                }
            }
            return new TableResult(records, refused);
        }
    }
}
