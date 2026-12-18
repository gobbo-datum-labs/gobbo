// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

package gobbo

// The Gobbo 9D Voxel Datum: latitude, longitude and altitude to the Gobbo
// Voxel address (spec/GOBBO_DATUM_V2_EXACT_TRANSFORM.md).
//
// Everything that decides an address is integer arithmetic at a fixed scale
// of 10^30, so the same input gives the same Gobbo Voxel on every machine.
// The float helpers at the end (ECEF metres, the GHN frame, Gobbo Azimuth
// and Tilt, the segment walk) are for display and vectors and never decide
// an address.

import (
	"errors"
	"fmt"
	"math"
	"math/big"
	"strings"
)

const (
	// MaxDepth is the deepest level of the Gobbo Voxel tree.
	MaxDepth = 60
	// RootMeters is the edge of the root Gobbo Voxel in metres.
	RootMeters = 1_000_000_000.0
	// CenterMeters is the offset from ECEF to Gobbo coordinates in metres.
	CenterMeters = RootMeters / 2
)

// ErrOutsideRoot is returned for a point outside the root Gobbo Voxel.
var ErrOutsideRoot = errors.New("Point outside the root Gobbo Voxel")

func bi(v int64) *big.Int { return big.NewInt(v) }

func pow10(n int64) *big.Int { return new(big.Int).Exp(bi(10), bi(n), nil) }

// floorDiv is floor division for d > 0.
func floorDiv(n, d *big.Int) *big.Int { return new(big.Int).Div(n, d) }

// roundDiv is the one rounding rule: floor((2n + d) / (2d)), d > 0.
func roundDiv(n, d *big.Int) *big.Int {
	num := new(big.Int).Lsh(n, 1)
	num.Add(num, d)
	return floorDiv(num, new(big.Int).Lsh(d, 1))
}

func ceilDiv(n, d *big.Int) *big.Int {
	num := new(big.Int).Add(n, d)
	num.Sub(num, bi(1))
	return floorDiv(num, d)
}

func mul(a, b *big.Int) *big.Int { return new(big.Int).Mul(a, b) }
func add(a, b *big.Int) *big.Int { return new(big.Int).Add(a, b) }
func sub(a, b *big.Int) *big.Int { return new(big.Int).Sub(a, b) }
func neg(a *big.Int) *big.Int    { return new(big.Int).Neg(a) }

var (
	fxOne      = pow10(30)
	fxPerPm    = pow10(18)
	piFx       = mustDecimal("3.141592653589793238462643383279502884197")
	halfPiFx   = roundDiv(piFx, bi(2))
	wgs84AFx   = mustDecimal("6378137")
	wgs84BFx   = mustDecimal("6356752.314245")
	wgs84E2Fx  = sub(fxOne, roundDiv(mul(wgs84BFx, wgs84BFx), roundDiv(mul(wgs84AFx, wgs84AFx), fxOne)))
	oneMinusE2 = sub(fxOne, wgs84E2Fx)
	rootPm     = pow10(21)
	offsetPm   = mul(bi(5), pow10(20))
)

func mustDecimal(s string) *big.Int {
	v, err := ParseDecimalToFx(s)
	if err != nil {
		panic(err)
	}
	return v
}

func mulFx(a, b *big.Int) *big.Int { return roundDiv(mul(a, b), fxOne) }

// ParseDecimalToFx parses a plain decimal string ("-123.456", "42") to the
// 10^30 scale.
func ParseDecimalToFx(s string) (*big.Int, error) {
	t := strings.TrimSpace(s)
	negative := false
	if strings.HasPrefix(t, "-") || strings.HasPrefix(t, "+") {
		negative = t[0] == '-'
		t = t[1:]
	}
	intPart, frac, hasDot := strings.Cut(t, ".")
	if !allDigits(intPart) || (hasDot && !allDigits(frac)) {
		return nil, fmt.Errorf("invalid decimal string %q", s)
	}
	unscaled, _ := new(big.Int).SetString(intPart+frac, 10)
	f := int64(len(frac))
	var magnitude *big.Int
	if f <= 30 {
		magnitude = mul(unscaled, pow10(30-f))
	} else {
		magnitude = roundDiv(unscaled, pow10(f-30))
	}
	if negative {
		magnitude.Neg(magnitude)
	}
	return magnitude, nil
}

// Float64ToFx converts a float64 to the 10^30 scale, exactly (one rounding,
// only for negative binary exponents).
func Float64ToFx(v float64) (*big.Int, error) {
	if math.IsNaN(v) || math.IsInf(v, 0) {
		return nil, fmt.Errorf("non-finite input %v", v)
	}
	if v == 0 {
		return bi(0), nil
	}
	bits := math.Float64bits(v)
	rawExp := int((bits >> 52) & 0x7ff)
	frac := bits & 0x000fffffffffffff
	mantissa, e := frac, -1074
	if rawExp != 0 {
		mantissa, e = frac|(1<<52), rawExp-1075
	}
	m := mul(new(big.Int).SetUint64(mantissa), fxOne)
	var magnitude *big.Int
	if e >= 0 {
		magnitude = m.Lsh(m, uint(e))
	} else {
		magnitude = roundDiv(m, new(big.Int).Lsh(bi(1), uint(-e)))
	}
	if bits>>63 == 1 {
		magnitude.Neg(magnitude)
	}
	return magnitude, nil
}

// FxToPm converts 10^30-scale metres to integer picometres.
func FxToPm(fx *big.Int) *big.Int { return roundDiv(fx, fxPerPm) }

// EcefFloatToPm converts float64 metres to integer picometres.
func EcefFloatToPm(v float64) (*big.Int, error) {
	fx, err := Float64ToFx(v)
	if err != nil {
		return nil, err
	}
	return FxToPm(fx), nil
}

func sinTaylor(x *big.Int) *big.Int {
	x2 := mulFx(x, x)
	t := new(big.Int).Set(x)
	sum := new(big.Int).Set(x)
	for k := int64(1); t.Sign() != 0; k++ {
		t = mulFx(t, x2)
		t = roundDiv(t, bi(2*k*(2*k+1)))
		t.Neg(t)
		sum.Add(sum, t)
	}
	return sum
}

func cosTaylor(x *big.Int) *big.Int {
	x2 := mulFx(x, x)
	t := new(big.Int).Set(fxOne)
	sum := new(big.Int).Set(fxOne)
	for k := int64(1); ; k++ {
		t = mulFx(t, x2)
		t = roundDiv(t, bi((2*k-1)*(2*k)))
		t.Neg(t)
		if t.Sign() == 0 {
			return sum
		}
		sum.Add(sum, t)
	}
}

func reduceAngle(rad *big.Int) (*big.Int, int64) {
	k := roundDiv(rad, halfPiFx)
	r := sub(rad, mul(k, halfPiFx))
	return r, new(big.Int).Mod(k, bi(4)).Int64()
}

func sinFx(rad *big.Int) *big.Int {
	r, q := reduceAngle(rad)
	switch q {
	case 0:
		return sinTaylor(r)
	case 1:
		return cosTaylor(r)
	case 2:
		return neg(sinTaylor(r))
	}
	return neg(cosTaylor(r))
}

func cosFx(rad *big.Int) *big.Int {
	r, q := reduceAngle(rad)
	switch q {
	case 0:
		return cosTaylor(r)
	case 1:
		return neg(sinTaylor(r))
	case 2:
		return neg(cosTaylor(r))
	}
	return sinTaylor(r)
}

// EcefFxTrace holds every intermediate of the latitude, longitude, altitude
// to ECEF steps at the 10^30 scale. The conformance pack pins each one.
type EcefFxTrace struct {
	PhiFx, LambdaFx                              *big.Int
	SinPhiFx, CosPhiFx, SinLambdaFx, CosLambdaFx *big.Int
	WFx, NFx, NReducedFx                         *big.Int
	XFx, YFx, ZFx                                *big.Int
}

// LlaToEcefFxTrace takes latitude and longitude in degrees and altitude in
// metres (all at the 10^30 scale) to ECEF, in the frozen order of operations.
func LlaToEcefFxTrace(latFx, lonFx, altFx *big.Int) EcefFxTrace {
	d90, d180, d360 := mul(bi(90), fxOne), mul(bi(180), fxOne), mul(bi(360), fxOne)
	lat := latFx
	if lat.Cmp(neg(d90)) < 0 {
		lat = neg(d90)
	} else if lat.Cmp(d90) > 0 {
		lat = d90
	}
	lon := sub(new(big.Int).Mod(add(lonFx, d180), d360), d180)
	phi := roundDiv(mul(lat, piFx), d180)
	lambda := roundDiv(mul(lon, piFx), d180)
	s, c := sinFx(phi), cosFx(phi)
	sinL, cosL := sinFx(lambda), cosFx(lambda)
	t := sub(fxOne, mulFx(wgs84E2Fx, mulFx(s, s)))
	w := new(big.Int).Sqrt(mul(t, fxOne))
	n := roundDiv(mul(wgs84AFx, fxOne), w)
	nPlusAlt := add(n, altFx)
	nReduced := mulFx(n, oneMinusE2)
	return EcefFxTrace{
		PhiFx: phi, LambdaFx: lambda, SinPhiFx: s, CosPhiFx: c, SinLambdaFx: sinL, CosLambdaFx: cosL,
		WFx: w, NFx: n, NReducedFx: nReduced,
		XFx: mulFx(mulFx(nPlusAlt, c), cosL),
		YFx: mulFx(mulFx(nPlusAlt, c), sinL),
		ZFx: mulFx(add(nReduced, altFx), s),
	}
}

// EcefPm is a point in ECEF, integer picometres.
type EcefPm struct{ X, Y, Z *big.Int }

// LlaToEcefPm takes latitude and longitude in degrees and altitude in metres
// to ECEF integer picometres. This is the transform that decides the Gobbo
// Voxel.
func LlaToEcefPm(lat, lon, alt float64) (EcefPm, error) {
	var fx [3]*big.Int
	for i, v := range [3]float64{lat, lon, alt} {
		f, err := Float64ToFx(v)
		if err != nil {
			return EcefPm{}, err
		}
		fx[i] = f
	}
	t := LlaToEcefFxTrace(fx[0], fx[1], fx[2])
	return EcefPm{FxToPm(t.XFx), FxToPm(t.YFx), FxToPm(t.ZFx)}, nil
}

func gobboPm(p EcefPm) ([3]*big.Int, error) {
	g := [3]*big.Int{add(offsetPm, p.X), add(offsetPm, p.Y), add(offsetPm, p.Z)}
	for _, v := range g {
		if v.Sign() < 0 || v.Cmp(rootPm) >= 0 {
			return g, ErrOutsideRoot
		}
	}
	return g, nil
}

func axisIndex(g *big.Int, depth uint) *big.Int {
	total := new(big.Int).Lsh(bi(1), depth)
	ix := floorDiv(mul(g, total), rootPm)
	if ix.Sign() < 0 {
		return bi(0)
	}
	if ix.Cmp(total) >= 0 {
		return total.Sub(total, bi(1))
	}
	return ix
}

func minPm(index *big.Int, depth uint) *big.Int {
	return ceilDiv(mul(index, rootPm), new(big.Int).Lsh(bi(1), depth))
}

// PathIntFromGridCell is the integer path of grid cell (ix, iy, iz) at depth.
func PathIntFromGridCell(ix, iy, iz *big.Int, depth uint) *big.Int {
	path := new(big.Int)
	for level := int(depth) - 1; level >= 0; level-- {
		label := ix.Bit(level)<<2 | iy.Bit(level)<<1 | iz.Bit(level)
		path.Lsh(path, 3)
		path.Or(path, new(big.Int).SetUint64(uint64(label)))
	}
	return path
}

func gridCellFromPathInt(pathInt *big.Int, depth uint) [3]*big.Int {
	cell := [3]*big.Int{new(big.Int), new(big.Int), new(big.Int)}
	for level := int(depth) - 1; level >= 0; level-- {
		for axis := 0; axis < 3; axis++ {
			cell[axis].Lsh(cell[axis], 1)
			cell[axis].SetBit(cell[axis], 0, pathInt.Bit(level*3+2-axis))
		}
	}
	return cell
}

func clampDepth(depth int) uint {
	if depth < 0 {
		return 0
	}
	if depth > MaxDepth {
		return MaxDepth
	}
	return uint(depth)
}

func pathIntFromGobboPm(g [3]*big.Int, depth uint) *big.Int {
	return PathIntFromGridCell(axisIndex(g[0], depth), axisIndex(g[1], depth), axisIndex(g[2], depth), depth)
}

// PathIntFromEcefPm is the integer path of the Gobbo Voxel at depth that
// holds an ECEF point given in integer picometres.
func PathIntFromEcefPm(p EcefPm, depth int) (*big.Int, error) {
	g, err := gobboPm(p)
	if err != nil {
		return nil, err
	}
	return pathIntFromGobboPm(g, clampDepth(depth)), nil
}

// Voxel is a Gobbo Voxel address: the integer path and its depth, always
// together.
type Voxel struct {
	PathInt *big.Int
	Depth   int
}

// PathOct is the path as octal digits, one per level, left-padded to the
// depth.
func (v Voxel) PathOct() string {
	s, _ := PathIntToPathOct(v.PathInt, v.Depth)
	return s
}

func lookup(lat, lon, alt float64) ([3]*big.Int, error) {
	pm, err := LlaToEcefPm(lat, lon, alt)
	if err != nil {
		return [3]*big.Int{}, err
	}
	return gobboPm(pm)
}

// ComputeGobbo is the Gobbo Voxel at depth (0 to 60) that holds a point.
func ComputeGobbo(lat, lon, alt float64, depth int) (Voxel, error) {
	g, err := lookup(lat, lon, alt)
	if err != nil {
		return Voxel{}, err
	}
	d := clampDepth(depth)
	return Voxel{pathIntFromGobboPm(g, d), int(d)}, nil
}

func marginRadiusPm(precisionM float64) *big.Int {
	safe := 5.0
	if !math.IsNaN(precisionM) && !math.IsInf(precisionM, 0) {
		safe = math.Max(precisionM, 0.001)
	}
	pFx, _ := Float64ToFx(safe)
	return ceilDiv(mul(bi(23), pFx), mul(bi(20), fxPerPm))
}

func chooseDepth(g [3]*big.Int, precisionM float64) uint {
	r := marginRadiusPm(precisionM)
	start := -1
	needs := new(big.Int).Lsh(r, 1)
	for start < MaxDepth && needs.Cmp(rootPm) <= 0 {
		start++
		needs.Lsh(needs, 1)
	}
	for depth := start; depth >= 0; depth-- {
		total := new(big.Int).Lsh(bi(1), uint(depth))
		ok := true
		for _, p := range g {
			if floorDiv(mul(sub(p, r), total), rootPm).Cmp(floorDiv(mul(add(p, r), total), rootPm)) != 0 {
				ok = false
				break
			}
		}
		if ok {
			return uint(depth)
		}
	}
	return 0
}

// ComputeGobboHigh is the deepest Gobbo Voxel that fully holds a sphere of
// radius precisionM metres (with the 1.15 margin) around a point.
func ComputeGobboHigh(lat, lon, alt, precisionM float64) (Voxel, error) {
	g, err := lookup(lat, lon, alt)
	if err != nil {
		return Voxel{}, err
	}
	d := chooseDepth(g, precisionM)
	return Voxel{pathIntFromGobboPm(g, d), int(d)}, nil
}

// PathIntToPathOct turns an integer path into octal digits, left-padded to
// depth. It refuses a path that cannot be a Gobbo Voxel at that depth.
func PathIntToPathOct(pathInt *big.Int, depth int) (string, error) {
	if pathInt.Sign() < 0 {
		return "", errors.New("pathInt must be >= 0")
	}
	s := ""
	if pathInt.Sign() != 0 {
		s = pathInt.Text(8)
	}
	if depth <= 0 {
		if s == "" {
			return "0", nil
		}
		return "", errors.New("pathInt is not the root")
	}
	if len(s) > depth {
		return "", fmt.Errorf("pathInt has %d octal digits but depth is %d", len(s), depth)
	}
	return strings.Repeat("0", depth-len(s)) + s, nil
}

// PathOctToPathInt turns octal digits into the integer path. It refuses any
// character outside 0 to 7.
func PathOctToPathInt(pathOct string) (*big.Int, error) {
	if pathOct == "" {
		return bi(0), nil
	}
	for _, c := range pathOct {
		if c < '0' || c > '7' {
			return nil, fmt.Errorf("pathOct %q contains non-octal characters", pathOct)
		}
	}
	n, _ := new(big.Int).SetString(pathOct, 8)
	return n, nil
}

// BoundsPm is the exact extent of a Gobbo Voxel in Gobbo picometres: the
// lowest value inside on each axis, and the first value outside.
type BoundsPm struct{ Min, Max [3]*big.Int }

// VoxelBoundsPm gives the exact bounds of a Gobbo Voxel.
func VoxelBoundsPm(pathInt *big.Int, depth int) BoundsPm {
	if depth <= 0 {
		return BoundsPm{[3]*big.Int{bi(0), bi(0), bi(0)}, [3]*big.Int{pow10(21), pow10(21), pow10(21)}}
	}
	cell := gridCellFromPathInt(pathInt, uint(depth))
	var b BoundsPm
	for a := 0; a < 3; a++ {
		b.Min[a] = minPm(cell[a], uint(depth))
		b.Max[a] = minPm(add(cell[a], bi(1)), uint(depth))
	}
	return b
}

// VoxelCenterEcefPm is the centre of a Gobbo Voxel in ECEF integer
// picometres: the point inside it where its eight children meet.
func VoxelCenterEcefPm(pathInt *big.Int, depth int) EcefPm {
	if depth <= 0 {
		return EcefPm{bi(0), bi(0), bi(0)}
	}
	child := new(big.Int).Lsh(pathInt, 3)
	child.Add(child, bi(7))
	d := uint(depth + 1)
	cell := gridCellFromPathInt(child, d)
	return EcefPm{sub(minPm(cell[0], d), offsetPm), sub(minPm(cell[1], d), offsetPm), sub(minPm(cell[2], d), offsetPm)}
}

func gridIndexToMeters(index *big.Int, depth int) float64 {
	cell := RootMeters / math.Pow(2, float64(depth))
	low := new(big.Int).And(index, bi(4095))
	high := new(big.Int).Rsh(index, 12)
	return float64(float64(high.Int64())*(cell*4096)) + float64(float64(low.Int64())*cell)
}

// VoxelBoundsM gives the bounds of a Gobbo Voxel in Gobbo metres as float64,
// for display: min x, max x, min y, max y, min z, max z.
func VoxelBoundsM(pathInt *big.Int, depth int) [6]float64 {
	if depth <= 0 {
		return [6]float64{0, RootMeters, 0, RootMeters, 0, RootMeters}
	}
	c := gridCellFromPathInt(pathInt, uint(depth))
	var out [6]float64
	for a := 0; a < 3; a++ {
		out[a*2] = gridIndexToMeters(c[a], depth)
		out[a*2+1] = gridIndexToMeters(add(c[a], bi(1)), depth)
	}
	return out
}

// ---------------------------------------------------------------------------
// Float helpers: display and vectors only
// ---------------------------------------------------------------------------

// LlaToEcef takes latitude, longitude, altitude to ECEF metres in float64.
// For display and vectors; the address comes from LlaToEcefPm.
func LlaToEcef(lat, lon, alt float64) [3]float64 {
	const a, b = 6378137.0, 6356752.314245
	e2 := 1 - (b*b)/(a*a)
	lat = math.Max(-90, math.Min(90, lat))
	n := math.Mod(lon+180, 360)
	if n < 0 {
		n += 360
	}
	lon = n - 180
	phi := lat * math.Pi / 180
	lambda := lon * math.Pi / 180
	s, c := math.Sin(phi), math.Cos(phi)
	nn := a / math.Sqrt(1-e2*s*s)
	return [3]float64{(nn + alt) * c * math.Cos(lambda), (nn + alt) * c * math.Sin(lambda), (nn*(1-e2) + alt) * s}
}

// EcefToGobbo takes ECEF metres to Gobbo metres. It refuses a point outside
// the root Gobbo Voxel.
func EcefToGobbo(x, y, z float64) ([3]float64, error) {
	g := [3]float64{CenterMeters + x, CenterMeters + y, CenterMeters + z}
	for _, v := range g {
		if v < 0 || v >= RootMeters {
			return g, ErrOutsideRoot
		}
	}
	return g, nil
}

// GhnBasis is the local GHN frame at an ECEF point: unit vectors north
// (N-Line), east and down (G-Line, toward the Earth's centre).
type GhnBasis struct{ North, East, Down [3]float64 }

// GhnBasisFromEcef gives the GHN frame at an ECEF point in metres.
func GhnBasisFromEcef(x, y, z float64) GhnBasis {
	mag := func(v [3]float64) float64 { return math.Sqrt(v[0]*v[0] + v[1]*v[1] + v[2]*v[2]) }
	r := mag([3]float64{x, y, z})
	if r < 1e-10 {
		return GhnBasis{[3]float64{0, 0, 1}, [3]float64{0, 1, 0}, [3]float64{0, 0, -1}}
	}
	up := [3]float64{x / r, y / r, z / r}
	down := [3]float64{-up[0], -up[1], -up[2]}
	dot := up[2]
	north := [3]float64{0 - dot*up[0], 0 - dot*up[1], 1 - dot*up[2]}
	nMag := mag(north)
	if nMag < 1e-10 {
		dotY := up[1]
		north = [3]float64{0 - dotY*up[0], 1 - dotY*up[1], 0 - dotY*up[2]}
		nMag = mag(north)
		if up[2] < 0 {
			north = [3]float64{-north[0], -north[1], -north[2]}
		}
	}
	north = [3]float64{north[0] / nMag, north[1] / nMag, north[2] / nMag}
	east := [3]float64{
		down[1]*north[2] - down[2]*north[1],
		down[2]*north[0] - down[0]*north[2],
		down[0]*north[1] - down[1]*north[0],
	}
	eMag := mag(east)
	return GhnBasis{north, [3]float64{east[0] / eMag, east[1] / eMag, east[2] / eMag}, down}
}

// TwoTd is the Gobbo Azimuth (traverse), Gobbo Tilt and distance of an ECEF
// offset.
type TwoTd struct{ TraverseDeg, TiltDeg, DistanceM float64 }

// EcefOffsetToTwoTd measures traverse as the angle in the X-Y plane from -X
// (0 to 360 degrees) and tilt as the angle from -Z toward +Z (0 to 180).
func EcefOffsetToTwoTd(dx, dy, dz float64) TwoTd {
	d := math.Sqrt(dx*dx + dy*dy + dz*dz)
	if d < 1e-10 {
		return TwoTd{}
	}
	tilt := math.Acos(math.Max(-1, math.Min(1, -dz/d))) * 180 / math.Pi
	traverse := 0.0
	if math.Sqrt(dx*dx+dy*dy) >= 1e-10 {
		traverse = math.Atan2(dy, -dx) * 180 / math.Pi
		if traverse < 0 {
			traverse += 360
		}
	}
	return TwoTd{traverse, tilt, d}
}

// TraverseVoxelsBetweenEcef lists, in order, the Gobbo Voxels (integer paths
// at depth, 1 to 60) that the straight ECEF segment from start to end passes
// through.
func TraverseVoxelsBetweenEcef(start, end [3]float64, depth int) ([]*big.Int, error) {
	if depth < 1 || depth > MaxDepth {
		return nil, errors.New("depth must be 1-60")
	}
	const eps = 1e-9
	g0, err := EcefToGobbo(start[0], start[1], start[2])
	if err != nil {
		return nil, err
	}
	g1, err := EcefToGobbo(end[0], end[1], end[2])
	if err != nil {
		return nil, err
	}
	n := math.Pow(2, float64(depth))
	h := RootMeters / n
	var d, idx, step [3]float64
	still := true
	for a := 0; a < 3; a++ {
		d[a] = g1[a] - g0[a]
		if math.Abs(d[a]) >= eps {
			still = false
		}
		pm, err := EcefFloatToPm(start[a])
		if err != nil {
			return nil, err
		}
		idx[a] = float64(axisIndex(add(pm, offsetPm), uint(depth)).Int64())
	}
	cell := func() *big.Int {
		return PathIntFromGridCell(bi(int64(idx[0])), bi(int64(idx[1])), bi(int64(idx[2])), uint(depth))
	}
	if still {
		return []*big.Int{cell()}, nil
	}
	inf := math.Inf(1)
	tMax, tDelta := [3]float64{inf, inf, inf}, [3]float64{inf, inf, inf}
	for a := 0; a < 3; a++ {
		if d[a] > eps {
			step[a] = 1
		} else if d[a] < -eps {
			step[a] = -1
		}
		if math.Abs(d[a]) > eps {
			tDelta[a] = h / math.Abs(d[a])
		}
		// float64() keeps each product a separate rounding on every CPU.
		if step[a] > 0 {
			tMax[a] = (float64((idx[a]+1)*h) - g0[a]) / d[a]
		} else if step[a] < 0 {
			tMax[a] = (float64(idx[a]*h) - g0[a]) / d[a]
		}
	}
	var out []*big.Int
	t := 0.0
	maxSteps := n*4 + 32
	for iter := 0.0; iter < maxSteps; iter++ {
		if idx[0] < 0 || idx[1] < 0 || idx[2] < 0 || idx[0] >= n || idx[1] >= n || idx[2] >= n {
			break
		}
		tNext := math.Min(math.Min(tMax[0], tMax[1]), math.Min(tMax[2], 1))
		if tNext > t+eps {
			out = append(out, cell())
		}
		if tNext >= 1-eps {
			break
		}
		t = tNext
		tol := float64(eps * (1 + math.Abs(tNext)))
		for a := 0; a < 3; a++ {
			if math.Abs(tMax[a]-tNext) <= tol && step[a] != 0 {
				idx[a] += step[a]
				tMax[a] += tDelta[a]
			}
		}
	}
	return out, nil
}

// CanonicalV1Input is the input of the retired stampv:1 canonical string.
// Kept only to check the ids of STAMPs minted before stampv:2; never mint
// with it.
type CanonicalV1Input struct {
	PathOct     *string
	PathInt     string
	Depth       int64
	Temporal    string
	Assignment  string
	Metric      string
	Point       string
	PointValue  *string
	Lat         *float64
	Lon         *float64
	Alt         *float64
	Source      string
	CreatedAtMs int64
}

// ToCanonicalStringV1 writes the retired stampv:1 canonical string.
func ToCanonicalStringV1(s CanonicalV1Input) (string, error) {
	num := func(p *float64) (string, error) {
		if p == nil {
			return "", nil
		}
		return JSNumberString(*p)
	}
	lat, err := num(s.Lat)
	if err != nil {
		return "", err
	}
	lon, err := num(s.Lon)
	if err != nil {
		return "", err
	}
	alt, err := num(s.Alt)
	if err != nil {
		return "", err
	}
	return strings.Join([]string{
		"datumId:" + DatumID,
		"pathOct:" + deref(s.PathOct),
		"pathInt:" + s.PathInt,
		fmt.Sprintf("depth:%d", s.Depth),
		"temporal:" + s.Temporal,
		"assignment:" + s.Assignment,
		"metric:" + s.Metric,
		"point:" + s.Point,
		"pointValue:" + deref(s.PointValue),
		"lat:" + lat,
		"lon:" + lon,
		"alt:" + alt,
		"source:" + s.Source,
		fmt.Sprintf("createdAt:%d", s.CreatedAtMs),
	}, "\n"), nil
}

// StampIDV1 is the stamp_id of the retired stampv:1 canonical string.
func StampIDV1(s CanonicalV1Input) (string, error) {
	c, err := ToCanonicalStringV1(s)
	if err != nil {
		return "", err
	}
	return ComputeStampID(c), nil
}
