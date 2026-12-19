// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

import Foundation

/// Everything a producer states about one fact (spec/STAMP_LINE_3.md 6.1).
/// A nil `positionError` means "not stated".
public struct Stamp3: Equatable {
    public var pathInt: GobboInt
    public var depth: Int64
    public var temporalMs: Int64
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
        pathInt: GobboInt, depth: Int64, temporalMs: Int64, assignment: String, metric: String, point: String,
        source: String, createdAtMs: Int64, factKind: String, positionError: Double? = nil,
        pointValue: String? = nil, lat: Double? = nil, lon: Double? = nil, alt: Double? = nil,
        latText: String? = nil, lonText: String? = nil, altText: String? = nil, pointError: Double? = nil
    ) {
        self.pathInt = pathInt
        self.depth = depth
        self.temporalMs = temporalMs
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

/// The exactitude line: identity epoch 3, `stampv:3`, `factv:1` and the
/// written address `gv1`. Normative text: spec/STAMP_LINE_3.md. Conformance
/// vectors: conformance/stamp-line-3-vectors.json.
///
/// Nothing here changes the frozen lines. Every function gives the one answer
/// the standard defines or throws `GobboError`; none substitutes a default.
/// Text is read by its bytes, never by what looks alike on screen.
public enum Line3 {
    public static let stampLine3 = "stampv:3"
    public static let factLine1 = "factv:1"
    public static let notStated = "not stated"
    public static let maxDepth = 60
    /// The last millisecond of the year 9999.
    public static let maxTimeMs: Int64 = 253_402_300_799_999
    public static let factKinds = ["raw_measurement", "derived_measurement", "estimate", "label", "correction"]

    private static func refuse(_ msg: String) -> GobboError { GobboError("gobbo line 3: " + msg) }

    /// The stated position error in whole picometres, rounded up (4.1).
    public static func errorRadiusPm(_ errorM: Double) throws -> GobboInt {
        guard errorM.isFinite, errorM > 0 else { throw refuse("position error must be finite and greater than 0") }
        return Gobbo.ceilDiv(try Gobbo.float64ToFx(errorM), Fx.perPm)
    }

    private static func gridPm(_ lat: Double, _ lon: Double, _ alt: Double) throws -> [GobboInt] {
        guard lat.isFinite, lon.isFinite, alt.isFinite else {
            throw refuse("latitude, longitude and height must be finite numbers")
        }
        guard lat >= -90, lat <= 90 else { throw refuse("latitude must be from -90 to 90") }
        guard lon >= -180, lon <= 180 else { throw refuse("longitude must be from -180 to 180") }
        do {
            return try Gobbo.gobboPm(try Gobbo.llaToEcefPm(lat: lat, lon: lon, alt: alt))
        } catch {
            throw refuse("the position is outside the datum")
        }
    }

    private static func containmentDepth(_ g: [GobboInt], _ r: GobboInt) throws -> Int {
        guard !r.isNegative, !r.isZero else { throw refuse("error radius must be at least one picometre") }
        let root = Fx.rootPm
        if g.contains(where: { ($0 - r).isNegative || $0 + r >= root }) {
            throw refuse("the error volume is not inside the datum")
        }
        var depth = maxDepth
        while depth >= 0 {
            // Both sides are 0 or greater here, so plain division is floor division.
            if g.allSatisfy({ (($0 - r) << depth) / root == (($0 + r) << depth) / root }) { return depth }
            depth -= 1
        }
        throw refuse("the error volume is not inside the datum")
    }

    /// The Gobbo Voxel of a position under identity epoch 3. `errorM` is the
    /// stated position error in metres (strict containment, factor 1.0); nil
    /// means the error is not stated: the depth is then 60 and no weight is
    /// claimed (4.3).
    public static func voxelForError(lat: Double, lon: Double, alt: Double, errorM: Double?) throws -> Voxel {
        let g = try gridPm(lat, lon, alt)
        let depth = try errorM.map { try containmentDepth(g, try errorRadiusPm($0)) } ?? maxDepth
        return Voxel(pathInt: Gobbo.pathIntFromGobboPm(g, depth), depth: depth)
    }

    private static func checkAddress(_ pathInt: GobboInt, _ depth: Int64) throws {
        guard depth >= 0, depth <= Int64(maxDepth) else { throw refuse("depth must be a whole number from 0 to 60") }
        guard !pathInt.isNegative, pathInt.bitWidth <= 3 * Int(depth) else {
            throw refuse("pathInt must be a whole number from 0 to 8^depth - 1")
        }
    }

    /// Whether voxel A contains voxel B (4.5).
    public static func voxelContains(_ pathA: GobboInt, _ depthA: Int64, _ pathB: GobboInt, _ depthB: Int64) throws -> Bool {
        try checkAddress(pathA, depthA)
        try checkAddress(pathB, depthB)
        return depthA <= depthB && (pathB >> (3 * Int(depthB - depthA))) == pathA
    }

    private static func checkTime(_ name: String, _ ms: Int64) throws -> String {
        guard ms >= 0, ms <= maxTimeMs else {
            throw refuse("\(name) must be whole milliseconds from 0 to 253402300799999")
        }
        return String(ms)
    }

    /// Whole milliseconds from a time text of 1 to 31 ASCII digits; anything
    /// else is refused (section 5).
    public static func timeMsFromText(_ text: String) throws -> Int64 {
        let bytes = Array(text.utf8)
        let n = bytes.count
        guard n >= 1, n <= 31, bytes.allSatisfy({ $0 >= 48 && $0 <= 57 }),
            let v = GobboInt(String(decoding: bytes, as: UTF8.self))
        else { throw refuse("time text must be 1 to 31 ASCII digits") }
        func pow10(_ k: Int) -> GobboInt { (0..<k).reduce(GobboInt(1)) { acc, _ in acc * GobboInt(10) } }
        let ms: GobboInt
        if n >= 22 { ms = v / pow10(12) } else if n >= 17 { ms = v / pow10(6) } else if n >= 15 { ms = v / pow10(3) }
        else if n >= 12 { ms = v } else { ms = v * GobboInt(1000) }
        guard ms <= GobboInt(maxTimeMs), let out = Int64(ms.description) else {
            throw refuse("time must be whole milliseconds from 0 to 253402300799999")
        }
        return out
    }

    private static func text(_ name: String, _ value: String?) throws -> String {
        guard let value = value else { return "" }
        do {
            return try Gobbo.normalizeField(name, value)
        } catch {
            throw refuse("\(name) holds a control character")
        }
    }

    private static func number(_ name: String, _ value: Double?) throws -> String {
        guard let value = value else { return "" }
        guard value.isFinite else { throw refuse("\(name) must be finite") }
        return try Gobbo.jsNumberString(value)
    }

    private static func sharedLines(_ s: Stamp3) throws -> [String] {
        try checkAddress(s.pathInt, s.depth)
        return [
            Gobbo.line("pathInt", s.pathInt.description),
            Gobbo.line("depth", String(s.depth)),
            Gobbo.line("temporal", try checkTime("temporal", s.temporalMs)),
            Gobbo.line("assignment", try text("assignment", s.assignment)),
            Gobbo.line("metric", try text("metric", s.metric)),
            Gobbo.line("point", try text("point", s.point)),
        ]
    }

    /// The `stampv:3` canonical string (6.1).
    public static func canonicalString(_ s: Stamp3) throws -> String {
        let kind = Array(s.factKind.utf8)
        guard factKinds.contains(where: { Array($0.utf8) == kind }) else {
            throw refuse("factKind must be one of " + factKinds.joined(separator: ", "))
        }
        var positionError = notStated
        if let e = s.positionError {
            _ = try errorRadiusPm(e)
            positionError = try Gobbo.jsNumberString(e)
        }
        if let pe = s.pointError, !pe.isFinite || pe < 0 {
            throw refuse("pointError must be finite and 0 or greater")
        }
        var lines = [stampLine3, Gobbo.line("datumId", Gobbo.datumId), Gobbo.line("epoch", "3")]
        lines += try sharedLines(s)
        lines.append(Gobbo.line("pointValue", try text("pointValue", s.pointValue)))
        lines.append(Gobbo.line("lat", try number("lat", s.lat)))
        lines.append(Gobbo.line("lon", try number("lon", s.lon)))
        lines.append(Gobbo.line("alt", try number("alt", s.alt)))
        lines.append(Gobbo.line("latText", try text("latText", s.latText)))
        lines.append(Gobbo.line("lonText", try text("lonText", s.lonText)))
        lines.append(Gobbo.line("altText", try text("altText", s.altText)))
        lines.append(Gobbo.line("positionError", positionError))
        lines.append(Gobbo.line("pointError", try number("pointError", s.pointError)))
        lines.append(Gobbo.line("factKind", s.factKind))
        lines.append(Gobbo.line("source", try text("source", s.source)))
        lines.append(Gobbo.line("createdAt", try checkTime("createdAt", s.createdAtMs)))
        return lines.joined(separator: "\n")
    }

    /// The record ID: SHA-256 of the `stampv:3` canonical string (6.4).
    public static func stampId(_ s: Stamp3) throws -> String { Gobbo.computeStampId(try canonicalString(s)) }

    /// The STAMP vector of a record of this line (spec section 10): the
    /// `stampvec:1` vector unchanged. The record must be valid for the record
    /// ID first. Index 7 is the time in milliseconds and index 8 is 0; a
    /// position error that is not stated stays not stated (index 14 is 0).
    public static func stampVector(_ s: Stamp3) throws -> [Double] {
        _ = try canonicalString(s)
        // 27 digits: read by stampvec:1 as femtoseconds, so index 7 is the
        // milliseconds and index 8 is 0 for every time of this line.
        let ms = String(s.temporalMs)
        let temporal = String(repeating: "0", count: max(0, 15 - ms.utf8.count)) + ms + "000000000000"
        return try StampVector.build(StampVectorInput(
            pathInt: s.pathInt.description, depth: s.depth, temporal: temporal,
            assignment: s.assignment, metric: s.metric, point: s.point,
            pointValue: s.pointValue, lat: s.lat, lon: s.lon, alt: s.alt,
            source: s.source, createdAtMs: s.createdAtMs, pointError: s.pointError,
            positionErrorM: s.positionError, factKind: s.factKind))
    }

    /// The `factv:1` canonical string (section 7). Reads only the address,
    /// the time and the Assignment, Metric and Point.
    public static func factCanonicalString(_ s: Stamp3) throws -> String {
        ([factLine1, Gobbo.line("datumId", Gobbo.datumId)] + (try sharedLines(s))).joined(separator: "\n")
    }

    /// The fact ID: the same for every record of the same fact.
    public static func factId(_ s: Stamp3) throws -> String { Gobbo.computeStampId(try factCanonicalString(s)) }

    private static func two(_ v: Int) -> String { v < 10 ? "0\(v)" : "\(v)" }

    private static func checkDigits(_ pathInt: GobboInt, _ depth: Int64) -> String {
        let n = GobboInt(two(Int(depth)) + pathInt.description) ?? .zero
        let rem = Int((n * GobboInt(100) % GobboInt(97)).description) ?? 0
        return two(98 - rem)
    }

    /// The written address `gv1:<depth>:<pathInt>:<check>` (section 8).
    public static func formatAddress(_ pathInt: GobboInt, depth: Int64) throws -> String {
        try checkAddress(pathInt, depth)
        return "gv1:\(depth):\(pathInt.description):\(checkDigits(pathInt, depth))"
    }

    /// Reads a written address back to a `Voxel`; anything invalid is refused.
    public static func parseAddress(_ text: String) throws -> Voxel {
        let bad = refuse("not a written Gobbo Voxel address")
        let parts = Array(text.utf8).split(separator: 58, omittingEmptySubsequences: false).map(Array.init)
        guard parts.count == 4, parts[0] == Array("gv1".utf8) else { throw bad }
        func digits(_ b: [UInt8]) -> Bool { !b.isEmpty && b.allSatisfy { $0 >= 48 && $0 <= 57 } }
        func plain(_ b: [UInt8]) -> Bool { digits(b) && (b.count == 1 || b[0] != 48) }
        guard plain(parts[1]), parts[1].count <= 2, plain(parts[2]), digits(parts[3]), parts[3].count == 2,
            let depth = Int64(String(decoding: parts[1], as: UTF8.self)),
            let pathInt = GobboInt(String(decoding: parts[2], as: UTF8.self))
        else { throw bad }
        try checkAddress(pathInt, depth)
        guard parts[3] == Array(checkDigits(pathInt, depth).utf8) else {
            throw refuse("the check digits of the address do not match")
        }
        return Voxel(pathInt: pathInt, depth: Int(depth))
    }
}
