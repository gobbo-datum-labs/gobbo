// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

package com.gobbodatumlabs.gobbo

import java.math.BigInteger
import kotlin.math.abs
import kotlin.math.acos
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.sin
import kotlin.math.sqrt

/** A point in ECEF, integer picometres. */
data class EcefPm(val x: BigInteger, val y: BigInteger, val z: BigInteger)

/** A Gobbo Voxel address: the integer path and its depth, always together. */
data class Voxel(val pathInt: BigInteger, val depth: Int) {
    /** The path as octal digits, one per level, left-padded to the depth. */
    val pathOct: String get() = GobboDatum.pathIntToPathOct(pathInt, depth)
}

/** Exact bounds of a Gobbo Voxel in Gobbo picometres: lowest value inside on each axis (x, y, z), and the first value outside. */
data class BoundsPm(val min: List<BigInteger>, val max: List<BigInteger>)

/** Every intermediate of the latitude, longitude, altitude to ECEF steps at the 10^30 scale. The conformance pack pins each one. */
data class EcefFxTrace(
    val phiFx: BigInteger, val lambdaFx: BigInteger,
    val sinPhiFx: BigInteger, val cosPhiFx: BigInteger,
    val sinLambdaFx: BigInteger, val cosLambdaFx: BigInteger,
    val wFx: BigInteger, val nFx: BigInteger, val nReducedFx: BigInteger,
    val xFx: BigInteger, val yFx: BigInteger, val zFx: BigInteger,
)

/** The local GHN frame at an ECEF point: unit vectors north (N-Line), east and down (G-Line, toward the Earth's centre). */
class GhnBasis(val north: DoubleArray, val east: DoubleArray, val down: DoubleArray)

/** Gobbo Azimuth (traverse), Gobbo Tilt and distance of an ECEF offset. */
data class TwoTd(val traverseDeg: Double, val tiltDeg: Double, val distanceM: Double)

/** Input of the retired stampv:1 canonical string. Kept only to check the ids of STAMPs minted before stampv:2; never mint with it. */
data class CanonicalV1Input(
    val pathOct: String? = null,
    val pathInt: String,
    val depth: Long,
    val temporal: String,
    val assignment: String,
    val metric: String,
    val point: String,
    val pointValue: String? = null,
    val lat: Double? = null,
    val lon: Double? = null,
    val alt: Double? = null,
    val source: String,
    val createdAtMs: Long,
)

/**
 * The Gobbo 9D Voxel Datum: latitude, longitude and altitude to the Gobbo
 * Voxel address (spec/GOBBO_DATUM_V2_EXACT_TRANSFORM.md).
 *
 * Everything that decides an address is integer arithmetic at a fixed scale
 * of 10^30, so the same input gives the same Gobbo Voxel on every machine.
 * The Double helpers (ECEF metres, the GHN frame, Gobbo Azimuth and Tilt, the
 * segment walk) are for display and vectors and never decide an address.
 */
object GobboDatum {
    /** Deepest level of the Gobbo Voxel tree. */
    const val MAX_DEPTH = 60
    /** Edge of the root Gobbo Voxel in metres. */
    const val ROOT_METERS = 1_000_000_000.0
    /** Offset from ECEF to Gobbo coordinates in metres (the root centre). */
    const val CENTER_METERS = ROOT_METERS / 2

    private val ZERO = BigInteger.ZERO
    private val ONE = BigInteger.ONE
    private val TWO = BigInteger.TWO
    private fun bi(v: Long) = BigInteger.valueOf(v)

    internal val FX = BigInteger.TEN.pow(30)
    internal val FX_PER_PM = BigInteger.TEN.pow(18)
    internal val PI_FX = parseDecimalToFx("3.141592653589793238462643383279502884197")
    internal val HALF_PI_FX = roundDiv(PI_FX, TWO)
    private val A_FX = parseDecimalToFx("6378137")
    private val B_FX = parseDecimalToFx("6356752.314245")
    internal val E2_FX = FX - roundDiv(B_FX * B_FX, roundDiv(A_FX * A_FX, FX))
    private val ONE_MINUS_E2_FX = FX - E2_FX
    internal val ROOT_PM = BigInteger.TEN.pow(21)
    internal val OFFSET_PM = bi(5) * BigInteger.TEN.pow(20)

    /** Floor division, d > 0. */
    fun floorDiv(n: BigInteger, d: BigInteger): BigInteger {
        val qr = n.divideAndRemainder(d)
        return if (n.signum() < 0 && qr[1].signum() != 0) qr[0] - ONE else qr[0]
    }

    /** The one rounding rule: floor((2n + d) / (2d)), d > 0. Ties go up. */
    fun roundDiv(n: BigInteger, d: BigInteger): BigInteger = floorDiv(n.shiftLeft(1) + d, d.shiftLeft(1))

    /** Ceiling division, d > 0. */
    fun ceilDiv(n: BigInteger, d: BigInteger): BigInteger = floorDiv(n + d - ONE, d)

    private fun mulFx(a: BigInteger, b: BigInteger) = roundDiv(a * b, FX)

    /** Parse a plain decimal string ("-123.456", "42") to the 10^30 scale. */
    fun parseDecimalToFx(s: String): BigInteger {
        val m = Regex("^([+-]?)(\\d+)(?:\\.(\\d+))?$").matchEntire(s.trim())
            ?: throw GobboException("invalid decimal string \"$s\"")
        val frac = m.groupValues[3]
        val unscaled = BigInteger(m.groupValues[2] + frac)
        val f = frac.length
        val magnitude = if (f <= 30) unscaled * BigInteger.TEN.pow(30 - f) else roundDiv(unscaled, BigInteger.TEN.pow(f - 30))
        return if (m.groupValues[1] == "-") magnitude.negate() else magnitude
    }

    /** A Double to the 10^30 scale, exactly (one rounding, only for negative binary exponents). */
    fun float64ToFx(v: Double): BigInteger {
        if (v.isNaN() || v.isInfinite()) throw GobboException("non-finite input $v")
        if (v == 0.0) return ZERO
        val bits = v.toRawBits()
        val rawExp = ((bits ushr 52) and 0x7ff).toInt()
        val frac = bits and 0x000fffffffffffffL
        val mantissa = if (rawExp == 0) frac else frac or (1L shl 52)
        val e = if (rawExp == 0) -1074 else rawExp - 1075
        val m = bi(mantissa) * FX
        val magnitude = if (e >= 0) m.shiftLeft(e) else roundDiv(m, ONE.shiftLeft(-e))
        return if (bits < 0) magnitude.negate() else magnitude
    }

    /** 10^30-scale metres to integer picometres. */
    fun fxToPm(fx: BigInteger): BigInteger = roundDiv(fx, FX_PER_PM)

    /** Double metres to integer picometres. */
    fun ecefFloatToPm(v: Double): BigInteger = fxToPm(float64ToFx(v))

    internal fun isqrt(n: BigInteger): BigInteger {
        if (n < TWO) return n
        var x = ONE.shiftLeft((n.bitLength() + 1) / 2)
        while (true) {
            val next = (x + n / x).shiftRight(1)
            if (next >= x) return x
            x = next
        }
    }

    private fun sinTaylor(x: BigInteger): BigInteger {
        val x2 = mulFx(x, x)
        var t = x
        var sum = x
        var k = 1L
        while (t.signum() != 0) {
            t = roundDiv(mulFx(t, x2), bi(2 * k * (2 * k + 1))).negate()
            sum += t
            k++
        }
        return sum
    }

    private fun cosTaylor(x: BigInteger): BigInteger {
        val x2 = mulFx(x, x)
        var t = FX
        var sum = FX
        var k = 1L
        while (true) {
            t = roundDiv(mulFx(t, x2), bi((2 * k - 1) * (2 * k))).negate()
            if (t.signum() == 0) return sum
            sum += t
            k++
        }
    }

    private fun reduceAngle(rad: BigInteger): Pair<BigInteger, Int> {
        val k = roundDiv(rad, HALF_PI_FX)
        return Pair(rad - k * HALF_PI_FX, k.mod(bi(4)).toInt())
    }

    internal fun sinFx(rad: BigInteger): BigInteger {
        val (r, q) = reduceAngle(rad)
        return when (q) { 0 -> sinTaylor(r); 1 -> cosTaylor(r); 2 -> sinTaylor(r).negate(); else -> cosTaylor(r).negate() }
    }

    internal fun cosFx(rad: BigInteger): BigInteger {
        val (r, q) = reduceAngle(rad)
        return when (q) { 0 -> cosTaylor(r); 1 -> sinTaylor(r).negate(); 2 -> cosTaylor(r).negate(); else -> sinTaylor(r) }
    }

    /** Latitude and longitude in degrees and altitude in metres (all at the 10^30 scale) to ECEF, in the frozen order of operations. */
    fun llaToEcefFxTrace(latFx: BigInteger, lonFx: BigInteger, altFx: BigInteger): EcefFxTrace {
        val d90 = bi(90) * FX
        val d180 = bi(180) * FX
        val d360 = bi(360) * FX
        val lat = latFx.max(d90.negate()).min(d90)
        val lon = (lonFx + d180).mod(d360) - d180
        val phi = roundDiv(lat * PI_FX, d180)
        val lambda = roundDiv(lon * PI_FX, d180)
        val s = sinFx(phi)
        val c = cosFx(phi)
        val sinLambda = sinFx(lambda)
        val cosLambda = cosFx(lambda)
        val t = FX - mulFx(E2_FX, mulFx(s, s))
        val w = isqrt(t * FX)
        val n = roundDiv(A_FX * FX, w)
        val nPlusAlt = n + altFx
        val nReduced = mulFx(n, ONE_MINUS_E2_FX)
        return EcefFxTrace(
            phi, lambda, s, c, sinLambda, cosLambda, w, n, nReduced,
            mulFx(mulFx(nPlusAlt, c), cosLambda),
            mulFx(mulFx(nPlusAlt, c), sinLambda),
            mulFx(nReduced + altFx, s),
        )
    }

    /** Latitude and longitude in degrees and altitude in metres to ECEF integer picometres. This is the transform that decides the Gobbo Voxel. */
    fun llaToEcefPm(lat: Double, lon: Double, alt: Double): EcefPm {
        val t = llaToEcefFxTrace(float64ToFx(lat), float64ToFx(lon), float64ToFx(alt))
        return EcefPm(fxToPm(t.xFx), fxToPm(t.yFx), fxToPm(t.zFx))
    }

    internal fun gobboPm(p: EcefPm): List<BigInteger> {
        val g = listOf(OFFSET_PM + p.x, OFFSET_PM + p.y, OFFSET_PM + p.z)
        if (g.any { it.signum() < 0 || it >= ROOT_PM }) throw GobboException("Point outside the root Gobbo Voxel")
        return g
    }

    private fun axisIndex(g: BigInteger, depth: Int): BigInteger {
        val total = ONE.shiftLeft(depth)
        val ix = floorDiv(g * total, ROOT_PM)
        return if (ix.signum() < 0) ZERO else if (ix >= total) total - ONE else ix
    }

    private fun minPm(index: BigInteger, depth: Int) = ceilDiv(index * ROOT_PM, ONE.shiftLeft(depth))

    /** The integer path of grid cell (ix, iy, iz) at depth. */
    fun pathIntFromGridCell(ix: BigInteger, iy: BigInteger, iz: BigInteger, depth: Int): BigInteger {
        var path = ZERO
        for (level in depth - 1 downTo 0) {
            val label = (if (ix.testBit(level)) 4 else 0) + (if (iy.testBit(level)) 2 else 0) + (if (iz.testBit(level)) 1 else 0)
            path = path.shiftLeft(3) + bi(label.toLong())
        }
        return path
    }

    private fun gridCellFromPathInt(pathInt: BigInteger, depth: Int): List<BigInteger> =
        (0..2).map { axis ->
            var v = ZERO
            for (level in depth - 1 downTo 0) {
                v = v.shiftLeft(1)
                if (pathInt.testBit(level * 3 + 2 - axis)) v = v.setBit(0)
            }
            v
        }

    private fun clampDepth(depth: Int) = max(0, min(MAX_DEPTH, depth))

    internal fun pathIntFromGobboPm(g: List<BigInteger>, depth: Int) =
        pathIntFromGridCell(axisIndex(g[0], depth), axisIndex(g[1], depth), axisIndex(g[2], depth), depth)

    /** The integer path of the Gobbo Voxel at depth that holds an ECEF point given in integer picometres. */
    fun pathIntFromEcefPm(p: EcefPm, depth: Int): BigInteger = pathIntFromGobboPm(gobboPm(p), clampDepth(depth))

    /** The Gobbo Voxel at depth (0 to 60) that holds a point. */
    fun computeGobbo(lat: Double, lon: Double, alt: Double, depth: Int): Voxel {
        val d = clampDepth(depth)
        return Voxel(pathIntFromGobboPm(gobboPm(llaToEcefPm(lat, lon, alt)), d), d)
    }

    private fun marginRadiusPm(precisionM: Double): BigInteger {
        val safe = if (precisionM.isNaN() || precisionM.isInfinite()) 5.0 else max(precisionM, 0.001)
        return ceilDiv(bi(23) * float64ToFx(safe), bi(20) * FX_PER_PM)
    }

    private fun chooseDepth(g: List<BigInteger>, precisionM: Double): Int {
        val r = marginRadiusPm(precisionM)
        var start = -1
        var needs = r.shiftLeft(1)
        while (start < MAX_DEPTH && needs <= ROOT_PM) {
            start++
            needs = needs.shiftLeft(1)
        }
        for (depth in start downTo 0) {
            val total = ONE.shiftLeft(depth)
            if (g.all { floorDiv((it - r) * total, ROOT_PM) == floorDiv((it + r) * total, ROOT_PM) }) return depth
        }
        return 0
    }

    /** The deepest Gobbo Voxel that fully holds a sphere of radius precisionM metres (with the 1.15 margin) around a point. */
    fun computeGobboHigh(lat: Double, lon: Double, alt: Double, precisionM: Double): Voxel {
        val g = gobboPm(llaToEcefPm(lat, lon, alt))
        val d = chooseDepth(g, precisionM)
        return Voxel(pathIntFromGobboPm(g, d), d)
    }

    /** Integer path to octal digits, left-padded to depth. Refuses a path that cannot be a Gobbo Voxel at that depth. */
    fun pathIntToPathOct(pathInt: BigInteger, depth: Int): String {
        if (pathInt.signum() < 0) throw GobboException("pathInt must be >= 0")
        val s = if (pathInt.signum() == 0) "" else pathInt.toString(8)
        if (depth <= 0) {
            if (s.isEmpty()) return "0"
            throw GobboException("pathInt is not the root")
        }
        if (s.length > depth) throw GobboException("pathInt has ${s.length} octal digits but depth is $depth")
        return "0".repeat(depth - s.length) + s
    }

    /** Octal digits to the integer path. Refuses any character outside 0 to 7. */
    fun pathOctToPathInt(pathOct: String): BigInteger {
        if (pathOct.isEmpty()) return ZERO
        if (!pathOct.all { it in '0'..'7' }) throw GobboException("pathOct \"$pathOct\" contains non-octal characters")
        return BigInteger(pathOct, 8)
    }

    /** Exact bounds of a Gobbo Voxel. */
    fun voxelBoundsPm(pathInt: BigInteger, depth: Int): BoundsPm {
        if (depth <= 0) return BoundsPm(listOf(ZERO, ZERO, ZERO), listOf(ROOT_PM, ROOT_PM, ROOT_PM))
        val cell = gridCellFromPathInt(pathInt, depth)
        return BoundsPm(cell.map { minPm(it, depth) }, cell.map { minPm(it + ONE, depth) })
    }

    /** The centre of a Gobbo Voxel in ECEF integer picometres: the point inside it where its eight children meet. */
    fun voxelCenterEcefPm(pathInt: BigInteger, depth: Int): EcefPm {
        if (depth <= 0) return EcefPm(ZERO, ZERO, ZERO)
        val c = gridCellFromPathInt(pathInt.shiftLeft(3) + bi(7), depth + 1).map { minPm(it, depth + 1) - OFFSET_PM }
        return EcefPm(c[0], c[1], c[2])
    }

    private fun gridIndexToMeters(index: BigInteger, depth: Int): Double {
        val cell = ROOT_METERS / 2.0.pow(depth)
        val low = index.and(bi(4095)).toLong().toDouble()
        val high = index.shiftRight(12).toLong().toDouble()
        return high * (cell * 4096.0) + low * cell
    }

    /** Bounds of a Gobbo Voxel in Gobbo metres as Double, for display: min x, max x, min y, max y, min z, max z. */
    fun voxelBoundsM(pathInt: BigInteger, depth: Int): DoubleArray {
        if (depth <= 0) return doubleArrayOf(0.0, ROOT_METERS, 0.0, ROOT_METERS, 0.0, ROOT_METERS)
        val c = gridCellFromPathInt(pathInt, depth)
        return DoubleArray(6) { i -> gridIndexToMeters(if (i % 2 == 0) c[i / 2] else c[i / 2] + ONE, depth) }
    }

    // -- Double helpers: display and vectors only ---------------------------

    /** Latitude, longitude, altitude to ECEF metres in Double. For display and vectors; the address comes from [llaToEcefPm]. */
    fun llaToEcef(lat: Double, lon: Double, alt: Double): DoubleArray {
        val a = 6378137.0
        val b = 6356752.314245
        val e2 = 1 - (b * b) / (a * a)
        val la = max(-90.0, min(90.0, lat))
        var n = (lon + 180) % 360
        if (n < 0) n += 360
        val phi = la * Math.PI / 180
        val lambda = (n - 180) * Math.PI / 180
        val s = sin(phi)
        val c = cos(phi)
        val nn = a / sqrt(1 - e2 * s * s)
        return doubleArrayOf((nn + alt) * c * cos(lambda), (nn + alt) * c * sin(lambda), (nn * (1 - e2) + alt) * s)
    }

    /** ECEF metres to Gobbo metres. Refuses a point outside the root Gobbo Voxel. */
    fun ecefToGobbo(x: Double, y: Double, z: Double): DoubleArray {
        val g = doubleArrayOf(CENTER_METERS + x, CENTER_METERS + y, CENTER_METERS + z)
        if (g.any { it < 0 || it >= ROOT_METERS }) throw GobboException("Point outside the root Gobbo Voxel")
        return g
    }

    private fun mag(v: DoubleArray) = sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])

    /** The GHN frame at an ECEF point in metres. */
    fun ghnBasisFromEcef(x: Double, y: Double, z: Double): GhnBasis {
        val r = mag(doubleArrayOf(x, y, z))
        if (r < 1e-10) return GhnBasis(doubleArrayOf(0.0, 0.0, 1.0), doubleArrayOf(0.0, 1.0, 0.0), doubleArrayOf(0.0, 0.0, -1.0))
        val up = doubleArrayOf(x / r, y / r, z / r)
        val down = doubleArrayOf(-up[0], -up[1], -up[2])
        val dot = up[2]
        var north = doubleArrayOf(0.0 - dot * up[0], 0.0 - dot * up[1], 1.0 - dot * up[2])
        var nMag = mag(north)
        if (nMag < 1e-10) {
            val dotY = up[1]
            north = doubleArrayOf(0.0 - dotY * up[0], 1.0 - dotY * up[1], 0.0 - dotY * up[2])
            nMag = mag(north)
            if (up[2] < 0) north = doubleArrayOf(-north[0], -north[1], -north[2])
        }
        north = doubleArrayOf(north[0] / nMag, north[1] / nMag, north[2] / nMag)
        val east = doubleArrayOf(
            down[1] * north[2] - down[2] * north[1],
            down[2] * north[0] - down[0] * north[2],
            down[0] * north[1] - down[1] * north[0],
        )
        val eMag = mag(east)
        return GhnBasis(north, doubleArrayOf(east[0] / eMag, east[1] / eMag, east[2] / eMag), down)
    }

    /** Traverse is the angle in the X-Y plane from -X (0 to 360 degrees); tilt is the angle from -Z toward +Z (0 to 180). */
    fun ecefOffsetToTwoTd(dx: Double, dy: Double, dz: Double): TwoTd {
        val d = sqrt(dx * dx + dy * dy + dz * dz)
        if (d < 1e-10) return TwoTd(0.0, 0.0, 0.0)
        val tilt = acos(max(-1.0, min(1.0, -dz / d))) * 180 / Math.PI
        var traverse = 0.0
        if (sqrt(dx * dx + dy * dy) >= 1e-10) {
            traverse = atan2(dy, -dx) * 180 / Math.PI
            if (traverse < 0) traverse += 360
        }
        return TwoTd(traverse, tilt, d)
    }

    /** The ordered Gobbo Voxels (integer paths at depth, 1 to 60) that the straight ECEF segment from start to end passes through. */
    fun traverseVoxelsBetweenEcef(start: DoubleArray, end: DoubleArray, depth: Int): List<BigInteger> {
        if (depth < 1 || depth > MAX_DEPTH) throw GobboException("depth must be 1-60")
        val eps = 1e-9
        val g0 = ecefToGobbo(start[0], start[1], start[2])
        val g1 = ecefToGobbo(end[0], end[1], end[2])
        val d = DoubleArray(3) { g1[it] - g0[it] }
        val n = 2.0.pow(depth)
        val h = ROOT_METERS / n
        val idx = DoubleArray(3) { axisIndex(ecefFloatToPm(start[it]) + OFFSET_PM, depth).toLong().toDouble() }
        fun cell() = pathIntFromGridCell(bi(idx[0].toLong()), bi(idx[1].toLong()), bi(idx[2].toLong()), depth)
        if (d.all { abs(it) < eps }) return listOf(cell())
        val step = DoubleArray(3) { if (d[it] > eps) 1.0 else if (d[it] < -eps) -1.0 else 0.0 }
        val tDelta = DoubleArray(3) { if (abs(d[it]) > eps) h / abs(d[it]) else Double.POSITIVE_INFINITY }
        val tMax = DoubleArray(3) {
            if (step[it] > 0) ((idx[it] + 1) * h - g0[it]) / d[it]
            else if (step[it] < 0) (idx[it] * h - g0[it]) / d[it]
            else Double.POSITIVE_INFINITY
        }
        val out = ArrayList<BigInteger>()
        var t = 0.0
        val maxSteps = n * 4 + 32
        var iter = 0.0
        while (iter < maxSteps) {
            iter++
            if (idx.any { it < 0 || it >= n }) break
            val tNext = min(min(tMax[0], tMax[1]), min(tMax[2], 1.0))
            if (tNext > t + eps) out.add(cell())
            if (tNext >= 1 - eps) break
            t = tNext
            for (a in 0..2) {
                if (abs(tMax[a] - tNext) <= eps * (1 + abs(tNext)) && step[a] != 0.0) {
                    idx[a] += step[a]
                    tMax[a] += tDelta[a]
                }
            }
        }
        return out
    }

    /** The retired stampv:1 canonical string. */
    fun toCanonicalStringV1(s: CanonicalV1Input): String {
        fun num(v: Double?) = if (v == null) "" else Gobbo.jsNumberString(v)
        return listOf(
            "datumId:${Gobbo.DATUM_ID}",
            "pathOct:${s.pathOct ?: ""}",
            "pathInt:${s.pathInt}",
            "depth:${s.depth}",
            "temporal:${s.temporal}",
            "assignment:${s.assignment}",
            "metric:${s.metric}",
            "point:${s.point}",
            "pointValue:${s.pointValue ?: ""}",
            "lat:${num(s.lat)}",
            "lon:${num(s.lon)}",
            "alt:${num(s.alt)}",
            "source:${s.source}",
            "createdAt:${s.createdAtMs}",
        ).joinToString("\n")
    }

    /** The stamp_id of the retired stampv:1 canonical string. */
    fun stampIdV1(s: CanonicalV1Input): String = Gobbo.computeStampId(toCanonicalStringV1(s))
}
