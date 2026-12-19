# Gobbo STAMP Standard: changes

## 2.0 (19 December 2026)

- [STAMP_LINE_3.md](STAMP_LINE_3.md): the exactitude line, a new version
  line beside the existing ones. Depth by strict containment at factor 1.0
  (identity epoch 3); position error "not stated" as a value of its own,
  with no default; refusals in place of silent changes; the record ID
  `stampv:3`; the fact ID `factv:1`; the written address `gv1` with two
  check digits; the vector of such a record (`stampvec:1`, unchanged).
- `gobbo:v1`, identity epoch 2, `stampv:2` and `stampvec:1` are unchanged
  and frozen. Every existing STAMP keeps its address, its ID, its sentence
  and its vector.

## 1.2 (18 December 2026)

- [STAMP_VECTOR.md](STAMP_VECTOR.md): the STAMP vector, version line
  `stampvec:1`. One fixed vector of 512 numbers per STAMP, worked out from
  the record alone, identical for identical STAMP data in every language.
  STAMP §1 gains the optional record member `vector`. No identity, address
  or sentence changes.

## 1.1 (18 December 2026)

- STAMP §1.1: the JSON form of a STAMP record. No identity, address or
  sentence changes.

## 1.0 (18 December 2026)

First published version.

- Datum `gobbo:v1`, exact transform (identity epoch v2), Gobbo Voxel centre
  as the reference point of every voxel.
- `stampv:2` canonical string and SHA-256 `stamp_id`.
- The STAMP sentence with unit, ± error and source; the E-STAMP as its future
  tense; E-STAMP scoring.
- Conformance pack with two levels (STAMP, Datum).
