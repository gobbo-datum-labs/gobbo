// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

import Foundation
import XCTest

@testable import Gobbo

/// Directions by whole numbers (spec/DIRECTIONS.md) against ../conformance/direction-vectors.json.
final class DirectionsTests: XCTestCase {
    typealias Obj = [String: Any]

    static let pack: Obj = {
        let url = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent().deletingLastPathComponent()
            .deletingLastPathComponent().deletingLastPathComponent()
            .appendingPathComponent("conformance").appendingPathComponent("direction-vectors.json")
        let json = try! JSONDecoder().decode(DatumConformanceTests.JSONValue.self, from: Data(contentsOf: url))
        return (json.any as? Obj) ?? [:]
    }()

    func str(_ o: Obj, _ k: String) -> String { (o[k] as? String) ?? "\u{0}missing" }
    func big(_ o: Obj, _ k: String) -> GobboInt { GobboInt(str(o, k)) ?? GobboInt(-1) }
    func texts(_ o: Obj, _ k: String) -> [String] { ((o[k] as? [Any]) ?? []).compactMap { $0 as? String } }
    func three(_ o: Obj, _ k: String) -> [GobboInt] { texts(o, k).compactMap { GobboInt($0) } }
    func bits(_ o: Obj, _ k: String) -> Double? {
        guard let s = o[k] as? String, let v = UInt64(s, radix: 16) else { return nil }
        return Double(bitPattern: v)
    }
    func out(_ v: [GobboInt]) -> [String] { v.map(\.description) }

    /// Every case of a section: the stated answer, or a refusal with nothing in its place.
    func check(_ section: String, _ want: (Obj) -> [String], _ run: (Obj) throws -> [String]) {
        let cases = ((Self.pack[section] as? [Any]) ?? []).compactMap { $0 as? Obj }
        XCTAssertFalse(cases.isEmpty, section)
        for c in cases {
            if (c["refused"] as? Bool) == true {
                XCTAssertThrowsError(try run(c), "\(section) \(c)") { XCTAssertTrue($0 is GobboError) }
            } else {
                XCTAssertEqual(try run(c), want(c), "\(section) \(c)")
            }
        }
    }

    func testUnits() {
        XCTAssertEqual(Directions.one.description, str(Self.pack, "one"))
        XCTAssertEqual(Directions.degree.description, str(Self.pack, "degree"))
        XCTAssertEqual(Directions.maxPointPm.description, str(Self.pack, "maxPointPm"))
        XCTAssertEqual(Directions.maxLengthPm.description, str(Self.pack, "maxLengthPm"))
    }

    func testPoints() {
        check("voxelPoints", { self.texts($0, "point") }) { c in
            self.out(try Directions.pointOfVoxel(self.big(c, "pathInt"), depth: Int((c["depth"] as? Double) ?? -1)))
        }
        check("positionPoints", { self.texts($0, "point") }) { c in
            self.out(try Directions.pointOfPosition(
                lat: try XCTUnwrap(self.bits(c, "lat")), lon: try XCTUnwrap(self.bits(c, "lon")), alt: self.bits(c, "alt")))
        }
    }

    func testK() {
        check("k", { [self.str($0, "k")] }) { c in [try Directions.ellipsoidK(self.three(c, "point")).description] }
    }

    func testFrames() {
        check("frames", { self.texts($0, "north") + self.texts($0, "east") + self.texts($0, "down") }) { c in
            let f = try Directions.frame(self.three(c, "point"), self.str(c, "kind"))
            return self.out(f.north + f.east + f.down)
        }
    }

    func testNorthEastDown() {
        check("toNed", { self.texts($0, "ned") }) { c in
            self.out(try Directions.toNed(self.three(c, "point"), self.three(c, "delta"), self.str(c, "kind")))
        }
        check("fromNed", { self.texts($0, "delta") }) { c in
            self.out(try Directions.fromNed(self.three(c, "point"), self.three(c, "ned"), self.str(c, "kind")))
        }
    }

    func testAngles() {
        check("azimuthTilt", { [self.str($0, "azimuth"), self.str($0, "tilt"), self.str($0, "distance")] }) { c in
            self.out(try Directions.azimuthTilt(self.three(c, "delta")))
        }
        check("fromAzimuthTilt", { self.texts($0, "delta") }) { c in
            self.out(try Directions.fromAzimuthTilt(self.big(c, "azimuth"), self.big(c, "tilt"), self.big(c, "distance")))
        }
        check("headingPitch", { [self.str($0, "heading"), self.str($0, "pitch"), self.str($0, "distance")] }) { c in
            self.out(try Directions.headingPitch(self.three(c, "ned")))
        }
        check("fromHeadingPitch", { self.texts($0, "ned") }) { c in
            self.out(try Directions.fromHeadingPitch(self.big(c, "heading"), self.big(c, "pitch"), self.big(c, "distance")))
        }
    }

    func testHeadingAndGobbo() {
        check("headingToGobbo", { [self.str($0, "azimuth"), self.str($0, "tilt")] }) { c in
            self.out(try Directions.headingToGobbo(
                self.three(c, "point"), self.big(c, "heading"), self.big(c, "pitch"), self.str(c, "kind")))
        }
        check("gobboToHeading", { [self.str($0, "heading"), self.str($0, "pitch")] }) { c in
            self.out(try Directions.gobboToHeading(
                self.three(c, "point"), self.big(c, "azimuth"), self.big(c, "tilt"), self.str(c, "kind")))
        }
    }
}
