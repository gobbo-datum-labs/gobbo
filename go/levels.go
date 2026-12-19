// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

package gobbo

// The level table (spec/LEVELS.md): the edge of the Gobbo Voxel at every
// level and the fewest written digits of a latitude, a longitude and a
// height that reach it. Whole-number arithmetic only. Conformance vectors:
// conformance/level-table-vectors.json.
//
// The table defines no identity. The level of a record comes from its
// stated error, never from how many digits were written.

import (
	"errors"
	"math/big"
)

// MaxLevel is the deepest level of the datum.
const MaxLevel = 60

// The units a written latitude or longitude can end in.
const (
	UnitDegree = "degree"
	UnitMinute = "minute"
	UnitSecond = "second"
)

// DegreePm is one degree of arc along the equator of WGS 84, to the nearest
// picometre.
func DegreePm() *big.Int { return big.NewInt(111_319_490_793_273_573) }

// Level is one row of the level table.
type Level struct {
	// Level is the level (depth), 0 to 60.
	Level int
	// EdgePm is the edge of the Gobbo Voxel, whole picometres rounded down.
	EdgePm *big.Int
	// DmsUnit is the smallest unit that must be written in degrees, minutes
	// and seconds; DmsDecimals is the decimals of that unit.
	DmsUnit     string
	DmsDecimals int
	// DmUnit is the smallest unit that must be written in degrees and
	// decimal minutes; DmDecimals is the decimals of that unit.
	DmUnit     string
	DmDecimals int
	// DdDecimals is the decimals of a degree in decimal degrees.
	DdDecimals int
	// HeightDecimals is the decimals of a metre in a height.
	HeightDecimals int
}

// levelDecimals is the smallest n >= 0 with width <= unitEdges * 10^n.
func levelDecimals(width, unitEdges *big.Int) int {
	n := 0
	reach := new(big.Int).Set(unitEdges)
	ten := big.NewInt(10)
	for width.Cmp(reach) > 0 {
		reach.Mul(reach, ten)
		n++
	}
	return n
}

// LevelRow is the row of one level, 0 to 60; any other level is refused.
func LevelRow(level int) (Level, error) {
	if level < 0 || level > MaxLevel {
		return Level{}, errors.New("gobbo levels: level must be a whole number from 0 to 60")
	}
	shift := uint(level)
	width := new(big.Int).Lsh(DegreePm(), shift)
	perMinute := new(big.Int).Mul(rootPm, big.NewInt(60))
	perSecond := new(big.Int).Mul(rootPm, big.NewInt(3600))
	row := Level{
		Level:          level,
		EdgePm:         new(big.Int).Rsh(rootPm, shift),
		DmsUnit:        UnitDegree,
		DmUnit:         UnitDegree,
		DdDecimals:     levelDecimals(width, rootPm),
		HeightDecimals: levelDecimals(new(big.Int).Lsh(pow10(12), shift), rootPm),
	}
	if width.Cmp(rootPm) > 0 {
		row.DmUnit = UnitMinute
		row.DmDecimals = levelDecimals(width, perMinute)
		if width.Cmp(perMinute) <= 0 {
			row.DmsUnit = UnitMinute
		} else {
			row.DmsUnit = UnitSecond
			row.DmsDecimals = levelDecimals(width, perSecond)
		}
	}
	return row, nil
}

// LevelTable is all 61 rows, level 0 first.
func LevelTable() []Level {
	rows := make([]Level, 0, MaxLevel+1)
	for level := 0; level <= MaxLevel; level++ {
		row, _ := LevelRow(level)
		rows = append(rows, row)
	}
	return rows
}
