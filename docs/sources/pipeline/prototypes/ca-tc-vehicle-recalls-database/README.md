# Prototype: ca-tc-vehicle-recalls-database

Deterministic structuring of the Transport Canada Vehicle Recalls Database (VRDB) full file into one vehicle recall
shape (`packages/vehicle-recall-structuring`, parser `vehicle-recall-structuring@1`). Each CSV row (one recall x make x
model x model year x category) is typed. Rows are grouped by recall number; the rows of one recall are not always
contiguous in the file. The English comment is split into issue, safety risk and remedy by its own labels. All 15
columns of every row are kept verbatim beside the structure.

- **Rights:** [rights record](../../../ca-tc-vehicle-recalls-database-rights-record-20261102.md), AMBER (OGL-Canada
  attribution; ADR-0013, ADR-0018). `COMMENT_FTXT` "Translation not available" becomes `comment_fr: null`. A
  translation is never synthesised.
- **Snapshot:** archived by the `Archive source snapshot` workflow (run 46662561518, 2026-12-01, from main at
  `dcd0096`) at `data-foundry-raw-artifacts/research/pipeline/snapshots/ca-tc-vehicle-recalls-database/2026-12-01/snapshot.tar.gz`
  (8,784,652 bytes, SHA-256 `540f9d41…f54748`, verified by read-back). It holds `vrdb_full_monthly.csv` (204,757,551
  bytes, SHA-256 `f213e8bb…9b64b22`), `vrdb.package.json` and the OGL-Canada page. The run used a download of the same
  URL made on 2026-12-01 with the same SHA-256, so it ran on the archived bytes.
  **The publisher replaced the monthly file after the 2026-11-29 round.** The 2026-11-29 archive
  (`…/2026-11-29/snapshot.tar.gz`, file 204,132,096 bytes, SHA-256 `9d5fe13c…8e8fa47`) no longer matches the live
  URL. This prototype was run on the 2026-12-01 bytes, not on the 2026-11-29 ones.
- **Runner:** `pnpm exec tsx tooling/prototypes/ca-tc-vehicle-recalls-database.ts <vrdb_full_monthly.csv> [vrdb_60days_daily.csv] [coverage-fields.json] [--sample=30]`.
  **0 errors over all 147,678 rows and 18,071 recalls**, about 40 s.
- **Golden tests:** `packages/vehicle-recall-structuring/test/vrdb.test.ts`. The fixture
  `test/vrdb-golden-rows.json` holds every row of 11 recalls, verbatim. The cases are a 1975 comment with no label and
  no French text; an 8-row recall that spans Bus and School Bus; a labelled 2026 tire recall; a child car seat with
  the singular `Corrective Action:`; a remedy followed by a `Note:`; a 1990 upper-case `CORRECTION:`; a booster seat
  whose comment opens with `NOTE:`; a `200003T` recall number with an unknown (`-9999.0`) model year; an equipment
  recall with "Not Entered" types; blank units affected; and French text that quotes "not available". Fail-closed
  cases cover a wrong field count, a bad recall number, an empty make, an unknown or mistranslated category, system or
  notification type, an impossible date, a non-integer unit count, an empty English comment, and rows of one recall
  that disagree on a recall-level column.

## Parsing rules

- Recall-level columns (recall number, manufacturer recall number, units, system and notification types, both
  comments, recall date) must be identical on every row of a recall, or the recall fails. A recall can span several
  categories: 1,358 recalls do, for example Bus and School Bus, so `categories` is a list.
- Categories (28), system types (22) and notification types (9) are closed vocabularies. Each English value must map
  to its published French label. An unlisted value throws. Categories map to a product class: vehicle, tire,
  child-restraint or equipment.
- `YEAR` and `UNIT_AFFECTED_NBR` are printed as floats (`2019.0`). `YEAR` `-9999.0` means unknown (null). A blank unit
  count is null.
- Comment split: the same fixed labels as the 2026-11-29 round (`Correction:`, `Corrective Action(s):`, `Issue:`,
  `Safety Risk(s):`, case-insensitive, not inside a word). The remedy is the text after the first remedy label, up to
  a following `Note:`, which is kept as `remedy_note`. In the labelled format the issue runs from `Issue:` to
  `Safety Risk:`, and the risk runs from there to the remedy label. `description` is the text before the first label
  used. A label run into another word (`TCORRECTION:`, `IIssue:`) is not read.

## Field coverage (2026-12-01 archived snapshot)

| Field | Hits of 18,071 recalls | Notes |
| --- | --- | --- |
| `recall_number`, `recall_date`, `categories`, `makes`, `models`, `comment_en` | all | 147,678 rows; 115,525 distinct make/model/year; dates 1975-01-01 to 2026-11-19 |
| `manufacturer_recall_number` | 13,276 | |
| `units_affected` / above zero | 18,069 / 17,989 | Two recalls print a blank count |
| `model_year` | 18,053 | 18 recalls have only unknown (`-9999.0`) model years |
| `system_type` (not "Not Entered") | 16,796 | |
| `notification_type` (not "Not Entered") | 16,903 | |
| `comment_fr` (published French) | 17,220 | 851 say "Translation not available" |
| `comment.remedy` | 16,022 | 88.7%. Decades: 1970s 0/851, 1980s 470/1,497, 1990s 2,045/2,134, 2000s 3,670/3,701, 2010s 5,563/5,611, 2020s 4,274/4,277 |
| `comment.issue` + `comment.safety_risk` (labelled) | 4,864 | 2010s 597, 2020s 4,267 |
| `comment.remedy_note` | 744 | |
| `comment.description` | 13,317 | |
| `multiple_categories` / `multiple_makes` | 1,358 / 2,706 | |

Comment formats: labelled 4,864; remedy-only 11,162; unlabelled 2,045 (almost all from before 1990). Product classes:
vehicle 17,326; tire 270; child restraint 259; equipment 236.

**Hand-checked precision of the remedy split: 30/30.** The sample is 30 recalls drawn with seed 20261201 from the
16,022 with a remedy (22 remedy-only, 8 labelled; `--sample=30` reprints it). In every one, the extracted remedy is
the whole remedy text and nothing else: [handcheck.json](handcheck.json).

**Replay of the round's script.** `evidence/2026-11-29/scripts/tc_vrdb_assess.py`, run over the same 2026-12-01 file,
gives the same counts for recalls, manufacturer recall numbers, units above zero, remedies (16,022), the labelled
format (4,864) and every decade. The French count differs by one (17,219 against 17,220). The script excludes any
French text containing "not available", and recall 2024592's French comment quotes the message "Park Assist is not
available". The parser excludes only the exact "Translation not available".

**Daily file.** `vrdb_60days_daily.csv` (1,522,409 bytes, SHA-256 `b50c1792…21eaa54`, downloaded 2026-12-01, not
archived) has 17 columns: the same 15 plus `LAST_UPDATE_DATE` and `MANUFACTURER_NAME_NM`. It has 904 rows and 121
recalls, dated 2024-05-30 to 2026-11-19, with 0 errors. All 121 recalls are in the full file with the same rows and
recall-level fields. The daily file adds the manufacturer's name to all 121.

## Linking

Only the recall number links automatically. The cited VRDB URL (`rn` parameter) on CPSC recalls is a declared link,
measured at 76/84 on 2026-11-02. `manufacturer_recall_number` is a campaign identifier that may support declared links
to NHTSA campaigns once measured. Make and model names only propose review links (AGENTS.md rules 3 and 7).
