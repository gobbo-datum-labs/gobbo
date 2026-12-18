// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

package gobbo

import (
	"fmt"
	"math"
	"regexp"
	"strconv"
	"strings"
	"time"
)

const (
	TensePresent = "present" // a STAMP: "... metric of value"
	TenseFuture  = "future"  // an E-STAMP: "... metric will be value"
)

// SentenceInput is what the STAMP sentence is built from. Empty strings and
// nil pointers mean absent. An empty Tense means present.
type SentenceInput struct {
	PathOct    string
	PathInt    string
	Depth      int64
	Time       string // ISO-8601 time or a lossless epoch integer string
	Assignment string
	Metric     string
	Point      string
	PointUnit  string
	PointError *float64 // one-sigma uncertainty of the Point, same unit
	Source     string
	Tense      string
	IssuedAt   string // E-STAMP only: when the forecast was made
}

var isoRe = regexp.MustCompile(`^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2})(?:\.(\d+))?)?(Z|[+-]\d{2}:\d{2})?$`)

func isoFromMs(ms int64) string {
	return time.UnixMilli(ms).UTC().Format("2006-01-02T15:04:05.000Z")
}

func parseISOMs(raw string) (int64, bool) {
	m := isoRe.FindStringSubmatch(raw)
	if m == nil {
		return 0, false
	}
	a := func(i int) int { v, _ := strconv.Atoi(m[i]); return v }
	y, mo, d, h, mi, sec := a(1), a(2), a(3), a(4), a(5), 0
	if m[6] != "" {
		sec = a(6)
	}
	ms := 0
	if m[7] != "" {
		ms, _ = strconv.Atoi((m[7] + "00")[:3])
	}
	if mo < 1 || mo > 12 || d < 1 || h > 23 || mi > 59 || sec > 59 {
		return 0, false
	}
	t := time.Date(y, time.Month(mo), d, h, mi, sec, 0, time.UTC)
	if t.Day() != d || int(t.Month()) != mo {
		return 0, false
	}
	off := 0
	if z := m[8]; z != "" && z != "Z" {
		hh, _ := strconv.Atoi(z[1:3])
		mm, _ := strconv.Atoi(z[4:6])
		off = hh*60 + mm
		if z[0] == '-' {
			off = -off
		}
	}
	return t.UnixMilli() - int64(off)*60_000 + int64(ms), true
}

// FormatTimePhrase gives ISO-8601 UTC with milliseconds for a parseable
// time, and the text itself otherwise.
func FormatTimePhrase(temporal string) string {
	raw := strings.TrimSpace(temporal)
	if ms, ok := TemporalMsFromTemporal(raw); ok {
		return isoFromMs(ms)
	}
	if ms, ok := parseISOMs(raw); ok {
		return isoFromMs(ms)
	}
	return raw
}

func possessive(assignment string) string {
	s := strings.TrimSpace(assignment)
	switch {
	case s == "":
		return "unknown's"
	case strings.HasSuffix(s, "s") || strings.HasSuffix(s, "S"):
		return s + "'"
	}
	return s + "'s"
}

// BuildStampSentence builds the STAMP sentence (present tense) or its
// E-STAMP future tense.
func BuildStampSentence(i SentenceInput) (string, error) {
	verb := "of"
	switch i.Tense {
	case "", TensePresent:
	case TenseFuture:
		verb = "will be"
	default:
		return "", fmt.Errorf("tense must be %q or %q, got %q", TensePresent, TenseFuture, i.Tense)
	}
	voxel := i.PathOct
	if voxel == "" {
		voxel = i.PathInt
	}
	if voxel == "" {
		voxel = "0"
	}
	value := i.Point
	if unit := strings.TrimSpace(i.PointUnit); unit != "" {
		value += " " + unit
	}
	value = strings.TrimSpace(value)
	if value == "" {
		value = "—"
	}
	metric := strings.TrimSpace(i.Metric)
	if metric == "" {
		metric = "value"
	}
	out := fmt.Sprintf("At %s@%d at %s, %s %s %s %s", voxel, i.Depth,
		FormatTimePhrase(i.Time), possessive(i.Assignment), metric, verb, value)
	if i.PointError != nil {
		e := *i.PointError
		if math.IsNaN(e) || math.IsInf(e, 0) || e < 0 {
			return "", fmt.Errorf("point error must be a finite number >= 0, got %v", e)
		}
		s, _ := JSNumberString(e)
		out += " ±" + s
	}
	if src := strings.TrimSpace(i.Source); src != "" {
		out += ", per " + src
	}
	if i.Tense == TenseFuture && i.IssuedAt != "" {
		out += ", issued " + FormatTimePhrase(i.IssuedAt)
	}
	return out + ".", nil
}
