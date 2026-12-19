// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

/*
 * Gobbo STAMP for Kotlin and the JVM.
 *
 * The parts of the Gobbo STAMP Standard that give every STAMP the same
 * identity and the same words in every language: the stampv:2 canonical
 * string and stamp_id, the STAMP sentence with its E-STAMP future tense,
 * and E-STAMP scoring. Held to the shared pack in ../conformance.
 */
package com.gobbodatumlabs.gobbo

import java.math.BigDecimal
import java.math.BigInteger
import java.math.MathContext
import java.math.RoundingMode
import java.security.MessageDigest
import java.text.Normalizer
import java.time.Instant
import java.time.LocalDateTime
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import kotlin.math.abs
import kotlin.math.sqrt

/** Raised for any input the standard says must be refused. */
class GobboException(message: String) : IllegalArgumentException(message)

/** The 14-field tuple hashed into a stamp_id (the datum id is fixed). */
data class CanonicalStampInput(
    val pathOct: String? = null,
    val pathInt: String,
    val depth: Long,
    /** Integer milliseconds since the Unix epoch, UTC. */
    val temporalMs: Long,
    val assignment: String,
    val metric: String,
    val point: String,
    val pointValue: String? = null,
    val lat: Double? = null,
    val lon: Double? = null,
    val alt: Double? = null,
    val source: String,
    /** Integer milliseconds since the Unix epoch, UTC. */
    val createdAtMs: Long,
)

enum class Tense { PRESENT, FUTURE }

/** What the STAMP sentence is built from. Null parts are left out. */
data class SentenceInput(
    val pathOct: String? = null,
    val pathInt: String? = null,
    val depth: Long,
    /** ISO-8601 time or a lossless epoch integer string. */
    val time: String,
    val assignment: String,
    val metric: String,
    val point: String,
    val pointUnit: String? = null,
    /** One-sigma uncertainty of the Point, in the same unit. */
    val pointError: Double? = null,
    val source: String? = null,
    val tense: Tense = Tense.PRESENT,
    /** E-STAMP only: when the forecast was made. */
    val issuedAt: String? = null,
)

/** The fields of a STAMP that scoring reads. */
data class ScorableStamp(
    val stampId: String,
    val pathInt: String,
    val depth: Int,
    val temporalMs: Long,
    val assignment: String,
    val metric: String,
    val point: String,
    val pointUnit: String? = null,
    val pointError: Double? = null,
    val source: String,
    val createdAtMs: Long,
    val issuedAtMs: Long? = null,
    val factKind: String,
)

/** How an E-STAMP compared with the STAMP it predicted. */
data class EStampScore(
    val estampId: String,
    val stampId: String,
    /** observed minus forecast */
    val error: Double,
    val absError: Double,
    val leadTimeS: Double,
    val combinedSigma: Double?,
    val z: Double?,
    val withinError: Boolean?,
    val commonPathInt: String,
    val commonDepth: Int,
    val sentence: String,
)

object Gobbo {
    const val DATUM_ID = "gobbo:v1"
    const val CANONICAL_V2_VERSION_LINE = "stampv:2"
    const val FACT_KIND_ESTIMATE = "estimate"
    private const val MAX_SAFE_INTEGER = 9007199254740991L

    internal fun normalizeField(field: String, value: String): String {
        val nfc = Normalizer.normalize(value, Normalizer.Form.NFC)
        for (ch in nfc) {
            val code = ch.code
            if (code <= 0x1F || code == 0x7F) {
                throw GobboException(
                    "stampv:2 field \"$field\" contains forbidden control character U+%04X".format(code)
                )
            }
        }
        return nfc
    }

    /** Format a double exactly as ECMAScript Number::toString(10). */
    fun jsNumberString(d: Double): String {
        if (d.isNaN() || d.isInfinite()) {
            throw GobboException("stampv:2 rejects non-finite numeric field value: $d")
        }
        if (d == 0.0) return "0"
        val negative = d < 0
        val a = abs(d)
        // Shortest decimal that round-trips to the same double.
        val exact = BigDecimal(a)
        var shortest: BigDecimal = exact
        for (k in 1..17) {
            val cand = exact.round(MathContext(k, RoundingMode.HALF_EVEN))
            if (cand.toDouble() == a) {
                shortest = cand
                break
            }
        }
        val dec = shortest.stripTrailingZeros()
        val digits = dec.unscaledValue().toString()
        val k = digits.length
        val n = k - dec.scale()
        val out = when {
            n in k..21 -> digits + "0".repeat(n - k)
            n in 1..21 -> digits.substring(0, n) + "." + digits.substring(n)
            n in -5..0 -> "0." + "0".repeat(-n) + digits
            else -> {
                val e = n - 1
                val mantissa = if (k > 1) "${digits[0]}.${digits.substring(1)}" else digits
                mantissa + "e" + (if (e >= 0) "+" else "-") + abs(e)
            }
        }
        return if (negative) "-$out" else out
    }

    /**
     * Floor a lossless epoch string (seconds through femtoseconds, scale by
     * digit count) to integer Unix milliseconds. Null when not an integer string.
     */
    fun temporalMsFromTemporal(temporal: String): Long? {
        val intPart = temporal.trim().substringBefore('.')
        if (intPart.isEmpty() || !intPart.all { it in '0'..'9' }) return null
        val big = BigInteger(intPart)
        val ms = when {
            intPart.length >= 22 -> big.divide(BigInteger.valueOf(1_000_000_000_000L))
            intPart.length >= 17 -> big.divide(BigInteger.valueOf(1_000_000L))
            intPart.length >= 15 -> big.divide(BigInteger.valueOf(1_000L))
            intPart.length >= 12 -> big
            else -> big.multiply(BigInteger.valueOf(1000L))
        }
        return if (ms.bitLength() < 64) ms.toLong() else null
    }

    internal fun line(key: String, value: String): String =
        "$key:${value.toByteArray(Charsets.UTF_8).size}:$value"

    private fun integerField(field: String, v: Long): String {
        if (v > MAX_SAFE_INTEGER || v < -MAX_SAFE_INTEGER) {
            throw GobboException("stampv:2 field \"$field\" exceeds the IEEE-754 safe-integer range: $v")
        }
        return v.toString()
    }

    /** Build the frozen stampv:2 canonical string. */
    fun toCanonicalStringV2(s: CanonicalStampInput): String {
        if (s.depth < 0) throw GobboException("stampv:2 field \"depth\" must be >= 0, got: ${s.depth}")
        return listOf(
            CANONICAL_V2_VERSION_LINE,
            line("datumId", DATUM_ID),
            line("pathOct", normalizeField("pathOct", s.pathOct ?: "")),
            line("pathInt", normalizeField("pathInt", s.pathInt)),
            line("depth", integerField("depth", s.depth)),
            line("temporal", integerField("temporalMs", s.temporalMs)),
            line("assignment", normalizeField("assignment", s.assignment)),
            line("metric", normalizeField("metric", s.metric)),
            line("point", normalizeField("point", s.point)),
            line("pointValue", normalizeField("pointValue", s.pointValue ?: "")),
            line("lat", s.lat?.let { jsNumberString(it) } ?: ""),
            line("lon", s.lon?.let { jsNumberString(it) } ?: ""),
            line("alt", s.alt?.let { jsNumberString(it) } ?: ""),
            line("source", normalizeField("source", s.source)),
            line("createdAt", integerField("createdAtMs", s.createdAtMs)),
        ).joinToString("\n")
    }

    /** SHA-256 over the UTF-8 canonical bytes, 64 lowercase hex characters. */
    fun computeStampId(canonical: String): String =
        MessageDigest.getInstance("SHA-256")
            .digest(canonical.toByteArray(Charsets.UTF_8))
            .joinToString("") { "%02x".format(it) }

    /** stamp_id for a canonical input tuple. */
    fun stampIdV2(s: CanonicalStampInput): String = computeStampId(toCanonicalStringV2(s))

    private val ISO_OUT = DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm:ss.SSS'Z'").withZone(ZoneOffset.UTC)
    private val ISO_RE =
        Regex("""^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2})(?::(\d{2})(?:\.(\d+))?)?(Z|[+-]\d{2}:\d{2})?$""")

    private fun isoFromMs(ms: Long): String = ISO_OUT.format(Instant.ofEpochMilli(ms))

    private fun parseIsoMs(raw: String): Long? {
        val m = ISO_RE.matchEntire(raw) ?: return null
        val (head, sec, frac, zone) = m.destructured
        val base = try {
            LocalDateTime.parse(head + ":" + sec.ifEmpty { "00" })
        } catch (_: Exception) {
            return null
        }
        val ms = if (frac.isEmpty()) 0L else (frac + "00").substring(0, 3).toLong()
        val offsetMin = if (zone.isEmpty() || zone == "Z") 0 else {
            val v = zone.substring(1, 3).toInt() * 60 + zone.substring(4, 6).toInt()
            if (zone[0] == '-') -v else v
        }
        return base.toEpochSecond(ZoneOffset.UTC) * 1000 - offsetMin * 60_000L + ms
    }

    /** ISO-8601 UTC with milliseconds for a parseable time; the text itself otherwise. */
    fun formatTimePhrase(temporal: String): String {
        val raw = temporal.trim()
        temporalMsFromTemporal(raw)?.let { return isoFromMs(it) }
        return parseIsoMs(raw)?.let { isoFromMs(it) } ?: raw
    }

    private fun possessive(assignment: String): String {
        val s = assignment.trim()
        return when {
            s.isEmpty() -> "unknown's"
            s.endsWith("s") || s.endsWith("S") -> "$s'"
            else -> "$s's"
        }
    }

    /** Build the STAMP sentence (present tense) or its E-STAMP future tense. */
    fun buildStampSentence(i: SentenceInput): String {
        val voxel = i.pathOct?.takeIf { it.isNotEmpty() } ?: i.pathInt?.takeIf { it.isNotEmpty() } ?: "0"
        val unit = (i.pointUnit ?: "").trim()
        val value = (if (unit.isEmpty()) i.point else "${i.point} $unit").trim().ifEmpty { "—" }
        val metric = i.metric.trim().ifEmpty { "value" }
        val verb = if (i.tense == Tense.FUTURE) "will be" else "of"
        val out = StringBuilder(
            "At $voxel@${i.depth} at ${formatTimePhrase(i.time)}, ${possessive(i.assignment)} $metric $verb $value"
        )
        i.pointError?.let { e ->
            if (e.isNaN() || e.isInfinite() || e < 0) {
                throw GobboException("point error must be a finite number >= 0, got $e")
            }
            out.append(" ±").append(jsNumberString(e))
        }
        i.source?.trim()?.takeIf { it.isNotEmpty() }?.let { out.append(", per ").append(it) }
        if (i.tense == Tense.FUTURE && !i.issuedAt.isNullOrEmpty()) {
            out.append(", issued ").append(formatTimePhrase(i.issuedAt))
        }
        return out.append('.').toString()
    }

    private val NUMBER_RE = Regex("""^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$""")

    private fun parsePoint(p: String): Double? {
        val t = p.trim()
        if (!NUMBER_RE.matches(t)) return null
        return t.toDoubleOrNull()?.takeIf { it.isFinite() }
    }

    private fun ancestor(pathInt: String, depth: Int, toDepth: Int): BigInteger {
        val v = pathInt.toBigIntegerOrNull()?.takeIf { it.signum() >= 0 }
            ?: throw GobboException("pathInt is not a non-negative integer: $pathInt")
        return v.shiftRight(3 * (depth - toDepth))
    }

    /** Score an E-STAMP against the real STAMP for the same place, time, subject and metric. */
    fun scoreEStamp(estamp: ScorableStamp, observed: ScorableStamp, timeToleranceMs: Long = 0): EStampScore {
        if (estamp.factKind != FACT_KIND_ESTIMATE) {
            throw GobboException("first argument must be an E-STAMP (fact kind 'estimate')")
        }
        if (observed.factKind == FACT_KIND_ESTIMATE) {
            throw GobboException("second argument must be an observation, not another E-STAMP")
        }
        if (estamp.assignment != observed.assignment) throw GobboException("assignment differs")
        if (estamp.metric != observed.metric) throw GobboException("metric differs")
        val eu = estamp.pointUnit ?: ""
        val ou = observed.pointUnit ?: ""
        if (eu.isNotEmpty() && ou.isNotEmpty() && eu != ou) throw GobboException("unit differs")
        if (abs(estamp.temporalMs - observed.temporalMs) > timeToleranceMs) {
            throw GobboException("valid times differ by more than the tolerance")
        }
        val commonDepth = minOf(estamp.depth, observed.depth)
        val a = ancestor(estamp.pathInt, estamp.depth, commonDepth)
        if (a != ancestor(observed.pathInt, observed.depth, commonDepth)) {
            throw GobboException("the two STAMPs are in different Gobbo Voxels")
        }
        val forecast = parsePoint(estamp.point)
        val actual = parsePoint(observed.point)
        if (forecast == null || actual == null) throw GobboException("only numeric Points can be scored")
        val error = actual - forecast
        val sigmas = listOfNotNull(estamp.pointError, observed.pointError)
        val combined = if (sigmas.isEmpty()) null else sqrt(sigmas.sumOf { it * it })
        val z = combined?.takeIf { it != 0.0 }?.let { error / it }
        val within = combined?.let { abs(error) <= it }
        val leadS = (estamp.temporalMs - (estamp.issuedAtMs ?: estamp.createdAtMs)) / 1000.0
        val unit = eu.ifEmpty { ou }
        val u = if (unit.isEmpty()) "" else " $unit"
        val verdict = when (within) {
            true -> "within its ±"
            false -> "outside its ±"
            null -> "with no stated ±"
        }
        val sentence = "${estamp.source}'s forecast of ${estamp.assignment}'s ${estamp.metric} was " +
            "${jsNumberString(forecast)}$u; ${observed.source} observed ${jsNumberString(actual)}$u, " +
            "an error of ${jsNumberString(error)}$u, $verdict, ${jsNumberString(leadS)} s ahead."
        return EStampScore(
            estampId = estamp.stampId, stampId = observed.stampId, error = error, absError = abs(error),
            leadTimeS = leadS, combinedSigma = combined, z = z, withinError = within,
            commonPathInt = a.toString(), commonDepth = commonDepth, sentence = sentence,
        )
    }
}
