// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

package com.gobbodatumlabs.gobbo

import java.math.BigInteger

/** North, East and Down at a place, each a unit direction (x, y, z) in parts of 10^30. */
data class DirectionFrame(val north: List<BigInteger>, val east: List<BigInteger>, val down: List<BigInteger>)

/**
 * Directions by whole numbers (spec/DIRECTIONS.md): the G-Line, the H-Plane
 * and the N-Line of a place, the North, East, Down a drone uses there, and
 * the turns between them and Gobbo Azimuth and Gobbo Tilt.
 *
 * Every value is a whole number and every step is whole-number maths, so
 * every build gives the same answer. Lengths are whole picometres; a unit
 * direction is three whole numbers in parts of 10^30 ([ONE]); an angle is
 * whole picodegrees ([DEGREE], 10^12 to the degree). A point, a displacement
 * and a unit direction are lists of three numbers in the order x, y, z;
 * North, East and Down are in that order.
 *
 * Every function either gives the one answer the standard defines or throws
 * [GobboException]; none substitutes a default.
 */
object Directions {
    /** Down is the G-Line, North is the N-Line; North and East span the H-Plane. */
    const val GOBBO = "gobbo"
    /** Down is straight down through the WGS 84 ellipsoid, North is true north. */
    const val DRONE = "drone"

    /** The length of a unit direction: its three numbers are parts of this. */
    @JvmField
    val ONE: BigInteger = BigInteger.TEN.pow(30)
    /** One degree in picodegrees. */
    @JvmField
    val DEGREE: BigInteger = BigInteger.TEN.pow(12)
    /** Largest size of a point's coordinate: half the edge of the datum, in picometres. */
    @JvmField
    val MAX_POINT_PM: BigInteger = BigInteger.valueOf(5) * BigInteger.TEN.pow(20)
    /** Longest displacement and largest distance, in picometres. */
    @JvmField
    val MAX_LENGTH_PM: BigInteger = BigInteger.TWO * BigInteger.TEN.pow(21)

    private val ZERO = BigInteger.ZERO
    private val I1 = BigInteger.ONE
    private val I2 = BigInteger.TWO
    private fun bi(v: Long) = BigInteger.valueOf(v)
    private val FX = GobboDatum.FX
    private val FX2 = FX * FX
    private val PI = GobboDatum.PI_FX
    private val HALF_PI = GobboDatum.HALF_PI_FX
    private val G = FX - GobboDatum.E2_FX
    private val A2 = (bi(6378137) * BigInteger.TEN.pow(12)).pow(2)
    private val HALF_TURN = bi(180) * DEGREE
    private val FULL_TURN = bi(360) * DEGREE
    private val QUARTER_TURN = bi(90) * DEGREE
    private val MAX_LENGTH_SQ = MAX_LENGTH_PM * MAX_LENGTH_PM

    private fun refuse(msg: String): Nothing = throw GobboException("gobbo directions: $msg")
    private fun noDown(): Nothing = refuse("straight down has no one answer this close to the Earth's centre")
    private fun isqrt(n: BigInteger) = GobboDatum.isqrt(n)
    private fun roundDiv(n: BigInteger, d: BigInteger) = GobboDatum.roundDiv(n, d)

    private fun three(name: String, v: List<BigInteger>): List<BigInteger> {
        if (v.size != 3) refuse("$name must be three whole numbers")
        return v
    }

    private fun point(p: List<BigInteger>): List<BigInteger> {
        if (three("the point", p).any { it.abs() > MAX_POINT_PM }) refuse("the point is outside the datum")
        return p
    }

    private fun sumSq(v: List<BigInteger>) = v[0] * v[0] + v[1] * v[1] + v[2] * v[2]

    private fun lengths(v: List<BigInteger>): List<BigInteger> {
        if (three("the displacement", v).any { it.abs() > MAX_LENGTH_PM } || sumSq(v) > MAX_LENGTH_SQ) {
            refuse("the displacement is too long")
        }
        return v
    }

    private fun isDrone(kind: String): Boolean = when (kind) {
        GOBBO -> false
        DRONE -> true
        else -> refuse("the frame is \"gobbo\" or \"drone\"")
    }

    private fun unit(v: List<BigInteger>): List<BigInteger> {
        val m = sumSq(v)
        return v.map { c -> isqrt(c * c * FX2 / m) * bi(c.signum().toLong()) }
    }

    /** The whole number K that fixes straight down through the ellipsoid at the point (section 3). */
    @JvmStatic
    fun ellipsoidK(p: List<BigInteger>): BigInteger {
        point(p)
        val p2 = p[0] * p[0] + p[1] * p[1]
        val z2 = p[2] * p[2]
        val c1 = p2 * FX2
        val c2 = G * z2 * FX
        fun test(k: BigInteger): BigInteger {
            val uu = (FX + k).pow(2)
            val vv = (G + k).pow(2)
            return c1 * vv + c2 * uu - A2 * uu * vv
        }
        var k = (isqrt((p2 * FX + G * z2) * FX / A2) - FX).max(isqrt(c2 / A2) - G).max(I1 - G)
        var t = test(k)
        if (t.signum() < 0) noDown()
        while (true) {
            val u = FX + k
            val v = G + k
            val step = t * u * v / (I2 * (c1 * v.pow(3) + c2 * u.pow(3)))
            if (step.signum() <= 0) break
            k += step
            t = test(k)
        }
        var d = I1
        while (test(k + d).signum() >= 0) {
            k += d
            d *= I2
        }
        while (d > I1) {
            d /= I2
            if (test(k + d).signum() >= 0) k += d
        }
        return k
    }

    private fun frameAt(p: List<BigInteger>, drone: Boolean): DirectionFrame {
        val (x, y, z) = p
        if (x.signum() == 0 && y.signum() == 0) {
            if (z.signum() == 0) {
                if (drone) noDown()
                return DirectionFrame(listOf(ZERO, ZERO, ONE), listOf(ZERO, ONE, ZERO), listOf(ZERO, ZERO, ONE.negate()))
            }
            val s = bi(z.signum().toLong())
            return DirectionFrame(listOf(ZERO, s * ONE, ZERO), listOf(ONE, ZERO, ZERO), listOf(ZERO, ZERO, (s * ONE).negate()))
        }
        var wh = I1
        var wv = I1
        if (drone) {
            val k = ellipsoidK(p)
            wh = G + k
            wv = FX + k
        }
        val p2 = x * x + y * y
        return DirectionFrame(
            unit(listOf((x * z * wv).negate(), (y * z * wv).negate(), p2 * wh)),
            unit(listOf(y.negate(), x, ZERO)),
            unit(listOf((x * wh).negate(), (y * wh).negate(), (z * wv).negate())),
        )
    }

    /**
     * North, East and Down at the point, as unit directions in parts of 10^30
     * (sections 2 to 4). `kind` is [GOBBO] or [DRONE].
     */
    @JvmStatic
    fun frame(p: List<BigInteger>, kind: String): DirectionFrame {
        point(p)
        return frameAt(p, isDrone(kind))
    }

    private fun dot(a: List<BigInteger>, b: List<BigInteger>) = a[0] * b[0] + a[1] * b[1] + a[2] * b[2]

    private fun toNedIn(f: DirectionFrame, d: List<BigInteger>) =
        listOf(roundDiv(dot(f.north, d), ONE), roundDiv(dot(f.east, d), ONE), roundDiv(dot(f.down, d), ONE))

    private fun fromNedIn(f: DirectionFrame, v: List<BigInteger>) =
        (0..2).map { i -> roundDiv(v[0] * f.north[i] + v[1] * f.east[i] + v[2] * f.down[i], ONE) }

    /** A displacement from the point, given along the Earth's axes, as North, East and Down (section 5). */
    @JvmStatic
    fun toNed(p: List<BigInteger>, delta: List<BigInteger>, kind: String): List<BigInteger> {
        lengths(delta)
        return toNedIn(frame(p, kind), delta)
    }

    /** A displacement given as North, East and Down at the point, along the Earth's axes (section 5). */
    @JvmStatic
    fun fromNed(p: List<BigInteger>, ned: List<BigInteger>, kind: String): List<BigInteger> {
        lengths(ned)
        return fromNedIn(frame(p, kind), ned)
    }

    // ---- angles (section 6) ----

    private fun atanFx(start: BigInteger): BigInteger {
        var t = start
        repeat(3) { t = roundDiv(t * FX, FX + isqrt(FX2 + t * t)) }
        val t2 = roundDiv(t * t, FX)
        var power = t
        var total = t
        var k = 1L
        while (true) {
            power = roundDiv(power * t2, FX)
            if (power.signum() == 0) break
            val term = roundDiv(power, bi(2 * k + 1))
            total = if (k % 2 == 1L) total - term else total + term
            k += 1
        }
        return total * bi(8)
    }

    private fun angleFx(y: BigInteger, x: BigInteger): BigInteger {
        val a = y.abs()
        val b = x.abs()
        var angle = if (a <= b) atanFx(roundDiv(a * FX, b)) else HALF_PI - atanFx(roundDiv(b * FX, a))
        if (x.signum() < 0) angle = PI - angle
        return if (y.signum() < 0) angle.negate() else angle
    }

    private fun angleRootFx(y2: BigInteger, x: BigInteger): BigInteger {
        val x2 = x * x
        val angle = if (y2 <= x2) atanFx(isqrt(y2 * FX2 / x2)) else HALF_PI - atanFx(isqrt(x2 * FX2 / y2))
        return if (x.signum() < 0) PI - angle else angle
    }

    private fun picodegrees(angle: BigInteger) = roundDiv(angle * HALF_TURN, PI)

    private fun sinCos(pdeg: BigInteger): Pair<BigInteger, BigInteger> {
        val rad = roundDiv(pdeg * PI, HALF_TURN)
        return Pair(GobboDatum.sinFx(rad), GobboDatum.cosFx(rad))
    }

    private fun angleIn(name: String, v: BigInteger, low: BigInteger, high: BigInteger) {
        if (v < low || v > high) refuse("$name is out of range")
    }

    private fun distanceIn(v: BigInteger) {
        if (v.signum() < 0 || v > MAX_LENGTH_PM) refuse("distance is out of range")
    }

    private fun azimuthTiltOf(d: List<BigInteger>): List<BigInteger> {
        val h2 = d[0] * d[0] + d[1] * d[1]
        val d2 = h2 + d[2] * d[2]
        if (d2.signum() == 0) return listOf(ZERO, ZERO, ZERO)
        val azimuth = if (h2.signum() == 0) ZERO else picodegrees(angleFx(d[1], d[0].negate())).mod(FULL_TURN)
        return listOf(azimuth, picodegrees(angleRootFx(h2, d[2].negate())), isqrt(d2))
    }

    private fun fromAzimuthTiltOf(azimuth: BigInteger, tilt: BigInteger, distance: BigInteger): List<BigInteger> {
        val (sa, ca) = sinCos(azimuth.mod(FULL_TURN))
        val (st, ct) = sinCos(tilt)
        return listOf(
            roundDiv((distance * st * ca).negate(), FX2),
            roundDiv(distance * st * sa, FX2),
            roundDiv((distance * ct).negate(), FX),
        )
    }

    private fun headingPitchOf(v: List<BigInteger>): List<BigInteger> {
        val h2 = v[0] * v[0] + v[1] * v[1]
        val d2 = h2 + v[2] * v[2]
        if (d2.signum() == 0) return listOf(ZERO, ZERO, ZERO)
        val heading = if (h2.signum() == 0) ZERO else picodegrees(angleFx(v[1], v[0])).mod(FULL_TURN)
        return listOf(heading, QUARTER_TURN - picodegrees(angleRootFx(h2, v[2].negate())), isqrt(d2))
    }

    private fun fromHeadingPitchOf(heading: BigInteger, pitch: BigInteger, distance: BigInteger): List<BigInteger> {
        val (sh, ch) = sinCos(heading.mod(FULL_TURN))
        val (sp, cp) = sinCos(pitch)
        return listOf(
            roundDiv(distance * cp * ch, FX2),
            roundDiv(distance * cp * sh, FX2),
            roundDiv((distance * sp).negate(), FX),
        )
    }

    /**
     * Gobbo Azimuth, Gobbo Tilt and distance of a displacement along the
     * Earth's axes (section 7): azimuth 0 up to 360 degrees and tilt 0 to 180
     * degrees in picodegrees, distance in whole picometres cut down.
     */
    @JvmStatic
    fun azimuthTilt(delta: List<BigInteger>): List<BigInteger> = azimuthTiltOf(lengths(delta))

    /** The displacement along the Earth's axes with this Gobbo Azimuth, Gobbo Tilt and distance (section 7). */
    @JvmStatic
    fun fromAzimuthTilt(azimuth: BigInteger, tilt: BigInteger, distance: BigInteger): List<BigInteger> {
        angleIn("azimuth", azimuth, ZERO, FULL_TURN)
        angleIn("tilt", tilt, ZERO, HALF_TURN)
        distanceIn(distance)
        return fromAzimuthTiltOf(azimuth, tilt, distance)
    }

    /**
     * Heading, pitch and distance of a displacement given as North, East and
     * Down (section 8): heading 0 up to 360 degrees from North toward East,
     * pitch -90 to 90 degrees up from level, both in picodegrees.
     */
    @JvmStatic
    fun headingPitch(ned: List<BigInteger>): List<BigInteger> = headingPitchOf(lengths(ned))

    /** The North, East and Down of a displacement with this heading, pitch and distance (section 8). */
    @JvmStatic
    fun fromHeadingPitch(heading: BigInteger, pitch: BigInteger, distance: BigInteger): List<BigInteger> {
        angleIn("heading", heading, ZERO, FULL_TURN)
        angleIn("pitch", pitch, QUARTER_TURN.negate(), QUARTER_TURN)
        distanceIn(distance)
        return fromHeadingPitchOf(heading, pitch, distance)
    }

    /**
     * A heading and pitch at the point, as Gobbo Azimuth and Gobbo Tilt
     * (section 9). With [DRONE] the heading is from true north; with [GOBBO]
     * it is from the N-Line. Returns azimuth, tilt.
     */
    @JvmStatic
    fun headingToGobbo(p: List<BigInteger>, heading: BigInteger, pitch: BigInteger, kind: String): List<BigInteger> {
        val f = frame(p, kind)
        angleIn("heading", heading, ZERO, FULL_TURN)
        angleIn("pitch", pitch, QUARTER_TURN.negate(), QUARTER_TURN)
        return azimuthTiltOf(fromNedIn(f, fromHeadingPitchOf(heading, pitch, ONE))).take(2)
    }

    /**
     * A Gobbo Azimuth and Gobbo Tilt, as the heading and pitch at the point
     * (section 9). With [DRONE] the heading is from true north; with [GOBBO]
     * it is from the N-Line. Returns heading, pitch.
     */
    @JvmStatic
    fun gobboToHeading(p: List<BigInteger>, azimuth: BigInteger, tilt: BigInteger, kind: String): List<BigInteger> {
        val f = frame(p, kind)
        angleIn("azimuth", azimuth, ZERO, FULL_TURN)
        angleIn("tilt", tilt, ZERO, HALF_TURN)
        return headingPitchOf(toNedIn(f, fromAzimuthTiltOf(azimuth, tilt, ONE))).take(2)
    }

    // ---- places (section 1) ----

    /** The centre of a Gobbo Voxel in whole picometres from the Earth's centre. */
    @JvmStatic
    fun pointOfVoxel(pathInt: BigInteger, depth: Long): List<BigInteger> {
        if (depth < 0 || depth > 60) refuse("depth must be a whole number from 0 to 60")
        if (pathInt.signum() < 0 || pathInt.shiftRight(3 * depth.toInt()).signum() != 0) refuse("pathInt does not fit the depth")
        val c = GobboDatum.voxelCenterEcefPm(pathInt, depth.toInt())
        return listOf(c.x, c.y, c.z)
    }

    /**
     * A stated latitude, longitude and height in whole picometres from the
     * Earth's centre. The height is metres above the WGS 84 ellipsoid; null
     * puts the point on the ellipsoid. Out of range values are refused, as
     * the size line refuses them.
     */
    @JvmStatic
    fun pointOfPosition(lat: Double, lon: Double, alt: Double?): List<BigInteger> =
        Line3.gridPm(lat, lon, alt ?: 0.0).map { it - GobboDatum.OFFSET_PM }
}
