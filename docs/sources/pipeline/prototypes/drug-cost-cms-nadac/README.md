# Prototype: drug-cost-cms-nadac

Deterministic structuring of the CMS National Average Drug Acquisition Cost (NADAC) weekly tables and First Time
NADAC Rates into typed price records (`packages/drug-price-structuring`, parser `drug-price-structuring@1`). Each
weekly row (one NDC x one weekly file) is typed: the 11-digit NDC and its 5-4-2 package form, description, per-unit
price as an exact decimal string, pricing unit, effective and as-of dates, pharmacy type, OTC flag, explanation codes,
classification for rate setting, and the corresponding generic price and date. All columns of every row are kept
verbatim beside the structure.

- **Rights:** [rights record](../../../drug-cost-cms-nadac-rights-record-20261108.md), GREEN (US government works
  2013 to 2021; public-domain label 2022 to 2026; ADR-0013, ADR-0018). Attribute CMS, show the as-of date, and state
  that NADAC is a survey benchmark, not a guaranteed price.
- **Snapshot:** archived by the `Archive source snapshot` workflow (run 46269819560, 2026-11-29) at
  `data-foundry-raw-artifacts/research/pipeline/snapshots/drug-cost-cms-nadac/2026-11-29/snapshot.tar.gz`
  (260,804,933 bytes, SHA-256 `e17a8178…c8821670`). Fetched again with wrangler on 2026-12-06 and the hash matched.
  It holds the fourteen yearly tables `nadac-2013.csv` to `nadac-2026.csv`, `nadac-first-time-rates.csv`, fourteen
  metastore records, the licence-label capture and `manifest.json` (per-file SHA-256).
- **Runner:** `pnpm exec tsx tooling/prototypes/drug-cost-cms-nadac.ts <extracted>/drug-cost-cms-nadac [coverage-fields.json] [--sample=30]`.
  It streams line by line and holds only counters, the distinct NDC set and one year's (NDC, as-of) keys.
  **0 errors over all 17,498,032 weekly rows and all 1,432 first-time rows**, about 3 min 20 s.
- **Golden tests:** `packages/drug-price-structuring/test/nadac.test.ts` (14 tests). The fixture
  `test/nadac-golden-rows.json` holds 21 weekly rows and 11 first-time rows, copied verbatim from the archive with
  their file and row number. The weekly cases are the first 2013 row; every unit (EA, ML, GM); OTC Y; every class
  (G, B, B-ANDA with and without a generic price, the first B-BIO row of 2022 and a 2026 one); code sets `1`, `2`,
  `3`, `4`, `1, 5`, `1, 6`, `4, 6`, `4, 5, 6`, `2, 5, 6`, `3, 5, 6`; the `1.0` code; a corresponding generic date
  printed with ` 12:00:00 AM` and one without; a description with an internal double space; a 21,122.43409 per-ML
  price; and the newest 2026-11-25 file. The first-time cases are each of the six reasons, the `New On COD File` case
  variant, the truncated `Generi` class, `Multiple` package size and drug class, a decimal package size and an
  indication with a trailing space. Fail-closed cases cover a wrong header or field count, a 10-digit or 4-4-2 NDC, an
  empty description, a negative, exponent or blank price, an impossible date, an ISO date, an unknown unit, pharmacy
  type, OTC flag or class, codes 0, 7, `1.5` and repeated codes, a generic price without its date (and the reverse),
  a non-midnight generic time, and invalid first-time values.

## Parsing rules

- **Headers.** All fourteen yearly tables have the same 12-column header (checked on every file); First Time NADAC
  Rates has 10 columns and a UTF-8 BOM. Any other header throws.
- **NDC.** Exactly 11 digits (every row). The 5-4-2 package form is the same digits split 5, 4, 2. A hyphenated 5-4-2
  value is accepted; other layouts (4-4-2, 5-3-2, 10 digits) are not padded or guessed.
- **Prices.** `NADAC Per Unit`, `Corresponding Generic Drug NADAC Per Unit`, `NADAC Rate` and `Package Size` are kept
  as exact decimal strings, never floats. Every price in the archive is a plain decimal and equals its printed form
  (17,498,032/17,498,032); all are above zero (0.00011 to 29,874.448).
- **Dates.** `MM/DD/YYYY` to ISO, with calendar validation. **Surprise:** 80,598 `Corresponding Generic Drug
  Effective Date` values print a ` 12:00:00 AM` suffix (6,493 in the 2013 table, 50,251 in 2019, 23,854 in 2021).
  Only that midnight suffix is accepted and dropped, and only in that column.
- **Explanation codes.** Comma-separated, each 1 to 6. `1.0` (9 rows: 1 in 2017, 8 in 2021) is read as 1. Codes 7 to 10 are
  "Reserved for future use" and throw, as do repeats. The meanings are quoted in `EXPLANATION_CODES` from the CMS NADAC
  Data Dictionary (`nadac-data-dictionary.json` in this folder, fetched 2026-12-06 from
  `https://data.medicaid.gov/api/1/metastore/schemas/data-dictionary/items/de58d5ec-4515-494e-ae3f-620200f72989`,
  5,631 bytes, SHA-256 `3392b3e1…bf2bd7`; it is not in the 2026-11-29 archive):
  1 calculated from the most recently completed survey; 2 survey within ±2%, carried forward; 3 adjusted for
  published pricing changes or a help-desk inquiry; 4 carried forward; 5 calculated based on package size; 6 the COD
  file S/I/N category was not applied.
- **Closed vocabularies.** Pricing unit EA/ML/GM; class G/B/B-ANDA/B-BIO (the dictionary: "NDCs approved as biosimilar
  products are considered brand ('B') and will be designated as ('B-BIO')"); pharmacy type `C/I` only ("Other
  pharmacy type indicators are not used at this time"); OTC Y/N.
- **Corresponding generic.** The price and its date are both present or both blank, or the row throws. They are
  present on 693,826 rows, all of class B (653,812) or B-ANDA (40,014), never G or B-BIO.
- **First Time NADAC Rates.** The primary reason is matched case-insensitively onto six spellings (`New On COD File`,
  1 row, becomes `New on COD File`). **Surprise:** one row (VILAZODONE HCL 40 MG TABLET, 2022-08-17) prints the class
  as `Generi`; it is read as `Generic` and the raw value is kept. `Package Size` `Multiple` (172 rows) is null. The
  indication is trimmed (one trailing space). This table has no NDC; it names the rate group by drug product.

## Field coverage (2026-11-29 archived snapshot)

| Field | Hits of 17,498,032 weekly rows | Notes |
| --- | --- | --- |
| `ndc` (11 digits and 5-4-2), `description`, `nadac_per_unit`, `pricing_unit`, `effective_date`, `as_of_date`, `pharmacy_type`, `otc`, `explanation_codes`, `rate_class` | all | 63,102 distinct NDCs; 30,032 priced in the newest file (as of 2026-11-25); effective dates 2013-02-21 to 2026-11-25 |
| `pricing_unit` | EA 14,581,646; ML 1,899,488; GM 1,016,898 | |
| `rate_class` | G 15,826,231; B 1,607,649; B-ANDA 61,049; B-BIO 3,103 | B-BIO first appears in 2022 |
| `otc` true | 1,949,464 | |
| `explanation_codes` | 1: 15,278,424; 2: 697,133; 3: 76,884; 4: 1,445,591; 5: 3,100,513; 6: 1,158,872 | 3,941,220 rows carry more than one code; 16 distinct code sets, all in ascending order |
| `corresponding_generic_nadac_per_unit` / `_effective_date` | 693,826 / 693,826 | 80,598 dates carry the midnight suffix |
| effective date on or before as-of date | 17,492,312 | **Surprise:** 5,720 rows have an effective date after their file's as-of date (1,677 in 2014, 3,308 in 2015, at most 171 a year since; e.g. JANUVIA 100 MG, effective 12/31/2014 in the 01/08/2014 file). Kept as published, not rejected |
| duplicate (NDC, as-of date) within a year | 0 | each NDC appears once per weekly file |

Per year, rows match `evidence/2026-12-05/results/nadac_assess.txt` exactly (110,391 in 2013 to 1,608,416 in 2025;
1,418,978 in 2026 over 47 weekly files), as do the totals for NDCs, units, classes and codes.

First Time NADAC Rates, 1,432 rows, 0 errors: every row has a drug product, indication (45,306 characters after
trimming), class, unit, rate, active NDC count, reason, as-of date (2020-08-19 to 2026-11-18) and classification.
Package size 1,260 (172 `Multiple`). Reasons: First Time Enough Qualifying Observations 953, New Drug/New Generic 367,
New on COD File 98, New Strength or Dose Form 9, New or Changed Package Size 3, Rx to OTC 2. Drug class: Legend 1,238,
OTC 192, Multiple 2.

**Hand-checked precision: 30/30 rows.** The sample is 30 weekly rows drawn with mulberry32 seed 20261206 over all
17,498,032 rows (`--sample=30` reprints them; 2014 to 2026, 28 G and 2 B rows, both B rows with a corresponding generic, 2
OTC, units EA, GM and ML). Each row was re-read independently from the CSV at the same file and row, and all 13
structured fields agree with it: [handcheck.json](handcheck.json).

## Linking

The 11-digit NDC is the declared identifier. It links automatically to the openFDA NDC directory (`packaging.package_ndc`,
after the same 5-4-2 normalisation) and to openFDA labels (`openfda.package_ndc`), measured at 84.5% and 80% on
2026-11-07 samples; both are to be re-measured from archived openFDA files. Drug names (`NDC Description`, First Time
`Drug Product`) only propose review links (AGENTS.md rules 3 and 7).
