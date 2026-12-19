// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
// Implements Gobbo 9D Voxel Datum and STAMP Technology (Adam Gobbo, inventor).

using System.Collections.Generic;
using System.Numerics;

namespace GobboDatumLabs
{
    /// <summary>One row of the level table (spec/LEVELS.md section 3).</summary>
    public sealed class LevelRow
    {
        internal LevelRow(
            int level, BigInteger edgePm, string dmsUnit, int dmsDecimals, string dmUnit, int dmDecimals,
            int ddDecimals, int heightDecimals)
        {
            Level = level;
            EdgePm = edgePm;
            DmsUnit = dmsUnit;
            DmsDecimals = dmsDecimals;
            DmUnit = dmUnit;
            DmDecimals = dmDecimals;
            DdDecimals = ddDecimals;
            HeightDecimals = heightDecimals;
        }

        /// <summary>The level (depth), 0 to 60.</summary>
        public int Level { get; }
        /// <summary>Edge of the Gobbo Voxel, whole picometres rounded down.</summary>
        public BigInteger EdgePm { get; }
        /// <summary>Degrees, minutes, seconds: the smallest unit that must be written (<c>degree</c>, <c>minute</c> or <c>second</c>).</summary>
        public string DmsUnit { get; }
        /// <summary>Degrees, minutes, seconds: decimals of that unit.</summary>
        public int DmsDecimals { get; }
        /// <summary>Degrees and decimal minutes: the smallest unit that must be written (<c>degree</c> or <c>minute</c>).</summary>
        public string DmUnit { get; }
        /// <summary>Degrees and decimal minutes: decimals of that unit.</summary>
        public int DmDecimals { get; }
        /// <summary>Decimal degrees: decimals of a degree.</summary>
        public int DdDecimals { get; }
        /// <summary>Height: decimals of a metre.</summary>
        public int HeightDecimals { get; }
    }

    /// <summary>
    /// The level table (spec/LEVELS.md): the edge of the Gobbo Voxel at every
    /// level and the fewest written digits of a latitude, a longitude and a
    /// height that reach it. Whole-number arithmetic only. The table defines
    /// no identity: the level of a record comes from its stated error, never
    /// from how many digits were written.
    /// </summary>
    public static class Levels
    {
        /// <summary>The deepest level of the datum.</summary>
        public const int MaxLevel = 60;
        /// <summary>Whole degrees are enough.</summary>
        public const string UnitDegree = "degree";
        /// <summary>Degrees and minutes must be written.</summary>
        public const string UnitMinute = "minute";
        /// <summary>Degrees, minutes and seconds must be written.</summary>
        public const string UnitSecond = "second";

        /// <summary>One degree of arc along the equator of WGS 84, to the nearest picometre.</summary>
        public static readonly BigInteger DegreePm = new BigInteger(111_319_490_793_273_573L);
        private static readonly BigInteger MetrePm = BigInteger.Pow(10, 12);

        /// <summary>Smallest n &gt;= 0 with width &lt;= unitEdges * 10^n.</summary>
        private static int Decimals(BigInteger width, BigInteger unitEdges)
        {
            int n = 0;
            BigInteger reach = unitEdges;
            while (width > reach)
            {
                reach *= 10;
                n++;
            }
            return n;
        }

        /// <summary>The row of one level, 0 to 60; any other level is refused.</summary>
        public static LevelRow Row(int level)
        {
            if (level < 0 || level > MaxLevel) throw new GobboException("level must be a whole number from 0 to 60");
            BigInteger root = GobboDatum.RootPm;
            BigInteger width = DegreePm << level;
            BigInteger perMinute = root * 60;
            string dmsUnit = UnitDegree;
            int dmsDecimals = 0;
            string dmUnit = UnitDegree;
            int dmDecimals = 0;
            if (width > root)
            {
                dmUnit = UnitMinute;
                dmDecimals = Decimals(width, perMinute);
                if (width <= perMinute)
                {
                    dmsUnit = UnitMinute;
                }
                else
                {
                    dmsUnit = UnitSecond;
                    dmsDecimals = Decimals(width, root * 3600);
                }
            }
            return new LevelRow(
                level, root >> level, dmsUnit, dmsDecimals, dmUnit, dmDecimals, Decimals(width, root),
                Decimals(MetrePm << level, root));
        }

        /// <summary>All 61 rows, level 0 first.</summary>
        public static IReadOnlyList<LevelRow> Table()
        {
            var rows = new List<LevelRow>(MaxLevel + 1);
            for (int level = 0; level <= MaxLevel; level++) rows.Add(Row(level));
            return rows;
        }
    }
}
