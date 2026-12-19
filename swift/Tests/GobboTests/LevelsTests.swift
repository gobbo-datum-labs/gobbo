// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

import Foundation
import XCTest

@testable import Gobbo

/// The level table (spec/LEVELS.md) against ../conformance/level-table-vectors.json.
final class LevelsTests: XCTestCase {
    typealias Obj = [String: Any]

    func pack() throws -> Obj {
        let url = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent().deletingLastPathComponent()
            .deletingLastPathComponent().deletingLastPathComponent()
            .appendingPathComponent("conformance").appendingPathComponent("level-table-vectors.json")
        let json = try JSONDecoder().decode(DatumConformanceTests.JSONValue.self, from: Data(contentsOf: url))
        return try XCTUnwrap(json.any as? Obj)
    }

    func int(_ o: Obj, _ k: String) -> Int { Int((o[k] as? Double) ?? -1) }
    func str(_ o: Obj, _ k: String) -> String { (o[k] as? String) ?? "\u{0}missing" }

    func check(_ got: LevelRow, _ c: Obj) {
        XCTAssertEqual(got.level, int(c, "level"))
        XCTAssertEqual(got.edgePm.description, str(c, "edgePm"), "level \(got.level)")
        XCTAssertEqual(got.dmsUnit, str(c, "dmsUnit"), "level \(got.level)")
        XCTAssertEqual(got.dmsDecimals, int(c, "dmsDecimals"), "level \(got.level)")
        XCTAssertEqual(got.dmUnit, str(c, "dmUnit"), "level \(got.level)")
        XCTAssertEqual(got.dmDecimals, int(c, "dmDecimals"), "level \(got.level)")
        XCTAssertEqual(got.ddDecimals, int(c, "ddDecimals"), "level \(got.level)")
        XCTAssertEqual(got.heightDecimals, int(c, "heightDecimals"), "level \(got.level)")
    }

    func testEveryRow() throws {
        let p = try pack()
        XCTAssertEqual(Levels.degreePm.description, str(p, "degreePm"))
        let rows = ((p["rows"] as? [Any]) ?? []).compactMap { $0 as? Obj }
        let table = Levels.table()
        XCTAssertEqual(rows.count, 61)
        XCTAssertEqual(table.count, 61)
        for (i, c) in rows.enumerated() {
            check(try Levels.row(int(c, "level")), c)
            check(table[i], c)
        }
    }

    func testRefused() throws {
        let p = try pack()
        let levels = ((p["refused"] as? [Any]) ?? []).compactMap { $0 as? Double }
        XCTAssertEqual(levels.count, 3)
        for level in levels {
            XCTAssertThrowsError(try Levels.row(Int(level)), "level \(level)")
        }
    }
}
