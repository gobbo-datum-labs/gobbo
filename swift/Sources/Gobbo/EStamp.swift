// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

// Scoring an E-STAMP against the STAMP that arrives (spec/STAMP.md §5).

import Foundation

/// The fields of a STAMP that scoring reads.
public struct ScorableStamp: Equatable {
    public var stampId: String
    public var pathInt: String
    public var depth: Int
    public var temporalMs: Int64
    public var assignment: String
    public var metric: String
    public var point: String
    public var pointUnit: String?
    public var pointError: Double?
    public var source: String
    public var createdAtMs: Int64
    /// When an E-STAMP was issued; `createdAtMs` is used when nil.
    public var issuedAtMs: Int64?
    public var factKind: String

    public init(
        stampId: String, pathInt: String, depth: Int, temporalMs: Int64, assignment: String,
        metric: String, point: String, pointUnit: String? = nil, pointError: Double? = nil,
        source: String, createdAtMs: Int64, issuedAtMs: Int64? = nil, factKind: String
    ) {
        self.stampId = stampId; self.pathInt = pathInt; self.depth = depth
        self.temporalMs = temporalMs; self.assignment = assignment; self.metric = metric
        self.point = point; self.pointUnit = pointUnit; self.pointError = pointError
        self.source = source; self.createdAtMs = createdAtMs; self.issuedAtMs = issuedAtMs
        self.factKind = factKind
    }
}

/// How an E-STAMP compared with the STAMP it predicted.
public struct EStampScore: Equatable {
    public let estampId: String
    public let stampId: String
    /// observed minus forecast
    public let error: Double
    public let absError: Double
    public let leadTimeS: Double
    public let combinedSigma: Double?
    public let z: Double?
    public let withinError: Bool?
    public let commonPathInt: String
    public let commonDepth: Int
    public let sentence: String
}

extension Gobbo {
    /// floor(decimal / 2^bits) for a non-negative decimal integer string of any size.
    static func shiftRightDecimal(_ decimal: String, bits: Int) throws -> String {
        guard isDigits(Substring(decimal)) else {
            throw GobboError("pathInt is not a non-negative integer: \(decimal)")
        }
        var digits = decimal.utf8.map { UInt32($0 - 48) }
        var remaining = bits
        while remaining > 0 {
            let step = min(remaining, 24)
            let divisor = UInt32(1) << UInt32(step)
            var carry: UInt32 = 0
            for i in 0..<digits.count {
                let cur = carry * 10 + digits[i]
                digits[i] = cur / divisor
                carry = cur % divisor
            }
            remaining -= step
        }
        // Each quotient digit above is < 10 because carry < divisor.
        var text = digits.map { String($0) }.joined()
        while text.count > 1 && text.hasPrefix("0") { text.removeFirst() }
        return text
    }

    static func parsePoint(_ p: String) -> Double? {
        let t = trim(p)
        var sawDigit = false
        for c in t.utf8 {
            switch c {
            case 48...57: sawDigit = true
            case 43, 45, 46, 69, 101: continue
            default: return nil
            }
        }
        guard sawDigit, let v = Double(t), v.isFinite else { return nil }
        return v
    }

    /// Score an E-STAMP against the real STAMP for the same place, time, subject and metric.
    public static func scoreEStamp(
        _ estamp: ScorableStamp, _ observed: ScorableStamp, timeToleranceMs: Int64 = 0
    ) throws -> EStampScore {
        if estamp.factKind != factKindEstimate {
            throw GobboError("first argument must be an E-STAMP (fact kind 'estimate')")
        }
        if observed.factKind == factKindEstimate {
            throw GobboError("second argument must be an observation, not another E-STAMP")
        }
        if estamp.assignment != observed.assignment { throw GobboError("assignment differs") }
        if estamp.metric != observed.metric { throw GobboError("metric differs") }
        let eu = estamp.pointUnit ?? ""
        let ou = observed.pointUnit ?? ""
        if !eu.isEmpty && !ou.isEmpty && eu != ou { throw GobboError("unit differs") }
        if abs(estamp.temporalMs - observed.temporalMs) > timeToleranceMs {
            throw GobboError("valid times differ by more than the tolerance")
        }
        let commonDepth = min(estamp.depth, observed.depth)
        let a = try shiftRightDecimal(estamp.pathInt, bits: 3 * (estamp.depth - commonDepth))
        let b = try shiftRightDecimal(observed.pathInt, bits: 3 * (observed.depth - commonDepth))
        if a != b { throw GobboError("the two STAMPs are in different Gobbo Voxels") }
        guard let forecast = parsePoint(estamp.point), let actual = parsePoint(observed.point) else {
            throw GobboError("only numeric Points can be scored")
        }
        let error = actual - forecast
        let sigmas = [estamp.pointError, observed.pointError].compactMap { $0 }
        let combined: Double? = sigmas.isEmpty ? nil : sigmas.map { $0 * $0 }.reduce(0, +).squareRoot()
        var z: Double? = nil
        var within: Bool? = nil
        if let c = combined {
            if c != 0 { z = error / c }
            within = abs(error) <= c
        }
        let leadS = Double(estamp.temporalMs - (estamp.issuedAtMs ?? estamp.createdAtMs)) / 1000
        let unit = eu.isEmpty ? ou : eu
        let u = unit.isEmpty ? "" : " " + unit
        let verdict: String
        switch within {
        case .some(true): verdict = "within its ±"
        case .some(false): verdict = "outside its ±"
        case .none: verdict = "with no stated ±"
        }
        let sentence = "\(estamp.source)'s forecast of \(estamp.assignment)'s \(estamp.metric) was "
            + "\(try jsNumberString(forecast))\(u); \(observed.source) observed \(try jsNumberString(actual))\(u), "
            + "an error of \(try jsNumberString(error))\(u), \(verdict), \(try jsNumberString(leadS)) s ahead."
        return EStampScore(
            estampId: estamp.stampId, stampId: observed.stampId, error: error, absError: abs(error),
            leadTimeS: leadS, combinedSigma: combined, z: z, withinError: within,
            commonPathInt: a, commonDepth: commonDepth, sentence: sentence
        )
    }
}
