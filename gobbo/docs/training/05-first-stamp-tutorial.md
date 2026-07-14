# Lesson 5 — Your First STAMP (Hands-On Tutorial)

*Beginner track · ~15 minutes · requires Python 3.9+*

Time to do the whole journey yourself: **position → voxel → STAMP →
sentence**. Every line is explained. Total setup is one command:

```bash
pip install gobbo
```

## Step 1 — Encode a position into a voxel

Open a Python file (or the REPL) and start with:

```python
import gobbo

# A weather sensor on the roof at JFK airport.
lat, lon, alt = 40.6413, -73.7781, 4.0     # degrees, degrees, meters

path_int, depth = gobbo.gobbo_from_lla(lat, lon, alt, depth=30)
print("voxel:", path_int, "@ depth", depth)
```

What happened:

- `gobbo_from_lla` converted latitude/longitude/altitude to Earth-centered
  coordinates using the exact WGS-84 math (Lesson 7 explains why it's exact),
  then found which depth-30 voxel (~93 cm cube) contains the point.
- `path_int` is the voxel's permanent integer identity; `depth` completes it.

If your position came from a real GPS with, say, ±5 m accuracy, be honest
about it and let the Sphere-in-Cube Rule pick the depth instead:

```python
d = gobbo.gobbo_depth_for_precision_lla(lat, lon, alt, 5.0)
path_int, depth = gobbo.gobbo_from_lla(lat, lon, alt, depth=d)
print("honest voxel:", path_int, "@ depth", depth)   # shallower than 30
```

## Step 2 — Mint the STAMP

Now attach a fact to that place and moment. Suppose the sensor read
**22.5 °C** at a known time:

```python
import time

stamp = gobbo.create_stamp(
    lat=lat, lon=lon, alt=alt,
    depth=30,                          # or precision_m=5.0 for sphere-in-cube
    temporal=int(time.time()),         # WHEN the reading happened (Unix s)
    assignment="sensor:jfk-roof-1",    # WHO/WHAT this fact is about
    metric="temperature_c",            # WHAT is measured
    point=22.5,                        # HOW MUCH
    source="my-first-script",          # producer label (that's you)
)
```

`create_stamp` did four things in one call:

1. Encoded the position to a voxel (same as Step 1).
2. Assembled the five STAMP components: **S** (the voxel), **T** (your
   timestamp), **A** (`sensor:jfk-roof-1`), **M** (`temperature_c`),
   **P** (`22.5`).
3. Built the frozen `stampv:2` canonical byte string and hashed it —
   producing the tamper-evident `stamp_id`.
4. Returned everything as one immutable record.

## Step 3 — Look at what you made

```python
print("stamp_id:", stamp.stamp_id)        # 64-hex SHA-256 fingerprint
print("voxel:   ", stamp.path_oct, "@", stamp.depth)
print("sentence:", stamp.sentence)
```

The sentence uses the frozen worldwide template:

```
At <pathOct>@30 at 2026-07-14T10:14:00.000Z, sensor:jfk-roof-1's temperature_c of 22.5.
```

## Step 4 — Prove the fingerprint means something

Run the same `create_stamp` call twice **with the same inputs** (fix
`temporal` and pass the same `created_at`): you get the identical
`stamp_id`. Change *anything* — the value, one digit of latitude, the metric
name — and the id changes completely:

```python
fixed_kwargs = dict(
    lat=lat, lon=lon, alt=alt, depth=30,
    temporal=1752444000, assignment="sensor:jfk-roof-1",
    metric="temperature_c", source="my-first-script",
    created_at=1752444000123,
)

a = gobbo.create_stamp(point=22.5, **fixed_kwargs)
b = gobbo.create_stamp(point=22.5, **fixed_kwargs)
c = gobbo.create_stamp(point=22.6, **fixed_kwargs)   # tiny change

print(a.stamp_id == b.stamp_id)   # True  — same fact, same identity
print(a.stamp_id == c.stamp_id)   # False — different fact, different identity
```

This is the property that lets stamps from strangers merge safely: identical
facts collide (deduplicate), different facts never do.

## Step 5 — A correction, the right way

You discover the sensor was reading 0.3° high. You do **not** edit the old
stamp — you mint a correction:

```python
fix = gobbo.create_stamp(
    lat=lat, lon=lon, alt=alt, depth=30,
    temporal=1752444000,
    assignment="sensor:jfk-roof-1",
    metric="temperature_c",
    point=22.2,
    source="my-first-script",
    fact_kind="correction",
)
print(fix.fact_kind, fix.stamp_id)
```

Both records exist forever; consumers see the full history.

## Recap

You now know the complete producer workflow:

```python
import gobbo
stamp = gobbo.create_stamp(lat=..., lon=..., alt=...,
                           temporal=..., assignment=..., metric=..., point=...)
# → stamp.stamp_id, stamp.path_int, stamp.depth, stamp.sentence
```

The runnable version of this lesson is
[`examples/02_create_stamp.py`](../../examples/02_create_stamp.py).

---

**Next:** [Lesson 6 — Two Angle Systems](06-angles-2td-vs-ghn.md)
