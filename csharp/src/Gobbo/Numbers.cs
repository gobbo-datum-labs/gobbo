// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

using System;
using System.Globalization;
using System.Numerics;
using System.Text;

namespace GobboDatumLabs
{
    /// <summary>
    /// Exact number and text helpers. Every runtime (.NET, .NET Framework,
    /// Mono, Unity) must give the same bits, so nothing here leans on the
    /// runtime's own number formatting or parsing.
    /// </summary>
    internal static class Numbers
    {
        internal static readonly BigInteger Ten = new BigInteger(10);

        internal static bool IsFinite(double d) => !double.IsNaN(d) && !double.IsInfinity(d);

        /// <summary>Number of bits of a non-negative integer (0 for zero).</summary>
        internal static int BitLength(BigInteger n)
        {
            if (n.Sign <= 0) return 0;
            byte[] bytes = n.ToByteArray(); // little-endian, top byte may be a 0 sign byte
            int top = bytes.Length - 1;
            while (top > 0 && bytes[top] == 0) top--;
            int bits = 0;
            for (int b = bytes[top]; b != 0; b >>= 1) bits++;
            return top * 8 + bits;
        }

        internal static BigInteger ParseDigits(string digits) =>
            BigInteger.Parse(digits, NumberStyles.None, CultureInfo.InvariantCulture);

        internal static bool AllDigits(string s)
        {
            if (s.Length == 0) return false;
            foreach (char c in s) if (c < '0' || c > '9') return false;
            return true;
        }

        /// <summary>The correctly rounded (ties to even) double of num / den; both positive.</summary>
        internal static double RationalToDouble(BigInteger num, BigInteger den)
        {
            int shift = 55 - (BitLength(num) - BitLength(den));
            if (shift >= 0) num <<= shift; else den <<= -shift;
            BigInteger q = BigInteger.DivRem(num, den, out BigInteger rem);
            int qBits = BitLength(q);                // 55 or 56
            int topExp = qBits - 1 - shift;          // exponent of the leading bit
            if (topExp > 1023) return double.PositiveInfinity;
            int lsbExp = Math.Max(topExp - 52, -1074);
            int drop = lsbExp + shift;               // always >= 2 here
            if (drop > qBits + 1) return 0.0;
            BigInteger mantBig = q >> drop;
            BigInteger low = q - (mantBig << drop);
            BigInteger half = BigInteger.One << (drop - 1);
            long mant = (long)mantBig;
            int cmp = low.CompareTo(half);
            if (cmp > 0 || (cmp == 0 && (!rem.IsZero || (mant & 1) == 1))) mant++;
            if (mant == 0) return 0.0;
            if (mant >= (1L << 53)) { mant >>= 1; lsbExp++; }
            if (mant < (1L << 52)) return BitConverter.Int64BitsToDouble(mant); // subnormal
            long biased = lsbExp + 52 + 1023;
            if (biased >= 2047) return double.PositiveInfinity;
            return BitConverter.Int64BitsToDouble((biased << 52) | (mant & ((1L << 52) - 1)));
        }

        /// <summary>The double nearest to digits x 10^exp10 (digits >= 0).</summary>
        private static double DecimalToDouble(BigInteger digits, long exp10)
        {
            if (digits.IsZero) return 0.0;
            return exp10 >= 0
                ? RationalToDouble(digits * BigInteger.Pow(Ten, (int)exp10), BigInteger.One)
                : RationalToDouble(digits, BigInteger.Pow(Ten, (int)-exp10));
        }

        /// <summary>
        /// True when the text is a plain decimal number:
        /// [-+]?([0-9]+\.?[0-9]*|\.[0-9]+)([eE][-+]?[0-9]+)?
        /// </summary>
        internal static bool IsNumberText(string t)
        {
            int i = 0, n = t.Length;
            if (i < n && (t[i] == '-' || t[i] == '+')) i++;
            int intDigits = 0, fracDigits = 0;
            while (i < n && t[i] >= '0' && t[i] <= '9') { i++; intDigits++; }
            if (i < n && t[i] == '.')
            {
                i++;
                while (i < n && t[i] >= '0' && t[i] <= '9') { i++; fracDigits++; }
            }
            if (intDigits == 0 && fracDigits == 0) return false;
            if (i < n && (t[i] == 'e' || t[i] == 'E'))
            {
                i++;
                if (i < n && (t[i] == '-' || t[i] == '+')) i++;
                int expDigits = 0;
                while (i < n && t[i] >= '0' && t[i] <= '9') { i++; expDigits++; }
                if (expDigits == 0) return false;
            }
            return i == n;
        }

        /// <summary>
        /// The correctly rounded double of a text accepted by <see cref="IsNumberText"/>.
        /// Too large gives infinity; too small gives zero.
        /// </summary>
        internal static double ParseNumberText(string t)
        {
            int i = 0, n = t.Length;
            bool negative = false;
            if (t[i] == '-' || t[i] == '+') { negative = t[i] == '-'; i++; }
            var digits = new StringBuilder();
            long fracLen = 0;
            while (i < n && t[i] >= '0' && t[i] <= '9') digits.Append(t[i++]);
            if (i < n && t[i] == '.')
            {
                i++;
                while (i < n && t[i] >= '0' && t[i] <= '9') { digits.Append(t[i++]); fracLen++; }
            }
            BigInteger exp = BigInteger.Zero;
            if (i < n)
            {
                i++; // e
                bool expNegative = false;
                if (t[i] == '-' || t[i] == '+') { expNegative = t[i] == '-'; i++; }
                exp = ParseDigits(t.Substring(i));
                if (expNegative) exp = -exp;
            }
            int lead = 0;
            while (lead < digits.Length && digits[lead] == '0') lead++;
            string sig = digits.ToString(lead, digits.Length - lead);
            double value;
            if (sig.Length == 0)
            {
                value = 0.0;
            }
            else
            {
                BigInteger exp10 = exp - fracLen;
                BigInteger magnitude = exp10 + sig.Length; // value < 10^magnitude
                if (magnitude > 310) value = double.PositiveInfinity;
                else if (magnitude < -330) value = 0.0;
                else value = DecimalToDouble(ParseDigits(sig), (long)exp10);
            }
            return negative ? -value : value;
        }

        /// <summary>A double formatted exactly as ECMAScript Number::toString(10). The caller rejects non-finite values.</summary>
        internal static string JsNumberString(double d)
        {
            if (d == 0.0) return "0";
            bool negative = d < 0;
            double a = Math.Abs(d);
            long bits = BitConverter.DoubleToInt64Bits(a);
            int rawExp = (int)((bits >> 52) & 0x7ff);
            long frac = bits & 0x000fffffffffffffL;
            long mantissa = rawExp == 0 ? frac : frac | (1L << 52);
            int e = rawExp == 0 ? -1074 : rawExp - 1075;

            // The exact value is all x 10^-scale.
            BigInteger all = e >= 0 ? new BigInteger(mantissa) << e : mantissa * BigInteger.Pow(5, -e);
            int scale = e >= 0 ? 0 : -e;
            string allDigits = all.ToString(CultureInfo.InvariantCulture);
            int len = allDigits.Length;

            // The shortest run of digits that reads back as the same double.
            BigInteger shortest = all;
            int shortestExp = -scale;
            for (int k = 1; k <= 17 && k < len; k++)
            {
                BigInteger unit = BigInteger.Pow(Ten, len - k);
                BigInteger q = BigInteger.DivRem(all, unit, out BigInteger r);
                int cmp = (r * 2).CompareTo(unit);
                if (cmp > 0 || (cmp == 0 && !q.IsEven)) q += 1;
                int qExp = len - k - scale;
                if (DecimalToDouble(q, qExp) == a)
                {
                    shortest = q;
                    shortestExp = qExp;
                    break;
                }
            }
            string digits = shortest.ToString(CultureInfo.InvariantCulture);
            int trimmed = digits.Length;
            while (trimmed > 1 && digits[trimmed - 1] == '0') trimmed--;
            shortestExp += digits.Length - trimmed;
            digits = digits.Substring(0, trimmed);

            int count = digits.Length;
            int point = count + shortestExp; // position of the decimal point
            string result;
            if (point >= count && point <= 21) result = digits + new string('0', point - count);
            else if (point >= 1 && point <= 21) result = digits.Substring(0, point) + "." + digits.Substring(point);
            else if (point >= -5 && point <= 0) result = "0." + new string('0', -point) + digits;
            else
            {
                int exp = point - 1;
                string m = count > 1 ? digits.Substring(0, 1) + "." + digits.Substring(1) : digits;
                result = m + "e" + (exp >= 0 ? "+" : "-") + Math.Abs(exp).ToString(CultureInfo.InvariantCulture);
            }
            return negative ? "-" + result : result;
        }

        private static bool IsJsSpace(char c) =>
            c == ' ' || (c >= '\t' && c <= '\r') || c == '\u00A0' || c == '\u1680' ||
            (c >= '\u2000' && c <= '\u200A') || c == '\u2028' || c == '\u2029' ||
            c == '\u202F' || c == '\u205F' || c == '\u3000' || c == '\uFEFF';

        /// <summary>Drop leading and trailing white space, by the ECMAScript list.</summary>
        internal static string Trim(string s)
        {
            int a = 0, b = s.Length;
            while (a < b && IsJsSpace(s[a])) a++;
            while (b > a && IsJsSpace(s[b - 1])) b--;
            return s.Substring(a, b - a);
        }

        /// <summary>Drop leading and trailing spaces (U+0020) only.</summary>
        internal static string TrimSpaces(string s) => s.Trim(' ');

        /// <summary>The text before the first full stop.</summary>
        internal static string BeforeDot(string s)
        {
            int dot = s.IndexOf('.');
            return dot < 0 ? s : s.Substring(0, dot);
        }
    }
}
