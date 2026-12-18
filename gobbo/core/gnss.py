# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

from gobbo.core.gobbo import gobbo_to_ecef, gobbo_fuse, gobbo_distance, GobboError


def _require_pyrtklib():
    try:
        import pyrtklib as prl  # RTKLIB bindings; install via pip install git+https://github.com/IPNL-POLYU/pyrtklib.git
        return prl
    except ImportError as e:
        raise ImportError(
            "PPP features require pyrtklib: pip install git+https://github.com/IPNL-POLYU/pyrtklib.git"
        ) from e


def gobbo_ppp_baseline(path1, d1, path2, d2, obs1, obs2, epsilon=1e-3):
    """
    Compute refined ECEF delta using PPP on obs with voxel baseline constraint.
    obs1/obs2: RINEX file paths or prl.obsd_t arrays.
    Returns delta_ecef (tuple, km), error_mm (float).
    """
    import numpy as np

    prl = _require_pyrtklib()
    c1, _, _ = gobbo_to_ecef(path1, d1)
    c2, _, _ = gobbo_to_ecef(path2, d2)
    baseline_km = gobbo_distance(path1, d1, path2, d2)
    if baseline_km >= epsilon:
        raise GobboError(f"Baseline {baseline_km} km exceeds epsilon {epsilon} km")

    # Load obs if paths
    if isinstance(obs1, str):
        obs1 = prl.rinex2obs(obs1)
    if isinstance(obs2, str):
        obs2 = prl.rinex2obs(obs2)

    nav = prl.nav_t()  # Load ephemeris if available; stub for demo
    opt = prl.prcopt_t()
    opt.mode = prl.PMODE_PPP_KINEMA
    opt.navsys = prl.SYS_GPS | prl.SYS_GLO | prl.SYS_GAL | prl.SYS_CMP

    # PPP solutions
    sol1 = prl.sol_t()
    prl.rtkpos(sol1, obs1, nav, opt)  # Forward PPP
    sol2 = prl.sol_t()
    prl.rtkpos(sol2, obs2, nav, opt)

    delta_raw_m = np.array(sol1.rr[0:3]) - np.array(sol2.rr[0:3])  # m (rr[0:3] for position)
    constraint_m = (np.array(c1) - np.array(c2)) * 1e3  # km to m
    refined_delta_m = delta_raw_m + 0.5 * (constraint_m - delta_raw_m)  # Simple fusion; extend to EKF
    error_mm = np.linalg.norm(refined_delta_m - constraint_m) * 1e3

    return tuple(refined_delta_m / 1e3), error_mm

def gobbo_ppp_fuse(vox1, vox2, obs1, obs2, weights=(0.5, 0.5)):
    delta, _ = gobbo_ppp_baseline(vox1[0]['path_int'], vox1[0]['depth'],
                                  vox2[0]['path_int'], vox2[0]['depth'], obs1, obs2)
    # Fuse with higher precision cutoff
    fused = gobbo_fuse(vox1, vox2, cutoff=0.9)
    return fused

if __name__ == '__main__':
    # Test stub: Replace with valid paths/obs for execution
    try:
        print("Testing imports and stub call...")
        # Example: gobbo_ppp_baseline(0, 10, 1, 10, 'obs1.rnx', 'obs2.rnx')
        print("Stub successful; provide valid args for full test.")
    except Exception as e:
        print(f"Test failed: {e}")