# Pairwise lines, E-STAMPs, and enrichments (SDK companion)

This file summarizes concepts that ship with the **Gobbo Datum SDK** in code (`gobbo.core.pairwise_stamp`) and matches the full monorepo spec:

`docs/GOBBO_DATUM_PAIRWISE_LINES_AND_ESTAMPS.md`

If you have the Secure Envelope / Code Spring repository, open that document for diagrams, cross-links, and Appendix A in full.

---

## 1. Pairwise interaction lines

- **STAMPs** in a dataset form a set **S = {S₁…Sₙ}**.
- Each **unordered pair** **{Sᵢ, Sⱼ}**, **i < j**, is one **interaction line**.
- **Line count:** **C(n,2) = n(n−1)/2**.
- When one new real STAMP is added, **n** new lines appear (one to each existing STAMP).

**Geometry:** The line is carried by the **ECEF displacement** **vᵢⱼ = Pⱼ − Pᵢ** (LBF anchors from each STAMP’s `(pathInt, depth)` per foundation §6). Length **D = ‖vᵢⱼ‖** is Euclidean distance in meters.

---

## 2. Human-readable encoding (foundation §7)

From **(dx, dy, dz)** in meters:

- **Gobbo Azimuth** = `atan2(dy, -dx)` → degrees in **[0, 360)**  
- **Gobbo Tilt** = `atan2(sqrt(dx²+dy²), -dz)` → degrees in **[0, 180]**  
- **D** = `sqrt(dx²+dy²+dz²)`

The SDK provides these and the **inverse** (rebuild **dx,dy,dz** from Az, Tilt, D). For **D < ε**, direction is undefined; handle explicitly in your app.

---

## 3. E-STAMP along a segment

On the **straight** segment from **Pᵢ** to **Pⱼ**, a **linear** model for scalar **`point`** uses:

**point(t) = (1−t)·pointᵢ + t·pointⱼ**, **t ∈ [0,1]**

(`linear_point_expected_along_segment` in Python.)

Splines, exponentials, and learned residuals are **optional** layers on the same straight carrier—see Appendix A in the main doc.

---

## 4. Parent voxel: eight children

- **Full octet:** **parent = (1/8) Σ vₖ** over eight child values (same as arithmetic mean).
- **Partial knowledge:** **parent_partial = (sum of known children) / (number known)**; track coverage **n_known/8**.

---

## 5. Appendix A (classical + ML) — short map

The full appendix lives only in the repo PDF path above. In one glance:

| Area | Idea |
|------|------|
| **A.1** | Box filter / Laplacian detail at split; inpainting policies for missing octants |
| **A.2** | **`point(t)`** as a 1D signal on the edge; Nyquist-style density intuition |
| **A.3** | Graph signal processing; harmonic extension on adjacency graphs |
| **A.4** | Uncertainty; Kalman-style updates on E-STAMP mean/variance |
| **A.5** | Sparse pairs, embeddings, **residual-only** ML with versioned artifacts |

Deterministic Gobbo math remains authoritative; classical and ML pieces attach as **named policies** with auditable **`source_refs`** where your stack requires it.

---

## 6. Python entry points

Constants and functions implemented in `gobbo.core.pairwise_stamp` (also re-exported from `import gobbo`):

```python
from gobbo.core.pairwise_stamp import (
    EPSILON_M,
    pairwise_line_count,
    new_pairwise_lines_on_stamp_append,
    gobbo_azimuth_deg,
    gobbo_tilt_deg,
    euclidean_distance_m,
    ecef_delta_from_gobbo_az_tilt_distance,
    gobbo_azimuth_tilt_distance_m,
    linear_point_expected_along_segment,
    parent_mean_from_eight_children,
    parent_partial_mean_from_known_children,
    direction_unit_ecef_or_none,
)
```

- **`gobbo_azimuth_tilt_distance_m`**: convenience tuple `(gobbo_azimuth_deg, gobbo_tilt_deg, D)`.
- **`direction_unit_ecef_or_none`**: unit vector `(dx,dy,dz)/D`, or `None` if `D < EPSILON_M`.

Server-side RAG, dataset APIs, and full STAMP rows are **not** duplicated here; use HTTP clients against your deployment when you need persisted interactions and embeddings.
