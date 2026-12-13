# Prototype: federal-register-obligations

Deterministic structuring of Federal Register final rules into obligation timelines
(`packages/regulatory-obligation-structuring`, parser `regulatory-obligation-structuring@1`). Each rule from the
FederalRegister.gov documents API is validated and typed: document number, FR citation (`89 FR 104318`), agencies,
CFR parts (`33 CFR 117`), RINs, dockets, correction link, and every dated clause of its DATES text and abstract with
a role (effective, effective until, compliance, comment deadline, new date, referenced date, referenced publication,
incorporation by reference, judicial review, other). From the roles it derives the rule's own effective date, the
end date of a temporary rule, compliance dates, the direct-final-rule comment deadline, and any delay, stay, lift,
postponement, extension, deferral or suspension action, with the FR citations it amends and its from and to dates.
Every source field is kept verbatim beside the structure.

- **Rights:** [rights record](../../../federal-register-obligations-rights-record-20261003.md), GREEN (17 U.S.C. 105;
  ADR-0013, ADR-0018). Serve each date with its FR citation and document number, say "as published in the Federal
  Register" with the retrieval date, imply no agency endorsement, and keep `FOR FURTHER INFORMATION CONTACT` blocks
  out. The GovInfo notice was fetched again on 2026-12-12 (200, 64,169 bytes, SHA-256 `d9e3a2f1…7011ad1c`, the same
  bytes as on 2026-10-03) and the § 105 quote is unchanged.
- **Snapshot:** archived by the `Archive source snapshot` workflow (run 46269808744, 2026-11-29) at
  `data-foundry-raw-artifacts/research/pipeline/snapshots/federal-register-obligations/2026-11-29/snapshot.tar.gz`
  (38,840,968 bytes, SHA-256 `2bd19b54…4dc17ce6`). Fetched again with wrangler on 2026-12-12 and the hash matched;
  all 395 member files match `manifest.json`. It holds 394 monthly documents-API files of type RULE,
  `fr-rules-1994-01.json` to `fr-rules-2026-10.json` (each single page, `count` equals the rows in every file), and
  the GovInfo public-domain notice.
- **Runner:** `pnpm exec tsx tooling/prototypes/federal-register-obligations.ts <extracted>/federal-register-obligations [coverage-fields.json] [--sample=30]`.
  **0 errors over all 120,069 rules**, about 6 s.
- **Golden tests:** `packages/regulatory-obligation-structuring/test/federal-register.test.ts` (19 tests) over
  `test/fr-golden-rows.json`: 28 rules copied verbatim from the archive with their file and index. They cover plain,
  FAA UTC and date-only DATES texts, "took effect", temporary windows ("from ... to", "from ... through",
  "applicable from ... until"), a referenced publication inside parentheses, incorporation by reference and
  judicial review, labelled and extended compliance dates, a compliance date read only from the abstract, a
  compliance window that is not a deadline, compliance dates stated elsewhere, direct-final and petition
  deadlines, delays with their amended citation and from and to dates, an indefinite stay, a lifted stay, an
  abstract that tells the history before the new date, and conditional or historical delay wording that is not an
  action.

## Parsing rules

1. **Validation.** Only the 15 requested fields are accepted; `document_number`, `title`, `type`, `html_url` and
   `publication_date` (YYYY-MM-DD) are required; `effective_on` must be YYYY-MM-DD or null; list fields must be
   lists of strings. A malformed row is an error, never repaired.
2. **Sentences.** The DATES text and abstract are split at `. ` or `; ` before a capital or `(`, not after an
   abbreviation (`Sec.`, `U.S.`, `No.`, month abbreviations, single letters) and not inside parentheses.
   Sentences that open with "If", "In the event" or "Should" are conditional and carry no dates.
3. **Dates.** `Month D, YYYY` with full or abbreviated month names. Impossible dates (17 rules, such as
   "February 30") go to `unparsed_dates`, never guessed.
4. **Roles.** Each date's role comes from the words between it and the previous date (or the sentence start) and
   the few words after it: a date followed by "effective date" or "compliance date" is a referenced date; a date
   after "published", inside "(", after "NN FR NNNN;" or before "final rule" is a referenced publication; after
   "delayed/extended/stayed ... to/until" it is the new date; otherwise the last keyword before it decides
   (comment, compliance, until/through/expiration, effective/applicable/as of/took effect), with the "until"
   keyword read as a comment or compliance deadline when those words precede it. A sentence that is only a date
   (`May 18, 1998.`, `0901 UTC, April 15, 2004.`) is the effective date.
5. **Actions.** A title such as "Delay of Effective Date", "Stay of ...", "Postponement of Certain Compliance
   Dates", or a sentence such as "the effective date ... is delayed" or "delays the compliance date", makes an
   action; "lift of stay" is `stay_lifted`. "continue delaying" and conditional sentences are not actions. The
   action's `amends` are the FR citations printed in the DATES text and abstract (excluding the rule's own). The
   new date is the first in the DATES text, else the last in the abstract (abstracts tell the history first).
6. Values are never inferred from other rules. A title only describes; links use the FR citation or the RIN.

## Field coverage (2026-11-29 archived snapshot)

All 120,069 rules, 1994-01-03 to 2026-10-30 (1994 holds 128 rules in five months; 1995 to 2024 between 2,964 and
4,990 a year; 2,441 in 2025; 2,472 in 2026 to October). 120,061 distinct document numbers: 8 appear in two months
(republished documents) and are kept as published.

| Field | Rules |
| --- | --- |
| citation (all verbatim `NN FR NNNN`) | 120,030 |
| agencies | 119,951 |
| CFR parts (title and part) | 118,298 |
| DATES text | 116,843 |
| abstract | 118,532 |
| RINs | 62,565 |
| dockets | 100,418 |
| API `effective_on` | 102,543 |
| effective date read from the DATES text | 108,811 |
| ... equal to `effective_on` where both exist | 99,785 of 100,434 (99.4%) |
| ... where the API has no `effective_on` | 8,377 |
| temporary-rule end date | 13,091 |
| compliance dates | 1,506 (838 after the effective date) |
| compliance date stated elsewhere | 1,413 |
| comment, objection or petition deadline | 15,075 |
| direct final rule (conditional on comments) | 4,973 |
| delay, stay or extension action | 1,453 |
| ... citing the FR document it amends | 965 |
| ... with a new date | 894 |
| ... until further notice | 114 |

Actions by kind: delay 855, extension 297, stay 182, stay lifted 46, postponement 39, deferral 22, suspension 12.
Of the 1,459 FR citations those actions amend, **1,314 (90.1%) equal the citation of an archived rule** (212 of them
match more than one rule that starts on the same page); the rest cite proposed rules, notices or other documents
that are not in this RULE-only snapshot.

Where the DATES text and `effective_on` differ (649 rules), a read of 12 spread across the list found the API had
taken a referenced publication date in 7 (for example 2012-19876, "the direct final rule published ... on June 20,
2012 ... is confirmed as August 20, 2012", has `effective_on` 2012-06-20), the parser was wrong in 2 (02-11343,
2024-25893), the action's own date against its new date in 2, and an enforcement window's start against its end
in 1. `effective_on` is kept verbatim beside the parsed date; neither overwrites the other.

## Hand check

`handcheck.json`. Random: 30 rules (mulberry32, seed 20261212): every top-level field correct; 35 of 36 dated clauses
correct (an earlier incorporation-by-reference approval date labelled a referenced publication). Stratified: the 30
rules of `evidence/2026-12-12/results/fr_assess.json` (10 random, 10 compliance, 10 action): every top-level field
correct, against 23/26 effective dates, 2/4 compliance date sets, 4/7 comment deadlines and 11/12 actions for the
round's sentence-level assessment script on the same rules.

## Limits

- Text dates only from the DATES text and abstract. Compliance dates printed only in the rule body (FAA SIAP
  amendatory provisions, "see SUPPLEMENTARY INFORMATION": 1,413 rules) need the GovInfo bulk XML, which is not in
  this snapshot.
- A cited FR page links a stay chain only as a candidate where it matches more than one rule (212 citations); the
  RIN, when both documents carry one, is the confirming key.
- eCFR versions (current-in-eCFR flag) are not in the snapshot; the rights record and plan list them as a later
  archive.

## Linking

The candidate is a member of the `federal-rulemaking-agenda` dataset. Its join is the RIN printed by a Federal
Register document against the Unified Agenda entry (`rin-oira-unified-agenda-entries`), measured on 2026-12-01 from
live data: 584/744 RIN citations in 725 FR documents of 2026-09-01..2026-11-30 resolve to agenda edition 202510, 19/20
read pairs the same rulemaking. In this archive 62,565 of 120,069 rules (52.1%) print at least one RIN; the join is
re-measured from archived agenda files when those members are archived.
