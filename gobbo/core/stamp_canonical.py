"""STAMP canonical serialization **v2** and content-addressed ``stamp_id``.

Normative spec: ``docs/spec/STAMP_CANONICAL_V2.md`` in the main product
repository. Reference implementation: ``toCanonicalStringV2`` in
``packages/gobbo-datum-ts-sdk/src/stamp-canonical.ts``. Conformance vectors:
``lib/__tests__/fixtures/stamp-canonical-v2-vectors.json``.

This is the FIRST client-side ``stamp_id`` builder shipped in the Python SDK
(earlier releases relied on server canonicalization); it implements only v2 —
the v1 newline-joined format was vulnerable to field-boundary injection and
is retained nowhere in Python.

Pure stdlib: ``hashlib``, ``unicodedata``.

The frozen rules (spec sections in parentheses):

* Length-prefixed field grammar ``key:<utf8ByteLen>:<value>``, 14 fields in
  fixed order behind a ``stampv:2`` version line, joined by LF (§3).
* Every string field is NFC-normalized, then REJECTED if it contains any
  Unicode control character U+0000–U+001F or U+007F (§4).
* Every numeric field uses ECMAScript ``Number::toString`` — shortest
  round-trip decimal with JS fixed/exponential switchover (§5). Python's
  ``repr(float)`` supplies the correct shortest DIGITS but the RENDERING
  differs and is fixed up here: integer-valued floats (``repr(100.0)`` ==
  ``"100.0"`` -> must emit ``"100"``), exponent thresholds (Python switches
  at 1e16 / 1e-5; ECMAScript at 1e21 / 1e-7 — e.g. ``repr(1e16)`` ==
  ``"1e+16"`` but v2 requires ``"10000000000000000"``), and exponent
  zero-padding (``1e-05`` -> ``"1e-5"`` style).
* The hashed temporal is the INTEGER count of milliseconds since the Unix
  epoch (UTC, POSIX time); finer producer resolutions floor to the ms (§6).
* ``stamp_id`` = SHA-256 over the UTF-8 canonical bytes, 64-hex lowercase (§7).
"""

from __future__ import annotations

import hashlib
import math
import unicodedata
from dataclasses import dataclass
from typing import Optional

from .constants import DATUM_ID

#: First line of every v2 canonical string; namespaces v2 ids away from v1.
CANONICAL_V2_VERSION_LINE = "stampv:2"

#: IEEE-754 double safe-integer bound (matches TS ``Number.isSafeInteger``).
_MAX_SAFE_INTEGER = 9007199254740991


class StampCanonicalV2Error(ValueError):
    """Raised when a stamp field violates the frozen v2 validation rules."""


def normalize_string_field_v2(field: str, value: str) -> str:
    """NFC-normalize ``value`` then reject control chars U+0000–U+001F, U+007F."""
    nfc = unicodedata.normalize("NFC", value)
    for ch in nfc:
        cp = ord(ch)
        if cp <= 0x1F or cp == 0x7F:
            raise StampCanonicalV2Error(
                f'stampv:2 field "{field}" contains forbidden control character U+{cp:04X}'
            )
    return nfc


def js_number_string(x: float) -> str:
    """Format ``x`` exactly as ECMAScript ``Number::toString(10)``.

    Rejects NaN/±Infinity; normalizes ``-0.0`` to ``"0"``. See the module
    docstring for the ``repr(float)`` differences this corrects.
    """
    x = float(x)
    if math.isnan(x) or math.isinf(x):
        raise StampCanonicalV2Error(f"stampv:2 rejects non-finite numeric field value: {x!r}")
    if x == 0:
        return "0"  # covers +0.0 and -0.0
    negative = x < 0
    text = repr(abs(x))

    # Parse repr into shortest digits + decimal exponent.
    mantissa, _, exp_text = text.partition("e")
    exp10 = int(exp_text) if exp_text else 0
    int_part, _, frac_part = mantissa.partition(".")
    digits = (int_part + frac_part).lstrip("0")
    # n = count of digits to the left of the decimal point (ECMA's n).
    n = len(int_part) + exp10 - (len(int_part + frac_part) - len(digits))
    digits = digits.rstrip("0") or "0"
    k = len(digits)

    if k <= n <= 21:
        out = digits + "0" * (n - k)
    elif 0 < n <= 21:
        out = digits[:n] + "." + digits[n:]
    elif -6 < n <= 0:
        out = "0." + "0" * (-n) + digits
    else:
        e = n - 1
        rest = "." + digits[1:] if k > 1 else ""
        out = digits[0] + rest + "e" + ("+" if e >= 0 else "-") + str(abs(e))
    return "-" + out if negative else out


def temporal_ms_from_temporal(temporal: str) -> Optional[int]:
    """Floor a lossless ``temporal`` string to INTEGER Unix milliseconds.

    Scale (femto/nano/micro/milli/seconds since epoch) is detected by integer
    digit count, mirroring the TS ``temporalStringToEpochMs``. Returns ``None``
    for anything that is not a non-negative integer string.
    """
    int_part = str(temporal).strip().split(".")[0]
    if not int_part.isdigit():
        return None
    big = int(int_part)
    length = len(int_part)
    if length >= 22:
        return big // 1_000_000_000_000  # femtoseconds -> ms (floor)
    if length >= 17:
        return big // 1_000_000  # nanoseconds -> ms (floor)
    if length >= 15:
        return big // 1_000  # microseconds -> ms (floor)
    if length >= 12:
        return big  # milliseconds
    return big * 1000  # seconds -> ms


def _integer_field(field: str, value: int) -> str:
    if isinstance(value, bool) or not isinstance(value, int):
        raise StampCanonicalV2Error(f'stampv:2 field "{field}" must be an integer, got: {value!r}')
    if abs(value) > _MAX_SAFE_INTEGER:
        raise StampCanonicalV2Error(
            f'stampv:2 field "{field}" exceeds the IEEE-754 safe-integer range: {value!r}'
        )
    return str(value)


def _number_field(field: str, value: Optional[float]) -> str:
    if value is None:
        return ""
    try:
        return js_number_string(float(value))
    except StampCanonicalV2Error:
        raise
    except (TypeError, ValueError) as exc:
        raise StampCanonicalV2Error(f'stampv:2 field "{field}" is not a number: {value!r}') from exc


def _field_line(key: str, value: str) -> str:
    """``key:<utf8ByteLen>:<value>`` — the v2 length-prefix grammar (injective)."""
    return f"{key}:{len(value.encode('utf-8'))}:{value}"


@dataclass(frozen=True)
class CanonicalStampInputV2:
    """The 14-field tuple hashed into a v2 ``stamp_id`` (spec §2)."""

    path_int: str
    depth: int
    #: INTEGER milliseconds since the Unix epoch, UTC (spec §6).
    temporal_ms: int
    assignment: str
    metric: str
    point: str
    source: str
    #: INTEGER milliseconds since the Unix epoch, UTC.
    created_at_ms: int
    path_oct: Optional[str] = None
    point_value: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    alt: Optional[float] = None


def to_canonical_string_v2(s: CanonicalStampInputV2) -> str:
    """Build the frozen v2 canonical string (validated + normalized).

    Byte-identical to ``toCanonicalStringV2`` in the reference TS SDK. Grammar,
    field order, and a worked example: ``docs/spec/STAMP_CANONICAL_V2.md``.
    """
    if s.depth < 0:
        raise StampCanonicalV2Error(f'stampv:2 field "depth" must be >= 0, got: {s.depth}')
    lines = [
        CANONICAL_V2_VERSION_LINE,
        _field_line("datumId", DATUM_ID),
        _field_line("pathOct", normalize_string_field_v2("pathOct", s.path_oct or "")),
        _field_line("pathInt", normalize_string_field_v2("pathInt", s.path_int)),
        _field_line("depth", _integer_field("depth", s.depth)),
        _field_line("temporal", _integer_field("temporal_ms", s.temporal_ms)),
        _field_line("assignment", normalize_string_field_v2("assignment", s.assignment)),
        _field_line("metric", normalize_string_field_v2("metric", s.metric)),
        _field_line("point", normalize_string_field_v2("point", s.point)),
        _field_line("pointValue", normalize_string_field_v2("pointValue", s.point_value or "")),
        _field_line("lat", _number_field("lat", s.lat)),
        _field_line("lon", _number_field("lon", s.lon)),
        _field_line("alt", _number_field("alt", s.alt)),
        _field_line("source", normalize_string_field_v2("source", s.source)),
        _field_line("createdAt", _integer_field("created_at_ms", s.created_at_ms)),
    ]
    return "\n".join(lines)


def compute_stamp_id(canonical: str) -> str:
    """SHA-256 over the UTF-8 canonical bytes, 64-hex lowercase (spec §7)."""
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def compute_stamp_id_v2(s: CanonicalStampInputV2) -> str:
    """v2 ``stamp_id`` for a canonical input tuple."""
    return compute_stamp_id(to_canonical_string_v2(s))
