// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

import Foundation
import XCTest

@testable import Gobbo

/// Runs the shared conformance pack in ../conformance.
final class ConformanceTests: XCTestCase {
    typealias Obj = [String: Any]

    func pack(_ name: String) throws -> Obj {
        let url = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent().deletingLastPathComponent()
            .deletingLastPathComponent().deletingLastPathComponent()
            .appendingPathComponent("conformance").appendingPathComponent(name)
        let json = try JSONSerialization.jsonObject(with: Data(contentsOf: url))
        return try XCTUnwrap(json as? Obj)
    }

    func objs(_ v: Any?) -> [Obj] { (v as? [Obj]) ?? [] }
    func str(_ o: Obj, _ k: String) -> String? { o[k] as? String }
    func num(_ o: Obj, _ k: String) -> Double? { (o[k] as? NSNumber)?.doubleValue }
    func int(_ o: Obj, _ k: String) -> Int64 { (o[k] as? NSNumber)?.int64Value ?? 0 }

    func canonical(_ o: Obj) -> CanonicalStampInput {
        CanonicalStampInput(
            pathOct: str(o, "pathOct"), pathInt: str(o, "pathInt") ?? "", depth: int(o, "depth"),
            temporalMs: int(o, "temporalMs"), assignment: str(o, "assignment") ?? "",
            metric: str(o, "metric") ?? "", point: str(o, "point") ?? "",
            pointValue: str(o, "pointValue"), lat: num(o, "lat"), lon: num(o, "lon"),
            alt: num(o, "alt"), source: str(o, "source") ?? "", createdAtMs: int(o, "createdAtMs"))
    }

    func testSha256KnownAnswer() {
        XCTAssertEqual(
            SHA256.hex(Array("abc".utf8)),
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
    }

    func testStampCanonicalV2() throws {
        let p = try pack("stamp-canonical-v2-vectors.json")
        let cases = objs(p["cases"])
        XCTAssertFalse(cases.isEmpty)
        for c in cases {
            let input = canonical(c["input"] as! Obj)
            XCTAssertEqual(try Gobbo.toCanonicalStringV2(input), str(c, "canonical"))
            XCTAssertEqual(try Gobbo.stampIdV2(input), str(c, "stampId"))
        }
        for c in objs(p["nfcPairs"]) {
            let a = try Gobbo.stampIdV2(canonical(c["inputNfc"] as! Obj))
            XCTAssertEqual(a, try Gobbo.stampIdV2(canonical(c["inputNfd"] as! Obj)))
            XCTAssertEqual(a, str(c, "stampId"))
        }
        for c in objs(p["rejected"]) {
            XCTAssertThrowsError(try Gobbo.toCanonicalStringV2(canonical(c["input"] as! Obj)))
        }
        for c in objs(p["jsNumberString"]) {
            let x = try XCTUnwrap(Double(str(c, "valueRepr") ?? ""))
            XCTAssertEqual(try Gobbo.jsNumberString(x), str(c, "expected"))
        }
    }

    func sentence(_ o: Obj) throws -> SentenceInput {
        let tense: Tense
        switch str(o, "tense") {
        case nil, "present": tense = .present
        case "future": tense = .future
        default: throw GobboError("bad tense")
        }
        return SentenceInput(
            pathOct: str(o, "pathOct"), pathInt: str(o, "pathInt"), depth: int(o, "depth"),
            time: str(o, "time") ?? "", assignment: str(o, "assignment") ?? "",
            metric: str(o, "metric") ?? "", point: str(o, "point") ?? "",
            pointUnit: str(o, "pointUnit"), pointError: num(o, "pointError"),
            source: str(o, "source"), tense: tense, issuedAt: str(o, "issuedAt"))
    }

    func testStampSentence() throws {
        let p = try pack("stamp-sentence-vectors.json")
        let cases = objs(p["cases"])
        XCTAssertFalse(cases.isEmpty)
        for c in cases {
            XCTAssertEqual(
                try Gobbo.buildStampSentence(try sentence(c["input"] as! Obj)), str(c, "sentence"))
        }
        for c in objs(p["rejected"]) {
            XCTAssertThrowsError(try Gobbo.buildStampSentence(try sentence(c["input"] as! Obj)))
        }
    }

    func scorable(_ o: Obj) -> ScorableStamp {
        ScorableStamp(
            stampId: str(o, "stampId") ?? "", pathInt: str(o, "pathInt") ?? "",
            depth: Int(int(o, "depth")), temporalMs: int(o, "temporalMs"),
            assignment: str(o, "assignment") ?? "", metric: str(o, "metric") ?? "",
            point: str(o, "point") ?? "", pointUnit: str(o, "pointUnit"),
            pointError: num(o, "pointError"), source: str(o, "source") ?? "",
            createdAtMs: int(o, "createdAtMs"),
            issuedAtMs: (o["issuedAtMs"] as? NSNumber)?.int64Value,
            factKind: str(o, "factKind") ?? "")
    }

    func testEStampScore() throws {
        let p = try pack("estamp-score-vectors.json")
        let cases = objs(p["cases"])
        XCTAssertFalse(cases.isEmpty)
        func f(_ x: Double?) throws -> String? { try x.map { try Gobbo.jsNumberString($0) } }
        for c in cases {
            let name = str(c, "name") ?? ""
            let r = try Gobbo.scoreEStamp(
                scorable(c["estamp"] as! Obj), scorable(c["observed"] as! Obj),
                timeToleranceMs: int(c, "timeToleranceMs"))
            let e = c["expected"] as! Obj
            XCTAssertEqual(try f(r.error), str(e, "error"), name)
            XCTAssertEqual(try f(r.absError), str(e, "absError"), name)
            XCTAssertEqual(try f(r.leadTimeS), str(e, "leadTimeS"), name)
            XCTAssertEqual(try f(r.combinedSigma), str(e, "combinedSigma"), name)
            XCTAssertEqual(try f(r.z), str(e, "z"), name)
            XCTAssertEqual(r.withinError, e["withinError"] as? Bool, name)
            XCTAssertEqual(r.commonPathInt, str(e, "commonPathInt"), name)
            XCTAssertEqual(Int64(r.commonDepth), int(e, "commonDepth"), name)
            XCTAssertEqual(r.sentence, str(e, "sentence"), name)
        }
        for c in objs(p["rejected"]) {
            XCTAssertThrowsError(
                try Gobbo.scoreEStamp(
                    scorable(c["estamp"] as! Obj), scorable(c["observed"] as! Obj),
                    timeToleranceMs: int(c, "timeToleranceMs")))
        }
    }
}
