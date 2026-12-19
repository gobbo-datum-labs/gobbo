// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

package gobbo

// The size line: identity epoch 4, stampv:4, factv:2 and stampvec:2.
// Normative text: spec/STAMP_LINE_4.md. Conformance vectors:
// conformance/stamp-line-4-vectors.json.
//
// Nothing here changes an earlier line. Every function gives the one answer
// the standard defines or returns an error; none substitutes a default.

import (
	"errors"
	"fmt"
	"math"
	"math/big"
	"regexp"
	"strconv"
	"strings"
	"unicode/utf8"
)

const (
	StampLine4  = "stampv:4"
	FactLine2   = "factv:2"
	VectorLine2 = "stampvec:2"
	// VectorTimeLevelIndex is the index of the time level in the vector.
	VectorTimeLevelIndex = 27
)

func line4Err(msg string) error { return errors.New("gobbo line 4: " + msg) }

// ---- Decimal text (section 3) ----

var decimalRe = regexp.MustCompile(`^([+-]?)(?:([0-9]+)\.?([0-9]*)|\.([0-9]+))(?:[eE]([+-]?[0-9]+))?$`)

// DecimalFx reads a number written as decimal text, at the 10^30 scale.
func DecimalFx(text string) (*big.Int, error) {
	t := strings.Trim(text, " ")
	var m []string
	if len(t) >= 1 && len(t) <= 64 {
		m = decimalRe.FindStringSubmatch(t)
	}
	if m == nil {
		return nil, line4Err("not a decimal number as this line reads it")
	}
	whole, frac := m[2], m[3]
	if m[4] != "" {
		whole, frac = "", m[4]
	}
	exp := int64(0)
	if m[5] != "" {
		e, err := strconv.ParseInt(m[5], 10, 64)
		if err != nil || e < -99 || e > 99 {
			return nil, line4Err("the exponent of a decimal text must be from -99 to 99")
		}
		exp = e
	}
	digits := whole + frac
	if digits == "" {
		digits = "0"
	}
	unscaled, _ := new(big.Int).SetString(digits, 10)
	shift := exp - int64(len(frac)) + 30
	var magnitude *big.Int
	if shift >= 0 {
		magnitude = mul(unscaled, pow10(shift))
	} else {
		magnitude = roundDiv(unscaled, pow10(-shift))
	}
	if m[1] == "-" {
		return neg(magnitude), nil
	}
	return magnitude, nil
}

// Float64FromFx is the float64 nearest to fx / 10^30, ties to even, found by
// whole numbers.
func Float64FromFx(fx *big.Int) float64 {
	if fx.Sign() == 0 {
		return 0
	}
	n := new(big.Int).Abs(fx)
	e := n.BitLen() - fxOne.BitLen() - 53
	top, low := new(big.Int).Lsh(bi(1), 53), new(big.Int).Lsh(bi(1), 52)
	var m, rem, den *big.Int
	for {
		num := n
		den = fxOne
		if e >= 0 {
			den = new(big.Int).Lsh(fxOne, uint(e))
		} else {
			num = new(big.Int).Lsh(n, uint(-e))
		}
		m, rem = new(big.Int).QuoRem(num, den, new(big.Int))
		if m.Cmp(top) >= 0 {
			e++
		} else if m.Cmp(low) < 0 {
			e--
		} else {
			break
		}
	}
	twice := new(big.Int).Lsh(rem, 1)
	if c := twice.Cmp(den); c > 0 || (c == 0 && m.Bit(0) == 1) {
		m = add(m, bi(1))
	}
	if m.Cmp(top) == 0 {
		m = low
		e++
	}
	bits := uint64(e+52+1023)<<52 | sub(m, low).Uint64()
	if fx.Sign() < 0 {
		bits |= 1 << 63
	}
	return math.Float64frombits(bits)
}

// DecimalFloat64 is the float64 of a decimal text.
func DecimalFloat64(text string) (float64, error) {
	fx, err := DecimalFx(text)
	if err != nil {
		return 0, err
	}
	return Float64FromFx(fx), nil
}

// ---- Identity epoch 4: the size of the stated error (section 4) ----

// SizeDepth is the deepest depth whose Gobbo Voxel edge is at least the
// width of the error.
func SizeDepth(rPm *big.Int) (int, error) {
	if rPm == nil || rPm.Sign() < 1 {
		return 0, line4Err("error radius must be at least one picometre")
	}
	width := new(big.Int).Lsh(rPm, 1)
	depth := 0
	for depth < MaxDepth && new(big.Int).Lsh(width, uint(depth+1)).Cmp(rootPm) <= 0 {
		depth++
	}
	return depth, nil
}

func gridNumbers4(lat, lon float64, alt *float64) ([3]*big.Int, error) {
	if alt == nil {
		return gridPm3(lat, lon, 0)
	}
	return gridPm3(lat, lon, *alt)
}

func gridText4(latText, lonText string, altText *string) ([3]*big.Int, error) {
	var none [3]*big.Int
	latFx, err := DecimalFx(latText)
	if err != nil {
		return none, err
	}
	lonFx, err := DecimalFx(lonText)
	if err != nil {
		return none, err
	}
	altFx := bi(0)
	if altText != nil {
		if altFx, err = DecimalFx(*altText); err != nil {
			return none, err
		}
	}
	within := func(v *big.Int, limit int64) bool {
		return new(big.Int).Abs(v).Cmp(mul(bi(limit), fxOne)) <= 0
	}
	if !within(latFx, 90) {
		return none, line4Err("latitude must be from -90 to 90")
	}
	if !within(lonFx, 180) {
		return none, line4Err("longitude must be from -180 to 180")
	}
	// Nothing farther than the datum edge from the ellipsoid can be inside the datum.
	if !within(altFx, 1_000_000_000) {
		return none, line4Err("the position is outside the datum")
	}
	t := LlaToEcefFxTrace(latFx, lonFx, altFx)
	g, err := gobboPm(EcefPm{FxToPm(t.XFx), FxToPm(t.YFx), FxToPm(t.ZFx)})
	if err != nil {
		return none, line4Err("the position is outside the datum")
	}
	return g, nil
}

func depthFor4(errorM *float64) (int, error) {
	if errorM == nil {
		return MaxDepth, nil
	}
	r, err := ErrorRadiusPm(*errorM)
	if err != nil {
		return 0, err
	}
	return SizeDepth(r)
}

// VoxelForError4 is the Gobbo Voxel of a position given as numbers: the
// stated position at the size the stated error calls for. A nil alt means
// the height is not stated; a nil errorM means the error is not stated (the
// position is read as exact, depth 60).
func VoxelForError4(lat, lon float64, alt, errorM *float64) (Voxel, error) {
	g, err := gridNumbers4(lat, lon, alt)
	if err != nil {
		return Voxel{}, err
	}
	depth, err := depthFor4(errorM)
	if err != nil {
		return Voxel{}, err
	}
	return Voxel{PathInt: pathIntFromGobboPm(g, uint(depth)), Depth: depth}, nil
}

// VoxelForText is the Gobbo Voxel of a position given as letters. A nil
// altText means the height is not stated; a nil errorText means the error is
// not stated.
func VoxelForText(latText, lonText string, altText, errorText *string) (Voxel, error) {
	g, err := gridText4(latText, lonText, altText)
	if err != nil {
		return Voxel{}, err
	}
	var errorM *float64
	if errorText != nil {
		e, err := DecimalFloat64(*errorText)
		if err != nil {
			return Voxel{}, err
		}
		errorM = &e
	}
	depth, err := depthFor4(errorM)
	if err != nil {
		return Voxel{}, err
	}
	return Voxel{PathInt: pathIntFromGobboPm(g, uint(depth)), Depth: depth}, nil
}

// ---- Time: nested UTC cells (section 5) ----

var timeRe = regexp.MustCompile(
	`^([0-9]{4})(?:-([0-9]{2})(?:-([0-9]{2})(?:[T ]([0-9]{2})(?::([0-9]{2})(?::([0-9]{2})(?:\.([0-9]{1,15}))?)?)?(Z)?)?)?)?$`)

var (
	fsPerSecond = pow10(15)
	fsPerMs     = pow10(12)
	unixUnits   = map[string]int64{"s": 0, "ms": 3, "us": 6, "ns": 9, "fs": 15}
)

func floorDiv64(a, b int64) int64 {
	q := a / b
	if (a%b != 0) && ((a < 0) != (b < 0)) {
		q--
	}
	return q
}

func daysFromCivil(y, m, d int64) int64 {
	if m <= 2 {
		y--
	}
	era := floorDiv64(y, 400)
	yoe := y - era*400
	shift := int64(9)
	if m > 2 {
		shift = -3
	}
	doy := (153*(m+shift)+2)/5 + d - 1
	doe := yoe*365 + yoe/4 - yoe/100 + doy
	return era*146097 + doe - 719468
}

func civilFromDays(days int64) (int64, int64, int64) {
	z := days + 719468
	era := floorDiv64(z, 146097)
	doe := z - era*146097
	yoe := (doe - doe/1460 + doe/36524 - doe/146096) / 365
	doy := doe - (365*yoe + yoe/4 - yoe/100)
	mp := (5*doy + 2) / 153
	d := doy - (153*mp+2)/5 + 1
	m := mp - 9
	if mp < 10 {
		m = mp + 3
	}
	y := yoe + era*400
	if m <= 2 {
		y++
	}
	return y, m, d
}

func daysInMonth(y, m int64) int64 {
	switch m {
	case 2:
		if y%4 == 0 && (y%100 != 0 || y%400 == 0) {
			return 29
		}
		return 28
	case 4, 6, 9, 11:
		return 30
	}
	return 31
}

// TimeCell is one UTC time cell: the whole year, month, day, hour, minute,
// second or decimal of a second.
type TimeCell struct {
	// Text is the canonical text, as hashed.
	Text string
	// Level is 1 year, 2 month, 3 day, 4 hour, 5 minute, 6 second, 6 + n for
	// n decimals of a second.
	Level int
	// StartFs is the first instant of the cell, in femtoseconds from
	// 1970-01-01T00:00:00 UTC.
	StartFs *big.Int
	// EndFs is the first instant after the cell, in the same count.
	EndFs *big.Int
}

// ParseTimeCell is the time cell a text names; anything else is refused.
func ParseTimeCell(text string) (TimeCell, error) {
	m := timeRe.FindStringSubmatch(text)
	if m == nil {
		return TimeCell{}, line4Err("not a time as this line reads it")
	}
	num := func(s string, absent int64) int64 {
		if s == "" {
			return absent
		}
		v, _ := strconv.ParseInt(s, 10, 64)
		return v
	}
	y, mo, d := num(m[1], 0), num(m[2], 1), num(m[3], 1)
	h, mi, s := num(m[4], 0), num(m[5], 0), num(m[6], 0)
	frac := m[7]
	if mo < 1 || mo > 12 || d < 1 || d > daysInMonth(y, mo) || h > 23 || mi > 59 || s > 59 {
		return TimeCell{}, line4Err("not a time as this line reads it")
	}
	level := 1
	for _, part := range m[2:7] {
		if part != "" {
			level++
		}
	}
	level += len(frac)
	dayFs := mul(bi(86400), fsPerSecond)
	seconds := add(mul(bi(daysFromCivil(y, mo, d)), bi(86400)), bi(h*3600+mi*60+s))
	start := mul(seconds, fsPerSecond)
	if frac != "" {
		f, _ := new(big.Int).SetString(frac, 10)
		start = add(start, mul(f, pow10(int64(15-len(frac)))))
	}
	var end *big.Int
	switch level {
	case 1:
		end = mul(bi(daysFromCivil(y+1, 1, 1)), dayFs)
	case 2:
		if mo == 12 {
			end = mul(bi(daysFromCivil(y+1, 1, 1)), dayFs)
		} else {
			end = mul(bi(daysFromCivil(y, mo+1, 1)), dayFs)
		}
	case 3:
		end = add(start, dayFs)
	case 4:
		end = add(start, mul(bi(3600), fsPerSecond))
	case 5:
		end = add(start, mul(bi(60), fsPerSecond))
	default:
		end = add(start, pow10(int64(15-(level-6))))
	}
	canonical := m[1]
	for k, sep := range []string{"-", "-", "T", ":", ":"} {
		if m[k+2] != "" {
			canonical += sep + m[k+2]
		}
	}
	if frac != "" {
		canonical += "." + frac
	}
	return TimeCell{Text: canonical, Level: level, StartFs: start, EndFs: end}, nil
}

// TimeCellFromUnix is the time cell of a Unix count in a stated unit: s, ms,
// us, ns or fs.
func TimeCellFromUnix(count *big.Int, unit string) (TimeCell, error) {
	if count == nil {
		return TimeCell{}, line4Err("a Unix count must be a whole number")
	}
	n, ok := unixUnits[unit]
	if !ok {
		return TimeCell{}, line4Err("the unit of a Unix count must be s, ms, us, ns or fs")
	}
	scale := pow10(n)
	seconds := floorDiv(count, scale)
	frac := sub(count, mul(seconds, scale))
	days := floorDiv(seconds, bi(86400))
	sod := sub(seconds, mul(days, bi(86400))).Int64()
	if days.Cmp(bi(-800000)) < 0 || days.Cmp(bi(3000000)) > 0 {
		return TimeCell{}, line4Err("the year of a time must be from 0000 to 9999")
	}
	y, mo, d := civilFromDays(days.Int64())
	if y < 0 || y > 9999 {
		return TimeCell{}, line4Err("the year of a time must be from 0000 to 9999")
	}
	text := fmt.Sprintf("%04d-%02d-%02dT%02d:%02d:%02d", y, mo, d, sod/3600, sod%3600/60, sod%60)
	if n > 0 {
		digits := frac.String()
		text += "." + strings.Repeat("0", int(n)-len(digits)) + digits
	}
	return ParseTimeCell(text)
}

// TimeContains reports whether time cell A contains time cell B.
func TimeContains(a, b string) (bool, error) {
	ca, err := ParseTimeCell(a)
	if err != nil {
		return false, err
	}
	cb, err := ParseTimeCell(b)
	if err != nil {
		return false, err
	}
	return ca.StartFs.Cmp(cb.StartFs) <= 0 && cb.EndFs.Cmp(ca.EndFs) <= 0, nil
}

// ---- stampv:4 and factv:2 (sections 6 and 7) ----

// Stamp4 is everything a producer states about one fact (section 6.1). Nil
// pointers mean absent; a nil PositionError means "not stated" and a nil Alt
// means the height is not stated.
type Stamp4 struct {
	PathInt *big.Int
	Depth   int64
	// Temporal is the time cell, as text (section 5).
	Temporal      string
	Assignment    string
	Metric        string
	Point         string
	PointValue    *string
	Lat           *float64
	Lon           *float64
	Alt           *float64
	LatText       *string
	LonText       *string
	AltText       *string
	PositionError *float64
	PointError    *float64
	FactKind      string
	Source        string
	CreatedAtMs   int64
}

// checkText4: text exactly as written (6.2): well-formed, no control
// character, nothing changed.
func checkText4(key, value string) error {
	if !utf8.ValidString(value) {
		return line4Err(key + " is not well-formed text")
	}
	for _, r := range value {
		if r <= 0x1F || r == 0x7F {
			return line4Err(key + " holds a control character")
		}
	}
	return nil
}

func text4(key, value string) (string, error) {
	if err := checkText4(key, value); err != nil {
		return "", err
	}
	return line3(key, value), nil
}

func checkFactKind4(factKind string) error {
	for _, k := range Line3FactKinds {
		if k == factKind {
			return nil
		}
	}
	return line4Err("factKind must be one of " + strings.Join(Line3FactKinds[:], ", "))
}

func (l *lines3) shared4(s Stamp4) {
	if err := checkAddress3(s.PathInt, s.Depth); err != nil {
		l.add("", err)
		return
	}
	l.add(line3("pathInt", s.PathInt.String()), nil)
	l.add(line3("depth", strconv.FormatInt(s.Depth, 10)), nil)
	cell, err := ParseTimeCell(s.Temporal)
	l.add(line3("temporal", cell.Text), err)
	l.add(text4("assignment", s.Assignment))
	l.add(text4("metric", s.Metric))
	l.add(text4("point", s.Point))
}

// CanonicalString4 is the stampv:4 canonical string.
func CanonicalString4(s Stamp4) (string, error) {
	if err := checkFactKind4(s.FactKind); err != nil {
		return "", err
	}
	positionError := NotStated
	if s.PositionError != nil {
		if _, err := ErrorRadiusPm(*s.PositionError); err != nil {
			return "", err
		}
		positionError, _ = JSNumberString(*s.PositionError)
	}
	if pe := s.PointError; pe != nil && (math.IsNaN(*pe) || math.IsInf(*pe, 0) || *pe < 0) {
		return "", line4Err("pointError must be finite and 0 or greater")
	}
	l := &lines3{out: []string{StampLine4, line3("datumId", DatumID), line3("epoch", "4")}}
	l.shared4(s)
	l.add(text4("pointValue", deref(s.PointValue)))
	l.add(number3("lat", s.Lat))
	l.add(number3("lon", s.Lon))
	l.add(number3("alt", s.Alt))
	l.add(text4("latText", deref(s.LatText)))
	l.add(text4("lonText", deref(s.LonText)))
	l.add(text4("altText", deref(s.AltText)))
	l.add(line3("positionError", positionError), nil)
	l.add(number3("pointError", s.PointError))
	l.add(line3("factKind", s.FactKind), nil)
	l.add(text4("source", s.Source))
	c, err := checkTime3("createdAt", s.CreatedAtMs)
	l.add(line3("createdAt", c), err)
	if l.err != nil {
		return "", l.err
	}
	return strings.Join(l.out, "\n"), nil
}

// StampID4 is the record ID: SHA-256 of the stampv:4 canonical string.
func StampID4(s Stamp4) (string, error) {
	c, err := CanonicalString4(s)
	if err != nil {
		return "", err
	}
	return ComputeStampID(c), nil
}

// FactCanonicalString4 is the factv:2 canonical string. It reads only the
// address, the time and the Assignment, Metric and Point of s.
func FactCanonicalString4(s Stamp4) (string, error) {
	l := &lines3{out: []string{FactLine2, line3("datumId", DatumID)}}
	l.shared4(s)
	if l.err != nil {
		return "", l.err
	}
	return strings.Join(l.out, "\n"), nil
}

// FactID4 is the fact ID: the same for every record of the same fact.
func FactID4(s Stamp4) (string, error) {
	c, err := FactCanonicalString4(s)
	if err != nil {
		return "", err
	}
	return ComputeStampID(c), nil
}

// StampVector4 returns the STAMP vector of a record of this line
// (stampvec:2, section 10): the stampvec:1 vector with the time read from
// the time cell (indices 7, 8 and 27) and the letters hashed exactly as
// written.
func StampVector4(s Stamp4) ([]float64, error) {
	if _, err := CanonicalString4(s); err != nil {
		return nil, err
	}
	cell, err := ParseTimeCell(s.Temporal)
	if err != nil {
		return nil, err
	}
	source := s.Source
	v, err := buildStampVector(StampVectorInput{
		PathInt:        s.PathInt.String(),
		Depth:          s.Depth,
		Temporal:       "0",
		Assignment:     s.Assignment,
		Metric:         s.Metric,
		Point:          s.Point,
		PointValue:     s.PointValue,
		Lat:            s.Lat,
		Lon:            s.Lon,
		Alt:            s.Alt,
		Source:         &source,
		CreatedAtMs:    s.CreatedAtMs,
		PointError:     s.PointError,
		PositionErrorM: s.PositionError,
		FactKind:       s.FactKind,
	}, true)
	if err != nil {
		return nil, err
	}
	startMs := floorDiv(cell.StartFs, fsPerMs)
	v[7] = float64(startMs.Int64())
	v[8] = float64(sub(cell.StartFs, mul(startMs, fsPerMs)).Int64())
	v[VectorTimeLevelIndex] = float64(cell.Level)
	return v, nil
}

// ---- Comparing two Gobbo Voxels (section 11) ----

const (
	RelationSame    = "same"
	RelationAHoldsB = "a_holds_b"
	RelationBHoldsA = "b_holds_a"
	RelationApart   = "apart"
)

// VoxelComparison is two Gobbo Voxels side by side: the sure fact first,
// then the distance.
type VoxelComparison struct {
	// Relation is same, a_holds_b, b_holds_a or apart.
	Relation string
	// CentrePm is centre to centre, whole picometres (rounded down).
	CentrePm *big.Int
	// EdgeAPm and EdgeBPm are the edges, whole picometres (rounded down).
	EdgeAPm *big.Int
	EdgeBPm *big.Int
}

func centreUnits4(pathInt *big.Int, depth int64) [3]*big.Int {
	index := [3]*big.Int{bi(0), bi(0), bi(0)}
	for level := int64(0); level < depth; level++ {
		at := uint(3 * (depth - 1 - level))
		for axis := 0; axis < 3; axis++ {
			index[axis] = add(new(big.Int).Lsh(index[axis], 1), bi(int64(pathInt.Bit(int(at)+2-axis))))
		}
	}
	var out [3]*big.Int
	for axis := range index {
		out[axis] = new(big.Int).Lsh(add(new(big.Int).Lsh(index[axis], 1), bi(1)), uint(MaxDepth-depth))
	}
	return out
}

// CompareVoxels compares two Gobbo Voxels by whole numbers (section 11).
// Two records in the same Gobbo Voxel are at the same location. Otherwise
// the distance is centre to centre, and each edge says how far a fact may
// sit from its centre. Nothing else is worked out here.
func CompareVoxels(pathA *big.Int, depthA int64, pathB *big.Int, depthB int64) (VoxelComparison, error) {
	aHoldsB, err := VoxelContains(pathA, depthA, pathB, depthB)
	if err != nil {
		return VoxelComparison{}, err
	}
	bHoldsA, _ := VoxelContains(pathB, depthB, pathA, depthA)
	relation := RelationApart
	switch {
	case aHoldsB && bHoldsA:
		relation = RelationSame
	case aHoldsB:
		relation = RelationAHoldsB
	case bHoldsA:
		relation = RelationBHoldsA
	}
	a, b := centreUnits4(pathA, depthA), centreUnits4(pathB, depthB)
	squared := bi(0)
	for axis := 0; axis < 3; axis++ {
		delta := sub(b[axis], a[axis])
		squared = add(squared, mul(delta, delta))
	}
	scaled := new(big.Int).Rsh(mul(squared, mul(rootPm, rootPm)), 122)
	return VoxelComparison{
		Relation: relation,
		CentrePm: new(big.Int).Sqrt(scaled),
		EdgeAPm:  new(big.Int).Rsh(rootPm, uint(depthA)),
		EdgeBPm:  new(big.Int).Rsh(rootPm, uint(depthB)),
	}, nil
}

// ---- Making a record (section 9) ----

// RecordInput4 is what a producer states about one fact. The position is
// numbers (Lat, Lon and, when it is stated, Alt) or letters (LatText,
// LonText and, when it is stated, AltText), never both. The position error
// is a number or letters, or neither when none was recorded. Point is text
// as written; a float64 is first written with JSNumberString and a whole
// number as its digits.
type RecordInput4 struct {
	Time              string
	Assignment        string
	Metric            string
	Point             string
	Source            string
	CreatedAtMs       int64
	FactKind          string
	Lat               *float64
	Lon               *float64
	Alt               *float64
	LatText           *string
	LonText           *string
	AltText           *string
	PositionError     *float64
	PositionErrorText *string
	PointError        *float64
	PointValue        *string
}

// Record4 is one fact with its identities: what a producer stores and sends.
type Record4 struct {
	Stamp Stamp4
	// StampID is the record ID (stampv:4).
	StampID string
	// FactID is the fact ID (factv:2).
	FactID string
	// Address is the written address of the Gobbo Voxel (gv1).
	Address string
}

// MakeRecord4 makes a record of the size line from what a producer states.
func MakeRecord4(i RecordInput4) (Record4, error) {
	none := Record4{}
	numbers := i.Lat != nil || i.Lon != nil || i.Alt != nil
	letters := i.LatText != nil || i.LonText != nil || i.AltText != nil
	if numbers == letters {
		return none, line4Err("the position is given as numbers or as letters, one of the two")
	}
	if i.PositionError != nil && i.PositionErrorText != nil {
		return none, line4Err("the position error is given as a number or as letters, not both")
	}
	errorM := i.PositionError
	if i.PositionErrorText != nil {
		e, err := DecimalFloat64(*i.PositionErrorText)
		if err != nil {
			return none, err
		}
		errorM = &e
	}
	if errorM != nil {
		if _, err := ErrorRadiusPm(*errorM); err != nil {
			return none, err
		}
	}
	var g [3]*big.Int
	var err error
	lat, lon, alt := i.Lat, i.Lon, i.Alt
	if letters {
		if i.LatText == nil || i.LonText == nil {
			return none, line4Err("latitude and longitude are both needed")
		}
		if g, err = gridText4(*i.LatText, *i.LonText, i.AltText); err != nil {
			return none, err
		}
		la, _ := DecimalFloat64(*i.LatText)
		lo, _ := DecimalFloat64(*i.LonText)
		lat, lon = &la, &lo
		if i.AltText != nil {
			al, _ := DecimalFloat64(*i.AltText)
			alt = &al
		}
	} else {
		if i.Lat == nil || i.Lon == nil {
			return none, line4Err("latitude and longitude are both needed")
		}
		if g, err = gridNumbers4(*i.Lat, *i.Lon, i.Alt); err != nil {
			return none, err
		}
	}
	depth, err := depthFor4(errorM)
	if err != nil {
		return none, err
	}
	cell, err := ParseTimeCell(i.Time)
	if err != nil {
		return none, err
	}
	pathInt := pathIntFromGobboPm(g, uint(depth))
	stamp := Stamp4{
		PathInt: pathInt, Depth: int64(depth), Temporal: cell.Text, Assignment: i.Assignment, Metric: i.Metric,
		Point: i.Point, PointValue: i.PointValue, Lat: lat, Lon: lon, Alt: alt, LatText: i.LatText,
		LonText: i.LonText, AltText: i.AltText, PositionError: errorM, PointError: i.PointError,
		FactKind: i.FactKind, Source: i.Source, CreatedAtMs: i.CreatedAtMs,
	}
	stampID, err := StampID4(stamp)
	if err != nil {
		return none, err
	}
	factID, err := FactID4(stamp)
	if err != nil {
		return none, err
	}
	address, err := FormatAddress(pathInt, int64(depth))
	if err != nil {
		return none, err
	}
	return Record4{Stamp: stamp, StampID: stampID, FactID: factID, Address: address}, nil
}

// ---- A table (section 12) ----

// TableRoles says how the columns of a table are read. Columns are named by
// their exact header text. Height and Error are nil when the table has no
// such column. A nil Metrics means every column that is not a role.
type TableRoles struct {
	Lat         string
	Lon         string
	Time        string
	Assignment  string
	Height      *string
	Error       *string
	Metrics     []string
	Source      string
	CreatedAtMs int64
	FactKind    string
}

// RefusedRow is a row that made no record: its number (from 0) and why.
type RefusedRow struct {
	Row    int
	Reason string
}

// TableResult is what a table gives: its records in order, and every row it
// refused.
type TableResult struct {
	Records []Record4
	Refused []RefusedRow
}

func hasDuplicates(names []string) bool {
	seen := map[string]bool{}
	for _, n := range names {
		if seen[n] {
			return true
		}
		seen[n] = true
	}
	return false
}

// RecordsFromTable makes one record for every value cell of a table of
// letters (section 12).
func RecordsFromTable(header []string, rows [][]string, roles TableRoles) (TableResult, error) {
	none := TableResult{}
	at := map[string]int{}
	for k, n := range header {
		if err := checkText4("a header cell", n); err != nil {
			return none, err
		}
		at[n] = k
	}
	if hasDuplicates(header) {
		return none, line4Err("two columns have the same header")
	}
	roleNames := []string{roles.Lat, roles.Lon, roles.Time, roles.Assignment}
	if roles.Height != nil {
		roleNames = append(roleNames, *roles.Height)
	}
	if roles.Error != nil {
		roleNames = append(roleNames, *roles.Error)
	}
	if hasDuplicates(roleNames) {
		return none, line4Err("one column is named for two roles")
	}
	isRole := map[string]bool{}
	for _, n := range roleNames {
		isRole[n] = true
	}
	for _, name := range append(append([]string{}, roleNames...), roles.Metrics...) {
		if _, ok := at[name]; !ok {
			return none, line4Err(fmt.Sprintf("the table has no column with the header %q", name))
		}
	}
	valueNames := roles.Metrics
	if valueNames == nil {
		valueNames = []string{}
		for _, n := range header {
			if !isRole[n] {
				valueNames = append(valueNames, n)
			}
		}
	}
	if hasDuplicates(valueNames) {
		return none, line4Err("a value column is named twice or is also a role")
	}
	for _, n := range valueNames {
		if isRole[n] {
			return none, line4Err("a value column is named twice or is also a role")
		}
	}
	if err := checkText4("source", roles.Source); err != nil {
		return none, err
	}
	if _, err := checkTime3("createdAt", roles.CreatedAtMs); err != nil {
		return none, err
	}
	if err := checkFactKind4(roles.FactKind); err != nil {
		return none, err
	}
	out := TableResult{Records: []Record4{}, Refused: []RefusedRow{}}
	for index, row := range rows {
		optional := func(name *string) *string {
			if name == nil || row[at[*name]] == "" {
				return nil
			}
			cell := row[at[*name]]
			return &cell
		}
		made := func(metric, point string) (Record4, error) {
			lat, lon := row[at[roles.Lat]], row[at[roles.Lon]]
			return MakeRecord4(RecordInput4{
				Time: row[at[roles.Time]], Assignment: row[at[roles.Assignment]], Metric: metric, Point: point,
				Source: roles.Source, CreatedAtMs: roles.CreatedAtMs, FactKind: roles.FactKind,
				LatText: &lat, LonText: &lon, AltText: optional(roles.Height),
				PositionErrorText: optional(roles.Error),
			})
		}
		run := func() ([]Record4, error) {
			if len(row) != len(header) {
				return nil, line4Err("the row does not have one text cell for every column")
			}
			for _, role := range []string{roles.Lat, roles.Lon, roles.Time, roles.Assignment} {
				if row[at[role]] == "" {
					return nil, line4Err(fmt.Sprintf("the cell under %q is empty", role))
				}
			}
			// The place, the time and the Assignment of the row are valid, whatever its values.
			if _, err := made("", ""); err != nil {
				return nil, err
			}
			records := []Record4{}
			for _, name := range valueNames {
				if cell := row[at[name]]; cell != "" {
					r, err := made(name, cell)
					if err != nil {
						return nil, err
					}
					records = append(records, r)
				}
			}
			return records, nil
		}
		records, err := run()
		if err != nil {
			out.Refused = append(out.Refused, RefusedRow{Row: index, Reason: err.Error()})
			continue
		}
		out.Records = append(out.Records, records...)
	}
	return out, nil
}
