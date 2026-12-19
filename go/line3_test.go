// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

package gobbo

import (
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"math"
	"math/big"
	"strconv"
	"testing"
)

func fbits(o obj, k string) *float64 {
	h, ok := o[k].(string)
	if !ok {
		return nil
	}
	u, _ := strconv.ParseUint(h, 16, 64)
	f := math.Float64frombits(u)
	return &f
}

func bigOf(o obj, k string) *big.Int {
	v, _ := new(big.Int).SetString(str(o, k), 10)
	return v
}

func refused(o obj) bool { r, _ := o["refused"].(bool); return r }

func TestLine3(t *testing.T) {
	p := pack(t, "stamp-line-3-vectors.json")
	if str(p, "versionLine") != StampLine3 || str(p, "factLine") != FactLine1 {
		t.Fatal("version lines differ from the pack")
	}
	for _, c := range list(p["containment"]) {
		c := c.(obj)
		v, err := VoxelForError(*fbits(c, "lat"), *fbits(c, "lon"), *fbits(c, "alt"), fbits(c, "error"))
		if refused(c) {
			if err == nil {
				t.Errorf("must refuse: %v", c)
			}
		} else if err != nil || v.PathInt.String() != str(c, "pathInt") || int64(v.Depth) != i64(c, "depth") {
			t.Errorf("containment %v: %v %v", c, v, err)
		}
	}
	for _, c := range list(p["time"]) {
		c := c.(obj)
		ms, err := TimeMsFromText(str(c, "text"))
		if refused(c) {
			if err == nil {
				t.Errorf("must refuse: %v", c)
			}
		} else if err != nil || strconv.FormatInt(ms, 10) != str(c, "ms") {
			t.Errorf("time %v: %v %v", c, ms, err)
		}
	}
	for _, c := range list(p["stamps"]) {
		c := c.(obj)
		i := c["input"].(obj)
		tm, e1 := strconv.ParseInt(str(i, "temporalMs"), 10, 64)
		cr, e2 := strconv.ParseInt(str(i, "createdAtMs"), 10, 64)
		if e1 != nil || e2 != nil {
			if !refused(c) {
				t.Errorf("time does not fit: %v", c)
			}
			continue
		}
		s := Stamp3{
			PathInt: bigOf(i, "pathInt"), Depth: i64(i, "depth"), TemporalMs: tm,
			Assignment: str(i, "assignment"), Metric: str(i, "metric"), Point: str(i, "point"),
			PointValue: strp(i, "pointValue"), Lat: fbits(i, "lat"), Lon: fbits(i, "lon"), Alt: fbits(i, "alt"),
			LatText: strp(i, "latText"), LonText: strp(i, "lonText"), AltText: strp(i, "altText"),
			PositionError: fbits(i, "positionError"), PointError: fbits(i, "pointError"),
			FactKind: str(i, "factKind"), Source: str(i, "source"), CreatedAtMs: cr,
		}
		canon, err := CanonicalString3(s)
		if refused(c) {
			if err == nil {
				t.Errorf("must refuse: %v", c)
			}
			continue
		}
		id, _ := StampID3(s)
		fc, _ := FactCanonicalString(s)
		fid, _ := FactID(s)
		if err != nil || canon != str(c, "canonical") || id != str(c, "stampId") || fc != str(c, "factCanonical") || fid != str(c, "factId") {
			t.Errorf("stamp %v: %v", c, err)
		}
		vec, verr := StampVector3(s)
		h := sha256.New()
		for _, v := range vec {
			var b [8]byte
			binary.BigEndian.PutUint64(b[:], math.Float64bits(v))
			h.Write(b[:])
		}
		if verr != nil || hex.EncodeToString(h.Sum(nil)) != str(c, "vectorSha256") {
			t.Errorf("vector %v: %v", c, verr)
		}
	}
	a := p["addresses"].(obj)
	for _, c := range list(a["valid"]) {
		c := c.(obj)
		text, err := FormatAddress(bigOf(c, "pathInt"), i64(c, "depth"))
		path, depth, err2 := ParseAddress(str(c, "text"))
		if err != nil || err2 != nil || text != str(c, "text") || path.String() != str(c, "pathInt") || depth != i64(c, "depth") {
			t.Errorf("address %v", c)
		}
	}
	for _, x := range list(a["invalid"]) {
		if _, _, err := ParseAddress(x.(string)); err == nil {
			t.Errorf("must refuse address %q", x)
		}
	}
	for _, c := range list(p["contains"]) {
		c := c.(obj)
		got, err := VoxelContains(bigOf(c, "pathA"), i64(c, "depthA"), bigOf(c, "pathB"), i64(c, "depthB"))
		if err != nil || got != c["contains"].(bool) {
			t.Errorf("contains %v", c)
		}
	}
}
