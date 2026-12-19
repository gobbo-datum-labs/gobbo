// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

using System;
using System.Collections.Generic;
using System.Globalization;
using System.Numerics;
using System.Text;

namespace GobboDatumLabs
{
    /// <summary>A point in ECEF, integer picometres.</summary>
    public readonly struct EcefPm : IEquatable<EcefPm>
    {
        /// <summary>Create a point from its three axes.</summary>
        public EcefPm(BigInteger x, BigInteger y, BigInteger z) { X = x; Y = y; Z = z; }
        /// <summary>X in picometres.</summary>
        public BigInteger X { get; }
        /// <summary>Y in picometres.</summary>
        public BigInteger Y { get; }
        /// <summary>Z in picometres.</summary>
        public BigInteger Z { get; }
        /// <inheritdoc/>
        public bool Equals(EcefPm other) => X == other.X && Y == other.Y && Z == other.Z;
        /// <inheritdoc/>
        public override bool Equals(object? obj) => obj is EcefPm other && Equals(other);
        /// <inheritdoc/>
        public override int GetHashCode() => X.GetHashCode() ^ (Y.GetHashCode() * 397) ^ (Z.GetHashCode() * 7919);
        /// <inheritdoc/>
        public override string ToString() => "(" + X + ", " + Y + ", " + Z + ")";
    }

    /// <summary>A Gobbo Voxel address: the integer path and its depth, always together.</summary>
    public readonly struct Voxel : IEquatable<Voxel>
    {
        /// <summary>Create an address from its path and depth.</summary>
        public Voxel(BigInteger pathInt, int depth) { PathInt = pathInt; Depth = depth; }
        /// <summary>The integer path.</summary>
        public BigInteger PathInt { get; }
        /// <summary>The depth, 0 to 60.</summary>
        public int Depth { get; }
        /// <summary>The path as octal digits, one per level, left-padded to the depth.</summary>
        public string PathOct => GobboDatum.PathIntToPathOct(PathInt, Depth);
        /// <inheritdoc/>
        public bool Equals(Voxel other) => Depth == other.Depth && PathInt == other.PathInt;
        /// <inheritdoc/>
        public override bool Equals(object? obj) => obj is Voxel other && Equals(other);
        /// <inheritdoc/>
        public override int GetHashCode() => PathInt.GetHashCode() ^ (Depth * 397);
        /// <inheritdoc/>
        public override string ToString() => PathOct + "@" + Depth.ToString(CultureInfo.InvariantCulture);
    }

    /// <summary>
    /// Exact bounds of a Gobbo Voxel in Gobbo picometres: the lowest value inside
    /// on each axis (x, y, z), and the first value outside.
    /// </summary>
    public sealed class BoundsPm
    {
        internal BoundsPm(BigInteger[] min, BigInteger[] max) { Min = min; Max = max; }
        /// <summary>The lowest value inside, on x, y and z.</summary>
        public IReadOnlyList<BigInteger> Min { get; }
        /// <summary>The first value outside, on x, y and z.</summary>
        public IReadOnlyList<BigInteger> Max { get; }
    }

    /// <summary>
    /// Every intermediate of the latitude, longitude, altitude to ECEF steps at
    /// the 10^30 scale. The conformance pack pins each one.
    /// </summary>
    public sealed class EcefFxTrace
    {
        internal EcefFxTrace(
            BigInteger phiFx, BigInteger lambdaFx, BigInteger sinPhiFx, BigInteger cosPhiFx,
            BigInteger sinLambdaFx, BigInteger cosLambdaFx, BigInteger wFx, BigInteger nFx, BigInteger nReducedFx,
            BigInteger xFx, BigInteger yFx, BigInteger zFx)
        {
            PhiFx = phiFx; LambdaFx = lambdaFx; SinPhiFx = sinPhiFx; CosPhiFx = cosPhiFx;
            SinLambdaFx = sinLambdaFx; CosLambdaFx = cosLambdaFx; WFx = wFx; NFx = nFx; NReducedFx = nReducedFx;
            XFx = xFx; YFx = yFx; ZFx = zFx;
        }
#pragma warning disable CS1591 // each is the named step of the transform specification
        public BigInteger PhiFx { get; }
        public BigInteger LambdaFx { get; }
        public BigInteger SinPhiFx { get; }
        public BigInteger CosPhiFx { get; }
        public BigInteger SinLambdaFx { get; }
        public BigInteger CosLambdaFx { get; }
        public BigInteger WFx { get; }
        public BigInteger NFx { get; }
        public BigInteger NReducedFx { get; }
        public BigInteger XFx { get; }
        public BigInteger YFx { get; }
        public BigInteger ZFx { get; }
#pragma warning restore CS1591
    }

    /// <summary>
    /// The local GHN frame at an ECEF point: unit vectors north (N-Line), east
    /// and down (G-Line, toward the Earth's centre).
    /// </summary>
    public sealed class GhnBasis
    {
        internal GhnBasis(double[] north, double[] east, double[] down) { North = north; East = east; Down = down; }
        /// <summary>North, as x, y, z.</summary>
        public IReadOnlyList<double> North { get; }
        /// <summary>East, as x, y, z.</summary>
        public IReadOnlyList<double> East { get; }
        /// <summary>Down, as x, y, z.</summary>
        public IReadOnlyList<double> Down { get; }
    }

    /// <summary>Gobbo Azimuth (traverse), Gobbo Tilt and distance of an ECEF offset.</summary>
    public readonly struct TwoTd
    {
        /// <summary>Create the result from its three parts.</summary>
        public TwoTd(double traverseDeg, double tiltDeg, double distanceM)
        {
            TraverseDeg = traverseDeg; TiltDeg = tiltDeg; DistanceM = distanceM;
        }
        /// <summary>Gobbo Azimuth in degrees, 0 to 360.</summary>
        public double TraverseDeg { get; }
        /// <summary>Gobbo Tilt in degrees, 0 to 180.</summary>
        public double TiltDeg { get; }
        /// <summary>Distance in metres.</summary>
        public double DistanceM { get; }
    }

    /// <summary>
    /// Input of the retired stampv:1 canonical string. Kept only to check the
    /// ids of STAMPs minted before stampv:2; never mint with it.
    /// </summary>
    public sealed class CanonicalV1Input
    {
#pragma warning disable CS1591 // the same members as CanonicalStampInput
        public string? PathOct { get; set; }
        public string PathInt { get; set; } = "";
        public long Depth { get; set; }
        public string Temporal { get; set; } = "";
        public string Assignment { get; set; } = "";
        public string Metric { get; set; } = "";
        public string Point { get; set; } = "";
        public string? PointValue { get; set; }
        public double? Lat { get; set; }
        public double? Lon { get; set; }
        public double? Alt { get; set; }
        public string Source { get; set; } = "";
        public long CreatedAtMs { get; set; }
#pragma warning restore CS1591
    }

    /// <summary>
    /// The Gobbo 9D Voxel Datum: latitude, longitude and altitude to the Gobbo
    /// Voxel address (spec/GOBBO_DATUM_V2_EXACT_TRANSFORM.md).
    ///
    /// Everything that decides an address is integer arithmetic at a fixed scale
    /// of 10^30, so the same input gives the same Gobbo Voxel on every machine.
    /// The double helpers (ECEF metres, the GHN frame, Gobbo Azimuth and Tilt, the
    /// segment walk) are for display and vectors and never decide an address.
    /// </summary>
    public static class GobboDatum
    {
        /// <summary>Deepest level of the Gobbo Voxel tree.</summary>
        public const int MaxDepth = 60;
        /// <summary>Edge of the root Gobbo Voxel in metres.</summary>
        public const double RootMeters = 1_000_000_000.0;
        /// <summary>Offset from ECEF to Gobbo coordinates in metres (the root centre).</summary>
        public const double CenterMeters = RootMeters / 2;

        private static readonly BigInteger Zero = BigInteger.Zero;
        private static readonly BigInteger One = BigInteger.One;
        private static readonly BigInteger Two = new BigInteger(2);

        internal static readonly BigInteger Fx = BigInteger.Pow(10, 30);
        internal static readonly BigInteger FxPerPm = BigInteger.Pow(10, 18);
        internal static readonly BigInteger PiFx = ParseDecimalToFx("3.141592653589793238462643383279502884197");
        internal static readonly BigInteger HalfPiFx = RoundDiv(PiFx, Two);
        private static readonly BigInteger AFx = ParseDecimalToFx("6378137");
        private static readonly BigInteger BFx = ParseDecimalToFx("6356752.314245");
        internal static readonly BigInteger E2Fx = Fx - RoundDiv(BFx * BFx, RoundDiv(AFx * AFx, Fx));
        private static readonly BigInteger OneMinusE2Fx = Fx - E2Fx;
        internal static readonly BigInteger RootPm = BigInteger.Pow(10, 21);
        internal static readonly BigInteger OffsetPm = 5 * BigInteger.Pow(10, 20);

        /// <summary>Floor division, d &gt; 0.</summary>
        public static BigInteger FloorDiv(BigInteger n, BigInteger d)
        {
            BigInteger q = BigInteger.DivRem(n, d, out BigInteger r);
            return n.Sign < 0 && !r.IsZero ? q - One : q;
        }

        /// <summary>The one rounding rule: floor((2n + d) / (2d)), d &gt; 0. Ties go up.</summary>
        public static BigInteger RoundDiv(BigInteger n, BigInteger d) => FloorDiv((n << 1) + d, d << 1);

        /// <summary>Ceiling division, d &gt; 0.</summary>
        public static BigInteger CeilDiv(BigInteger n, BigInteger d) => FloorDiv(n + d - One, d);

        private static BigInteger MulFx(BigInteger a, BigInteger b) => RoundDiv(a * b, Fx);

        /// <summary>Remainder that is never negative, d &gt; 0.</summary>
        internal static BigInteger Mod(BigInteger n, BigInteger d)
        {
            BigInteger r = BigInteger.Remainder(n, d);
            return r.Sign < 0 ? r + d : r;
        }

        /// <summary>Parse a plain decimal string ("-123.456", "42") to the 10^30 scale.</summary>
        public static BigInteger ParseDecimalToFx(string s)
        {
            if (s == null) throw new ArgumentNullException(nameof(s));
            string t = Numbers.Trim(s);
            int i = 0;
            bool negative = false;
            if (i < t.Length && (t[i] == '+' || t[i] == '-')) { negative = t[i] == '-'; i++; }
            int dot = t.IndexOf('.', i);
            string whole = dot < 0 ? t.Substring(i) : t.Substring(i, dot - i);
            string frac = dot < 0 ? "" : t.Substring(dot + 1);
            if (!Numbers.AllDigits(whole) || (dot >= 0 && !Numbers.AllDigits(frac)))
            {
                throw new GobboException("invalid decimal string \"" + s + "\"");
            }
            BigInteger unscaled = Numbers.ParseDigits(whole + frac);
            int f = frac.Length;
            BigInteger magnitude = f <= 30
                ? unscaled * BigInteger.Pow(10, 30 - f)
                : RoundDiv(unscaled, BigInteger.Pow(10, f - 30));
            return negative ? -magnitude : magnitude;
        }

        /// <summary>A double to the 10^30 scale, exactly (one rounding, only for negative binary exponents).</summary>
        public static BigInteger Float64ToFx(double v)
        {
            if (!Numbers.IsFinite(v)) throw new GobboException("non-finite input");
            if (v == 0.0) return Zero;
            long bits = BitConverter.DoubleToInt64Bits(v);
            int rawExp = (int)((bits >> 52) & 0x7ff);
            long frac = bits & 0x000fffffffffffffL;
            long mantissa = rawExp == 0 ? frac : frac | (1L << 52);
            int e = rawExp == 0 ? -1074 : rawExp - 1075;
            BigInteger m = mantissa * Fx;
            BigInteger magnitude = e >= 0 ? m << e : RoundDiv(m, One << -e);
            return bits < 0 ? -magnitude : magnitude;
        }

        /// <summary>10^30-scale metres to integer picometres.</summary>
        public static BigInteger FxToPm(BigInteger fx) => RoundDiv(fx, FxPerPm);

        /// <summary>Double metres to integer picometres.</summary>
        public static BigInteger EcefFloatToPm(double v) => FxToPm(Float64ToFx(v));

        internal static BigInteger Isqrt(BigInteger n)
        {
            if (n < Two) return n;
            BigInteger x = One << ((Numbers.BitLength(n) + 1) / 2);
            while (true)
            {
                BigInteger next = (x + n / x) >> 1;
                if (next >= x) return x;
                x = next;
            }
        }

        private static BigInteger SinTaylor(BigInteger x)
        {
            BigInteger x2 = MulFx(x, x);
            BigInteger t = x;
            BigInteger sum = x;
            long k = 1;
            while (!t.IsZero)
            {
                t = -RoundDiv(MulFx(t, x2), 2 * k * (2 * k + 1));
                sum += t;
                k++;
            }
            return sum;
        }

        private static BigInteger CosTaylor(BigInteger x)
        {
            BigInteger x2 = MulFx(x, x);
            BigInteger t = Fx;
            BigInteger sum = Fx;
            long k = 1;
            while (true)
            {
                t = -RoundDiv(MulFx(t, x2), (2 * k - 1) * (2 * k));
                if (t.IsZero) return sum;
                sum += t;
                k++;
            }
        }

        private static int ReduceAngle(BigInteger rad, out BigInteger reduced)
        {
            BigInteger k = RoundDiv(rad, HalfPiFx);
            reduced = rad - k * HalfPiFx;
            return (int)Mod(k, 4);
        }

        internal static BigInteger SinFx(BigInteger rad)
        {
            switch (ReduceAngle(rad, out BigInteger r))
            {
                case 0: return SinTaylor(r);
                case 1: return CosTaylor(r);
                case 2: return -SinTaylor(r);
                default: return -CosTaylor(r);
            }
        }

        internal static BigInteger CosFx(BigInteger rad)
        {
            switch (ReduceAngle(rad, out BigInteger r))
            {
                case 0: return CosTaylor(r);
                case 1: return -SinTaylor(r);
                case 2: return -CosTaylor(r);
                default: return SinTaylor(r);
            }
        }

        /// <summary>
        /// Latitude and longitude in degrees and altitude in metres (all at the
        /// 10^30 scale) to ECEF, in the frozen order of operations.
        /// </summary>
        public static EcefFxTrace LlaToEcefFxTrace(BigInteger latFx, BigInteger lonFx, BigInteger altFx)
        {
            BigInteger d90 = 90 * Fx;
            BigInteger d180 = 180 * Fx;
            BigInteger d360 = 360 * Fx;
            BigInteger lat = BigInteger.Min(BigInteger.Max(latFx, -d90), d90);
            BigInteger lon = Mod(lonFx + d180, d360) - d180;
            BigInteger phi = RoundDiv(lat * PiFx, d180);
            BigInteger lambda = RoundDiv(lon * PiFx, d180);
            BigInteger s = SinFx(phi);
            BigInteger c = CosFx(phi);
            BigInteger sinLambda = SinFx(lambda);
            BigInteger cosLambda = CosFx(lambda);
            BigInteger t = Fx - MulFx(E2Fx, MulFx(s, s));
            BigInteger w = Isqrt(t * Fx);
            BigInteger n = RoundDiv(AFx * Fx, w);
            BigInteger nPlusAlt = n + altFx;
            BigInteger nReduced = MulFx(n, OneMinusE2Fx);
            return new EcefFxTrace(
                phi, lambda, s, c, sinLambda, cosLambda, w, n, nReduced,
                MulFx(MulFx(nPlusAlt, c), cosLambda),
                MulFx(MulFx(nPlusAlt, c), sinLambda),
                MulFx(nReduced + altFx, s));
        }

        /// <summary>
        /// Latitude and longitude in degrees and altitude in metres to ECEF integer
        /// picometres. This is the transform that decides the Gobbo Voxel.
        /// </summary>
        public static EcefPm LlaToEcefPm(double lat, double lon, double alt)
        {
            EcefFxTrace t = LlaToEcefFxTrace(Float64ToFx(lat), Float64ToFx(lon), Float64ToFx(alt));
            return new EcefPm(FxToPm(t.XFx), FxToPm(t.YFx), FxToPm(t.ZFx));
        }

        internal static BigInteger[] GobboPm(EcefPm p)
        {
            var g = new[] { OffsetPm + p.X, OffsetPm + p.Y, OffsetPm + p.Z };
            foreach (BigInteger v in g)
            {
                if (v.Sign < 0 || v >= RootPm) throw new GobboException("Point outside the root Gobbo Voxel");
            }
            return g;
        }

        private static BigInteger AxisIndex(BigInteger g, int depth)
        {
            BigInteger total = One << depth;
            BigInteger ix = FloorDiv(g * total, RootPm);
            return ix.Sign < 0 ? Zero : ix >= total ? total - One : ix;
        }

        private static BigInteger MinPm(BigInteger index, int depth) => CeilDiv(index * RootPm, One << depth);

        private static bool TestBit(BigInteger v, int bit) => !((v >> bit) & One).IsZero;

        /// <summary>The integer path of grid cell (ix, iy, iz) at depth.</summary>
        public static BigInteger PathIntFromGridCell(BigInteger ix, BigInteger iy, BigInteger iz, int depth)
        {
            BigInteger path = Zero;
            for (int level = depth - 1; level >= 0; level--)
            {
                int label = (TestBit(ix, level) ? 4 : 0) + (TestBit(iy, level) ? 2 : 0) + (TestBit(iz, level) ? 1 : 0);
                path = (path << 3) + label;
            }
            return path;
        }

        private static BigInteger[] GridCellFromPathInt(BigInteger pathInt, int depth)
        {
            var cell = new BigInteger[3];
            for (int axis = 0; axis < 3; axis++)
            {
                BigInteger v = Zero;
                for (int level = depth - 1; level >= 0; level--)
                {
                    v <<= 1;
                    if (TestBit(pathInt, level * 3 + 2 - axis)) v += One;
                }
                cell[axis] = v;
            }
            return cell;
        }

        private static int ClampDepth(int depth) => Math.Max(0, Math.Min(MaxDepth, depth));

        internal static BigInteger PathIntFromGobboPm(BigInteger[] g, int depth) =>
            PathIntFromGridCell(AxisIndex(g[0], depth), AxisIndex(g[1], depth), AxisIndex(g[2], depth), depth);

        /// <summary>The integer path of the Gobbo Voxel at depth that holds an ECEF point given in integer picometres.</summary>
        public static BigInteger PathIntFromEcefPm(EcefPm p, int depth) => PathIntFromGobboPm(GobboPm(p), ClampDepth(depth));

        /// <summary>The Gobbo Voxel at depth (0 to 60) that holds a point.</summary>
        public static Voxel ComputeGobbo(double lat, double lon, double alt, int depth)
        {
            int d = ClampDepth(depth);
            return new Voxel(PathIntFromGobboPm(GobboPm(LlaToEcefPm(lat, lon, alt)), d), d);
        }

        private static BigInteger MarginRadiusPm(double precisionM)
        {
            double safe = Numbers.IsFinite(precisionM) ? Math.Max(precisionM, 0.001) : 5.0;
            return CeilDiv(23 * Float64ToFx(safe), 20 * FxPerPm);
        }

        private static int ChooseDepth(BigInteger[] g, double precisionM)
        {
            BigInteger r = MarginRadiusPm(precisionM);
            int start = -1;
            BigInteger needs = r << 1;
            while (start < MaxDepth && needs <= RootPm)
            {
                start++;
                needs <<= 1;
            }
            for (int depth = start; depth >= 0; depth--)
            {
                BigInteger total = One << depth;
                bool holds = true;
                foreach (BigInteger v in g)
                {
                    if (FloorDiv((v - r) * total, RootPm) != FloorDiv((v + r) * total, RootPm)) { holds = false; break; }
                }
                if (holds) return depth;
            }
            return 0;
        }

        /// <summary>
        /// The deepest Gobbo Voxel that fully holds a sphere of radius precisionM
        /// metres (with the 1.15 margin) around a point.
        /// </summary>
        public static Voxel ComputeGobboHigh(double lat, double lon, double alt, double precisionM)
        {
            BigInteger[] g = GobboPm(LlaToEcefPm(lat, lon, alt));
            int d = ChooseDepth(g, precisionM);
            return new Voxel(PathIntFromGobboPm(g, d), d);
        }

        private static string ToOctal(BigInteger v)
        {
            if (v.IsZero) return "";
            var digits = new List<char>();
            while (!v.IsZero)
            {
                digits.Add((char)('0' + (int)(v & 7)));
                v >>= 3;
            }
            digits.Reverse();
            return new string(digits.ToArray());
        }

        /// <summary>
        /// Integer path to octal digits, left-padded to depth. Refuses a path that
        /// cannot be a Gobbo Voxel at that depth.
        /// </summary>
        public static string PathIntToPathOct(BigInteger pathInt, int depth)
        {
            if (pathInt.Sign < 0) throw new GobboException("pathInt must be >= 0");
            string s = ToOctal(pathInt);
            if (depth <= 0)
            {
                if (s.Length == 0) return "0";
                throw new GobboException("pathInt is not the root");
            }
            if (s.Length > depth)
            {
                throw new GobboException("pathInt has " + s.Length.ToString(CultureInfo.InvariantCulture) +
                    " octal digits but depth is " + depth.ToString(CultureInfo.InvariantCulture));
            }
            return new string('0', depth - s.Length) + s;
        }

        /// <summary>Octal digits to the integer path. Refuses any character outside 0 to 7.</summary>
        public static BigInteger PathOctToPathInt(string pathOct)
        {
            if (pathOct == null) throw new ArgumentNullException(nameof(pathOct));
            BigInteger v = Zero;
            foreach (char c in pathOct)
            {
                if (c < '0' || c > '7') throw new GobboException("pathOct \"" + pathOct + "\" contains non-octal characters");
                v = (v << 3) + (c - '0');
            }
            return v;
        }

        /// <summary>Exact bounds of a Gobbo Voxel.</summary>
        public static BoundsPm VoxelBoundsPm(BigInteger pathInt, int depth)
        {
            if (depth <= 0) return new BoundsPm(new[] { Zero, Zero, Zero }, new[] { RootPm, RootPm, RootPm });
            BigInteger[] cell = GridCellFromPathInt(pathInt, depth);
            var min = new BigInteger[3];
            var max = new BigInteger[3];
            for (int i = 0; i < 3; i++)
            {
                min[i] = MinPm(cell[i], depth);
                max[i] = MinPm(cell[i] + One, depth);
            }
            return new BoundsPm(min, max);
        }

        /// <summary>
        /// The centre of a Gobbo Voxel in ECEF integer picometres: the point inside
        /// it where its eight children meet.
        /// </summary>
        public static EcefPm VoxelCenterEcefPm(BigInteger pathInt, int depth)
        {
            if (depth <= 0) return new EcefPm(Zero, Zero, Zero);
            BigInteger[] c = GridCellFromPathInt((pathInt << 3) + 7, depth + 1);
            return new EcefPm(
                MinPm(c[0], depth + 1) - OffsetPm, MinPm(c[1], depth + 1) - OffsetPm, MinPm(c[2], depth + 1) - OffsetPm);
        }

        private static double GridIndexToMeters(BigInteger index, int depth)
        {
            double cell = RootMeters / Math.Pow(2.0, depth);
            double low = (double)(long)(index & 4095);
            double high = (double)(long)(index >> 12);
            return high * (cell * 4096.0) + low * cell;
        }

        /// <summary>
        /// Bounds of a Gobbo Voxel in Gobbo metres as double, for display: min x,
        /// max x, min y, max y, min z, max z.
        /// </summary>
        public static double[] VoxelBoundsM(BigInteger pathInt, int depth)
        {
            if (depth <= 0) return new[] { 0.0, RootMeters, 0.0, RootMeters, 0.0, RootMeters };
            BigInteger[] c = GridCellFromPathInt(pathInt, depth);
            var m = new double[6];
            for (int i = 0; i < 6; i++) m[i] = GridIndexToMeters(i % 2 == 0 ? c[i / 2] : c[i / 2] + One, depth);
            return m;
        }

        // -- double helpers: display and vectors only ---------------------------

        /// <summary>
        /// Latitude, longitude, altitude to ECEF metres in double. For display and
        /// vectors; the address comes from <see cref="LlaToEcefPm"/>.
        /// </summary>
        public static double[] LlaToEcef(double lat, double lon, double alt)
        {
            const double a = 6378137.0;
            const double b = 6356752.314245;
            double e2 = 1 - (b * b) / (a * a);
            double la = Math.Max(-90.0, Math.Min(90.0, lat));
            double n = (lon + 180) % 360;
            if (n < 0) n += 360;
            double phi = la * Math.PI / 180;
            double lambda = (n - 180) * Math.PI / 180;
            double s = Math.Sin(phi);
            double c = Math.Cos(phi);
            double nn = a / Math.Sqrt(1 - e2 * s * s);
            return new[] { (nn + alt) * c * Math.Cos(lambda), (nn + alt) * c * Math.Sin(lambda), (nn * (1 - e2) + alt) * s };
        }

        /// <summary>ECEF metres to Gobbo metres. Refuses a point outside the root Gobbo Voxel.</summary>
        public static double[] EcefToGobbo(double x, double y, double z)
        {
            var g = new[] { CenterMeters + x, CenterMeters + y, CenterMeters + z };
            foreach (double v in g)
            {
                if (!(v >= 0 && v < RootMeters)) throw new GobboException("Point outside the root Gobbo Voxel");
            }
            return g;
        }

        private static double Mag(double x, double y, double z) => Math.Sqrt(x * x + y * y + z * z);

        /// <summary>The GHN frame at an ECEF point in metres.</summary>
        public static GhnBasis GhnBasisFromEcef(double x, double y, double z)
        {
            double r = Mag(x, y, z);
            if (r < 1e-10) return new GhnBasis(new[] { 0.0, 0.0, 1.0 }, new[] { 0.0, 1.0, 0.0 }, new[] { 0.0, 0.0, -1.0 });
            double[] up = { x / r, y / r, z / r };
            double[] down = { -up[0], -up[1], -up[2] };
            double dot = up[2];
            double[] north = { 0.0 - dot * up[0], 0.0 - dot * up[1], 1.0 - dot * up[2] };
            double nMag = Mag(north[0], north[1], north[2]);
            if (nMag < 1e-10)
            {
                double dotY = up[1];
                north = new[] { 0.0 - dotY * up[0], 1.0 - dotY * up[1], 0.0 - dotY * up[2] };
                nMag = Mag(north[0], north[1], north[2]);
                if (up[2] < 0) north = new[] { -north[0], -north[1], -north[2] };
            }
            north = new[] { north[0] / nMag, north[1] / nMag, north[2] / nMag };
            double[] east =
            {
                down[1] * north[2] - down[2] * north[1],
                down[2] * north[0] - down[0] * north[2],
                down[0] * north[1] - down[1] * north[0],
            };
            double eMag = Mag(east[0], east[1], east[2]);
            return new GhnBasis(north, new[] { east[0] / eMag, east[1] / eMag, east[2] / eMag }, down);
        }

        /// <summary>
        /// Traverse is the angle in the X-Y plane from -X (0 to 360 degrees); tilt
        /// is the angle from -Z toward +Z (0 to 180).
        /// </summary>
        public static TwoTd EcefOffsetToTwoTd(double dx, double dy, double dz)
        {
            double d = Math.Sqrt(dx * dx + dy * dy + dz * dz);
            if (d < 1e-10) return new TwoTd(0.0, 0.0, 0.0);
            double tilt = Math.Acos(Math.Max(-1.0, Math.Min(1.0, -dz / d))) * 180 / Math.PI;
            double traverse = 0.0;
            if (Math.Sqrt(dx * dx + dy * dy) >= 1e-10)
            {
                traverse = Math.Atan2(dy, -dx) * 180 / Math.PI;
                if (traverse < 0) traverse += 360;
            }
            return new TwoTd(traverse, tilt, d);
        }

        /// <summary>
        /// The ordered Gobbo Voxels (integer paths at depth, 1 to 60) that the
        /// straight ECEF segment from start to end passes through. Each point is
        /// x, y, z in metres.
        /// </summary>
        public static IReadOnlyList<BigInteger> TraverseVoxelsBetweenEcef(
            IReadOnlyList<double> start, IReadOnlyList<double> end, int depth)
        {
            if (start == null) throw new ArgumentNullException(nameof(start));
            if (end == null) throw new ArgumentNullException(nameof(end));
            if (start.Count != 3 || end.Count != 3) throw new GobboException("a point is x, y, z");
            if (depth < 1 || depth > MaxDepth) throw new GobboException("depth must be 1-60");
            const double eps = 1e-9;
            double[] g0 = EcefToGobbo(start[0], start[1], start[2]);
            double[] g1 = EcefToGobbo(end[0], end[1], end[2]);
            double n = Math.Pow(2.0, depth);
            double h = RootMeters / n;
            var d = new double[3];
            var idx = new double[3];
            var step = new double[3];
            var tDelta = new double[3];
            var tMax = new double[3];
            bool still = true;
            for (int a = 0; a < 3; a++)
            {
                d[a] = g1[a] - g0[a];
                idx[a] = (double)(long)AxisIndex(EcefFloatToPm(start[a]) + OffsetPm, depth);
                if (Math.Abs(d[a]) >= eps) still = false;
            }
            BigInteger Cell() => PathIntFromGridCell((long)idx[0], (long)idx[1], (long)idx[2], depth);
            if (still) return new[] { Cell() };
            for (int a = 0; a < 3; a++)
            {
                step[a] = d[a] > eps ? 1.0 : d[a] < -eps ? -1.0 : 0.0;
                tDelta[a] = Math.Abs(d[a]) > eps ? h / Math.Abs(d[a]) : double.PositiveInfinity;
                tMax[a] = step[a] > 0 ? ((idx[a] + 1) * h - g0[a]) / d[a]
                    : step[a] < 0 ? (idx[a] * h - g0[a]) / d[a]
                    : double.PositiveInfinity;
            }
            var result = new List<BigInteger>();
            double t = 0.0;
            double maxSteps = n * 4 + 32;
            double iter = 0.0;
            while (iter < maxSteps)
            {
                iter++;
                if (idx[0] < 0 || idx[0] >= n || idx[1] < 0 || idx[1] >= n || idx[2] < 0 || idx[2] >= n) break;
                double tNext = Math.Min(Math.Min(tMax[0], tMax[1]), Math.Min(tMax[2], 1.0));
                if (tNext > t + eps) result.Add(Cell());
                if (tNext >= 1 - eps) break;
                t = tNext;
                for (int a = 0; a < 3; a++)
                {
                    if (Math.Abs(tMax[a] - tNext) <= eps * (1 + Math.Abs(tNext)) && step[a] != 0.0)
                    {
                        idx[a] += step[a];
                        tMax[a] += tDelta[a];
                    }
                }
            }
            return result;
        }

        /// <summary>The retired stampv:1 canonical string.</summary>
        public static string ToCanonicalStringV1(CanonicalV1Input s)
        {
            if (s == null) throw new ArgumentNullException(nameof(s));
            string Num(double? v) => v.HasValue ? Gobbo.JsNumberString(v.Value) : "";
            var sb = new StringBuilder();
            sb.Append("datumId:").Append(Gobbo.DatumId)
                .Append("\npathOct:").Append(s.PathOct ?? "")
                .Append("\npathInt:").Append(s.PathInt)
                .Append("\ndepth:").Append(s.Depth.ToString(CultureInfo.InvariantCulture))
                .Append("\ntemporal:").Append(s.Temporal)
                .Append("\nassignment:").Append(s.Assignment)
                .Append("\nmetric:").Append(s.Metric)
                .Append("\npoint:").Append(s.Point)
                .Append("\npointValue:").Append(s.PointValue ?? "")
                .Append("\nlat:").Append(Num(s.Lat))
                .Append("\nlon:").Append(Num(s.Lon))
                .Append("\nalt:").Append(Num(s.Alt))
                .Append("\nsource:").Append(s.Source)
                .Append("\ncreatedAt:").Append(s.CreatedAtMs.ToString(CultureInfo.InvariantCulture));
            return sb.ToString();
        }

        /// <summary>The stamp_id of the retired stampv:1 canonical string.</summary>
        public static string StampIdV1(CanonicalV1Input s) => Gobbo.ComputeStampId(ToCanonicalStringV1(s));
    }
}
