// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

import Foundation
import XCTest

@testable import Gobbo

/// Runs the Datum level of the shared conformance pack in ../conformance.
final class DatumConformanceTests: XCTestCase {
    typealias Obj = [String: Any]

    func pack(_ name: String) throws -> Obj {
        let url = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent().deletingLastPathComponent()
            .deletingLastPathComponent().deletingLastPathComponent()
            .appendingPathComponent("conformance").appendingPathComponent(name)
        // JSONDecoder reads every float64 exactly; JSONSerialization on Linux
        // can be a few bits off, which would change the point being tested.
        let json = try JSONDecoder().decode(JSONValue.self, from: Data(contentsOf: url))
        return try XCTUnwrap(json.any as? Obj)
    }

    indirect enum JSONValue: Decodable {
        case null, bool(Bool), number(Double), string(String), array([JSONValue]), object([String: JSONValue])

        init(from decoder: Decoder) throws {
            let c = try decoder.singleValueContainer()
            if c.decodeNil() {
                self = .null
            } else if let v = try? c.decode(Bool.self) {
                self = .bool(v)
            } else if let v = try? c.decode(Double.self) {
                self = .number(v)
            } else if let v = try? c.decode(String.self) {
                self = .string(v)
            } else if let v = try? c.decode([JSONValue].self) {
                self = .array(v)
            } else {
                self = .object(try c.decode([String: JSONValue].self))
            }
        }

        var any: Any {
            switch self {
            case .null: return NSNull()
            case .bool(let v): return v
            case .number(let v): return v
            case .string(let v): return v
            case .array(let v): return v.map(\.any)
            case .object(let v): return v.mapValues(\.any)
            }
        }
    }

    func objs(_ v: Any?) -> [Obj] { ((v as? [Any]) ?? []).compactMap { $0 as? Obj } }
    func obj(_ o: Obj, _ k: String) -> Obj { (o[k] as? Obj) ?? [:] }
    func str(_ o: Obj, _ k: String) -> String? { o[k] as? String }
    func num(_ o: Obj, _ k: String) -> Double? { o[k] as? Double }
    func int(_ o: Obj, _ k: String) -> Int { Int((o[k] as? Double) ?? 0) }

    /// Fixed decimals; a value that rounds to zero is written without a minus sign.
    func fixed(_ v: Double, _ dp: Int) -> String {
        let s = String(format: "%.\(dp)f", v)
        if s.hasPrefix("-"), s.dropFirst().allSatisfy({ $0 == "0" || $0 == "." }) { return String(s.dropFirst()) }
        return s
    }

    let axes = ["x", "y", "z"]

    func testGobboIntDivision() {
        var seed: UInt64 = 0x9E37_79B9_7F4A_7C15
        func next() -> UInt64 {
            seed = seed &* 6364136223846793005 &+ 1442695040888963407
            return seed
        }
        func random(_ limbs: Int) -> GobboInt {
            var v = GobboInt.zero
            for _ in 0..<limbs { v = (v << 64) + GobboInt(next()) }
            return next() & 1 == 0 ? v : -v
        }
        for i in 0..<2000 {
            let n = random(1 + i % 6)
            var d = random(1 + (i / 7) % 4)
            if i % 5 == 0 { d = GobboInt(next() >> 40, negative: false) + GobboInt(1) }
            if d.isZero { continue }
            let (q, r) = n.quotientAndRemainder(dividingBy: d)
            XCTAssertEqual(q * d + r, n)
            XCTAssertTrue((r.isNegative ? -r : r) < (d.isNegative ? -d : d))
            XCTAssertTrue(r.isZero || r.isNegative == n.isNegative)
            XCTAssertEqual(GobboInt(n.description), n)
            XCTAssertEqual((n << 37) >> 37, n)
        }
        XCTAssertEqual(GobboInt("-123456789012345678901234567890")?.description, "-123456789012345678901234567890")
        XCTAssertEqual(GobboInt("777", radix: 8), GobboInt(511))
        XCTAssertNil(GobboInt("78", radix: 8))
        XCTAssertEqual(GobboInt(Int64.min).int64, Int64.min)
    }

    func testDatumGoldenVectors() throws {
        let p = try pack("gobbo-golden-vectors.json")
        XCTAssertEqual(str(p, "datumId"), "gobbo:v1")
        XCTAssertEqual(int(p, "identityEpoch"), 2)
        let points = objs(p["points"])
        XCTAssertGreaterThanOrEqual(points.count, 6)
        for pt in points {
            let name = str(pt, "name") ?? ""
            let lat = try XCTUnwrap(num(pt, "lat"))
            let lon = try XCTUnwrap(num(pt, "lon"))
            let alt = try XCTUnwrap(num(pt, "alt"))

            let e = Gobbo.llaToEcef(lat: lat, lon: lon, alt: alt)
            let g = try Gobbo.ecefToGobbo(x: e[0], y: e[1], z: e[2])
            for (i, k) in axes.enumerated() {
                XCTAssertEqual(fixed(e[i], 6), str(obj(pt, "ecef"), k), "\(name) ecef")
                XCTAssertEqual(fixed(g[i], 6), str(obj(pt, "gobbo"), "g" + k), "\(name) gobbo")
            }

            let pm = try Gobbo.llaToEcefPm(lat: lat, lon: lon, alt: alt)
            let want = obj(pt, "ecefPm")
            XCTAssertEqual(pm.x.description, str(want, "x"), name)
            XCTAssertEqual(pm.y.description, str(want, "y"), name)
            XCTAssertEqual(pm.z.description, str(want, "z"), name)

            if let tr = pt["fxTrace"] as? Obj {
                let la = try Gobbo.float64ToFx(lat)
                let lo = try Gobbo.float64ToFx(lon)
                let al = try Gobbo.float64ToFx(alt)
                XCTAssertEqual(la.description, str(tr, "latFx"))
                XCTAssertEqual(lo.description, str(tr, "lonFx"))
                XCTAssertEqual(al.description, str(tr, "altFx"))
                let t = Gobbo.llaToEcefFxTrace(la, lo, al)
                let got: [String: GobboInt] = [
                    "phiFx": t.phiFx, "lambdaFx": t.lambdaFx, "sinPhiFx": t.sinPhiFx, "cosPhiFx": t.cosPhiFx,
                    "sinLambdaFx": t.sinLambdaFx, "cosLambdaFx": t.cosLambdaFx, "wFx": t.wFx, "nFx": t.nFx,
                    "nReducedFx": t.nReducedFx, "xFx": t.xFx, "yFx": t.yFx, "zFx": t.zFx,
                ]
                for (k, v) in got { XCTAssertEqual(v.description, str(tr, k), "\(name) \(k)") }
            }

            let exact = EcefPm(
                x: try XCTUnwrap(GobboInt(str(want, "x") ?? "")), y: try XCTUnwrap(GobboInt(str(want, "y") ?? "")),
                z: try XCTUnwrap(GobboInt(str(want, "z") ?? "")))
            for v in objs(pt["voxels"]) {
                let depth = int(v, "depth")
                let what = "\(name) d\(depth)"
                let r = try Gobbo.computeGobbo(lat: lat, lon: lon, alt: alt, depth: depth)
                XCTAssertEqual(r.depth, depth)
                XCTAssertEqual(r.pathInt.description, str(v, "pathInt"), what)
                XCTAssertEqual(r.pathOct, str(v, "pathOct"), what)
                XCTAssertEqual(try Gobbo.pathOctToPathInt(str(v, "pathOct") ?? ""), r.pathInt, what)
                XCTAssertEqual(try Gobbo.pathIntFromEcefPm(exact, depth: depth), r.pathInt, what)
                let b = Gobbo.voxelBoundsPm(r.pathInt, depth: depth)
                let c = Gobbo.voxelCenterEcefPm(r.pathInt, depth: depth)
                let centre = [c.x, c.y, c.z]
                for (i, k) in axes.enumerated() {
                    XCTAssertEqual(b.min[i].description, str(obj(v, "minGPm"), k), what)
                    XCTAssertEqual(b.max[i].description, str(obj(v, "maxGPm"), k), what)
                    XCTAssertEqual(centre[i].description, str(obj(v, "centerEcefPm"), k), what)
                }
            }

            for b in objs(pt["boundsX"]) {
                let depth = int(b, "depth")
                let r = try Gobbo.computeGobbo(lat: lat, lon: lon, alt: alt, depth: depth)
                let m = Gobbo.voxelBoundsM(r.pathInt, depth: depth)
                XCTAssertEqual(fixed(m[0], 3), str(b, "minGx"), name)
                XCTAssertEqual(fixed(m[1], 3), str(b, "maxGx"), name)
            }

            let basis = Gobbo.ghnBasisFromEcef(x: e[0], y: e[1], z: e[2])
            for (axis, v) in [("north", basis.north), ("east", basis.east), ("down", basis.down)] {
                for (i, k) in axes.enumerated() {
                    XCTAssertEqual(fixed(v[i], 12), str(obj(obj(pt, "ghn"), axis), k), "\(name) \(axis)")
                }
            }

            for c in objs(pt["sphereInVoxel"]) {
                let r = try Gobbo.computeGobboHigh(lat: lat, lon: lon, alt: alt, precisionM: try XCTUnwrap(num(c, "radiusM")))
                XCTAssertEqual(r.depth, int(c, "depth"), name)
            }
        }

        for t in objs(p["twoTd"]) {
            let r = Gobbo.ecefOffsetToTwoTd(dx: num(t, "dx") ?? 0, dy: num(t, "dy") ?? 0, dz: num(t, "dz") ?? 0)
            XCTAssertEqual(fixed(r.traverseDeg, 9), str(t, "traverseDeg"))
            XCTAssertEqual(fixed(r.tiltDeg, 9), str(t, "tiltDeg"))
            XCTAssertEqual(fixed(r.distanceM, 6), str(t, "distanceM"))
        }

        for c in objs(p["stampHash"]) {
            let input = CanonicalV1Input(
                pathOct: str(c, "pathOct"), pathInt: str(c, "pathInt") ?? "", depth: Int64(int(c, "depth")),
                temporal: str(c, "temporal") ?? "", assignment: str(c, "assignment") ?? "",
                metric: str(c, "metric") ?? "", point: str(c, "point") ?? "", pointValue: str(c, "pointValue"),
                lat: num(c, "lat"), lon: num(c, "lon"), alt: num(c, "alt"), source: str(c, "source") ?? "",
                createdAtMs: Int64((c["createdAt"] as? Double) ?? 0))
            XCTAssertEqual(try Gobbo.toCanonicalStringV1(input), str(c, "canonical"))
            XCTAssertEqual(try Gobbo.stampIdV1(input), str(c, "stampId"))
        }
    }

    func testSegmentTraverse() throws {
        let cases = objs(try pack("segment-traverse-golden.json")["cases"])
        XCTAssertFalse(cases.isEmpty)
        for c in cases {
            let start = ((c["start"] as? [Any]) ?? []).compactMap { $0 as? Double }
            let end = ((c["end"] as? [Any]) ?? []).compactMap { $0 as? Double }
            let got = try Gobbo.traverseVoxelsBetweenEcef(start: start, end: end, depth: int(c, "depth")).map(\.description)
            XCTAssertEqual(got, ((c["path_ints"] as? [Any]) ?? []).compactMap { $0 as? String }, str(c, "id") ?? "")
        }
    }
}
