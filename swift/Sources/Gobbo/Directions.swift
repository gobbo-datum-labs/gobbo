// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

/// North, East and Down at a place, each a unit direction (x, y, z) in parts of 10^30.
public struct DirectionFrame: Equatable, Sendable {
    public var north: [GobboInt]
    public var east: [GobboInt]
    public var down: [GobboInt]

    public init(north: [GobboInt], east: [GobboInt], down: [GobboInt]) {
        self.north = north
        self.east = east
        self.down = down
    }
}

/// Directions by whole numbers (spec/DIRECTIONS.md): the G-Line, the H-Plane
/// and the N-Line of a place, the North, East, Down a drone uses there, and
/// the turns between them and Gobbo Azimuth and Gobbo Tilt.
///
/// Every value is a whole number and every step is whole-number maths, so
/// every build gives the same answer. Lengths are whole picometres; a unit
/// direction is three whole numbers in parts of 10^30 (`one`); an angle is
/// whole picodegrees (`degree`, 10^12 to the degree). A point, a displacement
/// and a unit direction are arrays of three numbers in the order x, y, z;
/// North, East and Down are in that order.
///
/// Every function either gives the one answer the standard defines or throws
/// `GobboError`; none substitutes a default.
public enum Directions {
    /// Down is the G-Line, North is the N-Line; North and East span the H-Plane.
    public static let gobbo = "gobbo"
    /// Down is straight down through the WGS 84 ellipsoid, North is true north.
    public static let drone = "drone"

    /// The length of a unit direction: its three numbers are parts of this.
    public static let one = Fx.one
    /// One degree in picodegrees.
    public static let degree = tenTo(12)
    /// Largest size of a point's coordinate: half the edge of the datum, in picometres.
    public static let maxPointPm = big(5) * tenTo(20)
    /// Longest displacement and largest distance, in picometres.
    public static let maxLengthPm = big(2) * tenTo(21)

    private static func big(_ v: Int) -> GobboInt { GobboInt(v) }

    private static func tenTo(_ n: Int) -> GobboInt {
        var out = GobboInt(1)
        for _ in 0..<n { out = out * GobboInt(10) }
        return out
    }

    private static let zero = GobboInt.zero
    private static let i1 = big(1)
    private static let i2 = big(2)
    private static let fx = Fx.one
    private static let fx2 = Fx.one * Fx.one
    private static let pi = Fx.pi
    private static let halfPi = Fx.halfPi
    private static let g = Fx.one - Fx.e2
    private static let a2: GobboInt = {
        let a = big(6378137) * tenTo(12)
        return a * a
    }()
    private static let halfTurn = big(180) * degree
    private static let fullTurn = big(360) * degree
    private static let quarterTurn = big(90) * degree
    private static let maxLengthSq = maxLengthPm * maxLengthPm

    private static func refuse(_ msg: String) -> GobboError { GobboError("gobbo directions: " + msg) }
    private static func noDown() -> GobboError {
        refuse("straight down has no one answer this close to the Earth's centre")
    }

    private static func isqrt(_ n: GobboInt) -> GobboInt { Gobbo.isqrt(n) }
    private static func roundDiv(_ n: GobboInt, _ d: GobboInt) -> GobboInt { Gobbo.roundDiv(n, d) }
    private static func abs(_ v: GobboInt) -> GobboInt { v.isNegative ? -v : v }
    private static func signed(_ v: GobboInt, like s: GobboInt) -> GobboInt { s.isNegative ? -v : v }
    private static func sq(_ v: GobboInt) -> GobboInt { v * v }
    private static func cube(_ v: GobboInt) -> GobboInt { v * v * v }

    /// The remainder that is never negative, `m > 0`.
    private static func mod(_ a: GobboInt, _ m: GobboInt) -> GobboInt {
        let r = a % m
        return r.isNegative ? r + m : r
    }

    private static func three(_ name: String, _ v: [GobboInt]) throws -> [GobboInt] {
        guard v.count == 3 else { throw refuse(name + " must be three whole numbers") }
        return v
    }

    private static func point(_ p: [GobboInt]) throws -> [GobboInt] {
        guard try three("the point", p).allSatisfy({ abs($0) <= maxPointPm }) else {
            throw refuse("the point is outside the datum")
        }
        return p
    }

    private static func sumSq(_ v: [GobboInt]) -> GobboInt { v[0] * v[0] + v[1] * v[1] + v[2] * v[2] }

    private static func lengths(_ v: [GobboInt]) throws -> [GobboInt] {
        guard try three("the displacement", v).allSatisfy({ abs($0) <= maxLengthPm }), sumSq(v) <= maxLengthSq else {
            throw refuse("the displacement is too long")
        }
        return v
    }

    private static func isDrone(_ kind: String) throws -> Bool {
        switch kind {
        case gobbo: return false
        case drone: return true
        default: throw refuse("the frame is \"gobbo\" or \"drone\"")
        }
    }

    private static func unit(_ v: [GobboInt]) -> [GobboInt] {
        let m = sumSq(v)
        return v.map { c in signed(isqrt(c * c * fx2 / m), like: c) }
    }

    /// The whole number K that fixes straight down through the ellipsoid at the point (section 3).
    public static func ellipsoidK(_ p: [GobboInt]) throws -> GobboInt {
        _ = try point(p)
        let p2 = p[0] * p[0] + p[1] * p[1]
        let z2 = p[2] * p[2]
        let c1 = p2 * fx2
        let c2 = g * z2 * fx
        func test(_ k: GobboInt) -> GobboInt {
            let uu = sq(fx + k)
            let vv = sq(g + k)
            return c1 * vv + c2 * uu - a2 * uu * vv
        }
        var k = max(isqrt((p2 * fx + g * z2) * fx / a2) - fx, max(isqrt(c2 / a2) - g, i1 - g))
        var t = test(k)
        if t.isNegative { throw noDown() }
        while true {
            let u = fx + k
            let v = g + k
            let step = t * u * v / (i2 * (c1 * cube(v) + c2 * cube(u)))
            if step.isNegative || step.isZero { break }
            k = k + step
            t = test(k)
        }
        var d = i1
        while !test(k + d).isNegative {
            k = k + d
            d = d * i2
        }
        while d > i1 {
            d = d / i2
            if !test(k + d).isNegative { k = k + d }
        }
        return k
    }

    private static func frameAt(_ p: [GobboInt], _ drone: Bool) throws -> DirectionFrame {
        let x = p[0], y = p[1], z = p[2]
        if x.isZero && y.isZero {
            if z.isZero {
                if drone { throw noDown() }
                return DirectionFrame(north: [zero, zero, one], east: [zero, one, zero], down: [zero, zero, -one])
            }
            let s = signed(one, like: z)
            return DirectionFrame(north: [zero, s, zero], east: [one, zero, zero], down: [zero, zero, -s])
        }
        var wh = i1
        var wv = i1
        if drone {
            let k = try ellipsoidK(p)
            wh = g + k
            wv = fx + k
        }
        let p2 = x * x + y * y
        return DirectionFrame(
            north: unit([-(x * z * wv), -(y * z * wv), p2 * wh]),
            east: unit([-y, x, zero]),
            down: unit([-(x * wh), -(y * wh), -(z * wv)])
        )
    }

    /// North, East and Down at the point, as unit directions in parts of 10^30
    /// (sections 2 to 4). `kind` is `gobbo` or `drone`.
    public static func frame(_ p: [GobboInt], _ kind: String) throws -> DirectionFrame {
        _ = try point(p)
        return try frameAt(p, try isDrone(kind))
    }

    private static func dot(_ a: [GobboInt], _ b: [GobboInt]) -> GobboInt { a[0] * b[0] + a[1] * b[1] + a[2] * b[2] }

    private static func toNedIn(_ f: DirectionFrame, _ d: [GobboInt]) -> [GobboInt] {
        [roundDiv(dot(f.north, d), one), roundDiv(dot(f.east, d), one), roundDiv(dot(f.down, d), one)]
    }

    private static func fromNedIn(_ f: DirectionFrame, _ v: [GobboInt]) -> [GobboInt] {
        (0..<3).map { i in roundDiv(v[0] * f.north[i] + v[1] * f.east[i] + v[2] * f.down[i], one) }
    }

    /// A displacement from the point, given along the Earth's axes, as North, East and Down (section 5).
    public static func toNed(_ p: [GobboInt], _ delta: [GobboInt], _ kind: String) throws -> [GobboInt] {
        _ = try lengths(delta)
        return toNedIn(try frame(p, kind), delta)
    }

    /// A displacement given as North, East and Down at the point, along the Earth's axes (section 5).
    public static func fromNed(_ p: [GobboInt], _ ned: [GobboInt], _ kind: String) throws -> [GobboInt] {
        _ = try lengths(ned)
        return fromNedIn(try frame(p, kind), ned)
    }

    // MARK: angles (section 6)

    private static func atanFx(_ start: GobboInt) -> GobboInt {
        var t = start
        for _ in 0..<3 { t = roundDiv(t * fx, fx + isqrt(fx2 + t * t)) }
        let t2 = roundDiv(t * t, fx)
        var power = t
        var total = t
        var k = 1
        while true {
            power = roundDiv(power * t2, fx)
            if power.isZero { break }
            let term = roundDiv(power, big(2 * k + 1))
            total = k % 2 == 1 ? total - term : total + term
            k += 1
        }
        return total * big(8)
    }

    private static func angleFx(_ y: GobboInt, _ x: GobboInt) -> GobboInt {
        let a = abs(y)
        let b = abs(x)
        var angle = a <= b ? atanFx(roundDiv(a * fx, b)) : halfPi - atanFx(roundDiv(b * fx, a))
        if x.isNegative { angle = pi - angle }
        return y.isNegative ? -angle : angle
    }

    private static func angleRootFx(_ y2: GobboInt, _ x: GobboInt) -> GobboInt {
        let x2 = x * x
        let angle = y2 <= x2 ? atanFx(isqrt(y2 * fx2 / x2)) : halfPi - atanFx(isqrt(x2 * fx2 / y2))
        return x.isNegative ? pi - angle : angle
    }

    private static func picodegrees(_ angle: GobboInt) -> GobboInt { roundDiv(angle * halfTurn, pi) }

    private static func sinCos(_ pdeg: GobboInt) -> (sin: GobboInt, cos: GobboInt) {
        let rad = roundDiv(pdeg * pi, halfTurn)
        return (Gobbo.sinFx(rad), Gobbo.cosFx(rad))
    }

    private static func angleIn(_ name: String, _ v: GobboInt, _ low: GobboInt, _ high: GobboInt) throws {
        if v < low || v > high { throw refuse(name + " is out of range") }
    }

    private static func distanceIn(_ v: GobboInt) throws {
        if v.isNegative || v > maxLengthPm { throw refuse("distance is out of range") }
    }

    private static func azimuthTiltOf(_ d: [GobboInt]) -> [GobboInt] {
        let h2 = d[0] * d[0] + d[1] * d[1]
        let d2 = h2 + d[2] * d[2]
        if d2.isZero { return [zero, zero, zero] }
        let azimuth = h2.isZero ? zero : mod(picodegrees(angleFx(d[1], -d[0])), fullTurn)
        return [azimuth, picodegrees(angleRootFx(h2, -d[2])), isqrt(d2)]
    }

    private static func fromAzimuthTiltOf(_ azimuth: GobboInt, _ tilt: GobboInt, _ distance: GobboInt) -> [GobboInt] {
        let (sa, ca) = sinCos(mod(azimuth, fullTurn))
        let (st, ct) = sinCos(tilt)
        return [
            roundDiv(-(distance * st * ca), fx2),
            roundDiv(distance * st * sa, fx2),
            roundDiv(-(distance * ct), fx),
        ]
    }

    private static func headingPitchOf(_ v: [GobboInt]) -> [GobboInt] {
        let h2 = v[0] * v[0] + v[1] * v[1]
        let d2 = h2 + v[2] * v[2]
        if d2.isZero { return [zero, zero, zero] }
        let heading = h2.isZero ? zero : mod(picodegrees(angleFx(v[1], v[0])), fullTurn)
        return [heading, quarterTurn - picodegrees(angleRootFx(h2, -v[2])), isqrt(d2)]
    }

    private static func fromHeadingPitchOf(_ heading: GobboInt, _ pitch: GobboInt, _ distance: GobboInt) -> [GobboInt] {
        let (sh, ch) = sinCos(mod(heading, fullTurn))
        let (sp, cp) = sinCos(pitch)
        return [
            roundDiv(distance * cp * ch, fx2),
            roundDiv(distance * cp * sh, fx2),
            roundDiv(-(distance * sp), fx),
        ]
    }

    /// Gobbo Azimuth, Gobbo Tilt and distance of a displacement along the
    /// Earth's axes (section 7): azimuth 0 up to 360 degrees and tilt 0 to 180
    /// degrees in picodegrees, distance in whole picometres cut down.
    public static func azimuthTilt(_ delta: [GobboInt]) throws -> [GobboInt] {
        azimuthTiltOf(try lengths(delta))
    }

    /// The displacement along the Earth's axes with this Gobbo Azimuth, Gobbo Tilt and distance (section 7).
    public static func fromAzimuthTilt(_ azimuth: GobboInt, _ tilt: GobboInt, _ distance: GobboInt) throws -> [GobboInt] {
        try angleIn("azimuth", azimuth, zero, fullTurn)
        try angleIn("tilt", tilt, zero, halfTurn)
        try distanceIn(distance)
        return fromAzimuthTiltOf(azimuth, tilt, distance)
    }

    /// Heading, pitch and distance of a displacement given as North, East and
    /// Down (section 8): heading 0 up to 360 degrees from North toward East,
    /// pitch -90 to 90 degrees up from level, both in picodegrees.
    public static func headingPitch(_ ned: [GobboInt]) throws -> [GobboInt] {
        headingPitchOf(try lengths(ned))
    }

    /// The North, East and Down of a displacement with this heading, pitch and distance (section 8).
    public static func fromHeadingPitch(_ heading: GobboInt, _ pitch: GobboInt, _ distance: GobboInt) throws -> [GobboInt] {
        try angleIn("heading", heading, zero, fullTurn)
        try angleIn("pitch", pitch, -quarterTurn, quarterTurn)
        try distanceIn(distance)
        return fromHeadingPitchOf(heading, pitch, distance)
    }

    /// A heading and pitch at the point, as Gobbo Azimuth and Gobbo Tilt
    /// (section 9). With `drone` the heading is from true north; with `gobbo`
    /// it is from the N-Line. Returns azimuth, tilt.
    public static func headingToGobbo(_ p: [GobboInt], _ heading: GobboInt, _ pitch: GobboInt, _ kind: String) throws -> [GobboInt] {
        let f = try frame(p, kind)
        try angleIn("heading", heading, zero, fullTurn)
        try angleIn("pitch", pitch, -quarterTurn, quarterTurn)
        return Array(azimuthTiltOf(fromNedIn(f, fromHeadingPitchOf(heading, pitch, one))).prefix(2))
    }

    /// A Gobbo Azimuth and Gobbo Tilt, as the heading and pitch at the point
    /// (section 9). With `drone` the heading is from true north; with `gobbo`
    /// it is from the N-Line. Returns heading, pitch.
    public static func gobboToHeading(_ p: [GobboInt], _ azimuth: GobboInt, _ tilt: GobboInt, _ kind: String) throws -> [GobboInt] {
        let f = try frame(p, kind)
        try angleIn("azimuth", azimuth, zero, fullTurn)
        try angleIn("tilt", tilt, zero, halfTurn)
        return Array(headingPitchOf(toNedIn(f, fromAzimuthTiltOf(azimuth, tilt, one))).prefix(2))
    }

    // MARK: places (section 1)

    /// The centre of a Gobbo Voxel in whole picometres from the Earth's centre.
    public static func pointOfVoxel(_ pathInt: GobboInt, depth: Int) throws -> [GobboInt] {
        guard depth >= 0, depth <= 60 else { throw refuse("depth must be a whole number from 0 to 60") }
        guard !pathInt.isNegative, (pathInt >> (3 * depth)).isZero else { throw refuse("pathInt does not fit the depth") }
        let c = Gobbo.voxelCenterEcefPm(pathInt, depth: depth)
        return [c.x, c.y, c.z]
    }

    /// A stated latitude, longitude and height in whole picometres from the
    /// Earth's centre. The height is metres above the WGS 84 ellipsoid; nil
    /// puts the point on the ellipsoid. Out of range values are refused, as
    /// the size line refuses them.
    public static func pointOfPosition(lat: Double, lon: Double, alt: Double? = nil) throws -> [GobboInt] {
        do {
            return try Line3.gridPm(lat, lon, alt ?? 0).map { $0 - Fx.offsetPm }
        } catch {
            throw refuse("the position is not on the datum")
        }
    }
}
