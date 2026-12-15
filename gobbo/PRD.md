# Gobbo Datum SDK Product Requirements Document (PRD)

> **Historical MVP scope (Nov 2025) — superseded.** This PRD predates the 9D datum and STAMP. Current facts: depth is capped at **60** (not infinite); **time is dimension 4**; STAMP records are part of the SDK; the LLA transform is the exact frozen WGS-84 fixed-point transform (no simplified ellipsoid); voxel-to-voxel distance is **centre → centre**. See `docs/formal/PRIMER.md` and `docs/training/`.

## Document Information
- **Version**: 1.0
- **Date**: November 25, 2025
- **Author**: Grok AI (Synthesized from Conversation Specifications)
- **Status**: Draft for MVP Deployment
- **Purpose**: This PRD defines the requirements for the Gobbo Datum SDK, an open-source Python tool that acts as "the one datum to rule them all." It converts coordinates from systems like ECEF, LLA, UTM, MGRS, and data formats like LAS (LiDAR), GeoJSON, SRTM GeoTIFF into Gobbo's binary octree paths for alignment, overlap, diff, and fusion. Gobbo is strictly positioning-only: A 1 million km ECEF geo-locked octree with binary subdivision (8 children per level) nested to depth 60, using 0-7 labels in concatenated paths (no decimals, base-8 int compression for memory/speed). No data storage, no timestamps, no payloads, no AI analysis, no uploads/downloads, no database integrations—pure mathematical positioning for deterministic, reproducible spatial operations.

## Executive Summary
Gobbo Datum is the universal voxel translator that unifies any spatial data source into a single, precise framework. By hashing points into compact paths (e.g., "703" as base-8 int 451), it enables seamless alignment and operations across formats without reprojection pains. Built for users to say "This is better because it's in Gobbo," the SDK is a lightweight CLI/package with commands like `gobbo convert las scan.las --depth 20 --out gobbo.vox` and `gobbo-diff a.vox b.vox`. Pure Python (no dependencies), Apache-2.0 licensed OSS for GitHub launch. MVP deploys as pip-installable package, targeting geospatial/robotics devs. Monetize pro features like cloud API ($49/mo). Quick win: Virality through demos fusing drone LAS with SRTM diffs.

## Problem Statement
Geospatial and robotics users waste hours aligning disparate data (e.g., LiDAR LAS from surveys vs. GeoJSON boundaries vs. SRTM rasters), with errors from datum mismatches (5-10m in UTM) or fixed precision (1cm in SLAM). Existing datums like ECEF are point-based (no volumes), while standards like WGS84 lack infinite scaling. Gobbo solves this by providing a universal volumetric datum: Hash any input to aligned cubes, enabling instant overlap/diff/fuse with bounded errors (cube size halves precision).

## Target Audience and Personas
- **Primary Segments**: Geospatial analysts (surveying/mining), robotics engineers (precision tasks), AR devs (overlays), environmental scientists (change detection).
- **Persona 1**: "Jordan Lee," 32, geospatial analyst at a mid-size surveying firm ($10-50M revenue). JTBD: Fuse drone LAS with historical SRTM for volume changes; Pain: 2-4hr reprojection per project; Gain: Gobbo aligns in seconds with verifiable precision.
- **Persona 2**: "Alex Rivera," 28, robotics dev at a med-tech startup. JTBD: Calibrate robot arms to sub-mm using sensor data; Pain: Sensor drift consumes 30min/shift; Gain: Gobbo's auto-depth bounds errors, reducing rework 10-15%.

## Key Features and Requirements
### Core Positioning Engine
- Req 1.1: gobbo_path: Input ECEF XYZ (km), output base-8 int path, depth. Use octant labels (label = 4*[x>=half] + 2*[y>=half] + 1*[z>=half]), shift to positive (add 500k km/axis).
- Req 1.2: gobbo_to_ecef: Inverse path to center/min/max bounds. Round-trip for validation.
- Req 1.3: Dynamic depth: error_threshold param auto-computes depth (while size > threshold*2).
- Req 1.4: Error handling: Validate bounds/depth, log GobboError.

### Multi-System Converters
- Req 2.1: gobbo_from_any(system, coords, depth/error_threshold): Handle 'ecef', 'lla', 'utm', 'mgrs'. Formulas: exact WGS-84 (a = 6378137.0 m, b = 6356752.314245 m) via the frozen identity-epoch-v2 fixed-point transform; no simplified ellipsoid.
- Req 2.2: Alt/hemisphere support for LLA/UTM/MGRS.

### Format Parsers
- Req 3.1: gobbo_convert --in file --format las/geojson/tiff --depth/error_threshold --out vox.json
- Req 3.2: LAS: Parse points (loop over binary; no laspy—use struct for header/points).
- Req 3.3: GeoJSON: Parse features (points/polygons/lines to ECEF; --solid fills volumes).
- Req 3.4: SRTM GeoTIFF: Parse raster (loop over pixels; elev as alt, grid to points).
- Req 3.5: Output .vox: JSON array of {path_int, depth} per voxel (compact, loadable).

### Spatial Ops Suite
- Req 4.1: gobbo_overlap(path1, depth1, path2, depth2): Ratio 0-1 (intersect vol / vol1).
- Req 4.2: gobbo_diff(vox1, vox2): Volume change (km³) + ratio.
- Req 4.3: gobbo_fuse(vox1, vox2, cutoff=0.7): Merge if overlap > cutoff; output combined .vox (average if conflicting).
- Req 4.4: gobbo_distance(path1, depth1, path2, depth2): Euclidean metres between the two voxels' centres (centre → centre).

### CLI Interface
- Req 5.1: argparse for convert/overlap/diff/fuse/distance.
- Req 5.2: Logging: Info for ops, errors for failures.
- Req 5.3: --out json/csv for .vox (array of paths).

## Non-Functional Requirements
- **Performance**: O(depth) per op (<1ms/query); <5s for 100K points.
- **Memory**: Base-8 ints (8 bytes/path); grid loads in RAM only.
- **Security**: Offline-only; no network.
- **Compatibility**: Python 3.6+; pure math.
- **Testing**: Unit tests for each func (e.g., assert paths for known coords).
- **Docs**: README.md with examples, install guide, contribution notes.
- **License**: Apache-2.0 for OSS.

## Deployment and Iteration
- **MVP Launch**: GitHub repo; pip / PyPI via `pyproject.toml` (`python -m build`).
- **Versions**: v0.1.0 (core/converters), v0.2.0 (parsers), v1.0 (ops suite).
- **Monetization**: Free OSS; pro: $49/mo cloud API, plugins.
- **Validation**: GitHub metrics (stars/downloads); user surveys in README.

This PRD is complete, self-contained—feed to AI for code, demos, or expansions.