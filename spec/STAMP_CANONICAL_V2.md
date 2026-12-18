# STAMP Canonical Serialization v2 (`stampv:2`) — Normative Specification

**Status:** FROZEN. Any change to this format is `stampv:3`, never an edit of v2.
**Reference implementations:** TypeScript `ts/src/stamp-canonical.ts` (`toCanonicalStringV2`, `computeStampIdFromStampV2`); Python `gobbo/core/stamp_canonical.py` (`to_canonical_string_v2`, `compute_stamp_id_v2`).
**Conformance vectors:** [`conformance/stamp-canonical-v2-vectors.json`](../conformance/stamp-canonical-v2-vectors.json).
**Context:** [`STAMP.md`](STAMP.md) (what each of S, T, A, M, P means).

## 1. Purpose

Every STAMP has a content-addressed identity, `stamp_id`: the SHA-256 of one
frozen byte string built from the fact's fields. Two producers anywhere in the
world that describe the same fact mint the same `stamp_id`, and any reader can
re-hash a STAMP to prove it was not altered. This document freezes that byte
string.

The serialization is **injective** (no two different field tuples can produce
the same bytes, even with hostile values), fixes **one number format** for
every language, **normalizes Unicode**, rejects non-finite numbers and control
characters, and fixes the **temporal** format. The first line, `stampv:2`,
names the version inside the hashed bytes, so a future `stampv:3` can never
collide with a v2 id.

## 2. Canonical input (the hashed tuple)

Fourteen fields, in this exact order. "String" fields are Unicode strings; "int" fields are integers; "num?" are IEEE-754 doubles or absent.

| # | Key         | Type    | Notes |
|---|-------------|---------|-------|
| 1 | `datumId`   | string  | Constant `gobbo:v1` (the voxel datum id — independent of the serialization version). |
| 2 | `pathOct`   | string? | Octal voxel path; absent → empty value. |
| 3 | `pathInt`   | string  | Decimal voxel path (arbitrary precision → always a string). |
| 4 | `depth`     | int     | Octree depth, ≥ 0. |
| 5 | `temporal`  | int     | **Milliseconds since the Unix epoch, UTC** (§6). |
| 6 | `assignment`| string  | Who/what the fact is about. |
| 7 | `metric`    | string  | What is measured. |
| 8 | `point`     | string  | The "how much", already stringified (numeric points MUST use the §5 number rule). |
| 9 | `pointValue`| string? | Lossless raw point; absent → empty value. |
| 10| `lat`       | num?    | Absent → empty value. |
| 11| `lon`       | num?    | Absent → empty value. |
| 12| `alt`       | num?    | Absent → empty value. |
| 13| `source`    | string  | Producer label. |
| 14| `createdAt` | int     | Record-generation time, ms since Unix epoch, UTC. |

Numbers never format to the empty string, so an empty value unambiguously means "absent" for `lat`/`lon`/`alt`; likewise `pathOct`/`pointValue` empty means null/empty (they are hashed identically — v1 already had this property and it is preserved).

## 3. Serialization grammar (length-prefixed; injective)

```
canonical  = version-line 14*( LF field-line )   ; exactly 14 field lines, no trailing LF
version-line = "stampv:2"
field-line = key ":" byte-len ":" value
byte-len   = 1*DIGIT            ; decimal, no leading zeros ("0" for empty value)
value      = byte-len bytes of UTF-8 (after §4/§5/§6 processing)
LF         = %x0A
```

Field lines appear in the §2 order with the literal keys shown there. The hashed bytes are the UTF-8 encoding of `canonical`.

`byte-len` is the **UTF-8 byte count** of the processed value — *not* the UTF-16 code-unit count, *not* the code-point count. (`"é"` → `assignment:2:é`; the ZWJ emoji sequence 👨‍✈️ counts 11 bytes.)

### Collision-freedom argument

The mapping from field tuple → byte string is injective, even for hostile values, because a decoder reading the byte string from the front is fully deterministic with no lookahead ambiguity:

1. Consume the literal `stampv:2` and LF (fixed).
2. For field *i* (fixed order, fixed count): consume the literal key and `:` (fixed per position); consume decimal digits up to the next `:` — this is `byte-len`, whose canonical form (no leading zeros) is unique; consume `:`; consume **exactly `byte-len` bytes** as the value — no byte inside the value (including LF, `:` or text that *looks like* `key:len:`) can terminate the field early; consume LF (or end-of-input after field 14).

Since every step either consumes a fixed literal or a length determined by previously-read bytes, each byte string parses to at most one field tuple; therefore two distinct tuples can never serialize to the same bytes. The version line additionally separates the v2 domain from v1 (no v1 canonical string starts with `stampv:2\n`, since v1 always starts with `datumId:gobbo:v1`), so a v1 id and a v2 id can never silently collide.

Validation (§4) is defense-in-depth on top of this: conformant writers never even emit control characters, but the grammar does not rely on that.

## 4. String field integrity (validation + Unicode normalization)

For every string field (`pathOct`, `pathInt`, `assignment`, `metric`, `point`, `pointValue`, `source`):

1. **NFC-normalize** the value (Unicode Normalization Form C), *then*
2. **Reject** (throw / return an error; never silently strip) if the normalized value contains any code point in **U+0000–U+001F** or **U+007F**.

The NFC-normalized value is what is measured (byte-len) and hashed, so a producer sending NFD (`e` + U+0301) and one sending NFC (U+00E9) mint the same `stamp_id` for the same fact.

Platform normalization APIs:

| Platform | NFC |
|---|---|
| TypeScript/JS | `s.normalize("NFC")` |
| Swift | `s.precomposedStringWithCanonicalMapping` |
| Kotlin/JVM | `java.text.Normalizer.normalize(s, Normalizer.Form.NFC)` |
| Python | `unicodedata.normalize("NFC", s)` |

## 5. Number rule (ONE frozen formatter)

Every numeric field (`lat`, `lon`, `alt`, and any numeric value a writer stringifies into `point`) is formatted with **ECMAScript 2015 `Number::toString(10)`** — the shortest decimal string that round-trips to the same IEEE-754 double, rendered with ECMAScript's fixed/exponential switchover.

- **Reject** `NaN`, `+Infinity`, `-Infinity`.
- **Normalize `-0` to `0`** before formatting (output `"0"`).
- Integer-valued doubles have **no** trailing `.0`: `100.0` → `"100"`.
- Exponential notation only for magnitudes `≥ 1e21` or `< 1e-6`; lowercase `e`, explicit sign, no zero-padded exponent: `1e21` → `"1e+21"`, `1.5e-7` → `"1.5e-7"`, `1e-6` → `"0.000001"`, `1e20` → `"100000000000000000000"`.

Integer fields (`depth`, `temporal`, `createdAt`) are plain decimal integers (same rule; they are exact integers so no fraction/exponent ever appears; must be within the IEEE-754 safe-integer range).

Porter notes:

- **TypeScript/JS:** `String(x)` IS the rule (after the -0/non-finite checks).
- **Swift:** `Double.description` is shortest-round-trip but formats differently (`1.0` → `"1.0"`, different exponent thresholds). Take its shortest digits and re-render them per the ECMAScript algorithm.
- **Kotlin/JVM:** `Double.toString` differs in BOTH digits policy (pre-JDK-19 it is "enough digits to uniquely distinguish", not shortest-correctly-rounded) AND rendering (`100.0`, `1.0E21`). Port must (a) derive the shortest round-trip digit string (e.g. round the exact `BigDecimal(d)` to k significant digits, HALF_EVEN, for the smallest k that round-trips) and (b) re-render per ECMAScript. 
- **Python:** `repr(float)` is shortest-round-trip and gives the correct **digits**, but the **rendering** differs and must be fixed up: integer-valued floats (`repr(100.0)` = `"100.0"` → must emit `"100"`); exponent thresholds (Python switches to exponent at `1e16` and below `1e-4`; ECMAScript at `1e21` and below `1e-6` — e.g. `repr(1e16)` = `"1e+16"` but v2 requires `"10000000000000000"`, `repr(0.00001)` = `"1e-05"` but v2 requires `"0.00001"`); exponent zero-padding (`1e-05` → `"1e-7"` style: strip the leading zero, keep the sign). Parse repr's digits + exponent and re-render per the ECMAScript algorithm (see `js_number_string` in `gobbo/core/stamp_canonical.py`).

Conformance vectors for this rule (`jsNumberString` array in the conformance file) include: `100.0`→`"100"`, `0.5`→`"0.5"`, `1e21`→`"1e+21"`, `1.5e-7`→`"1.5e-7"`, `-0.0`→`"0"`, `5e-324`→`"5e-324"`, `1.7976931348623157e308`→`"1.7976931348623157e+308"`, `0.30000000000000004`→ itself.

## 6. Temporal rule (frozen)

The hashed `temporal` field is the **INTEGER count of milliseconds since the Unix epoch (1970-01-01T00:00:00Z)**, serialized as a plain decimal string — no separators, no decimal point, no ISO text.

- **Leap seconds:** POSIX/Unix time as provided by the platform clock (leap seconds are absorbed by the clock; this spec does not define its own smear).
- **Truncation:** producers holding finer resolution (femtosecond canonical strings, µs/ns clocks) **floor** to the millisecond. Seconds-resolution producers multiply by 1000. The helpers `temporalStringToEpochMs` (TypeScript) and `temporal_ms_from_temporal` (Python) implement the digit-count detection + floor and are the normative conversion for lossless `temporal` strings: an integer string of 22+ digits is femtoseconds, 17–21 nanoseconds, 15–16 microseconds, 12–14 milliseconds, otherwise seconds.
- The **stored row's** `temporal` column remains the lossless producer string (femtoseconds, ISO, etc.) — it is *outside* the hash. Two rows describing the same fact at the same millisecond hash identically regardless of how their lossless temporal strings are formatted. Millisecond identity **is** the frozen temporal identity of a v2 stamp.
- `createdAt` follows the same rule (integer ms, floor).

## 7. Hash

`stamp_id = SHA-256(UTF-8 bytes of the canonical string)`, rendered as the **full 64-character lowercase hexadecimal** digest. (Unchanged from v1.)

## 8. Worked conformance example

Input tuple (conformance case `gobbosa-motion-basic`):

```json
{
  "pathOct": "5222222126004010350053",
  "pathInt": "48752105195397304363",
  "depth": 22,
  "temporalMs": 1752444000000,
  "assignment": "callsign:GDL1",
  "metric": "motion.delta_g_peak",
  "point": "0.42",
  "pointValue": "",
  "lat": 38.5,
  "lon": -77.25,
  "alt": 100.5,
  "source": "gobbosa.motion",
  "createdAtMs": 1752444000123
}
```

Exact canonical string (LF line separators, no trailing LF):

```
stampv:2
datumId:8:gobbo:v1
pathOct:22:5222222126004010350053
pathInt:20:48752105195397304363
depth:2:22
temporal:13:1752444000000
assignment:13:callsign:GDL1
metric:19:motion.delta_g_peak
point:4:0.42
pointValue:0:
lat:4:38.5
lon:6:-77.25
alt:5:100.5
source:14:gobbosa.motion
createdAt:13:1752444000123
```

SHA-256 (the `stamp_id`):

```
c246154f38cfd7b0942f66902cee13bb866473913449ca1417296e4cb6bca2f9
```

Any independent implementation MUST reproduce these bytes and this digest, plus every other vector in `conformance/stamp-canonical-v2-vectors.json` (including: the emoji byte-length case, the NFC/NFD pair that must hash identically, the integer-valued-float case, and the `rejected` inputs that must error).

## 9. Versioning

`stampv:2` is the first line *inside* the hashed bytes, so ids of different
versions live in disjoint hash domains and can never collide silently. Future
format evolutions bump the line (`stampv:3`, …) and get a new spec document;
they never change this one.

## 10. What is not hashed

The hash covers exactly the fourteen fields above. A STAMP record may carry
more (the lossless producer `temporal` string, `factKind`, the value's unit
and ± error, the position error, source references, the rendered sentence);
those travel with the record but do not change its `stamp_id`. See
[`STAMP.md`](STAMP.md).
