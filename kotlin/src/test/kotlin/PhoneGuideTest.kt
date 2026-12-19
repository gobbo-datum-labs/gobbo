// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

import com.gobbodatumlabs.gobbo.Gobbo
import com.gobbodatumlabs.gobbo.GobboException
import com.gobbodatumlabs.gobbo.Line4
import com.gobbodatumlabs.gobbo.Record4
import com.gobbodatumlabs.gobbo.RecordInput4
import java.math.BigInteger
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertNull

/**
 * The record of docs/PHONES.md, made the way its Android example makes it.
 * Android is not needed here: the values stand in for what `Location` and
 * `DeviceOrientation` give, with the 32-bit numbers Android uses.
 */
class PhoneGuideTest {
    /** What the phone states. A null height or accuracy was not stated. */
    data class Reading(
        val latitude: Double = 13.4443,
        val longitude: Double = 144.7937,
        val altitude: Double? = 85.0,
        val accuracy: Float? = 5.0f,
        val timeMs: Long = 1797675617123L,
        val headingDegrees: Float = 271.5f,
        val headingErrorDegrees: Float = 3.0f,
    )

    private fun headingRecord(r: Reading): Record4 =
        Line4.makeRecord(RecordInput4(
            time = Line4.timeCellFromUnix(BigInteger.valueOf(r.timeMs), "ms").text,
            assignment = "phone:demo-1",
            metric = "true_heading_deg",
            point = Gobbo.jsNumberString(r.headingDegrees.toDouble()),
            source = "phone-guide",
            createdAtMs = r.timeMs + 500,
            factKind = "raw_measurement",
            lat = r.latitude,
            lon = r.longitude,
            alt = r.altitude,
            positionError = r.accuracy?.toDouble(),
            pointError = r.headingErrorDegrees.toDouble(),
        ))

    @Test
    fun theRecordOfTheGuide() {
        val record = headingRecord(Reading())
        assertEquals("2026-12-19T10:20:17.123", record.stamp.temporal)
        assertEquals("271.5", record.stamp.point)
        assertEquals("gv1:26:134924688922145116500449:50", record.address)
        assertEquals("44a1cebbc18b0f8a416fdfdd04b65ae9b05286a3473700cd91b666b537c7b0ad", record.stampId)
        assertEquals("d089e1da89f23277c790afe5293d8edbf3e2c40665671f83967260a50bd85bf6", record.factId)
    }

    @Test
    fun heightNotStated() {
        val record = headingRecord(Reading(altitude = null))
        assertEquals("gv1:26:134924688922145116502118:87", record.address)
        assertNull(record.stamp.alt)
    }

    @Test
    fun errorNotStated() {
        val record = headingRecord(Reading(accuracy = null))
        assertEquals("gv1:60:684149451591057564874781497421753188775863075318050044:29", record.address)
        assertNull(record.stamp.positionError)
    }

    @Test
    fun a32BitAccuracyKeepsItsExactValue() {
        val record = headingRecord(Reading(accuracy = 3.9f))
        assertEquals(3.9000000953674316, record.stamp.positionError)
        assertEquals("gv1:26:134924688922145116500449:50", record.address)
    }

    @Test
    fun anErrorThatIsNotAboveZeroIsRefused() {
        for (bad in listOf(0.0f, -1.0f)) {
            assertFailsWith<GobboException>("error $bad") { headingRecord(Reading(accuracy = bad)) }
        }
    }
}
