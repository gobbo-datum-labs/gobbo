// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

import Foundation

/// The members of a STAMP record that the vector reads (spec/STAMP.md section 1.1).
public struct StampVectorInput: Equatable {
    public var pathInt: String
    public var depth: Int64
    /// The lossless time, decimal digits.
    public var temporal: String
    public var assignment: String
    public var metric: String
    public var point: String
    public var pointValue: String?
    public var lat: Double?
    public var lon: Double?
    public var alt: Double?
    public var source: String?
    public var createdAtMs: Int64
    public var pointUnit: String?
    public var pointError: Double?
    public var positionErrorM: Double?
    public var factKind: String

    public init(
        pathInt: String, depth: Int64, temporal: String, assignment: String, metric: String, point: String,
        pointValue: String? = nil, lat: Double? = nil, lon: Double? = nil, alt: Double? = nil,
        source: String? = nil, createdAtMs: Int64, pointUnit: String? = nil, pointError: Double? = nil,
        positionErrorM: Double? = nil, factKind: String = "raw_measurement"
    ) {
        self.pathInt = pathInt; self.depth = depth; self.temporal = temporal
        self.assignment = assignment; self.metric = metric; self.point = point
        self.pointValue = pointValue; self.lat = lat; self.lon = lon; self.alt = alt
        self.source = source; self.createdAtMs = createdAtMs; self.pointUnit = pointUnit
        self.pointError = pointError; self.positionErrorM = positionErrorM; self.factKind = factKind
    }
}

/// The STAMP vector: one fixed vector for one STAMP (`stampvec:1`,
/// spec/STAMP_VECTOR.md). Every number is an exact integer or a value the
/// record already carries; nothing is rounded.
public enum StampVector {
    public static let version = "stampvec:1"
    public static let length = 512
    /// Fact kinds in the order of their places (indices 22 to 26).
    public static let factKinds = ["raw_measurement", "derived_measurement", "estimate", "label", "correction"]
    /// Hashed text blocks: record member, first index, length.
    public static let textBlocks: [(field: String, start: Int, length: Int)] = [
        ("assignment", 32, 160), ("metric", 192, 160), ("point", 352, 64), ("pointUnit", 416, 32),
        ("source", 448, 64),
    ]

    static func isDigit(_ b: UInt8) -> Bool { b >= 48 && b <= 57 }

    static func trimSpaces(_ s: String) -> [UInt8] {
        var b = Array(s.utf8)
        while b.first == 32 { b.removeFirst() }
        while b.last == 32 { b.removeLast() }
        return b
    }

    /// True for `[-+]?([0-9]+\.?[0-9]*|\.[0-9]+)([eE][-+]?[0-9]+)?`.
    static func isDecimalNumber(_ b: [UInt8]) -> Bool {
        var i = 0
        if i < b.count, b[i] == 43 || b[i] == 45 { i += 1 }
        let intStart = i
        while i < b.count, isDigit(b[i]) { i += 1 }
        let intDigits = i - intStart
        var fracDigits = 0
        if i < b.count, b[i] == 46 {
            i += 1
            let fracStart = i
            while i < b.count, isDigit(b[i]) { i += 1 }
            fracDigits = i - fracStart
        }
        if intDigits == 0 && fracDigits == 0 { return false }
        if i < b.count, b[i] == 69 || b[i] == 101 {
            i += 1
            if i < b.count, b[i] == 43 || b[i] == 45 { i += 1 }
            let expStart = i
            while i < b.count, isDigit(b[i]) { i += 1 }
            if i == expStart { return false }
        }
        return i == b.count
    }

    static func pointNumber(_ point: String) -> Double? {
        let b = trimSpaces(point)
        guard isDecimalNumber(b) else { return nil }
        // "5." and ".5" are written out in full for the parser.
        var text = String(decoding: b, as: UTF8.self)
        var sign = ""
        if text.hasPrefix("+") { text.removeFirst() } else if text.hasPrefix("-") { text.removeFirst(); sign = "-" }
        if text.hasPrefix(".") { text = "0" + text }
        if let dot = text.firstIndex(of: ".") {
            let next = text.index(after: dot)
            if next == text.endIndex || text[next] == "e" || text[next] == "E" { text.insert("0", at: next) }
        }
        guard let v = Double(sign + text), v.isFinite else { return nil }
        return v + 0
    }

    static func splitTime(_ temporal: String) throws -> (Double, Double) {
        var digits = trimSpaces(temporal)
        if let dot = digits.firstIndex(of: 46) { digits = Array(digits[..<dot]) }
        let n = digits.count
        guard n >= 1, n <= 30, digits.allSatisfy(isDigit) else {
            throw GobboError("temporal must be a non-negative integer epoch time, got \"\(temporal)\"")
        }
        func value(_ d: ArraySlice<UInt8>) -> Int64? {
            var v: Int64 = 0
            for c in d {
                let (m, o1) = v.multipliedReportingOverflow(by: 10)
                let (a, o2) = m.addingReportingOverflow(Int64(c - 48))
                if o1 || o2 { return nil }
                v = a
            }
            return v
        }
        var ms: Int64?
        var rest: Int64 = 0
        if n >= 22 {
            ms = value(digits[..<(n - 12)]); rest = value(digits[(n - 12)...]) ?? 0
        } else if n >= 17 {
            ms = value(digits[..<(n - 6)]); rest = (value(digits[(n - 6)...]) ?? 0) * 1_000_000
        } else if n >= 15 {
            ms = value(digits[..<(n - 3)]); rest = (value(digits[(n - 3)...]) ?? 0) * 1_000_000_000
        } else if n >= 12 {
            ms = value(digits[...])
        } else {
            ms = value(digits[...]).map { $0 * 1000 }
        }
        guard let m = ms, m <= Gobbo.maxSafeInteger else {
            throw GobboError("temporal is out of range: \"\(temporal)\"")
        }
        return (Double(m), Double(rest))
    }

    static func optional(_ name: String, _ value: Double?, nonNegative: Bool) throws -> Double? {
        guard let v = value else { return nil }
        if !v.isFinite || (nonNegative && v < 0) {
            throw GobboError("\(name) must be a finite number" + (nonNegative ? " >= 0" : ""))
        }
        return v + 0
    }

    static func tokens(_ data: [UInt8]) -> [[UInt8]] {
        var out: [[UInt8]] = []
        var cur: [UInt8] = []
        for b in data {
            if b >= 0x41 && b <= 0x5A {
                cur.append(b + 0x20)
            } else if isDigit(b) || (b >= 0x61 && b <= 0x7A) || b >= 0x80 {
                cur.append(b)
            } else if !cur.isEmpty {
                out.append(cur)
                cur = []
            }
        }
        if !cur.isEmpty { out.append(cur) }
        return out
    }

    static func hashText(
        _ vec: inout [Double], field: String, start: Int, length: Int, text: String?, asWritten: Bool = false
    ) throws {
        guard let text = text, !text.isEmpty else { return }
        // `asWritten` is the size line (spec/STAMP_LINE_4.md): the letters are
        // hashed exactly as written. Every earlier line normalises them first.
        let written = try asWritten ? text : Gobbo.normalizeField(field, text)
        let data = Array(written.utf8)
        let prefix = Array("\(version)|\(field)|".utf8)
        var features: [[UInt8]] = [[61] + data]
        for t in tokens(data) { features.append([126] + t) }
        for f in features {
            let d = SHA256.bytes(prefix + f)
            let first = (UInt32(d[0]) << 24) | (UInt32(d[1]) << 16) | (UInt32(d[2]) << 8) | UInt32(d[3])
            let index = Int(first % UInt32(length))
            vec[start + index] += d[4] % 2 == 0 ? 1 : -1
        }
    }

    /// The STAMP vector (`stampvec:1`) from the members of a STAMP record.
    public static func build(_ i: StampVectorInput) throws -> [Double] { try build(i, asWritten: false) }

    /// `asWritten` is used only by the size line (`stampvec:2`).
    static func build(_ i: StampVectorInput, asWritten: Bool) throws -> [Double] {
        guard i.depth >= 0, i.depth <= 60 else {
            throw GobboError("depth must be an integer 0 to 60, got \(i.depth)")
        }
        let depth = Int(i.depth)
        guard !i.pathInt.isEmpty, i.pathInt.utf8.allSatisfy(isDigit), let path = GobboInt(i.pathInt) else {
            throw GobboError("pathInt is not a non-negative integer: \"\(i.pathInt)\"")
        }
        guard path < (GobboInt(1) << (3 * depth)) else {
            throw GobboError("pathInt \(path) is outside depth \(depth)")
        }
        let (temporalMs, temporalRestFs) = try splitTime(i.temporal)
        guard i.createdAtMs >= 0, i.createdAtMs <= Gobbo.maxSafeInteger else {
            throw GobboError("createdAt is out of range: \(i.createdAtMs)")
        }
        guard let kindIndex = factKinds.firstIndex(of: i.factKind) else {
            throw GobboError("factKind \"\(i.factKind)\" is not one of the five kinds")
        }

        var vec = [Double](repeating: 0, count: length)
        let centre = Gobbo.voxelCenterEcefPm(path, depth: depth)
        let pmPerM = GobboInt(Int64(1_000_000_000_000))
        for (axis, pm) in [centre.x, centre.y, centre.z].enumerated() {
            let (whole, rest) = pm.quotientAndRemainder(dividingBy: pmPerM)  // toward zero
            vec[2 * axis] = Double(whole.int64 ?? 0) + 0
            vec[2 * axis + 1] = Double(rest.int64 ?? 0) + 0
        }
        vec[6] = Double(depth)
        vec[7] = temporalMs
        vec[8] = temporalRestFs
        vec[9] = Double(i.createdAtMs)

        if let n = pointNumber(i.point) {
            vec[10] = 1
            vec[11] = n
        }
        let pairs: [(Int, Double?)] = [
            (12, try optional("pointError", i.pointError, nonNegative: true)),
            (14, try optional("positionErrorM", i.positionErrorM, nonNegative: true)),
            (16, try optional("lat", i.lat, nonNegative: false)),
            (18, try optional("lon", i.lon, nonNegative: false)),
            (20, try optional("alt", i.alt, nonNegative: false)),
        ]
        for (index, value) in pairs {
            if let v = value {
                vec[index] = 1
                vec[index + 1] = v
            }
        }
        vec[22 + kindIndex] = 1

        let pointText = (i.pointValue ?? "").isEmpty ? i.point : i.pointValue
        let texts: [String?] = [i.assignment, i.metric, pointText, i.pointUnit, i.source]
        for (k, block) in textBlocks.enumerated() {
            try hashText(
                &vec, field: block.field, start: block.start, length: block.length, text: texts[k],
                asWritten: asWritten)
        }
        return vec
    }
}
