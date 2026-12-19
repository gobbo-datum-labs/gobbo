// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

package com.gobbodatumlabs.gobbo

import java.math.BigInteger

/**
 * Everything a producer states about one fact (spec/STAMP_LINE_3.md 6.1).
 * A null [positionError] means "not stated".
 */
data class Stamp3(
    val pathInt: BigInteger,
    val depth: Long,
    val temporalMs: Long,
    val assignment: String,
    val metric: String,
    val point: String,
    val source: String,
    val createdAtMs: Long,
    val factKind: String,
    val positionError: Double? = null,
    val pointValue: String? = null,
    val lat: Double? = null,
    val lon: Double? = null,
    val alt: Double? = null,
    val latText: String? = null,
    val lonText: String? = null,
    val altText: String? = null,
    val pointError: Double? = null,
)

/**
 * The exactitude line: identity epoch 3, `stampv:3`, `factv:1` and the
 * written address `gv1`. Normative text: spec/STAMP_LINE_3.md. Conformance
 * vectors: conformance/stamp-line-3-vectors.json.
 *
 * Nothing here changes the frozen lines. Every function gives the one answer
 * the standard defines or throws [GobboException]; none substitutes a default.
 */
object Line3 {
    const val STAMP_LINE_3 = "stampv:3"
    const val FACT_LINE_1 = "factv:1"
    const val NOT_STATED = "not stated"
    const val MAX_DEPTH = 60
    /** The last millisecond of the year 9999. */
    const val MAX_TIME_MS = 253402300799999L
    @JvmField
    val FACT_KINDS = listOf("raw_measurement", "derived_measurement", "estimate", "label", "correction")

    private val ONE = BigInteger.ONE
    private fun refuse(msg: String): Nothing = throw GobboException("gobbo line 3: $msg")

    /** The stated position error in whole picometres, rounded up (4.1). */
    @JvmStatic
    fun errorRadiusPm(errorM: Double): BigInteger {
        if (errorM.isNaN() || errorM.isInfinite() || errorM <= 0.0) refuse("position error must be finite and greater than 0")
        return GobboDatum.ceilDiv(GobboDatum.float64ToFx(errorM), GobboDatum.FX_PER_PM)
    }

    internal fun gridPm(lat: Double, lon: Double, alt: Double): List<BigInteger> {
        if (listOf(lat, lon, alt).any { it.isNaN() || it.isInfinite() }) refuse("latitude, longitude and height must be finite numbers")
        if (lat < -90.0 || lat > 90.0) refuse("latitude must be from -90 to 90")
        if (lon < -180.0 || lon > 180.0) refuse("longitude must be from -180 to 180")
        return try {
            GobboDatum.gobboPm(GobboDatum.llaToEcefPm(lat, lon, alt))
        } catch (e: GobboException) {
            refuse("the position is outside the datum")
        }
    }

    private fun containmentDepth(g: List<BigInteger>, r: BigInteger): Int {
        if (r.signum() < 1) refuse("error radius must be at least one picometre")
        val root = GobboDatum.ROOT_PM
        if (g.any { (it - r).signum() < 0 || it + r >= root }) refuse("the error volume is not inside the datum")
        for (depth in MAX_DEPTH downTo 0) {
            val scale = ONE.shiftLeft(depth)
            if (g.all { GobboDatum.floorDiv((it - r) * scale, root) == GobboDatum.floorDiv((it + r) * scale, root) }) return depth
        }
        refuse("the error volume is not inside the datum")
    }

    /**
     * The Gobbo Voxel of a position under identity epoch 3. [errorM] is the
     * stated position error in metres (strict containment, factor 1.0); null
     * means the error is not stated: the depth is then 60 and no weight is
     * claimed (4.3).
     */
    @JvmStatic
    fun voxelForError(lat: Double, lon: Double, alt: Double, errorM: Double?): Voxel {
        val g = gridPm(lat, lon, alt)
        val depth = if (errorM == null) MAX_DEPTH else containmentDepth(g, errorRadiusPm(errorM))
        return Voxel(GobboDatum.pathIntFromGobboPm(g, depth), depth)
    }

    internal fun checkAddress(pathInt: BigInteger, depth: Long) {
        if (depth < 0 || depth > MAX_DEPTH) refuse("depth must be a whole number from 0 to 60")
        if (pathInt.signum() < 0 || pathInt.bitLength() > 3 * depth) refuse("pathInt must be a whole number from 0 to 8^depth - 1")
    }

    /** Whether voxel A contains voxel B (4.5). */
    @JvmStatic
    fun voxelContains(pathA: BigInteger, depthA: Long, pathB: BigInteger, depthB: Long): Boolean {
        checkAddress(pathA, depthA)
        checkAddress(pathB, depthB)
        return depthA <= depthB && pathB.shiftRight((3 * (depthB - depthA)).toInt()) == pathA
    }

    internal fun checkTime(name: String, ms: Long): String {
        if (ms < 0 || ms > MAX_TIME_MS) refuse("$name must be whole milliseconds from 0 to $MAX_TIME_MS")
        return ms.toString()
    }

    /** Whole milliseconds from a time text of 1 to 31 ASCII digits; anything else is refused (section 5). */
    @JvmStatic
    fun timeMsFromText(text: String): Long {
        val n = text.length
        if (n < 1 || n > 31 || text.any { it < '0' || it > '9' }) refuse("time text must be 1 to 31 ASCII digits")
        val v = BigInteger(text)
        val ms = when {
            n >= 22 -> v / BigInteger.TEN.pow(12)
            n >= 17 -> v / BigInteger.TEN.pow(6)
            n >= 15 -> v / BigInteger.TEN.pow(3)
            n >= 12 -> v
            else -> v * BigInteger.valueOf(1000)
        }
        if (ms.bitLength() > 62) refuse("time must be whole milliseconds from 0 to $MAX_TIME_MS")
        checkTime("time", ms.toLong())
        return ms.toLong()
    }

    private fun text(name: String, value: String?): String {
        if (value == null) return ""
        return try {
            Gobbo.normalizeField(name, value)
        } catch (e: GobboException) {
            refuse("$name holds a control character")
        }
    }

    internal fun number(name: String, value: Double?): String {
        if (value == null) return ""
        if (value.isNaN() || value.isInfinite()) refuse("$name must be finite")
        return Gobbo.jsNumberString(value)
    }

    private fun sharedLines(s: Stamp3): List<String> {
        checkAddress(s.pathInt, s.depth)
        return listOf(
            Gobbo.line("pathInt", s.pathInt.toString()),
            Gobbo.line("depth", s.depth.toString()),
            Gobbo.line("temporal", checkTime("temporal", s.temporalMs)),
            Gobbo.line("assignment", text("assignment", s.assignment)),
            Gobbo.line("metric", text("metric", s.metric)),
            Gobbo.line("point", text("point", s.point)),
        )
    }

    /** The `stampv:3` canonical string (6.1). */
    @JvmStatic
    fun canonicalString(s: Stamp3): String {
        if (s.factKind !in FACT_KINDS) refuse("factKind must be one of " + FACT_KINDS.joinToString(", "))
        val positionError = if (s.positionError == null) NOT_STATED else {
            errorRadiusPm(s.positionError)
            Gobbo.jsNumberString(s.positionError)
        }
        val pe = s.pointError
        if (pe != null && (pe.isNaN() || pe.isInfinite() || pe < 0.0)) refuse("pointError must be finite and 0 or greater")
        val lines = mutableListOf(STAMP_LINE_3, Gobbo.line("datumId", Gobbo.DATUM_ID), Gobbo.line("epoch", "3"))
        lines += sharedLines(s)
        lines += Gobbo.line("pointValue", text("pointValue", s.pointValue))
        lines += Gobbo.line("lat", number("lat", s.lat))
        lines += Gobbo.line("lon", number("lon", s.lon))
        lines += Gobbo.line("alt", number("alt", s.alt))
        lines += Gobbo.line("latText", text("latText", s.latText))
        lines += Gobbo.line("lonText", text("lonText", s.lonText))
        lines += Gobbo.line("altText", text("altText", s.altText))
        lines += Gobbo.line("positionError", positionError)
        lines += Gobbo.line("pointError", number("pointError", s.pointError))
        lines += Gobbo.line("factKind", s.factKind)
        lines += Gobbo.line("source", text("source", s.source))
        lines += Gobbo.line("createdAt", checkTime("createdAt", s.createdAtMs))
        return lines.joinToString("\n")
    }

    /** The record ID: SHA-256 of the `stampv:3` canonical string (6.4). */
    @JvmStatic
    fun stampId(s: Stamp3): String = Gobbo.computeStampId(canonicalString(s))

    /**
     * The STAMP vector of a record of this line (spec section 10): the
     * `stampvec:1` vector unchanged. The record must be valid for the record
     * ID first. Index 7 is the time in milliseconds and index 8 is 0; a
     * position error that is not stated stays not stated (index 14 is 0).
     */
    @JvmStatic
    fun stampVector(s: Stamp3): DoubleArray {
        canonicalString(s)
        return StampVector.build(
            StampVectorInput(
                pathInt = s.pathInt.toString(),
                depth = s.depth,
                // 27 digits: read by stampvec:1 as femtoseconds, so index 7 is
                // the milliseconds and index 8 is 0 for every time of this line.
                temporal = s.temporalMs.toString().padStart(15, '0') + "000000000000",
                assignment = s.assignment,
                metric = s.metric,
                point = s.point,
                pointValue = s.pointValue,
                lat = s.lat,
                lon = s.lon,
                alt = s.alt,
                source = s.source,
                createdAtMs = s.createdAtMs,
                pointError = s.pointError,
                positionErrorM = s.positionError,
                factKind = s.factKind,
            ),
        )
    }

    /** The `factv:1` canonical string (section 7). Reads only the address, the time and the Assignment, Metric and Point. */
    @JvmStatic
    fun factCanonicalString(s: Stamp3): String =
        (listOf(FACT_LINE_1, Gobbo.line("datumId", Gobbo.DATUM_ID)) + sharedLines(s)).joinToString("\n")

    /** The fact ID: the same for every record of the same fact. */
    @JvmStatic
    fun factId(s: Stamp3): String = Gobbo.computeStampId(factCanonicalString(s))

    private fun checkDigits(pathInt: BigInteger, depth: Long): String {
        val n = BigInteger("%02d".format(depth) + pathInt.toString())
        return "%02d".format(98 - (n * BigInteger.valueOf(100)).mod(BigInteger.valueOf(97)).toInt())
    }

    /** The written address `gv1:<depth>:<pathInt>:<check>` (section 8). */
    @JvmStatic
    fun formatAddress(pathInt: BigInteger, depth: Long): String {
        checkAddress(pathInt, depth)
        return "gv1:$depth:$pathInt:${checkDigits(pathInt, depth)}"
    }

    private val ADDRESS = Regex("gv1:(0|[1-9][0-9]?):(0|[1-9][0-9]*):([0-9]{2})")

    /** Reads a written address back to a [Voxel]; anything invalid is refused. */
    @JvmStatic
    fun parseAddress(text: String): Voxel {
        val m = ADDRESS.matchEntire(text) ?: refuse("not a written Gobbo Voxel address")
        val depth = m.groupValues[1].toLong()
        val pathInt = BigInteger(m.groupValues[2])
        checkAddress(pathInt, depth)
        if (m.groupValues[3] != checkDigits(pathInt, depth)) refuse("the check digits of the address do not match")
        return Voxel(pathInt, depth.toInt())
    }
}
