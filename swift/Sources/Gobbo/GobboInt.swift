// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

/// A whole number of any size.
///
/// Gobbo Voxel paths reach 180 bits and the exact transform works at a scale
/// of 10^30, both past `Int64`, and Swift has no built-in big integer. This
/// one is small on purpose: just what the datum needs, with no dependency.
public struct GobboInt: Hashable, Comparable, CustomStringConvertible, Sendable {
    /// Magnitude, least significant 32 bits first, no leading zero limbs.
    var mag: [UInt32]
    var negative: Bool

    init(mag: [UInt32], negative: Bool) {
        var m = mag
        while let last = m.last, last == 0 { m.removeLast() }
        self.mag = m
        self.negative = m.isEmpty ? false : negative
    }

    public init(_ v: Int) { self.init(Int64(v)) }

    public init(_ v: Int64) {
        self.init(v.magnitude, negative: v < 0)
    }

    public init(_ v: UInt64, negative: Bool = false) {
        self.init(mag: [UInt32(truncatingIfNeeded: v), UInt32(truncatingIfNeeded: v >> 32)], negative: negative)
    }

    /// Reads digits in base 10 (optional leading `-`) or base 8.
    public init?(_ text: String, radix: Int = 10) {
        guard radix == 10 || radix == 8 else { return nil }
        var digits = Substring(text)
        var neg = false
        if radix == 10, digits.hasPrefix("-") {
            neg = true
            digits = digits.dropFirst()
        }
        guard !digits.isEmpty else { return nil }
        var m: [UInt32] = []
        for ch in digits.utf8 {
            guard ch >= 48, ch < 48 + UInt8(radix) else { return nil }
            GobboInt.mulAddSmall(&m, UInt32(radix), UInt32(ch - 48))
        }
        self.init(mag: m, negative: neg)
    }

    public static let zero = GobboInt(mag: [], negative: false)

    public var isZero: Bool { mag.isEmpty }
    public var isNegative: Bool { negative }

    /// Number of bits in the magnitude.
    public var bitWidth: Int {
        guard let last = mag.last else { return 0 }
        return mag.count * 32 - last.leadingZeroBitCount
    }

    /// Bit `i` of the magnitude.
    public func bit(_ i: Int) -> Bool {
        let limb = i / 32
        return limb < mag.count && (mag[limb] >> UInt32(i % 32)) & 1 == 1
    }

    /// The value as `Int64`, or nil when it does not fit.
    public var int64: Int64? {
        guard mag.count <= 2 else { return nil }
        let m = UInt64(mag.count > 0 ? mag[0] : 0) | (UInt64(mag.count > 1 ? mag[1] : 0) << 32)
        if negative { return m <= UInt64(Int64.max) + 1 ? Int64(truncatingIfNeeded: 0 &- m) : nil }
        return m <= UInt64(Int64.max) ? Int64(m) : nil
    }

    public var description: String { string(radix: 10) }

    /// Digits in base 10 or base 8.
    public func string(radix: Int) -> String {
        precondition(radix == 10 || radix == 8)
        if mag.isEmpty { return "0" }
        let chunk: UInt32 = radix == 10 ? 1_000_000_000 : 1 << 27
        let width = 9
        var m = mag
        var parts: [String] = []
        while !m.isEmpty {
            let r = GobboInt.divSmall(&m, chunk)
            let s = String(r, radix: radix)
            parts.append(m.isEmpty ? s : String(repeating: "0", count: width - s.count) + s)
        }
        return (negative ? "-" : "") + parts.reversed().joined()
    }

    // -- magnitude helpers ---------------------------------------------------

    static func mulAddSmall(_ m: inout [UInt32], _ by: UInt32, _ add: UInt32) {
        var carry = UInt64(add)
        for i in m.indices {
            let p = UInt64(m[i]) * UInt64(by) + carry
            m[i] = UInt32(truncatingIfNeeded: p)
            carry = p >> 32
        }
        if carry != 0 { m.append(UInt32(carry)) }
    }

    /// Divides in place, returns the remainder.
    static func divSmall(_ m: inout [UInt32], _ by: UInt32) -> UInt32 {
        var rem: UInt64 = 0
        for i in m.indices.reversed() {
            let cur = (rem << 32) | UInt64(m[i])
            m[i] = UInt32(cur / UInt64(by))
            rem = cur % UInt64(by)
        }
        while let last = m.last, last == 0 { m.removeLast() }
        return UInt32(rem)
    }

    static func cmpMag(_ a: [UInt32], _ b: [UInt32]) -> Int {
        if a.count != b.count { return a.count < b.count ? -1 : 1 }
        for i in a.indices.reversed() where a[i] != b[i] { return a[i] < b[i] ? -1 : 1 }
        return 0
    }

    static func addMag(_ a: [UInt32], _ b: [UInt32]) -> [UInt32] {
        let (long, short) = a.count >= b.count ? (a, b) : (b, a)
        var out = long
        var carry: UInt64 = 0
        for i in out.indices {
            let s = UInt64(out[i]) + (i < short.count ? UInt64(short[i]) : 0) + carry
            out[i] = UInt32(truncatingIfNeeded: s)
            carry = s >> 32
            if carry == 0 && i >= short.count { break }
        }
        if carry != 0 { out.append(UInt32(carry)) }
        return out
    }

    /// a - b for a >= b.
    static func subMag(_ a: [UInt32], _ b: [UInt32]) -> [UInt32] {
        var out = a
        var borrow: Int64 = 0
        for i in out.indices {
            let t = Int64(out[i]) - (i < b.count ? Int64(b[i]) : 0) - borrow
            out[i] = UInt32(truncatingIfNeeded: t)
            borrow = t < 0 ? 1 : 0
            if borrow == 0 && i >= b.count { break }
        }
        return out
    }

    static func mulMag(_ a: [UInt32], _ b: [UInt32]) -> [UInt32] {
        if a.isEmpty || b.isEmpty { return [] }
        var out = [UInt32](repeating: 0, count: a.count + b.count)
        for i in a.indices {
            var carry: UInt64 = 0
            let ai = UInt64(a[i])
            if ai == 0 { continue }
            for j in b.indices {
                let p = ai * UInt64(b[j]) + UInt64(out[i + j]) + carry
                out[i + j] = UInt32(truncatingIfNeeded: p)
                carry = p >> 32
            }
            out[i + b.count] = UInt32(carry)
        }
        return out
    }

    static func shlMag(_ a: [UInt32], _ bits: Int) -> [UInt32] {
        if a.isEmpty || bits == 0 { return a }
        let limbs = bits / 32
        let s = UInt32(bits % 32)
        var out = [UInt32](repeating: 0, count: limbs)
        if s == 0 { return out + a }
        var carry: UInt32 = 0
        for v in a {
            out.append((v << s) | carry)
            carry = v >> (32 - s)
        }
        if carry != 0 { out.append(carry) }
        return out
    }

    static func shrMag(_ a: [UInt32], _ bits: Int) -> [UInt32] {
        let limbs = bits / 32
        if limbs >= a.count { return [] }
        let s = UInt32(bits % 32)
        var out = Array(a[limbs...])
        if s == 0 { return out }
        for i in out.indices {
            let hi = i + 1 < out.count ? out[i + 1] << (32 - s) : 0
            out[i] = (out[i] >> s) | hi
        }
        return out
    }

    /// Long division of magnitudes (Knuth, algorithm D). `v` is not empty.
    static func divModMag(_ u: [UInt32], _ v: [UInt32]) -> (q: [UInt32], r: [UInt32]) {
        if cmpMag(u, v) < 0 { return ([], u) }
        if v.count == 1 {
            var q = u
            let r = divSmall(&q, v[0])
            return (q, r == 0 ? [] : [r])
        }
        let base: UInt64 = 1 << 32
        let s = v[v.count - 1].leadingZeroBitCount
        let vn = shlMag(v, s)
        var un = shlMag(u, s)
        if un.count == u.count { un.append(0) }
        let n = vn.count
        let m = u.count
        var q = [UInt32](repeating: 0, count: m - n + 1)
        let v1 = UInt64(vn[n - 1])
        let v2 = UInt64(vn[n - 2])
        var j = m - n
        while j >= 0 {
            let num = (UInt64(un[j + n]) << 32) | UInt64(un[j + n - 1])
            var qhat = num / v1
            var rhat = num % v1
            while qhat >= base || qhat * v2 > ((rhat << 32) | UInt64(un[j + n - 2])) {
                qhat -= 1
                rhat += v1
                if rhat >= base { break }
            }
            var borrow: Int64 = 0
            var carry: UInt64 = 0
            for i in 0..<n {
                let p = qhat * UInt64(vn[i]) + carry
                carry = p >> 32
                let t = Int64(un[i + j]) - borrow - Int64(p & 0xffff_ffff)
                un[i + j] = UInt32(truncatingIfNeeded: t)
                borrow = t < 0 ? 1 : 0
            }
            let t = Int64(un[j + n]) - borrow - Int64(carry)
            un[j + n] = UInt32(truncatingIfNeeded: t)
            if t < 0 {
                qhat -= 1
                var c: UInt64 = 0
                for i in 0..<n {
                    let sum = UInt64(un[i + j]) + UInt64(vn[i]) + c
                    un[i + j] = UInt32(truncatingIfNeeded: sum)
                    c = sum >> 32
                }
                un[j + n] = un[j + n] &+ UInt32(c)
            }
            q[j] = UInt32(qhat)
            j -= 1
        }
        return (q, shrMag(Array(un[0..<n]), s))
    }

    // -- arithmetic ----------------------------------------------------------

    public static func < (a: GobboInt, b: GobboInt) -> Bool {
        if a.negative != b.negative { return a.negative }
        let c = cmpMag(a.mag, b.mag)
        return a.negative ? c > 0 : c < 0
    }

    public static prefix func - (a: GobboInt) -> GobboInt {
        GobboInt(mag: a.mag, negative: !a.negative)
    }

    public static func + (a: GobboInt, b: GobboInt) -> GobboInt {
        if a.negative == b.negative { return GobboInt(mag: addMag(a.mag, b.mag), negative: a.negative) }
        let c = cmpMag(a.mag, b.mag)
        if c == 0 { return .zero }
        return c > 0
            ? GobboInt(mag: subMag(a.mag, b.mag), negative: a.negative)
            : GobboInt(mag: subMag(b.mag, a.mag), negative: b.negative)
    }

    public static func - (a: GobboInt, b: GobboInt) -> GobboInt { a + (-b) }

    public static func * (a: GobboInt, b: GobboInt) -> GobboInt {
        GobboInt(mag: mulMag(a.mag, b.mag), negative: a.negative != b.negative)
    }

    /// Quotient rounded toward zero and the remainder with the sign of `a`.
    public func quotientAndRemainder(dividingBy d: GobboInt) -> (quotient: GobboInt, remainder: GobboInt) {
        precondition(!d.isZero, "division by zero")
        let (q, r) = GobboInt.divModMag(mag, d.mag)
        return (GobboInt(mag: q, negative: negative != d.negative), GobboInt(mag: r, negative: negative))
    }

    public static func / (a: GobboInt, b: GobboInt) -> GobboInt { a.quotientAndRemainder(dividingBy: b).quotient }
    public static func % (a: GobboInt, b: GobboInt) -> GobboInt { a.quotientAndRemainder(dividingBy: b).remainder }

    /// Shifts the magnitude left; the sign is kept.
    public static func << (a: GobboInt, bits: Int) -> GobboInt {
        GobboInt(mag: shlMag(a.mag, bits), negative: a.negative)
    }

    /// Shifts the magnitude right; the sign is kept (rounds toward zero).
    public static func >> (a: GobboInt, bits: Int) -> GobboInt {
        GobboInt(mag: shrMag(a.mag, bits), negative: a.negative)
    }
}
