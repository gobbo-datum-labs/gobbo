// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

package gobbo

import (
	"math"
	"math/big"
	"reflect"
	"strconv"
	"testing"
)

func dirBig(s any) *big.Int {
	v, ok := new(big.Int).SetString(s.(string), 10)
	if !ok {
		panic("not a whole number: " + s.(string))
	}
	return v
}

func dirTriple(v any) Triple {
	l := list(v)
	return Triple{dirBig(l[0]), dirBig(l[1]), dirBig(l[2])}
}

func dirTexts(v ...*big.Int) []any {
	out := []any{}
	for _, c := range v {
		out = append(out, c.String())
	}
	return out
}

func dirFloat(v any) *float64 {
	h, ok := v.(string)
	if !ok {
		return nil
	}
	b, err := strconv.ParseUint(h, 16, 64)
	if err != nil {
		panic(err)
	}
	f := math.Float64frombits(b)
	return &f
}

// Every case of a section: the stated answer, or a refusal with nothing in its place.
func dirCheck(t *testing.T, cases any, run func(c obj) (obj, error)) {
	t.Helper()
	if len(list(cases)) == 0 {
		t.Fatal("no cases")
	}
	for _, raw := range list(cases) {
		c := raw.(obj)
		got, err := run(c)
		if c["refused"] == true {
			if err == nil {
				t.Errorf("must be refused: %v", c)
			}
			continue
		}
		if err != nil {
			t.Errorf("%v: %v", c, err)
			continue
		}
		for k, v := range got {
			if !reflect.DeepEqual(v, c[k]) {
				t.Errorf("%v: %s got %v", c, k, v)
			}
		}
	}
}

func TestDirections(t *testing.T) {
	p := pack(t, "direction-vectors.json")
	eq(t, "one", DirectionOne().String(), str(p, "one"))
	eq(t, "degree", DirectionDegree().String(), str(p, "degree"))
	eq(t, "maxPointPm", MaxPointPm().String(), str(p, "maxPointPm"))
	eq(t, "maxLengthPm", MaxLengthPm().String(), str(p, "maxLengthPm"))

	dirCheck(t, p["voxelPoints"], func(c obj) (obj, error) {
		v, err := PointOfVoxel(dirBig(c["pathInt"]), i64(c, "depth"))
		if err != nil {
			return nil, err
		}
		return obj{"point": dirTexts(v[:]...)}, nil
	})
	dirCheck(t, p["positionPoints"], func(c obj) (obj, error) {
		v, err := PointOfPosition(*dirFloat(c["lat"]), *dirFloat(c["lon"]), dirFloat(c["alt"]))
		if err != nil {
			return nil, err
		}
		return obj{"point": dirTexts(v[:]...)}, nil
	})
	dirCheck(t, p["k"], func(c obj) (obj, error) {
		k, err := EllipsoidK(dirTriple(c["point"]))
		if err != nil {
			return nil, err
		}
		return obj{"k": k.String()}, nil
	})
	dirCheck(t, p["frames"], func(c obj) (obj, error) {
		f, err := DirectionFrameAt(dirTriple(c["point"]), str(c, "kind"))
		if err != nil {
			return nil, err
		}
		return obj{"north": dirTexts(f.North[:]...), "east": dirTexts(f.East[:]...), "down": dirTexts(f.Down[:]...)}, nil
	})
	dirCheck(t, p["toNed"], func(c obj) (obj, error) {
		v, err := ToNed(dirTriple(c["point"]), dirTriple(c["delta"]), str(c, "kind"))
		if err != nil {
			return nil, err
		}
		return obj{"ned": dirTexts(v[:]...)}, nil
	})
	dirCheck(t, p["fromNed"], func(c obj) (obj, error) {
		v, err := FromNed(dirTriple(c["point"]), dirTriple(c["ned"]), str(c, "kind"))
		if err != nil {
			return nil, err
		}
		return obj{"delta": dirTexts(v[:]...)}, nil
	})
	dirCheck(t, p["azimuthTilt"], func(c obj) (obj, error) {
		v, err := AzimuthTilt(dirTriple(c["delta"]))
		if err != nil {
			return nil, err
		}
		return obj{"azimuth": v[0].String(), "tilt": v[1].String(), "distance": v[2].String()}, nil
	})
	dirCheck(t, p["fromAzimuthTilt"], func(c obj) (obj, error) {
		v, err := FromAzimuthTilt(dirBig(c["azimuth"]), dirBig(c["tilt"]), dirBig(c["distance"]))
		if err != nil {
			return nil, err
		}
		return obj{"delta": dirTexts(v[:]...)}, nil
	})
	dirCheck(t, p["headingPitch"], func(c obj) (obj, error) {
		v, err := HeadingPitch(dirTriple(c["ned"]))
		if err != nil {
			return nil, err
		}
		return obj{"heading": v[0].String(), "pitch": v[1].String(), "distance": v[2].String()}, nil
	})
	dirCheck(t, p["fromHeadingPitch"], func(c obj) (obj, error) {
		v, err := FromHeadingPitch(dirBig(c["heading"]), dirBig(c["pitch"]), dirBig(c["distance"]))
		if err != nil {
			return nil, err
		}
		return obj{"ned": dirTexts(v[:]...)}, nil
	})
	dirCheck(t, p["headingToGobbo"], func(c obj) (obj, error) {
		a, tilt, err := HeadingToGobbo(dirTriple(c["point"]), dirBig(c["heading"]), dirBig(c["pitch"]), str(c, "kind"))
		if err != nil {
			return nil, err
		}
		return obj{"azimuth": a.String(), "tilt": tilt.String()}, nil
	})
	dirCheck(t, p["gobboToHeading"], func(c obj) (obj, error) {
		h, q, err := GobboToHeading(dirTriple(c["point"]), dirBig(c["azimuth"]), dirBig(c["tilt"]), str(c, "kind"))
		if err != nil {
			return nil, err
		}
		return obj{"heading": h.String(), "pitch": q.String()}, nil
	})
}
