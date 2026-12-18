// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

package gobbo

import (
	"math/big"
	"reflect"
	"strconv"
	"strings"
	"testing"
)

// fixed writes fixed decimals; a value that rounds to zero has no minus sign.
func fixed(v float64, dp int) string {
	s := strconv.FormatFloat(v, 'f', dp, 64)
	if strings.HasPrefix(s, "-") && strings.Trim(s[1:], "0.") == "" {
		return s[1:]
	}
	return s
}

func num(o obj, k string) float64 { f, _ := o[k].(float64); return f }
func sub1(o obj, k string) obj    { m, _ := o[k].(obj); return m }

func eq(t *testing.T, what string, got, want any) {
	t.Helper()
	if !reflect.DeepEqual(got, want) {
		t.Errorf("%s: got %v want %v", what, got, want)
	}
}

func TestDatumGoldenVectors(t *testing.T) {
	p := pack(t, "gobbo-golden-vectors.json")
	eq(t, "datumId", p["datumId"], "gobbo:v1")
	eq(t, "identityEpoch", p["identityEpoch"], 2.0)
	points := list(p["points"])
	if len(points) < 6 {
		t.Fatal("too few points")
	}
	axes := []string{"x", "y", "z"}
	for _, raw := range points {
		pt := raw.(obj)
		name := str(pt, "name")
		lat, lon, alt := num(pt, "lat"), num(pt, "lon"), num(pt, "alt")

		e := LlaToEcef(lat, lon, alt)
		g, err := EcefToGobbo(e[0], e[1], e[2])
		if err != nil {
			t.Fatal(err)
		}
		for i, k := range axes {
			eq(t, name+" ecef "+k, fixed(e[i], 6), str(sub1(pt, "ecef"), k))
			eq(t, name+" gobbo "+k, fixed(g[i], 6), str(sub1(pt, "gobbo"), "g"+k))
		}

		pm, err := LlaToEcefPm(lat, lon, alt)
		if err != nil {
			t.Fatal(err)
		}
		for i, v := range []*big.Int{pm.X, pm.Y, pm.Z} {
			eq(t, name+" ecefPm "+axes[i], v.String(), str(sub1(pt, "ecefPm"), axes[i]))
		}

		if tr := sub1(pt, "fxTrace"); tr != nil {
			la, _ := Float64ToFx(lat)
			lo, _ := Float64ToFx(lon)
			al, _ := Float64ToFx(alt)
			eq(t, "latFx", la.String(), str(tr, "latFx"))
			eq(t, "lonFx", lo.String(), str(tr, "lonFx"))
			eq(t, "altFx", al.String(), str(tr, "altFx"))
			x := LlaToEcefFxTrace(la, lo, al)
			for k, v := range map[string]*big.Int{
				"phiFx": x.PhiFx, "lambdaFx": x.LambdaFx, "sinPhiFx": x.SinPhiFx, "cosPhiFx": x.CosPhiFx,
				"sinLambdaFx": x.SinLambdaFx, "cosLambdaFx": x.CosLambdaFx, "wFx": x.WFx, "nFx": x.NFx,
				"nReducedFx": x.NReducedFx, "xFx": x.XFx, "yFx": x.YFx, "zFx": x.ZFx,
			} {
				eq(t, name+" "+k, v.String(), str(tr, k))
			}
		}

		var exact EcefPm
		exact.X, _ = new(big.Int).SetString(str(sub1(pt, "ecefPm"), "x"), 10)
		exact.Y, _ = new(big.Int).SetString(str(sub1(pt, "ecefPm"), "y"), 10)
		exact.Z, _ = new(big.Int).SetString(str(sub1(pt, "ecefPm"), "z"), 10)
		for _, rv := range list(pt["voxels"]) {
			v := rv.(obj)
			depth := int(num(v, "depth"))
			what := name + " d" + strconv.Itoa(depth)
			r, err := ComputeGobbo(lat, lon, alt, depth)
			if err != nil {
				t.Fatal(err)
			}
			eq(t, what+" depth", r.Depth, depth)
			eq(t, what+" pathInt", r.PathInt.String(), str(v, "pathInt"))
			eq(t, what+" pathOct", r.PathOct(), str(v, "pathOct"))
			back, _ := PathOctToPathInt(str(v, "pathOct"))
			eq(t, what+" oct to int", back.String(), str(v, "pathInt"))
			fromPm, _ := PathIntFromEcefPm(exact, depth)
			eq(t, what+" from pm", fromPm.String(), str(v, "pathInt"))
			b := VoxelBoundsPm(r.PathInt, depth)
			c := VoxelCenterEcefPm(r.PathInt, depth)
			center := []*big.Int{c.X, c.Y, c.Z}
			for i, k := range axes {
				eq(t, what+" min "+k, b.Min[i].String(), str(sub1(v, "minGPm"), k))
				eq(t, what+" max "+k, b.Max[i].String(), str(sub1(v, "maxGPm"), k))
				eq(t, what+" centre "+k, center[i].String(), str(sub1(v, "centerEcefPm"), k))
			}
		}

		for _, rb := range list(pt["boundsX"]) {
			b := rb.(obj)
			depth := int(num(b, "depth"))
			r, _ := ComputeGobbo(lat, lon, alt, depth)
			m := VoxelBoundsM(r.PathInt, depth)
			eq(t, name+" minGx", fixed(m[0], 3), str(b, "minGx"))
			eq(t, name+" maxGx", fixed(m[1], 3), str(b, "maxGx"))
		}

		basis := GhnBasisFromEcef(e[0], e[1], e[2])
		for axis, v := range map[string][3]float64{"north": basis.North, "east": basis.East, "down": basis.Down} {
			for i, k := range axes {
				eq(t, name+" ghn "+axis+" "+k, fixed(v[i], 12), str(sub1(sub1(pt, "ghn"), axis), k))
			}
		}

		for _, rc := range list(pt["sphereInVoxel"]) {
			c := rc.(obj)
			r, _ := ComputeGobboHigh(lat, lon, alt, num(c, "radiusM"))
			eq(t, name+" sphere depth", r.Depth, int(num(c, "depth")))
		}
	}

	for _, rt := range list(p["twoTd"]) {
		c := rt.(obj)
		r := EcefOffsetToTwoTd(num(c, "dx"), num(c, "dy"), num(c, "dz"))
		eq(t, "traverse", fixed(r.TraverseDeg, 9), str(c, "traverseDeg"))
		eq(t, "tilt", fixed(r.TiltDeg, 9), str(c, "tiltDeg"))
		eq(t, "distance", fixed(r.DistanceM, 6), str(c, "distanceM"))
	}

	for _, rc := range list(p["stampHash"]) {
		c := rc.(obj)
		in := CanonicalV1Input{
			PathOct: strp(c, "pathOct"), PathInt: str(c, "pathInt"), Depth: i64(c, "depth"),
			Temporal: str(c, "temporal"), Assignment: str(c, "assignment"), Metric: str(c, "metric"),
			Point: str(c, "point"), PointValue: strp(c, "pointValue"),
			Lat: nump(c, "lat"), Lon: nump(c, "lon"), Alt: nump(c, "alt"),
			Source: str(c, "source"), CreatedAtMs: i64(c, "createdAt"),
		}
		canonical, _ := ToCanonicalStringV1(in)
		id, _ := StampIDV1(in)
		eq(t, "v1 canonical", canonical, str(c, "canonical"))
		eq(t, "v1 stamp id", id, str(c, "stampId"))
	}
}

func TestSegmentTraverse(t *testing.T) {
	p := pack(t, "segment-traverse-golden.json")
	cases := list(p["cases"])
	if len(cases) == 0 {
		t.Fatal("no cases")
	}
	for _, rc := range cases {
		c := rc.(obj)
		xyz := func(k string) [3]float64 {
			a := list(c[k])
			return [3]float64{a[0].(float64), a[1].(float64), a[2].(float64)}
		}
		steps, err := TraverseVoxelsBetweenEcef(xyz("start"), xyz("end"), int(num(c, "depth")))
		if err != nil {
			t.Fatal(err)
		}
		got := []string{}
		for _, s := range steps {
			got = append(got, s.String())
		}
		want := []string{}
		for _, s := range list(c["path_ints"]) {
			want = append(want, s.(string))
		}
		eq(t, str(c, "id"), got, want)
	}
}
