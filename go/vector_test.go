// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

package gobbo

import (
	"math"
	"testing"
)

func vectorInput(o obj) StampVectorInput {
	return StampVectorInput{
		PathInt: str(o, "pathInt"), Depth: i64(o, "depth"), Temporal: str(o, "temporal"),
		Assignment: str(o, "assignment"), Metric: str(o, "metric"), Point: str(o, "point"),
		PointValue: strp(o, "pointValue"), Lat: nump(o, "lat"), Lon: nump(o, "lon"), Alt: nump(o, "alt"),
		Source: strp(o, "source"), CreatedAtMs: i64(o, "createdAt"), PointUnit: strp(o, "pointUnit"),
		PointError: nump(o, "pointError"), PositionErrorM: nump(o, "positionErrorM"),
		FactKind: str(o, "factKind"),
	}
}

func sameBits(got []float64, want []any) bool {
	if len(got) != len(want) {
		return false
	}
	for k := range got {
		w, _ := want[k].(float64)
		if math.Float64bits(got[k]) != math.Float64bits(w) {
			return false
		}
	}
	return true
}

func TestStampVector(t *testing.T) {
	p := pack(t, "stamp-vector-vectors.json")
	if str(p, "version") != StampVectorVersion || i64(p, "length") != StampVectorLength {
		t.Fatal("version or length differs from the pack")
	}
	cases := list(p["cases"])
	if len(cases) < 40 {
		t.Fatal("too few cases")
	}
	for _, c := range cases {
		c := c.(obj)
		got, err := BuildStampVector(vectorInput(c["input"].(obj)))
		if err != nil || !sameBits(got, list(c["vector"])) {
			t.Errorf("%s: %v", c["name"], err)
		}
	}
	for _, c := range list(p["nfcPairs"]) {
		c := c.(obj)
		a, _ := BuildStampVector(vectorInput(c["inputNfc"].(obj)))
		b, _ := BuildStampVector(vectorInput(c["inputNfd"].(obj)))
		if !sameBits(a, list(c["vector"])) || !sameBits(b, list(c["vector"])) {
			t.Errorf("%s", c["name"])
		}
	}
	for _, c := range list(p["rejected"]) {
		c := c.(obj)
		if _, err := BuildStampVector(vectorInput(c["input"].(obj))); err == nil {
			t.Errorf("%s was not refused", c["name"])
		}
	}
}
