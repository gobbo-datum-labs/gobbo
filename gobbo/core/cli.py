import argparse
from dataclasses import asdict
from gobbo import __version__
from gobbo.core.gobbo import (
    gobbo_from_ecef, gobbo_from_lla, gobbo_from_utm, gobbo_from_mgrs,
    gobbo_from_las, gobbo_from_geojson, gobbo_from_srtm,
    gobbo_depth_for_precision, gobbo_depth_for_precision_lla, gobbo_center_ecef_m,
    gobbo_overlap, gobbo_diff, gobbo_fuse, gobbo_distance, GobboError, gobbo_radial_vector,
    gobbo_ned_basis, gobbo_horizon_plane, gobbo_voxel_to_ned, gobbo_voxels_to_ned, gobbo_to_nmea_ggga
)
from gobbo.core.gnss import gobbo_ppp_fuse
from gobbo.core.stamp_interactions import build_interaction_row
from gobbo.core.stamp_models import StampFact, StampSpatial
from gobbo.core.stamp_sentence import build_gobbo_sentence
import json
import sys

def main():
    parser = argparse.ArgumentParser(description='Gobbo Datum CLI - Universal Positioning Converter')
    parser.add_argument('--version', action='version', version=f'%(prog)s {__version__}')
    subparsers = parser.add_subparsers(dest='command', required=True)

    # Convert from coords
    convert = subparsers.add_parser('convert', help='Convert coordinates to Gobbo path')
    convert.add_argument('system', choices=['ecef', 'lla', 'utm', 'mgrs'], help='Coordinate system')
    convert.add_argument('coords', nargs='+', help='Coordinates (e.g., x y z for ecef)')
    convert.add_argument('--depth', type=int, default=10, help='Recursion depth')
    convert.add_argument('--error_threshold', type=float,
                         help='DEPRECATED legacy auto-depth heuristic (km); not the canonical rule. '
                              'Use --precision-m (Sphere-in-Cube) instead.')
    convert.add_argument('--precision-m', type=float, dest='precision_m',
                         help='Sphere-in-Cube depth selection: deepest depth whose single cell fully '
                              'contains the uncertainty sphere of this radius (m, 1.15 margin applied). '
                              'Overrides --depth. ecef/lla only.')
    convert.add_argument('--alt', type=float, default=0, help='Altitude for lla/utm/mgrs')
    convert.add_argument('--hemisphere', default='N', help='Hemisphere for utm (N/S)')

    # Convert from file
    convert_file = subparsers.add_parser('convert-file', help='Convert file to Gobbo voxels')
    convert_file.add_argument('format', choices=['las', 'geojson', 'hgt'], help='Input format')
    convert_file.add_argument('in_file', help='Input file path')
    convert_file.add_argument('--depth', type=int, default=10, help='Recursion depth')
    convert_file.add_argument('--error_threshold', type=float,
                              help='DEPRECATED legacy auto-depth heuristic (km); not the canonical '
                                   'Sphere-in-Cube rule')
    convert_file.add_argument('--solid', action='store_true', help='Fill solids for GeoJSON')
    convert_file.add_argument('--out', help='Output JSON file')

    # Overlap
    overlap = subparsers.add_parser('overlap', help='Compute voxel overlap ratio')
    overlap.add_argument('path1', type=int, help='Path int 1')
    overlap.add_argument('depth1', type=int, help='Depth 1')
    overlap.add_argument('path2', type=int, help='Path int 2')
    overlap.add_argument('depth2', type=int, help='Depth 2')

    # Diff
    diff = subparsers.add_parser('diff', help='Compute volume diff between voxel sets')
    diff.add_argument('vox1', help='.vox file1')
    diff.add_argument('vox2', help='.vox file2')

    # Fuse
    fuse = subparsers.add_parser('fuse', help='Fuse voxel sets')
    fuse.add_argument('vox1', help='.vox file1')
    fuse.add_argument('vox2', help='.vox file2')
    fuse.add_argument('--cutoff', type=float, default=0.7, help='Overlap cutoff')
    fuse.add_argument('--out', help='Output JSON file')

    # Distance
    distance = subparsers.add_parser('distance', help='Euclidean distance between Gobbo Voxel centres (km; centre -> centre)')
    distance.add_argument('path1', type=int, help='Path int 1')
    distance.add_argument('depth1', type=int, help='Depth 1')
    distance.add_argument('path2', type=int, help='Path int 2')
    distance.add_argument('depth2', type=int, help='Depth 2')

    # Radial vector
    radial = subparsers.add_parser('radial', help='G-Line (ECEF radial, down) unit vector at the voxel centre')
    radial.add_argument('path', type=int, help='Path int')
    radial.add_argument('depth', type=int, help='Depth')

    # NED basis
    ned = subparsers.add_parser('ned', help='GHN local NED basis at the voxel centre (dims 7-9)')
    ned.add_argument('path', type=int, help='Path int')
    ned.add_argument('depth', type=int, help='Depth')

    # Horizon plane
    horizon = subparsers.add_parser('horizon', help='H-Plane at the voxel centre (normal = G-Line, point = centre)')
    horizon.add_argument('path', type=int, help='Path int')
    horizon.add_argument('depth', type=int, help='Depth')

    # Voxel to NED
    voxel_ned = subparsers.add_parser(
        'voxel-ned',
        help='Target voxel in GHN local NED (m) relative to ref: centre -> centre, frame at the ref centre',
    )
    voxel_ned.add_argument('ref_path', type=int, help='Ref path int')
    voxel_ned.add_argument('ref_depth', type=int, help='Ref depth')
    voxel_ned.add_argument('target_path', type=int, help='Target path int')
    voxel_ned.add_argument('target_depth', type=int, help='Target depth')

    # Voxels to NED
    voxels_ned = subparsers.add_parser('voxels-ned', help='Batch voxel-ned (centre -> centre, frame at the ref centre)')
    voxels_ned.add_argument('ref_path', type=int, help='Ref path int')
    voxels_ned.add_argument('ref_depth', type=int, help='Ref depth')
    voxels_ned.add_argument('targets', nargs='+', help='Target path:depth pairs, e.g., 123:10 456:15')

    # NMEA
    nmea = subparsers.add_parser('nmea', help='Generate NMEA GGA from voxel')
    nmea.add_argument('path', type=int, help='Path int')
    nmea.add_argument('depth', type=int, help='Depth')
    nmea.add_argument('--utc_time', default='123456.00', help='UTC time')
    nmea.add_argument('--hdop', type=float, default=1.0, help='HDOP')
    nmea.add_argument('--fix_quality', type=int, default=1, help='Fix quality')
    nmea.add_argument('--num_sat', type=int, default=8, help='Num satellites')
    nmea.add_argument('--age', type=float, default=1.0, help='Age')
    nmea.add_argument('--station_id', type=int, default=0, help='Station ID')

    # PPP-refine
    ppp = subparsers.add_parser('ppp-refine', help='Refine voxels via PPP baseline')
    ppp.add_argument('vox1', help='.vox file1')
    ppp.add_argument('--vox2', help='.vox file2 (optional, defaults to vox1)')
    ppp.add_argument('obs', help='RINEX obs file1')
    ppp.add_argument('--obs2', help='RINEX obs file2 (optional, defaults to obs)')
    ppp.add_argument('--out', default='refined.vox', help='Output JSON file')

    # Map-scene
    map_scene_parser = subparsers.add_parser('map-scene', help='Map image to labeled Gobbo voxels')
    map_scene_parser.add_argument('image', help='RGB image file')
    map_scene_parser.add_argument('--gps', nargs=3, type=float, help='LLA: lat lon alt')
    map_scene_parser.add_argument('--depth', type=int, default=40, help='Voxel depth')
    map_scene_parser.add_argument('--out', default='voxels.json', help='Output JSON')

    # STAMP sentence builder
    stamp_sentence = subparsers.add_parser(
        'stamp-sentence',
        help='Build canonical STAMP sentence from fields',
    )
    stamp_sentence.add_argument('--path-int', type=int, required=True, help='STAMP spatial pathInt')
    stamp_sentence.add_argument('--depth', type=int, required=True, help='STAMP depth')
    stamp_sentence.add_argument('--path-oct', help='Optional canonical pathOct')
    stamp_sentence.add_argument('--temporal', required=True, help='ISO timestamp for the STAMP')
    stamp_sentence.add_argument('--assignment', required=True, help='Assignment field')
    stamp_sentence.add_argument('--metric', required=True, help='Metric field')
    stamp_sentence.add_argument('--point', type=float, help='Numeric point value')
    stamp_sentence.add_argument('--point-value', help='Non-numeric point value fallback')
    stamp_sentence.add_argument('--stamp-id', help='Optional stable STAMP identifier')
    stamp_sentence.add_argument(
        '--fact-kind',
        default='raw_measurement',
        help='Fact kind (B.12): raw_measurement | derived_measurement | estimate | label | correction',
    )

    # STAMP interaction row calculator
    stamp_interaction = subparsers.add_parser(
        'stamp-interaction',
        help='Compute deterministic interaction row between two STAMP facts',
    )
    stamp_interaction.add_argument('--anchor-path-int', type=int, required=True, help='Anchor pathInt')
    stamp_interaction.add_argument('--anchor-depth', type=int, required=True, help='Anchor depth')
    stamp_interaction.add_argument('--anchor-path-oct', help='Optional anchor pathOct')
    stamp_interaction.add_argument('--anchor-time', required=True, help='Anchor timestamp (ISO)')
    stamp_interaction.add_argument('--anchor-assignment', required=True, help='Anchor assignment')
    stamp_interaction.add_argument('--anchor-metric', required=True, help='Anchor metric')
    stamp_interaction.add_argument('--anchor-point', type=float, help='Anchor numeric point')
    stamp_interaction.add_argument('--anchor-point-value', help='Anchor non-numeric point value')
    stamp_interaction.add_argument('--anchor-stamp-id', help='Anchor stamp identifier')
    stamp_interaction.add_argument(
        '--anchor-ecef-m',
        nargs=3,
        type=float,
        required=True,
        metavar=('X', 'Y', 'Z'),
        help='Anchor Gobbo Voxel centre in ECEF meters (centre doctrine; see `gobbo center`)',
    )
    stamp_interaction.add_argument('--neighbor-path-int', type=int, required=True, help='Neighbor pathInt')
    stamp_interaction.add_argument('--neighbor-depth', type=int, required=True, help='Neighbor depth')
    stamp_interaction.add_argument('--neighbor-path-oct', help='Optional neighbor pathOct')
    stamp_interaction.add_argument('--neighbor-time', required=True, help='Neighbor timestamp (ISO)')
    stamp_interaction.add_argument('--neighbor-assignment', required=True, help='Neighbor assignment')
    stamp_interaction.add_argument('--neighbor-metric', required=True, help='Neighbor metric')
    stamp_interaction.add_argument('--neighbor-point', type=float, help='Neighbor numeric point')
    stamp_interaction.add_argument('--neighbor-point-value', help='Neighbor non-numeric point value')
    stamp_interaction.add_argument('--neighbor-stamp-id', help='Neighbor stamp identifier')
    stamp_interaction.add_argument(
        '--neighbor-ecef-m',
        nargs=3,
        type=float,
        required=True,
        metavar=('X', 'Y', 'Z'),
        help='Neighbor Gobbo Voxel centre in ECEF meters (centre doctrine; see `gobbo center`)',
    )

    # Centre lookup (feeds stamp-interaction)
    center = subparsers.add_parser('center', help='Gobbo Voxel centre (seam point where all eight children meet) in ECEF meters')
    center.add_argument('path', type=int, help='Path int')
    center.add_argument('depth', type=int, help='Depth')

    args = parser.parse_args()

    try:
        if args.command == 'convert':
            if args.system == 'ecef':
                x, y, z = map(float, args.coords[:3])
                depth = args.depth
                if args.precision_m is not None:
                    depth = gobbo_depth_for_precision(x, y, z, args.precision_m)
                path, depth = gobbo_from_ecef(x, y, z, depth, args.error_threshold)
            elif args.system == 'lla':
                lat, lon = map(float, args.coords[:2])
                depth = args.depth
                if args.precision_m is not None:
                    depth = gobbo_depth_for_precision_lla(lat, lon, args.alt, args.precision_m)
                path, depth = gobbo_from_lla(lat, lon, args.alt, depth, args.error_threshold)
            elif args.system == 'utm':
                zone = int(args.coords[0])
                easting, northing = map(float, args.coords[1:3])
                path, depth = gobbo_from_utm(zone, easting, northing, args.hemisphere, args.alt, args.depth, args.error_threshold)
            elif args.system == 'mgrs':
                mgrs_str = args.coords[0]
                path, depth = gobbo_from_mgrs(mgrs_str, args.alt, args.depth, args.error_threshold)
            print(f"Path: {path}, Depth: {depth}")

        elif args.command == 'convert-file':
            if args.format == 'las':
                voxels = gobbo_from_las(args.in_file, args.depth, args.error_threshold)
            elif args.format == 'geojson':
                voxels = gobbo_from_geojson(args.in_file, args.depth, args.error_threshold, args.solid)
            elif args.format == 'hgt':
                voxels = gobbo_from_srtm(args.in_file, args.depth, args.error_threshold)
            if args.out:
                with open(args.out, 'w') as f:
                    json.dump(voxels, f)
                print(f"Output written to {args.out}")
            else:
                print(json.dumps(voxels[:10]))  # Sample

        elif args.command == 'overlap':
            ratio = gobbo_overlap(args.path1, args.depth1, args.path2, args.depth2)
            print(f"Overlap ratio: {ratio}")

        elif args.command == 'diff':
            with open(args.vox1, 'r') as f1, open(args.vox2, 'r') as f2:
                v1 = json.load(f1)
                v2 = json.load(f2)
            change, ratio = gobbo_diff(v1, v2)
            print(f"Volume change: {change} km³, Ratio: {ratio}")

        elif args.command == 'fuse':
            with open(args.vox1, 'r') as f1, open(args.vox2, 'r') as f2:
                v1 = json.load(f1)
                v2 = json.load(f2)
            fused = gobbo_fuse(v1, v2, args.cutoff)
            if args.out:
                with open(args.out, 'w') as f:
                    json.dump(fused, f)
                print(f"Fused output to {args.out}")
            else:
                print(json.dumps(fused[:10]))

        elif args.command == 'distance':
            dist = gobbo_distance(args.path1, args.depth1, args.path2, args.depth2)
            print(f"Distance (centre -> centre): {dist} km")

        elif args.command == 'center':
            x, y, z = gobbo_center_ecef_m(args.path, args.depth)
            print(f"Centre ECEF m: {x} {y} {z}")

        elif args.command == 'radial':
            vec = gobbo_radial_vector(args.path, args.depth)
            print(vec)

        elif args.command == 'ned':
            north, east, down = gobbo_ned_basis(args.path, args.depth)
            print(f"North: {north}\nEast: {east}\nDown: {down}")

        elif args.command == 'horizon':
            normal, point = gobbo_horizon_plane(args.path, args.depth)
            print(f"Normal: {normal}\nPoint: {point}")

        elif args.command == 'voxel-ned':
            n, e, d = gobbo_voxel_to_ned(args.ref_path, args.ref_depth, args.target_path, args.target_depth)
            print(f"N: {n}, E: {e}, D: {d}")

        elif args.command == 'voxels-ned':
            targets = [tuple(map(int, t.split(':'))) for t in args.targets]
            neds = gobbo_voxels_to_ned(args.ref_path, args.ref_depth, targets)
            print(json.dumps(neds))

        elif args.command == 'nmea':
            sentence = gobbo_to_nmea_ggga(args.path, args.depth, args.utc_time, args.hdop, args.fix_quality, args.num_sat, args.age, args.station_id)
            print(sentence)

        elif args.command == 'ppp-refine':
            with open(args.vox1, 'r') as f1:
                v1 = json.load(f1)
            v2 = json.load(open(args.vox2, 'r')) if args.vox2 else v1
            obs2 = args.obs2 if args.obs2 else args.obs
            fused = gobbo_ppp_fuse(v1, v2, args.obs, obs2)
            with open(args.out, 'w') as f:
                json.dump(fused, f)
            print(f"Refined voxels written to {args.out}")

        elif args.command == 'map-scene':
            import cv2
            from gobbo.nav.da3_yolo import scene_map

            rgb = cv2.imread(args.image)
            if rgb is None:
                print("Error: Invalid image file")
                sys.exit(1)
            voxels = scene_map(rgb, gps_lla=args.gps, depth=args.depth)
            with open(args.out, 'w') as f:
                json.dump(voxels, f)
            print(f"Mapped {len(voxels)} voxels to {args.out}")

        elif args.command == 'stamp-sentence':
            stamp = StampFact(
                spatial=StampSpatial(path_int=args.path_int, depth=args.depth, path_oct=args.path_oct),
                temporal=args.temporal,
                assignment=args.assignment,
                metric=args.metric,
                point=args.point,
                point_value=args.point_value,
                stamp_id=args.stamp_id,
                fact_kind=args.fact_kind,
            )
            print(build_gobbo_sentence(stamp))

        elif args.command == 'stamp-interaction':
            anchor = StampFact(
                spatial=StampSpatial(
                    path_int=args.anchor_path_int,
                    depth=args.anchor_depth,
                    path_oct=args.anchor_path_oct,
                ),
                temporal=args.anchor_time,
                assignment=args.anchor_assignment,
                metric=args.anchor_metric,
                point=args.anchor_point,
                point_value=args.anchor_point_value,
                stamp_id=args.anchor_stamp_id,
            )
            neighbor = StampFact(
                spatial=StampSpatial(
                    path_int=args.neighbor_path_int,
                    depth=args.neighbor_depth,
                    path_oct=args.neighbor_path_oct,
                ),
                temporal=args.neighbor_time,
                assignment=args.neighbor_assignment,
                metric=args.neighbor_metric,
                point=args.neighbor_point,
                point_value=args.neighbor_point_value,
                stamp_id=args.neighbor_stamp_id,
            )
            row = build_interaction_row(
                anchor=anchor,
                neighbor=neighbor,
                anchor_ecef_m=tuple(args.anchor_ecef_m),
                neighbor_ecef_m=tuple(args.neighbor_ecef_m),
            )
            print(json.dumps(asdict(row), ensure_ascii=True))

    except GobboError as e:
        print(f"Error: {e}")
        sys.exit(1)
    except ValueError as e:
        print(f"Input error: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"Unexpected error: {e}")
        sys.exit(1)

if __name__ == '__main__':
    main()