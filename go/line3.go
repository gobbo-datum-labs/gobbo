// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

package gobbo

// The exactitude line: identity epoch 3, stampv:3, factv:1 and the written
// address gv1. Normative text: spec/STAMP_LINE_3.md. Conformance vectors:
// conformance/stamp-line-3-vectors.json.
//
// Nothing here changes the frozen lines. Every function gives the one answer
// the standard defines or returns an error; none substitutes a default.

import (
	"errors"
	"fmt"
	"math"
	"math/big"
	"regexp"
	"strconv"
	"strings"
)

const (
	StampLine3 = "stampv:3"
	FactLine1  = "factv:1"
	// NotStated is the positionError value of a record whose source states
	// no position error.
	NotStated = "not stated"
	// MaxTimeMs is the last millisecond of the year 9999.
	MaxTimeMs int64 = 253402300799999
)

// Line3FactKinds are the fact kinds stampv:3 accepts.
var Line3FactKinds = [5]string{"raw_measurement", "derived_measurement", "estimate", "label", "correction"}

func line3Err(msg string) error { return errors.New("gobbo line 3: " + msg) }

// ErrorRadiusPm is the stated position error in whole picometres, rounded up.
func ErrorRadiusPm(errorM float64) (*big.Int, error) {
	if math.IsNaN(errorM) || math.IsInf(errorM, 0) || errorM <= 0 {
		return nil, line3Err("position error must be finite and greater than 0")
	}
	fx, err := Float64ToFx(errorM)
	if err != nil {
		return nil, err
	}
	return ceilDiv(fx, fxPerPm), nil
}

func gridPm3(lat, lon, alt float64) ([3]*big.Int, error) {
	for _, v := range [3]float64{lat, lon, alt} {
		if math.IsNaN(v) || math.IsInf(v, 0) {
			return [3]*big.Int{}, line3Err("latitude, longitude and height must be finite numbers")
		}
	}
	if lat < -90 || lat > 90 {
		return [3]*big.Int{}, line3Err("latitude must be from -90 to 90")
	}
	if lon < -180 || lon > 180 {
		return [3]*big.Int{}, line3Err("longitude must be from -180 to 180")
	}
	g, err := lookup(lat, lon, alt)
	if err != nil {
		return g, line3Err("the position is outside the datum")
	}
	return g, nil
}

func containmentDepth3(g [3]*big.Int, r *big.Int) (int, error) {
	if r.Sign() < 1 {
		return 0, line3Err("error radius must be at least one picometre")
	}
	for _, v := range g {
		if sub(v, r).Sign() < 0 || add(v, r).Cmp(rootPm) >= 0 {
			return 0, line3Err("the error volume is not inside the datum")
		}
	}
	for depth := MaxDepth; depth >= 0; depth-- {
		scale := new(big.Int).Lsh(bi(1), uint(depth))
		same := true
		for _, v := range g {
			if floorDiv(mul(sub(v, r), scale), rootPm).Cmp(floorDiv(mul(add(v, r), scale), rootPm)) != 0 {
				same = false
				break
			}
		}
		if same {
			return depth, nil
		}
	}
	return 0, line3Err("the error volume is not inside the datum")
}

// VoxelForError is the Gobbo Voxel of a position under identity epoch 3.
// errorM is the stated position error in metres (strict containment, factor
// 1.0); nil means the error is not stated: the depth is then 60 and no
// weight is claimed.
func VoxelForError(lat, lon, alt float64, errorM *float64) (Voxel, error) {
	g, err := gridPm3(lat, lon, alt)
	if err != nil {
		return Voxel{}, err
	}
	depth := MaxDepth
	if errorM != nil {
		r, err := ErrorRadiusPm(*errorM)
		if err != nil {
			return Voxel{}, err
		}
		if depth, err = containmentDepth3(g, r); err != nil {
			return Voxel{}, err
		}
	}
	return Voxel{PathInt: pathIntFromGobboPm(g, uint(depth)), Depth: depth}, nil
}

func checkAddress3(pathInt *big.Int, depth int64) error {
	if depth < 0 || depth > MaxDepth {
		return line3Err("depth must be a whole number from 0 to 60")
	}
	if pathInt == nil || pathInt.Sign() < 0 || pathInt.BitLen() > int(3*depth) {
		return line3Err("pathInt must be a whole number from 0 to 8^depth - 1")
	}
	return nil
}

// VoxelContains reports whether voxel A contains voxel B.
func VoxelContains(pathA *big.Int, depthA int64, pathB *big.Int, depthB int64) (bool, error) {
	if err := checkAddress3(pathA, depthA); err != nil {
		return false, err
	}
	if err := checkAddress3(pathB, depthB); err != nil {
		return false, err
	}
	if depthA > depthB {
		return false, nil
	}
	return new(big.Int).Rsh(pathB, uint(3*(depthB-depthA))).Cmp(pathA) == 0, nil
}

func checkTime3(name string, ms int64) (string, error) {
	if ms < 0 || ms > MaxTimeMs {
		return "", line3Err(name + " must be whole milliseconds from 0 to 253402300799999")
	}
	return strconv.FormatInt(ms, 10), nil
}

// TimeMsFromText gives whole milliseconds from a time text of 1 to 31 ASCII
// digits (scale by digit count); anything else is refused.
func TimeMsFromText(text string) (int64, error) {
	n := len(text)
	if n < 1 || n > 31 {
		return 0, line3Err("time text must be 1 to 31 ASCII digits")
	}
	for i := 0; i < n; i++ {
		if text[i] < '0' || text[i] > '9' {
			return 0, line3Err("time text must be 1 to 31 ASCII digits")
		}
	}
	v, _ := new(big.Int).SetString(text, 10)
	switch {
	case n >= 22:
		v.Quo(v, pow10(12))
	case n >= 17:
		v.Quo(v, pow10(6))
	case n >= 15:
		v.Quo(v, pow10(3))
	case n >= 12:
	default:
		v.Mul(v, bi(1000))
	}
	if !v.IsInt64() {
		return 0, line3Err("time must be whole milliseconds from 0 to 253402300799999")
	}
	if _, err := checkTime3("time", v.Int64()); err != nil {
		return 0, err
	}
	return v.Int64(), nil
}

// Stamp3 is everything a producer states about one fact (section 6.1). Nil
// pointers mean absent; a nil PositionError means "not stated".
type Stamp3 struct {
	PathInt       *big.Int
	Depth         int64
	TemporalMs    int64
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

func line3(key, value string) string {
	return key + ":" + strconv.Itoa(len(value)) + ":" + value
}

func text3(key, value string) (string, error) {
	v, err := normalizeField(key, value)
	if err != nil {
		return "", line3Err(key + " holds a control character")
	}
	return line3(key, v), nil
}

func number3(key string, p *float64) (string, error) {
	if p == nil {
		return line3(key, ""), nil
	}
	v, err := JSNumberString(*p)
	if err != nil {
		return "", line3Err(key + " must be finite")
	}
	return line3(key, v), nil
}

type lines3 struct {
	out []string
	err error
}

func (l *lines3) add(s string, err error) {
	if err != nil && l.err == nil {
		l.err = err
	}
	l.out = append(l.out, s)
}

func (l *lines3) shared(s Stamp3) {
	if err := checkAddress3(s.PathInt, s.Depth); err != nil {
		l.add("", err)
		return
	}
	l.add(line3("pathInt", s.PathInt.String()), nil)
	l.add(line3("depth", strconv.FormatInt(s.Depth, 10)), nil)
	t, err := checkTime3("temporal", s.TemporalMs)
	l.add(line3("temporal", t), err)
	l.add(text3("assignment", s.Assignment))
	l.add(text3("metric", s.Metric))
	l.add(text3("point", s.Point))
}

// CanonicalString3 is the stampv:3 canonical string.
func CanonicalString3(s Stamp3) (string, error) {
	known := false
	for _, k := range Line3FactKinds {
		known = known || k == s.FactKind
	}
	if !known {
		return "", line3Err("factKind must be one of " + strings.Join(Line3FactKinds[:], ", "))
	}
	positionError := NotStated
	if s.PositionError != nil {
		if _, err := ErrorRadiusPm(*s.PositionError); err != nil {
			return "", err
		}
		positionError, _ = JSNumberString(*s.PositionError)
	}
	if pe := s.PointError; pe != nil && (math.IsNaN(*pe) || math.IsInf(*pe, 0) || *pe < 0) {
		return "", line3Err("pointError must be finite and 0 or greater")
	}
	l := &lines3{out: []string{StampLine3, line3("datumId", DatumID), line3("epoch", "3")}}
	l.shared(s)
	l.add(text3("pointValue", deref(s.PointValue)))
	l.add(number3("lat", s.Lat))
	l.add(number3("lon", s.Lon))
	l.add(number3("alt", s.Alt))
	l.add(text3("latText", deref(s.LatText)))
	l.add(text3("lonText", deref(s.LonText)))
	l.add(text3("altText", deref(s.AltText)))
	l.add(line3("positionError", positionError), nil)
	l.add(number3("pointError", s.PointError))
	l.add(line3("factKind", s.FactKind), nil)
	l.add(text3("source", s.Source))
	c, err := checkTime3("createdAt", s.CreatedAtMs)
	l.add(line3("createdAt", c), err)
	if l.err != nil {
		return "", l.err
	}
	return strings.Join(l.out, "\n"), nil
}

// StampID3 is the record ID: SHA-256 of the stampv:3 canonical string.
func StampID3(s Stamp3) (string, error) {
	c, err := CanonicalString3(s)
	if err != nil {
		return "", err
	}
	return ComputeStampID(c), nil
}

// StampVector3 returns the STAMP vector of a record of this line (spec
// section 10): the stampvec:1 vector unchanged. The record must be valid for
// the record ID first. Index 7 is the time in milliseconds and index 8 is 0;
// a position error that is not stated stays not stated (index 14 is 0).
func StampVector3(s Stamp3) ([]float64, error) {
	if _, err := CanonicalString3(s); err != nil {
		return nil, err
	}
	source := s.Source
	return BuildStampVector(StampVectorInput{
		PathInt: s.PathInt.String(),
		Depth:   s.Depth,
		// 27 digits: read by stampvec:1 as femtoseconds, so index 7 is the
		// milliseconds and index 8 is 0 for every time of this line.
		Temporal:       fmt.Sprintf("%015d000000000000", s.TemporalMs),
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
	})
}

// FactCanonicalString is the factv:1 canonical string. It reads only the
// address, the time and the Assignment, Metric and Point of s.
func FactCanonicalString(s Stamp3) (string, error) {
	l := &lines3{out: []string{FactLine1, line3("datumId", DatumID)}}
	l.shared(s)
	if l.err != nil {
		return "", l.err
	}
	return strings.Join(l.out, "\n"), nil
}

// FactID is the fact ID: the same for every record of the same fact.
func FactID(s Stamp3) (string, error) {
	c, err := FactCanonicalString(s)
	if err != nil {
		return "", err
	}
	return ComputeStampID(c), nil
}

func checkDigits3(pathInt *big.Int, depth int64) string {
	n, _ := new(big.Int).SetString(fmt.Sprintf("%02d%s", depth, pathInt.String()), 10)
	n.Mul(n, bi(100))
	n.Mod(n, bi(97))
	return fmt.Sprintf("%02d", 98-n.Int64())
}

// FormatAddress is the written address gv1:<depth>:<pathInt>:<check>.
func FormatAddress(pathInt *big.Int, depth int64) (string, error) {
	if err := checkAddress3(pathInt, depth); err != nil {
		return "", err
	}
	return fmt.Sprintf("gv1:%d:%s:%s", depth, pathInt.String(), checkDigits3(pathInt, depth)), nil
}

var addressRe = regexp.MustCompile(`\Agv1:(0|[1-9][0-9]?):(0|[1-9][0-9]*):([0-9]{2})\z`)

// ParseAddress reads a written address; anything invalid is refused.
func ParseAddress(text string) (*big.Int, int64, error) {
	m := addressRe.FindStringSubmatch(text)
	if m == nil {
		return nil, 0, line3Err("not a written Gobbo Voxel address")
	}
	depth, _ := strconv.ParseInt(m[1], 10, 64)
	pathInt, _ := new(big.Int).SetString(m[2], 10)
	if err := checkAddress3(pathInt, depth); err != nil {
		return nil, 0, err
	}
	if m[3] != checkDigits3(pathInt, depth) {
		return nil, 0, line3Err("the check digits of the address do not match")
	}
	return pathInt, depth, nil
}
