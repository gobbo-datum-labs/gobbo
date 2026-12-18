// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

// Package gobbo implements the parts of the Gobbo STAMP Standard that give
// every STAMP the same identity and the same words in every language: the
// stampv:2 canonical string and stamp_id, the STAMP sentence with its
// E-STAMP future tense, and E-STAMP scoring. It is held to the shared
// conformance pack in ../conformance.
//
// Terms: by downloading or using this module you agree to the Gobbo SDK
// Supplemental End User License Agreement, EULA.md at the root of the
// repository (https://github.com/gobbo-datum-labs/gobbo/blob/main/EULA.md).
// The code is licensed under Apache-2.0.
package gobbo

import (
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"math"
	"math/big"
	"strconv"
	"strings"

	"golang.org/x/text/unicode/norm"
)

const (
	DatumID                = "gobbo:v1"
	CanonicalV2VersionLine = "stampv:2"
	maxSafeInteger         = 9007199254740991
)

// CanonicalStampInput is the 14-field tuple hashed into a stamp_id (the
// datum id is fixed). Nil pointers mean absent.
type CanonicalStampInput struct {
	PathOct     *string
	PathInt     string
	Depth       int64
	TemporalMs  int64 // integer milliseconds since the Unix epoch, UTC
	Assignment  string
	Metric      string
	Point       string
	PointValue  *string
	Lat         *float64
	Lon         *float64
	Alt         *float64
	Source      string
	CreatedAtMs int64 // integer milliseconds since the Unix epoch, UTC
}

func normalizeField(field, value string) (string, error) {
	nfc := norm.NFC.String(value)
	for _, r := range nfc {
		if r <= 0x1F || r == 0x7F {
			return "", fmt.Errorf("stampv:2 field %q contains forbidden control character U+%04X", field, r)
		}
	}
	return nfc, nil
}

// JSNumberString formats a float64 exactly as ECMAScript Number::toString(10).
func JSNumberString(x float64) (string, error) {
	if math.IsNaN(x) || math.IsInf(x, 0) {
		return "", fmt.Errorf("stampv:2 rejects non-finite numeric field value: %v", x)
	}
	if x == 0 {
		return "0", nil
	}
	negative := x < 0
	// Shortest digits that round-trip, as d[.ddd]e±XX.
	sci := strconv.FormatFloat(math.Abs(x), 'e', -1, 64)
	mantissa, exp, _ := strings.Cut(sci, "e")
	exp10, _ := strconv.Atoi(exp)
	digits := strings.Replace(mantissa, ".", "", 1)
	k := len(digits)
	n := exp10 + 1
	var out string
	switch {
	case k <= n && n <= 21:
		out = digits + strings.Repeat("0", n-k)
	case 0 < n && n <= 21:
		out = digits[:n] + "." + digits[n:]
	case -6 < n && n <= 0:
		out = "0." + strings.Repeat("0", -n) + digits
	default:
		e := n - 1
		sign := "+"
		if e < 0 {
			sign = "-"
			e = -e
		}
		out = digits[:1]
		if k > 1 {
			out += "." + digits[1:]
		}
		out += "e" + sign + strconv.Itoa(e)
	}
	if negative {
		out = "-" + out
	}
	return out, nil
}

func allDigits(s string) bool {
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

// TemporalMsFromTemporal floors a lossless epoch string (seconds through
// femtoseconds, scale by digit count) to integer Unix milliseconds.
func TemporalMsFromTemporal(temporal string) (int64, bool) {
	intPart, _, _ := strings.Cut(strings.TrimSpace(temporal), ".")
	if !allDigits(intPart) {
		return 0, false
	}
	v, _ := new(big.Int).SetString(intPart, 10)
	switch n := len(intPart); {
	case n >= 22:
		v.Quo(v, big.NewInt(1_000_000_000_000))
	case n >= 17:
		v.Quo(v, big.NewInt(1_000_000))
	case n >= 15:
		v.Quo(v, big.NewInt(1_000))
	case n >= 12:
	default:
		v.Mul(v, big.NewInt(1000))
	}
	if !v.IsInt64() {
		return 0, false
	}
	return v.Int64(), true
}

func integerField(field string, v int64) (string, error) {
	if v > maxSafeInteger || v < -maxSafeInteger {
		return "", fmt.Errorf("stampv:2 field %q exceeds the IEEE-754 safe-integer range: %d", field, v)
	}
	return strconv.FormatInt(v, 10), nil
}

func deref(p *string) string {
	if p == nil {
		return ""
	}
	return *p
}

// ToCanonicalStringV2 builds the frozen stampv:2 canonical string.
func ToCanonicalStringV2(s CanonicalStampInput) (string, error) {
	if s.Depth < 0 {
		return "", fmt.Errorf("stampv:2 field \"depth\" must be >= 0, got: %d", s.Depth)
	}
	lines := []string{CanonicalV2VersionLine}
	var firstErr error
	add := func(key, value string, err error) {
		if err != nil && firstErr == nil {
			firstErr = err
		}
		lines = append(lines, key+":"+strconv.Itoa(len(value))+":"+value)
	}
	str := func(key, value string) {
		v, err := normalizeField(key, value)
		add(key, v, err)
	}
	num := func(key string, p *float64) {
		if p == nil {
			add(key, "", nil)
			return
		}
		v, err := JSNumberString(*p)
		add(key, v, err)
	}
	integer := func(key, field string, n int64) {
		v, err := integerField(field, n)
		add(key, v, err)
	}
	add("datumId", DatumID, nil)
	str("pathOct", deref(s.PathOct))
	str("pathInt", s.PathInt)
	integer("depth", "depth", s.Depth)
	integer("temporal", "temporalMs", s.TemporalMs)
	str("assignment", s.Assignment)
	str("metric", s.Metric)
	str("point", s.Point)
	str("pointValue", deref(s.PointValue))
	num("lat", s.Lat)
	num("lon", s.Lon)
	num("alt", s.Alt)
	str("source", s.Source)
	integer("createdAt", "createdAtMs", s.CreatedAtMs)
	if firstErr != nil {
		return "", firstErr
	}
	return strings.Join(lines, "\n"), nil
}

// ComputeStampID is SHA-256 over the UTF-8 canonical bytes, lowercase hex.
func ComputeStampID(canonical string) string {
	sum := sha256.Sum256([]byte(canonical))
	return hex.EncodeToString(sum[:])
}

// StampIDV2 is the stamp_id for a canonical input tuple.
func StampIDV2(s CanonicalStampInput) (string, error) {
	c, err := ToCanonicalStringV2(s)
	if err != nil {
		return "", err
	}
	return ComputeStampID(c), nil
}
