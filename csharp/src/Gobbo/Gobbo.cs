// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

/*
 * Gobbo STAMP for C# and .NET.
 *
 * The parts of the Gobbo STAMP Standard that give every STAMP the same
 * identity and the same words in every language: the stampv:2 canonical
 * string and stamp_id, the STAMP sentence with its E-STAMP future tense,
 * and E-STAMP scoring. Held to the shared pack in ../conformance.
 */

using System;
using System.Collections.Generic;
using System.Globalization;
using System.Numerics;
using System.Security.Cryptography;
using System.Text;

namespace GobboDatumLabs
{
    /// <summary>Raised for any input the standard says must be refused.</summary>
    public sealed class GobboException : ArgumentException
    {
        /// <summary>Create the exception with its message.</summary>
        public GobboException(string message) : base(message) { }
    }

    /// <summary>The 14-field tuple hashed into a stamp_id (the datum id is fixed).</summary>
    public sealed class CanonicalStampInput
    {
        /// <summary>The Gobbo Voxel path as octal digits.</summary>
        public string? PathOct { get; set; }
        /// <summary>The Gobbo Voxel path as a decimal integer.</summary>
        public string PathInt { get; set; } = "";
        /// <summary>Depth of the Gobbo Voxel.</summary>
        public long Depth { get; set; }
        /// <summary>Integer milliseconds since the Unix epoch, UTC.</summary>
        public long TemporalMs { get; set; }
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
        public string Source { get; set; } = "";
        /// <summary>Integer milliseconds since the Unix epoch, UTC.</summary>
        public long CreatedAtMs { get; set; }
    }

    /// <summary>Present tense for a STAMP; future tense for an E-STAMP (a forecast).</summary>
    public enum Tense
    {
        /// <summary>A STAMP.</summary>
        Present,
        /// <summary>An E-STAMP.</summary>
        Future,
    }

    /// <summary>What the STAMP sentence is built from. Null parts are left out.</summary>
    public sealed class SentenceInput
    {
        /// <summary>The Gobbo Voxel path as octal digits.</summary>
        public string? PathOct { get; set; }
        /// <summary>The Gobbo Voxel path as a decimal integer, used when there is no octal path.</summary>
        public string? PathInt { get; set; }
        /// <summary>Depth of the Gobbo Voxel.</summary>
        public long Depth { get; set; }
        /// <summary>ISO-8601 time or a lossless epoch integer string.</summary>
        public string Time { get; set; } = "";
        /// <summary>Who or what the fact is about.</summary>
        public string Assignment { get; set; } = "";
        /// <summary>What was measured.</summary>
        public string Metric { get; set; } = "";
        /// <summary>The value, as text.</summary>
        public string Point { get; set; } = "";
        /// <summary>The unit of the Point.</summary>
        public string? PointUnit { get; set; }
        /// <summary>One-sigma uncertainty of the Point, in the same unit.</summary>
        public double? PointError { get; set; }
        /// <summary>Where the fact came from.</summary>
        public string? Source { get; set; }
        /// <summary>Present for a STAMP, future for an E-STAMP.</summary>
        public Tense Tense { get; set; } = Tense.Present;
        /// <summary>E-STAMP only: when the forecast was made.</summary>
        public string? IssuedAt { get; set; }
    }

    /// <summary>The fields of a STAMP that scoring reads.</summary>
    public sealed class ScorableStamp
    {
        /// <summary>The stamp_id.</summary>
        public string StampId { get; set; } = "";
        /// <summary>The Gobbo Voxel path as a decimal integer.</summary>
        public string PathInt { get; set; } = "";
        /// <summary>Depth of the Gobbo Voxel.</summary>
        public int Depth { get; set; }
        /// <summary>The time the fact is about, integer milliseconds since the Unix epoch.</summary>
        public long TemporalMs { get; set; }
        /// <summary>Who or what the fact is about.</summary>
        public string Assignment { get; set; } = "";
        /// <summary>What was measured.</summary>
        public string Metric { get; set; } = "";
        /// <summary>The value, as text.</summary>
        public string Point { get; set; } = "";
        /// <summary>The unit of the Point.</summary>
        public string? PointUnit { get; set; }
        /// <summary>One-sigma uncertainty of the Point.</summary>
        public double? PointError { get; set; }
        /// <summary>Where the fact came from.</summary>
        public string Source { get; set; } = "";
        /// <summary>When the record was made, integer milliseconds since the Unix epoch.</summary>
        public long CreatedAtMs { get; set; }
        /// <summary>E-STAMP only: when the forecast was made.</summary>
        public long? IssuedAtMs { get; set; }
        /// <summary>The fact kind; "estimate" marks an E-STAMP.</summary>
        public string FactKind { get; set; } = "";
    }

    /// <summary>How an E-STAMP compared with the STAMP it predicted.</summary>
    public sealed class EStampScore
    {
        internal EStampScore(
            string estampId, string stampId, double error, double absError, double leadTimeS,
            double? combinedSigma, double? z, bool? withinError, string commonPathInt, int commonDepth, string sentence)
        {
            EStampId = estampId; StampId = stampId; Error = error; AbsError = absError; LeadTimeS = leadTimeS;
            CombinedSigma = combinedSigma; Z = z; WithinError = withinError;
            CommonPathInt = commonPathInt; CommonDepth = commonDepth; Sentence = sentence;
        }

        /// <summary>The stamp_id of the E-STAMP.</summary>
        public string EStampId { get; }
        /// <summary>The stamp_id of the observed STAMP.</summary>
        public string StampId { get; }
        /// <summary>Observed minus forecast.</summary>
        public double Error { get; }
        /// <summary>The size of the error.</summary>
        public double AbsError { get; }
        /// <summary>Seconds between the forecast being made and the time it is about.</summary>
        public double LeadTimeS { get; }
        /// <summary>The two stated errors combined, when at least one is stated.</summary>
        public double? CombinedSigma { get; }
        /// <summary>The error divided by the combined sigma.</summary>
        public double? Z { get; }
        /// <summary>Whether the error is inside the combined sigma.</summary>
        public bool? WithinError { get; }
        /// <summary>The Gobbo Voxel both STAMPs are in.</summary>
        public string CommonPathInt { get; }
        /// <summary>The depth of that Gobbo Voxel.</summary>
        public int CommonDepth { get; }
        /// <summary>The result in words.</summary>
        public string Sentence { get; }
    }

    /// <summary>The stampv:2 canonical string and stamp_id, the STAMP sentence and E-STAMP scoring.</summary>
    public static class Gobbo
    {
        /// <summary>The datum id hashed into every stamp_id.</summary>
        public const string DatumId = "gobbo:v1";
        /// <summary>The first line of the canonical string.</summary>
        public const string CanonicalV2VersionLine = "stampv:2";
        /// <summary>The fact kind of an E-STAMP.</summary>
        public const string FactKindEstimate = "estimate";

        private const long MaxSafeInteger = 9007199254740991L;
        private static readonly UTF8Encoding Utf8 = new UTF8Encoding(false);

        internal static byte[] Utf8Bytes(string s) => Utf8.GetBytes(s);

        internal static string NormalizeField(string field, string value)
        {
            bool ascii = true;
            foreach (char c in value) if (c > 0x7F) { ascii = false; break; }
            string nfc;
            if (ascii)
            {
                nfc = value;
            }
            else
            {
                try
                {
                    nfc = value.Normalize(NormalizationForm.FormC);
                }
                catch (ArgumentException)
                {
                    throw new GobboException("stampv:2 field \"" + field + "\" is not valid Unicode text");
                }
            }
            foreach (char c in nfc)
            {
                if (c <= 0x1F || c == 0x7F)
                {
                    throw new GobboException(
                        "stampv:2 field \"" + field + "\" contains forbidden control character U+" +
                        ((int)c).ToString("X4", CultureInfo.InvariantCulture));
                }
            }
            return nfc;
        }

        /// <summary>Format a double exactly as ECMAScript Number::toString(10).</summary>
        public static string JsNumberString(double d)
        {
            if (!Numbers.IsFinite(d))
            {
                throw new GobboException("stampv:2 rejects non-finite numeric field value: " +
                    (double.IsNaN(d) ? "NaN" : d > 0 ? "Infinity" : "-Infinity"));
            }
            return Numbers.JsNumberString(d);
        }

        private static BigInteger? TemporalMsBig(string temporal)
        {
            string intPart = Numbers.BeforeDot(Numbers.Trim(temporal));
            if (!Numbers.AllDigits(intPart)) return null;
            BigInteger big = Numbers.ParseDigits(intPart);
            int n = intPart.Length;
            if (n >= 22) return big / 1_000_000_000_000L;
            if (n >= 17) return big / 1_000_000L;
            if (n >= 15) return big / 1_000L;
            if (n >= 12) return big;
            return big * 1000;
        }

        /// <summary>
        /// Floor a lossless epoch string (seconds through femtoseconds, scale by
        /// digit count) to integer Unix milliseconds. Null when it is not an
        /// integer string or does not fit 64 bits.
        /// </summary>
        public static long? TemporalMsFromTemporal(string temporal)
        {
            if (temporal == null) throw new ArgumentNullException(nameof(temporal));
            BigInteger? ms = TemporalMsBig(temporal);
            if (ms == null || ms.Value > long.MaxValue) return null;
            return (long)ms.Value;
        }

        internal static string Line(string key, string value) =>
            key + ":" + Utf8.GetByteCount(value).ToString(CultureInfo.InvariantCulture) + ":" + value;

        private static string IntegerField(string field, long v)
        {
            if (v > MaxSafeInteger || v < -MaxSafeInteger)
            {
                throw new GobboException("stampv:2 field \"" + field + "\" exceeds the IEEE-754 safe-integer range: " +
                    v.ToString(CultureInfo.InvariantCulture));
            }
            return v.ToString(CultureInfo.InvariantCulture);
        }

        private static string OptionalNumber(double? v) => v.HasValue ? JsNumberString(v.Value) : "";

        /// <summary>Build the frozen stampv:2 canonical string.</summary>
        public static string ToCanonicalStringV2(CanonicalStampInput s)
        {
            if (s == null) throw new ArgumentNullException(nameof(s));
            if (s.Depth < 0)
            {
                throw new GobboException("stampv:2 field \"depth\" must be >= 0, got: " +
                    s.Depth.ToString(CultureInfo.InvariantCulture));
            }
            return string.Join("\n", new[]
            {
                CanonicalV2VersionLine,
                Line("datumId", DatumId),
                Line("pathOct", NormalizeField("pathOct", s.PathOct ?? "")),
                Line("pathInt", NormalizeField("pathInt", s.PathInt)),
                Line("depth", IntegerField("depth", s.Depth)),
                Line("temporal", IntegerField("temporalMs", s.TemporalMs)),
                Line("assignment", NormalizeField("assignment", s.Assignment)),
                Line("metric", NormalizeField("metric", s.Metric)),
                Line("point", NormalizeField("point", s.Point)),
                Line("pointValue", NormalizeField("pointValue", s.PointValue ?? "")),
                Line("lat", OptionalNumber(s.Lat)),
                Line("lon", OptionalNumber(s.Lon)),
                Line("alt", OptionalNumber(s.Alt)),
                Line("source", NormalizeField("source", s.Source)),
                Line("createdAt", IntegerField("createdAtMs", s.CreatedAtMs)),
            });
        }

        internal static byte[] Sha256(byte[] data)
        {
            using (SHA256 sha = SHA256.Create()) return sha.ComputeHash(data);
        }

        /// <summary>SHA-256 over the UTF-8 canonical bytes, 64 lowercase hex characters.</summary>
        public static string ComputeStampId(string canonical)
        {
            if (canonical == null) throw new ArgumentNullException(nameof(canonical));
            byte[] digest = Sha256(Utf8.GetBytes(canonical));
            const string hex = "0123456789abcdef";
            var sb = new StringBuilder(64);
            foreach (byte b in digest) sb.Append(hex[b >> 4]).Append(hex[b & 15]);
            return sb.ToString();
        }

        /// <summary>stamp_id for a canonical input tuple.</summary>
        public static string StampIdV2(CanonicalStampInput s) => ComputeStampId(ToCanonicalStringV2(s));

        // -- Time ---------------------------------------------------------------

        private const long MsPerDay = 86_400_000L;
        /// <summary>The largest time ECMAScript can hold, in milliseconds either side of the epoch.</summary>
        private const long MaxTimeMs = 8_640_000_000_000_000L;

        private static long DaysFromCivil(long y, int m, int d)
        {
            y -= m <= 2 ? 1 : 0;
            long era = (y >= 0 ? y : y - 399) / 400;
            long yoe = y - era * 400;
            long doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
            long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
            return era * 146097 + doe - 719468;
        }

        private static string IsoFromMs(long ms)
        {
            long days = ms / MsPerDay;
            long rem = ms % MsPerDay;
            if (rem < 0) { rem += MsPerDay; days--; }
            long z = days + 719468;
            long era = (z >= 0 ? z : z - 146096) / 146097;
            long doe = z - era * 146097;
            long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
            long y = yoe + era * 400;
            long doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
            long mp = (5 * doy + 2) / 153;
            long d = doy - (153 * mp + 2) / 5 + 1;
            long m = mp < 10 ? mp + 3 : mp - 9;
            if (m <= 2) y++;
            CultureInfo inv = CultureInfo.InvariantCulture;
            string year = y >= 0 && y <= 9999
                ? y.ToString("D4", inv)
                : (y < 0 ? "-" : "+") + Math.Abs(y).ToString("D6", inv);
            return year + "-" + m.ToString("D2", inv) + "-" + d.ToString("D2", inv) + "T" +
                (rem / 3_600_000).ToString("D2", inv) + ":" + (rem / 60_000 % 60).ToString("D2", inv) + ":" +
                (rem / 1000 % 60).ToString("D2", inv) + "." + (rem % 1000).ToString("D3", inv) + "Z";
        }

        private static bool Digits(string s, int at, int count, out int value)
        {
            value = 0;
            if (at + count > s.Length) return false;
            for (int i = at; i < at + count; i++)
            {
                char c = s[i];
                if (c < '0' || c > '9') return false;
                value = value * 10 + (c - '0');
            }
            return true;
        }

        /// <summary>
        /// yyyy-MM-ddTHH:mm[:ss[.fraction]][Z|+hh:mm|-hh:mm] to Unix milliseconds.
        /// No zone means UTC. Null for any other shape or a date that does not exist.
        /// </summary>
        private static long? ParseIsoMs(string raw)
        {
            if (!Digits(raw, 0, 4, out int year) || raw.Length < 16 || raw[4] != '-' ||
                !Digits(raw, 5, 2, out int month) || raw[7] != '-' || !Digits(raw, 8, 2, out int day) ||
                raw[10] != 'T' || !Digits(raw, 11, 2, out int hour) || raw[13] != ':' ||
                !Digits(raw, 14, 2, out int minute))
            {
                return null;
            }
            int i = 16;
            int second = 0;
            long ms = 0;
            if (i < raw.Length && raw[i] == ':')
            {
                if (!Digits(raw, i + 1, 2, out second)) return null;
                i += 3;
                if (i < raw.Length && raw[i] == '.')
                {
                    int start = ++i;
                    while (i < raw.Length && raw[i] >= '0' && raw[i] <= '9') i++;
                    if (i == start) return null;
                    string frac = (raw.Substring(start, i - start) + "00").Substring(0, 3);
                    ms = int.Parse(frac, NumberStyles.None, CultureInfo.InvariantCulture);
                }
            }
            long offsetMin = 0;
            if (i < raw.Length)
            {
                if (raw[i] == 'Z')
                {
                    i++;
                }
                else if (raw[i] == '+' || raw[i] == '-')
                {
                    if (!Digits(raw, i + 1, 2, out int oh) || i + 3 >= raw.Length || raw[i + 3] != ':' ||
                        !Digits(raw, i + 4, 2, out int om))
                    {
                        return null;
                    }
                    offsetMin = oh * 60 + om;
                    if (raw[i] == '-') offsetMin = -offsetMin;
                    i += 6;
                }
                if (i != raw.Length) return null;
            }
            if (month < 1 || month > 12 || day < 1 || hour > 23 || minute > 59 || second > 59) return null;
            bool leap = year % 4 == 0 && (year % 100 != 0 || year % 400 == 0);
            int[] lengths = { 31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31 };
            if (day > lengths[month - 1]) return null;
            long seconds = DaysFromCivil(year, month, day) * 86400L + hour * 3600L + minute * 60L + second;
            return seconds * 1000 - offsetMin * 60_000L + ms;
        }

        /// <summary>ISO-8601 UTC with milliseconds for a parseable time; the text itself otherwise.</summary>
        public static string FormatTimePhrase(string temporal)
        {
            if (temporal == null) throw new ArgumentNullException(nameof(temporal));
            string raw = Numbers.Trim(temporal);
            BigInteger? epoch = TemporalMsBig(raw);
            if (epoch != null && epoch.Value <= MaxTimeMs) return IsoFromMs((long)epoch.Value);
            long? parsed = ParseIsoMs(raw);
            return parsed.HasValue ? IsoFromMs(parsed.Value) : raw;
        }

        private static string Possessive(string assignment)
        {
            string s = Numbers.Trim(assignment);
            if (s.Length == 0) return "unknown's";
            char last = s[s.Length - 1];
            return last == 's' || last == 'S' ? s + "'" : s + "'s";
        }

        /// <summary>Build the STAMP sentence (present tense) or its E-STAMP future tense.</summary>
        public static string BuildStampSentence(SentenceInput i)
        {
            if (i == null) throw new ArgumentNullException(nameof(i));
            string voxel = !string.IsNullOrEmpty(i.PathOct) ? i.PathOct!
                : !string.IsNullOrEmpty(i.PathInt) ? i.PathInt! : "0";
            string unit = Numbers.Trim(i.PointUnit ?? "");
            string value = Numbers.Trim(unit.Length == 0 ? i.Point : i.Point + " " + unit);
            if (value.Length == 0) value = "—";
            string metric = Numbers.Trim(i.Metric.Length == 0 ? "value" : i.Metric);
            string verb = i.Tense == Tense.Future ? "will be" : "of";
            var sb = new StringBuilder();
            sb.Append("At ").Append(voxel).Append('@').Append(i.Depth.ToString(CultureInfo.InvariantCulture))
                .Append(" at ").Append(FormatTimePhrase(i.Time)).Append(", ").Append(Possessive(i.Assignment))
                .Append(' ').Append(metric).Append(' ').Append(verb).Append(' ').Append(value);
            if (i.PointError.HasValue)
            {
                double e = i.PointError.Value;
                if (!Numbers.IsFinite(e) || e < 0)
                {
                    throw new GobboException("point error must be a finite number >= 0");
                }
                sb.Append(" ±").Append(Numbers.JsNumberString(e));
            }
            string source = Numbers.Trim(i.Source ?? "");
            if (source.Length != 0) sb.Append(", per ").Append(source);
            if (i.Tense == Tense.Future && !string.IsNullOrEmpty(i.IssuedAt))
            {
                sb.Append(", issued ").Append(FormatTimePhrase(i.IssuedAt!));
            }
            return sb.Append('.').ToString();
        }

        // -- E-STAMP scoring ----------------------------------------------------

        private static double? ParsePoint(string p)
        {
            string t = Numbers.Trim(p);
            if (!Numbers.IsNumberText(t)) return null;
            double v = Numbers.ParseNumberText(t);
            return Numbers.IsFinite(v) ? v : (double?)null;
        }

        private static BigInteger Ancestor(string pathInt, int depth, int toDepth)
        {
            if (!Numbers.AllDigits(pathInt))
            {
                throw new GobboException("pathInt is not a non-negative integer: " + pathInt);
            }
            return Numbers.ParseDigits(pathInt) >> (3 * (depth - toDepth));
        }

        /// <summary>Score an E-STAMP against the real STAMP for the same place, time, subject and metric.</summary>
        public static EStampScore ScoreEStamp(ScorableStamp estamp, ScorableStamp observed, long timeToleranceMs = 0)
        {
            if (estamp == null) throw new ArgumentNullException(nameof(estamp));
            if (observed == null) throw new ArgumentNullException(nameof(observed));
            if (estamp.FactKind != FactKindEstimate)
            {
                throw new GobboException("first argument must be an E-STAMP (fact kind 'estimate')");
            }
            if (observed.FactKind == FactKindEstimate)
            {
                throw new GobboException("second argument must be an observation, not another E-STAMP");
            }
            if (!string.Equals(estamp.Assignment, observed.Assignment, StringComparison.Ordinal))
            {
                throw new GobboException("assignment differs");
            }
            if (!string.Equals(estamp.Metric, observed.Metric, StringComparison.Ordinal))
            {
                throw new GobboException("metric differs");
            }
            string eu = estamp.PointUnit ?? "";
            string ou = observed.PointUnit ?? "";
            if (eu.Length != 0 && ou.Length != 0 && !string.Equals(eu, ou, StringComparison.Ordinal))
            {
                throw new GobboException("unit differs");
            }
            if (BigInteger.Abs(new BigInteger(estamp.TemporalMs) - observed.TemporalMs) > timeToleranceMs)
            {
                throw new GobboException("valid times differ by more than the tolerance");
            }
            int commonDepth = Math.Min(estamp.Depth, observed.Depth);
            BigInteger a = Ancestor(estamp.PathInt, estamp.Depth, commonDepth);
            if (a != Ancestor(observed.PathInt, observed.Depth, commonDepth))
            {
                throw new GobboException("the two STAMPs are in different Gobbo Voxels");
            }
            double? forecast = ParsePoint(estamp.Point);
            double? actual = ParsePoint(observed.Point);
            if (forecast == null || actual == null) throw new GobboException("only numeric Points can be scored");
            double error = actual.Value - forecast.Value;

            var sigmas = new List<double>(2);
            if (estamp.PointError.HasValue) sigmas.Add(estamp.PointError.Value);
            if (observed.PointError.HasValue) sigmas.Add(observed.PointError.Value);
            double? combined = null;
            if (sigmas.Count != 0)
            {
                double sum = 0.0;
                foreach (double s in sigmas) sum += s * s;
                combined = Math.Sqrt(sum);
            }
            double? z = combined.HasValue && combined.Value != 0.0 ? error / combined.Value : (double?)null;
            bool? within = combined.HasValue ? Math.Abs(error) <= combined.Value : (bool?)null;
            double leadS = (estamp.TemporalMs - (estamp.IssuedAtMs ?? estamp.CreatedAtMs)) / 1000.0;
            string unit = eu.Length != 0 ? eu : ou;
            string u = unit.Length == 0 ? "" : " " + unit;
            string verdict = within == true ? "within its ±" : within == false ? "outside its ±" : "with no stated ±";
            string sentence = estamp.Source + "'s forecast of " + estamp.Assignment + "'s " + estamp.Metric + " was " +
                JsNumberString(forecast.Value) + u + "; " + observed.Source + " observed " +
                JsNumberString(actual.Value) + u + ", an error of " + JsNumberString(error) + u + ", " + verdict +
                ", " + JsNumberString(leadS) + " s ahead.";
            return new EStampScore(
                estamp.StampId, observed.StampId, error, Math.Abs(error), leadS, combined, z, within,
                a.ToString(CultureInfo.InvariantCulture), commonDepth, sentence);
        }
    }
}
