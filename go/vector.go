// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

package gobbo

import (
	"crypto/sha256"
	"encoding/binary"
	"fmt"
	"math"
	"math/big"
	"strconv"
	"strings"
)

// The STAMP vector: one fixed vector for one STAMP (spec/STAMP_VECTOR.md).
// Every number is an exact integer or a value the record already carries;
// nothing is rounded.
const (
	StampVectorVersion = "stampvec:1"
	StampVectorLength  = 512
)

// StampVectorFactKinds lists the fact kinds in the order of their places
// (indices 22 to 26).
var StampVectorFactKinds = [5]string{"raw_measurement", "derived_measurement", "estimate", "label", "correction"}

// StampVectorTextBlock is one hashed text block of the vector.
type StampVectorTextBlock struct {
	Field  string
	Start  int
	Length int
}

// StampVectorTextBlocks lists the hashed text blocks.
var StampVectorTextBlocks = [5]StampVectorTextBlock{
	{"assignment", 32, 160},
	{"metric", 192, 160},
	{"point", 352, 64},
	{"pointUnit", 416, 32},
	{"source", 448, 64},
}

// StampVectorInput holds the members of a STAMP record that the vector reads
// (spec/STAMP.md section 1.1). Nil pointers mean absent.
type StampVectorInput struct {
	PathInt        string
	Depth          int64
	Temporal       string // the lossless time, decimal digits
	Assignment     string
	Metric         string
	Point          string
	PointValue     *string
	Lat            *float64
	Lon            *float64
	Alt            *float64
	Source         *string
	CreatedAtMs    int64
	PointUnit      *string
	PointError     *float64
	PositionErrorM *float64
	FactKind       string // empty means raw_measurement
}

func allASCIIDigits(s string) bool {
	if s == "" {
		return false
	}
	for i := 0; i < len(s); i++ {
		if s[i] < '0' || s[i] > '9' {
			return false
		}
	}
	return true
}

func vectorSplitTime(temporal string) (float64, float64, error) {
	digits := strings.Trim(temporal, " ")
	if i := strings.IndexByte(digits, '.'); i >= 0 {
		digits = digits[:i]
	}
	n := len(digits)
	if n > 30 || !allASCIIDigits(digits) {
		return 0, 0, fmt.Errorf("temporal must be a non-negative integer epoch time, got %q", temporal)
	}
	ms, rest := digits, int64(0)
	tail := func(k int, scale int64) {
		v, _ := strconv.ParseInt(digits[n-k:], 10, 64)
		ms, rest = digits[:n-k], v*scale
	}
	switch {
	case n >= 22:
		tail(12, 1)
	case n >= 17:
		tail(6, 1_000_000)
	case n >= 15:
		tail(3, 1_000_000_000)
	case n >= 12:
	default:
		ms = digits + "000"
	}
	v, err := strconv.ParseInt(ms, 10, 64)
	if err != nil || v > maxSafeInteger {
		return 0, 0, fmt.Errorf("temporal is out of range: %q", temporal)
	}
	return float64(v), float64(rest), nil
}

func vectorPointNumber(point string) (float64, bool) {
	t := strings.Trim(point, " ")
	if !numberRe.MatchString(t) {
		return 0, false
	}
	v, err := strconv.ParseFloat(t, 64)
	if math.IsInf(v, 0) || math.IsNaN(v) {
		return 0, false
	}
	_ = err // a value too small for float64 is reported as a range error and is zero
	return v + 0, true
}

func vectorOptional(name string, p *float64, nonNegative bool) (float64, bool, error) {
	if p == nil {
		return 0, false, nil
	}
	v := *p
	if math.IsInf(v, 0) || math.IsNaN(v) || (nonNegative && v < 0) {
		return 0, false, fmt.Errorf("%s must be a finite number, and not negative where it is an error", name)
	}
	return v + 0, true, nil
}

func vectorTokens(data []byte) [][]byte {
	var out [][]byte
	var cur []byte
	for _, b := range data {
		switch {
		case b >= 'A' && b <= 'Z':
			cur = append(cur, b+0x20)
		case (b >= '0' && b <= '9') || (b >= 'a' && b <= 'z') || b >= 0x80:
			cur = append(cur, b)
		default:
			if len(cur) > 0 {
				out = append(out, cur)
				cur = nil
			}
		}
	}
	if len(cur) > 0 {
		out = append(out, cur)
	}
	return out
}

func vectorHashText(vec []float64, block StampVectorTextBlock, text *string, asWritten bool) error {
	if text == nil || *text == "" {
		return nil
	}
	// asWritten is the size line (spec/STAMP_LINE_4.md): the letters are
	// hashed exactly as written. Every earlier line normalises them first.
	nfc := *text
	if !asWritten {
		var err error
		if nfc, err = normalizeField(block.Field, *text); err != nil {
			return err
		}
	}
	data := []byte(nfc)
	prefix := []byte(StampVectorVersion + "|" + block.Field + "|")
	features := [][]byte{append([]byte("="), data...)}
	for _, t := range vectorTokens(data) {
		features = append(features, append([]byte("~"), t...))
	}
	for _, f := range features {
		d := sha256.Sum256(append(append([]byte{}, prefix...), f...))
		index := int(binary.BigEndian.Uint32(d[:4]) % uint32(block.Length))
		if d[4]%2 == 0 {
			vec[block.Start+index]++
		} else {
			vec[block.Start+index]--
		}
	}
	return nil
}

// BuildStampVector returns the STAMP vector (stampvec:1) for the members of
// a STAMP record.
func BuildStampVector(i StampVectorInput) ([]float64, error) {
	return buildStampVector(i, false)
}

func buildStampVector(i StampVectorInput, asWritten bool) ([]float64, error) {
	if i.Depth < 0 || i.Depth > 60 {
		return nil, fmt.Errorf("depth must be an integer 0 to 60, got %d", i.Depth)
	}
	depth := int(i.Depth)
	path, ok := new(big.Int).SetString(i.PathInt, 10)
	if !ok || !allASCIIDigits(i.PathInt) {
		return nil, fmt.Errorf("pathInt is not a non-negative integer: %q", i.PathInt)
	}
	if path.Cmp(new(big.Int).Lsh(big.NewInt(1), uint(3*depth))) >= 0 {
		return nil, fmt.Errorf("pathInt %s is outside depth %d", path, depth)
	}
	temporalMs, temporalRestFs, err := vectorSplitTime(i.Temporal)
	if err != nil {
		return nil, err
	}
	if i.CreatedAtMs < 0 || i.CreatedAtMs > maxSafeInteger {
		return nil, fmt.Errorf("createdAt is out of range: %d", i.CreatedAtMs)
	}
	factKind := i.FactKind
	if factKind == "" {
		factKind = "raw_measurement"
	}
	kindIndex := -1
	for k, name := range StampVectorFactKinds {
		if name == factKind {
			kindIndex = k
		}
	}
	if kindIndex < 0 {
		return nil, fmt.Errorf("factKind %q is not one of the five kinds", factKind)
	}

	vec := make([]float64, StampVectorLength)
	centre := VoxelCenterEcefPm(path, depth)
	pmPerM := big.NewInt(1_000_000_000_000)
	for axis, pm := range []*big.Int{centre.X, centre.Y, centre.Z} {
		whole, rest := new(big.Int).QuoRem(pm, pmPerM, new(big.Int)) // toward zero
		vec[2*axis] = float64(whole.Int64()) + 0
		vec[2*axis+1] = float64(rest.Int64()) + 0
	}
	vec[6] = float64(depth)
	vec[7] = temporalMs
	vec[8] = temporalRestFs
	vec[9] = float64(i.CreatedAtMs)

	if n, isNumber := vectorPointNumber(i.Point); isNumber {
		vec[10], vec[11] = 1, n
	}
	pairs := []struct {
		index       int
		name        string
		value       *float64
		nonNegative bool
	}{
		{12, "pointError", i.PointError, true},
		{14, "positionErrorM", i.PositionErrorM, true},
		{16, "lat", i.Lat, false},
		{18, "lon", i.Lon, false},
		{20, "alt", i.Alt, false},
	}
	for _, p := range pairs {
		v, given, err := vectorOptional(p.name, p.value, p.nonNegative)
		if err != nil {
			return nil, err
		}
		if given {
			vec[p.index], vec[p.index+1] = 1, v
		}
	}
	vec[22+kindIndex] = 1

	pointText := &i.Point
	if i.PointValue != nil && *i.PointValue != "" {
		pointText = i.PointValue
	}
	texts := [5]*string{&i.Assignment, &i.Metric, pointText, i.PointUnit, i.Source}
	for k, block := range StampVectorTextBlocks {
		if err := vectorHashText(vec, block, texts[k], asWritten); err != nil {
			return nil, err
		}
	}
	return vec, nil
}
