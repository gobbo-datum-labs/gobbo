// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

import com.gobbodatumlabs.gobbo.GobboException
import com.gobbodatumlabs.gobbo.LevelRow
import com.gobbodatumlabs.gobbo.Levels
import org.json.JSONObject
import java.io.File
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith

/** The level table (spec/LEVELS.md) against ../conformance/level-table-vectors.json. */
class LevelsTest {
    private val pack = JSONObject(File("../conformance/level-table-vectors.json").readText())

    private fun asCase(r: LevelRow) = listOf(
        r.level, r.edgePm.toString(), r.dmsUnit, r.dmsDecimals, r.dmUnit, r.dmDecimals, r.ddDecimals, r.heightDecimals,
    )

    private fun asCase(c: JSONObject) = listOf(
        c.getInt("level"), c.getString("edgePm"), c.getString("dmsUnit"), c.getInt("dmsDecimals"), c.getString("dmUnit"),
        c.getInt("dmDecimals"), c.getInt("ddDecimals"), c.getInt("heightDecimals"),
    )

    @Test
    fun everyRow() {
        assertEquals(pack.getString("degreePm"), Levels.DEGREE_PM.toString())
        val rows = pack.getJSONArray("rows")
        val table = Levels.table()
        assertEquals(61, rows.length())
        assertEquals(61, table.size)
        for (i in 0 until rows.length()) {
            val c = rows.getJSONObject(i)
            assertEquals(asCase(c), asCase(Levels.row(c.getInt("level"))), c.toString())
            assertEquals(asCase(c), asCase(table[i]), c.toString())
        }
    }

    @Test
    fun refused() {
        val levels = pack.getJSONArray("refused")
        for (i in 0 until levels.length()) {
            assertFailsWith<GobboException>(levels.get(i).toString()) { Levels.row(levels.getInt(i)) }
        }
    }
}
