// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

import Foundation
import XCTest

@testable import Gobbo

/// The STAMP vector (spec/STAMP_VECTOR.md) against ../conformance/stamp-vector-vectors.json.
final class StampVectorTests: XCTestCase {
    typealias Obj = [String: Any]

    func pack() throws -> Obj {
        let url = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent().deletingLastPathComponent()
            .deletingLastPathComponent().deletingLastPathComponent()
            .appendingPathComponent("conformance").appendingPathComponent("stamp-vector-vectors.json")
        // JSONDecoder reads every float64 exactly (see DatumConformanceTests).
        let json = try JSONDecoder().decode(DatumConformanceTests.JSONValue.self, from: Data(contentsOf: url))
        return try XCTUnwrap(json.any as? Obj)
    }

    func objs(_ v: Any?) -> [Obj] { ((v as? [Any]) ?? []).compactMap { $0 as? Obj } }
    func str(_ o: Obj, _ k: String) -> String? { o[k] as? String }
    func num(_ o: Obj, _ k: String) -> Double? { o[k] as? Double }

    func input(_ v: Any?) -> StampVectorInput {
        let o = (v as? Obj) ?? [:]
        return StampVectorInput(
            pathInt: str(o, "pathInt") ?? "", depth: Int64(num(o, "depth") ?? -1),
            temporal: str(o, "temporal") ?? "", assignment: str(o, "assignment") ?? "",
            metric: str(o, "metric") ?? "", point: str(o, "point") ?? "", pointValue: str(o, "pointValue"),
            lat: num(o, "lat"), lon: num(o, "lon"), alt: num(o, "alt"), source: str(o, "source"),
            createdAtMs: Int64(num(o, "createdAt") ?? -1), pointUnit: str(o, "pointUnit"),
            pointError: num(o, "pointError"), positionErrorM: num(o, "positionErrorM"),
            factKind: str(o, "factKind") ?? "")
    }

    func bits(_ v: [Double]) -> [UInt64] { v.map(\.bitPattern) }
    func bits(_ v: Any?) -> [UInt64] { ((v as? [Any]) ?? []).map { (($0 as? Double) ?? .nan).bitPattern } }

    func testStampVector() throws {
        let p = try pack()
        XCTAssertEqual(str(p, "version"), StampVector.version)
        XCTAssertEqual(Int(num(p, "length") ?? 0), StampVector.length)
        let cases = objs(p["cases"])
        XCTAssertGreaterThanOrEqual(cases.count, 40)
        for c in cases {
            XCTAssertEqual(bits(try StampVector.build(input(c["input"]))), bits(c["vector"]), str(c, "name") ?? "")
        }
        for c in objs(p["nfcPairs"]) {
            XCTAssertEqual(bits(try StampVector.build(input(c["inputNfc"]))), bits(c["vector"]))
            XCTAssertEqual(bits(try StampVector.build(input(c["inputNfd"]))), bits(c["vector"]))
        }
        for c in objs(p["rejected"]) {
            XCTAssertThrowsError(try StampVector.build(input(c["input"])), str(c, "name") ?? "")
        }
    }
}
