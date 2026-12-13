# Prototype: fda-device-510k-pma-clearances

Deterministic structuring of FDA medical-device premarket decisions (`packages/device-clearance-structuring`, parser
`device-clearance-structuring@1`). Every record of the three openFDA bulk partitions is validated and typed:

- **510(k) and De Novo** (`device/510k`): K or DEN number with its fiscal year, submission kind and review pathway
  (traditional, special, abbreviated, dual track, De Novo direct, De Novo after NSE), decision code with a normalized
  family (substantially equivalent or De Novo granted) and openFDA's own qualifier, decision and received dates with
  the review time, product code resolved to the classification (device class, 21 CFR regulation, medical specialty,
  review panel, implant and life-sustaining flags), advisory and review committees, third-party and expedited flags,
  summary or statement, and the accessdata summary PDF location for a K-number summary from 2002 on.
- **PMA** (`device/pma`): PMA number (PMA, HDE or transitional `N` number) against supplement number and sequence,
  supplement type and reason normalized, decision code with a family, dates and review time, advisory committee,
  product code resolved to the classification, docket and Federal Register notice date, and the approval-order
  statement read into change categories (indication, labeling, trade name, design, software, manufacturing site,
  manufacturing process, sterilization, supplier, packaging, shelf life, testing, post-approval study, distribution),
  its indication clause, numbered items and cited K and PMA numbers.
- **Classification** (`device/classification`): product code, device name, class (1, 2, 3, unclassified, not
  classified, HDE), regulation, specialty, panel, submission type id and flags.
- **Summary PDF text** (`pdftotext -layout`): the decision letter's `Re:` header (trade name, regulation numbers,
  regulation name, class, product codes, dated and received), the Indications for Use statement (FDA Form 3881 in its
  older, 2014 to 2024 and 2025 layouts, else the summary's own section), predicate, primary-predicate and
  reference-device K/DEN numbers, and the device classification regulations printed (21 CFR parts 862 to 892, so the
  801/803/807/820/830 general-controls cites drop out).

Every source field is kept verbatim beside the structure. Contact names and street addresses (`contact`,
`address_1`, `address_2`, `street_1`, `street_2`) are never carried; the record only lists which were present.

- **Rights:** [rights record](../../../openfda-device-clearances-rights-record-20261004.md), GREEN (openFDA CC0 and
  17 U.S.C. 105; ADR-0013, ADR-0018). The openFDA terms quote is present in the archived `openfda-terms.html`. Summary
  PDFs are acquired only for extraction and never republished, so the golden tests hold only short excerpts (the
  letter header, the Indications for Use box and the predicate passages) and the PDFs stay in the private round
  archive.
- **Snapshot:** archived by the `Archive source snapshot` workflow (run 46269811608, 2026-11-29) at
  `data-foundry-raw-artifacts/research/pipeline/snapshots/fda-device-510k-pma-clearances/2026-11-29/snapshot.tar.gz`
  (275,958,353 bytes, SHA-256 `9e98ae7e…80817f37`). Fetched again with
  `npx wrangler r2 object get … --remote` on 2026-12-13; the hash matched and all five member files match
  `manifest.json` (the runner re-verifies them). The 30 summary PDFs come from the 2026-12-03 round archive
  `research/pipeline/snapshots/fda-device-510k-pma-clearances/2026-12-03/round-inputs.tar.gz` (307,892,569 bytes,
  SHA-256 `f5a20d48…0c53d62d`), fetched and matched the same day. openFDA `last_updated` 2026-11-27 for all three
  partitions.
- **Runner:** `pnpm exec tsx tooling/prototypes/fda-device-510k-pma-clearances.ts <extracted>/fda-device-510k-pma-clearances [coverage.json] [--pdfs=<round-inputs>/fda-device-510k-pma-clearances/summary-pdfs] [--sample=30] [--handcheck=handcheck.json]`.
  It inflates the 250 MB 510(k) zip (1,627,530,382 bytes of JSON) as a stream and splits it into records without
  loading it whole. **0 errors over all 241,400 records** (classification 7,105, 510(k)/De Novo 176,747, PMA 57,548,
  each equal to the partition's `meta.results.total`), about 36 s including the 30 PDFs.
- **Golden tests:** `packages/device-clearance-structuring/test/openfda.test.ts` (25 tests) over
  `test/openfda-golden-records.json`: 20 510(k)/De Novo, 16 PMA and 39 classification records copied from the archive
  with their partition index (personal-data fields and openFDA's registration/FEI/K-number lists left out). They cover
  every review pathway, SE qualifiers including the "Unknown" codes, third-party, expedited, statement, 1976 records
  without a summary, missing, unresolved and unclassified product codes, a K-number whose year differs from the
  received year, PMA originals (P and transitional N), 30-day notices, real-time, 180-day, special, 135-day and panel
  track supplements, approval withdrawn, approval orders with categories, indication clauses, numbered lists,
  parenthesized counts, cited K and PMA numbers, and class U, N, HDE and biologics (21 CFR 660) classifications.
  `test/summary-text.test.ts` (14 tests) over `test/summary-text-excerpts.json`: excerpts of 10 of the 30 PDFs with
  their line ranges and PDF SHA-256, covering all three Form 3881 layouts, split and letter-spaced summary headings, a
  letter-only PDF, a wrapped 39-code product-code list, "marketed pursuant to" predicate lists across a page break,
  lowercase K-numbers, primary predicates labelled on the line below, reference devices by heading, by table and by
  "(reference device)" on the line, and the boilerplate regulation cites.

## Parsing rules

1. **Validation.** Each partition has a closed field list; an unexpected field, a missing required field, a K/DEN or
   PMA/supplement number of the wrong shape, an impossible date, a decision before receipt, an unknown clearance type,
   decision code, supplement type or reason, a flag other than Y/N/empty, or a committee description that disagrees
   with its code is an error. Nothing is repaired.
2. **Pathway and decision.** A clearance type must belong to its number (Direct and Post-NSE only to DEN numbers),
   and DENG only to DEN numbers. The decision qualifier is openFDA's `decision_description`, left null where openFDA
   says "Unknown" (SESK, SESU, SEKD, SESD, SESP: 1,436 records) rather than guessed. PMA codes APPR and OK30 get a
   family; APWD, APRL, APCB and APCV stay verbatim as `other`.
3. **Classification join.** The product code is looked up in the classification partition (one row per code). The
   panel names come from the archive itself: every committee, specialty and panel code maps to one name in all three
   partitions. Class `f` is the humanitarian device exemption (its 51 codes are HDE devices).
4. **Approval orders.** Categories come from fixed keyword rules read only before the indication clause (an original
   approval restates the device's indications, which would otherwise match design and testing words); "modification"
   counts as design unless the order is about a process, and "manufacturing site" is a site, not a process. The
   indication clause is the sentence holding "indicated for/as/to/in" to the end. Numbered items count only from `1)`
   in order, never a parenthesized count such as "(28)".
5. **Summary text.** The letter header is the `Re:` block up to `Dear`, with wrapped values joined. A K/DEN number is
   a predicate or a reference from the words on its own line or a short label line beside it ("(Reference)",
   "reference predicate"), else from the nearest line within eight above that says either word (a heading naming both
   reads as predicate), else from a table header just below, else from the previous numbered line (a long list keeps
   its heading). The first printing that gets a class decides, because summaries identify their devices before
   discussing them. The clearance's own number is never a predicate.
6. Values are never inferred from other records. A PMA supplement links to its original only by PMA number; a predicate
   links to a clearance only by the K/DEN number printed.

## Field coverage (2026-11-29 archived snapshot)

510(k)/De Novo: 176,747 records, decisions 1976-07-15 to 2026-11-15, 176,747 distinct numbers (495 De Novo).

| Field | Records |
| --- | --- |
| review pathway | 176,747 (traditional 157,315, special 16,250, abbreviated 2,604, dual track 83, De Novo direct 385, after NSE 110) |
| decision family | 176,747 (SE 176,252, De Novo granted 495); openFDA qualifier 174,816 |
| product code | 175,302 |
| ... resolves to the classification | 175,100 (99.1%) |
| device class (1 / 2 / 3 / U / N) | 32,842 / 137,704 / 1,463 / 3,076 / 15 |
| regulation number and specialty | 171,956 |
| review panel | 175,100 |
| device class equals openFDA's own enrichment | 175,100 of 175,100 |
| regulation equals openFDA's own enrichment | 171,956 of 171,956 |
| summary / statement / neither | 94,352 / 26,000 / 56,395 |
| summary PDF location (K summary, 2002 on) | 70,557 |
| third-party review / expedited | 3,487 / 28 |
| number year equals received year | 176,692 (55 differ, for example K230036 received 2022-12-27) |
| personal fields present and dropped | contact 152,103, address_1 176,343, address_2 31,685 |

Median review time 84 days.

PMA: 57,548 records, decisions 1960-10-14 to 2026-11-15, 1,754 PMA numbers (55,521 P, 2,027 transitional N), 1,484
originals and 56,064 supplements; 53,598 supplements (95.6%) have their original in the partition.

| Field | Records |
| --- | --- |
| supplement type | 54,179 (30-day notice 28,110, 180-day 9,993, real-time 7,264, 180-day no fee 3,413, 135-day 2,655, special immediate 2,042, panel track 473, thirty-day track 227, special 2) |
| supplement reason | 53,078 (process 31,202, design 11,699, labeling 4,786, location 3,187, PAS protocol 749, PAS protocol OSB 494, other 389, labeling PAS 370, express GMP 202) |
| decision family known (APPR 28,659, OK30 28,114) | 56,773 |
| product code resolves to the classification | 56,752 of 56,777 |
| device class equals openFDA's own enrichment | 56,752 of 56,752 |
| regulation number | 16,487 (most class 3 PMA codes have none) |
| approval-order statement | 50,862 |
| ... with a change category | 41,919 |
| ... with an indication clause | 2,520 (864 originals) |
| ... with numbered items | 939 |
| ... citing a PMA number / a K-number | 315 / 13 (all 15 cited K-numbers resolve to an archived 510(k)) |
| docket / Federal Register notice date | 1,788 / 1,781 |

Approval-order categories: manufacturing process 17,205, design 13,383, supplier 6,270, testing 6,199, manufacturing
site 6,098, software 4,455, labeling 3,957, sterilization 3,706, packaging 3,314, post-approval study 1,496, indication
587, shelf life 543, trade name 513, distribution 333.

Classification: 7,105 product codes (class 1 2,403, 2 3,652, 3 530, not classified 383, unclassified 86, HDE 51);
regulation 6,204 (five biologics codes cite 21 CFR 610 or 660), review panel 6,891, implant 704, life-sustaining 226,
definition text 2,618.

Summary PDFs (the 30 seeded Summary clearances of 2015 or later from the 2026-12-03 round): text 30/30, own number
30/30, letter header 30/30 (product codes and regulation number), record product code found 29/30 (the letter's
first code equals the record's in 28), Indications for Use 29/30 (23 from Form 3881, 6 from the summary section),
predicate numbers 28/30 (78 numbers; 77 resolve to an earlier archived 510(k)), primary predicate 5, reference
numbers 9 (19 numbers).

## Hand check

`handcheck.json`. Random, 30 records (mulberry32, seed 20261213; 20 510(k)/De Novo and 10 PMA): every structured
field correct against the archived record and classification row (20/20 and 10/10). Approval-order categories, read
on those 10 and 20 more statements (seed 20261214): 34 of 38 tags correct (3 design tags from "component" or "raw
material" and one distribution tag from "distributor" are extra); 5 of the 30 statements describe a change no rule
names (a probe wash, interface cables, a syringe barrel, a steam generator, remote programming). Summary PDFs, all 30:
letter header 30/30; Indications for Use 27/29 complete (K151681 reads the first page of a two-page form, K223415 stops
before a drug table; K242390 holds only the decision letter and correctly yields none); predicates 77/78 (K242394 also
took a separately cleared console software named near "predicate device"), with no printed predicate missed;
references 18/19 (K260852 cites K213693 under "Reference standard"); primary predicates 5/5.

## Limits

- Summary PDFs are measured on the 30 PDFs of the round archive only. The full run over the 94,352 summaries (70,557
  with a derived accessdata location) needs the PDFs fetched and archived first; that is BUILDING work.
- 1,436 510(k) records carry decision codes openFDA describes as "Unknown"; their meanings need a sourced FDA code
  table before a qualifier is served. APWD, APRL, APCB and APCV PMA codes are kept verbatim for the same reason.
- `submission_type_id` and `unclassified_reason` are numeric codes without a table in the snapshot and are kept
  verbatim.
- Approval-order categories are keyword tags for filtering, not FDA's classification; `supplement_reason` stays the
  authoritative reason. 1,647 510(k) records carry no product code (1,445) or one absent from the classification (202)
  and get no class.
- K171909 prints K131798 for its predicate (ReWalk), which is not in the 510(k) partition; a printed number that does
  not resolve stays unlinked.

## Linking

The candidate is a member of the `medical-device-approvals` and `medical-device-adverse-events` datasets. Their
declared joins are cited K-numbers: GUDID `premarket_submissions` (29/30 resolve to an openFDA 510(k)) and FDA device
recalls through openFDA `device/recall` (58/100), both measured in earlier rounds. Inside this source, the product
code joins every 510(k) and PMA to its classification (175,100 and 56,752 records, agreeing with openFDA's own
enrichment in every case), a PMA supplement joins its original by PMA number (53,598), and a predicate K-number
printed in a summary joins the earlier clearance it names (77 of 78 measured).
