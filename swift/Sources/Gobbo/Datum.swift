// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

import Foundation

/// A point in ECEF, integer picometres.
public struct EcefPm: Equatable, Sendable {
    public var x: GobboInt
    public var y: GobboInt
    public var z: GobboInt
    public init(x: GobboInt, y: GobboInt, z: GobboInt) {
        self.x = x
        self.y = y
        self.z = z
    }
}

/// A Gobbo Voxel address: the integer path and its depth, always together.
public struct Voxel: Equatable, Sendable {
    public var pathInt: GobboInt
    public var depth: Int
    public init(pathInt: GobboInt, depth: Int) {
        self.pathInt = pathInt
        self.depth = depth
    }
    /// The path as octal digits, one per level, left-padded to the depth.
    public var pathOct: String { (try? Gobbo.pathIntToPathOct(pathInt, depth: depth)) ?? "" }
}

/// Exact bounds of a Gobbo Voxel in Gobbo picometres: the lowest value inside
/// on each axis (x, y, z), and the first value outside.
public struct BoundsPm: Equatable, Sendable {
    public let min: [GobboInt]
    public let max: [GobboInt]
}

/// Every intermediate of the latitude, longitude, altitude to ECEF steps at
/// the 10^30 scale. The conformance pack pins each one.
public struct EcefFxTrace: Equatable, Sendable {
    public let phiFx, lambdaFx: GobboInt
    public let sinPhiFx, cosPhiFx, sinLambdaFx, cosLambdaFx: GobboInt
    public let wFx, nFx, nReducedFx: GobboInt
    public let xFx, yFx, zFx: GobboInt
}

/// The local GHN frame at an ECEF point: unit vectors north (N-Line), east
/// and down (G-Line, toward the Earth's centre).
public struct GhnBasis: Equatable, Sendable {
    public let north: [Double]
    public let east: [Double]
    public let down: [Double]
}

/// Gobbo Azimuth (traverse), Gobbo Tilt and distance of an ECEF offset.
public struct TwoTd: Equatable, Sendable {
    public let traverseDeg: Double
    public let tiltDeg: Double
    public let distanceM: Double
}

/// Input of the retired `stampv:1` canonical string. Kept only to check the
/// ids of STAMPs minted before `stampv:2`; never mint with it.
public struct CanonicalV1Input: Equatable {
    public var pathOct: String?
    public var pathInt: String
    public var depth: Int64
    public var temporal: String
    public var assignment: String
    public var metric: String
    public var point: String
    public var pointValue: String?
    public var lat: Double?
    public var lon: Double?
    public var alt: Double?
    public var source: String
    public var createdAtMs: Int64

    public init(
        pathOct: String? = nil, pathInt: String, depth: Int64, temporal: String, assignment: String,
        metric: String, point: String, pointValue: String? = nil, lat: Double? = nil, lon: Double? = nil,
        alt: Double? = nil, source: String, createdAtMs: Int64
    ) {
        self.pathOct = pathOct
        self.pathInt = pathInt
        self.depth = depth
        self.temporal = temporal
        self.assignment = assignment
        self.metric = metric
        self.point = point
        self.pointValue = pointValue
        self.lat = lat
        self.lon = lon
        self.alt = alt
        self.source = source
        self.createdAtMs = createdAtMs
    }
}

private func big(_ v: Int) -> GobboInt { GobboInt(v) }

private func pow10(_ n: Int) -> GobboInt {
    var out = big(1)
    for _ in 0..<n { out = out * big(10) }
    return out
}

private enum Fx {
    static let one = pow10(30)
    static let perPm = pow10(18)
    static let pi = try! Gobbo.parseDecimalToFx("3.141592653589793238462643383279502884197")
    static let halfPi = Gobbo.roundDiv(pi, big(2))
    static let a = try! Gobbo.parseDecimalToFx("6378137")
    static let b = try! Gobbo.parseDecimalToFx("6356752.314245")
    static let e2 = one - Gobbo.roundDiv(b * b, Gobbo.roundDiv(a * a, one))
    static let oneMinusE2 = one - e2
    static let rootPm = pow10(21)
    static let offsetPm = big(5) * pow10(20)
}

/// The Gobbo 9D Voxel Datum: latitude, longitude and altitude to the Gobbo
/// Voxel address (`spec/GOBBO_DATUM_V2_EXACT_TRANSFORM.md`).
///
/// Everything that decides an address is integer arithmetic at a fixed scale
/// of 10^30, so the same input gives the same Gobbo Voxel on every machine.
/// The `Double` helpers (ECEF metres, the GHN frame, Gobbo Azimuth and Tilt,
/// the segment walk) are for display and vectors and never decide an address.
extension Gobbo {
    /// Deepest level of the Gobbo Voxel tree.
    public static let maxDepth = 60
    /// Edge of the root Gobbo Voxel in metres.
    public static let rootMeters = 1_000_000_000.0
    /// Offset from ECEF to Gobbo coordinates in metres (the root centre).
    public static let centerMeters = rootMeters / 2

    static let outsideRoot = GobboError("Point outside the root Gobbo Voxel")

    /// Floor division, `d > 0`.
    public static func floorDiv(_ n: GobboInt, _ d: GobboInt) -> GobboInt {
        let (q, r) = n.quotientAndRemainder(dividingBy: d)
        return n.isNegative && !r.isZero ? q - big(1) : q
    }

    /// The one rounding rule: `floor((2n + d) / (2d))`, `d > 0`. Ties go up.
    public static func roundDiv(_ n: GobboInt, _ d: GobboInt) -> GobboInt {
        floorDiv(n + n + d, d + d)
    }

    /// Ceiling division, `d > 0`.
    public static func ceilDiv(_ n: GobboInt, _ d: GobboInt) -> GobboInt {
        floorDiv(n + d - big(1), d)
    }

    private static func mulFx(_ a: GobboInt, _ b: GobboInt) -> GobboInt { roundDiv(a * b, Fx.one) }

    /// Parse a plain decimal string (`-123.456`, `42`) to the 10^30 scale.
    public static func parseDecimalToFx(_ s: String) throws -> GobboInt {
        var t = Substring(s.trimmingCharacters(in: .whitespaces))
        var negative = false
        if t.hasPrefix("-") || t.hasPrefix("+") {
            negative = t.hasPrefix("-")
            t = t.dropFirst()
        }
        let parts = t.split(separator: ".", omittingEmptySubsequences: false)
        let frac = parts.count == 2 ? String(parts[1]) : ""
        let isDigits = { (p: String) in !p.isEmpty && p.utf8.allSatisfy { $0 >= 48 && $0 <= 57 } }
        guard parts.count >= 1, parts.count <= 2, isDigits(String(parts[0])),
            parts.count == 1 || isDigits(frac), let unscaled = GobboInt(String(parts[0]) + frac)
        else { throw GobboError("invalid decimal string \"\(s)\"") }
        let f = frac.count
        let magnitude = f <= 30 ? unscaled * pow10(30 - f) : roundDiv(unscaled, pow10(f - 30))
        return negative ? -magnitude : magnitude
    }

    /// A `Double` to the 10^30 scale, exactly (one rounding, only for
    /// negative binary exponents).
    public static func float64ToFx(_ v: Double) throws -> GobboInt {
        guard v.isFinite else { throw GobboError("non-finite input \(v)") }
        if v == 0 { return .zero }
        let bits = v.bitPattern
        let rawExp = Int((bits >> 52) & 0x7ff)
        let frac = bits & 0x000f_ffff_ffff_ffff
        let mantissa = rawExp == 0 ? frac : frac | (1 << 52)
        let e = rawExp == 0 ? -1074 : rawExp - 1075
        let m = GobboInt(mantissa) * Fx.one
        let magnitude = e >= 0 ? m << e : roundDiv(m, big(1) << -e)
        return bits >> 63 == 1 ? -magnitude : magnitude
    }

    /// 10^30-scale metres to integer picometres.
    public static func fxToPm(_ fx: GobboInt) -> GobboInt { roundDiv(fx, Fx.perPm) }

    /// `Double` metres to integer picometres.
    public static func ecefFloatToPm(_ v: Double) throws -> GobboInt { fxToPm(try float64ToFx(v)) }

    private static func isqrt(_ n: GobboInt) -> GobboInt {
        if n < big(2) { return n }
        var x = big(1) << ((n.bitWidth + 1) / 2)
        while true {
            let next = (x + n / x) >> 1
            if next >= x { return x }
            x = next
        }
    }

    private static func sinTaylor(_ x: GobboInt) -> GobboInt {
        let x2 = mulFx(x, x)
        var t = x
        var sum = x
        var k = 1
        while !t.isZero {
            t = -roundDiv(mulFx(t, x2), big(2 * k * (2 * k + 1)))
            sum = sum + t
            k += 1
        }
        return sum
    }

    private static func cosTaylor(_ x: GobboInt) -> GobboInt {
        let x2 = mulFx(x, x)
        var t = Fx.one
        var sum = Fx.one
        var k = 1
        while true {
            t = -roundDiv(mulFx(t, x2), big((2 * k - 1) * (2 * k)))
            if t.isZero { return sum }
            sum = sum + t
            k += 1
        }
    }

    private static func reduceAngle(_ rad: GobboInt) -> (r: GobboInt, q: Int) {
        let k = roundDiv(rad, Fx.halfPi)
        let r = rad - k * Fx.halfPi
        let q = Int((((k % big(4)) + big(4)) % big(4)).int64!)
        return (r, q)
    }

    private static func sinFx(_ rad: GobboInt) -> GobboInt {
        let (r, q) = reduceAngle(rad)
        switch q {
        case 0: return sinTaylor(r)
        case 1: return cosTaylor(r)
        case 2: return -sinTaylor(r)
        default: return -cosTaylor(r)
        }
    }

    private static func cosFx(_ rad: GobboInt) -> GobboInt {
        let (r, q) = reduceAngle(rad)
        switch q {
        case 0: return cosTaylor(r)
        case 1: return -sinTaylor(r)
        case 2: return -cosTaylor(r)
        default: return sinTaylor(r)
        }
    }

    /// Latitude and longitude in degrees and altitude in metres (all at the
    /// 10^30 scale) to ECEF, in the frozen order of operations.
    public static func llaToEcefFxTrace(_ latFx: GobboInt, _ lonFx: GobboInt, _ altFx: GobboInt) -> EcefFxTrace {
        let d90 = big(90) * Fx.one
        let d180 = big(180) * Fx.one
        let d360 = big(360) * Fx.one
        let lat = latFx < -d90 ? -d90 : (latFx > d90 ? d90 : latFx)
        var n = (lonFx + d180) % d360
        if n.isNegative { n = n + d360 }
        let lon = n - d180
        let phi = roundDiv(lat * Fx.pi, d180)
        let lambda = roundDiv(lon * Fx.pi, d180)
        let s = sinFx(phi)
        let c = cosFx(phi)
        let sinLambda = sinFx(lambda)
        let cosLambda = cosFx(lambda)
        let t = Fx.one - mulFx(Fx.e2, mulFx(s, s))
        let w = isqrt(t * Fx.one)
        let nn = roundDiv(Fx.a * Fx.one, w)
        let nPlusAlt = nn + altFx
        let nReduced = mulFx(nn, Fx.oneMinusE2)
        return EcefFxTrace(
            phiFx: phi, lambdaFx: lambda, sinPhiFx: s, cosPhiFx: c, sinLambdaFx: sinLambda,
            cosLambdaFx: cosLambda, wFx: w, nFx: nn, nReducedFx: nReduced,
            xFx: mulFx(mulFx(nPlusAlt, c), cosLambda),
            yFx: mulFx(mulFx(nPlusAlt, c), sinLambda),
            zFx: mulFx(nReduced + altFx, s))
    }

    /// Latitude and longitude in degrees and altitude in metres to ECEF
    /// integer picometres. This is the transform that decides the Gobbo Voxel.
    public static func llaToEcefPm(lat: Double, lon: Double, alt: Double) throws -> EcefPm {
        let t = llaToEcefFxTrace(try float64ToFx(lat), try float64ToFx(lon), try float64ToFx(alt))
        return EcefPm(x: fxToPm(t.xFx), y: fxToPm(t.yFx), z: fxToPm(t.zFx))
    }

    private static func gobboPm(_ p: EcefPm) throws -> [GobboInt] {
        let g = [Fx.offsetPm + p.x, Fx.offsetPm + p.y, Fx.offsetPm + p.z]
        if g.contains(where: { $0.isNegative || $0 >= Fx.rootPm }) { throw outsideRoot }
        return g
    }

    private static func axisIndex(_ g: GobboInt, _ depth: Int) -> GobboInt {
        let total = big(1) << depth
        let ix = floorDiv(g * total, Fx.rootPm)
        return ix.isNegative ? .zero : (ix >= total ? total - big(1) : ix)
    }

    private static func minPm(_ index: GobboInt, _ depth: Int) -> GobboInt {
        ceilDiv(index * Fx.rootPm, big(1) << depth)
    }

    /// The integer path of grid cell `(ix, iy, iz)` at `depth`.
    public static func pathIntFromGridCell(_ ix: GobboInt, _ iy: GobboInt, _ iz: GobboInt, depth: Int) -> GobboInt {
        var path = GobboInt.zero
        for level in stride(from: depth - 1, through: 0, by: -1) {
            let label = (ix.bit(level) ? 4 : 0) + (iy.bit(level) ? 2 : 0) + (iz.bit(level) ? 1 : 0)
            path = (path << 3) + big(label)
        }
        return path
    }

    private static func gridCellFromPathInt(_ pathInt: GobboInt, _ depth: Int) -> [GobboInt] {
        (0..<3).map { axis in
            var v = GobboInt.zero
            for level in stride(from: depth - 1, through: 0, by: -1) {
                v = (v << 1) + big(pathInt.bit(level * 3 + 2 - axis) ? 1 : 0)
            }
            return v
        }
    }

    private static func clampDepth(_ depth: Int) -> Int { Swift.max(0, Swift.min(maxDepth, depth)) }

    private static func pathIntFromGobboPm(_ g: [GobboInt], _ depth: Int) -> GobboInt {
        pathIntFromGridCell(axisIndex(g[0], depth), axisIndex(g[1], depth), axisIndex(g[2], depth), depth: depth)
    }

    /// The integer path of the Gobbo Voxel at `depth` that holds an ECEF
    /// point given in integer picometres.
    public static func pathIntFromEcefPm(_ p: EcefPm, depth: Int) throws -> GobboInt {
        pathIntFromGobboPm(try gobboPm(p), clampDepth(depth))
    }

    /// The Gobbo Voxel at `depth` (0 to 60) that holds a point.
    public static func computeGobbo(lat: Double, lon: Double, alt: Double, depth: Int) throws -> Voxel {
        let d = clampDepth(depth)
        let g = try gobboPm(try llaToEcefPm(lat: lat, lon: lon, alt: alt))
        return Voxel(pathInt: pathIntFromGobboPm(g, d), depth: d)
    }

    private static func marginRadiusPm(_ precisionM: Double) -> GobboInt {
        let safe = precisionM.isFinite ? Swift.max(precisionM, 0.001) : 5.0
        return ceilDiv(big(23) * (try! float64ToFx(safe)), big(20) * Fx.perPm)
    }

    private static func chooseDepth(_ g: [GobboInt], _ precisionM: Double) -> Int {
        let r = marginRadiusPm(precisionM)
        var start = -1
        var needs = r << 1
        while start < maxDepth && needs <= Fx.rootPm {
            start += 1
            needs = needs << 1
        }
        var depth = start
        while depth >= 0 {
            let total = big(1) << depth
            if g.allSatisfy({ floorDiv(($0 - r) * total, Fx.rootPm) == floorDiv(($0 + r) * total, Fx.rootPm) }) {
                return depth
            }
            depth -= 1
        }
        return 0
    }

    /// The deepest Gobbo Voxel that fully holds a sphere of radius
    /// `precisionM` metres (with the 1.15 margin) around a point.
    public static func computeGobboHigh(lat: Double, lon: Double, alt: Double, precisionM: Double) throws -> Voxel {
        let g = try gobboPm(try llaToEcefPm(lat: lat, lon: lon, alt: alt))
        let d = chooseDepth(g, precisionM)
        return Voxel(pathInt: pathIntFromGobboPm(g, d), depth: d)
    }

    /// Integer path to octal digits, left-padded to `depth`. Refuses a path
    /// that cannot be a Gobbo Voxel at that depth.
    public static func pathIntToPathOct(_ pathInt: GobboInt, depth: Int) throws -> String {
        if pathInt.isNegative { throw GobboError("pathInt must be >= 0") }
        let s = pathInt.isZero ? "" : pathInt.string(radix: 8)
        if depth <= 0 {
            if s.isEmpty { return "0" }
            throw GobboError("pathInt is not the root")
        }
        if s.count > depth { throw GobboError("pathInt has \(s.count) octal digits but depth is \(depth)") }
        return String(repeating: "0", count: depth - s.count) + s
    }

    /// Octal digits to the integer path. Refuses any character outside 0 to 7.
    public static func pathOctToPathInt(_ pathOct: String) throws -> GobboInt {
        if pathOct.isEmpty { return .zero }
        guard let v = GobboInt(pathOct, radix: 8) else {
            throw GobboError("pathOct \"\(pathOct)\" contains non-octal characters")
        }
        return v
    }

    /// Exact bounds of a Gobbo Voxel.
    public static func voxelBoundsPm(_ pathInt: GobboInt, depth: Int) -> BoundsPm {
        if depth <= 0 { return BoundsPm(min: [.zero, .zero, .zero], max: [Fx.rootPm, Fx.rootPm, Fx.rootPm]) }
        let cell = gridCellFromPathInt(pathInt, depth)
        return BoundsPm(min: cell.map { minPm($0, depth) }, max: cell.map { minPm($0 + big(1), depth) })
    }

    /// The centre of a Gobbo Voxel in ECEF integer picometres: the point
    /// inside it where its eight children meet.
    public static func voxelCenterEcefPm(_ pathInt: GobboInt, depth: Int) -> EcefPm {
        if depth <= 0 { return EcefPm(x: .zero, y: .zero, z: .zero) }
        let c = gridCellFromPathInt((pathInt << 3) + big(7), depth + 1).map { minPm($0, depth + 1) - Fx.offsetPm }
        return EcefPm(x: c[0], y: c[1], z: c[2])
    }

    private static func gridIndexToMeters(_ index: GobboInt, _ depth: Int) -> Double {
        let cell = rootMeters / pow(2.0, Double(depth))
        let high = index >> 12
        let low = index - (high << 12)
        return Double(high.int64!) * (cell * 4096.0) + Double(low.int64!) * cell
    }

    /// Bounds of a Gobbo Voxel in Gobbo metres as `Double`, for display:
    /// min x, max x, min y, max y, min z, max z.
    public static func voxelBoundsM(_ pathInt: GobboInt, depth: Int) -> [Double] {
        if depth <= 0 { return [0, rootMeters, 0, rootMeters, 0, rootMeters] }
        let c = gridCellFromPathInt(pathInt, depth)
        return (0..<6).map { gridIndexToMeters($0 % 2 == 0 ? c[$0 / 2] : c[$0 / 2] + big(1), depth) }
    }

    // -- Double helpers: display and vectors only ----------------------------

    /// Latitude, longitude, altitude to ECEF metres in `Double`. For display
    /// and vectors; the address comes from `llaToEcefPm`.
    public static func llaToEcef(lat: Double, lon: Double, alt: Double) -> [Double] {
        let a = 6378137.0
        let b = 6356752.314245
        let e2 = 1 - (b * b) / (a * a)
        let la = Swift.max(-90, Swift.min(90, lat))
        var n = fmod(lon + 180, 360)
        if n < 0 { n += 360 }
        let phi = la * Double.pi / 180
        let lambda = (n - 180) * Double.pi / 180
        let s = sin(phi)
        let c = cos(phi)
        let nn = a / (1 - e2 * s * s).squareRoot()
        return [(nn + alt) * c * cos(lambda), (nn + alt) * c * sin(lambda), (nn * (1 - e2) + alt) * s]
    }

    /// ECEF metres to Gobbo metres. Refuses a point outside the root Gobbo Voxel.
    public static func ecefToGobbo(x: Double, y: Double, z: Double) throws -> [Double] {
        let g = [centerMeters + x, centerMeters + y, centerMeters + z]
        if g.contains(where: { $0 < 0 || $0 >= rootMeters }) { throw outsideRoot }
        return g
    }

    private static func mag(_ v: [Double]) -> Double { (v[0] * v[0] + v[1] * v[1] + v[2] * v[2]).squareRoot() }

    /// The GHN frame at an ECEF point in metres.
    public static func ghnBasisFromEcef(x: Double, y: Double, z: Double) -> GhnBasis {
        let r = mag([x, y, z])
        if r < 1e-10 { return GhnBasis(north: [0, 0, 1], east: [0, 1, 0], down: [0, 0, -1]) }
        let up = [x / r, y / r, z / r]
        let down = [-up[0], -up[1], -up[2]]
        let dot = up[2]
        var north = [0.0 - dot * up[0], 0.0 - dot * up[1], 1.0 - dot * up[2]]
        var nMag = mag(north)
        if nMag < 1e-10 {
            let dotY = up[1]
            north = [0.0 - dotY * up[0], 1.0 - dotY * up[1], 0.0 - dotY * up[2]]
            nMag = mag(north)
            if up[2] < 0 { north = [-north[0], -north[1], -north[2]] }
        }
        north = [north[0] / nMag, north[1] / nMag, north[2] / nMag]
        let east = [
            down[1] * north[2] - down[2] * north[1],
            down[2] * north[0] - down[0] * north[2],
            down[0] * north[1] - down[1] * north[0],
        ]
        let eMag = mag(east)
        return GhnBasis(north: north, east: [east[0] / eMag, east[1] / eMag, east[2] / eMag], down: down)
    }

    /// Traverse is the angle in the X-Y plane from -X (0 to 360 degrees);
    /// tilt is the angle from -Z toward +Z (0 to 180 degrees).
    public static func ecefOffsetToTwoTd(dx: Double, dy: Double, dz: Double) -> TwoTd {
        let d = (dx * dx + dy * dy + dz * dz).squareRoot()
        if d < 1e-10 { return TwoTd(traverseDeg: 0, tiltDeg: 0, distanceM: 0) }
        let tilt = acos(Swift.max(-1, Swift.min(1, -dz / d))) * 180 / Double.pi
        var traverse = 0.0
        if (dx * dx + dy * dy).squareRoot() >= 1e-10 {
            traverse = atan2(dy, -dx) * 180 / Double.pi
            if traverse < 0 { traverse += 360 }
        }
        return TwoTd(traverseDeg: traverse, tiltDeg: tilt, distanceM: d)
    }

    /// The ordered Gobbo Voxels (integer paths at `depth`, 1 to 60) that the
    /// straight ECEF segment from `start` to `end` passes through.
    public static func traverseVoxelsBetweenEcef(start: [Double], end: [Double], depth: Int) throws -> [GobboInt] {
        guard depth >= 1, depth <= maxDepth, start.count == 3, end.count == 3 else {
            throw GobboError("depth must be 1-60 and points must have three coordinates")
        }
        let eps = 1e-9
        let g0 = try ecefToGobbo(x: start[0], y: start[1], z: start[2])
        let g1 = try ecefToGobbo(x: end[0], y: end[1], z: end[2])
        let d = (0..<3).map { g1[$0] - g0[$0] }
        let n = pow(2.0, Double(depth))
        let h = rootMeters / n
        var idx = try (0..<3).map { Double(axisIndex(try ecefFloatToPm(start[$0]) + Fx.offsetPm, depth).int64!) }
        func cell() -> GobboInt {
            pathIntFromGridCell(GobboInt(Int64(idx[0])), GobboInt(Int64(idx[1])), GobboInt(Int64(idx[2])), depth: depth)
        }
        if d.allSatisfy({ abs($0) < eps }) { return [cell()] }
        let step = d.map { $0 > eps ? 1.0 : ($0 < -eps ? -1.0 : 0.0) }
        let tDelta = d.map { abs($0) > eps ? h / abs($0) : Double.infinity }
        var tMax = (0..<3).map { a -> Double in
            if step[a] > 0 { return ((idx[a] + 1) * h - g0[a]) / d[a] }
            if step[a] < 0 { return (idx[a] * h - g0[a]) / d[a] }
            return Double.infinity
        }
        var out: [GobboInt] = []
        var t = 0.0
        let maxSteps = n * 4 + 32
        var iter = 0.0
        while iter < maxSteps {
            iter += 1
            if idx.contains(where: { $0 < 0 || $0 >= n }) { break }
            let tNext = Swift.min(Swift.min(tMax[0], tMax[1]), Swift.min(tMax[2], 1.0))
            if tNext > t + eps { out.append(cell()) }
            if tNext >= 1 - eps { break }
            t = tNext
            for a in 0..<3 where abs(tMax[a] - tNext) <= eps * (1 + abs(tNext)) && step[a] != 0 {
                idx[a] += step[a]
                tMax[a] += tDelta[a]
            }
        }
        return out
    }

    /// The retired `stampv:1` canonical string.
    public static func toCanonicalStringV1(_ s: CanonicalV1Input) throws -> String {
        func num(_ v: Double?) throws -> String { try v.map { try jsNumberString($0) } ?? "" }
        return [
            "datumId:\(datumId)",
            "pathOct:\(s.pathOct ?? "")",
            "pathInt:\(s.pathInt)",
            "depth:\(s.depth)",
            "temporal:\(s.temporal)",
            "assignment:\(s.assignment)",
            "metric:\(s.metric)",
            "point:\(s.point)",
            "pointValue:\(s.pointValue ?? "")",
            "lat:\(try num(s.lat))",
            "lon:\(try num(s.lon))",
            "alt:\(try num(s.alt))",
            "source:\(s.source)",
            "createdAt:\(s.createdAtMs)",
        ].joined(separator: "\n")
    }

    /// The `stamp_id` of the retired `stampv:1` canonical string.
    public static func stampIdV1(_ s: CanonicalV1Input) throws -> String {
        computeStampId(try toCanonicalStringV1(s))
    }
}
