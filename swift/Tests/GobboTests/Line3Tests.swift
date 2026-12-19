// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

import Foundation
import XCTest

@testable import Gobbo

/// The exactitude line (spec/STAMP_LINE_3.md) against ../conformance/stamp-line-3-vectors.json.
final class Line3Tests: XCTestCase {
    typealias Obj = [String: Any]

    func pack() throws -> Obj {
        let url = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent().deletingLastPathComponent()
            .deletingLastPathComponent().deletingLastPathComponent()
            .appendingPathComponent("conformance").appendingPathComponent("stamp-line-3-vectors.json")
        let json = try JSONDecoder().decode(DatumConformanceTests.JSONValue.self, from: Data(contentsOf: url))
        return try XCTUnwrap(json.any as? Obj)
    }

    func objs(_ v: Any?) -> [Obj] { ((v as? [Any]) ?? []).compactMap { $0 as? Obj } }
    func str(_ o: Obj, _ k: String) -> String? { o[k] as? String }
    func f(_ o: Obj, _ k: String) -> Double? { str(o, k).flatMap { UInt64($0, radix: 16) }.map(Double.init(bitPattern:)) }
    func big(_ o: Obj, _ k: String) -> GobboInt { GobboInt(str(o, k) ?? "") ?? GobboInt(-1) }
    func int(_ o: Obj, _ k: String) -> Int64 { Int64((o[k] as? Double) ?? -1) }
    func refused(_ o: Obj) -> Bool { (o["refused"] as? Bool) ?? false }
    /// Text compared by its bytes, not by what Swift treats as equal text.
    func bytes(_ s: String?) -> [UInt8] { Array((s ?? "\u{0}missing").utf8) }

    func testContainment() throws {
        let p = try pack()
        XCTAssertEqual(str(p, "versionLine"), Line3.stampLine3)
        XCTAssertEqual(str(p, "factLine"), Line3.factLine1)
        let cases = objs(p["containment"])
        XCTAssertGreaterThanOrEqual(cases.count, 1000)
        for c in cases {
            let run = { try Line3.voxelForError(lat: self.f(c, "lat") ?? .nan, lon: self.f(c, "lon") ?? .nan, alt: self.f(c, "alt") ?? .nan, errorM: self.f(c, "error")) }
            if refused(c) {
                XCTAssertThrowsError(try run(), "\(c)")
            } else {
                let v = try run()
                XCTAssertEqual(v.pathInt.description, str(c, "pathInt"), "\(c)")
                XCTAssertEqual(Int64(v.depth), int(c, "depth"), "\(c)")
            }
        }
    }

    func testTime() throws {
        for c in objs(try pack()["time"]) {
            let text = str(c, "text") ?? ""
            if refused(c) {
                XCTAssertThrowsError(try Line3.timeMsFromText(text), "\(c)")
            } else {
                XCTAssertEqual(String(try Line3.timeMsFromText(text)), str(c, "ms"), "\(c)")
            }
        }
    }

    func testStamps() throws {
        let cases = objs(try pack()["stamps"])
        XCTAssertGreaterThanOrEqual(cases.count, 400)
        for c in cases {
            let i = (c["input"] as? Obj) ?? [:]
            guard let tm = Int64(str(i, "temporalMs") ?? ""), let cr = Int64(str(i, "createdAtMs") ?? "") else {
                XCTAssertTrue(refused(c))
                continue
            }
            let s = Stamp3(
                pathInt: big(i, "pathInt"), depth: int(i, "depth"), temporalMs: tm,
                assignment: str(i, "assignment") ?? "", metric: str(i, "metric") ?? "", point: str(i, "point") ?? "",
                source: str(i, "source") ?? "", createdAtMs: cr, factKind: str(i, "factKind") ?? "",
                positionError: f(i, "positionError"), pointValue: str(i, "pointValue"),
                lat: f(i, "lat"), lon: f(i, "lon"), alt: f(i, "alt"),
                latText: str(i, "latText"), lonText: str(i, "lonText"), altText: str(i, "altText"),
                pointError: f(i, "pointError"))
            if refused(c) {
                XCTAssertThrowsError(try Line3.stampId(s), "\(c)")
            } else {
                XCTAssertEqual(bytes(try Line3.canonicalString(s)), bytes(str(c, "canonical")), "\(c)")
                XCTAssertEqual(try Line3.stampId(s), str(c, "stampId"))
                XCTAssertEqual(bytes(try Line3.factCanonicalString(s)), bytes(str(c, "factCanonical")))
                XCTAssertEqual(try Line3.factId(s), str(c, "factId"))
                var vb: [UInt8] = []
                for v in try Line3.stampVector(s) {
                    let u = v.bitPattern
                    for k in 0..<8 { vb.append(UInt8(truncatingIfNeeded: u >> UInt64(56 - 8 * k))) }
                }
                XCTAssertEqual(SHA256.hex(vb), str(c, "vectorSha256"))
            }
        }
    }

    func testAddressesAndContains() throws {
        let p = try pack()
        let a = (p["addresses"] as? Obj) ?? [:]
        for c in objs(a["valid"]) {
            XCTAssertEqual(try Line3.formatAddress(big(c, "pathInt"), depth: int(c, "depth")), str(c, "text"))
            let v = try Line3.parseAddress(str(c, "text") ?? "")
            XCTAssertEqual(v.pathInt.description, str(c, "pathInt"))
            XCTAssertEqual(Int64(v.depth), int(c, "depth"))
        }
        let invalid = (a["invalid"] as? [Any]) ?? []
        XCTAssertGreaterThan(invalid.count, 10)
        for t in invalid {
            XCTAssertThrowsError(try Line3.parseAddress((t as? String) ?? ""), "\(t)")
        }
        for c in objs(p["contains"]) {
            XCTAssertEqual(
                try Line3.voxelContains(big(c, "pathA"), int(c, "depthA"), big(c, "pathB"), int(c, "depthB")),
                c["contains"] as? Bool)
        }
    }
}
