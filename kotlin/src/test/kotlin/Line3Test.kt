// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

import com.gobbodatumlabs.gobbo.GobboException
import com.gobbodatumlabs.gobbo.Line3
import com.gobbodatumlabs.gobbo.Stamp3
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.math.BigInteger
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

/** The exactitude line (spec/STAMP_LINE_3.md) against ../conformance/stamp-line-3-vectors.json. */
class Line3Test {
    private fun JSONArray.objects() = (0 until length()).map { getJSONObject(it) }
    private fun JSONObject.str(k: String): String? = if (isNull(k)) null else getString(k)
    private fun JSONObject.f(k: String): Double? =
        if (isNull(k)) null else Double.fromBits(java.lang.Long.parseUnsignedLong(getString(k), 16))
    private fun JSONObject.big(k: String) = BigInteger(getString(k))
    private fun JSONObject.refused() = optBoolean("refused", false)
    private val pack = JSONObject(File("../conformance/stamp-line-3-vectors.json").readText())

    @Test
    fun containment() {
        assertEquals(pack.getString("versionLine"), Line3.STAMP_LINE_3)
        assertEquals(pack.getString("factLine"), Line3.FACT_LINE_1)
        val cases = pack.getJSONArray("containment").objects()
        assertTrue(cases.size >= 1000)
        for (c in cases) {
            val run = { Line3.voxelForError(c.f("lat")!!, c.f("lon")!!, c.f("alt")!!, c.f("error")) }
            if (c.refused()) {
                assertFailsWith<GobboException>(c.toString()) { run() }
            } else {
                val v = run()
                assertEquals(c.getString("pathInt") to c.getInt("depth"), v.pathInt.toString() to v.depth, c.toString())
            }
        }
    }

    @Test
    fun time() {
        for (c in pack.getJSONArray("time").objects()) {
            if (c.refused()) assertFailsWith<GobboException>(c.toString()) { Line3.timeMsFromText(c.getString("text")) }
            else assertEquals(c.getString("ms"), Line3.timeMsFromText(c.getString("text")).toString())
        }
    }

    @Test
    fun stamps() {
        for (c in pack.getJSONArray("stamps").objects()) {
            val i = c.getJSONObject("input")
            val tm = i.getString("temporalMs").toLongOrNull()
            val cr = i.getString("createdAtMs").toLongOrNull()
            if (tm == null || cr == null) {
                assertTrue(c.refused())
                continue
            }
            val s = Stamp3(
                pathInt = i.big("pathInt"), depth = i.getLong("depth"), temporalMs = tm,
                assignment = i.getString("assignment"), metric = i.getString("metric"), point = i.getString("point"),
                source = i.getString("source"), createdAtMs = cr, factKind = i.getString("factKind"),
                positionError = i.f("positionError"), pointValue = i.str("pointValue"),
                lat = i.f("lat"), lon = i.f("lon"), alt = i.f("alt"),
                latText = i.str("latText"), lonText = i.str("lonText"), altText = i.str("altText"),
                pointError = i.f("pointError"),
            )
            if (c.refused()) {
                assertFailsWith<GobboException>(c.toString()) { Line3.stampId(s) }
            } else {
                assertEquals(c.getString("canonical"), Line3.canonicalString(s))
                assertEquals(c.getString("stampId"), Line3.stampId(s))
                assertEquals(c.getString("factCanonical"), Line3.factCanonicalString(s))
                assertEquals(c.getString("factId"), Line3.factId(s))
                val bytes = java.nio.ByteBuffer.allocate(512 * 8)
                Line3.stampVector(s).forEach { bytes.putDouble(it) }
                val sha = java.security.MessageDigest.getInstance("SHA-256").digest(bytes.array())
                assertEquals(c.getString("vectorSha256"), sha.joinToString("") { "%02x".format(it) })
            }
        }
    }

    @Test
    fun addressesAndContains() {
        val a = pack.getJSONObject("addresses")
        for (c in a.getJSONArray("valid").objects()) {
            assertEquals(c.getString("text"), Line3.formatAddress(c.big("pathInt"), c.getLong("depth")))
            val v = Line3.parseAddress(c.getString("text"))
            assertEquals(c.getString("pathInt") to c.getInt("depth"), v.pathInt.toString() to v.depth)
        }
        val bad = a.getJSONArray("invalid")
        for (k in 0 until bad.length()) assertFailsWith<GobboException>(bad.getString(k)) { Line3.parseAddress(bad.getString(k)) }
        for (c in pack.getJSONArray("contains").objects()) {
            assertEquals(c.getBoolean("contains"), Line3.voxelContains(c.big("pathA"), c.getLong("depthA"), c.big("pathB"), c.getLong("depthB")))
        }
    }
}
