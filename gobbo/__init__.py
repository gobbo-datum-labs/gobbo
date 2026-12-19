# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""
gobbo — the Gobbo 9D Voxel Datum with STAMP Technology.

Install: ``pip install gobbo``.  Learn: ``gobbo/docs/training/README.md``
(lessons 0–8 ship inside this package) and ``gobbo/docs/formal/PRIMER.md``.

Copyright 2026 Gobbo Datum Labs. Inventor / original technical authorship: Adam Gobbo.
Licensed under Apache-2.0; see LICENSE, NOTICE, and ATTRIBUTION.md in the package root.
"""

__version__ = "4.1.0"

from gobbo.core.gobbo import (
    GobboError,
    gobbo_center_ecef_pm,
    gobbo_depth_for_precision,
    gobbo_depth_for_precision_lla,
    gobbo_from_ecef,
    gobbo_from_ecef_pm,
    gobbo_from_lla,
    gobbo_ghn_basis,
    gobbo_ghn_basis_from_ecef,
    gobbo_horizon_plane,
    gobbo_center_ecef_m,
    gobbo_min_max_pm,
    gobbo_ned_basis,
    gobbo_radial_vector,
    gobbo_radial_vector_from_ecef,
    gobbo_to_ecef,
    gobbo_to_ecef_meters,
    gobbo_to_lla,
    gobbo_voxel_to_ned,
    gobbo_voxels_to_ned,
    path_int_to_path_oct,
    path_oct_to_path_int,
)
from gobbo.core.create_stamp import GobboStampRecord, create_stamp
from gobbo.core.estamp import EStampError, EStampScore, create_estamp, score_estamp
from gobbo.core.stamp_canonical import (
    CanonicalStampInputV2,
    StampCanonicalV2Error,
    compute_stamp_id_v2,
    js_number_string,
    to_canonical_string_v2,
)
from gobbo.core.pairwise_stamp import (
    EPSILON_M,
    MILS_PER_DEGREE_AZIMUTH,
    MILS_PER_DEGREE_TILT,
    direction_unit_ecef_or_none,
    ecef_delta_from_gobbo_az_tilt_distance,
    ecef_offset_to_traverse_tilt_distance,
    euclidean_distance_m,
    gobbo_azimuth_deg,
    gobbo_azimuth_mils,
    gobbo_azimuth_tilt_distance_m,
    gobbo_tilt_deg,
    gobbo_tilt_mils,
    linear_point_expected_along_segment,
    new_pairwise_lines_on_stamp_append,
    pairwise_line_count,
    parent_mean_from_eight_children,
    parent_partial_mean_from_known_children,
)
from gobbo.core.stamp_interactions import (
    build_interaction_row,
    compute_delta_t_seconds,
    compute_delta_v,
    compute_interaction_metrics,
)
from gobbo.core.gobbo import gobbo_to_mgrs, gobbo_to_utm
from gobbo.core.stamp_models import (
    ALLOWED_FACT_KINDS,
    DEFAULT_FACT_KIND,
    FACT_KIND_CORRECTION,
    FACT_KIND_DERIVED_MEASUREMENT,
    FACT_KIND_ESTIMATE,
    FACT_KIND_LABEL,
    FACT_KIND_RAW_MEASUREMENT,
    StampFact,
    StampInteractionRow,
    StampSpatial,
)
from gobbo.core.stamp_vector import (
    STAMP_VECTOR_LENGTH,
    STAMP_VECTOR_VERSION,
    StampVectorError,
    build_stamp_vector,
    compare_stamp_vectors,
    stamp_vector,
)
from gobbo.core.stamp_sentence import (
    ESTAMP_SENTENCE_TEMPLATE,
    STAMP_SENTENCE_TEMPLATE,
    STAMP_SENTENCE_TEMPLATE_FULL,
    build_gobbo_sentence,
    build_stamp_sentence,
)
from gobbo.core.levels import LevelError, LevelRow, level_row, level_table
from gobbo.core import directions
from gobbo.core.voxel_traverse import (
    TraversalStep,
    VoxelTraverseError,
    ecef_to_gobbo,
    path_int_from_grid_cell,
    traverse_voxels_between_ecef,
)

__all__ = [
    "__version__",
    # Voxel datum core
    "GobboError",
    "gobbo_center_ecef_pm",
    "gobbo_depth_for_precision",
    "gobbo_depth_for_precision_lla",
    "gobbo_from_ecef",
    "gobbo_from_ecef_pm",
    "gobbo_from_lla",
    "gobbo_ghn_basis",
    "gobbo_ghn_basis_from_ecef",
    "gobbo_horizon_plane",
    "gobbo_center_ecef_m",
    "gobbo_min_max_pm",
    "gobbo_ned_basis",
    "gobbo_radial_vector",
    "gobbo_radial_vector_from_ecef",
    "gobbo_to_ecef",
    "gobbo_to_ecef_meters",
    "gobbo_to_lla",
    "gobbo_voxel_to_ned",
    "gobbo_voxels_to_ned",
    "path_int_to_path_oct",
    "path_oct_to_path_int",
    # STAMP minting + canonical identity
    "GobboStampRecord",
    "create_stamp",
    "EStampError",
    "EStampScore",
    "create_estamp",
    "score_estamp",
    "CanonicalStampInputV2",
    "StampCanonicalV2Error",
    "compute_stamp_id_v2",
    "js_number_string",
    "to_canonical_string_v2",
    "STAMP_SENTENCE_TEMPLATE",
    "STAMP_SENTENCE_TEMPLATE_FULL",
    "ESTAMP_SENTENCE_TEMPLATE",
    "build_stamp_sentence",
    "STAMP_VECTOR_LENGTH",
    "STAMP_VECTOR_VERSION",
    "StampVectorError",
    "build_stamp_vector",
    "compare_stamp_vectors",
    "stamp_vector",
    "EPSILON_M",
    "MILS_PER_DEGREE_AZIMUTH",
    "MILS_PER_DEGREE_TILT",
    "direction_unit_ecef_or_none",
    "ecef_delta_from_gobbo_az_tilt_distance",
    "ecef_offset_to_traverse_tilt_distance",
    "euclidean_distance_m",
    "gobbo_azimuth_deg",
    "gobbo_azimuth_mils",
    "gobbo_azimuth_tilt_distance_m",
    "gobbo_tilt_deg",
    "gobbo_tilt_mils",
    "linear_point_expected_along_segment",
    "new_pairwise_lines_on_stamp_append",
    "pairwise_line_count",
    "parent_mean_from_eight_children",
    "parent_partial_mean_from_known_children",
    "gobbo_to_mgrs",
    "gobbo_to_utm",
    "ALLOWED_FACT_KINDS",
    "DEFAULT_FACT_KIND",
    "FACT_KIND_CORRECTION",
    "FACT_KIND_DERIVED_MEASUREMENT",
    "FACT_KIND_ESTIMATE",
    "FACT_KIND_LABEL",
    "FACT_KIND_RAW_MEASUREMENT",
    "StampFact",
    "StampInteractionRow",
    "StampSpatial",
    "build_gobbo_sentence",
    "build_interaction_row",
    "compute_delta_t_seconds",
    "compute_delta_v",
    "compute_interaction_metrics",
    "TraversalStep",
    "VoxelTraverseError",
    "ecef_to_gobbo",
    "path_int_from_grid_cell",
    "traverse_voxels_between_ecef",
    # Level table (spec/LEVELS.md)
    "LevelError",
    "LevelRow",
    "level_row",
    "level_table",
    # Directions by whole numbers (spec/DIRECTIONS.md)
    "directions",
]
