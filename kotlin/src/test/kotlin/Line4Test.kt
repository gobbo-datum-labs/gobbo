// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

import com.gobbodatumlabs.gobbo.GobboException
import com.gobbodatumlabs.gobbo.Line4
import com.gobbodatumlabs.gobbo.RecordInput4
import com.gobbodatumlabs.gobbo.Stamp4
import com.gobbodatumlabs.gobbo.TableRoles
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.math.BigInteger
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

/** The size line (spec/STAMP_LINE_4.md) against ../conformance/stamp-line-4-vectors.json. */
class Line4Test {
    private fun JSONArray.objects() = (0 until length()).map { getJSONObject(it) }
    private fun JSONArray.strings() = (0 until length()).map { getString(it) }
    private fun JSONObject.str(k: String): String? = if (isNull(k)) null else getString(k)
    private fun JSONObject.f(k: String): Double? =
        if (isNull(k)) null else Double.fromBits(java.lang.Long.parseUnsignedLong(getString(k), 16))
    private fun JSONObject.big(k: String) = BigInteger(getString(k))
    private fun JSONObject.refused() = optBoolean("refused", false)
    private fun bits(x: Double?): String? = x?.let { "%016x".format(it.toRawBits()) }
    private fun vectorSha(v: DoubleArray): String {
        val bytes = java.nio.ByteBuffer.allocate(512 * 8)
        v.forEach { bytes.putDouble(it) }
        return java.security.MessageDigest.getInstance("SHA-256").digest(bytes.array()).joinToString("") { "%02x".format(it) }
    }
    private val pack = JSONObject(File("../conformance/stamp-line-4-vectors.json").readText())

    @Test
    fun decimalAndSize() {
        assertEquals(pack.getString("versionLine"), Line4.STAMP_LINE_4)
        assertEquals(pack.getString("factLine"), Line4.FACT_LINE_2)
        assertEquals(pack.getString("vectorLine"), Line4.VECTOR_LINE_2)
        val cases = pack.getJSONArray("decimal").objects()
        assertTrue(cases.size > 500)
        for (c in cases) {
            if (c.refused()) {
                assertFailsWith<GobboException>(c.toString()) { Line4.decimalFx(c.getString("text")) }
            } else {
                val fx = Line4.decimalFx(c.getString("text"))
                assertEquals(c.getString("fx") to c.getString("float"), fx.toString() to bits(Line4.float64FromFx(fx)), c.toString())
            }
        }
        for (c in pack.getJSONArray("size").objects()) assertEquals(c.getInt("depth"), Line4.sizeDepth(c.big("rPm")), c.toString())
    }

    @Test
    fun voxels() {
        for (c in pack.getJSONArray("voxelNumbers").objects()) {
            val run = { Line4.voxelForError(c.f("lat")!!, c.f("lon")!!, c.f("alt"), c.f("error")) }
            if (c.refused()) {
                assertFailsWith<GobboException>(c.toString()) { run() }
            } else {
                val v = run()
                assertEquals(c.getString("pathInt") to c.getInt("depth"), v.pathInt.toString() to v.depth, c.toString())
            }
        }
        for (c in pack.getJSONArray("voxelText").objects()) {
            val run = { Line4.voxelForText(c.getString("lat"), c.getString("lon"), c.str("alt"), c.str("error")) }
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
            if (c.refused()) {
                assertFailsWith<GobboException>(c.toString()) { Line4.timeCell(c.getString("text")) }
            } else {
                val t = Line4.timeCell(c.getString("text"))
                assertEquals(
                    listOf(c.getString("canonical"), c.getInt("level").toString(), c.getString("startFs"), c.getString("endFs")),
                    listOf(t.text, t.level.toString(), t.startFs.toString(), t.endFs.toString()),
                    c.toString(),
                )
            }
        }
        for (c in pack.getJSONArray("unix").objects()) {
            val run = { Line4.timeCellFromUnix(c.big("count"), c.getString("unit")) }
            if (c.refused()) assertFailsWith<GobboException>(c.toString()) { run() }
            else assertEquals(c.getString("text"), run().text, c.toString())
        }
        for (c in pack.getJSONArray("timeContains").objects()) {
            assertEquals(c.getBoolean("contains"), Line4.timeContains(c.getString("a"), c.getString("b")), c.toString())
        }
    }

    @Test
    fun stamps() {
        for (c in pack.getJSONArray("stamps").objects()) {
            val i = c.getJSONObject("input")
            val cr = i.getString("createdAtMs").toLongOrNull()
            if (cr == null) {
                assertTrue(c.refused())
                continue
            }
            val s = Stamp4(
                pathInt = i.big("pathInt"), depth = i.getLong("depth"), temporal = i.getString("temporal"),
                assignment = i.getString("assignment"), metric = i.getString("metric"), point = i.getString("point"),
                source = i.getString("source"), createdAtMs = cr, factKind = i.getString("factKind"),
                positionError = i.f("positionError"), pointValue = i.str("pointValue"),
                lat = i.f("lat"), lon = i.f("lon"), alt = i.f("alt"),
                latText = i.str("latText"), lonText = i.str("lonText"), altText = i.str("altText"),
                pointError = i.f("pointError"),
            )
            if (c.refused()) {
                assertFailsWith<GobboException>(c.toString()) { Line4.stampId(s) }
                assertFailsWith<GobboException>(c.toString()) { Line4.stampVector(s) }
            } else {
                assertEquals(c.getString("canonical"), Line4.canonicalString(s))
                assertEquals(c.getString("stampId"), Line4.stampId(s))
                assertEquals(c.getString("factCanonical"), Line4.factCanonicalString(s))
                assertEquals(c.getString("factId"), Line4.factId(s))
                assertEquals(c.getString("vectorSha256"), vectorSha(Line4.stampVector(s)), c.toString())
            }
        }
    }

    @Test
    fun records() {
        for (c in pack.getJSONArray("records").objects()) {
            val i = c.getJSONObject("input")
            val run = {
                Line4.makeRecord(
                    RecordInput4(
                        time = i.getString("time"), assignment = i.getString("assignment"), metric = i.getString("metric"),
                        point = i.getString("point"), source = i.getString("source"),
                        createdAtMs = i.getString("createdAtMs").toLong(), factKind = i.getString("factKind"),
                        lat = i.f("lat"), lon = i.f("lon"), alt = i.f("alt"),
                        latText = i.str("latText"), lonText = i.str("lonText"), altText = i.str("altText"),
                        positionError = i.f("positionError"), positionErrorText = i.str("positionErrorText"),
                        pointError = i.f("pointError"), pointValue = i.str("pointValue"),
                    ),
                )
            }
            if (c.refused()) {
                assertFailsWith<GobboException>(c.toString()) { run() }
                continue
            }
            val r = run()
            val s = r.stamp
            val w = c.getJSONObject("record")
            assertEquals(
                listOf(
                    w.getString("pathInt"), w.getInt("depth").toString(), w.getString("temporal"), w.str("lat"), w.str("lon"),
                    w.str("alt"), w.str("positionError"), w.getString("stampId"), w.getString("factId"),
                    w.getString("address"), w.getString("vectorSha256"),
                ),
                listOf(
                    s.pathInt.toString(), s.depth.toString(), s.temporal, bits(s.lat), bits(s.lon), bits(s.alt),
                    bits(s.positionError), r.stampId, r.factId, r.address, vectorSha(Line4.stampVector(s)),
                ),
                c.toString(),
            )
        }
    }

    @Test
    fun compareAndTables() {
        for (c in pack.getJSONArray("compare").objects()) {
            val got = Line4.compareVoxels(c.big("pathA"), c.getLong("depthA"), c.big("pathB"), c.getLong("depthB"))
            assertEquals(
                listOf(c.getString("relation"), c.getString("centrePm"), c.getString("edgeAPm"), c.getString("edgeBPm")),
                listOf(got.relation, got.centrePm.toString(), got.edgeAPm.toString(), got.edgeBPm.toString()),
                c.toString(),
            )
        }
        for (c in pack.getJSONArray("tables").objects()) {
            val rows = (0 until c.getJSONArray("rows").length()).map { c.getJSONArray("rows").getJSONArray(it).strings() }
            val roles = TableRoles(
                lat = c.getString("lat"), lon = c.getString("lon"), time = c.getString("time"),
                assignment = c.getString("assignment"), source = c.getString("source"),
                createdAtMs = c.getString("createdAtMs").toLong(), factKind = c.getString("factKind"),
                height = c.str("height"), error = c.str("error"),
                metrics = if (c.isNull("metrics")) null else c.getJSONArray("metrics").strings(),
            )
            val run = { Line4.recordsFromTable(c.getJSONArray("header").strings(), rows, roles) }
            if (c.refused()) {
                assertFailsWith<GobboException>(c.toString()) { run() }
                continue
            }
            val t = run()
            assertEquals(c.getJSONArray("stampIds").strings(), t.records.map { it.stampId })
            assertEquals(c.getJSONArray("factIds").strings(), t.records.map { it.factId })
            assertEquals(c.getJSONArray("addresses").strings(), t.records.map { it.address })
            val want = c.getJSONArray("refusedRows")
            assertEquals((0 until want.length()).map { want.getInt(it) }, t.refused.map { it.row })
        }
    }

    @Test
    fun lettersAreKeptAsWritten() {
        val base = RecordInput4(
            time = "2026-12-19", assignment = "guam-1", metric = "code", point = "", source = "sheet.csv",
            createdAtMs = 1797638400000, factKind = "label", latText = "13.4443", lonText = "144.7937",
        )
        val points = listOf("007", "7", "07", "7.0", "+7", " 7", "7e0", "caf\u00e9", "cafe\u0301")
        assertEquals(9, points.map { Line4.makeRecord(base.copy(point = it)).factId }.toSet().size)
        assertEquals("007", Line4.makeRecord(base.copy(point = "007")).stamp.point)
        assertFailsWith<GobboException> { Line4.makeRecord(base.copy(point = "\ud800")) }
        assertFailsWith<GobboException> { Line4.makeRecord(base.copy(point = "a\udc00b")) }
        assertEquals("\ud83d\ude00", Line4.makeRecord(base.copy(point = "\ud83d\ude00")).stamp.point)
    }
}
