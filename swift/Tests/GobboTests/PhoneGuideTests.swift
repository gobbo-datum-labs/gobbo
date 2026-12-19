// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

import Foundation
import XCTest

@testable import Gobbo

/// The record of docs/PHONES.md, made the way its iPhone example makes it.
/// Core Location is not needed here: the values stand in for what
/// `CLLocation` and `CLHeading` give.
final class PhoneGuideTests: XCTestCase {
    /// What the phone states. A nil height or error was not stated.
    struct Reading {
        var latitude = 13.4443
        var longitude = 144.7937
        var ellipsoidalAltitude: Double? = 85
        var horizontalAccuracy: Double? = 5
        var factMs: Int64 = 1_797_675_617_123
        var trueHeading = 271.5
        var headingAccuracy = 3.0
    }

    func headingRecord(_ r: Reading) throws -> Record4 {
        try Line4.makeRecord(RecordInput4(
            time: try Line4.timeCellFromUnix(GobboInt(r.factMs), unit: "ms").text,
            assignment: "phone:demo-1",
            metric: "true_heading_deg",
            point: try Gobbo.jsNumberString(r.trueHeading),
            source: "phone-guide",
            createdAtMs: r.factMs + 500,
            factKind: "raw_measurement",
            lat: r.latitude,
            lon: r.longitude,
            alt: r.ellipsoidalAltitude,
            positionError: r.horizontalAccuracy,
            pointError: r.headingAccuracy))
    }

    func testTheRecordOfTheGuide() throws {
        let record = try headingRecord(Reading())
        XCTAssertEqual(record.stamp.temporal, "2026-12-19T10:20:17.123")
        XCTAssertEqual(record.stamp.point, "271.5")
        XCTAssertEqual(record.address, "gv1:26:134924688922145116500449:50")
        XCTAssertEqual(record.stampId, "44a1cebbc18b0f8a416fdfdd04b65ae9b05286a3473700cd91b666b537c7b0ad")
        XCTAssertEqual(record.factId, "d089e1da89f23277c790afe5293d8edbf3e2c40665671f83967260a50bd85bf6")
    }

    func testHeightNotStated() throws {
        var reading = Reading()
        reading.ellipsoidalAltitude = nil
        let record = try headingRecord(reading)
        XCTAssertEqual(record.address, "gv1:26:134924688922145116502118:87")
        XCTAssertNil(record.stamp.alt)
    }

    func testErrorNotStated() throws {
        var reading = Reading()
        reading.horizontalAccuracy = nil
        let record = try headingRecord(reading)
        XCTAssertEqual(record.address, "gv1:60:684149451591057564874781497421753188775863075318050044:29")
        XCTAssertNil(record.stamp.positionError)
    }

    func testAnErrorThatIsNotAboveZeroIsRefused() {
        for bad in [0.0, -1.0] {
            var reading = Reading()
            reading.horizontalAccuracy = bad
            XCTAssertThrowsError(try headingRecord(reading), "error \(bad)")
        }
    }
}
