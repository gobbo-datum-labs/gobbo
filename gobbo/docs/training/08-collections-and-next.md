# Lesson 8 — Collections and What's Next

*Practitioner track · ~8 minutes*

You can now encode voxels, mint stamps, and reason about angles. This last
lesson maps out where to go from here.

## Sharing stamps: the collection

A single stamp is useful; the power compounds when stamps from many
producers pool into a **collection** — a shared, append-only body of
space-time facts. Because every stamp carries a content-addressed
`stamp_id` (Lesson 4), collections need no coordinator: identical facts
deduplicate themselves, and any reader can re-hash any stamp to verify it
was not altered.

The economics of the reference collection (Secure Envelope) follow the
datum's ethos: **writing and the SDK are free; reading/querying at scale is
the paid service.** Your local math never requires a network or an account.

## Optional installs (only if you need them)

The core `pip install gobbo` is dependency-free standard-library Python.
Extras add capability:

| Install | Adds |
|---------|------|
| `pip install "gobbo[http]"` | HTTP client for pushing stamps to and querying a collection API |
| `pip install "gobbo[geospatial]"` | UTM/MGRS input conversion, LAS/GeoTIFF ingestion helpers (pyproj, rasterio, …) |
| `pip install "gobbo[gnss]"` | NMEA/GNSS stream parsing + EKF fusion helpers |

A note on honesty in conversions: UTM/MGRS inputs *require* the geospatial
extra — the library refuses to fall back to an approximate spherical Earth,
because an approximate position would silently break voxel identity.

## The pairwise layer: interactions and E-STAMPs

With two or more stamps you can compute deterministic **pairwise features**:
Euclidean distance, time lead/lag, value gradients, and the 2TD angles
(Lesson 6) between their voxels. These roll up into **E-STAMPs** — derived
stamps that record an *interaction* or an *expected value* as a new immutable
fact (`fact_kind = "derived_measurement"` or `"estimate"`), never touching
the raw evidence. The helpers live in `gobbo.stamp_interactions` and
`gobbo.pairwise_stamp`.

## The formal track

When you need normative precision — building a port, auditing identity,
writing a paper — graduate from these lessons to the frozen specifications
via the short bridge document:

- [`../formal/PRIMER.md`](../formal/PRIMER.md) — a faithful condensed
  summary of the formal geometry, the exact-transform spec, and the STAMP
  canonical spec, with pointers to each frozen source.

The primer is included in this package; the full specifications live in the
Gobbo Datum Labs repository and documentation site.

## Naming and attribution

The datum, the 9D voxel model, and STAMP Technology are the work of
**Adam Gobbo / Gobbo Datum Labs**. The SDK is Apache-2.0 licensed; keep the
`NOTICE` attribution intact when redistributing, and see `TRADEMARKS.md` in
the package root for permitted use of the names.

## Where you are now

| You can… | Because of |
|----------|-----------|
| Explain why voxel identity beats raw coordinates | Lesson 0 |
| Name all nine dimensions | Lesson 1 |
| Derive down/level/north anywhere on Earth | Lesson 2 |
| Encode honestly at the right depth | Lesson 3 |
| Mint immutable, fingerprinted facts | Lessons 4–5 |
| Keep global and local angles straight | Lesson 6 |
| Trust that every machine agrees | Lesson 7 |

Welcome to the datum. Go stamp something real.

---

**Formal track:** [`../formal/PRIMER.md`](../formal/PRIMER.md)
