// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text.Json;
using Xunit;

namespace GobboDatumLabs.Tests
{
    /// <summary>The level table (spec/LEVELS.md) against conformance/level-table-vectors.json.</summary>
    public class LevelsTests
    {
        private static readonly JsonElement P = Pack.Load("level-table-vectors.json");

        private static string AsCase(LevelRow r) => string.Join("|",
            r.Level.ToString(CultureInfo.InvariantCulture), r.EdgePm.ToString(CultureInfo.InvariantCulture), r.DmsUnit,
            r.DmsDecimals.ToString(CultureInfo.InvariantCulture), r.DmUnit, r.DmDecimals.ToString(CultureInfo.InvariantCulture),
            r.DdDecimals.ToString(CultureInfo.InvariantCulture), r.HeightDecimals.ToString(CultureInfo.InvariantCulture));

        private static string AsCase(JsonElement c) => string.Join("|",
            c.Int("level").ToString(CultureInfo.InvariantCulture), c.Str("edgePm"), c.Str("dmsUnit"),
            c.Int("dmsDecimals").ToString(CultureInfo.InvariantCulture), c.Str("dmUnit"),
            c.Int("dmDecimals").ToString(CultureInfo.InvariantCulture), c.Int("ddDecimals").ToString(CultureInfo.InvariantCulture),
            c.Int("heightDecimals").ToString(CultureInfo.InvariantCulture));

        [Fact]
        public void EveryRow()
        {
            Assert.Equal(P.Str("degreePm"), Levels.DegreePm.ToString(CultureInfo.InvariantCulture));
            List<JsonElement> rows = P.Items("rows").ToList();
            IReadOnlyList<LevelRow> table = Levels.Table();
            Assert.Equal(61, rows.Count);
            Assert.Equal(61, table.Count);
            for (int i = 0; i < rows.Count; i++)
            {
                Assert.Equal(AsCase(rows[i]), AsCase(Levels.Row(rows[i].Int("level"))));
                Assert.Equal(AsCase(rows[i]), AsCase(table[i]));
            }
        }

        [Fact]
        public void Refused()
        {
            List<JsonElement> levels = P.Items("refused").ToList();
            Assert.Equal(3, levels.Count);
            foreach (JsonElement level in levels) Assert.Throws<GobboException>(() => Levels.Row(level.GetInt32()));
        }
    }
}
