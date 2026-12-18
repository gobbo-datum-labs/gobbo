// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

// The STAMP sentence and its E-STAMP future tense (spec/STAMP.md §2, §4).

import Foundation

public enum Tense: Equatable {
    /// A STAMP: "... metric of value".
    case present
    /// An E-STAMP: "... metric will be value".
    case future
}

/// What the STAMP sentence is built from. Nil parts are left out.
public struct SentenceInput: Equatable {
    public var pathOct: String?
    public var pathInt: String?
    public var depth: Int64
    /// ISO-8601 time or a lossless epoch integer string.
    public var time: String
    public var assignment: String
    public var metric: String
    public var point: String
    public var pointUnit: String?
    /// One-sigma uncertainty of the Point, in the same unit.
    public var pointError: Double?
    public var source: String?
    public var tense: Tense
    /// E-STAMP only: when the forecast was made.
    public var issuedAt: String?

    public init(
        pathOct: String? = nil, pathInt: String? = nil, depth: Int64, time: String,
        assignment: String, metric: String, point: String, pointUnit: String? = nil,
        pointError: Double? = nil, source: String? = nil, tense: Tense = .present,
        issuedAt: String? = nil
    ) {
        self.pathOct = pathOct; self.pathInt = pathInt; self.depth = depth; self.time = time
        self.assignment = assignment; self.metric = metric; self.point = point
        self.pointUnit = pointUnit; self.pointError = pointError; self.source = source
        self.tense = tense; self.issuedAt = issuedAt
    }
}

extension Gobbo {
    static func floorDiv(_ a: Int64, _ b: Int64) -> Int64 {
        let q = a / b
        return (a % b != 0 && (a < 0) != (b < 0)) ? q - 1 : q
    }

    static func daysFromCivil(_ year: Int64, _ m: Int64, _ d: Int64) -> Int64 {
        let y = m <= 2 ? year - 1 : year
        let era = floorDiv(y, 400)
        let yoe = y - era * 400
        let doy = (153 * (m > 2 ? m - 3 : m + 9) + 2) / 5 + d - 1
        let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy
        return era * 146_097 + doe - 719_468
    }

    static func civilFromDays(_ days: Int64) -> (Int64, Int64, Int64) {
        let z = days + 719_468
        let era = floorDiv(z, 146_097)
        let doe = z - era * 146_097
        let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365
        let doy = doe - (365 * yoe + yoe / 4 - yoe / 100)
        let mp = (5 * doy + 2) / 153
        let d = doy - (153 * mp + 2) / 5 + 1
        let m = mp < 10 ? mp + 3 : mp - 9
        return (yoe + era * 400 + (m <= 2 ? 1 : 0), m, d)
    }

    static func pad(_ v: Int64, _ width: Int) -> String {
        let s = String(v)
        return String(repeating: "0", count: max(0, width - s.count)) + s
    }

    static func isoFromMs(_ ms: Int64) -> String {
        let days = floorDiv(ms, 86_400_000)
        let rem = ms - days * 86_400_000
        let (y, mo, d) = civilFromDays(days)
        return "\(pad(y, 4))-\(pad(mo, 2))-\(pad(d, 2))T\(pad(rem / 3_600_000, 2)):\(pad(rem / 60_000 % 60, 2)):\(pad(rem / 1000 % 60, 2)).\(pad(rem % 1000, 3))Z"
    }

    /// Strict ISO-8601: YYYY-MM-DDTHH:MM[:SS[.fff]] with Z, ±HH:MM or no zone (UTC).
    static func parseIsoMs(_ raw: String) -> Int64? {
        let b = Array(raw.utf8)
        guard b.count >= 16, b.allSatisfy({ $0 < 128 }) else { return nil }
        func num(_ from: Int, _ to: Int) -> Int64? {
            guard to <= b.count, from < to else { return nil }
            var v: Int64 = 0
            for c in b[from..<to] {
                guard c >= 48 && c <= 57 else { return nil }
                v = v * 10 + Int64(c - 48)
            }
            return v
        }
        guard b[4] == 45, b[7] == 45, b[10] == 84, b[13] == 58,
              let y = num(0, 4), let mo = num(5, 7), let d = num(8, 10),
              let h = num(11, 13), let mi = num(14, 16) else { return nil }
        var pos = 16
        var sec: Int64 = 0
        var ms: Int64 = 0
        if pos < b.count, b[pos] == 58 {
            guard let s = num(pos + 1, pos + 3) else { return nil }
            sec = s
            pos += 3
            if pos < b.count, b[pos] == 46 {
                var end = pos + 1
                while end < b.count, b[end] >= 48, b[end] <= 57 { end += 1 }
                guard end > pos + 1 else { return nil }
                var frac = Array(b[(pos + 1)..<end])
                while frac.count < 3 { frac.append(48) }
                ms = Int64(frac[0] - 48) * 100 + Int64(frac[1] - 48) * 10 + Int64(frac[2] - 48)
                pos = end
            }
        }
        var offsetMin: Int64 = 0
        let rest = b.count - pos
        if rest == 1 {
            guard b[pos] == 90 else { return nil }
        } else if rest == 6 {
            guard b[pos] == 43 || b[pos] == 45, b[pos + 3] == 58,
                  let oh = num(pos + 1, pos + 3), let om = num(pos + 4, pos + 6) else { return nil }
            offsetMin = (oh * 60 + om) * (b[pos] == 45 ? -1 : 1)
        } else if rest != 0 {
            return nil
        }
        guard (1...12).contains(mo), (1...31).contains(d), h <= 23, mi <= 59, sec <= 59 else { return nil }
        let days = daysFromCivil(y, mo, d)
        guard civilFromDays(days) == (y, mo, d) else { return nil }
        return days * 86_400_000 + (h * 60 + mi - offsetMin) * 60_000 + sec * 1000 + ms
    }

    /// ISO-8601 UTC with milliseconds for a parseable time; the text itself otherwise.
    public static func formatTimePhrase(_ temporal: String) -> String {
        let raw = temporal.trimmingCharacters(in: .whitespacesAndNewlines)
        if let ms = temporalMsFromTemporal(raw) { return isoFromMs(ms) }
        if let ms = parseIsoMs(raw) { return isoFromMs(ms) }
        return raw
    }

    static func trim(_ s: String?) -> String {
        (s ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
    }

    static func possessive(_ assignment: String) -> String {
        let s = trim(assignment)
        if s.isEmpty { return "unknown's" }
        if s.hasSuffix("s") || s.hasSuffix("S") { return s + "'" }
        return s + "'s"
    }

    /// Build the STAMP sentence (present tense) or its E-STAMP future tense.
    public static func buildStampSentence(_ i: SentenceInput) throws -> String {
        var voxel = i.pathOct ?? ""
        if voxel.isEmpty { voxel = i.pathInt ?? "" }
        if voxel.isEmpty { voxel = "0" }
        let unit = trim(i.pointUnit)
        var value = trim(unit.isEmpty ? i.point : i.point + " " + unit)
        if value.isEmpty { value = "—" }
        var metric = trim(i.metric)
        if metric.isEmpty { metric = "value" }
        let verb = i.tense == .future ? "will be" : "of"
        var out = "At \(voxel)@\(i.depth) at \(formatTimePhrase(i.time)), \(possessive(i.assignment)) \(metric) \(verb) \(value)"
        if let e = i.pointError {
            guard e.isFinite, e >= 0 else {
                throw GobboError("point error must be a finite number >= 0, got \(e)")
            }
            out += " ±" + (try jsNumberString(e))
        }
        let source = trim(i.source)
        if !source.isEmpty { out += ", per " + source }
        if i.tense == .future, let issued = i.issuedAt, !issued.isEmpty {
            out += ", issued " + formatTimePhrase(issued)
        }
        return out + "."
    }
}
