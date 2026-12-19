// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

package com.gobbodatumlabs.gobbo

import java.math.BigInteger

/** One UTC time cell: the whole year, month, day, hour, minute, second or decimal of a second. */
data class TimeCell(
    /** The canonical text, as hashed. */
    val text: String,
    /** 1 year, 2 month, 3 day, 4 hour, 5 minute, 6 second, 6 + n for n decimals of a second. */
    val level: Int,
    /** First instant of the cell, in femtoseconds from 1970-01-01T00:00:00 UTC. */
    val startFs: BigInteger,
    /** First instant after the cell, in the same count. */
    val endFs: BigInteger,
)

/**
 * Everything a producer states about one fact (spec/STAMP_LINE_4.md 6.1).
 * [temporal] is the time cell as text. A null [positionError] means "not
 * stated"; a null [alt] means the height is not stated.
 */
data class Stamp4(
    val pathInt: BigInteger,
    val depth: Long,
    val temporal: String,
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

/** Two Gobbo Voxels side by side: the sure fact first, then the distance. */
data class VoxelComparison(
    /** `same`, `a_holds_b`, `b_holds_a` or `apart`. */
    val relation: String,
    /** Centre to centre, whole picometres (rounded down). */
    val centrePm: BigInteger,
    /** Edge of Gobbo Voxel A, whole picometres (rounded down). */
    val edgeAPm: BigInteger,
    /** Edge of Gobbo Voxel B, whole picometres (rounded down). */
    val edgeBPm: BigInteger,
)

/**
 * What a producer states about one fact. The position is numbers ([lat],
 * [lon] and, when it is stated, [alt]) or letters ([latText], [lonText] and,
 * when it is stated, [altText]), never both. The position error is a number
 * or letters, or neither when none was recorded. [point] is text as written;
 * a Double is first written with `Gobbo.jsNumberString` and a whole number as
 * its digits.
 */
data class RecordInput4(
    val time: String,
    val assignment: String,
    val metric: String,
    val point: String,
    val source: String,
    val createdAtMs: Long,
    val factKind: String,
    val lat: Double? = null,
    val lon: Double? = null,
    val alt: Double? = null,
    val latText: String? = null,
    val lonText: String? = null,
    val altText: String? = null,
    val positionError: Double? = null,
    val positionErrorText: String? = null,
    val pointError: Double? = null,
    val pointValue: String? = null,
)

/** One fact with its identities: what a producer stores and sends. */
data class Record4(
    val stamp: Stamp4,
    /** The record ID (`stampv:4`). */
    val stampId: String,
    /** The fact ID (`factv:2`). */
    val factId: String,
    /** The written address of the Gobbo Voxel (`gv1`). */
    val address: String,
)

/**
 * How the columns of a table are read. Columns are named by their exact
 * header text. A null [metrics] means every column that is not a role.
 */
data class TableRoles(
    val lat: String,
    val lon: String,
    val time: String,
    val assignment: String,
    val source: String,
    val createdAtMs: Long,
    val factKind: String,
    val height: String? = null,
    val error: String? = null,
    val metrics: List<String>? = null,
)

/** A row that made no record: its number (from 0) and why. */
data class RefusedRow(val row: Int, val reason: String)

/** What a table gives: its records in order, and every row it refused. */
data class TableResult(val records: List<Record4>, val refused: List<RefusedRow>)

/**
 * The size line: identity epoch 4, `stampv:4`, `factv:2` and `stampvec:2`.
 * Normative text: spec/STAMP_LINE_4.md. Conformance vectors:
 * conformance/stamp-line-4-vectors.json.
 *
 * Nothing here changes an earlier line. Every function gives the one answer
 * the standard defines or throws [GobboException]; none substitutes a default.
 */
object Line4 {
    const val STAMP_LINE_4 = "stampv:4"
    const val FACT_LINE_2 = "factv:2"
    const val VECTOR_LINE_2 = "stampvec:2"
    /** Index of the time level in the vector (`stampvec:2`). */
    const val VECTOR_TIME_LEVEL_INDEX = 27
    const val RELATION_SAME = "same"
    const val RELATION_A_HOLDS_B = "a_holds_b"
    const val RELATION_B_HOLDS_A = "b_holds_a"
    const val RELATION_APART = "apart"

    private val ONE = BigInteger.ONE
    private val TWO = BigInteger.TWO
    private val FX = BigInteger.TEN.pow(30)
    private val FS_PER_SECOND = BigInteger.TEN.pow(15)
    private val FS_PER_MS = BigInteger.TEN.pow(12)
    private fun bi(v: Long) = BigInteger.valueOf(v)
    private fun refuse(msg: String): Nothing = throw GobboException("gobbo line 4: $msg")

    // ---- Decimal text (section 3) ----

    private val DECIMAL = Regex("([+-]?)(?:([0-9]+)\\.?([0-9]*)|\\.([0-9]+))(?:[eE]([+-]?[0-9]+))?")

    /** A number written as decimal text, at the 10^30 scale (3.1). */
    @JvmStatic
    fun decimalFx(text: String): BigInteger {
        val t = text.trim(' ')
        val m = (if (t.length in 1..64) DECIMAL.matchEntire(t) else null)
            ?: refuse("not a decimal number as this line reads it")
        val bare = m.groups[4]?.value
        val whole = if (bare != null) "" else m.groupValues[2]
        val frac = bare ?: m.groupValues[3]
        val exp = m.groups[5]?.value?.let { BigInteger(it) } ?: BigInteger.ZERO
        if (exp < bi(-99) || exp > bi(99)) refuse("the exponent of a decimal text must be from -99 to 99")
        val unscaled = BigInteger((whole + frac).ifEmpty { "0" })
        val shift = exp.toInt() - frac.length + 30
        val magnitude =
            if (shift >= 0) unscaled * BigInteger.TEN.pow(shift) else GobboDatum.roundDiv(unscaled, BigInteger.TEN.pow(-shift))
        return if (m.groupValues[1] == "-") magnitude.negate() else magnitude
    }

    /** The float64 nearest to `fx / 10^30`, ties to even, by whole numbers (3.2). */
    @JvmStatic
    fun float64FromFx(fx: BigInteger): Double {
        if (fx.signum() == 0) return 0.0
        val n = fx.abs()
        val top = ONE.shiftLeft(53)
        val low = ONE.shiftLeft(52)
        var e = n.bitLength() - FX.bitLength() - 53
        var m: BigInteger
        var rem: BigInteger
        var den: BigInteger
        while (true) {
            val num = if (e >= 0) n else n.shiftLeft(-e)
            den = if (e >= 0) FX.shiftLeft(e) else FX
            val qr = num.divideAndRemainder(den)
            m = qr[0]
            rem = qr[1]
            if (m >= top) e += 1 else if (m < low) e -= 1 else break
        }
        val twice = rem.shiftLeft(1)
        if (twice > den || (twice == den && m.testBit(0))) m += ONE
        if (m == top) {
            m = low
            e += 1
        }
        val bits = (if (fx.signum() < 0) 1L shl 63 else 0L) or ((e + 52 + 1023).toLong() shl 52) or (m - low).toLong()
        return Double.fromBits(bits)
    }

    /** The float64 of a decimal text (3.2). */
    @JvmStatic
    fun decimalFloat64(text: String): Double = float64FromFx(decimalFx(text))

    // ---- Identity epoch 4: the size of the stated error (section 4) ----

    /** Deepest depth whose Gobbo Voxel edge is at least the width of the error (4.2). */
    @JvmStatic
    fun sizeDepth(rPm: BigInteger): Int {
        if (rPm.signum() < 1) refuse("error radius must be at least one picometre")
        val width = rPm.shiftLeft(1)
        var depth = 0
        while (depth < Line3.MAX_DEPTH && width.shiftLeft(depth + 1) <= GobboDatum.ROOT_PM) depth += 1
        return depth
    }

    private fun gridText(latText: String, lonText: String, altText: String?): List<BigInteger> {
        val latFx = decimalFx(latText)
        val lonFx = decimalFx(lonText)
        val altFx = if (altText == null) BigInteger.ZERO else decimalFx(altText)
        if (latFx.abs() > bi(90) * FX) refuse("latitude must be from -90 to 90")
        if (lonFx.abs() > bi(180) * FX) refuse("longitude must be from -180 to 180")
        // Nothing farther than the datum edge from the ellipsoid can be inside the datum.
        if (altFx.abs() > bi(1_000_000_000) * FX) refuse("the position is outside the datum")
        val t = GobboDatum.llaToEcefFxTrace(latFx, lonFx, altFx)
        return try {
            GobboDatum.gobboPm(EcefPm(GobboDatum.fxToPm(t.xFx), GobboDatum.fxToPm(t.yFx), GobboDatum.fxToPm(t.zFx)))
        } catch (e: GobboException) {
            refuse("the position is outside the datum")
        }
    }

    private fun depthFor(errorM: Double?): Int =
        if (errorM == null) Line3.MAX_DEPTH else sizeDepth(Line3.errorRadiusPm(errorM))

    /**
     * The Gobbo Voxel of a position given as numbers: the stated position at
     * the size the stated error calls for. A null [alt] means the height is
     * not stated; a null [errorM] means the error is not stated (the position
     * is read as exact, depth 60).
     */
    @JvmStatic
    fun voxelForError(lat: Double, lon: Double, alt: Double?, errorM: Double?): Voxel {
        val g = Line3.gridPm(lat, lon, alt ?: 0.0)
        val depth = depthFor(errorM)
        return Voxel(GobboDatum.pathIntFromGobboPm(g, depth), depth)
    }

    /** The Gobbo Voxel of a position given as letters. Null height or error means "not stated". */
    @JvmStatic
    fun voxelForText(latText: String, lonText: String, altText: String?, errorText: String?): Voxel {
        val g = gridText(latText, lonText, altText)
        val depth = depthFor(errorText?.let { decimalFloat64(it) })
        return Voxel(GobboDatum.pathIntFromGobboPm(g, depth), depth)
    }

    // ---- Time: nested UTC cells (section 5) ----

    private val TIME = Regex(
        "([0-9]{4})(?:-([0-9]{2})(?:-([0-9]{2})(?:[T ]([0-9]{2})(?::([0-9]{2})(?::([0-9]{2})(?:\\.([0-9]{1,15}))?)?)?(Z)?)?)?)?",
    )
    private val UNIX_UNITS = mapOf("s" to 0, "ms" to 3, "us" to 6, "ns" to 9, "fs" to 15)

    private fun daysFromCivil(year: Long, m: Long, d: Long): Long {
        val y = if (m <= 2) year - 1 else year
        val era = Math.floorDiv(y, 400L)
        val yoe = y - era * 400
        val doy = (153 * (m + (if (m > 2) -3 else 9)) + 2) / 5 + d - 1
        val doe = yoe * 365 + yoe / 4 - yoe / 100 + doy
        return era * 146097 + doe - 719468
    }

    private fun civilFromDays(days: Long): Triple<Long, Long, Long> {
        val z = days + 719468
        val era = Math.floorDiv(z, 146097L)
        val doe = z - era * 146097
        val yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365
        val doy = doe - (365 * yoe + yoe / 4 - yoe / 100)
        val mp = (5 * doy + 2) / 153
        val d = doy - (153 * mp + 2) / 5 + 1
        val m = if (mp < 10) mp + 3 else mp - 9
        return Triple(yoe + era * 400 + (if (m <= 2) 1 else 0), m, d)
    }

    private fun daysInMonth(y: Long, m: Long): Long = when (m) {
        2L -> if (y % 4 == 0L && (y % 100 != 0L || y % 400 == 0L)) 29 else 28
        4L, 6L, 9L, 11L -> 30
        else -> 31
    }

    /** The time cell a text names; anything else is refused (5.1). */
    @JvmStatic
    fun timeCell(text: String): TimeCell {
        val m = TIME.matchEntire(text) ?: refuse("not a time as this line reads it")
        val parts = (1..7).map { m.groups[it]?.value }
        val y = parts[0]!!.toLong()
        val mo = parts[1]?.toLong() ?: 1
        val d = parts[2]?.toLong() ?: 1
        val h = parts[3]?.toLong() ?: 0
        val mi = parts[4]?.toLong() ?: 0
        val s = parts[5]?.toLong() ?: 0
        val frac = parts[6]
        if (mo !in 1..12 || d < 1 || d > daysInMonth(y, mo) || h > 23 || mi > 59 || s > 59) {
            refuse("not a time as this line reads it")
        }
        val level = 1 + parts.subList(1, 6).count { it != null } + (frac?.length ?: 0)
        val dayFs = bi(86400) * FS_PER_SECOND
        val seconds = bi(daysFromCivil(y, mo, d)) * bi(86400) + bi(h * 3600 + mi * 60 + s)
        var start = seconds * FS_PER_SECOND
        if (frac != null) start += BigInteger(frac) * BigInteger.TEN.pow(15 - frac.length)
        val end = when (level) {
            1 -> bi(daysFromCivil(y + 1, 1, 1)) * dayFs
            2 -> bi(if (mo == 12L) daysFromCivil(y + 1, 1, 1) else daysFromCivil(y, mo + 1, 1)) * dayFs
            3 -> start + dayFs
            4 -> start + bi(3600) * FS_PER_SECOND
            5 -> start + bi(60) * FS_PER_SECOND
            else -> start + BigInteger.TEN.pow(15 - (level - 6))
        }
        val canonical = StringBuilder(parts[0]!!)
        listOf("-", "-", "T", ":", ":").forEachIndexed { k, sep -> parts[k + 1]?.let { canonical.append(sep).append(it) } }
        if (frac != null) canonical.append('.').append(frac)
        return TimeCell(canonical.toString(), level, start, end)
    }

    /** The time cell of a Unix count in a stated unit: s, ms, us, ns or fs (5.3). */
    @JvmStatic
    fun timeCellFromUnix(count: BigInteger, unit: String): TimeCell {
        val n = UNIX_UNITS[unit] ?: refuse("the unit of a Unix count must be s, ms, us, ns or fs")
        val scale = BigInteger.TEN.pow(n)
        val seconds = GobboDatum.floorDiv(count, scale)
        val frac = count - seconds * scale
        val days = GobboDatum.floorDiv(seconds, bi(86400))
        val sod = (seconds - days * bi(86400)).toLong()
        if (days < bi(-800000) || days > bi(3000000)) refuse("the year of a time must be from 0000 to 9999")
        val (y, mo, d) = civilFromDays(days.toLong())
        if (y < 0 || y > 9999) refuse("the year of a time must be from 0000 to 9999")
        var text = "%04d-%02d-%02dT%02d:%02d:%02d".format(y, mo, d, sod / 3600, sod % 3600 / 60, sod % 60)
        if (n > 0) text += "." + frac.toString().padStart(n, '0')
        return timeCell(text)
    }

    /** Whether time cell A contains time cell B (5.4). */
    @JvmStatic
    fun timeContains(a: String, b: String): Boolean {
        val ca = timeCell(a)
        val cb = timeCell(b)
        return ca.startFs <= cb.startFs && cb.endFs <= ca.endFs
    }

    // ---- stampv:4 and factv:2 (sections 6 and 7) ----

    /** Text exactly as written (6.2): well-formed, no control character, nothing changed. */
    private fun text(name: String, value: String?): String {
        if (value == null) return ""
        var k = 0
        while (k < value.length) {
            val c = value[k]
            if (c.code <= 0x1F || c.code == 0x7F) refuse("$name holds a control character")
            if (c.isHighSurrogate()) {
                if (k + 1 >= value.length || !value[k + 1].isLowSurrogate()) refuse("$name is not well-formed text")
                k += 1
            } else if (c.isLowSurrogate()) {
                refuse("$name is not well-formed text")
            }
            k += 1
        }
        return value
    }

    private fun checkFactKind(factKind: String) {
        if (factKind !in Line3.FACT_KINDS) refuse("factKind must be one of " + Line3.FACT_KINDS.joinToString(", "))
    }

    private fun sharedLines(s: Stamp4): List<String> {
        Line3.checkAddress(s.pathInt, s.depth)
        return listOf(
            Gobbo.line("pathInt", s.pathInt.toString()),
            Gobbo.line("depth", s.depth.toString()),
            Gobbo.line("temporal", timeCell(s.temporal).text),
            Gobbo.line("assignment", text("assignment", s.assignment)),
            Gobbo.line("metric", text("metric", s.metric)),
            Gobbo.line("point", text("point", s.point)),
        )
    }

    /** The `stampv:4` canonical string (6.1). */
    @JvmStatic
    fun canonicalString(s: Stamp4): String {
        checkFactKind(s.factKind)
        val positionError = if (s.positionError == null) Line3.NOT_STATED else {
            Line3.errorRadiusPm(s.positionError)
            Gobbo.jsNumberString(s.positionError)
        }
        val pe = s.pointError
        if (pe != null && (pe.isNaN() || pe.isInfinite() || pe < 0.0)) refuse("pointError must be finite and 0 or greater")
        val lines = mutableListOf(STAMP_LINE_4, Gobbo.line("datumId", Gobbo.DATUM_ID), Gobbo.line("epoch", "4"))
        lines += sharedLines(s)
        lines += Gobbo.line("pointValue", text("pointValue", s.pointValue))
        lines += Gobbo.line("lat", Line3.number("lat", s.lat))
        lines += Gobbo.line("lon", Line3.number("lon", s.lon))
        lines += Gobbo.line("alt", Line3.number("alt", s.alt))
        lines += Gobbo.line("latText", text("latText", s.latText))
        lines += Gobbo.line("lonText", text("lonText", s.lonText))
        lines += Gobbo.line("altText", text("altText", s.altText))
        lines += Gobbo.line("positionError", positionError)
        lines += Gobbo.line("pointError", Line3.number("pointError", s.pointError))
        lines += Gobbo.line("factKind", s.factKind)
        lines += Gobbo.line("source", text("source", s.source))
        lines += Gobbo.line("createdAt", Line3.checkTime("createdAt", s.createdAtMs))
        return lines.joinToString("\n")
    }

    /** The record ID: SHA-256 of the `stampv:4` canonical string (6.4). */
    @JvmStatic
    fun stampId(s: Stamp4): String = Gobbo.computeStampId(canonicalString(s))

    /** The `factv:2` canonical string (section 7). Reads only the address, the time and the Assignment, Metric and Point. */
    @JvmStatic
    fun factCanonicalString(s: Stamp4): String =
        (listOf(FACT_LINE_2, Gobbo.line("datumId", Gobbo.DATUM_ID)) + sharedLines(s)).joinToString("\n")

    /** The fact ID: the same for every record of the same fact. */
    @JvmStatic
    fun factId(s: Stamp4): String = Gobbo.computeStampId(factCanonicalString(s))

    /**
     * The STAMP vector of a record of this line (`stampvec:2`, section 10):
     * the `stampvec:1` vector with the time read from the time cell (indices
     * 7, 8 and 27) and the letters hashed exactly as written.
     */
    @JvmStatic
    fun stampVector(s: Stamp4): DoubleArray {
        canonicalString(s)
        val cell = timeCell(s.temporal)
        val v = StampVector.build(
            StampVectorInput(
                pathInt = s.pathInt.toString(),
                depth = s.depth,
                temporal = "0",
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
            true,
        )
        val startMs = GobboDatum.floorDiv(cell.startFs, FS_PER_MS)
        v[7] = startMs.toLong().toDouble()
        v[8] = (cell.startFs - startMs * FS_PER_MS).toLong().toDouble()
        v[VECTOR_TIME_LEVEL_INDEX] = cell.level.toDouble()
        return v
    }

    // ---- Comparing two Gobbo Voxels (section 11) ----

    private fun centreUnits(pathInt: BigInteger, depth: Int): List<BigInteger> {
        val index = arrayOf(BigInteger.ZERO, BigInteger.ZERO, BigInteger.ZERO)
        for (level in 0 until depth) {
            val at = 3 * (depth - 1 - level)
            for (axis in 0..2) {
                index[axis] = index[axis].shiftLeft(1) + (if (pathInt.testBit(at + 2 - axis)) ONE else BigInteger.ZERO)
            }
        }
        return index.map { (it * TWO + ONE).shiftLeft(Line3.MAX_DEPTH - depth) }
    }

    /**
     * Compare two Gobbo Voxels by whole numbers (section 11). Two records in
     * the same Gobbo Voxel are at the same location. Otherwise the distance is
     * centre to centre, and each edge says how far a fact may sit from its
     * centre. Nothing else is worked out here.
     */
    @JvmStatic
    fun compareVoxels(pathA: BigInteger, depthA: Long, pathB: BigInteger, depthB: Long): VoxelComparison {
        val aHoldsB = Line3.voxelContains(pathA, depthA, pathB, depthB)
        val bHoldsA = Line3.voxelContains(pathB, depthB, pathA, depthA)
        val relation = when {
            aHoldsB && bHoldsA -> RELATION_SAME
            aHoldsB -> RELATION_A_HOLDS_B
            bHoldsA -> RELATION_B_HOLDS_A
            else -> RELATION_APART
        }
        val a = centreUnits(pathA, depthA.toInt())
        val b = centreUnits(pathB, depthB.toInt())
        var squared = BigInteger.ZERO
        for (axis in 0..2) squared += (b[axis] - a[axis]).pow(2)
        val root = GobboDatum.ROOT_PM
        return VoxelComparison(
            relation,
            (squared * root * root).shiftRight(122).sqrt(),
            root.shiftRight(depthA.toInt()),
            root.shiftRight(depthB.toInt()),
        )
    }

    // ---- Making a record (section 9) ----

    /** A record of the size line from what a producer states (section 9). */
    @JvmStatic
    fun makeRecord(i: RecordInput4): Record4 {
        val numbers = i.lat != null || i.lon != null || i.alt != null
        val letters = i.latText != null || i.lonText != null || i.altText != null
        if (numbers == letters) refuse("the position is given as numbers or as letters, one of the two")
        if (i.positionError != null && i.positionErrorText != null) {
            refuse("the position error is given as a number or as letters, not both")
        }
        val error = if (i.positionErrorText != null) decimalFloat64(i.positionErrorText) else i.positionError
        if (error != null) Line3.errorRadiusPm(error)
        val g: List<BigInteger>
        val lat: Double
        val lon: Double
        val alt: Double?
        if (letters) {
            if (i.latText == null || i.lonText == null) refuse("latitude and longitude are both needed")
            g = gridText(i.latText, i.lonText, i.altText)
            lat = decimalFloat64(i.latText)
            lon = decimalFloat64(i.lonText)
            alt = i.altText?.let { decimalFloat64(it) }
        } else {
            if (i.lat == null || i.lon == null) refuse("latitude and longitude are both needed")
            g = Line3.gridPm(i.lat, i.lon, i.alt ?: 0.0)
            lat = i.lat
            lon = i.lon
            alt = i.alt
        }
        val depth = depthFor(error)
        val pathInt = GobboDatum.pathIntFromGobboPm(g, depth)
        val stamp = Stamp4(
            pathInt = pathInt, depth = depth.toLong(), temporal = timeCell(i.time).text, assignment = i.assignment,
            metric = i.metric, point = i.point, source = i.source, createdAtMs = i.createdAtMs, factKind = i.factKind,
            positionError = error, pointValue = i.pointValue, lat = lat, lon = lon, alt = alt,
            latText = i.latText, lonText = i.lonText, altText = i.altText, pointError = i.pointError,
        )
        return Record4(stamp, stampId(stamp), factId(stamp), Line3.formatAddress(pathInt, depth.toLong()))
    }

    // ---- A table (section 12) ----

    /** One record for every value cell of a table of letters (section 12). */
    @JvmStatic
    fun recordsFromTable(header: List<String>, rows: List<List<String>>, roles: TableRoles): TableResult {
        for (n in header) text("a header cell", n)
        if (header.toSet().size != header.size) refuse("two columns have the same header")
        val roleNames = listOfNotNull(roles.lat, roles.lon, roles.time, roles.assignment, roles.height, roles.error)
        if (roleNames.toSet().size != roleNames.size) refuse("one column is named for two roles")
        for (name in roleNames + (roles.metrics ?: emptyList())) {
            if (name !in header) refuse("the table has no column with the header \"$name\"")
        }
        val valueNames = roles.metrics ?: header.filter { it !in roleNames }
        if (valueNames.toSet().size != valueNames.size || valueNames.any { it in roleNames }) {
            refuse("a value column is named twice or is also a role")
        }
        text("source", roles.source)
        Line3.checkTime("createdAt", roles.createdAtMs)
        checkFactKind(roles.factKind)
        val at = header.withIndex().associate { it.value to it.index }
        val records = ArrayList<Record4>()
        val refused = ArrayList<RefusedRow>()
        rows.forEachIndexed { index, row ->
            try {
                if (row.size != header.size) refuse("the row does not have one text cell for every column")
                for (role in listOf(roles.lat, roles.lon, roles.time, roles.assignment)) {
                    if (row[at.getValue(role)].isEmpty()) refuse("the cell under \"$role\" is empty")
                }
                fun optional(name: String?): String? = name?.let { row[at.getValue(it)] }?.ifEmpty { null }
                fun made(metric: String, point: String) = makeRecord(
                    RecordInput4(
                        time = row[at.getValue(roles.time)], assignment = row[at.getValue(roles.assignment)],
                        metric = metric, point = point, source = roles.source, createdAtMs = roles.createdAtMs,
                        factKind = roles.factKind, latText = row[at.getValue(roles.lat)],
                        lonText = row[at.getValue(roles.lon)], altText = optional(roles.height),
                        positionErrorText = optional(roles.error),
                    ),
                )
                made("", "") // the place, the time and the Assignment of the row are valid, whatever its values
                records += valueNames.filter { row[at.getValue(it)].isNotEmpty() }.map { made(it, row[at.getValue(it)]) }
            } catch (e: GobboException) {
                refused += RefusedRow(index, e.message ?: "")
            }
        }
        return TableResult(records, refused)
    }
}
