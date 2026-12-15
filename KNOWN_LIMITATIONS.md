# Known limitations — gobbo-datum-sdk (Python)

- **STAMP hash:** The SDK does not yet ship a full client-side C.7 `stamp_id` builder; HTTP push relies on server canonicalization and dual-hash bridge rules when applicable.
- **Grid indices:** Segment traversal uses float `n = 2**depth` like the TypeScript client; for depths above float-integer precision on indices, prefer the same `max_voxels` discipline as TS.
- **Optional stack:** Geospatial extras (`[geospatial]`) are required for some parsers in `gobbo.py`; core traversal and HTTP client are lighter.
