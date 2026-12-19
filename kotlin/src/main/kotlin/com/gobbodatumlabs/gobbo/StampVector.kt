// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

package com.gobbodatumlabs.gobbo

import java.math.BigInteger
import java.security.MessageDigest

/** The members of a STAMP record that the vector reads (spec/STAMP.md section 1.1). */
data class StampVectorInput(
    val pathInt: String,
    val depth: Long,
    /** The lossless time, decimal digits. */
    val temporal: String,
    val assignment: String,
    val metric: String,
    val point: String,
    val pointValue: String? = null,
    val lat: Double? = null,
    val lon: Double? = null,
    val alt: Double? = null,
    val source: String? = null,
    val createdAtMs: Long,
    val pointUnit: String? = null,
    val pointError: Double? = null,
    val positionErrorM: Double? = null,
    val factKind: String = "raw_measurement",
)

/** One hashed text block of the STAMP vector. */
data class StampVectorTextBlock(val field: String, val start: Int, val length: Int)

/**
 * The STAMP vector: one fixed vector for one STAMP (`stampvec:1`,
 * spec/STAMP_VECTOR.md). Every number is an exact integer or a value the
 * record already carries; nothing is rounded.
 */
object StampVector {
    const val VERSION = "stampvec:1"
    const val LENGTH = 512

    /** Fact kinds in the order of their places (indices 22 to 26). */
    val FACT_KINDS = listOf("raw_measurement", "derived_measurement", "estimate", "label", "correction")

    val TEXT_BLOCKS = listOf(
        StampVectorTextBlock("assignment", 32, 160),
        StampVectorTextBlock("metric", 192, 160),
        StampVectorTextBlock("point", 352, 64),
        StampVectorTextBlock("pointUnit", 416, 32),
        StampVectorTextBlock("source", 448, 64),
    )

    private const val MAX_SAFE_INTEGER = 9007199254740991L
    private val PM_PER_M = BigInteger.valueOf(1_000_000_000_000L)
    private val NUMBER_RE = Regex("""^[-+]?([0-9]+\.?[0-9]*|\.[0-9]+)([eE][-+]?[0-9]+)?$""")

    private fun allDigits(s: String) = s.isNotEmpty() && s.all { it in '0'..'9' }

    private fun splitTime(temporal: String): Pair<Double, Double> {
        val digits = temporal.trim(' ').substringBefore('.')
        val n = digits.length
        if (n > 30 || !allDigits(digits)) {
            throw GobboException("temporal must be a non-negative integer epoch time, got \"$temporal\"")
        }
        val ms: String
        val rest: Long
        when {
            n >= 22 -> { ms = digits.dropLast(12); rest = digits.takeLast(12).toLong() }
            n >= 17 -> { ms = digits.dropLast(6); rest = digits.takeLast(6).toLong() * 1_000_000L }
            n >= 15 -> { ms = digits.dropLast(3); rest = digits.takeLast(3).toLong() * 1_000_000_000L }
            n >= 12 -> { ms = digits; rest = 0 }
            else -> { ms = digits + "000"; rest = 0 }
        }
        val v = ms.toLongOrNull()
        if (v == null || v > MAX_SAFE_INTEGER) throw GobboException("temporal is out of range: \"$temporal\"")
        return Pair(v.toDouble(), rest.toDouble())
    }

    private fun pointNumber(point: String): Double? {
        val t = point.trim(' ')
        if (!NUMBER_RE.matches(t)) return null
        val v = t.toDouble()
        return if (v.isNaN() || v.isInfinite()) null else v + 0.0
    }

    private fun optional(name: String, value: Double?, nonNegative: Boolean): Double? {
        if (value == null) return null
        if (value.isNaN() || value.isInfinite() || (nonNegative && value < 0)) {
            throw GobboException("$name must be a finite number" + if (nonNegative) " >= 0" else "")
        }
        return value + 0.0
    }

    private fun tokens(data: ByteArray): List<ByteArray> {
        val out = ArrayList<ByteArray>()
        var cur = ArrayList<Byte>()
        for (byte in data) {
            val b = byte.toInt() and 0xFF
            when {
                b in 0x41..0x5A -> cur.add((b + 0x20).toByte())
                b in 0x30..0x39 || b in 0x61..0x7A || b >= 0x80 -> cur.add(byte)
                cur.isNotEmpty() -> { out.add(cur.toByteArray()); cur = ArrayList() }
            }
        }
        if (cur.isNotEmpty()) out.add(cur.toByteArray())
        return out
    }

    private fun hashText(vec: DoubleArray, block: StampVectorTextBlock, text: String?, asWritten: Boolean) {
        if (text.isNullOrEmpty()) return
        // asWritten is the size line (spec/STAMP_LINE_4.md): the letters are
        // hashed exactly as written. Every earlier line normalises them first.
        val data = (if (asWritten) text else Gobbo.normalizeField(block.field, text)).toByteArray(Charsets.UTF_8)
        val prefix = "$VERSION|${block.field}|".toByteArray(Charsets.US_ASCII)
        val features = ArrayList<ByteArray>()
        features.add(byteArrayOf('='.code.toByte()) + data)
        for (t in tokens(data)) features.add(byteArrayOf('~'.code.toByte()) + t)
        for (f in features) {
            val d = MessageDigest.getInstance("SHA-256").digest(prefix + f)
            val first = ((d[0].toLong() and 0xFF) shl 24) or ((d[1].toLong() and 0xFF) shl 16) or
                ((d[2].toLong() and 0xFF) shl 8) or (d[3].toLong() and 0xFF)
            val index = (first % block.length).toInt()
            vec[block.start + index] += if ((d[4].toInt() and 1) == 0) 1.0 else -1.0
        }
    }

    /** The STAMP vector (`stampvec:1`) from the members of a STAMP record. */
    fun build(i: StampVectorInput): DoubleArray = build(i, false)

    internal fun build(i: StampVectorInput, asWritten: Boolean): DoubleArray {
        if (i.depth < 0 || i.depth > 60) throw GobboException("depth must be an integer 0 to 60, got ${i.depth}")
        val depth = i.depth.toInt()
        if (!allDigits(i.pathInt)) throw GobboException("pathInt is not a non-negative integer: \"${i.pathInt}\"")
        val path = BigInteger(i.pathInt)
        if (path >= BigInteger.ONE.shiftLeft(3 * depth)) throw GobboException("pathInt $path is outside depth $depth")
        val (temporalMs, temporalRestFs) = splitTime(i.temporal)
        if (i.createdAtMs < 0 || i.createdAtMs > MAX_SAFE_INTEGER) {
            throw GobboException("createdAt is out of range: ${i.createdAtMs}")
        }
        val kindIndex = FACT_KINDS.indexOf(i.factKind)
        if (kindIndex < 0) throw GobboException("factKind \"${i.factKind}\" is not one of the five kinds")

        val vec = DoubleArray(LENGTH)
        val centre = GobboDatum.voxelCenterEcefPm(path, depth)
        listOf(centre.x, centre.y, centre.z).forEachIndexed { axis, pm ->
            val parts = pm.divideAndRemainder(PM_PER_M) // toward zero
            vec[2 * axis] = parts[0].toLong().toDouble()
            vec[2 * axis + 1] = parts[1].toLong().toDouble()
        }
        vec[6] = depth.toDouble()
        vec[7] = temporalMs
        vec[8] = temporalRestFs
        vec[9] = i.createdAtMs.toDouble()

        pointNumber(i.point)?.let { vec[10] = 1.0; vec[11] = it }
        val pairs = listOf(
            12 to optional("pointError", i.pointError, true),
            14 to optional("positionErrorM", i.positionErrorM, true),
            16 to optional("lat", i.lat, false),
            18 to optional("lon", i.lon, false),
            20 to optional("alt", i.alt, false),
        )
        for ((index, value) in pairs) {
            if (value != null) { vec[index] = 1.0; vec[index + 1] = value }
        }
        vec[22 + kindIndex] = 1.0

        val pointText = if (i.pointValue.isNullOrEmpty()) i.point else i.pointValue
        val texts = listOf(i.assignment, i.metric, pointText, i.pointUnit, i.source)
        TEXT_BLOCKS.forEachIndexed { k, block -> hashText(vec, block, texts[k], asWritten) }
        return vec
    }
}
