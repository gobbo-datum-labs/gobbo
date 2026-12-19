// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

package gobbo

// Directions by whole numbers (spec/DIRECTIONS.md): the G-Line, the H-Plane
// and the N-Line of a place, the North, East, Down a drone uses there, and
// the turns between them and Gobbo Azimuth and Gobbo Tilt. Conformance
// vectors: conformance/direction-vectors.json.
//
// Every value is a whole number and every step is whole-number maths, so
// every build gives the same answer. Lengths are whole picometres; a unit
// direction is three whole numbers in parts of 10^30; an angle is whole
// picodegrees (10^12 to the degree).

import (
	"errors"
	"math/big"
)

// The two frames of a place.
const (
	// FrameGobbo: Down is the G-Line, North is the N-Line; North and East
	// span the H-Plane.
	FrameGobbo = "gobbo"
	// FrameDrone: Down is straight down through the WGS 84 ellipsoid, North
	// is true north.
	FrameDrone = "drone"
)

// DirectionOne is the length of a unit direction: its three numbers are
// parts of this (10^30).
func DirectionOne() *big.Int { return new(big.Int).Set(fxOne) }

// DirectionDegree is one degree in picodegrees (10^12).
func DirectionDegree() *big.Int { return pow10(12) }

// MaxPointPm is the largest size of a point's coordinate: half the edge of
// the datum, in picometres.
func MaxPointPm() *big.Int { return new(big.Int).Set(offsetPm) }

// MaxLengthPm is the longest displacement and the largest distance, in
// picometres.
func MaxLengthPm() *big.Int { return mul(bi(2), pow10(21)) }

var (
	dirDegree   = pow10(12)
	dirHalf     = mul(bi(180), dirDegree)
	dirFull     = mul(bi(360), dirDegree)
	dirQuarter  = mul(bi(90), dirDegree)
	dirMaxLen   = mul(bi(2), pow10(21))
	dirMaxLenSq = mul(dirMaxLen, dirMaxLen)
	dirA2       = func() *big.Int { a := mul(bi(6378137), pow10(12)); return mul(a, a) }()
	dirFxSq     = mul(fxOne, fxOne)
)

func dirErr(msg string) error { return errors.New("gobbo directions: " + msg) }

var errNoDown = dirErr("straight down has no one answer this close to the Earth's centre")

// Triple is three whole numbers in the order x, y, z (or North, East, Down).
type Triple [3]*big.Int

// DirectionFrame is North, East and Down at a place, each a unit direction
// in parts of 10^30.
type DirectionFrame struct{ North, East, Down Triple }

func dirWithin(v, limit *big.Int) bool {
	return v != nil && v.CmpAbs(limit) <= 0
}

func dirPoint(p Triple) error {
	for _, c := range p {
		if !dirWithin(c, offsetPm) {
			return dirErr("the point is outside the datum")
		}
	}
	return nil
}

func dirLengths(v Triple) error {
	for _, c := range v {
		if !dirWithin(c, dirMaxLen) {
			return dirErr("the displacement is too long")
		}
	}
	if dirSumSq(v).Cmp(dirMaxLenSq) > 0 {
		return dirErr("the displacement is too long")
	}
	return nil
}

func dirKind(kind string) (bool, error) {
	switch kind {
	case FrameGobbo:
		return false, nil
	case FrameDrone:
		return true, nil
	}
	return false, dirErr(`the frame is "gobbo" or "drone"`)
}

func dirSumSq(v Triple) *big.Int {
	return add(add(mul(v[0], v[0]), mul(v[1], v[1])), mul(v[2], v[2]))
}

func dirIsqrt(n *big.Int) *big.Int { return new(big.Int).Sqrt(n) }

func dirUnit(v Triple) Triple {
	m := dirSumSq(v)
	part := func(c *big.Int) *big.Int {
		r := dirIsqrt(floorDiv(mul(mul(c, c), dirFxSq), m))
		if c.Sign() < 0 {
			return neg(r)
		}
		return r
	}
	return Triple{part(v[0]), part(v[1]), part(v[2])}
}

// EllipsoidK is the whole number K that fixes straight down through the
// ellipsoid at the point (section 3). Refused where no such K exists.
func EllipsoidK(p Triple) (*big.Int, error) {
	if err := dirPoint(p); err != nil {
		return nil, err
	}
	f, g := fxOne, oneMinusE2
	p2 := add(mul(p[0], p[0]), mul(p[1], p[1]))
	z2 := mul(p[2], p[2])
	c1 := mul(mul(p2, f), f)
	c2 := mul(mul(g, z2), f)
	test := func(k *big.Int) *big.Int {
		u, v := add(f, k), add(g, k)
		uu, vv := mul(u, u), mul(v, v)
		return sub(add(mul(c1, vv), mul(c2, uu)), mul(mul(dirA2, uu), vv))
	}
	k := sub(dirIsqrt(floorDiv(mul(add(mul(p2, f), mul(g, z2)), f), dirA2)), f)
	if second := sub(dirIsqrt(floorDiv(c2, dirA2)), g); second.Cmp(k) > 0 {
		k = second
	}
	if lowest := sub(bi(1), g); lowest.Cmp(k) > 0 {
		k = lowest
	}
	t := test(k)
	if t.Sign() < 0 {
		return nil, errNoDown
	}
	for {
		u, v := add(f, k), add(g, k)
		below := mul(bi(2), add(mul(c1, mul(mul(v, v), v)), mul(c2, mul(mul(u, u), u))))
		step := floorDiv(mul(mul(t, u), v), below)
		if step.Sign() <= 0 {
			break
		}
		k = add(k, step)
		t = test(k)
	}
	d := bi(1)
	for test(add(k, d)).Sign() >= 0 {
		k = add(k, d)
		d = mul(d, bi(2))
	}
	for d.Cmp(bi(1)) > 0 {
		d = floorDiv(d, bi(2))
		if test(add(k, d)).Sign() >= 0 {
			k = add(k, d)
		}
	}
	return k, nil
}

func dirFrameAt(p Triple, drone bool) (DirectionFrame, error) {
	x, y, z := p[0], p[1], p[2]
	one := func() *big.Int { return new(big.Int).Set(fxOne) }
	if x.Sign() == 0 && y.Sign() == 0 {
		if z.Sign() == 0 {
			if drone {
				return DirectionFrame{}, errNoDown
			}
			return DirectionFrame{
				North: Triple{bi(0), bi(0), one()},
				East:  Triple{bi(0), one(), bi(0)},
				Down:  Triple{bi(0), bi(0), neg(fxOne)},
			}, nil
		}
		s := bi(int64(z.Sign()))
		return DirectionFrame{
			North: Triple{bi(0), mul(s, fxOne), bi(0)},
			East:  Triple{one(), bi(0), bi(0)},
			Down:  Triple{bi(0), bi(0), neg(mul(s, fxOne))},
		}, nil
	}
	wh, wv := bi(1), bi(1)
	if drone {
		k, err := EllipsoidK(p)
		if err != nil {
			return DirectionFrame{}, err
		}
		wh, wv = add(oneMinusE2, k), add(fxOne, k)
	}
	p2 := add(mul(x, x), mul(y, y))
	return DirectionFrame{
		North: dirUnit(Triple{neg(mul(mul(x, z), wv)), neg(mul(mul(y, z), wv)), mul(p2, wh)}),
		East:  dirUnit(Triple{neg(y), new(big.Int).Set(x), bi(0)}),
		Down:  dirUnit(Triple{neg(mul(x, wh)), neg(mul(y, wh)), neg(mul(z, wv))}),
	}, nil
}

// DirectionFrameAt is North, East and Down at the point, as unit directions
// in parts of 10^30 (sections 2 to 4). kind is FrameGobbo or FrameDrone.
func DirectionFrameAt(p Triple, kind string) (DirectionFrame, error) {
	if err := dirPoint(p); err != nil {
		return DirectionFrame{}, err
	}
	drone, err := dirKind(kind)
	if err != nil {
		return DirectionFrame{}, err
	}
	return dirFrameAt(p, drone)
}

func dirDot(a, b Triple) *big.Int {
	return add(add(mul(a[0], b[0]), mul(a[1], b[1])), mul(a[2], b[2]))
}

func dirToNed(f DirectionFrame, d Triple) Triple {
	return Triple{roundDiv(dirDot(f.North, d), fxOne), roundDiv(dirDot(f.East, d), fxOne), roundDiv(dirDot(f.Down, d), fxOne)}
}

func dirFromNed(f DirectionFrame, v Triple) Triple {
	axis := func(i int) *big.Int {
		return roundDiv(add(add(mul(v[0], f.North[i]), mul(v[1], f.East[i])), mul(v[2], f.Down[i])), fxOne)
	}
	return Triple{axis(0), axis(1), axis(2)}
}

// ToNed is a displacement from the point, given along the Earth's axes, as
// North, East and Down (section 5).
func ToNed(p, delta Triple, kind string) (Triple, error) {
	if err := dirLengths(delta); err != nil {
		return Triple{}, err
	}
	f, err := DirectionFrameAt(p, kind)
	if err != nil {
		return Triple{}, err
	}
	return dirToNed(f, delta), nil
}

// FromNed is a displacement given as North, East and Down at the point,
// along the Earth's axes (section 5).
func FromNed(p, ned Triple, kind string) (Triple, error) {
	if err := dirLengths(ned); err != nil {
		return Triple{}, err
	}
	f, err := DirectionFrameAt(p, kind)
	if err != nil {
		return Triple{}, err
	}
	return dirFromNed(f, ned), nil
}

// ---- angles (section 6) ----

func dirAtan(start *big.Int) *big.Int {
	t := start
	for i := 0; i < 3; i++ {
		t = roundDiv(mul(t, fxOne), add(fxOne, dirIsqrt(add(dirFxSq, mul(t, t)))))
	}
	t2 := roundDiv(mul(t, t), fxOne)
	power := t
	total := new(big.Int).Set(t)
	for k := int64(1); ; k++ {
		power = roundDiv(mul(power, t2), fxOne)
		if power.Sign() == 0 {
			break
		}
		term := roundDiv(power, bi(2*k+1))
		if k%2 == 1 {
			total = sub(total, term)
		} else {
			total = add(total, term)
		}
	}
	return mul(bi(8), total)
}

func dirAngle(y, x *big.Int) *big.Int {
	a, b := new(big.Int).Abs(y), new(big.Int).Abs(x)
	var angle *big.Int
	if a.Cmp(b) <= 0 {
		angle = dirAtan(roundDiv(mul(a, fxOne), b))
	} else {
		angle = sub(halfPiFx, dirAtan(roundDiv(mul(b, fxOne), a)))
	}
	if x.Sign() < 0 {
		angle = sub(piFx, angle)
	}
	if y.Sign() < 0 {
		return neg(angle)
	}
	return angle
}

func dirAngleRoot(y2, x *big.Int) *big.Int {
	x2 := mul(x, x)
	var angle *big.Int
	if y2.Cmp(x2) <= 0 {
		angle = dirAtan(dirIsqrt(floorDiv(mul(y2, dirFxSq), x2)))
	} else {
		angle = sub(halfPiFx, dirAtan(dirIsqrt(floorDiv(mul(x2, dirFxSq), y2))))
	}
	if x.Sign() < 0 {
		return sub(piFx, angle)
	}
	return angle
}

func dirPicodegrees(angle *big.Int) *big.Int { return roundDiv(mul(angle, dirHalf), piFx) }

func dirSinCos(pdeg *big.Int) (*big.Int, *big.Int) {
	rad := roundDiv(mul(pdeg, piFx), dirHalf)
	return sinFx(rad), cosFx(rad)
}

func dirAngleIn(name string, v, low, high *big.Int) error {
	if v == nil || v.Cmp(low) < 0 || v.Cmp(high) > 0 {
		return dirErr(name + " is out of range")
	}
	return nil
}

func dirDistanceIn(v *big.Int) error {
	if v == nil || v.Sign() < 0 || v.Cmp(dirMaxLen) > 0 {
		return dirErr("distance is out of range")
	}
	return nil
}

// Mod of big.Int is Euclidean: the answer is never below zero.
func dirTurn(v *big.Int) *big.Int { return new(big.Int).Mod(v, dirFull) }

func dirAzimuthTilt(d Triple) Triple {
	h2 := add(mul(d[0], d[0]), mul(d[1], d[1]))
	d2 := add(h2, mul(d[2], d[2]))
	if d2.Sign() == 0 {
		return Triple{bi(0), bi(0), bi(0)}
	}
	azimuth := bi(0)
	if h2.Sign() != 0 {
		azimuth = dirTurn(dirPicodegrees(dirAngle(d[1], neg(d[0]))))
	}
	return Triple{azimuth, dirPicodegrees(dirAngleRoot(h2, neg(d[2]))), dirIsqrt(d2)}
}

func dirFromAzimuthTilt(azimuth, tilt, distance *big.Int) Triple {
	sa, ca := dirSinCos(dirTurn(azimuth))
	st, ct := dirSinCos(tilt)
	return Triple{
		roundDiv(neg(mul(mul(distance, st), ca)), dirFxSq),
		roundDiv(mul(mul(distance, st), sa), dirFxSq),
		roundDiv(neg(mul(distance, ct)), fxOne),
	}
}

func dirHeadingPitch(v Triple) Triple {
	h2 := add(mul(v[0], v[0]), mul(v[1], v[1]))
	d2 := add(h2, mul(v[2], v[2]))
	if d2.Sign() == 0 {
		return Triple{bi(0), bi(0), bi(0)}
	}
	heading := bi(0)
	if h2.Sign() != 0 {
		heading = dirTurn(dirPicodegrees(dirAngle(v[1], v[0])))
	}
	return Triple{heading, sub(dirQuarter, dirPicodegrees(dirAngleRoot(h2, neg(v[2])))), dirIsqrt(d2)}
}

func dirFromHeadingPitch(heading, pitch, distance *big.Int) Triple {
	sh, ch := dirSinCos(dirTurn(heading))
	sp, cp := dirSinCos(pitch)
	return Triple{
		roundDiv(mul(mul(distance, cp), ch), dirFxSq),
		roundDiv(mul(mul(distance, cp), sh), dirFxSq),
		roundDiv(neg(mul(distance, sp)), fxOne),
	}
}

// AzimuthTilt is the Gobbo Azimuth, Gobbo Tilt and distance of a
// displacement along the Earth's axes (section 7): azimuth 0 up to 360
// degrees and tilt 0 to 180 degrees in picodegrees, distance in whole
// picometres cut down.
func AzimuthTilt(delta Triple) (Triple, error) {
	if err := dirLengths(delta); err != nil {
		return Triple{}, err
	}
	return dirAzimuthTilt(delta), nil
}

// FromAzimuthTilt is the displacement along the Earth's axes with this
// Gobbo Azimuth, Gobbo Tilt and distance (section 7).
func FromAzimuthTilt(azimuth, tilt, distance *big.Int) (Triple, error) {
	if err := dirAngleIn("azimuth", azimuth, bi(0), dirFull); err != nil {
		return Triple{}, err
	}
	if err := dirAngleIn("tilt", tilt, bi(0), dirHalf); err != nil {
		return Triple{}, err
	}
	if err := dirDistanceIn(distance); err != nil {
		return Triple{}, err
	}
	return dirFromAzimuthTilt(azimuth, tilt, distance), nil
}

// HeadingPitch is the heading, pitch and distance of a displacement given
// as North, East and Down (section 8): heading 0 up to 360 degrees from
// North toward East, pitch -90 to 90 degrees up from level, both in
// picodegrees.
func HeadingPitch(ned Triple) (Triple, error) {
	if err := dirLengths(ned); err != nil {
		return Triple{}, err
	}
	return dirHeadingPitch(ned), nil
}

// FromHeadingPitch is the North, East and Down of a displacement with this
// heading, pitch and distance (section 8).
func FromHeadingPitch(heading, pitch, distance *big.Int) (Triple, error) {
	if err := dirAngleIn("heading", heading, bi(0), dirFull); err != nil {
		return Triple{}, err
	}
	if err := dirAngleIn("pitch", pitch, neg(dirQuarter), dirQuarter); err != nil {
		return Triple{}, err
	}
	if err := dirDistanceIn(distance); err != nil {
		return Triple{}, err
	}
	return dirFromHeadingPitch(heading, pitch, distance), nil
}

// HeadingToGobbo is a heading and pitch at the point, as Gobbo Azimuth and
// Gobbo Tilt (section 9). With FrameDrone the heading is from true north;
// with FrameGobbo it is from the N-Line.
func HeadingToGobbo(p Triple, heading, pitch *big.Int, kind string) (azimuth, tilt *big.Int, err error) {
	f, err := DirectionFrameAt(p, kind)
	if err != nil {
		return nil, nil, err
	}
	if err := dirAngleIn("heading", heading, bi(0), dirFull); err != nil {
		return nil, nil, err
	}
	if err := dirAngleIn("pitch", pitch, neg(dirQuarter), dirQuarter); err != nil {
		return nil, nil, err
	}
	r := dirAzimuthTilt(dirFromNed(f, dirFromHeadingPitch(heading, pitch, fxOne)))
	return r[0], r[1], nil
}

// GobboToHeading is a Gobbo Azimuth and Gobbo Tilt, as the heading and
// pitch at the point (section 9). With FrameDrone the heading is from true
// north; with FrameGobbo it is from the N-Line.
func GobboToHeading(p Triple, azimuth, tilt *big.Int, kind string) (heading, pitch *big.Int, err error) {
	f, err := DirectionFrameAt(p, kind)
	if err != nil {
		return nil, nil, err
	}
	if err := dirAngleIn("azimuth", azimuth, bi(0), dirFull); err != nil {
		return nil, nil, err
	}
	if err := dirAngleIn("tilt", tilt, bi(0), dirHalf); err != nil {
		return nil, nil, err
	}
	r := dirHeadingPitch(dirToNed(f, dirFromAzimuthTilt(azimuth, tilt, fxOne)))
	return r[0], r[1], nil
}

// ---- places (section 1) ----

// PointOfVoxel is the centre of a Gobbo Voxel in whole picometres from the
// Earth's centre.
func PointOfVoxel(pathInt *big.Int, depth int64) (Triple, error) {
	if depth < 0 || depth > MaxDepth {
		return Triple{}, dirErr("depth must be a whole number from 0 to 60")
	}
	if pathInt == nil || pathInt.Sign() < 0 || new(big.Int).Rsh(pathInt, uint(3*depth)).Sign() != 0 {
		return Triple{}, dirErr("pathInt does not fit the depth")
	}
	c := VoxelCenterEcefPm(pathInt, int(depth))
	return Triple{c.X, c.Y, c.Z}, nil
}

// PointOfPosition is a stated latitude, longitude and height in whole
// picometres from the Earth's centre. The height is metres above the WGS 84
// ellipsoid; nil puts the point on the ellipsoid. Out of range values are
// refused, as the size line refuses them.
func PointOfPosition(lat, lon float64, alt *float64) (Triple, error) {
	g, err := gridNumbers4(lat, lon, alt)
	if err != nil {
		return Triple{}, err
	}
	return Triple{sub(g[0], offsetPm), sub(g[1], offsetPm), sub(g[2], offsetPm)}, nil
}
