// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

package gobbo

import (
	"encoding/json"
	"os"
	"strconv"
	"testing"
)

type obj = map[string]any

func pack(t *testing.T, name string) obj {
	t.Helper()
	raw, err := os.ReadFile("../conformance/" + name)
	if err != nil {
		t.Fatal(err)
	}
	var v obj
	if err := json.Unmarshal(raw, &v); err != nil {
		t.Fatal(err)
	}
	return v
}

func list(v any) []any {
	l, _ := v.([]any)
	return l
}

func str(o obj, k string) string { s, _ := o[k].(string); return s }
func strp(o obj, k string) *string {
	if s, ok := o[k].(string); ok {
		return &s
	}
	return nil
}
func nump(o obj, k string) *float64 {
	if f, ok := o[k].(float64); ok {
		return &f
	}
	return nil
}
func i64(o obj, k string) int64 { f, _ := o[k].(float64); return int64(f) }

func canonicalInput(o obj) CanonicalStampInput {
	return CanonicalStampInput{
		PathOct: strp(o, "pathOct"), PathInt: str(o, "pathInt"), Depth: i64(o, "depth"),
		TemporalMs: i64(o, "temporalMs"), Assignment: str(o, "assignment"), Metric: str(o, "metric"),
		Point: str(o, "point"), PointValue: strp(o, "pointValue"),
		Lat: nump(o, "lat"), Lon: nump(o, "lon"), Alt: nump(o, "alt"),
		Source: str(o, "source"), CreatedAtMs: i64(o, "createdAtMs"),
	}
}

func TestStampCanonicalV2(t *testing.T) {
	p := pack(t, "stamp-canonical-v2-vectors.json")
	cases := list(p["cases"])
	if len(cases) == 0 {
		t.Fatal("no cases")
	}
	for _, c := range cases {
		c := c.(obj)
		in := canonicalInput(c["input"].(obj))
		got, err := ToCanonicalStringV2(in)
		if err != nil || got != str(c, "canonical") {
			t.Errorf("%s canonical: %v %q", c["name"], err, got)
		}
		if id, _ := StampIDV2(in); id != str(c, "stampId") {
			t.Errorf("%s stampId: %s", c["name"], id)
		}
	}
	for _, c := range list(p["nfcPairs"]) {
		c := c.(obj)
		a, _ := StampIDV2(canonicalInput(c["inputNfc"].(obj)))
		b, _ := StampIDV2(canonicalInput(c["inputNfd"].(obj)))
		if a != b || a != str(c, "stampId") {
			t.Errorf("%s: %s %s", c["name"], a, b)
		}
	}
	for _, c := range list(p["rejected"]) {
		c := c.(obj)
		if _, err := ToCanonicalStringV2(canonicalInput(c["input"].(obj))); err == nil {
			t.Errorf("%s: not rejected", c["name"])
		}
	}
	for _, c := range list(p["jsNumberString"]) {
		c := c.(obj)
		x, _ := strconv.ParseFloat(str(c, "valueRepr"), 64)
		if got, _ := JSNumberString(x); got != str(c, "expected") {
			t.Errorf("jsNumberString(%s) = %s, want %s", str(c, "valueRepr"), got, str(c, "expected"))
		}
	}
}

func sentenceInput(o obj) SentenceInput {
	return SentenceInput{
		PathOct: str(o, "pathOct"), PathInt: str(o, "pathInt"), Depth: i64(o, "depth"),
		Time: str(o, "time"), Assignment: str(o, "assignment"), Metric: str(o, "metric"),
		Point: str(o, "point"), PointUnit: str(o, "pointUnit"), PointError: nump(o, "pointError"),
		Source: str(o, "source"), Tense: str(o, "tense"), IssuedAt: str(o, "issuedAt"),
	}
}

func TestStampSentence(t *testing.T) {
	p := pack(t, "stamp-sentence-vectors.json")
	cases := list(p["cases"])
	if len(cases) == 0 {
		t.Fatal("no cases")
	}
	for _, c := range cases {
		c := c.(obj)
		got, err := BuildStampSentence(sentenceInput(c["input"].(obj)))
		if err != nil || got != str(c, "sentence") {
			t.Errorf("%s: %v\n got %q\nwant %q", c["name"], err, got, str(c, "sentence"))
		}
	}
	for _, c := range list(p["rejected"]) {
		c := c.(obj)
		if _, err := BuildStampSentence(sentenceInput(c["input"].(obj))); err == nil {
			t.Errorf("%s: not rejected", c["name"])
		}
	}
}

func scorable(o obj) ScorableStamp {
	s := ScorableStamp{
		StampID: str(o, "stampId"), PathInt: str(o, "pathInt"), Depth: uint(i64(o, "depth")),
		TemporalMs: i64(o, "temporalMs"), Assignment: str(o, "assignment"), Metric: str(o, "metric"),
		Point: str(o, "point"), PointUnit: str(o, "pointUnit"), PointError: nump(o, "pointError"),
		Source: str(o, "source"), CreatedAtMs: i64(o, "createdAtMs"), FactKind: str(o, "factKind"),
	}
	if _, ok := o["issuedAtMs"].(float64); ok {
		v := i64(o, "issuedAtMs")
		s.IssuedAtMs = &v
	}
	return s
}

func fmtp(x *float64) any {
	if x == nil {
		return nil
	}
	s, _ := JSNumberString(*x)
	return s
}

func TestEStampScore(t *testing.T) {
	p := pack(t, "estamp-score-vectors.json")
	cases := list(p["cases"])
	if len(cases) == 0 {
		t.Fatal("no cases")
	}
	for _, c := range cases {
		c := c.(obj)
		r, err := ScoreEStamp(scorable(c["estamp"].(obj)), scorable(c["observed"].(obj)), i64(c, "timeToleranceMs"))
		if err != nil {
			t.Errorf("%s: %v", c["name"], err)
			continue
		}
		e := c["expected"].(obj)
		var within any
		if r.WithinError != nil {
			within = *r.WithinError
		}
		checks := []struct {
			k         string
			got, want any
		}{
			{"error", fmtp(&r.Error), e["error"]},
			{"absError", fmtp(&r.AbsError), e["absError"]},
			{"leadTimeS", fmtp(&r.LeadTimeS), e["leadTimeS"]},
			{"combinedSigma", fmtp(r.CombinedSigma), e["combinedSigma"]},
			{"z", fmtp(r.Z), e["z"]},
			{"withinError", within, e["withinError"]},
			{"commonPathInt", r.CommonPathInt, e["commonPathInt"]},
			{"commonDepth", float64(r.CommonDepth), e["commonDepth"]},
			{"sentence", r.Sentence, e["sentence"]},
		}
		for _, ck := range checks {
			if ck.got != ck.want {
				t.Errorf("%s %s: got %v want %v", c["name"], ck.k, ck.got, ck.want)
			}
		}
	}
	for _, c := range list(p["rejected"]) {
		c := c.(obj)
		if _, err := ScoreEStamp(scorable(c["estamp"].(obj)), scorable(c["observed"].(obj)), i64(c, "timeToleranceMs")); err == nil {
			t.Errorf("%s: not rejected", c["name"])
		}
	}
}
