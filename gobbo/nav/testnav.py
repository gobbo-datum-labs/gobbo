import numpy as np
from ultralytics import YOLO
from depth_anything_3.api import DepthAnything3
from gobbo.core.gobbo import gobbo_from_ecef, gobbo_fuse, gobbo_to_lla, gobbo_distance, gobbo_diff, gobbo_to_ecef
from pyproj import Transformer
import json
import os
import glob
from gobbo.core.gobbo import GobboError

# Init models (load once)
da3 = DepthAnything3.from_pretrained("depth-anything/DA3-BASE")
yolo = YOLO("yolov8n.pt")

def scene_map(rgb_image, gps_lla=None, K=None, R=np.eye(3), intrinsics_from_android=True, depth=40, yolo_conf=0.5):
    """
    Map RGB image to labeled Gobbo voxels using DA3 depth + YOLO semantics.
    - rgb_image: np.array (H,W,3)
    - gps_lla: (lat, lon, alt) for anchor; if None, relative mode
    - K: 3x3 intrinsics; if None, assume Android fixed-lens (stub values)
    - R: 3x3 rotation from Android SensorManager
    Returns: list of {'path_int': int, 'depth': int, 'label': str, 'lla': (lat,lon,alt)}
    """
    if K is None:
        # Stub Android intrinsics (replace with CameraCharacteristics)
        K = np.array([[1000, 0, 320], [0, 1000, 240], [0, 0, 1]])  # Example for 640x480

    # DA3 depth
    pred = da3.inference([rgb_image])
    depth_map = pred.depth[0]  # [H,W]

    # YOLO detections
    results = yolo(rgb_image, conf=yolo_conf)  # List of detections

    # Unproject
    h, w = depth_map.shape
    us, vs = np.meshgrid(np.arange(w), np.arange(h))
    uv1 = np.stack([us.flatten(), vs.flatten(), np.ones(h*w)], axis=-1)
    rays = np.linalg.inv(K) @ uv1.T  # (3,N)
    points_cam = rays.T * depth_map.flatten()[:, np.newaxis]  # (N,3)

    # To ECEF
    if gps_lla:
        transformer = Transformer.from_crs("EPSG:4326", "EPSG:4978")
        t_ecef = transformer.transform(gps_lla[1], gps_lla[0], gps_lla[2])  # lon, lat, alt → ECEF m
        points_world = (R @ points_cam.T + np.array(t_ecef)[:, None]).T  # (N,3) m
        points_km = points_world / 1000
    else:
        points_km = points_cam / 1000  # Relative km

    # Voxelize and label
    voxels = []
    flat_us = us.flatten()
    flat_vs = vs.flatten()
    for i, pt in enumerate(points_km):
        path, d = gobbo_from_ecef(*pt, depth=depth)
        label = 'background'
        for result in results:
            if len(result.boxes) > 0:
                box = result.boxes.xyxy[0].cpu().numpy()
                if box[0] <= flat_us[i] <= box[2] and box[1] <= flat_vs[i] <= box[3]:
                    label = result.names[int(result.boxes.cls[0])]
                    break
        lla = gobbo_to_lla(path, d) if gps_lla else None
        voxels.append({'path_int': path, 'depth': d, 'label': label, 'lla': lla})

    return gobbo_fuse(voxels, [])  # Dedup

def crowd_fuse(local_voxels, voxel_dir='local_voxels', overlap_cutoff=0.95):
    """
    Local/on-prem "crowd-source": Load voxels from JSON files in dir, fuse overlapping.
    - voxel_dir: Path to folder with .json voxel files (user-defined "crowd" sources).
    Returns fused list.
    """
    # Save local if desired (user manages)
    local_file = os.path.join(voxel_dir, 'local_voxels.json')
    os.makedirs(voxel_dir, exist_ok=True)
    with open(local_file, 'w') as f:
        json.dump(local_voxels, f)

    # Load all JSON in dir
    all_voxels = []
    for file in glob.glob(os.path.join(voxel_dir, '*.json')):
        with open(file, 'r') as f:
            all_voxels.extend(json.load(f))

    fused = gobbo_fuse(local_voxels, all_voxels, cutoff=overlap_cutoff)
    return fused

def measure_dist(voxel1, voxel2):
    """Mensurate distance (m) between voxels."""
    return gobbo_distance(voxel1['path_int'], voxel1['depth'], voxel2['path_int'], voxel2['depth']) * 1000

def measure_volume(voxels):
    """Mensurate volume (m³) of voxel set."""
    change, _ = gobbo_diff(voxels, [])
    return change * 1e9  # km³ to m³