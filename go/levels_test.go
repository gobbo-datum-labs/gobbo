// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

package gobbo

import "testing"

func levelCase(r Level) obj {
	return obj{
		"level": float64(r.Level), "edgePm": r.EdgePm.String(), "dmsUnit": r.DmsUnit,
		"dmsDecimals": float64(r.DmsDecimals), "dmUnit": r.DmUnit, "dmDecimals": float64(r.DmDecimals),
		"ddDecimals": float64(r.DdDecimals), "heightDecimals": float64(r.HeightDecimals),
	}
}

func TestLevelTable(t *testing.T) {
	p := pack(t, "level-table-vectors.json")
	eq(t, "degreePm", DegreePm().String(), str(p, "degreePm"))
	rows := list(p["rows"])
	table := LevelTable()
	if len(rows) != 61 || len(table) != 61 {
		t.Fatalf("rows: pack %d table %d", len(rows), len(table))
	}
	for i, raw := range rows {
		c := raw.(obj)
		got, err := LevelRow(int(i64(c, "level")))
		if err != nil {
			t.Fatalf("level %v: %v", c["level"], err)
		}
		eq(t, "row", levelCase(got), c)
		eq(t, "table row", levelCase(table[i]), c)
	}
	for _, raw := range list(p["refused"]) {
		if _, err := LevelRow(int(raw.(float64))); err == nil {
			t.Errorf("level %v must be refused", raw)
		}
	}
}
