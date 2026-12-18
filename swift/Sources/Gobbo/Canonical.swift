// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

// Gobbo STAMP for Swift: stampv:2 canonical string and stamp_id
// (spec/STAMP_CANONICAL_V2.md). Held to the shared pack in ../conformance.

import Foundation

/// Thrown for any input the standard says must be refused.
public struct GobboError: Error, CustomStringConvertible, Equatable {
    public let description: String
    public init(_ description: String) { self.description = description }
}

/// The 14-field tuple hashed into a stamp_id (the datum id is fixed).
public struct CanonicalStampInput: Equatable {
    public var pathOct: String?
    public var pathInt: String
    public var depth: Int64
    /// Integer milliseconds since the Unix epoch, UTC.
    public var temporalMs: Int64
    public var assignment: String
    public var metric: String
    public var point: String
    public var pointValue: String?
    public var lat: Double?
    public var lon: Double?
    public var alt: Double?
    public var source: String
    /// Integer milliseconds since the Unix epoch, UTC.
    public var createdAtMs: Int64

    public init(
        pathOct: String? = nil, pathInt: String, depth: Int64, temporalMs: Int64,
        assignment: String, metric: String, point: String, pointValue: String? = nil,
        lat: Double? = nil, lon: Double? = nil, alt: Double? = nil,
        source: String, createdAtMs: Int64
    ) {
        self.pathOct = pathOct; self.pathInt = pathInt; self.depth = depth
        self.temporalMs = temporalMs; self.assignment = assignment; self.metric = metric
        self.point = point; self.pointValue = pointValue
        self.lat = lat; self.lon = lon; self.alt = alt
        self.source = source; self.createdAtMs = createdAtMs
    }
}

public enum Gobbo {
    public static let datumId = "gobbo:v1"
    public static let canonicalV2VersionLine = "stampv:2"
    public static let factKindEstimate = "estimate"
    static let maxSafeInteger: Int64 = 9_007_199_254_740_991

    static func normalizeField(_ field: String, _ value: String) throws -> String {
        let nfc = value.precomposedStringWithCanonicalMapping
        for scalar in nfc.unicodeScalars where scalar.value <= 0x1F || scalar.value == 0x7F {
            let hex = String(scalar.value, radix: 16, uppercase: true)
            let padded = String(repeating: "0", count: max(0, 4 - hex.count)) + hex
            throw GobboError("stampv:2 field \"\(field)\" contains forbidden control character U+\(padded)")
        }
        return nfc
    }

    /// Format a Double exactly as ECMAScript Number::toString(10).
    public static func jsNumberString(_ d: Double) throws -> String {
        guard d.isFinite else {
            throw GobboError("stampv:2 rejects non-finite numeric field value: \(d)")
        }
        if d == 0 { return "0" }
        let negative = d < 0
        // Swift's description is the shortest decimal that round-trips.
        let text = abs(d).description
        var mantissa = text
        var exp10 = 0
        if let eIdx = text.firstIndex(where: { $0 == "e" || $0 == "E" }) {
            mantissa = String(text[text.startIndex..<eIdx])
            exp10 = Int(text[text.index(after: eIdx)...]) ?? 0
        }
        var intPart = mantissa
        var fracPart = ""
        if let dotIdx = mantissa.firstIndex(of: ".") {
            intPart = String(mantissa[mantissa.startIndex..<dotIdx])
            fracPart = String(mantissa[mantissa.index(after: dotIdx)...])
        }
        var digits = Array(intPart + fracPart)
        var n = intPart.count + exp10
        var lead = 0
        while lead < digits.count - 1 && digits[lead] == "0" {
            lead += 1
            n -= 1
        }
        if lead > 0 { digits.removeFirst(lead) }
        while digits.count > 1 && digits.last == "0" { digits.removeLast() }
        let s = String(digits)
        let k = digits.count
        var out: String
        if k <= n && n <= 21 {
            out = s + String(repeating: "0", count: n - k)
        } else if n > 0 && n <= 21 {
            out = String(s.prefix(n)) + "." + String(s.dropFirst(n))
        } else if n > -6 && n <= 0 {
            out = "0." + String(repeating: "0", count: -n) + s
        } else {
            let e = n - 1
            let rest = k > 1 ? "." + String(s.dropFirst()) : ""
            out = String(s.prefix(1)) + rest + "e" + (e >= 0 ? "+" : "-") + String(abs(e))
        }
        return negative ? "-" + out : out
    }

    static func isDigits(_ s: Substring) -> Bool {
        !s.isEmpty && s.utf8.allSatisfy { $0 >= 48 && $0 <= 57 }
    }

    /// Floor a lossless epoch string (seconds through femtoseconds, scale by
    /// digit count) to integer Unix milliseconds. Nil when not an integer string.
    public static func temporalMsFromTemporal(_ temporal: String) -> Int64? {
        let trimmed = temporal.trimmingCharacters(in: .whitespacesAndNewlines)
        let intPart = trimmed.split(separator: ".", maxSplits: 1, omittingEmptySubsequences: false)[0]
        guard isDigits(intPart) else { return nil }
        // Flooring by a power of ten is dropping the last digits of the text.
        func drop(_ count: Int) -> Int64? { Int64(intPart.dropLast(count)) }
        switch intPart.utf8.count {
        case 22...: return drop(12)
        case 17...21: return drop(6)
        case 15...16: return drop(3)
        case 12...14: return Int64(intPart)
        default: return Int64(intPart).map { $0 * 1000 }
        }
    }

    static func line(_ key: String, _ value: String) -> String {
        "\(key):\(value.utf8.count):\(value)"
    }

    static func integerField(_ field: String, _ v: Int64) throws -> String {
        if v > maxSafeInteger || v < -maxSafeInteger {
            throw GobboError("stampv:2 field \"\(field)\" exceeds the IEEE-754 safe-integer range: \(v)")
        }
        return String(v)
    }

    static func numberField(_ v: Double?) throws -> String {
        guard let v = v else { return "" }
        return try jsNumberString(v)
    }

    /// Build the frozen stampv:2 canonical string.
    public static func toCanonicalStringV2(_ s: CanonicalStampInput) throws -> String {
        if s.depth < 0 {
            throw GobboError("stampv:2 field \"depth\" must be >= 0, got: \(s.depth)")
        }
        let lines = [
            canonicalV2VersionLine,
            line("datumId", datumId),
            line("pathOct", try normalizeField("pathOct", s.pathOct ?? "")),
            line("pathInt", try normalizeField("pathInt", s.pathInt)),
            line("depth", try integerField("depth", s.depth)),
            line("temporal", try integerField("temporalMs", s.temporalMs)),
            line("assignment", try normalizeField("assignment", s.assignment)),
            line("metric", try normalizeField("metric", s.metric)),
            line("point", try normalizeField("point", s.point)),
            line("pointValue", try normalizeField("pointValue", s.pointValue ?? "")),
            line("lat", try numberField(s.lat)),
            line("lon", try numberField(s.lon)),
            line("alt", try numberField(s.alt)),
            line("source", try normalizeField("source", s.source)),
            line("createdAt", try integerField("createdAtMs", s.createdAtMs)),
        ]
        return lines.joined(separator: "\n")
    }

    /// SHA-256 over the UTF-8 canonical bytes, 64 lowercase hex characters.
    public static func computeStampId(_ canonical: String) -> String {
        SHA256.hex(Array(canonical.utf8))
    }

    /// stamp_id for a canonical input tuple.
    public static func stampIdV2(_ s: CanonicalStampInput) throws -> String {
        computeStampId(try toCanonicalStringV2(s))
    }
}
