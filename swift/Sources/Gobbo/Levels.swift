// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

/// One row of the level table (spec/LEVELS.md section 3).
public struct LevelRow: Equatable {
    /// The level (depth), 0 to 60.
    public var level: Int
    /// Edge of the Gobbo Voxel, whole picometres rounded down.
    public var edgePm: GobboInt
    /// Degrees, minutes, seconds: the smallest unit that must be written
    /// (`degree`, `minute` or `second`).
    public var dmsUnit: String
    /// Degrees, minutes, seconds: decimals of that unit.
    public var dmsDecimals: Int
    /// Degrees and decimal minutes: the smallest unit that must be written
    /// (`degree` or `minute`).
    public var dmUnit: String
    /// Degrees and decimal minutes: decimals of that unit.
    public var dmDecimals: Int
    /// Decimal degrees: decimals of a degree.
    public var ddDecimals: Int
    /// Height: decimals of a metre.
    public var heightDecimals: Int

    public init(
        level: Int, edgePm: GobboInt, dmsUnit: String, dmsDecimals: Int, dmUnit: String, dmDecimals: Int,
        ddDecimals: Int, heightDecimals: Int
    ) {
        self.level = level
        self.edgePm = edgePm
        self.dmsUnit = dmsUnit
        self.dmsDecimals = dmsDecimals
        self.dmUnit = dmUnit
        self.dmDecimals = dmDecimals
        self.ddDecimals = ddDecimals
        self.heightDecimals = heightDecimals
    }
}

/// The level table (spec/LEVELS.md): the edge of the Gobbo Voxel at every
/// level and the fewest written digits of a latitude, a longitude and a
/// height that reach it. Whole-number arithmetic only.
///
/// The table defines no identity. The level of a record comes from its
/// stated error, never from how many digits were written.
public enum Levels {
    public static let maxLevel = 60
    public static let unitDegree = "degree"
    public static let unitMinute = "minute"
    public static let unitSecond = "second"

    /// One degree of arc along the equator of WGS 84, to the nearest picometre.
    public static let degreePm = GobboInt(UInt64(111_319_490_793_273_573))
    private static let metrePm = GobboInt(UInt64(1_000_000_000_000))
    private static let ten = GobboInt(10)

    /// Smallest n >= 0 with `width <= unitEdges * 10^n`.
    private static func decimals(_ width: GobboInt, _ unitEdges: GobboInt) -> Int {
        var n = 0
        var reach = unitEdges
        while width > reach {
            reach = reach * ten
            n += 1
        }
        return n
    }

    /// The row of one level, 0 to 60; any other level is refused.
    public static func row(_ level: Int) throws -> LevelRow {
        guard level >= 0, level <= maxLevel else {
            throw GobboError("gobbo levels: level must be a whole number from 0 to 60")
        }
        let root = Fx.rootPm
        let width = degreePm << level
        let perMinute = root * GobboInt(60)
        var dmsUnit = unitDegree
        var dmsDecimals = 0
        var dmUnit = unitDegree
        var dmDecimals = 0
        if width > root {
            dmUnit = unitMinute
            dmDecimals = decimals(width, perMinute)
            if width <= perMinute {
                dmsUnit = unitMinute
            } else {
                dmsUnit = unitSecond
                dmsDecimals = decimals(width, root * GobboInt(3600))
            }
        }
        return LevelRow(
            level: level, edgePm: root >> level, dmsUnit: dmsUnit, dmsDecimals: dmsDecimals, dmUnit: dmUnit,
            dmDecimals: dmDecimals, ddDecimals: decimals(width, root),
            heightDecimals: decimals(metrePm << level, root))
    }

    /// All 61 rows, level 0 first.
    public static func table() -> [LevelRow] {
        (0...maxLevel).compactMap { try? row($0) }
    }
}
