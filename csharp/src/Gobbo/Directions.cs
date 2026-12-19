// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

using System.Numerics;

namespace GobboDatumLabs
{
    /// <summary>North, East and Down at a place, each a unit direction (x, y, z) in parts of 10^30.</summary>
    public sealed class DirectionFrame
    {
        internal DirectionFrame(BigInteger[] north, BigInteger[] east, BigInteger[] down)
        {
            North = north;
            East = east;
            Down = down;
        }

        /// <summary>North: the N-Line in the Gobbo frame, true north in the drone frame.</summary>
        public BigInteger[] North { get; }
        /// <summary>East, the same in both frames.</summary>
        public BigInteger[] East { get; }
        /// <summary>Down: the G-Line in the Gobbo frame, straight down through the ellipsoid in the drone frame.</summary>
        public BigInteger[] Down { get; }
    }

    /// <summary>
    /// Directions by whole numbers (spec/DIRECTIONS.md): the G-Line, the
    /// H-Plane and the N-Line of a place, the North, East, Down a drone uses
    /// there, and the turns between them and Gobbo Azimuth and Gobbo Tilt.
    /// Every value is a whole number and every step is whole-number maths, so
    /// every build gives the same answer. Lengths are whole picometres; a unit
    /// direction is three whole numbers in parts of 10^30; an angle is whole
    /// picodegrees (10^12 to the degree). A point, a displacement and a unit
    /// direction are arrays of three numbers in the order x, y, z; North, East
    /// and Down are in that order. Every function either gives the one answer
    /// the standard defines or throws <see cref="GobboException"/>.
    /// </summary>
    public static class Directions
    {
        /// <summary>Down is the G-Line, North is the N-Line; North and East span the H-Plane.</summary>
        public const string Gobbo = "gobbo";
        /// <summary>Down is straight down through the WGS 84 ellipsoid, North is true north.</summary>
        public const string Drone = "drone";

        /// <summary>The length of a unit direction: its three numbers are parts of this.</summary>
        public static readonly BigInteger One = BigInteger.Pow(10, 30);
        /// <summary>One degree in picodegrees.</summary>
        public static readonly BigInteger Degree = BigInteger.Pow(10, 12);
        /// <summary>Largest size of a point's coordinate: half the edge of the datum, in picometres.</summary>
        public static readonly BigInteger MaxPointPm = 5 * BigInteger.Pow(10, 20);
        /// <summary>Longest displacement and largest distance, in picometres.</summary>
        public static readonly BigInteger MaxLengthPm = 2 * BigInteger.Pow(10, 21);

        private static readonly BigInteger Fx = GobboDatum.Fx;
        private static readonly BigInteger Fx2 = Fx * Fx;
        private static readonly BigInteger Pi = GobboDatum.PiFx;
        private static readonly BigInteger HalfPi = GobboDatum.HalfPiFx;
        private static readonly BigInteger G = Fx - GobboDatum.E2Fx;
        private static readonly BigInteger A2 = BigInteger.Pow(6378137 * BigInteger.Pow(10, 12), 2);
        private static readonly BigInteger HalfTurn = 180 * Degree;
        private static readonly BigInteger FullTurn = 360 * Degree;
        private static readonly BigInteger QuarterTurn = 90 * Degree;
        private static readonly BigInteger MaxLengthSq = MaxLengthPm * MaxLengthPm;

        private static GobboException Refuse(string msg) => new GobboException("gobbo directions: " + msg);
        private static GobboException NoDown() => Refuse("straight down has no one answer this close to the Earth's centre");
        private static BigInteger Isqrt(BigInteger n) => GobboDatum.Isqrt(n);
        private static BigInteger RoundDiv(BigInteger n, BigInteger d) => GobboDatum.RoundDiv(n, d);

        private static void Three(string name, BigInteger[] v)
        {
            if (v == null || v.Length != 3) throw Refuse(name + " must be three whole numbers");
        }

        private static void Point(BigInteger[] p)
        {
            Three("the point", p);
            foreach (BigInteger c in p)
            {
                if (BigInteger.Abs(c) > MaxPointPm) throw Refuse("the point is outside the datum");
            }
        }

        private static BigInteger SumSq(BigInteger[] v) => v[0] * v[0] + v[1] * v[1] + v[2] * v[2];

        private static void Lengths(BigInteger[] v)
        {
            Three("the displacement", v);
            foreach (BigInteger c in v)
            {
                if (BigInteger.Abs(c) > MaxLengthPm) throw Refuse("the displacement is too long");
            }
            if (SumSq(v) > MaxLengthSq) throw Refuse("the displacement is too long");
        }

        private static bool IsDrone(string kind)
        {
            if (kind == Gobbo) return false;
            if (kind == Drone) return true;
            throw Refuse("the frame is \"gobbo\" or \"drone\"");
        }

        private static BigInteger[] Unit(BigInteger a, BigInteger b, BigInteger c)
        {
            BigInteger m = a * a + b * b + c * c;
            return new[] { Part(a, m), Part(b, m), Part(c, m) };
        }

        private static BigInteger Part(BigInteger c, BigInteger m) => Isqrt(c * c * Fx2 / m) * c.Sign;

        /// <summary>The whole number K that fixes straight down through the ellipsoid at the point (section 3).</summary>
        public static BigInteger EllipsoidK(BigInteger[] p)
        {
            Point(p);
            BigInteger p2 = p[0] * p[0] + p[1] * p[1];
            BigInteger z2 = p[2] * p[2];
            BigInteger c1 = p2 * Fx2;
            BigInteger c2 = G * z2 * Fx;
            BigInteger k = BigInteger.Max(
                BigInteger.Max(Isqrt((p2 * Fx + G * z2) * Fx / A2) - Fx, Isqrt(c2 / A2) - G),
                BigInteger.One - G);
            BigInteger t = Test(k, c1, c2);
            if (t.Sign < 0) throw NoDown();
            while (true)
            {
                BigInteger u = Fx + k;
                BigInteger v = G + k;
                BigInteger step = t * u * v / (2 * (c1 * v * v * v + c2 * u * u * u));
                if (step.Sign <= 0) break;
                k += step;
                t = Test(k, c1, c2);
            }
            BigInteger d = BigInteger.One;
            while (Test(k + d, c1, c2).Sign >= 0)
            {
                k += d;
                d *= 2;
            }
            while (d > BigInteger.One)
            {
                d /= 2;
                if (Test(k + d, c1, c2).Sign >= 0) k += d;
            }
            return k;
        }

        private static BigInteger Test(BigInteger k, BigInteger c1, BigInteger c2)
        {
            BigInteger uu = (Fx + k) * (Fx + k);
            BigInteger vv = (G + k) * (G + k);
            return c1 * vv + c2 * uu - A2 * uu * vv;
        }

        private static DirectionFrame FrameAt(BigInteger[] p, bool drone)
        {
            BigInteger x = p[0], y = p[1], z = p[2];
            BigInteger zero = BigInteger.Zero;
            if (x.IsZero && y.IsZero)
            {
                if (z.IsZero)
                {
                    if (drone) throw NoDown();
                    return new DirectionFrame(new[] { zero, zero, One }, new[] { zero, One, zero }, new[] { zero, zero, -One });
                }
                BigInteger s = z.Sign;
                return new DirectionFrame(new[] { zero, s * One, zero }, new[] { One, zero, zero }, new[] { zero, zero, -s * One });
            }
            BigInteger wh = BigInteger.One, wv = BigInteger.One;
            if (drone)
            {
                BigInteger k = EllipsoidK(p);
                wh = G + k;
                wv = Fx + k;
            }
            BigInteger p2 = x * x + y * y;
            return new DirectionFrame(
                Unit(-(x * z * wv), -(y * z * wv), p2 * wh),
                Unit(-y, x, zero),
                Unit(-(x * wh), -(y * wh), -(z * wv)));
        }

        /// <summary>
        /// North, East and Down at the point, as unit directions in parts of
        /// 10^30 (sections 2 to 4). <paramref name="kind"/> is
        /// <see cref="Gobbo"/> or <see cref="Drone"/>.
        /// </summary>
        public static DirectionFrame Frame(BigInteger[] p, string kind)
        {
            Point(p);
            return FrameAt(p, IsDrone(kind));
        }

        private static BigInteger Dot(BigInteger[] a, BigInteger[] b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];

        private static BigInteger[] ToNedIn(DirectionFrame f, BigInteger[] d) =>
            new[] { RoundDiv(Dot(f.North, d), One), RoundDiv(Dot(f.East, d), One), RoundDiv(Dot(f.Down, d), One) };

        private static BigInteger[] FromNedIn(DirectionFrame f, BigInteger[] v)
        {
            var r = new BigInteger[3];
            for (int i = 0; i < 3; i++) r[i] = RoundDiv(v[0] * f.North[i] + v[1] * f.East[i] + v[2] * f.Down[i], One);
            return r;
        }

        /// <summary>A displacement from the point, given along the Earth's axes, as North, East and Down (section 5).</summary>
        public static BigInteger[] ToNed(BigInteger[] p, BigInteger[] delta, string kind)
        {
            Lengths(delta);
            return ToNedIn(Frame(p, kind), delta);
        }

        /// <summary>A displacement given as North, East and Down at the point, along the Earth's axes (section 5).</summary>
        public static BigInteger[] FromNed(BigInteger[] p, BigInteger[] ned, string kind)
        {
            Lengths(ned);
            return FromNedIn(Frame(p, kind), ned);
        }

        // ---- angles (section 6) ----

        private static BigInteger AtanFx(BigInteger t)
        {
            for (int i = 0; i < 3; i++) t = RoundDiv(t * Fx, Fx + Isqrt(Fx2 + t * t));
            BigInteger t2 = RoundDiv(t * t, Fx);
            BigInteger power = t;
            BigInteger total = t;
            for (long k = 1; ; k++)
            {
                power = RoundDiv(power * t2, Fx);
                if (power.IsZero) break;
                BigInteger term = RoundDiv(power, 2 * k + 1);
                total = k % 2 == 1 ? total - term : total + term;
            }
            return 8 * total;
        }

        private static BigInteger AngleFx(BigInteger y, BigInteger x)
        {
            BigInteger a = BigInteger.Abs(y);
            BigInteger b = BigInteger.Abs(x);
            BigInteger angle = a <= b ? AtanFx(RoundDiv(a * Fx, b)) : HalfPi - AtanFx(RoundDiv(b * Fx, a));
            if (x.Sign < 0) angle = Pi - angle;
            return y.Sign < 0 ? -angle : angle;
        }

        private static BigInteger AngleRootFx(BigInteger y2, BigInteger x)
        {
            BigInteger x2 = x * x;
            BigInteger angle = y2 <= x2 ? AtanFx(Isqrt(y2 * Fx2 / x2)) : HalfPi - AtanFx(Isqrt(x2 * Fx2 / y2));
            return x.Sign < 0 ? Pi - angle : angle;
        }

        private static BigInteger Picodegrees(BigInteger angle) => RoundDiv(angle * HalfTurn, Pi);

        private static void SinCos(BigInteger pdeg, out BigInteger sin, out BigInteger cos)
        {
            BigInteger rad = RoundDiv(pdeg * Pi, HalfTurn);
            sin = GobboDatum.SinFx(rad);
            cos = GobboDatum.CosFx(rad);
        }

        private static void AngleIn(string name, BigInteger v, BigInteger low, BigInteger high)
        {
            if (v < low || v > high) throw Refuse(name + " is out of range");
        }

        private static void DistanceIn(BigInteger v)
        {
            if (v.Sign < 0 || v > MaxLengthPm) throw Refuse("distance is out of range");
        }

        private static BigInteger Turn(BigInteger v) => GobboDatum.Mod(v, FullTurn);

        private static BigInteger[] AzimuthTiltOf(BigInteger[] d)
        {
            BigInteger h2 = d[0] * d[0] + d[1] * d[1];
            BigInteger d2 = h2 + d[2] * d[2];
            if (d2.IsZero) return new[] { BigInteger.Zero, BigInteger.Zero, BigInteger.Zero };
            BigInteger azimuth = h2.IsZero ? BigInteger.Zero : Turn(Picodegrees(AngleFx(d[1], -d[0])));
            return new[] { azimuth, Picodegrees(AngleRootFx(h2, -d[2])), Isqrt(d2) };
        }

        private static BigInteger[] FromAzimuthTiltOf(BigInteger azimuth, BigInteger tilt, BigInteger distance)
        {
            SinCos(Turn(azimuth), out BigInteger sa, out BigInteger ca);
            SinCos(tilt, out BigInteger st, out BigInteger ct);
            return new[]
            {
                RoundDiv(-(distance * st * ca), Fx2),
                RoundDiv(distance * st * sa, Fx2),
                RoundDiv(-(distance * ct), Fx),
            };
        }

        private static BigInteger[] HeadingPitchOf(BigInteger[] v)
        {
            BigInteger h2 = v[0] * v[0] + v[1] * v[1];
            BigInteger d2 = h2 + v[2] * v[2];
            if (d2.IsZero) return new[] { BigInteger.Zero, BigInteger.Zero, BigInteger.Zero };
            BigInteger heading = h2.IsZero ? BigInteger.Zero : Turn(Picodegrees(AngleFx(v[1], v[0])));
            return new[] { heading, QuarterTurn - Picodegrees(AngleRootFx(h2, -v[2])), Isqrt(d2) };
        }

        private static BigInteger[] FromHeadingPitchOf(BigInteger heading, BigInteger pitch, BigInteger distance)
        {
            SinCos(Turn(heading), out BigInteger sh, out BigInteger ch);
            SinCos(pitch, out BigInteger sp, out BigInteger cp);
            return new[]
            {
                RoundDiv(distance * cp * ch, Fx2),
                RoundDiv(distance * cp * sh, Fx2),
                RoundDiv(-(distance * sp), Fx),
            };
        }

        /// <summary>
        /// Gobbo Azimuth, Gobbo Tilt and distance of a displacement along the
        /// Earth's axes (section 7): azimuth 0 up to 360 degrees and tilt 0 to
        /// 180 degrees in picodegrees, distance in whole picometres cut down.
        /// </summary>
        public static BigInteger[] AzimuthTilt(BigInteger[] delta)
        {
            Lengths(delta);
            return AzimuthTiltOf(delta);
        }

        /// <summary>The displacement along the Earth's axes with this Gobbo Azimuth, Gobbo Tilt and distance (section 7).</summary>
        public static BigInteger[] FromAzimuthTilt(BigInteger azimuth, BigInteger tilt, BigInteger distance)
        {
            AngleIn("azimuth", azimuth, BigInteger.Zero, FullTurn);
            AngleIn("tilt", tilt, BigInteger.Zero, HalfTurn);
            DistanceIn(distance);
            return FromAzimuthTiltOf(azimuth, tilt, distance);
        }

        /// <summary>
        /// Heading, pitch and distance of a displacement given as North, East
        /// and Down (section 8): heading 0 up to 360 degrees from North toward
        /// East, pitch -90 to 90 degrees up from level, both in picodegrees.
        /// </summary>
        public static BigInteger[] HeadingPitch(BigInteger[] ned)
        {
            Lengths(ned);
            return HeadingPitchOf(ned);
        }

        /// <summary>The North, East and Down of a displacement with this heading, pitch and distance (section 8).</summary>
        public static BigInteger[] FromHeadingPitch(BigInteger heading, BigInteger pitch, BigInteger distance)
        {
            AngleIn("heading", heading, BigInteger.Zero, FullTurn);
            AngleIn("pitch", pitch, -QuarterTurn, QuarterTurn);
            DistanceIn(distance);
            return FromHeadingPitchOf(heading, pitch, distance);
        }

        /// <summary>
        /// A heading and pitch at the point, as Gobbo Azimuth and Gobbo Tilt
        /// (section 9). With <see cref="Drone"/> the heading is from true
        /// north; with <see cref="Gobbo"/> it is from the N-Line. Returns
        /// azimuth, tilt.
        /// </summary>
        public static BigInteger[] HeadingToGobbo(BigInteger[] p, BigInteger heading, BigInteger pitch, string kind)
        {
            DirectionFrame f = Frame(p, kind);
            AngleIn("heading", heading, BigInteger.Zero, FullTurn);
            AngleIn("pitch", pitch, -QuarterTurn, QuarterTurn);
            BigInteger[] r = AzimuthTiltOf(FromNedIn(f, FromHeadingPitchOf(heading, pitch, One)));
            return new[] { r[0], r[1] };
        }

        /// <summary>
        /// A Gobbo Azimuth and Gobbo Tilt, as the heading and pitch at the
        /// point (section 9). With <see cref="Drone"/> the heading is from
        /// true north; with <see cref="Gobbo"/> it is from the N-Line. Returns
        /// heading, pitch.
        /// </summary>
        public static BigInteger[] GobboToHeading(BigInteger[] p, BigInteger azimuth, BigInteger tilt, string kind)
        {
            DirectionFrame f = Frame(p, kind);
            AngleIn("azimuth", azimuth, BigInteger.Zero, FullTurn);
            AngleIn("tilt", tilt, BigInteger.Zero, HalfTurn);
            BigInteger[] r = HeadingPitchOf(ToNedIn(f, FromAzimuthTiltOf(azimuth, tilt, One)));
            return new[] { r[0], r[1] };
        }

        // ---- places (section 1) ----

        /// <summary>The centre of a Gobbo Voxel in whole picometres from the Earth's centre.</summary>
        public static BigInteger[] PointOfVoxel(BigInteger pathInt, long depth)
        {
            if (depth < 0 || depth > 60) throw Refuse("depth must be a whole number from 0 to 60");
            if (pathInt.Sign < 0 || !(pathInt >> (int)(3 * depth)).IsZero) throw Refuse("pathInt does not fit the depth");
            EcefPm c = GobboDatum.VoxelCenterEcefPm(pathInt, (int)depth);
            return new[] { c.X, c.Y, c.Z };
        }

        /// <summary>
        /// A stated latitude, longitude and height in whole picometres from
        /// the Earth's centre. The height is metres above the WGS 84
        /// ellipsoid; null puts the point on the ellipsoid. Out of range
        /// values are refused, as the size line refuses them.
        /// </summary>
        public static BigInteger[] PointOfPosition(double lat, double lon, double? alt)
        {
            BigInteger[] g = Line3.GridPm(lat, lon, alt ?? 0.0);
            return new[] { g[0] - GobboDatum.OffsetPm, g[1] - GobboDatum.OffsetPm, g[2] - GobboDatum.OffsetPm };
        }
    }
}
