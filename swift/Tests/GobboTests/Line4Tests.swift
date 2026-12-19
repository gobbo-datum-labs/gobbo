// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

import Foundation
import XCTest

@testable import Gobbo

/// The size line (spec/STAMP_LINE_4.md) against ../conformance/stamp-line-4-vectors.json.
final class Line4Tests: XCTestCase {
    typealias Obj = [String: Any]

    func pack() throws -> Obj {
        let url = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent().deletingLastPathComponent()
            .deletingLastPathComponent().deletingLastPathComponent()
            .appendingPathComponent("conformance").appendingPathComponent("stamp-line-4-vectors.json")
        let json = try JSONDecoder().decode(DatumConformanceTests.JSONValue.self, from: Data(contentsOf: url))
        return try XCTUnwrap(json.any as? Obj)
    }

    func objs(_ v: Any?) -> [Obj] { ((v as? [Any]) ?? []).compactMap { $0 as? Obj } }
    func strs(_ v: Any?) -> [String] { ((v as? [Any]) ?? []).compactMap { $0 as? String } }
    func str(_ o: Obj, _ k: String) -> String? { o[k] as? String }
    func f(_ o: Obj, _ k: String) -> Double? { str(o, k).flatMap { UInt64($0, radix: 16) }.map(Double.init(bitPattern:)) }
    func big(_ o: Obj, _ k: String) -> GobboInt { GobboInt(str(o, k) ?? "") ?? GobboInt(-1) }
    func int(_ o: Obj, _ k: String) -> Int64 { Int64((o[k] as? Double) ?? -1) }
    func refused(_ o: Obj) -> Bool { (o["refused"] as? Bool) ?? false }
    func bits(_ v: Double?) -> String? {
        v.map { String(repeating: "0", count: 16 - String($0.bitPattern, radix: 16).count) + String($0.bitPattern, radix: 16) }
    }
    /// Text compared by its bytes, not by what Swift treats as equal text.
    func bytes(_ s: String?) -> [UInt8] { Array((s ?? "\u{0}missing").utf8) }
    func vectorSha(_ vector: [Double]) -> String {
        var vb: [UInt8] = []
        for v in vector {
            let u = v.bitPattern
            for k in 0..<8 { vb.append(UInt8(truncatingIfNeeded: u >> UInt64(56 - 8 * k))) }
        }
        return SHA256.hex(vb)
    }

    func testDecimalAndSize() throws {
        let p = try pack()
        XCTAssertEqual(str(p, "versionLine"), Line4.stampLine4)
        XCTAssertEqual(str(p, "factLine"), Line4.factLine2)
        XCTAssertEqual(str(p, "vectorLine"), Line4.vectorLine2)
        let cases = objs(p["decimal"])
        XCTAssertGreaterThan(cases.count, 500)
        for c in cases {
            let text = str(c, "text") ?? ""
            if refused(c) {
                XCTAssertThrowsError(try Line4.decimalFx(text), "\(c)")
            } else {
                let fx = try Line4.decimalFx(text)
                XCTAssertEqual(fx.description, str(c, "fx"), "\(c)")
                XCTAssertEqual(bits(Line4.float64FromFx(fx)), str(c, "float"), "\(c)")
            }
        }
        let sizes = objs(p["size"])
        XCTAssertGreaterThan(sizes.count, 100)
        for c in sizes {
            XCTAssertEqual(Int64(try Line4.sizeDepth(big(c, "rPm"))), int(c, "depth"), "\(c)")
        }
    }

    func testVoxels() throws {
        let p = try pack()
        let numbers = objs(p["voxelNumbers"])
        XCTAssertGreaterThan(numbers.count, 500)
        for c in numbers {
            let run = {
                try Line4.voxelForError(
                    lat: self.f(c, "lat") ?? .nan, lon: self.f(c, "lon") ?? .nan, alt: self.f(c, "alt"),
                    errorM: self.f(c, "error"))
            }
            if refused(c) {
                XCTAssertThrowsError(try run(), "\(c)")
            } else {
                let v = try run()
                XCTAssertEqual(v.pathInt.description, str(c, "pathInt"), "\(c)")
                XCTAssertEqual(Int64(v.depth), int(c, "depth"), "\(c)")
            }
        }
        let letters = objs(p["voxelText"])
        XCTAssertGreaterThan(letters.count, 500)
        for c in letters {
            let run = {
                try Line4.voxelForText(
                    lat: self.str(c, "lat") ?? "", lon: self.str(c, "lon") ?? "", alt: self.str(c, "alt"),
                    error: self.str(c, "error"))
            }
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
        let p = try pack()
        let cells = objs(p["time"])
        XCTAssertGreaterThan(cells.count, 200)
        for c in cells {
            let text = str(c, "text") ?? ""
            if refused(c) {
                XCTAssertThrowsError(try Line4.timeCell(text), "\(c)")
            } else {
                let t = try Line4.timeCell(text)
                XCTAssertEqual(bytes(t.text), bytes(str(c, "canonical")), "\(c)")
                XCTAssertEqual(Int64(t.level), int(c, "level"), "\(c)")
                XCTAssertEqual(t.startFs.description, str(c, "startFs"), "\(c)")
                XCTAssertEqual(t.endFs.description, str(c, "endFs"), "\(c)")
            }
        }
        for c in objs(p["unix"]) {
            let run = { try Line4.timeCellFromUnix(self.big(c, "count"), unit: self.str(c, "unit") ?? "") }
            if refused(c) {
                XCTAssertThrowsError(try run(), "\(c)")
            } else {
                XCTAssertEqual(bytes(try run().text), bytes(str(c, "text")), "\(c)")
            }
        }
        for c in objs(p["timeContains"]) {
            XCTAssertEqual(try Line4.timeContains(str(c, "a") ?? "", str(c, "b") ?? ""), c["contains"] as? Bool, "\(c)")
        }
    }

    func testStamps() throws {
        let cases = objs(try pack()["stamps"])
        XCTAssertGreaterThan(cases.count, 300)
        for c in cases {
            let i = (c["input"] as? Obj) ?? [:]
            guard let cr = Int64(str(i, "createdAtMs") ?? "") else {
                XCTAssertTrue(refused(c))
                continue
            }
            let s = Stamp4(
                pathInt: big(i, "pathInt"), depth: int(i, "depth"), temporal: str(i, "temporal") ?? "",
                assignment: str(i, "assignment") ?? "", metric: str(i, "metric") ?? "", point: str(i, "point") ?? "",
                source: str(i, "source") ?? "", createdAtMs: cr, factKind: str(i, "factKind") ?? "",
                positionError: f(i, "positionError"), pointValue: str(i, "pointValue"),
                lat: f(i, "lat"), lon: f(i, "lon"), alt: f(i, "alt"),
                latText: str(i, "latText"), lonText: str(i, "lonText"), altText: str(i, "altText"),
                pointError: f(i, "pointError"))
            if refused(c) {
                XCTAssertThrowsError(try Line4.stampId(s), "\(c)")
                XCTAssertThrowsError(try Line4.stampVector(s), "\(c)")
            } else {
                XCTAssertEqual(bytes(try Line4.canonicalString(s)), bytes(str(c, "canonical")), "\(c)")
                XCTAssertEqual(try Line4.stampId(s), str(c, "stampId"))
                XCTAssertEqual(bytes(try Line4.factCanonicalString(s)), bytes(str(c, "factCanonical")))
                XCTAssertEqual(try Line4.factId(s), str(c, "factId"))
                XCTAssertEqual(vectorSha(try Line4.stampVector(s)), str(c, "vectorSha256"), "\(c)")
            }
        }
    }

    func testRecords() throws {
        let cases = objs(try pack()["records"])
        XCTAssertGreaterThan(cases.count, 150)
        for c in cases {
            let i = (c["input"] as? Obj) ?? [:]
            let run = {
                try Line4.makeRecord(RecordInput4(
                    time: self.str(i, "time") ?? "", assignment: self.str(i, "assignment") ?? "",
                    metric: self.str(i, "metric") ?? "", point: self.str(i, "point") ?? "",
                    source: self.str(i, "source") ?? "", createdAtMs: Int64(self.str(i, "createdAtMs") ?? "") ?? -1,
                    factKind: self.str(i, "factKind") ?? "",
                    lat: self.f(i, "lat"), lon: self.f(i, "lon"), alt: self.f(i, "alt"),
                    latText: self.str(i, "latText"), lonText: self.str(i, "lonText"), altText: self.str(i, "altText"),
                    positionError: self.f(i, "positionError"), positionErrorText: self.str(i, "positionErrorText"),
                    pointError: self.f(i, "pointError"), pointValue: self.str(i, "pointValue")))
            }
            if refused(c) {
                XCTAssertThrowsError(try run(), "\(c)")
                continue
            }
            let r = try run()
            let s = r.stamp
            let w = (c["record"] as? Obj) ?? [:]
            XCTAssertEqual(s.pathInt.description, str(w, "pathInt"), "\(c)")
            XCTAssertEqual(s.depth, int(w, "depth"), "\(c)")
            XCTAssertEqual(bytes(s.temporal), bytes(str(w, "temporal")), "\(c)")
            XCTAssertEqual(bits(s.lat), str(w, "lat"), "\(c)")
            XCTAssertEqual(bits(s.lon), str(w, "lon"), "\(c)")
            XCTAssertEqual(bits(s.alt), str(w, "alt"), "\(c)")
            XCTAssertEqual(bits(s.positionError), str(w, "positionError"), "\(c)")
            XCTAssertEqual(r.stampId, str(w, "stampId"), "\(c)")
            XCTAssertEqual(r.factId, str(w, "factId"), "\(c)")
            XCTAssertEqual(r.address, str(w, "address"), "\(c)")
            XCTAssertEqual(vectorSha(try Line4.stampVector(s)), str(w, "vectorSha256"), "\(c)")
        }
    }

    func testCompareAndTables() throws {
        let p = try pack()
        let compares = objs(p["compare"])
        XCTAssertGreaterThan(compares.count, 300)
        for c in compares {
            let got = try Line4.compareVoxels(big(c, "pathA"), int(c, "depthA"), big(c, "pathB"), int(c, "depthB"))
            XCTAssertEqual(got.relation, str(c, "relation"), "\(c)")
            XCTAssertEqual(got.centrePm.description, str(c, "centrePm"), "\(c)")
            XCTAssertEqual(got.edgeAPm.description, str(c, "edgeAPm"), "\(c)")
            XCTAssertEqual(got.edgeBPm.description, str(c, "edgeBPm"), "\(c)")
        }
        let tables = objs(p["tables"])
        XCTAssertGreaterThan(tables.count, 10)
        for c in tables {
            let rows = ((c["rows"] as? [Any]) ?? []).map { strs($0) }
            let roles = TableRoles(
                lat: str(c, "lat") ?? "", lon: str(c, "lon") ?? "", time: str(c, "time") ?? "",
                assignment: str(c, "assignment") ?? "", source: str(c, "source") ?? "",
                createdAtMs: Int64(str(c, "createdAtMs") ?? "") ?? -1, factKind: str(c, "factKind") ?? "",
                height: str(c, "height"), error: str(c, "error"),
                metrics: (c["metrics"] as? [Any]).map { strs($0) })
            let run = { try Line4.recordsFromTable(header: self.strs(c["header"]), rows: rows, roles: roles) }
            if refused(c) {
                XCTAssertThrowsError(try run(), "\(c)")
                continue
            }
            let t = try run()
            XCTAssertEqual(t.records.map(\.stampId), strs(c["stampIds"]), "\(c)")
            XCTAssertEqual(t.records.map(\.factId), strs(c["factIds"]), "\(c)")
            XCTAssertEqual(t.records.map(\.address), strs(c["addresses"]), "\(c)")
            let want = ((c["refusedRows"] as? [Any]) ?? []).compactMap { $0 as? Double }.map { Int($0) }
            XCTAssertEqual(t.refused.map(\.row), want, "\(c)")
        }
    }

    func testLettersAreKeptAsWritten() throws {
        func record(_ point: String) throws -> Record4 {
            try Line4.makeRecord(RecordInput4(
                time: "2026-12-19", assignment: "guam-1", metric: "code", point: point, source: "sheet.csv",
                createdAtMs: 1_797_638_400_000, factKind: "label", latText: "13.4443", lonText: "144.7937"))
        }
        let points = ["007", "7", "07", "7.0", "+7", " 7", "7e0", "caf\u{e9}", "cafe\u{301}"]
        XCTAssertEqual(Set(try points.map { try record($0).factId }).count, 9)
        XCTAssertEqual(bytes(try record("007").stamp.point), bytes("007"))
        XCTAssertEqual(bytes(try record("cafe\u{301}").stamp.point), [99, 97, 102, 101, 0xCC, 0x81])
        XCTAssertThrowsError(try record("a\u{9}b"))
        // Two headers that only look alike are two columns.
        let t = try Line4.recordsFromTable(
            header: ["lat", "lon", "time", "who", "caf\u{e9}", "cafe\u{301}"],
            rows: [["13.4443", "144.7937", "2026", "guam-1", "1", "2"]],
            roles: TableRoles(
                lat: "lat", lon: "lon", time: "time", assignment: "who", source: "sheet.csv",
                createdAtMs: 1_797_638_400_000, factKind: "label"))
        XCTAssertEqual(t.records.count, 2)
        XCTAssertNotEqual(t.records[0].factId, t.records[1].factId)
    }
}
