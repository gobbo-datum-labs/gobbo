// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

package com.gobbodatumlabs.gobbo

import java.math.BigInteger

/** One row of the level table (spec/LEVELS.md section 3). */
data class LevelRow(
    /** The level (depth), 0 to 60. */
    val level: Int,
    /** Edge of the Gobbo Voxel, whole picometres rounded down. */
    val edgePm: BigInteger,
    /** Degrees, minutes, seconds: the smallest unit that must be written (`degree`, `minute` or `second`). */
    val dmsUnit: String,
    /** Degrees, minutes, seconds: decimals of that unit. */
    val dmsDecimals: Int,
    /** Degrees and decimal minutes: the smallest unit that must be written (`degree` or `minute`). */
    val dmUnit: String,
    /** Degrees and decimal minutes: decimals of that unit. */
    val dmDecimals: Int,
    /** Decimal degrees: decimals of a degree. */
    val ddDecimals: Int,
    /** Height: decimals of a metre. */
    val heightDecimals: Int,
)

/**
 * The level table (spec/LEVELS.md): the edge of the Gobbo Voxel at every
 * level and the fewest written digits of a latitude, a longitude and a height
 * that reach it. Whole-number arithmetic only.
 *
 * The table defines no identity. The level of a record comes from its stated
 * error, never from how many digits were written.
 */
object Levels {
    const val MAX_LEVEL = 60
    const val UNIT_DEGREE = "degree"
    const val UNIT_MINUTE = "minute"
    const val UNIT_SECOND = "second"

    /** One degree of arc along the equator of WGS 84, to the nearest picometre. */
    @JvmField
    val DEGREE_PM: BigInteger = BigInteger("111319490793273573")
    private val METRE_PM = BigInteger.TEN.pow(12)

    /** Smallest n >= 0 with `width <= unitEdges * 10^n`. */
    private fun decimals(width: BigInteger, unitEdges: BigInteger): Int {
        var n = 0
        var reach = unitEdges
        while (width > reach) {
            reach = reach.multiply(BigInteger.TEN)
            n += 1
        }
        return n
    }

    /** The row of one level, 0 to 60; any other level is refused. */
    @JvmStatic
    fun row(level: Int): LevelRow {
        if (level < 0 || level > MAX_LEVEL) throw GobboException("level must be a whole number from 0 to 60")
        val root = GobboDatum.ROOT_PM
        val width = DEGREE_PM.shiftLeft(level)
        val perMinute = root.multiply(BigInteger.valueOf(60))
        var dmsUnit = UNIT_DEGREE
        var dmsDecimals = 0
        var dmUnit = UNIT_DEGREE
        var dmDecimals = 0
        if (width > root) {
            dmUnit = UNIT_MINUTE
            dmDecimals = decimals(width, perMinute)
            if (width <= perMinute) {
                dmsUnit = UNIT_MINUTE
            } else {
                dmsUnit = UNIT_SECOND
                dmsDecimals = decimals(width, root.multiply(BigInteger.valueOf(3600)))
            }
        }
        return LevelRow(
            level = level,
            edgePm = root.shiftRight(level),
            dmsUnit = dmsUnit,
            dmsDecimals = dmsDecimals,
            dmUnit = dmUnit,
            dmDecimals = dmDecimals,
            ddDecimals = decimals(width, root),
            heightDecimals = decimals(METRE_PM.shiftLeft(level), root),
        )
    }

    /** All 61 rows, level 0 first. */
    @JvmStatic
    fun table(): List<LevelRow> = (0..MAX_LEVEL).map { row(it) }
}
