// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

package gobbo

import (
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"fmt"
	"math"
	"reflect"
	"strconv"
	"testing"
)

func hexBits(p *float64) any {
	if p == nil {
		return nil
	}
	return fmt.Sprintf("%016x", math.Float64bits(*p))
}

func vectorSha(vec []float64) string {
	h := sha256.New()
	for _, v := range vec {
		var b [8]byte
		binary.BigEndian.PutUint64(b[:], math.Float64bits(v))
		h.Write(b[:])
	}
	return hex.EncodeToString(h.Sum(nil))
}

func strings4(v any) []string {
	out := []string{}
	for _, x := range list(v) {
		out = append(out, x.(string))
	}
	return out
}

func TestLine4(t *testing.T) {
	p := pack(t, "stamp-line-4-vectors.json")
	if str(p, "versionLine") != StampLine4 || str(p, "factLine") != FactLine2 || str(p, "vectorLine") != VectorLine2 {
		t.Fatal("version lines differ from the pack")
	}
	for _, c := range list(p["decimal"]) {
		c := c.(obj)
		fx, err := DecimalFx(str(c, "text"))
		if refused(c) {
			if err == nil {
				t.Errorf("must refuse: %v", c)
			}
			continue
		}
		f := Float64FromFx(fx)
		if err != nil || fx.String() != str(c, "fx") || hexBits(&f) != c["float"] {
			t.Errorf("decimal %v: %v %v", c, fx, err)
		}
	}
	for _, c := range list(p["size"]) {
		c := c.(obj)
		if d, err := SizeDepth(bigOf(c, "rPm")); err != nil || int64(d) != i64(c, "depth") {
			t.Errorf("size %v: %v %v", c, d, err)
		}
	}
	for _, c := range list(p["voxelNumbers"]) {
		c := c.(obj)
		v, err := VoxelForError4(*fbits(c, "lat"), *fbits(c, "lon"), fbits(c, "alt"), fbits(c, "error"))
		if refused(c) {
			if err == nil {
				t.Errorf("must refuse: %v", c)
			}
		} else if err != nil || v.PathInt.String() != str(c, "pathInt") || int64(v.Depth) != i64(c, "depth") {
			t.Errorf("voxel from numbers %v: %v %v", c, v, err)
		}
	}
	for _, c := range list(p["voxelText"]) {
		c := c.(obj)
		v, err := VoxelForText(str(c, "lat"), str(c, "lon"), strp(c, "alt"), strp(c, "error"))
		if refused(c) {
			if err == nil {
				t.Errorf("must refuse: %v", c)
			}
		} else if err != nil || v.PathInt.String() != str(c, "pathInt") || int64(v.Depth) != i64(c, "depth") {
			t.Errorf("voxel from letters %v: %v %v", c, v, err)
		}
	}
	for _, c := range list(p["time"]) {
		c := c.(obj)
		cell, err := ParseTimeCell(str(c, "text"))
		if refused(c) {
			if err == nil {
				t.Errorf("must refuse: %v", c)
			}
		} else if err != nil || cell.Text != str(c, "canonical") || int64(cell.Level) != i64(c, "level") ||
			cell.StartFs.String() != str(c, "startFs") || cell.EndFs.String() != str(c, "endFs") {
			t.Errorf("time %v: %v %v", c, cell, err)
		}
	}
	for _, c := range list(p["unix"]) {
		c := c.(obj)
		cell, err := TimeCellFromUnix(bigOf(c, "count"), str(c, "unit"))
		if refused(c) {
			if err == nil {
				t.Errorf("must refuse: %v", c)
			}
		} else if err != nil || cell.Text != str(c, "text") {
			t.Errorf("unix %v: %v %v", c, cell, err)
		}
	}
	for _, c := range list(p["timeContains"]) {
		c := c.(obj)
		if got, err := TimeContains(str(c, "a"), str(c, "b")); err != nil || got != c["contains"].(bool) {
			t.Errorf("time contains %v", c)
		}
	}
	for _, c := range list(p["stamps"]) {
		c := c.(obj)
		i := c["input"].(obj)
		cr, e := strconv.ParseInt(str(i, "createdAtMs"), 10, 64)
		if e != nil {
			if !refused(c) {
				t.Errorf("time does not fit: %v", c)
			}
			continue
		}
		s := Stamp4{
			PathInt: bigOf(i, "pathInt"), Depth: i64(i, "depth"), Temporal: str(i, "temporal"),
			Assignment: str(i, "assignment"), Metric: str(i, "metric"), Point: str(i, "point"),
			PointValue: strp(i, "pointValue"), Lat: fbits(i, "lat"), Lon: fbits(i, "lon"), Alt: fbits(i, "alt"),
			LatText: strp(i, "latText"), LonText: strp(i, "lonText"), AltText: strp(i, "altText"),
			PositionError: fbits(i, "positionError"), PointError: fbits(i, "pointError"),
			FactKind: str(i, "factKind"), Source: str(i, "source"), CreatedAtMs: cr,
		}
		canon, err := CanonicalString4(s)
		vec, verr := StampVector4(s)
		if refused(c) {
			if err == nil || verr == nil {
				t.Errorf("must refuse: %v", c)
			}
			continue
		}
		id, _ := StampID4(s)
		fc, _ := FactCanonicalString4(s)
		fid, _ := FactID4(s)
		if err != nil || canon != str(c, "canonical") || id != str(c, "stampId") || fc != str(c, "factCanonical") || fid != str(c, "factId") {
			t.Errorf("stamp %v: %v", c, err)
		}
		if verr != nil || vectorSha(vec) != str(c, "vectorSha256") {
			t.Errorf("vector %v: %v", c, verr)
		}
	}
	for _, c := range list(p["records"]) {
		c := c.(obj)
		i := c["input"].(obj)
		cr, _ := strconv.ParseInt(str(i, "createdAtMs"), 10, 64)
		r, err := MakeRecord4(RecordInput4{
			Time: str(i, "time"), Assignment: str(i, "assignment"), Metric: str(i, "metric"), Point: str(i, "point"),
			Source: str(i, "source"), CreatedAtMs: cr, FactKind: str(i, "factKind"),
			Lat: fbits(i, "lat"), Lon: fbits(i, "lon"), Alt: fbits(i, "alt"),
			LatText: strp(i, "latText"), LonText: strp(i, "lonText"), AltText: strp(i, "altText"),
			PositionError: fbits(i, "positionError"), PositionErrorText: strp(i, "positionErrorText"),
			PointError: fbits(i, "pointError"), PointValue: strp(i, "pointValue"),
		})
		if refused(c) {
			if err == nil {
				t.Errorf("must refuse: %v", c)
			}
			continue
		}
		if err != nil {
			t.Errorf("record %v: %v", c, err)
			continue
		}
		vec, _ := StampVector4(r.Stamp)
		got := obj{
			"pathInt": r.Stamp.PathInt.String(), "depth": float64(r.Stamp.Depth), "temporal": r.Stamp.Temporal,
			"lat": hexBits(r.Stamp.Lat), "lon": hexBits(r.Stamp.Lon), "alt": hexBits(r.Stamp.Alt),
			"positionError": hexBits(r.Stamp.PositionError), "stampId": r.StampID, "factId": r.FactID,
			"address": r.Address, "vectorSha256": vectorSha(vec),
		}
		if !reflect.DeepEqual(got, c["record"].(obj)) {
			t.Errorf("record %v: got %v", c, got)
		}
	}
	for _, c := range list(p["compare"]) {
		c := c.(obj)
		got, err := CompareVoxels(bigOf(c, "pathA"), i64(c, "depthA"), bigOf(c, "pathB"), i64(c, "depthB"))
		if err != nil || got.Relation != str(c, "relation") || got.CentrePm.String() != str(c, "centrePm") ||
			got.EdgeAPm.String() != str(c, "edgeAPm") || got.EdgeBPm.String() != str(c, "edgeBPm") {
			t.Errorf("compare %v: %v %v", c, got, err)
		}
	}
	for _, c := range list(p["tables"]) {
		c := c.(obj)
		rows := [][]string{}
		for _, r := range list(c["rows"]) {
			rows = append(rows, strings4(r))
		}
		cr, _ := strconv.ParseInt(str(c, "createdAtMs"), 10, 64)
		roles := TableRoles{
			Lat: str(c, "lat"), Lon: str(c, "lon"), Time: str(c, "time"), Assignment: str(c, "assignment"),
			Height: strp(c, "height"), Error: strp(c, "error"), Source: str(c, "source"), CreatedAtMs: cr,
			FactKind: str(c, "factKind"),
		}
		if c["metrics"] != nil {
			roles.Metrics = strings4(c["metrics"])
		}
		got, err := RecordsFromTable(strings4(c["header"]), rows, roles)
		if refused(c) {
			if err == nil {
				t.Errorf("must refuse: %v", c)
			}
			continue
		}
		if err != nil {
			t.Errorf("table %v: %v", c, err)
			continue
		}
		ids, facts, addresses, refusedRows := []string{}, []string{}, []string{}, []float64{}
		for _, r := range got.Records {
			ids, facts, addresses = append(ids, r.StampID), append(facts, r.FactID), append(addresses, r.Address)
		}
		for _, r := range got.Refused {
			refusedRows = append(refusedRows, float64(r.Row))
		}
		want := []float64{}
		for _, x := range list(c["refusedRows"]) {
			want = append(want, x.(float64))
		}
		if !reflect.DeepEqual(ids, strings4(c["stampIds"])) || !reflect.DeepEqual(facts, strings4(c["factIds"])) ||
			!reflect.DeepEqual(addresses, strings4(c["addresses"])) || !reflect.DeepEqual(refusedRows, want) {
			t.Errorf("table %v: got %v %v", c, ids, refusedRows)
		}
	}
}

func TestLine4TextAsWritten(t *testing.T) {
	lat, lon := "13.4443", "144.7937"
	base := RecordInput4{
		Time: "2026-12-19", Assignment: "guam-1", Metric: "code", Source: "sheet.csv", CreatedAtMs: 1797638400000,
		FactKind: "label", LatText: &lat, LonText: &lon,
	}
	seen := map[string]bool{}
	for _, point := range []string{"007", "7", "07", "7.0", "+7", " 7", "7e0", "caf\u00e9", "cafe\u0301"} {
		in := base
		in.Point = point
		r, err := MakeRecord4(in)
		if err != nil || r.Stamp.Point != point {
			t.Fatalf("point %q: %v", point, err)
		}
		seen[r.FactID] = true
	}
	if len(seen) != 9 {
		t.Errorf("letters as written must give different facts, got %d of 9", len(seen))
	}
	bad := base
	bad.Point = "a\xffb"
	if _, err := MakeRecord4(bad); err == nil {
		t.Error("text that is not well-formed must be refused")
	}
}
