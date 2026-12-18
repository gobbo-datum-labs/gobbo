// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

import com.gobbodatumlabs.gobbo.CanonicalStampInput
import com.gobbodatumlabs.gobbo.Gobbo
import com.gobbodatumlabs.gobbo.GobboException
import com.gobbodatumlabs.gobbo.ScorableStamp
import com.gobbodatumlabs.gobbo.SentenceInput
import com.gobbodatumlabs.gobbo.Tense
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

/** Runs the shared conformance pack in ../conformance. */
class ConformanceTest {
    private fun pack(name: String) = JSONObject(File("../conformance/$name").readText())
    private fun JSONArray.objects() = (0 until length()).map { getJSONObject(it) }
    private fun JSONObject.str(k: String): String? = if (has(k) && !isNull(k)) getString(k) else null
    private fun JSONObject.num(k: String): Double? = if (has(k) && !isNull(k)) getDouble(k) else null

    private fun canonical(o: JSONObject) = CanonicalStampInput(
        pathOct = o.str("pathOct"), pathInt = o.getString("pathInt"), depth = o.getLong("depth"),
        temporalMs = o.getLong("temporalMs"), assignment = o.getString("assignment"),
        metric = o.getString("metric"), point = o.getString("point"), pointValue = o.str("pointValue"),
        lat = o.num("lat"), lon = o.num("lon"), alt = o.num("alt"),
        source = o.getString("source"), createdAtMs = o.getLong("createdAtMs"),
    )

    @Test
    fun stampCanonicalV2() {
        val p = pack("stamp-canonical-v2-vectors.json")
        val cases = p.getJSONArray("cases").objects()
        assertTrue(cases.isNotEmpty())
        for (c in cases) {
            val input = canonical(c.getJSONObject("input"))
            assertEquals(c.getString("canonical"), Gobbo.toCanonicalStringV2(input), c.getString("name"))
            assertEquals(c.getString("stampId"), Gobbo.stampIdV2(input), c.getString("name"))
        }
        for (c in p.getJSONArray("nfcPairs").objects()) {
            val a = Gobbo.stampIdV2(canonical(c.getJSONObject("inputNfc")))
            assertEquals(a, Gobbo.stampIdV2(canonical(c.getJSONObject("inputNfd"))))
            assertEquals(c.getString("stampId"), a)
        }
        for (c in p.getJSONArray("rejected").objects()) {
            assertFailsWith<GobboException>(c.getString("name")) {
                Gobbo.toCanonicalStringV2(canonical(c.getJSONObject("input")))
            }
        }
        for (c in p.getJSONArray("jsNumberString").objects()) {
            assertEquals(c.getString("expected"), Gobbo.jsNumberString(c.getString("valueRepr").toDouble()))
        }
    }

    private fun sentence(o: JSONObject) = SentenceInput(
        pathOct = o.str("pathOct"), pathInt = o.str("pathInt"), depth = o.getLong("depth"),
        time = o.getString("time"), assignment = o.getString("assignment"), metric = o.getString("metric"),
        point = o.getString("point"), pointUnit = o.str("pointUnit"), pointError = o.num("pointError"),
        source = o.str("source"),
        tense = when (o.str("tense")) {
            null, "present" -> Tense.PRESENT
            "future" -> Tense.FUTURE
            else -> throw GobboException("bad tense")
        },
        issuedAt = o.str("issuedAt"),
    )

    @Test
    fun stampSentence() {
        val p = pack("stamp-sentence-vectors.json")
        val cases = p.getJSONArray("cases").objects()
        assertTrue(cases.isNotEmpty())
        for (c in cases) {
            assertEquals(
                c.getString("sentence"),
                Gobbo.buildStampSentence(sentence(c.getJSONObject("input"))),
                c.getString("name"),
            )
        }
        for (c in p.getJSONArray("rejected").objects()) {
            assertFailsWith<GobboException>(c.getString("name")) {
                Gobbo.buildStampSentence(sentence(c.getJSONObject("input")))
            }
        }
    }

    private fun scorable(o: JSONObject) = ScorableStamp(
        stampId = o.getString("stampId"), pathInt = o.getString("pathInt"), depth = o.getInt("depth"),
        temporalMs = o.getLong("temporalMs"), assignment = o.getString("assignment"),
        metric = o.getString("metric"), point = o.getString("point"), pointUnit = o.str("pointUnit"),
        pointError = o.num("pointError"), source = o.getString("source"),
        createdAtMs = o.getLong("createdAtMs"),
        issuedAtMs = if (o.has("issuedAtMs") && !o.isNull("issuedAtMs")) o.getLong("issuedAtMs") else null,
        factKind = o.getString("factKind"),
    )

    @Test
    fun estampScore() {
        val p = pack("estamp-score-vectors.json")
        val cases = p.getJSONArray("cases").objects()
        assertTrue(cases.isNotEmpty())
        for (c in cases) {
            val name = c.getString("name")
            val r = Gobbo.scoreEStamp(
                scorable(c.getJSONObject("estamp")), scorable(c.getJSONObject("observed")),
                c.optLong("timeToleranceMs", 0),
            )
            val e = c.getJSONObject("expected")
            fun f(x: Double?) = x?.let { Gobbo.jsNumberString(it) }
            assertEquals(e.str("error"), f(r.error), name)
            assertEquals(e.str("absError"), f(r.absError), name)
            assertEquals(e.str("leadTimeS"), f(r.leadTimeS), name)
            assertEquals(e.str("combinedSigma"), f(r.combinedSigma), name)
            assertEquals(e.str("z"), f(r.z), name)
            assertEquals(if (e.isNull("withinError")) null else e.getBoolean("withinError"), r.withinError, name)
            assertEquals(e.getString("commonPathInt"), r.commonPathInt, name)
            assertEquals(e.getInt("commonDepth"), r.commonDepth, name)
            assertEquals(e.getString("sentence"), r.sentence, name)
        }
        for (c in p.getJSONArray("rejected").objects()) {
            assertFailsWith<GobboException>(c.getString("name")) {
                Gobbo.scoreEStamp(
                    scorable(c.getJSONObject("estamp")), scorable(c.getJSONObject("observed")),
                    c.optLong("timeToleranceMs", 0),
                )
            }
        }
    }
}
