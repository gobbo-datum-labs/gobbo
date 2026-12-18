// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

package gobbo

import (
	"errors"
	"fmt"
	"math"
	"math/big"
	"regexp"
	"strconv"
	"strings"
)

const FactKindEstimate = "estimate"

// ScorableStamp holds the fields of a STAMP that scoring reads.
type ScorableStamp struct {
	StampID     string
	PathInt     string
	Depth       uint
	TemporalMs  int64
	Assignment  string
	Metric      string
	Point       string
	PointUnit   string
	PointError  *float64
	Source      string
	CreatedAtMs int64
	IssuedAtMs  *int64 // when an E-STAMP was issued; CreatedAtMs when nil
	FactKind    string
}

// EStampScore is how an E-STAMP compared with the STAMP it predicted.
// Nil pointers mean neither STAMP stated an error.
type EStampScore struct {
	EStampID      string
	StampID       string
	Error         float64 // observed minus forecast
	AbsError      float64
	LeadTimeS     float64
	CombinedSigma *float64
	Z             *float64
	WithinError   *bool
	CommonPathInt string
	CommonDepth   uint
	Sentence      string
}

var numberRe = regexp.MustCompile(`^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$`)

func parsePoint(p string) (float64, bool) {
	t := strings.TrimSpace(p)
	if !numberRe.MatchString(t) {
		return 0, false
	}
	v, err := strconv.ParseFloat(t, 64)
	if err != nil || math.IsInf(v, 0) || math.IsNaN(v) {
		return 0, false
	}
	return v, true
}

func ancestor(pathInt string, depth, toDepth uint) (*big.Int, error) {
	v, ok := new(big.Int).SetString(pathInt, 10)
	if !ok || v.Sign() < 0 {
		return nil, fmt.Errorf("pathInt is not a non-negative integer: %q", pathInt)
	}
	return v.Rsh(v, 3*(depth-toDepth)), nil
}

// ScoreEStamp scores an E-STAMP against the real STAMP for the same place,
// time, subject and metric (spec/STAMP.md section 5).
func ScoreEStamp(estamp, observed ScorableStamp, timeToleranceMs int64) (*EStampScore, error) {
	if estamp.FactKind != FactKindEstimate {
		return nil, errors.New("first argument must be an E-STAMP (fact kind 'estimate')")
	}
	if observed.FactKind == FactKindEstimate {
		return nil, errors.New("second argument must be an observation, not another E-STAMP")
	}
	if estamp.Assignment != observed.Assignment {
		return nil, errors.New("assignment differs")
	}
	if estamp.Metric != observed.Metric {
		return nil, errors.New("metric differs")
	}
	if estamp.PointUnit != "" && observed.PointUnit != "" && estamp.PointUnit != observed.PointUnit {
		return nil, errors.New("unit differs")
	}
	dt := estamp.TemporalMs - observed.TemporalMs
	if dt < 0 {
		dt = -dt
	}
	if dt > timeToleranceMs {
		return nil, errors.New("valid times differ by more than the tolerance")
	}
	commonDepth := estamp.Depth
	if observed.Depth < commonDepth {
		commonDepth = observed.Depth
	}
	a, err := ancestor(estamp.PathInt, estamp.Depth, commonDepth)
	if err != nil {
		return nil, err
	}
	b, err := ancestor(observed.PathInt, observed.Depth, commonDepth)
	if err != nil {
		return nil, err
	}
	if a.Cmp(b) != 0 {
		return nil, errors.New("the two STAMPs are in different Gobbo Voxels")
	}
	forecast, ok1 := parsePoint(estamp.Point)
	actual, ok2 := parsePoint(observed.Point)
	if !ok1 || !ok2 {
		return nil, errors.New("only numeric Points can be scored")
	}
	score := &EStampScore{
		EStampID:      estamp.StampID,
		StampID:       observed.StampID,
		Error:         actual - forecast,
		CommonPathInt: a.String(),
		CommonDepth:   commonDepth,
	}
	score.AbsError = math.Abs(score.Error)
	sumSq, have := 0.0, false
	for _, e := range []*float64{estamp.PointError, observed.PointError} {
		if e != nil {
			sumSq += *e * *e
			have = true
		}
	}
	verdict := "with no stated ±"
	if have {
		c := math.Sqrt(sumSq)
		score.CombinedSigma = &c
		if c != 0 {
			z := score.Error / c
			score.Z = &z
		}
		within := score.AbsError <= c
		score.WithinError = &within
		if within {
			verdict = "within its ±"
		} else {
			verdict = "outside its ±"
		}
	}
	issued := estamp.CreatedAtMs
	if estamp.IssuedAtMs != nil {
		issued = *estamp.IssuedAtMs
	}
	score.LeadTimeS = float64(estamp.TemporalMs-issued) / 1000
	unit := estamp.PointUnit
	if unit == "" {
		unit = observed.PointUnit
	}
	u := ""
	if unit != "" {
		u = " " + unit
	}
	f := func(x float64) string { s, _ := JSNumberString(x); return s }
	score.Sentence = fmt.Sprintf("%s's forecast of %s's %s was %s%s; %s observed %s%s, an error of %s%s, %s, %s s ahead.",
		estamp.Source, estamp.Assignment, estamp.Metric, f(forecast), u,
		observed.Source, f(actual), u, f(score.Error), u, verdict, f(score.LeadTimeS))
	return score, nil
}
