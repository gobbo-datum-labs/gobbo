# Supplemental End User License Agreement — Gobbo SDK Marks, Nomenclature, and STAMP Format

**Version:** 1.2  
**Effective:** 2026-12-18  
**Licensor:** Gobbo Datum Labs, a Wyoming corporation (“**GDL**”)  
**Contact:** support@gobbodatumlabs.com  
**Adopted and authorized by:** Adam Gobbo, for Gobbo Datum Labs  

---

## IMPORTANT — READ BEFORE DOWNLOADING OR USING THE SDKs

**Relationship to Apache License 2.0.** The **Gobbo SDK** — the software, specifications, conformance vectors, and documentation that GDL publishes in the repository [github.com/gobbo-datum-labs/gobbo](https://github.com/gobbo-datum-labs/gobbo), every package GDL builds from that repository under the name `gobbo`, `@gobbodatumlabs/gobbo`, or `com.gobbodatumlabs:gobbo` on any package registry (such as PyPI, npm, crates.io, and Maven Central), the Go module and Swift package served from that repository, and any copy GDL delivers through [www.gobbodatumlabs.com](https://www.gobbodatumlabs.com), in every version and in source or built form (the “**Licensed Materials**”) — is **also** licensed under the **Apache License, Version 2.0** (“**Apache-2.0**”) for purposes of **copyright in the code**. **Nothing in Apache-2.0 grants** rights to use **GDL’s names, brands, or nomenclature** except as stated in Apache-2.0 §6 (trademarks). **This Agreement supplements** Apache-2.0 and imposes **additional, independent obligations** regarding **trademarks, nomenclature, and the STAMP Format** when you **download, install, access, reproduce, distribute, or otherwise use** the Licensed Materials. If you **do not accept** this Agreement, **do not download or use** the Licensed Materials.

**Electronic acceptance.** By **downloading, installing, cloning, or using** any Licensed Materials—**through any channel, including a package registry, the repository, or [www.gobbodatumlabs.com](https://www.gobbodatumlabs.com)**—you (“**Licensee**”) **acknowledge receipt** of this Agreement, **agree to be bound by it**, and, if acting on behalf of an entity, represent that you have authority to bind that entity.

**Notice.** This Agreement is published at the root of the repository as `EULA.md`, travels inside the packages GDL builds for PyPI, npm, crates.io, and Maven Central, and is named at the top of the README of each language’s SDK.

**Consideration.** GDL makes the Licensed Materials available, and permits the use of its names as set out below, in exchange for Licensee’s promises in this Agreement.

---

## 1. Definitions

1.1 **“Covered Gobbo References”** means any **public-facing** or **redistributed** statement (including documentation, marketing, product UI, press, packaging, training, and SDK READMEs **bundled with a derivative work**) that **names or describes the proprietary spatial datum / voxel framework** originated by GDL and Adam Gobbo—the technology commonly identified as the **nine-dimensional Gobbo voxel path / octree positioning system** and its **datum rules**, as described in GDL’s published specifications.

1.2 **“Permitted Gobbo Designations”** means **only** the following **exact strings** (including spacing and capitalization as shown), used **substantially as a proper noun or defined term** when making Covered Gobbo References (the **formal name** of the framework):

- `Gobbo 9D Voxel Datum`
- `Gobbo 9D Voxel`
- `Gobbo 9D`
- `Gobbo Voxel`
- `Gobbo Datum`

**No other word, phrase, abbreviation, portmanteau, translated equivalent, or “fanciful substitute”** may be used **in place of** the Permitted Gobbo Designations when making a Covered Gobbo Reference. Examples of **prohibited substitutes** (non-exhaustive): “Gobbo nine-dimensional grid,” “G-9D datum,” “Gobbo octree format” **as the formal name of the datum**, “GDV datum,” or any new coinage not listed above.

**Descriptive language** (e.g. “octree path,” “voxel,” “ECEF,” “subdivision”) may appear **in explanatory prose** **if and only if** the **formal designation** of the proprietary datum framework, when stated, uses **only** the strings in §1.2.

1.3 **“STAMP”** means the **specific ingestion and interchange format**, **record structure**, and **related protocol surfaces** designated by GDL as **STAMP** in official documentation and in the published specification (the `spec/` directory of the repository)—not a generic “data point,” “observation,” “message,” “row,” or “event” **when referring to that format by name**.

1.4 **“STAMP Format”** means the **canonical, specified** STAMP representation required for interoperability within the **Gobbo** ecosystem for STAMP ingestion and reads.

1.5 **“E-STAMP”** means the **derived / refined STAMP-class outputs** designated by GDL as **E-STAMP** in official documentation (companion mark to STAMP).

---

## 2. Nomenclature covenant (Gobbo datum / voxel framework)

2.1 **Exclusive permitted designations.** For all Covered Gobbo References, Licensee **shall use only** the Permitted Gobbo Designations in §1.2.

2.2 **No degradation or substitution.** Licensee **shall not** **alter, abbreviate, blend, translate, or replace** the Permitted Gobbo Designations with **any** terminology not expressly listed in §1.2 for Covered Gobbo References.

2.3 **Generic descriptors.** Licensee may use ordinary English words such as “software,” “library,” “SDK,” “package,” “client,” or “API” **without** repeating a Permitted Gobbo Designation in every sentence, **provided that** whenever Licensee **names the proprietary spatial datum / voxel framework** (Covered Gobbo References), Licensee **uses only** §1.2 terms.

---

## 3. STAMP and STAMP Format covenant

3.1 **Proper noun.** Licensee **shall refer** to the STAMP interchange format **as “STAMP”** (all capitals in Latin script) or **“STAMP Format”** when specifying the **format name** in technical documentation, schemas, UI labels, and marketing that describe **STAMP compatibility** or **STAMP ingestion**.

3.2 **Not a generic thing.** Licensee **shall not** treat or describe **STAMP** as a **generic** “thing,” “item,” “blob,” or undifferentiated “data point” **where the reference is to the STAMP format or STAMP record type** in the Gobbo system. Ordinary descriptive language about payload contents is permitted **if** the **format designation** remains **STAMP** / **STAMP Format** as applicable.

3.3 **Canonical format.** Licensee **acknowledges** that, within the Gobbo system, **STAMP Format** is the **specified** interchange form for STAMP-class records **as defined by GDL**; Licensee **shall not** publicly represent a **non-GDL format** as **“STAMP,”** **“STAMP-compatible,”** or **equivalent** without **prior written permission** from GDL.

3.4 **E-STAMP.** Where official materials identify **E-STAMP**, Licensee **shall use** that designation **consistent with** GDL documentation when referring to those artifacts **by name**.

---

## 4. No ownership / authorship misrepresentation

4.1 Licensee **shall not** remove or falsify **copyright notices, NOTICE files, ATTRIBUTION.md, or SPDX headers** required by Apache-2.0 and GDL’s published notices.

4.2 Licensee **shall not** state or imply that Licensee **owns** the **Gobbo 9D Voxel Datum**, **STAMP**, **STAMP Format**, or **E-STAMP** **as intellectual property of Licensee**, or that Licensee is the **inventor** in place of **Adam Gobbo** or **GDL**, except to describe Licensee’s **own independent implementations** **clearly separated** from GDL’s official formats and marks.

---

4.3 **Pass-through.** Licensee **shall include** a copy of this Agreement, unmodified, with every copy of the Licensed Materials, and of any work containing them, that Licensee distributes, together with the `LICENSE`, `NOTICE`, and `ATTRIBUTION.md` files.

---

## 5. Term, breach, suspension

5.1 **Term.** This Agreement begins on first use of Licensed Materials and continues until terminated.

5.2 **Material breach.** Failure to comply with §§2–4 is a **material breach** of **this Agreement** (independent of Apache-2.0 compliance).

5.3 **Remedies.** Subject to applicable law and **procedural** requirements, GDL may seek **injunctive and equitable relief**, **actual damages**, **enhanced damages** where permitted by statute, **recovery of attorneys’ fees and costs** to the extent awarded by a court, and **any other relief** available for **breach of contract**, **false designation of origin**, **unfair competition**, or **trademark misuse**, as applicable.

5.4 **No waiver.** Failure to enforce a provision is not a waiver.

---

## 6. Governing law; jurisdiction; venue

6.1 **Governing law.** This Agreement is governed by the **laws of the State of Wyoming**, **without regard to** conflict-of-law rules that would apply another jurisdiction’s law.

6.2 **Jurisdiction and venue.** Subject to applicable federal law, Licensee **consents** to the **personal jurisdiction** of the **state courts of the State of Wyoming** and the **United States District Court for the District of Wyoming** for any action **arising out of or relating to** this Agreement or Licensee’s use of the Licensed Materials **in connection with** the obligations in §§2–4. Licensee **waives** any objection to venue in those courts **except** where **validly prohibited** by applicable statute or public policy.

6.3 **Equitable relief.** To the extent a claim seeks **equitable relief** (including **injunctive relief**) and the **Chancery Court of the State of Wyoming** has **subject-matter jurisdiction**, Licensee **consents** to suit there **for such equitable claims**. **GDL acknowledges** that the Chancery Court **does not** hear all categories of disputes; §6.2 remains **operative** for damages and other claims **outside** the Chancery Court’s jurisdiction.

---

## 7. Miscellaneous

7.1 **Severability.** If a provision is invalid, the remainder remains in effect to the maximum extent permitted.

7.2 **Assignment.** GDL may assign; Licensee may not assign without GDL’s consent except as part of a **bona fide** merger or sale of substantially all assets with notice.

7.3 **Entire agreement (marks/nomenclature).** For **marks and nomenclature obligations** in §§2–4, this document is the **entire agreement** between the parties **on those subjects** as delivered with the Licensed Materials, **subject to** Apache-2.0 for **copyright license** scope.

7.4 **Export.** Licensee complies with **U.S. export** and sanctions laws.

7.5 **Versions.** GDL may publish a new version of this Agreement. The version delivered with a given copy of the Licensed Materials governs that copy.

7.6 **Notices and permissions.** Requests for written permission under this Agreement, and notices to GDL, go to the contact address at the top of this Agreement.

---

## Exhibit A — Permitted Gobbo Designations (copy/paste)

Use **only** these strings for **Covered Gobbo References**:

1. Gobbo 9D Voxel Datum  
2. Gobbo 9D Voxel  
3. Gobbo 9D  
4. Gobbo Voxel  
5. Gobbo Datum  

## Exhibit B — STAMP naming (copy/paste)

- **STAMP**  
- **STAMP Format**  
- **E-STAMP** (where referring to E-STAMP outputs per GDL documentation)  

---

*Gobbo SDK Supplemental End User License Agreement, version 1.2, effective 2026-12-18. Copyright 2026 Gobbo Datum Labs.*
