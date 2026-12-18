// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

import com.gobbodatumlabs.gobbo.GobboException
import com.gobbodatumlabs.gobbo.StampVector
import com.gobbodatumlabs.gobbo.StampVectorInput
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

/** The STAMP vector (spec/STAMP_VECTOR.md) against ../conformance/stamp-vector-vectors.json. */
class StampVectorTest {
    private fun JSONArray.objects() = (0 until length()).map { getJSONObject(it) }
    private fun JSONObject.str(k: String): String? = if (has(k) && !isNull(k)) getString(k) else null
    private fun JSONObject.num(k: String): Double? = if (has(k) && !isNull(k)) getDouble(k) else null

    private fun input(o: JSONObject) = StampVectorInput(
        pathInt = o.getString("pathInt"), depth = o.getLong("depth"), temporal = o.getString("temporal"),
        assignment = o.getString("assignment"), metric = o.getString("metric"), point = o.getString("point"),
        pointValue = o.str("pointValue"), lat = o.num("lat"), lon = o.num("lon"), alt = o.num("alt"),
        source = o.str("source"), createdAtMs = o.getLong("createdAt"), pointUnit = o.str("pointUnit"),
        pointError = o.num("pointError"), positionErrorM = o.num("positionErrorM"),
        factKind = o.getString("factKind"),
    )

    private fun bits(v: DoubleArray) = v.map { it.toRawBits() }
    private fun bits(a: JSONArray) = (0 until a.length()).map { a.getDouble(it).toRawBits() }

    @Test
    fun stampVector() {
        val p = JSONObject(File("../conformance/stamp-vector-vectors.json").readText())
        assertEquals(p.getString("version"), StampVector.VERSION)
        assertEquals(p.getInt("length"), StampVector.LENGTH)
        val cases = p.getJSONArray("cases").objects()
        assertTrue(cases.size >= 40)
        for (c in cases) {
            assertEquals(bits(c.getJSONArray("vector")), bits(StampVector.build(input(c.getJSONObject("input")))), c.getString("name"))
        }
        for (c in p.getJSONArray("nfcPairs").objects()) {
            val want = bits(c.getJSONArray("vector"))
            assertEquals(want, bits(StampVector.build(input(c.getJSONObject("inputNfc")))))
            assertEquals(want, bits(StampVector.build(input(c.getJSONObject("inputNfd")))))
        }
        for (c in p.getJSONArray("rejected").objects()) {
            assertFailsWith<GobboException>(c.getString("name")) { StampVector.build(input(c.getJSONObject("input"))) }
        }
    }
}
