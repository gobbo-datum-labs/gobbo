// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

import Foundation

/// One UTC time cell: the whole year, month, day, hour, minute, second or
/// decimal of a second.
public struct TimeCell: Equatable {
    /// The canonical text, as hashed.
    public var text: String
    /// 1 year, 2 month, 3 day, 4 hour, 5 minute, 6 second, 6 + n for n decimals of a second.
    public var level: Int
    /// First instant of the cell, in femtoseconds from 1970-01-01T00:00:00 UTC.
    public var startFs: GobboInt
    /// First instant after the cell, in the same count.
    public var endFs: GobboInt

    public init(text: String, level: Int, startFs: GobboInt, endFs: GobboInt) {
        self.text = text
        self.level = level
        self.startFs = startFs
        self.endFs = endFs
    }
}

/// Everything a producer states about one fact (spec/STAMP_LINE_4.md 6.1).
/// `temporal` is the time cell as text. A nil `positionError` means "not
/// stated"; a nil `alt` means the height is not stated.
///
/// Not `Equatable` on purpose: Swift calls two texts equal when they only
/// look alike, and this line keeps every letter exactly as written.
public struct Stamp4 {
    public var pathInt: GobboInt
    public var depth: Int64
    public var temporal: String
    public var assignment: String
    public var metric: String
    public var point: String
    public var source: String
    public var createdAtMs: Int64
    public var factKind: String
    public var positionError: Double?
    public var pointValue: String?
    public var lat: Double?
    public var lon: Double?
    public var alt: Double?
    public var latText: String?
    public var lonText: String?
    public var altText: String?
    public var pointError: Double?

    public init(
        pathInt: GobboInt, depth: Int64, temporal: String, assignment: String, metric: String, point: String,
        source: String, createdAtMs: Int64, factKind: String, positionError: Double? = nil,
        pointValue: String? = nil, lat: Double? = nil, lon: Double? = nil, alt: Double? = nil,
        latText: String? = nil, lonText: String? = nil, altText: String? = nil, pointError: Double? = nil
    ) {
        self.pathInt = pathInt
        self.depth = depth
        self.temporal = temporal
        self.assignment = assignment
        self.metric = metric
        self.point = point
        self.source = source
        self.createdAtMs = createdAtMs
        self.factKind = factKind
        self.positionError = positionError
        self.pointValue = pointValue
        self.lat = lat
        self.lon = lon
        self.alt = alt
        self.latText = latText
        self.lonText = lonText
        self.altText = altText
        self.pointError = pointError
    }
}

/// Two Gobbo Voxels side by side: the sure fact first, then the distance.
public struct VoxelComparison: Equatable {
    /// `same`, `a_holds_b`, `b_holds_a` or `apart`.
    public var relation: String
    /// Centre to centre, whole picometres (rounded down).
    public var centrePm: GobboInt
    /// Edge of Gobbo Voxel A, whole picometres (rounded down).
    public var edgeAPm: GobboInt
    /// Edge of Gobbo Voxel B, whole picometres (rounded down).
    public var edgeBPm: GobboInt

    public init(relation: String, centrePm: GobboInt, edgeAPm: GobboInt, edgeBPm: GobboInt) {
        self.relation = relation
        self.centrePm = centrePm
        self.edgeAPm = edgeAPm
        self.edgeBPm = edgeBPm
    }
}

/// What a producer states about one fact. The position is numbers (`lat`,
/// `lon` and, when it is stated, `alt`) or letters (`latText`, `lonText` and,
/// when it is stated, `altText`), never both. The position error is a number
/// or letters, or neither when none was recorded. `point` is text as written;
/// a `Double` is first written with `Gobbo.jsNumberString` and a whole number
/// as its digits.
public struct RecordInput4 {
    public var time: String
    public var assignment: String
    public var metric: String
    public var point: String
    public var source: String
    public var createdAtMs: Int64
    public var factKind: String
    public var lat: Double?
    public var lon: Double?
    public var alt: Double?
    public var latText: String?
    public var lonText: String?
    public var altText: String?
    public var positionError: Double?
    public var positionErrorText: String?
    public var pointError: Double?
    public var pointValue: String?

    public init(
        time: String, assignment: String, metric: String, point: String, source: String, createdAtMs: Int64,
        factKind: String, lat: Double? = nil, lon: Double? = nil, alt: Double? = nil,
        latText: String? = nil, lonText: String? = nil, altText: String? = nil,
        positionError: Double? = nil, positionErrorText: String? = nil, pointError: Double? = nil,
        pointValue: String? = nil
    ) {
        self.time = time
        self.assignment = assignment
        self.metric = metric
        self.point = point
        self.source = source
        self.createdAtMs = createdAtMs
        self.factKind = factKind
        self.lat = lat
        self.lon = lon
        self.alt = alt
        self.latText = latText
        self.lonText = lonText
        self.altText = altText
        self.positionError = positionError
        self.positionErrorText = positionErrorText
        self.pointError = pointError
        self.pointValue = pointValue
    }
}

/// One fact with its identities: what a producer stores and sends.
public struct Record4 {
    public var stamp: Stamp4
    /// The record ID (`stampv:4`).
    public var stampId: String
    /// The fact ID (`factv:2`).
    public var factId: String
    /// The written address of the Gobbo Voxel (`gv1`).
    public var address: String

    public init(stamp: Stamp4, stampId: String, factId: String, address: String) {
        self.stamp = stamp
        self.stampId = stampId
        self.factId = factId
        self.address = address
    }
}

/// How the columns of a table are read. Columns are named by their exact
/// header text. A nil `metrics` means every column that is not a role.
public struct TableRoles {
    public var lat: String
    public var lon: String
    public var time: String
    public var assignment: String
    public var source: String
    public var createdAtMs: Int64
    public var factKind: String
    public var height: String?
    public var error: String?
    public var metrics: [String]?

    public init(
        lat: String, lon: String, time: String, assignment: String, source: String, createdAtMs: Int64,
        factKind: String, height: String? = nil, error: String? = nil, metrics: [String]? = nil
    ) {
        self.lat = lat
        self.lon = lon
        self.time = time
        self.assignment = assignment
        self.source = source
        self.createdAtMs = createdAtMs
        self.factKind = factKind
        self.height = height
        self.error = error
        self.metrics = metrics
    }
}

/// A row that made no record: its number (from 0) and why.
public struct RefusedRow: Equatable {
    public var row: Int
    public var reason: String

    public init(row: Int, reason: String) {
        self.row = row
        self.reason = reason
    }
}

/// What a table gives: its records in order, and every row it refused.
public struct TableResult {
    public var records: [Record4]
    public var refused: [RefusedRow]

    public init(records: [Record4], refused: [RefusedRow]) {
        self.records = records
        self.refused = refused
    }
}

private func big(_ v: Int) -> GobboInt { GobboInt(v) }

private func pow10(_ n: Int) -> GobboInt {
    var out = big(1)
    for _ in 0..<n { out = out * big(10) }
    return out
}

private func isDigit(_ b: UInt8) -> Bool { b >= 48 && b <= 57 }

/// The size line: identity epoch 4, `stampv:4`, `factv:2` and `stampvec:2`.
/// Normative text: spec/STAMP_LINE_4.md. Conformance vectors:
/// conformance/stamp-line-4-vectors.json.
///
/// Nothing here changes an earlier line. Every function gives the one answer
/// the standard defines or throws `GobboError`; none substitutes a default.
/// Text is read by its bytes, never by what looks alike on screen.
public enum Line4 {
    public static let stampLine4 = "stampv:4"
    public static let factLine2 = "factv:2"
    public static let vectorLine2 = "stampvec:2"
    /// Index of the time level in the vector (`stampvec:2`).
    public static let vectorTimeLevelIndex = 27
    public static let relationSame = "same"
    public static let relationAHoldsB = "a_holds_b"
    public static let relationBHoldsA = "b_holds_a"
    public static let relationApart = "apart"

    private static let fsPerSecond = pow10(15)
    private static let fsPerMs = pow10(12)

    private static func refuse(_ msg: String) -> GobboError { GobboError("gobbo line 4: " + msg) }
    private static func magnitude(_ v: GobboInt) -> GobboInt { v.isNegative ? -v : v }

    // ---- Decimal text (section 3) ----

    /// A number written as decimal text, at the 10^30 scale (3.1).
    public static func decimalFx(_ text: String) throws -> GobboInt {
        let bad = refuse("not a decimal number as this line reads it")
        var b = Array(text.utf8)
        while b.first == 32 { b.removeFirst() }
        while b.last == 32 { b.removeLast() }
        guard b.count >= 1, b.count <= 64 else { throw bad }
        var i = 0
        var negative = false
        if b[i] == 43 || b[i] == 45 {
            negative = b[i] == 45
            i += 1
        }
        let wholeStart = i
        while i < b.count, isDigit(b[i]) { i += 1 }
        let whole = Array(b[wholeStart..<i])
        var frac: [UInt8] = []
        if i < b.count, b[i] == 46 {
            i += 1
            let fracStart = i
            while i < b.count, isDigit(b[i]) { i += 1 }
            frac = Array(b[fracStart..<i])
        }
        guard !whole.isEmpty || !frac.isEmpty else { throw bad }
        var exp = 0
        if i < b.count, b[i] == 69 || b[i] == 101 {
            i += 1
            var expNegative = false
            if i < b.count, b[i] == 43 || b[i] == 45 {
                expNegative = b[i] == 45
                i += 1
            }
            let expStart = i
            var size = 0
            while i < b.count, isDigit(b[i]) {
                size = min(1000, size * 10 + Int(b[i] - 48))
                i += 1
            }
            guard i > expStart else { throw bad }
            exp = expNegative ? -size : size
        }
        guard i == b.count else { throw bad }
        guard exp >= -99, exp <= 99 else { throw refuse("the exponent of a decimal text must be from -99 to 99") }
        guard let unscaled = GobboInt(String(decoding: whole + frac, as: UTF8.self)) else { throw bad }
        let shift = exp - frac.count + 30
        let size = shift >= 0 ? unscaled * pow10(shift) : Gobbo.roundDiv(unscaled, pow10(-shift))
        return negative ? -size : size
    }

    /// The float64 nearest to `fx / 10^30`, ties to even, by whole numbers (3.2).
    public static func float64FromFx(_ fx: GobboInt) -> Double {
        if fx.isZero { return 0 }
        let n = magnitude(fx)
        let one = big(1)
        let top = one << 53
        let low = one << 52
        var e = n.bitWidth - Fx.one.bitWidth - 53
        var m = GobboInt.zero
        var rem = GobboInt.zero
        var den = Fx.one
        while true {
            let num = e >= 0 ? n : n << (-e)
            den = e >= 0 ? Fx.one << e : Fx.one
            let qr = num.quotientAndRemainder(dividingBy: den)
            m = qr.quotient
            rem = qr.remainder
            if m >= top { e += 1 } else if m < low { e -= 1 } else { break }
        }
        let twice = rem << 1
        if twice > den || (twice == den && m.bit(0)) { m = m + one }
        if m == top {
            m = low
            e += 1
        }
        let fraction = UInt64((m - low).int64 ?? 0)
        let sign: UInt64 = fx.isNegative ? 1 << 63 : 0
        return Double(bitPattern: sign | (UInt64(e + 52 + 1023) << 52) | fraction)
    }

    /// The float64 of a decimal text (3.2).
    public static func decimalFloat64(_ text: String) throws -> Double { float64FromFx(try decimalFx(text)) }

    // ---- Identity epoch 4: the size of the stated error (section 4) ----

    /// Deepest depth whose Gobbo Voxel edge is at least the width of the error (4.2).
    public static func sizeDepth(_ rPm: GobboInt) throws -> Int {
        guard !rPm.isNegative, !rPm.isZero else { throw refuse("error radius must be at least one picometre") }
        let width = rPm << 1
        var depth = 0
        while depth < Line3.maxDepth, (width << (depth + 1)) <= Fx.rootPm { depth += 1 }
        return depth
    }

    private static func gridText(_ latText: String, _ lonText: String, _ altText: String?) throws -> [GobboInt] {
        let latFx = try decimalFx(latText)
        let lonFx = try decimalFx(lonText)
        var altFx = GobboInt.zero
        if let altText = altText { altFx = try decimalFx(altText) }
        guard magnitude(latFx) <= big(90) * Fx.one else { throw refuse("latitude must be from -90 to 90") }
        guard magnitude(lonFx) <= big(180) * Fx.one else { throw refuse("longitude must be from -180 to 180") }
        // Nothing farther than the datum edge from the ellipsoid can be inside the datum.
        guard magnitude(altFx) <= big(1_000_000_000) * Fx.one else { throw refuse("the position is outside the datum") }
        let t = Gobbo.llaToEcefFxTrace(latFx, lonFx, altFx)
        do {
            return try Gobbo.gobboPm(EcefPm(x: Gobbo.fxToPm(t.xFx), y: Gobbo.fxToPm(t.yFx), z: Gobbo.fxToPm(t.zFx)))
        } catch {
            throw refuse("the position is outside the datum")
        }
    }

    private static func depthFor(_ errorM: Double?) throws -> Int {
        guard let errorM = errorM else { return Line3.maxDepth }
        return try sizeDepth(try Line3.errorRadiusPm(errorM))
    }

    /// The Gobbo Voxel of a position given as numbers: the stated position at
    /// the size the stated error calls for. A nil `alt` means the height is
    /// not stated; a nil `errorM` means the error is not stated (the position
    /// is read as exact, depth 60).
    public static func voxelForError(lat: Double, lon: Double, alt: Double?, errorM: Double?) throws -> Voxel {
        let g = try Line3.gridPm(lat, lon, alt ?? 0)
        let depth = try depthFor(errorM)
        return Voxel(pathInt: Gobbo.pathIntFromGobboPm(g, depth), depth: depth)
    }

    /// The Gobbo Voxel of a position given as letters. A nil height or error means "not stated".
    public static func voxelForText(lat: String, lon: String, alt: String?, error: String?) throws -> Voxel {
        let g = try gridText(lat, lon, alt)
        var errorM: Double?
        if let error = error { errorM = try decimalFloat64(error) }
        let depth = try depthFor(errorM)
        return Voxel(pathInt: Gobbo.pathIntFromGobboPm(g, depth), depth: depth)
    }

    // ---- Time: nested UTC cells (section 5) ----

    private static func floorDiv(_ n: Int64, _ d: Int64) -> Int64 {
        let q = n / d
        return (n % d != 0 && (n < 0) != (d < 0)) ? q - 1 : q
    }

    private static func daysFromCivil(_ year: Int64, _ m: Int64, _ d: Int64) -> Int64 {
        let y = m <= 2 ? year - 1 : year
        let era = floorDiv(y, 400)
        let yoe = y - era * 400
        let doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1
        let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy
        return era * 146097 + doe - 719468
    }

    private static func civilFromDays(_ days: Int64) -> (y: Int64, m: Int64, d: Int64) {
        let z = days + 719468
        let era = floorDiv(z, 146097)
        let doe = z - era * 146097
        let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365
        let doy = doe - (365 * yoe + yoe / 4 - yoe / 100)
        let mp = (5 * doy + 2) / 153
        let d = doy - (153 * mp + 2) / 5 + 1
        let m = mp < 10 ? mp + 3 : mp - 9
        return (yoe + era * 400 + (m <= 2 ? 1 : 0), m, d)
    }

    private static func daysInMonth(_ y: Int64, _ m: Int64) -> Int64 {
        switch m {
        case 2: return (y % 4 == 0 && (y % 100 != 0 || y % 400 == 0)) ? 29 : 28
        case 4, 6, 9, 11: return 30
        default: return 31
        }
    }

    /// The time cell a text names; anything else is refused (5.1).
    public static func timeCell(_ text: String) throws -> TimeCell {
        let bad = refuse("not a time as this line reads it")
        let b = Array(text.utf8)
        var i = 0
        // Exactly `count` digits at the cursor, as written.
        func digits(_ count: Int) -> [UInt8]? {
            guard i + count <= b.count, b[i..<(i + count)].allSatisfy(isDigit) else { return nil }
            defer { i += count }
            return Array(b[i..<(i + count)])
        }
        func at(_ c: UInt8) -> Bool { i < b.count && b[i] == c }
        // The parts after the year, in order: month, day, hour, minute, second.
        var parts: [[UInt8]] = []
        var frac: [UInt8]?
        guard let year = digits(4) else { throw bad }
        if at(45) {
            i += 1
            guard let month = digits(2) else { throw bad }
            parts.append(month)
            if at(45) {
                i += 1
                guard let day = digits(2) else { throw bad }
                parts.append(day)
                if at(84) || at(32) {
                    i += 1
                    guard let hour = digits(2) else { throw bad }
                    parts.append(hour)
                    if at(58) {
                        i += 1
                        guard let minute = digits(2) else { throw bad }
                        parts.append(minute)
                        if at(58) {
                            i += 1
                            guard let second = digits(2) else { throw bad }
                            parts.append(second)
                            if at(46) {
                                i += 1
                                let start = i
                                while i < b.count, i - start < 15, isDigit(b[i]) { i += 1 }
                                guard i > start else { throw bad }
                                frac = Array(b[start..<i])
                            }
                        }
                    }
                    if at(90) { i += 1 }
                }
            }
        }
        guard i == b.count else { throw bad }
        func value(_ d: [UInt8]) -> Int64 { d.reduce(0) { $0 * 10 + Int64($1 - 48) } }
        func part(_ k: Int, _ missing: Int64) -> Int64 { k < parts.count ? value(parts[k]) : missing }
        let y = value(year)
        let mo = part(0, 1)
        let d = part(1, 1)
        let h = part(2, 0)
        let mi = part(3, 0)
        let s = part(4, 0)
        guard mo >= 1, mo <= 12, d >= 1, d <= daysInMonth(y, mo), h <= 23, mi <= 59, s <= 59 else { throw bad }
        let level = 1 + parts.count + (frac?.count ?? 0)
        let dayFs = big(86400) * fsPerSecond
        let seconds = GobboInt(daysFromCivil(y, mo, d)) * big(86400) + GobboInt(h * 3600 + mi * 60 + s)
        var start = seconds * fsPerSecond
        if let frac = frac {
            start = start + GobboInt(value(frac)) * pow10(15 - frac.count)
        }
        let end: GobboInt
        switch level {
        case 1: end = GobboInt(daysFromCivil(y + 1, 1, 1)) * dayFs
        case 2: end = GobboInt(mo == 12 ? daysFromCivil(y + 1, 1, 1) : daysFromCivil(y, mo + 1, 1)) * dayFs
        case 3: end = start + dayFs
        case 4: end = start + big(3600) * fsPerSecond
        case 5: end = start + big(60) * fsPerSecond
        default: end = start + pow10(15 - (level - 6))
        }
        var canonical = year
        let separators: [UInt8] = [45, 45, 84, 58, 58]
        for (k, p) in parts.enumerated() { canonical += [separators[k]] + p }
        if let frac = frac { canonical += [46] + frac }
        return TimeCell(text: String(decoding: canonical, as: UTF8.self), level: level, startFs: start, endFs: end)
    }

    private static func padded(_ v: Int64, _ width: Int) -> String {
        let s = String(v)
        return String(repeating: "0", count: max(0, width - s.utf8.count)) + s
    }

    /// The time cell of a Unix count in a stated unit: s, ms, us, ns or fs (5.3).
    public static func timeCellFromUnix(_ count: GobboInt, unit: String) throws -> TimeCell {
        let units: [(name: String, digits: Int)] = [("s", 0), ("ms", 3), ("us", 6), ("ns", 9), ("fs", 15)]
        let wanted = Array(unit.utf8)
        guard let n = units.first(where: { Array($0.name.utf8) == wanted })?.digits else {
            throw refuse("the unit of a Unix count must be s, ms, us, ns or fs")
        }
        let outside = refuse("the year of a time must be from 0000 to 9999")
        let scale = pow10(n)
        let seconds = Gobbo.floorDiv(count, scale)
        let frac = count - seconds * scale
        let days = Gobbo.floorDiv(seconds, big(86400))
        guard days >= big(-800_000), days <= big(3_000_000), let dayCount = days.int64,
            let sod = (seconds - days * big(86400)).int64
        else { throw outside }
        let (y, mo, d) = civilFromDays(dayCount)
        guard y >= 0, y <= 9999 else { throw outside }
        var text = padded(y, 4) + "-" + padded(mo, 2) + "-" + padded(d, 2) + "T" + padded(sod / 3600, 2) + ":"
            + padded(sod % 3600 / 60, 2) + ":" + padded(sod % 60, 2)
        if n > 0 {
            let f = frac.description
            text += "." + String(repeating: "0", count: max(0, n - f.utf8.count)) + f
        }
        return try timeCell(text)
    }

    /// Whether time cell A contains time cell B (5.4).
    public static func timeContains(_ a: String, _ b: String) throws -> Bool {
        let ca = try timeCell(a)
        let cb = try timeCell(b)
        return ca.startFs <= cb.startFs && cb.endFs <= ca.endFs
    }

    // ---- stampv:4 and factv:2 (sections 6 and 7) ----

    /// Text exactly as written (6.2): no control character, nothing changed.
    /// A Swift `String` is always well-formed, so that is all there is to check.
    private static func text(_ name: String, _ value: String?) throws -> String {
        guard let value = value else { return "" }
        if value.unicodeScalars.contains(where: { $0.value <= 0x1F || $0.value == 0x7F }) {
            throw refuse("\(name) holds a control character")
        }
        return value
    }

    private static func checkFactKind(_ factKind: String) throws {
        let kind = Array(factKind.utf8)
        guard Line3.factKinds.contains(where: { Array($0.utf8) == kind }) else {
            throw refuse("factKind must be one of " + Line3.factKinds.joined(separator: ", "))
        }
    }

    private static func sharedLines(_ s: Stamp4) throws -> [String] {
        try Line3.checkAddress(s.pathInt, s.depth)
        return [
            Gobbo.line("pathInt", s.pathInt.description),
            Gobbo.line("depth", String(s.depth)),
            Gobbo.line("temporal", try timeCell(s.temporal).text),
            Gobbo.line("assignment", try text("assignment", s.assignment)),
            Gobbo.line("metric", try text("metric", s.metric)),
            Gobbo.line("point", try text("point", s.point)),
        ]
    }

    /// The `stampv:4` canonical string (6.1).
    public static func canonicalString(_ s: Stamp4) throws -> String {
        try checkFactKind(s.factKind)
        var positionError = Line3.notStated
        if let e = s.positionError {
            _ = try Line3.errorRadiusPm(e)
            positionError = try Gobbo.jsNumberString(e)
        }
        if let pe = s.pointError, !pe.isFinite || pe < 0 {
            throw refuse("pointError must be finite and 0 or greater")
        }
        var lines = [stampLine4, Gobbo.line("datumId", Gobbo.datumId), Gobbo.line("epoch", "4")]
        lines += try sharedLines(s)
        lines.append(Gobbo.line("pointValue", try text("pointValue", s.pointValue)))
        lines.append(Gobbo.line("lat", try Line3.number("lat", s.lat)))
        lines.append(Gobbo.line("lon", try Line3.number("lon", s.lon)))
        lines.append(Gobbo.line("alt", try Line3.number("alt", s.alt)))
        lines.append(Gobbo.line("latText", try text("latText", s.latText)))
        lines.append(Gobbo.line("lonText", try text("lonText", s.lonText)))
        lines.append(Gobbo.line("altText", try text("altText", s.altText)))
        lines.append(Gobbo.line("positionError", positionError))
        lines.append(Gobbo.line("pointError", try Line3.number("pointError", s.pointError)))
        lines.append(Gobbo.line("factKind", s.factKind))
        lines.append(Gobbo.line("source", try text("source", s.source)))
        lines.append(Gobbo.line("createdAt", try Line3.checkTime("createdAt", s.createdAtMs)))
        return lines.joined(separator: "\n")
    }

    /// The record ID: SHA-256 of the `stampv:4` canonical string (6.4).
    public static func stampId(_ s: Stamp4) throws -> String { Gobbo.computeStampId(try canonicalString(s)) }

    /// The `factv:2` canonical string (section 7). Reads only the address,
    /// the time and the Assignment, Metric and Point.
    public static func factCanonicalString(_ s: Stamp4) throws -> String {
        ([factLine2, Gobbo.line("datumId", Gobbo.datumId)] + (try sharedLines(s))).joined(separator: "\n")
    }

    /// The fact ID: the same for every record of the same fact.
    public static func factId(_ s: Stamp4) throws -> String { Gobbo.computeStampId(try factCanonicalString(s)) }

    /// The STAMP vector of a record of this line (`stampvec:2`, section 10):
    /// the `stampvec:1` vector with the time read from the time cell (indices
    /// 7, 8 and 27) and the letters hashed exactly as written.
    public static func stampVector(_ s: Stamp4) throws -> [Double] {
        _ = try canonicalString(s)
        let cell = try timeCell(s.temporal)
        var v = try StampVector.build(
            StampVectorInput(
                pathInt: s.pathInt.description, depth: s.depth, temporal: "0",
                assignment: s.assignment, metric: s.metric, point: s.point,
                pointValue: s.pointValue, lat: s.lat, lon: s.lon, alt: s.alt,
                source: s.source, createdAtMs: s.createdAtMs, pointError: s.pointError,
                positionErrorM: s.positionError, factKind: s.factKind),
            asWritten: true)
        let startMs = Gobbo.floorDiv(cell.startFs, fsPerMs)
        v[7] = Double(startMs.int64 ?? 0)
        v[8] = Double((cell.startFs - startMs * fsPerMs).int64 ?? 0)
        v[vectorTimeLevelIndex] = Double(cell.level)
        return v
    }

    // ---- Comparing two Gobbo Voxels (section 11) ----

    private static func isqrt(_ n: GobboInt) -> GobboInt {
        if n < big(2) { return n }
        var x = big(1) << ((n.bitWidth + 1) / 2)
        while true {
            let next = (x + n / x) >> 1
            if next >= x { return x }
            x = next
        }
    }

    private static func centreUnits(_ pathInt: GobboInt, _ depth: Int) -> [GobboInt] {
        (0..<3).map { axis in
            var index = GobboInt.zero
            for level in stride(from: depth - 1, through: 0, by: -1) {
                index = (index << 1) + big(pathInt.bit(level * 3 + 2 - axis) ? 1 : 0)
            }
            return ((index << 1) + big(1)) << (Line3.maxDepth - depth)
        }
    }

    /// Compare two Gobbo Voxels by whole numbers (section 11). Two records in
    /// the same Gobbo Voxel are at the same location. Otherwise the distance
    /// is centre to centre, and each edge says how far a fact may sit from
    /// its centre. Nothing else is worked out here.
    public static func compareVoxels(
        _ pathA: GobboInt, _ depthA: Int64, _ pathB: GobboInt, _ depthB: Int64
    ) throws -> VoxelComparison {
        let aHoldsB = try Line3.voxelContains(pathA, depthA, pathB, depthB)
        let bHoldsA = try Line3.voxelContains(pathB, depthB, pathA, depthA)
        let relation: String
        if aHoldsB && bHoldsA {
            relation = relationSame
        } else if aHoldsB {
            relation = relationAHoldsB
        } else if bHoldsA {
            relation = relationBHoldsA
        } else {
            relation = relationApart
        }
        let a = centreUnits(pathA, Int(depthA))
        let b = centreUnits(pathB, Int(depthB))
        var squared = GobboInt.zero
        for axis in 0..<3 {
            let d = b[axis] - a[axis]
            squared = squared + d * d
        }
        let root = Fx.rootPm
        return VoxelComparison(
            relation: relation, centrePm: isqrt((squared * root * root) >> 122),
            edgeAPm: root >> Int(depthA), edgeBPm: root >> Int(depthB))
    }

    // ---- Making a record (section 9) ----

    /// A record of the size line from what a producer states (section 9).
    public static func makeRecord(_ i: RecordInput4) throws -> Record4 {
        let numbers = i.lat != nil || i.lon != nil || i.alt != nil
        let letters = i.latText != nil || i.lonText != nil || i.altText != nil
        guard numbers != letters else {
            throw refuse("the position is given as numbers or as letters, one of the two")
        }
        guard i.positionError == nil || i.positionErrorText == nil else {
            throw refuse("the position error is given as a number or as letters, not both")
        }
        var error = i.positionError
        if let errorText = i.positionErrorText { error = try decimalFloat64(errorText) }
        if let error = error { _ = try Line3.errorRadiusPm(error) }
        let g: [GobboInt]
        let lat: Double
        let lon: Double
        var alt: Double?
        if letters {
            guard let latText = i.latText, let lonText = i.lonText else {
                throw refuse("latitude and longitude are both needed")
            }
            g = try gridText(latText, lonText, i.altText)
            lat = try decimalFloat64(latText)
            lon = try decimalFloat64(lonText)
            if let altText = i.altText { alt = try decimalFloat64(altText) }
        } else {
            guard let latNumber = i.lat, let lonNumber = i.lon else {
                throw refuse("latitude and longitude are both needed")
            }
            g = try Line3.gridPm(latNumber, lonNumber, i.alt ?? 0)
            lat = latNumber
            lon = lonNumber
            alt = i.alt
        }
        let depth = try depthFor(error)
        let pathInt = Gobbo.pathIntFromGobboPm(g, depth)
        let stamp = Stamp4(
            pathInt: pathInt, depth: Int64(depth), temporal: try timeCell(i.time).text,
            assignment: i.assignment, metric: i.metric, point: i.point, source: i.source,
            createdAtMs: i.createdAtMs, factKind: i.factKind, positionError: error,
            pointValue: i.pointValue, lat: lat, lon: lon, alt: alt,
            latText: i.latText, lonText: i.lonText, altText: i.altText, pointError: i.pointError)
        return Record4(
            stamp: stamp, stampId: try stampId(stamp), factId: try factId(stamp),
            address: try Line3.formatAddress(pathInt, depth: Int64(depth)))
    }

    // ---- A table (section 12) ----

    /// One record for every value cell of a table of letters (section 12).
    /// Headers are matched by their bytes, exactly as written.
    public static func recordsFromTable(header: [String], rows: [[String]], roles: TableRoles) throws -> TableResult {
        func key(_ s: String) -> [UInt8] { Array(s.utf8) }
        for name in header { _ = try text("a header cell", name) }
        let headerKeys = header.map(key)
        guard Set(headerKeys).count == headerKeys.count else { throw refuse("two columns have the same header") }
        let roleNames = [roles.lat, roles.lon, roles.time, roles.assignment] + [roles.height, roles.error].compactMap { $0 }
        let roleKeys = roleNames.map(key)
        guard Set(roleKeys).count == roleKeys.count else { throw refuse("one column is named for two roles") }
        var at: [[UInt8]: Int] = [:]
        for (k, h) in headerKeys.enumerated() { at[h] = k }
        for name in roleNames + (roles.metrics ?? []) where at[key(name)] == nil {
            throw refuse("the table has no column with the header \"\(name)\"")
        }
        let valueNames = roles.metrics ?? header.filter { !roleKeys.contains(key($0)) }
        let valueKeys = valueNames.map(key)
        guard Set(valueKeys).count == valueKeys.count, !valueKeys.contains(where: { roleKeys.contains($0) }) else {
            throw refuse("a value column is named twice or is also a role")
        }
        _ = try text("source", roles.source)
        _ = try Line3.checkTime("createdAt", roles.createdAtMs)
        try checkFactKind(roles.factKind)
        var records: [Record4] = []
        var refused: [RefusedRow] = []
        for (index, row) in rows.enumerated() {
            do {
                guard row.count == header.count else {
                    throw refuse("the row does not have one text cell for every column")
                }
                func cell(_ name: String) -> String { row[at[key(name)] ?? 0] }
                func optional(_ name: String?) -> String? {
                    guard let name = name else { return nil }
                    let value = cell(name)
                    return value.isEmpty ? nil : value
                }
                for role in [roles.lat, roles.lon, roles.time, roles.assignment] where cell(role).isEmpty {
                    throw refuse("the cell under \"\(role)\" is empty")
                }
                func made(_ metric: String, _ point: String) throws -> Record4 {
                    try makeRecord(RecordInput4(
                        time: cell(roles.time), assignment: cell(roles.assignment), metric: metric, point: point,
                        source: roles.source, createdAtMs: roles.createdAtMs, factKind: roles.factKind,
                        latText: cell(roles.lat), lonText: cell(roles.lon), altText: optional(roles.height),
                        positionErrorText: optional(roles.error)))
                }
                // The place, the time and the Assignment of the row are valid, whatever its values.
                _ = try made("", "")
                var rowRecords: [Record4] = []
                for name in valueNames where !cell(name).isEmpty { rowRecords.append(try made(name, cell(name))) }
                records += rowRecords
            } catch let e as GobboError {
                refused.append(RefusedRow(row: index, reason: e.description))
            }
        }
        return TableResult(records: records, refused: refused)
    }
}
