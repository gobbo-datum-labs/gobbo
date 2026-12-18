# Lesson 4 — STAMP Technology

*Beginner track · ~12 minutes*

Voxels give places identities. **STAMP** gives *facts about those places*
identities. STAMP is how observations — a temperature, an airspeed, a soil
moisture reading — become permanent, shareable, AI-readable records.

## S · T · A · M · P

A STAMP is a five-part tuple. Every part answers one question:

| Letter | Component | Question | Example |
|--------|-----------|----------|---------|
| **S** | Spatial | Where? | voxel `(pathInt, depth)` — e.g. depth 20, ~954 m cell |
| **T** | Temporal | When? | Unix timestamp — `1801441920` |
| **A** | Assignment | Who/what is this about? | `"Drone_ID_456"`, `"sensor:field-7"` |
| **M** | Metric | What is measured? | `"Celsius"`, `"KIAS"`, `"soil.moisture"` |
| **P** | Point | How much? | `22.5`, `150.0` |

One STAMP = one immutable fact. Read aloud, every STAMP is a plain sentence,
and that sentence template is **frozen** so every producer in the world
renders the identical text for the identical fact:

```
At {voxel}@{depth} at {timeIso}, {assignment}'s {metric} of {value}[ ±{error}][, per {source}].
```

> At 5271003@20 at 2026-01-01T12:00:00.000Z, nexrad:KTLX's reflectivity_dbz of 45 dBZ ±1, per noaa.nexrad.

The value carries its **unit** and its **± error**, and the sentence names its
**source**, so every STAMP is a sentence you can check. (Both are optional:
leave them out and the sentence simply ends after the value.)

A forecast is the same sentence in the **future tense**. That is an
**E-STAMP**:

> At 52@22 at 2026-12-18T03:00:00.000Z, callsign:GDL1's ground_speed will be 450 kt ±5, per gdl.forecast, issued 2026-12-18T02:00:00.000Z.

When the real STAMP arrives, the two are compared and the forecast is scored:

```python
forecast = gobbo.create_estamp(lat=13.4834, lon=144.7967, alt=10668, depth=22,
    valid_at=1797562800000, issued_at=1797559200000,
    assignment="callsign:GDL1", metric="ground_speed",
    point=450, point_error=5, point_unit="kt", source="gdl.forecast")
observed = gobbo.create_stamp(lat=13.4834, lon=144.7967, alt=10668, depth=22,
    temporal=1797562800000, assignment="callsign:GDL1", metric="ground_speed",
    point=452, point_error=3, point_unit="kt", source="adsb.lol")
print(gobbo.score_estamp(forecast, observed).sentence)
# gdl.forecast's forecast of callsign:GDL1's ground_speed was 450 kt; adsb.lol
# observed 452 kt, an error of 2 kt, within its ±, 3600 s ahead.
```

That readability is deliberate: language models and search systems can
consume STAMPs directly, with zero custom schema work.

## Immutability: corrections, never edits

A STAMP is **frozen at mint**. Nobody — including its creator — ever updates
it. If a value was wrong, you mint a **new** STAMP with
`fact_kind = "correction"`. The record of what was believed, when, stays
intact. Analysis layers may also mint `derived_measurement` or `estimate`
stamps computed *from* raw ones — again, always additions, never overwrites.

| fact_kind | Meaning |
|-----------|---------|
| `raw_measurement` | Directly sensed (default) |
| `derived_measurement` | Computed from other stamps |
| `estimate` | Model output, not a measurement |
| `label` | A tag/annotation |
| `correction` | Supersedes an earlier stamp |

## The fingerprint: `stamp_id`

Every STAMP has a content-addressed identity: its fields are serialized into
one canonical byte string (format version **`stampv:2`**) and hashed with
SHA-256. The 64-character result is the `stamp_id`.

Why this matters:

- **Tamper-evidence.** Change any field and the hash changes — a stamp cannot
  be quietly altered.
- **Global deduplication without coordination.** If two systems mint the
  literally identical fact, they get the identical `stamp_id`. The collision
  *is* the dedupe. No ledger, no consensus protocol.
- **Cross-platform trust.** The serialization is frozen down to the byte:
  field order, length-prefixed values (so no sneaky newline can forge a
  boundary), Unicode NFC normalization, one exact number-formatting rule,
  and time floored to integer milliseconds. Python, TypeScript, Kotlin
  (Android), and Swift (iOS) all produce the same bytes and the same hash
  for the same fact — verified by shared test vectors.

You don't need to memorize the grammar; the library does it:

```python
import gobbo

stamp_id = gobbo.compute_stamp_id_v2(gobbo.CanonicalStampInputV2(
    path_int="48752105195397304363",
    depth=22,
    temporal_ms=1752444000000,          # integer Unix milliseconds
    assignment="callsign:GDL1",
    metric="motion.delta_g_peak",
    point="0.42",
    source="gobbosa.motion",
    created_at_ms=1752444000123,
    path_oct="5222222126004010350053",
    lat=38.5, lon=-77.25, alt=100.5,
))
print(stamp_id)   # 64-hex SHA-256 — identical on every platform
```

## Who mints a STAMP? (the origination doctrine)

One rule: **the originator of the observation creates the STAMP.**

- A phone's IMU senses a G-force spike → the *device* mints that stamp.
- A server fetches radar data from NOAA → the *server* mints those stamps.
- You received someone else's stamp and re-uploaded it as your own → that is
  **echo**, and echo is forbidden. Consumers read; they never re-mint.

This keeps every stamp traceable to a real observer and keeps collections
free of duplicated noise.

## Beyond single stamps

Two things you'll meet later (Lesson 8 and the formal docs):

- **E-STAMPs** — derived, refined STAMP-class outputs (e.g. interactions
  between pairs of stamps, expected-value points along a path).
- **Collections** — portable, verifiable bundles of stamps whose manifest
  hashes let anyone check integrity offline.

## Key takeaways

1. A STAMP is a 5-part immutable fact: **S**patial, **T**emporal,
   **A**ssignment, **M**etric, **P**oint.
2. Its sentence rendering is frozen and human/AI-readable.
3. Its `stamp_id` is a SHA-256 fingerprint of frozen canonical bytes —
   identical across all platforms, enabling trust and dedupe with no ledger.
4. Corrections are new stamps. Nothing is ever edited.
5. Only the original observer mints; everyone else reads.

---

**Next:** [Lesson 5 — Your First STAMP](05-first-stamp-tutorial.md)
