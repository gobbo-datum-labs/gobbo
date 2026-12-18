// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

import com.gobbodatumlabs.gobbo.CanonicalV1Input
import com.gobbodatumlabs.gobbo.EcefPm
import com.gobbodatumlabs.gobbo.GobboDatum
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.math.BigDecimal
import java.math.BigInteger
import java.math.RoundingMode
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

/** Runs the Datum level of the shared conformance pack in ../conformance. */
class DatumConformanceTest {
    private fun pack(name: String) = JSONObject(File("../conformance/$name").readText())
    private fun JSONArray.objects() = (0 until length()).map { getJSONObject(it) }
    private fun JSONObject.str(k: String): String? = if (has(k) && !isNull(k)) getString(k) else null
    private fun JSONObject.num(k: String): Double? = if (has(k) && !isNull(k)) getDouble(k) else null

    /** Fixed decimals; a value that rounds to zero is written without a minus sign. */
    private fun fixed(v: Double, dp: Int): String {
        val s = BigDecimal(v).setScale(dp, RoundingMode.HALF_UP).toPlainString()
        return if (s.startsWith("-") && s.drop(1).all { it == '0' || it == '.' }) s.drop(1) else s
    }

    private val axes = listOf("x", "y", "z")

    @Test
    fun datumGoldenVectors() {
        val p = pack("gobbo-golden-vectors.json")
        assertEquals("gobbo:v1", p.getString("datumId"))
        assertEquals(2, p.getInt("identityEpoch"))
        val points = p.getJSONArray("points").objects()
        assertTrue(points.size >= 6)
        for (pt in points) {
            val name = pt.getString("name")
            val lat = pt.getDouble("lat")
            val lon = pt.getDouble("lon")
            val alt = pt.getDouble("alt")

            val e = GobboDatum.llaToEcef(lat, lon, alt)
            val g = GobboDatum.ecefToGobbo(e[0], e[1], e[2])
            for ((i, k) in axes.withIndex()) {
                assertEquals(pt.getJSONObject("ecef").getString(k), fixed(e[i], 6), "$name ecef $k")
                assertEquals(pt.getJSONObject("gobbo").getString("g$k"), fixed(g[i], 6), "$name gobbo $k")
            }

            val pm = GobboDatum.llaToEcefPm(lat, lon, alt)
            val want = pt.getJSONObject("ecefPm")
            assertEquals(want.getString("x"), pm.x.toString(), name)
            assertEquals(want.getString("y"), pm.y.toString(), name)
            assertEquals(want.getString("z"), pm.z.toString(), name)

            if (pt.has("fxTrace") && !pt.isNull("fxTrace")) {
                val tr = pt.getJSONObject("fxTrace")
                val la = GobboDatum.float64ToFx(lat)
                val lo = GobboDatum.float64ToFx(lon)
                val al = GobboDatum.float64ToFx(alt)
                assertEquals(tr.getString("latFx"), la.toString())
                assertEquals(tr.getString("lonFx"), lo.toString())
                assertEquals(tr.getString("altFx"), al.toString())
                val t = GobboDatum.llaToEcefFxTrace(la, lo, al)
                val got = mapOf(
                    "phiFx" to t.phiFx, "lambdaFx" to t.lambdaFx, "sinPhiFx" to t.sinPhiFx, "cosPhiFx" to t.cosPhiFx,
                    "sinLambdaFx" to t.sinLambdaFx, "cosLambdaFx" to t.cosLambdaFx, "wFx" to t.wFx, "nFx" to t.nFx,
                    "nReducedFx" to t.nReducedFx, "xFx" to t.xFx, "yFx" to t.yFx, "zFx" to t.zFx,
                )
                for ((k, v) in got) assertEquals(tr.getString(k), v.toString(), "$name $k")
            }

            val exact = EcefPm(BigInteger(want.getString("x")), BigInteger(want.getString("y")), BigInteger(want.getString("z")))
            for (v in pt.getJSONArray("voxels").objects()) {
                val depth = v.getInt("depth")
                val what = "$name d$depth"
                val r = GobboDatum.computeGobbo(lat, lon, alt, depth)
                assertEquals(depth, r.depth)
                assertEquals(v.getString("pathInt"), r.pathInt.toString(), what)
                assertEquals(v.getString("pathOct"), r.pathOct, what)
                assertEquals(r.pathInt, GobboDatum.pathOctToPathInt(v.getString("pathOct")), what)
                assertEquals(r.pathInt, GobboDatum.pathIntFromEcefPm(exact, depth), what)
                val b = GobboDatum.voxelBoundsPm(r.pathInt, depth)
                val c = GobboDatum.voxelCenterEcefPm(r.pathInt, depth)
                val centre = listOf(c.x, c.y, c.z)
                for ((i, k) in axes.withIndex()) {
                    assertEquals(v.getJSONObject("minGPm").getString(k), b.min[i].toString(), what)
                    assertEquals(v.getJSONObject("maxGPm").getString(k), b.max[i].toString(), what)
                    assertEquals(v.getJSONObject("centerEcefPm").getString(k), centre[i].toString(), what)
                }
            }

            for (b in pt.getJSONArray("boundsX").objects()) {
                val depth = b.getInt("depth")
                val r = GobboDatum.computeGobbo(lat, lon, alt, depth)
                val m = GobboDatum.voxelBoundsM(r.pathInt, depth)
                assertEquals(b.getString("minGx"), fixed(m[0], 3), name)
                assertEquals(b.getString("maxGx"), fixed(m[1], 3), name)
            }

            val basis = GobboDatum.ghnBasisFromEcef(e[0], e[1], e[2])
            for ((axis, v) in mapOf("north" to basis.north, "east" to basis.east, "down" to basis.down)) {
                for ((i, k) in axes.withIndex()) {
                    assertEquals(pt.getJSONObject("ghn").getJSONObject(axis).getString(k), fixed(v[i], 12), "$name $axis $k")
                }
            }

            for (c in pt.getJSONArray("sphereInVoxel").objects()) {
                assertEquals(c.getInt("depth"), GobboDatum.computeGobboHigh(lat, lon, alt, c.getDouble("radiusM")).depth, name)
            }
        }

        for (t in p.getJSONArray("twoTd").objects()) {
            val r = GobboDatum.ecefOffsetToTwoTd(t.getDouble("dx"), t.getDouble("dy"), t.getDouble("dz"))
            assertEquals(t.getString("traverseDeg"), fixed(r.traverseDeg, 9))
            assertEquals(t.getString("tiltDeg"), fixed(r.tiltDeg, 9))
            assertEquals(t.getString("distanceM"), fixed(r.distanceM, 6))
        }

        for (c in p.getJSONArray("stampHash").objects()) {
            val input = CanonicalV1Input(
                pathOct = c.str("pathOct"), pathInt = c.getString("pathInt"), depth = c.getLong("depth"),
                temporal = c.getString("temporal"), assignment = c.getString("assignment"),
                metric = c.getString("metric"), point = c.getString("point"), pointValue = c.str("pointValue"),
                lat = c.num("lat"), lon = c.num("lon"), alt = c.num("alt"),
                source = c.getString("source"), createdAtMs = c.getLong("createdAt"),
            )
            assertEquals(c.getString("canonical"), GobboDatum.toCanonicalStringV1(input))
            assertEquals(c.getString("stampId"), GobboDatum.stampIdV1(input))
        }
    }

    @Test
    fun segmentTraverse() {
        val cases = pack("segment-traverse-golden.json").getJSONArray("cases").objects()
        assertTrue(cases.isNotEmpty())
        for (c in cases) {
            fun xyz(k: String) = c.getJSONArray(k).let { doubleArrayOf(it.getDouble(0), it.getDouble(1), it.getDouble(2)) }
            val got = GobboDatum.traverseVoxelsBetweenEcef(xyz("start"), xyz("end"), c.getInt("depth")).map { it.toString() }
            val want = c.getJSONArray("path_ints").let { a -> (0 until a.length()).map { a.getString(it) } }
            assertEquals(want, got, c.getString("id"))
        }
    }
}
