// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

import com.gobbodatumlabs.gobbo.Directions
import com.gobbodatumlabs.gobbo.GobboException
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.math.BigInteger
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

/** Directions by whole numbers (spec/DIRECTIONS.md) against ../conformance/direction-vectors.json. */
class DirectionsTest {
    private val pack = JSONObject(File("../conformance/direction-vectors.json").readText())

    private fun JSONObject.big(k: String) = BigInteger(getString(k))
    private fun JSONObject.three(k: String): List<BigInteger> = getJSONArray(k).let { a -> (0..2).map { BigInteger(a.getString(it)) } }
    private fun JSONObject.texts(k: String): List<String> = getJSONArray(k).let { a -> (0 until a.length()).map { a.getString(it) } }
    private fun JSONObject.bits(k: String): Double? =
        if (isNull(k)) null else Double.fromBits(java.lang.Long.parseUnsignedLong(getString(k), 16))
    private fun List<BigInteger>.texts() = map { it.toString() }

    /** Every case of a section: the stated answer, or a refusal with nothing in its place. */
    private fun check(section: String, want: (JSONObject) -> Any, run: (JSONObject) -> Any) {
        val cases: JSONArray = pack.getJSONArray(section)
        assertTrue(cases.length() > 0)
        for (i in 0 until cases.length()) {
            val c = cases.getJSONObject(i)
            if (c.optBoolean("refused")) {
                assertFailsWith<GobboException>(c.toString()) { run(c) }
            } else {
                assertEquals(want(c), run(c), c.toString())
            }
        }
    }

    @Test
    fun units() {
        assertEquals(pack.getString("one"), Directions.ONE.toString())
        assertEquals(pack.getString("degree"), Directions.DEGREE.toString())
        assertEquals(pack.getString("maxPointPm"), Directions.MAX_POINT_PM.toString())
        assertEquals(pack.getString("maxLengthPm"), Directions.MAX_LENGTH_PM.toString())
    }

    @Test
    fun points() {
        check("voxelPoints", { it.texts("point") }) { Directions.pointOfVoxel(it.big("pathInt"), it.getLong("depth")).texts() }
        check("positionPoints", { it.texts("point") }) {
            Directions.pointOfPosition(it.bits("lat")!!, it.bits("lon")!!, it.bits("alt")).texts()
        }
    }

    @Test
    fun k() {
        check("k", { it.getString("k") }) { Directions.ellipsoidK(it.three("point")).toString() }
    }

    @Test
    fun frames() {
        check("frames", { listOf(it.texts("north"), it.texts("east"), it.texts("down")) }) {
            val f = Directions.frame(it.three("point"), it.getString("kind"))
            listOf(f.north.texts(), f.east.texts(), f.down.texts())
        }
    }

    @Test
    fun northEastDown() {
        check("toNed", { it.texts("ned") }) { Directions.toNed(it.three("point"), it.three("delta"), it.getString("kind")).texts() }
        check("fromNed", { it.texts("delta") }) { Directions.fromNed(it.three("point"), it.three("ned"), it.getString("kind")).texts() }
    }

    @Test
    fun angles() {
        check("azimuthTilt", { listOf(it.getString("azimuth"), it.getString("tilt"), it.getString("distance")) }) {
            Directions.azimuthTilt(it.three("delta")).texts()
        }
        check("fromAzimuthTilt", { it.texts("delta") }) {
            Directions.fromAzimuthTilt(it.big("azimuth"), it.big("tilt"), it.big("distance")).texts()
        }
        check("headingPitch", { listOf(it.getString("heading"), it.getString("pitch"), it.getString("distance")) }) {
            Directions.headingPitch(it.three("ned")).texts()
        }
        check("fromHeadingPitch", { it.texts("ned") }) {
            Directions.fromHeadingPitch(it.big("heading"), it.big("pitch"), it.big("distance")).texts()
        }
    }

    @Test
    fun headingAndGobbo() {
        check("headingToGobbo", { listOf(it.getString("azimuth"), it.getString("tilt")) }) {
            Directions.headingToGobbo(it.three("point"), it.big("heading"), it.big("pitch"), it.getString("kind")).texts()
        }
        check("gobboToHeading", { listOf(it.getString("heading"), it.getString("pitch")) }) {
            Directions.gobboToHeading(it.three("point"), it.big("azimuth"), it.big("tilt"), it.getString("kind")).texts()
        }
    }
}
