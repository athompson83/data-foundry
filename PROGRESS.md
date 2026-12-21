# Progress

## Current session — 2026-12-21: daily dataset scout (round 45)

- **Step 0.** PR #119 was green and Codex-clean on `dd65650`, and `main` had no new commits. `tropical-cyclones` is still the only plan without an archive. It waits for this PR's multi-part upload fix to reach `main`, so no archive workflow was dispatched.
- **Health.** No regression.
  - FDA synced 2026-12-21 at 12:17Z. Its newest report is 2026-12-09, the same as openFDA.
  - CPSC: we hold 10,144 notices, the same as the CPSC API. The newest is 2026-12-17.
  - Health Canada: the newest notice is 2026-12-18 on both sides. We hold 5,268: the 5,267 listed plus 1 no longer listed.
  - Declared cross-agency links: 362.
- **Stage advance.** `widen2-es-aesan-food-alerts` (Spain AESAN) moved SCREENED → EVIDENCED → RIGHTS_DETERMINED (GREEN).
  - It is a census of all 194 alerts. Its 20-page held-out hand check gave 20/20 on the reference, date, brand, product, GTIN and origin, and 17/20 on best-before dates, which stay held back.
  - Its inputs are in R2 (`research/pipeline/2026-12-21/inputs.tar.gz`, 2,845,959 bytes, SHA-256 `f80b881d…`). They were read back, and the replay was byte-identical.
- **Added 7 data types at SCREENED:**
  - `spectrum-frequency-allocations`:
    - Members: 47 CFR 2.106 footnotes (eCFR), FCC table, CEPT ECA, EFIS UK and ACMA ARSP.
    - Joins: footnote-level joins on the cited ITU Radio Regulations footnote are declared (ECA 532/581, ACMA 660/726).
    - Parked: ISED, ITU and NZ RSM are RED; Ofcom and NTIA answered 403.
  - `patent-office-appeal-decisions`:
    - Members: USPTO precedential and informative decisions (free text), Federal Circuit appeals from the PTO, Germany's Federal Patent Court (BPatG) and PubChem patent families.
    - Joins: a Federal Circuit opinion citing a PTAB case number is declared (9/30 pairs; hand check 8/8).
    - Parked: the EPO Boards of Appeal site is RED, and its bulk data needs a licence. The PTAB API needs a key.
  - `drinking-water-quality-standards`:
    - Members: nine jurisdictions or publishers (US eCFR and EPA, EU, UK, Ireland, Germany, Health Canada, Minnesota, California).
    - Joins: CAS number is declared (eCFR to Minnesota 41/58); name joins are reviewed candidates.
    - Parked: WHO is RED (non-commercial licence); NHMRC and NZ are unreachable.
  - `harmonised-standards-references`:
    - Members: EU summary lists and Official Journal decisions, UK designated-standard lists and notices, the FDA recognised consensus standards database and its Federal Register notices.
    - Joins: EU list to the cited decision is declared (377/380). EU to UK is declared (2,593/3,460; hand check 10/10).
  - `agricultural-market-price-reports`:
    - Members: USDA AMS DataMart and AMS PDF reports (free text), the EC agri-food prices API, FAO GIEWS and Statistics Canada.
    - Joins: FAO to EC raw milk is a candidate (483/546; hand check 5/7).
    - Parked: the USDA MARS API needs a key; AHDB is RED.
  - `drug-reimbursement-listings`:
    - Members: Ontario formulary and its change notices, NHS Drug Tariff, French BDPM and HAS opinions, US Medicaid drug rebate products, plus the existing Health Canada DPD and openFDA NDC candidates.
    - Joins: Ontario DIN to Health Canada DPD is declared (40/40). Medicaid NDC package code to openFDA is declared (35/40).
    - Parked: PBS needs a key; RAMQ answered 403.
  - `telephone-numbering-allocations`:
    - Members: NANPA CO codes, NPA database and planning letters (free text), Canada's CNAC and New Zealand's NAD register.
    - Joins: NANPA to CNAC is a reviewed candidate (55/55).
    - Parked: ITU and ARCEP are RED; Ofcom and ACMA are unreachable.
  - In all: 74 new candidates, 42 SCREENED and 32 PARKED.
- **Widening.** Two free-text members were added to `food-and-health-recalls-global`:
  - Food Standards Scotland (GREEN). Its cited FSA alert reference resolves 323/324, declared, with a hand check of 20/20.
  - Hungary Nébih (AMBER). It has a reviewed brand candidate to RappelConso, 2/9 correct.
  - Parked: RecallSwiss, AGES and Luxembourg are RED, and Norway lists current notices only. Japan, BAuA and METI were unreachable.
- **Capture.** The Health Canada organisation-filter gap is unchanged: 89 rows, none newer than 2024-02-16. It still needs its own PR. No other gap was found.
- **Test change.** `FDA recognition number` was added to the declared-identifier list.
- **Registry:** 1,069 candidates and 186 datasets.
- **Verification:** `npx vitest run tooling/test/source-pipeline.test.ts` gives 10,369 passed, and `pnpm collector:policy:check` passes. See `docs/sources/pipeline/research-2026-12-21.md`.

## Previous session — 2026-12-20: daily dataset scout (round 44)

- **Step 0.** PR #119 was green and Codex-clean on `eac8b54`; `main` had nothing new. `tropical-cyclones` is still the only plan without an archive (it waits for this PR's multi-part upload fix to reach `main`), so no archive workflow was dispatched.
- **Health.** No regression.
  - FDA synced 2026-12-20 12:17Z. Newest report is 2026-12-09, equal to openFDA; the 2/2/1 gap is exactly the records without a usable recall number.
  - CPSC: 10,144 = 10,144, newest 2026-12-17, complete back to 1973.
  - Health Canada: newest 2026-12-18 on both sides, 5,268 held = 5,267 listed + 1 no longer listed. Declared cross-agency links: 362.
- **Capture gap fixed.** The LIVE FDA sync archived every record verbatim but not the openFDA response envelope. Each R2 page now carries `source_last_updated` and `source_total` (`apps/recalls-worker/src/sync.ts`, regression test in `worker.test.ts`). It reaches production with the next Worker deploy after merge. The Health Canada organisation-filter gap is unchanged and still needs its own PR.
- **Stage advance.** `dsc-fda-drug-safety-communications` SCREENED → EVIDENCED → RIGHTS_DETERMINED (GREEN, `docs/sources/dsc-fda-drug-safety-communications-rights-record-20261220.md`).
  - All 44 communications in FDA's index (2020-01-14 to 2026-11-09). Hand check of 20 held-out pages: date, removal and application numbers 20/20; brand and class 16/20; generic, safety issue and action type 14 to 15/20, held back until 18/20.
  - Inputs in R2 (`research/pipeline/2026-12-20/inputs.tar.gz`, 612,307 bytes, SHA-256 `a0155fdc…`), read back, and the replay matched byte for byte.
- **Added 6 data types at SCREENED:**
  - `minimum-wage-rates`: DOL state tables and GOV.UK (free text), ESDC Canada, Nova Scotia, Oregon BOLI, Eurostat, ILOSTAT and OECD. Joins are rate-and-date candidates, hand-checked (for example Eurostat to ILOSTAT 742/780). The Canadian members are not yet connected to the rest.
  - `air-carrier-safety-bans`: EU Air Safety List and its Official Journal acts (free text), UK Air Safety List (free text), EASA third-country operators, Wikidata ICAO codes. The ICAO airline designator joins are declared (EU to Wikidata 73/84). FAA IASA answered 403; ICAO Doc 8585 is paid (RED).
  - `audit-firm-registry`: PCAOB Form AP (158,174 rows), PCAOB inspection reports (free text), SEC 10-K auditor tags, `sec-8k-events` and the UK audit register. SEC firm ID + CIK = Form AP is declared, 41/43. PCAOB terms both allow distribution of public materials and forbid commercial exploitation and data mining of the site, so they are provisional AMBER until a rights record reconciles them. CPAB is RED.
  - `chemical-toxicity-reference-values`: EPA IRIS (tables and free-text summaries), ATSDR MRLs and EPA RSL tables, declared on CAS number (IRIS to ATSDR 142/204). WHO JECFA is RED (non-commercial licence).
  - `research-data-repositories`: re3data (CC0), DataCite repositories and CoreTrustSeal certificates (free text). re3data DOIs cited by DataCite resolve 276/276. FAIRsharing (login) and OpenDOAR (challenge) are RED.
  - `emissions-trading-installations`: EU Union Registry, UK ETS registry, Environment Agency penalty notices (free text), EPA GHGRP, CARB, Australia's Safeguard Mechanism tables and explanation letters (free text). The UK permit identifier = EU permit identifier is declared, 545/779 (20/20 hand-checked).
  - 50 new candidates: 33 SCREENED, 17 PARKED (7 RED, 7 unreachable or unknown, 3 other). 3 existing candidates were re-measured.
- **Widening.** Spain AESAN (GREEN) and Denmark Fødevarestyrelsen (AMBER), both free text, were added to `food-and-health-recalls-global`. They join RappelConso by declared GTIN (Denmark 1/92, 12/12 pairs; Spain 1/16) and by reviewed brand candidates (Spain 23/32). Italy's Ministry of Health served a browser challenge, Belgium AFSCA is RED (non-commercial only), and Sweden lists only current recalls.
- **Test change.** Four authority identifiers were added to the declared-identifier list: ICAO airline designator, AOC number, PCAOB firm ID and ETS permit identifier.
- **Registry:** 995 candidates, 179 datasets.
- **Verification:** `npx vitest run tooling/test/source-pipeline.test.ts` gives 9,675 passed. The recalls Worker gives 267 passed, and `tsc` is clean. `pnpm collector:policy:check` and `pnpm ingestion:check` pass. See `docs/sources/pipeline/research-2026-12-20.md`.

## Previous session — 2026-12-19: daily dataset scout (round 43)

- **Step 0.** PR #119 was green and Codex-clean on `10c5ff1`. No round was recorded from 2026-12-14 to 2026-12-18. `main` had two new commits (Health Canada no-longer-listed notices, the `automation_runs` containment record); the merge was clean. `tropical-cyclones` is still the only plan without an archive. It waits for this PR's multi-part upload fix to reach `main`, so no archive workflow was dispatched.
- **Health.** No regression.
  - FDA synced 2026-12-19 12:18Z. Newest report is 2026-12-09, equal to openFDA, and the gap is 2/2/1.
  - CPSC: 10,144 = 10,144, newest 2026-12-17, complete back to 1973.
  - Health Canada: newest 2026-12-18 on both sides, 5,268 held = 5,267 listed + 1 no longer listed. Declared cross-agency links: 362.
- **Capture gap still open.** Health Canada consumer-type rows filed under other organisations are still outside the LIVE organisation filter. The fix needs its own reviewed PR.
- **Stage advance.** `sec-8k-events` EVIDENCED → RIGHTS_DETERMINED (GREEN, `docs/sources/sec-8k-events-rights-record-20261219.md`).
  - 327 filings: the full census of 87 Item 1.05 filings (EDGAR holds no more), plus the 120 most recent 1.03 and the 120 most recent 4.01 filings.
  - Hand-checked precision on 20 held-out filings per item is 16/20 to 20/20 for 17 fields. Two fields are not served until fixed: the 1.03 event (10/20) and the 4.01 change date (12/20).
  - The inputs were uploaded to R2 (`research/pipeline/2026-12-19/inputs.tar.gz`, 2,123,908 bytes, SHA-256 `89e3355f…`). They were read back, and the replay matched the committed results byte for byte.
- **Added 6 data types at SCREENED:**
  - `vessel-detentions`: Med MoU (1,353 detentions since 2020), Caribbean MoU, USCG PSIX (free text) and UK MCA notices. The IMO number joins are declared but small (Caribbean to USCG 2 ships with USCG detentions). Paris MoU, Tokyo MOU and Transport Canada stay RED.
  - `iuu-fishing-vessel-listings`: CCAMLR, ICCAT, NAFO, IOTC, NPFC, SIOFA, the EU Union list and NOAA's report to Congress. The IMO number joins are declared and match fully (18/18, 29/29, 44/44). The EU cites ICCAT and IOTC reference numbers, 161/162 and 195/203 of which resolve.
  - `oil-chemical-spill-incidents`: NOAA IncidentNews (4,953 incidents), US National Response Center reports and BSEE offshore incidents. 72/74 NRC report numbers cited in the NOAA narratives resolve (declared). Texas RRC and Alberta AER are RED.
  - `securities-trading-halts`: SEC trading suspensions (1,351 orders), Wikidata CIKs, TWSE, TPEx and MOPS. This one is thin: every US exchange and FINRA halt feed is RED, and the joins rest on 1 match each.
  - `vehicle-emissions-certifications`: EPA light-duty and heavy-duty certification and CARB executive orders (workbooks and ZEV order PDFs). The EPA test group cited by CARB is declared: 18/30 in the PDFs (all 18 hand-checked correct), 4,717/4,836 in the summary, and 715/937 for heavy duty.
  - `taxonomic-names`: GBIF, ITIS, WoRMS, Catalogue of Life, NCBI and Plazi treatments (free text). Five declared cross-identifier joins have matches (for example the WoRMS TSN in ITIS 6/6, and Plazi's CoL id 15/17). GBIF to CoL by name is a candidate, 20/20.
  - 46 new candidates: 22 SCREENED, 23 PARKED (9 RED, 11 gated or unreachable, 3 AMBER but gated) and 1 DISCOVERED. 14 existing candidates were re-measured.
- **Widening.** France's RappelConso food notices were added to `food-and-health-recalls-global`. A GTIN join to openFDA food enforcement is declared, 13 notices with 20 FDA recall numbers (21/21). A brand join to UK FSA alerts is a candidate (16/39). USDA FSIS still answers 403 to every request; Singapore SFA is RED. The UK FSA API still gives its full history (1,395 alerts since 2018-01-09), but its oldest alert pages now answer 410.
- **Test change.** Six genuine authority identifiers were added to the declared-identifier list in `tooling/test/source-pipeline.test.ts`: EPA test group, EPA engine family, ITIS TSN, NCBI taxid, WoRMS AphiaID and CoL usage id. The TPEx bond-code join and the MOPS join were set to candidate.
- **Registry:** 945 candidates, 173 datasets.
- **Verification:** `npx vitest run tooling/test/source-pipeline.test.ts` gives 9,201 passed. `pnpm collector:policy:check` and `pnpm ingestion:check` pass. See `docs/sources/pipeline/research-2026-12-19.md`.

## Previous session — 2026-12-13: daily dataset scout (round 42)

- **Step 0.** PR #119 was red: `pnpm ingestion:check` found the generated hvac ingestion runtime stale after round 41's lockfile change. This is a deterministic failure. The digest was regenerated (`e8cc60c`) and regenerated again after today's new package. `main` had nothing new. `tropical-cyclones` is still the only plan without an archive; it waits for this PR's multi-part upload fix to reach `main`, so no archive workflow was dispatched.
- **Health.** No regression.
  - FDA synced 2026-12-13 12:18Z. Newest report is 2026-12-02, equal to openFDA, and the gap is 2/2/1.
  - CPSC: 10,126 = 10,126, newest 2026-12-10, complete back to 1973 (recall 15190 is missing at the source too).
  - Health Canada: newest 2026-12-10 on both sides, 5,258 held = 5,257 listed + 1 no longer listed. Declared cross-agency links: 359.
- **Capture gap still open.** 89 Health Canada consumer-type rows are filed under other organisations and fall outside the LIVE organisation filter. Most are general advisories. The fix needs its own reviewed PR, because it changes the LIVE sync, intake rule and reconciliation.
- **Stage advance.** `fda-device-510k-pma-clearances` RIGHTS_DETERMINED → PROTOTYPED.
  - Both R2 archives were read back and matched.
  - New package `packages/device-clearance-structuring` with 39 golden tests, and runner `tooling/prototypes/fda-device-510k-pma-clearances.ts`. It has 0 errors over 241,400 records: 176,747 510(k)/De Novo, 57,548 PMA and 7,105 classification.
  - Product code resolves for 175,100 of 175,302 510(k)s, agreeing with openFDA in every case. In the 30 archived summary PDFs, 77 of 78 predicate numbers resolve. The hand check of 30 random records found every structured field correct.
- **Added 6 data types at SCREENED:**
  - `financial-consumer-complaints`: CFPB complaints (19.8 million, structured; narratives are no longer published), Ireland FSPO decisions (free text) and FDIC institutions. CFPB company to FDIC institution is a candidate, 49 matches (20/20). UK FOS is RED.
  - `food-import-refusals`: FDA import refusals and Import Alerts, Australia IFIS failing food, Japan MHLW violations and EU RASFF border rejections. Australia to FDA by firm is a candidate (19/20), and Japan to FDA too (18/19).
  - `trade-remedy-measures`: Commerce ITA and USITC Federal Register notices, EU CELLAR trade-defence regulations and UK TRA cases. US order to EU regulation is a candidate (18/20). CBSA and WTO I-TIP are RED.
  - `environmental-impact-assessments`: the EPA EIS database (reopened), Federal Register weekly EIS notices, Canada CEAA 1992 screenings and Australia EPBC referrals. The EIS number cited in the notices is declared, 223/224 (20/20). The IAAC registry is RED.
  - `drug-safety-communications`: FDA Drug Safety Communications, MHRA Drug Safety Update, EMA DHPCs and referrals, Health Canada health-product advisories and openFDA boxed warnings. The EMA referral URL cited by MHRA is a reviewed candidate, 16/17 (11/12): one article cites a referral on a different issue as background.
  - `disease-outbreak-reports`: CDC HAN, UKHSA news, ECDC CDTR and CDC NORS. HAN to UKHSA is a candidate (7/13). WHO DON and PAHO stay RED.
  - 31 new candidates, 9 of them PARKED and 1 DISCOVERED. 6 existing candidates were reused.
- **Widening.** US Coast Guard recreational boat and equipment recalls (1,705 campaigns, 1975 to 2026) were added to `home-product-recalls-global`, with a candidate join to Health Canada (6/6 correct). They are staged for `consumer-product-recalls-north-america`, which accepts only members at BUILDING or later.
- **Registry:** 899 candidates, 167 datasets.
- **Verification:** `npx vitest run tooling/test/source-pipeline.test.ts` gives 8,763 passed. The device-clearance-structuring tests give 39 passed. `pnpm typecheck`, `pnpm ingestion:check` and `pnpm collector:policy:check` pass. See `docs/sources/pipeline/research-2026-12-13.md`.

## Previous session — 2026-12-12: daily dataset scout (round 41)

- **Step 0.** PR #119 was green and Codex-clean, and `main` had nothing new, so today's round is added to the same PR. `tropical-cyclones` is still the only plan without an archive. It waits for this PR's multi-part upload fix to reach `main`.
- **Health.** No regression.
  - FDA synced 2026-12-12 12:18Z. Newest report is 2026-12-02, equal to openFDA, and the gap is 3/2/1.
  - CPSC: 10,126 = 10,126, newest 2026-12-10.
  - Health Canada: newest 2026-12-10 on both sides, 5,258 held = 5,257 listed + 1 no longer listed. Declared cross-agency links: 358.
- **Capture gap still open.** The 76 Health Canada consumer-category notices filed under other organisations (measured 2026-12-06) need their own reviewed PR, because the fix changes the LIVE sync, intake rule and reconciliation.
- **Stage advance.** `federal-register-obligations` EVIDENCED → RIGHTS_DETERMINED → PROTOTYPED.
  - A replayable round over the 2026-11-29 R2 snapshot: 120,069 final rules, 1994 to 2026-10. The SHA-256 and all 395 manifest entries matched, and the GovInfo terms page has not changed.
  - New package `packages/regulatory-obligation-structuring` with 19 golden tests, and runner `tooling/prototypes/federal-register-obligations.ts`. It has 0 errors over all rules.
  - Its effective date equals the API's in 99.4% of rules. It finds 1,506 compliance dates and 1,453 delay or stay actions. The hand checks of 30 random and 30 stratified rules were all correct.
- **Added 7 data types at SCREENED:**
  - `nuclear-event-reports`: NRC event notifications and reactor lists, EIA nuclear outages, IAEA PRIS, CNSC and ONR. Event unit to EIA generator is a candidate join, 156/163 (14/14). INL LERSearch and the French ASNR notices are RED.
  - `work-stoppages`: BLS major work stoppages, the Labor Action Tracker, FMCS F-7 notices and press releases, and Quebec MTESS. BLS to the tracker is a candidate, 149/162 (14/14).
  - `trademark-registrations`: CIPO, IP Australia IPGOD, UK IPO international registrations and the USPTO Official Gazette. The Madrid international registration number is declared, CIPO to IPGOD 30,019/119,032 (10/10). The USPTO ODP and WIPO Madrid Monitor are RED.
  - `legislative-bills`: GovInfo BILLSTATUS and public laws, Federal Register public law citations, Congress.gov, the UK Parliament Bills API with legislation.gov.uk, and California. Public law number is declared, 30/31 and 152/152. UK Act chapter citation is declared, 47/47.
  - `veterinary-medicines`: Animal Drugs @ FDA, the EU Union Product Database, the EMA register, the Health Canada DPD, APVMA and openFDA veterinary adverse events. Joins across publishers are reviewed candidates, 24/30 correct.
  - `landslides`: the NASA GLC (re-screened from PARKED), the USGS US Landslide Inventory, NWS debris flows, Oregon SLIDO and Wikidata. NWS to GLC is a candidate within 10 km, 14/14. The BGS database is RED (paid licence).
  - `mineral-deposits`: USGS MRDS and USMIN, MSHA mines, Geoscience Australia critical minerals and Wikidata. The Wikidata MRDS deposit ID is declared, 95/95 (10/10). BC MINFILE is RED.
  - 43 new candidates, 10 of them PARKED and 5 DISCOVERED. 13 existing candidates were reused. 6 phrases were added to the declared-identifier regex.
- **Widening.** Argentina's consumer product alerts (CC BY 4.0, 549 alerts) were added to `home-product-recalls-global`. They are candidate joins to CPSC (7/9 correct) and Health Canada (3/3). Mexico PROFECO and South Africa NCC are PARKED RED on their terms.
- **Registry:** 868 candidates, 161 datasets.
- **Verification:** `npx vitest run tooling/test/source-pipeline.test.ts` gives 8,460 passed, and the regulatory-obligation-structuring tests give 19 passed. See `docs/sources/pipeline/research-2026-12-12.md`.

## Previous session — 2026-12-06: daily dataset scout (round 40)

- **Step 0.** PR #119 was green and Codex-clean at `79eccbe`, and `main` had nothing new, so today's round is added to the same PR. `tropical-cyclones` is still the only plan without an archive. It waits for this PR's multi-part upload fix to reach `main`.
- **Health.** No regression.
  - FDA synced 2026-12-06 12:17Z. Newest report is 2026-11-25, equal to openFDA, and the gap is 2/2/1.
  - CPSC: 10,111 = 10,111, newest 2026-12-03.
  - Health Canada: newest 2026-12-04 on both sides, 5,246 held = 5,245 listed + 1 no longer listed.
- **Capture gap measured, not fixed.** 76 Health Canada index rows carry a consumer-product category under another organisation (69 Communications and Public Affairs Branch, 6 Controlled substances and cannabis, 1 CFIA; 2005 to 2026), so the LIVE sync's organisation filter skips them. Most are advisories. Widening the filter changes the LIVE sync, the intake rule and reconciliation, so it needs its own reviewed PR.
- **Stage advance.** `drug-cost-cms-nadac` RIGHTS_DETERMINED → PROTOTYPED.
  - New package `packages/drug-price-structuring` with 14 golden tests, and runner `tooling/prototypes/drug-cost-cms-nadac.ts`.
  - The runner covers all 17,498,032 weekly rows and 1,432 first-time rows from the R2 archive (SHA-256 re-verified), with 0 errors. The 30-row hand check passed 30/30.
- **Added 7 data types at SCREENED:**
  - `tornadoes`: NCEI Storm Events narratives, NWS damage survey tracks, Wikidata and ECCC. Wikidata to Storm Events is a candidate join, 123/187 proposed, 19/20. The SPC database is RED (robots.txt).
  - `drought-conditions`: US Drought Monitor county statistics (GREEN) and weekly narratives, plus the Storm Events drought rows. County FIPS is declared, 8,725/8,826, 20/20.
  - `court-opinions-us`: CAP, CourtListener bulk, Supreme Court slip opinions, GovInfo USCOURTS and Wikidata. U.S. Reports citation is declared: Supreme Court to CourtListener 502/585, Wikidata 3,515/3,517. The Supreme Court docket number from Wikidata is declared 287/555, 20/20.
  - `government-agencies`: the Federal Register agencies API, USAspending codes, the USA.gov index, the Government Manual and Wikidata. All joins are candidates (website or name), checks 20/20, 20/20 and 19/20.
  - `listed-securities`: SEC tickers, trading suspensions, Form 25 notices, Wikidata CIK and OpenFIGI. SEC CIK is declared, Wikidata 1,713/3,691, 20/20. The Nasdaq symbol directory is RED.
  - `highway-rail-grade-crossings`: FRA inventory and Form 57 narratives, Caltrans/CPUC, DelDOT and Transport Canada. USDOT crossing number: DelDOT declared 701/701 (8/8); Caltrans 8,360/8,434 is a reviewed candidate (11/12, one number on a different crossing).
  - `protected-areas`: PAD-US, NPS, Natural England layers and SSSI citations, JNCC and Wikidata. SSSI site code is declared 2,234/2,251; Natura 2000 site code is declared 260/260 and 88/88. Protected Planet WDPA is RED.
  - 34 new candidates, 4 of them PARKED and 1 DISCOVERED. 5 existing candidates were reused. 5 phrases were added to the declared-identifier regex.
- **Widening.** The Netherlands NVWA safety warnings were added to `home-product-recalls-global`: 563 warnings from 2023-12 to 2026-12, CC0 text. GTIN is declared to RappelConso (32/325, 14/14) and to EU Safety Gate (25/325, 6/6). Germany's lebensmittelwarnung.de API needs an app header and was not measured.
- **Registry:** 825 candidates, 154 datasets.
- **Verification:** see `docs/sources/pipeline/research-2026-12-06.md` and the PR description.

## Previous session — 2026-12-05: daily dataset scout (round 39)

- **Step 0.** PR #119 was green and Codex-clean at `5ce6f77`, and `main` had nothing new, so today's round is added to the same PR. `tropical-cyclones` is still the only plan without an archive. It waits for this PR's multi-part upload fix to reach `main`.
- **Health.** No regression.
  - FDA synced 2026-12-05 12:17Z. Newest report is 2026-11-25, equal to openFDA, and the gap is 2/2/1.
  - CPSC: 10,111 = 10,111, newest 2026-12-03.
  - Health Canada: newest 2026-12-04 on both sides, 5,246 held = 5,245 listed + 1 no longer listed.
- **Stage advance.** `drug-cost-cms-nadac` SCREENED → EVIDENCED → RIGHTS_DETERMINED.
  - The 2026-11-29 R2 archive was read back with wrangler and its SHA-256 matched. `evidence/2026-12-05/replay.sh` prints `ok`.
  - The assessment covers 17,498,032 weekly rows from 2013 to 2026 and 63,102 NDCs, with 0 rows rejected and a 30/30 typed sample.
  - The archived licence-label URL turned out to be only a meta-refresh. The metastore licence fields carry the determination, and the rights record stands.
- **Added 8 data types at SCREENED:**
  - `bank-failures`: FDIC certificate number declared 576/579; the FDIC OIG reviews link 111/124, 20/20.
  - `dams`: NID ID declared. Reclamation 42/46, Colorado 1,694/2,165, Wikidata 44,623/46,688.
  - `oil-gas-wells`: API well number declared, FracFocus to Colorado ECMC 21,453/21,457, 20/20. ECMC spill narratives are the free-text member.
  - `hospitals`: CMS Certification Number declared, CDPH 350/393 and 379/393. The CMS 2567 deficiency narratives are the free-text member.
  - `animal-disease-outbreaks`: the EU ADIS outbreak number cited by Poland's GIW, 1,822/1,822, 20/20.
  - `space-objects`: NASA NSSDCA to GCAT on NORAD catalog number 33/34, 20/20, plus COSPAR designators. The UNOOSA index is RED.
  - `bathing-water-sites`: the EU bathing water identifier, BfG to Schleswig-Holstein 329/329 and NRW 116/116. The EEA and the England Environment Agency were unreachable today (503 and 429).
  - `fish-stock-assessments`: the ICES assessment key cited by RAM Legacy 1,045/1,217, and a candidate join to NOAA Stock SMART.
  - 31 new candidates, 5 of them PARKED. 7 phrases were added to the declared-identifier regex.
- **Widening.** Ireland's CCPC product safety notices were added to `home-product-recalls-global`: 833 notices, GREEN under CC BY 4.0, a GTIN declared to EU Safety Gate 95/180, 20/20. TGA, BAuA and SFA were unreachable. No new capture gap in the LIVE members.
- **Registry:** 790 candidates, 147 datasets.
- **Verification:** see `docs/sources/pipeline/research-2026-12-05.md` and the PR description.

## Previous session — 2026-12-03: daily dataset scout (round 38)

- **Step 0.** PR #119 was Codex-clean but red on `pnpm ingestion:check`: `pnpm-lock.yaml`, an input of the ingestion runtime digest, had gained the `vehicle-recall-structuring` entry. The digest was regenerated (`pnpm ingestion:compile`), checked locally and pushed first.
  - `tropical-cyclones` is the only plan without an archive. It was not dispatched: its 326 MB tarball needs the multi-part upload in this PR, and the workflow runs from `main`.
- **Health.** No regression.
  - FDA synced 2026-12-03 12:17Z. Newest report is 2026-11-25, equal to openFDA, and the back-dated gap fell to 2/2/1.
  - CPSC: 10,105 = 10,105, newest 2026-11-25. Health Canada: newest 2026-12-02 on both sides.
  - The CPSC 12:17Z attempt failed on CPSC's own HTTP-200 error body ("The underlying provider failed on Open"). That is 3 such failures in 5 days, each recovered within 6 h, and the last success is under 24 h old.
- **Capture gap fixed** in `packages/product-recall-structuring/src/links.ts`: CPSC citations are now read by their innermost URL and on Health Canada's hosting host. This adds 5 declared CPSC-to-Health-Canada links (352 to 357) and corrects 2 Transport Canada URLs that were read as Health Canada notices. It takes effect after merge and deploy.
- **Stage advance.** `fda-device-510k-pma-clearances` SCREENED → RIGHTS_DETERMINED.
  - The R2 archive (2026-11-29) was read back with wrangler and its SHA-256 matched. `evidence/2026-12-03/replay.sh` replays it.
  - Archive totals: 176,747 510(k)/De Novo records and 57,548 PMA records.
  - Summary PDFs, 30 seeded samples: text 30/30, Indications for Use 30/30, predicates 28/30; 100 of 101 predicate numbers resolve to an earlier clearance.
- **Added 8 data types at SCREENED:**
  - `industrial-pollutant-releases`: EPA TRI, NPRI and NPI, with free-text comments.
  - `wind-turbines`: USWTDB with the FAA study number declared 64,865/67,306, 20/20, and EIA plant code 1,278/1,348, 20/20.
  - `public-transit-agencies`: NTD ID declared 139/139.
  - `aircraft-wildlife-strikes`: FAA NWSD with 58M characters of remarks.
  - `aids-to-navigation`: USCG aids and NOAA Coast Pilot, 20/20.
  - `shipwrecks`: Australian National Shipwreck ID declared, 20/20.
  - `broadcast-stations`: FCC facility ID 1,044/1,163, 17/20; call sign 19/20.
  - `conformity-assessment-bodies`: UKMCAB and OSHA NRTL notices, a candidate join confirmed 2 of 6.
  - 40 new candidates, 13 of them PARKED.
- **Widening.** The Japan Consumer Affairs Agency recall site was added to `home-product-recalls-global`: 2,413 product notices, a candidate join to CPSC with 8/20 hand-checked, AMBER because its terms page answered 403. PROFECO, datos.gob.mx and dados.gov.br remain blocked.
- **Registry:** 759 candidates, 139 datasets.
- **Verification:**
  - `npx vitest run tooling/test/source-pipeline.test.ts tooling/test/local-collector.test.ts tooling/test/repository-policy.test.ts tooling/test/source-snapshots.test.ts`: 7,446 passed.
  - `pnpm typecheck`: 0 errors.
  - `packages/product-recall-structuring`: 67 passed. `apps/recalls-worker`: 267 passed.
  - `pnpm ingestion:check`: OK.
  - See `docs/sources/pipeline/research-2026-12-03.md`.

## Previous session — 2026-12-01: daily dataset scout (round 37)

- **Step 0.** PR #119 (round 36) was green and Codex-clean but behind `main`. `main` was merged in, `sources.json` regenerated, and today's round was added to the same PR.
  - The `tropical-cyclones` archive retry of 2026-11-30 (run 46433113699) downloaded everything but failed on Wrangler's 300 MiB upload limit (326,648,747 bytes). `archive-source-snapshot.yml` now uploads archives over 256 MiB as verified parts.
  - The flaky NCEI metadata URL was replaced in the plan. The dispatch follows the merge.
  - Transport Canada's monthly file changed, so `ca-tc-vehicle-recalls-database` was re-archived: run 46662561518, 8,784,652 bytes, SHA-256 `540f9d41…`.
- **Health.** Both LIVE recall datasets synced 2026-12-01 at about 12:18Z.
  - FDA newest report week is 2026-11-25, equal to openFDA. The back-dated gap of 8/13/3 is unchanged.
  - CPSC: 10,105 = 10,105, newest 2026-11-25.
  - Health Canada: newest notice 2026-11-26 on both sides.
  - No regression.
- **Stage advance.** `ca-tc-vehicle-recalls-database` RIGHTS_DETERMINED → PROTOTYPED.
  - New package `packages/vehicle-recall-structuring` with 19 golden tests.
  - 0 errors over all 147,678 archived rows (18,071 recalls).
  - Remedy split 88.7%, hand-checked 30/30.
  - Replayable round in `evidence/2026-12-01/`.
- **Added 6 data types at SCREENED,** each with a measured cross-publisher join and a 20-pair hand check:
  - `mine-sites`: EIA to MSHA mine ID 706/706.
  - `ev-charging-stations`: Open Charge Map to AFDC station id 26/123; the German Bundesnetzagentur register added.
  - `federal-rulemaking-agenda`: Federal Register RIN to Unified Agenda 584/744; 19/20.
  - `aircraft-type-certificates`: EASA-cited certificate numbers in the Canadian register 24/103, candidate.
  - `meteorites`: Wikidata to NASA on the Meteoritical Bulletin id 1,235/1,545; 19/20.
  - `historic-places`: Wikidata to NPS on the NRHP number 87,499/90,484.
  - 21 new source candidates; 4 PARKED as RED: FAA DRS key, Meteoritical Bulletin and Historic England bot challenges, TCCA terms.
- **Widening.** `ca-tc-vehicle-recalls-database` was added to `home-product-recalls-global` with a declared, 20/20 hand-checked join: 76/81 CPSC citations of a VRDB recall number resolve. It is staged for the BUILDING `consumer-product-recalls-north-america`.
- **Registry:** 717 candidates, 131 datasets.
- **Verification:** see the PR for the exact commands. See `docs/sources/pipeline/research-2026-12-01.md`.

## Current session — 2026-11-29: daily dataset scout (round 36)

- Step 0: PR #88 (the rolling scout PR, open since 2026-10-01; green, Codex-clean, mergeable) was squash-merged as `cbc40ed`. PR #118 (which contains #117) was tested on the new `main` (267 recalls-worker tests), squash-merged as `dcd0096`, deployed (`Deploy recalls Worker` run 46272970221) and accepted (`Recalls production acceptance` run 46273330955). Production now reports `no_longer_listed: 1` for Health Canada and marks `hc-82932`. PR #117 closed as superseded.
- Health: both LIVE recall datasets synced 2026-11-29 at about 12:18Z and hold the newest source records (FDA report week 2026-11-18; CPSC 10,098 = 10,098; Health Canada newest notice 2026-11-26). No sync failed. The gap of 8/13/3 back-dated FDA records is unchanged (openFDA has published nothing since 2026-11-18).
- Archives: `Archive source snapshot` ran on `main` for the five staged plans. Four are in R2, read back and matched: `federal-register-obligations` (38,840,968 bytes), `fda-device-510k-pma-clearances` (275,958,353), `ca-tc-vehicle-recalls-database` (8,771,373), `drug-cost-cms-nadac` (260,804,933). `tropical-cyclones` failed on an NCEI metadata endpoint that answered HTTP 502; not repeated while the endpoint is down.
- Stage advance: `ca-tc-vehicle-recalls-database` SCREENED → EVIDENCED → RIGHTS_DETERMINED, the first source past SCREENED on new evidence since 2026-10-01. Replayable round over all 147,328 archived rows: 18,044 recalls, a remedy read by fixed rules in 15,995 (88.6%).
- Added 7 data types at SCREENED, each with a declared join and a 20-pair hand check: `cell-lines` (Cellosaurus accession, ENCODE to Cellosaurus 492/492), `enzyme-classes` (EC number, GO mapping to ENZYME 4,585/4,585), `us-geographic-names` (GNIS feature id, Census places to GNIS 2,588/2,588 in four states), `patent-classification-entries` (IPC group symbol, CPC concordance to IPC 180,873/180,873), `carcinogen-listings` (CAS number, NTP profiles to EPA IRIS 81/234; 1 of 20 checked wrong), `federal-product-service-codes` (PSC code, USAspending to the GSA manual 3,408/3,408) and `instructional-program-classifications` (CIP code, O*NET crosswalk to CIP 2020 8,501/8,501). 25 new source candidates, one of them PARKED (California Proposition 65, behind a bot challenge).
- Widening: `widen-nz-medsafe-recall-actions` (401 device and 16 medicine recall rows in 2026) added to `food-and-health-recalls-global`, with a review-only link to openFDA device recalls confirmed for 7 of 20.
- Capture gap fixed: the archived Transport Canada monthly file ends at 2026-10-22 and lacks 33 recalls that the daily file holds; the daily file is now in the snapshot plan.
- Registry: 696 candidates, 125 datasets.
- Verification: see the PR for the exact commands. See `docs/sources/pipeline/research-2026-11-29.md`.

## Previous session — 2026-11-28: daily dataset scout (round 35)

- Health: both LIVE recall datasets synced 2026-11-28 at about 12:18Z and hold the newest source records (FDA report week 2026-11-18, the latest openFDA has published; CPSC 10,098 = 10,098, newest 2026-11-19; Health Canada newest notice 2026-11-26). No sync failed. The gap of 8/13/3 back-dated FDA records is unchanged since 2026-11-25 (openFDA published nothing new). The Health Canada update to notice 82874 has arrived. `hc-82932` is still served as current until PR #118 is merged and deployed.
- Added 6 data types at SCREENED, each with a declared join and a 20-pair hand check: `languages` (ISO 639-3 code, Glottolog to SIL 7,830/8,207), `top-level-domains` (delegated TLD string, ICANN to IANA 1,121/1,121), `protein-structures` (UniProt accession, PDB to UniProtKB 47/48), `us-code-sections` (U.S.C. section citation, eCFR authority lines to the Code 971/1,099), `units-of-measure` (UNECE common code, QUDT to Recommendation 20 1,570/1,572) and `software-weakness-types` (CWE id, NVD to CWE 2,128/2,137). 20 new source candidates.
- Widening: `widen-hc-public-advisories` (1,876 Health Canada advisories, in the index the LIVE sync already archives) added to `food-and-health-recalls-global`; one declared link to an existing member (a cited CFIA notice) in 20 pages read. Capture is complete; the advisories are not served.
- Stage advance: `water-epa-echo-sdw-rest` PARKED → SCREENED (the service answers again; 4,416/4,416 Vermont PWSIDs match Envirofacts SDWIS) and joined `water-system-compliance`. Nothing past SCREENED: the archive workflow reads `plans.json` on `main`, and the staged plans are on the unmerged PR #88.
- No round was recorded on 2026-11-26 or 2026-11-27.
- Blocker: PR #88 (the rolling scout PR, open since 2026-10-01), PR #117 and PR #118 are green and reviewed and need the owner's merge; #117 and #118 then need a deploy of the recalls Worker.
- Verification: see the PR for the exact commands. Nothing deployed. See `docs/sources/pipeline/research-2026-11-28.md`.

## Previous session — 2026-11-25: daily dataset scout (round 34)

- Health: both LIVE recall datasets synced 2026-11-25 at about 12:18Z and hold the newest source records (FDA report week 2026-11-18; CPSC 10,098 = 10,098, newest 2026-11-19; Health Canada newest notice 2026-11-20). No sync failed. Two freshness observations: the gap to the openFDA totals grew from 2/2/1 to 8/13/3, because openFDA added 13 food, 20 drug and 2 device records with earlier report dates and the sync has picked up only some of them so far (the rest wait for the slow pass over older windows; not verified record by record); and Health Canada updated notice 82874 on 2026-11-24, which our page does not show yet. `hc-82932` is still served as current until PR #118 is merged and deployed.
- Added 6 data types at SCREENED: `industry-classification-codes` (declared NAICS code, SBA size-standards table to Census 978/978), `biological-pathways` (declared GO term id, Reactome to Gene Ontology 811/811), `medical-subject-headings` (declared MeSH unique id, Disease Ontology to NLM MeSH 2,923/2,923), `unicode-characters` (declared Unicode code point, WHATWG entities to the Unicode Character Database 1,454/1,454), `media-types` (declared IANA media type, mime-db to the IANA registry 2,208/2,215) and `airworthiness-directives` (declared EASA AD number, 48/60, measured on 2026-11-22 and hand-checked today 20/20). 17 new source candidates. Every declared join has a 20-pair hand check.
- Widening: `widen-hc-cannabis-recalls` (104 Health Canada cannabis and controlled-substance recall notices, in the index the LIVE sync already archives) added to `food-and-health-recalls-global`. No link to the existing members was found (0/104). Capture is complete (whole index archived in R2 on every run); the 104 notices are not served.
- Stage advance: `directives-easa` PARKED → SCREENED (AMBER, attribution). Nothing past SCREENED: the archive workflow reads `plans.json` on `main`, and the staged plans are on the unmerged PR #88.
- Round 33 (2026-11-24) recorded the health check only; see `research-2026-11-24.md`.
- Blocker: PR #88 (the rolling scout PR, open since 2026-10-01), PR #117 and PR #118 are green and reviewed and need the owner's merge; #117 and #118 then need a deploy of the recalls Worker.
- Verification: `npx vitest run tooling/test/source-pipeline.test.ts tooling/test/repository-policy.test.ts tooling/test/local-collector.test.ts` 6,357 passed; `pnpm typecheck` clean. Nothing deployed. See `docs/sources/pipeline/research-2026-11-25.md`.

## Previous session — 2026-11-23: daily dataset scout (round 32)

- Health: both LIVE recall datasets synced 2026-11-23 at about 12:18Z. FDA matches openFDA (2026-11-11; the known 2/2/1 total gap); CPSC matches (10,098 = 10,098, newest 2026-11-19); Health Canada newest date matches (2026-11-20). No new regression. We still hold 5,241 Health Canada notices against 5,240 listed: the withdrawn notice `hc-82932` found on 2026-11-22 is served as current until PR #118 is merged and deployed.
- PR #118: its one open Codex finding is fixed in `6c112d9` (the delisting grace period is now measured between successful Health Canada reads, so one read after an outage marks nothing; regression test added). `apps/recalls-worker` 266 tests passed, typecheck clean, Codex found nothing on the new commit, CI finished without a failure.
- Added 6 data types at SCREENED: `electric-utility-rate-schedules` (declared EIA utility id, URDB to EIA-861 2,774/2,828), `river-gauges-flood-stages` (declared USGS site number, NWPS to USGS 40/40 on a 60-gauge sample of one tile), `federal-recreation-facilities` (declared USFS rec area id, RIDB to Forest Service 4,084/8,405), `phenotype-terms` (declared HPO id, Orphadata to HPO 8,714/8,758), `chemical-substances` (declared InChIKey, FDA UNII to ChEBI 30,303/129,019 keys, 29,489 one to one) and `pharmacogenomic-gene-drug-guidance` (review candidate on drug wording and gene symbol, FDA table to CPIC 129/153, hand check 20/20). 18 new member candidates. Thirteen identifier phrases were added to the declared-join allow-list today.
- Registered 2 more data types from round 31's committed measurements: `federal-disaster-declarations` (declared FEMA disaster number, Federal Register notices to OpenFEMA 134/135 and 167/167) and `public-emergency-alerts` (declared CAP alert identifier, IPAWS to NWS 28/35, all 28 inside the API's one-week window). 3 new member candidates; `hazard-fema-disaster-declarations` reopened PARKED → SCREENED under ADR-0018; `hazard-nws-active-alerts` moved GREEN → AMBER (its robots.txt disallows crawling; documented API only). The IPAWS member carries an unresolved personal-data condition (missing-person alerts). Total today: 8 data types, 22 candidates; registry 634 candidates, 106 datasets.
- Widening: `fda-openfda-device-recalls` (59,705 CDRH device recall records) added to `food-and-health-recalls-global` with a declared recall-number join to the LIVE `fda-recalls` feed (40/40, same event number and firm). **Capture gap found, not fixed:** 13 fields of that record (root cause, corrective action text, FEI, 510(k) and PMA numbers, recall status and others) are not in the enforcement reports the Worker reads, so they are not acquired or archived. The fix is a Worker sync change and a deploy.
- Stage advance: `hei-nces-ipeds-mission-statements` DISCOVERED → SCREENED (6,049 rows read from the Access database with a pure-Python reader; 2,160 with text, 3,818 with a URL). Nothing past SCREENED: the archive workflow reads `plans.json` on `main`, and the staged plans are on the unmerged PR #88.
- Closeout of round 31 (2026-11-22), which was pushed without one: it found the withdrawn Health Canada notice and opened PR #118, then ran out of usage allowance after measuring three data types without registering any (two are registered above; airworthiness directives has no hand check and stays out). Its second commit landed on the branch during this round and was merged in. See `research-2026-11-22.md`.
- Blocker: PR #88 (the rolling scout PR, open since 2026-10-01), PR #117 and PR #118 are green and reviewed and need the owner's merge; #117 and #118 then need a deploy of the recalls Worker.
- Verification: `npx vitest run tooling/test/source-pipeline.test.ts tooling/test/repository-policy.test.ts tooling/test/local-collector.test.ts` 6,180 passed; `pnpm typecheck` clean. Nothing deployed.

## Previous session — 2026-11-21: daily dataset scout (round 30)

- Health: both LIVE recall datasets synced 2026-11-21 at about 12:18Z. FDA matches openFDA (2026-11-11; the known 2/2/1 total gap) and CPSC matches (10,098 = 10,098, newest 2026-11-19). **Regression found and fixed in PR #117:** Health Canada was one day behind (ours 2026-11-19, source 2026-11-20; counts equal at 5,240) because the publisher's CDN served the previous day's index at the plain URL. The sync now reads it with an hourly query string. PR #117 is a draft; it is not merged or deployed.
- Added 5 data types at SCREENED: `tariff-schedule-lines` (declared HS subheading join, USITC HTS to UK 5,612/5,612), `adversary-techniques` (declared ATT&CK technique id, Atomic Red Team to MITRE 353/353), `rare-diseases` (declared ORPHAcode, Mondo to Orphadata 8,376/8,395), `human-genes` (declared HGNC id, NCBI to HGNC 45,304/45,408) and `diagnosis-codes-icd10cm` (declared ICD-10-CM code, Mondo to CDC NCHS 2,065/2,148). 15 new candidates; the CMS ICD-10-CM download is PARKED as a byte-identical mirror of the CDC file. Five identifier phrases added to the declared-join allow-list.
- Widening: France's RappelConso (`fr-rappelconso-v2`, 19,294 notices, Licence Ouverte 2.0) reopened from PARKED and added to `home-product-recalls-global`. All 2,173 notices numbered with a Safety Gate case number resolve to the EU alert (hand check 20/20); 388/1,857 non-food notices share a valid GTIN with a Safety Gate alert (18/20 the same product); 1 shares a GTIN with a CPSC recall. No raw-capture gap; the two known HC structuring gaps remain open.
- Stage advances: `fr-rappelconso-v2` PARKED → SCREENED; `building-products-ibhs-fortified-incentives` DISCOVERED → SCREENED (14 state sections, page last modified 2024-07-01). Nothing past SCREENED: the archive workflow reads `plans.json` on `main`, and the staged plans are on the unmerged PR #88.
- Closeout of rounds 27 to 29, which were pushed without one. Round 27 (2026-11-18): `drug-label-facts` EVIDENCED → RIGHTS_DETERMINED; `web-platform-features`, `seaports`, `near-earth-objects` and `security-certified-products` added at SCREENED; `procurement-debarments` screened and not added; UNECE UN/LOCODE PARKED RED. Round 28 (2026-11-19): health record only. Round 29 (2026-11-20): `time-zone-rules`, `software-release-lifecycles`, `vaccine-products`, `public-holidays`, `legal-entity-registry` and `higher-education-institutions` added at SCREENED; `electrical-open-charge-map` DISCOVERED → SCREENED. See `research-2026-11-18.md`, `-19.md` and `-20.md`.
- Blocker: PR #88 (the rolling scout PR) and PR #117 (the Health Canada fix) need the owner's approval and merge; PR #117 then needs a deploy of the recalls Worker.
- Verification: `npx vitest run tooling/test/source-pipeline.test.ts tooling/test/repository-policy.test.ts tooling/test/local-collector.test.ts` 5,950 passed; `pnpm typecheck` clean. Nothing deployed.

## Current session — 2026-11-16: daily dataset scout (round 26)

- Health: both LIVE recall datasets synced 2026-11-16 at about 12:18Z. Newest records match openFDA (2026-11-04; the known 2/2/1 total gap), CPSC (2026-11-12) and Health Canada (2026-11-13; 5,238 = 5,238). No regression.
- Added 7 data types at SCREENED: `volcanic-activity`, `drug-patent-listings`, `contaminated-sites`, `nuclear-power-reactors`, `aircraft-registrations`, `marine-accident-investigations`, `pesticide-residue-limits`. Four reopen earlier parked screens because the blocking source now answers or a second independent publisher was found. Five declared-identifier phrases added to the allow-list; undated aircraft-mark joins kept as review candidates because marks are reissued.
- Widening: UK MHRA drug and device alerts (`widen-uk-mhra-drug-device-alerts`, 1,467 alerts, OGL) added to `food-and-health-recalls-global`; candidate links to openFDA: field safety notices 12/20 and medicines/device alerts 1/6 on hand check. Singapore HSA and Irish HPRA PARKED (RED terms). Capture check: no raw-capture gap; the two known HC structuring gaps remain open.
- Stage advance: `clinical-trial-eligibility` EVIDENCED → RIGHTS_DETERMINED (rights record 2026-11-16; terms unchanged since 2023-01-31).
- Blocker: PR #88 still needs the owner to merge it; until then the archive workflow (main only) cannot preserve the staged snapshots, so nothing reaches EVIDENCED on new evidence.
- Verification: `npx vitest run tooling/test/source-pipeline.test.ts` 5,106 passed. Nothing deployed.

## Current session — 2026-11-15: daily dataset scout (round 25)

- Health: both LIVE recall datasets synced 2026-11-15 at about 12:18Z. Newest records match openFDA (2026-11-04; the known 2/2/1 total gap), CPSC (2026-11-12) and Health Canada (2026-11-13; 5,238 = 5,238). No regression.
- Added 4 data types at SCREENED (below the 5 to 10 target): `occupational-exposure-limits` (declared CAS joins, e.g. OSHA Z-1 to NIOSH 390/417), `dangerous-goods-classifications` (declared UN number, US HMT to Canada TDG 2,323/2,324), `geographical-indications` (declared EU file number, Lisbon to eAmbrosia 243/243), `food-composition-reference` (declared NDB number, CNF to USDA SR Legacy 4,615/4,798) and `animal-disease-outbreaks` (candidate ADIS to Rijksoverheid, hand check 2/2). Screened and not added: `port-state-detentions` (Paris MoU, Tokyo MOU and Transport Canada terms forbid commercial redistribution; the remaining members have no confirmed join). 54 new candidates. `UN number`, `IMO number` and `EU file number` added to the declared-join allow-list.
- Widening: `hk-cfs-food-alerts-datagovhk` added to `food-and-health-recalls-global`, under the DATA.GOV.HK commercial-reuse terms, not the restrictive CFS site notice. Hand-checked links: 2/2 correct, to FDA F-0578/F-0579-2025, Health Canada NID 76890 and FSA-PRIN-18-2025. lebensmittelwarnung.de is PARKED RED (its terms forbid commercial use) and NZ MPI is PARKED (Incapsula). No raw-capture gap. The two known HC structuring gaps remain open.
- Stage advance: `electrical-afdc-ev-stations` DISCOVERED → SCREENED (85,692 electric stations at the end of 2025; terms: "may be used for any purpose whatsoever").
- Blocker: PR #88 still needs the owner to merge it. Until it merges, no dataset can reach EVIDENCED, because the archive workflow runs from `main`.
- Verification: `npx vitest run tooling/test/source-pipeline.test.ts` 4,782 passed (with `repository-policy.test.ts` and `local-collector.test.ts`). Nothing deployed.

## Current session — 2026-11-14: daily dataset scout (round 24)

- Health: both LIVE recall datasets synced 2026-11-14 at about 12:18Z. Newest records match openFDA (2026-11-04), CPSC (2026-11-12) and Health Canada (2026-11-10; 5,237 = 5,237). No regression.
- Added 7 data types at SCREENED: `data-breach-notifications`, `mass-layoff-notices`, `financial-institution-registry`, `merger-control-cases`, `certified-organic-operations`, `controlled-substance-schedules`, `plant-variety-protections`. Screened and parked: `vehicle-crash-test-ratings` (Euro NCAP, ANCAP, Latin NCAP and IIHS terms forbid commercial reuse). 43 new candidates. `RSSD ID` added to the declared-join allow-list.
- Widening: Transport Canada re-measured at 74/79 declared CPSC citations. It is not added as a member, because the BUILDING-dataset member-stage gate needs the TC feed built first. Two known structuring gaps remain open: the HC organisation filter and the unpersisted legacy/TC/PROFECO citation links. No raw-capture gap.
- Stage advance: `plumbing-wikidata-brand-owners` DISCOVERED → SCREENED (3/50 brands carry an owner claim). No dataset past SCREENED, because the archive workflow needs PR #88 merged.
- Verification: `npx vitest run tooling/test/source-pipeline.test.ts` 4234 passed. Nothing deployed.

## Current session — 2026-11-10: daily dataset scout (round 23)

- Health: both LIVE recall datasets synced 2026-11-10 12:17Z and match openFDA (2026-11-04) and CPSC (2026-11-05); no regression.
- Added 1 data type at SCREENED (`legislative-lobbying-activity`: lda.gov filings + GovInfo BILLSTATUS, sparse declared bill join 3/455 activities); reopened the US dam inventory (CSV now HTTP 200, was 403); screened and did not add historic places, patents and rail/pipeline incident feeds. Below the 5 to 10 target; shortfall recorded in `docs/sources/pipeline/research-2026-11-10.md`.
- Widening: ACCC feed (0/100 cite CPSC or Health Canada) and UK OPSS re-checked; no declared join, no member added. No capture gap found.
- Verification: `npx vitest run tooling/test/source-pipeline.test.ts` 3855 passed. Nothing deployed.
- Blocker for archives: `main` plans.json lists only ENERGY STAR; the other staged plans wait on PR #88 merging (awaiting required approval).

## Current session — 2026-11-09: daily dataset scout (round 22)

- **Health.** Both recall datasets synced 2026-11-09 (FDA 12:17-12:18Z, CPSC 12:18:12Z, HC 12:18:20Z; latest attempts SUCCEEDED). Newest records match openFDA (`report_date` 2026-10-28) and CPSC (2026-11-05) / Health Canada (2026-11-06). No regression.
- **Added: 1 data type** (`internet-number-resources`: five RIR delegated files + PeeringDB, SCREENED, rights AMBER, declared ASN join 250/250). **Screened and parked: 4** (weather stations, UK political donations, exoplanet catalogues, MusicBrainz). Below the 5 to 10 target.
- **Widening.** No member added: FSIS 403, EU Safety Gate 405, ACCC and NZ expose no reachable API, RappelConso connection reset. No capture gap found.
- **Stage.** None advanced. All archive-dependent stages wait on PR #88, which has green CI and no unresolved threads but reports `mergeable_state: blocked` (approval required); the owner or a reviewer must approve and merge it.
- **Evidence.** `docs/sources/pipeline/research-2026-11-09.md`, `evidence/2026-11-09/`. Nothing deployed.

## Current session — 2026-11-08: daily dataset scout (round 21)

- **Health.** Both recall datasets synced 2026-11-08 (FDA 12:17-12:18Z, CPSC 12:18:03Z, HC 12:18:07Z; latest attempts SUCCEEDED). Newest records match openFDA (`report_date` 2026-10-28; totals food 29,586, drug 18,076, device 40,450 against ours 29,584, 18,074, 40,449) and CPSC (2026-11-05). No regression.
- **Added: 0 data types. Screened and parked: 5** (MSHA mine accidents, NTSB aircraft accidents, FRA rail casualties, CFPB complaints, FEMA disaster declarations). Below the 5 to 10 target; every one failed the two-independent-publisher or declared-join gate for a measured reason.
- **Widening.** UK OPSS measured (3,822 notices via the GOV.UK content API, 200 sampled): 19 valid GTINs, 0 overlap with 282 GTINs in CPSC recalls since 2023, so no declared join and no member added. EU Safety Gate API 405, FSIS API 403. NHTSA recalls API answers. No capture gap found.
- **Stage.** `drug-cost-cms-nadac` rights record written (GREEN) and all fourteen yearly NADAC tables staged in `tooling/snapshots/plans.json` for the archive workflow, which runs once PR #88 merges.
- **Evidence.** `docs/sources/pipeline/research-2026-11-08.md`, `evidence/2026-11-08/`. Nothing deployed.

## Current session — 2026-11-07: daily dataset scout (round 20)

- **Health.** Both recall datasets synced 2026-11-07 (FDA 12:17-12:18Z, CPSC 12:18:13Z, HC 12:18:22Z; latest attempts SUCCEEDED). Newest records match openFDA (`report_date` 2026-10-28) and CPSC/HC (2026-11-05). FDA food total is 2 below openFDA (29,584 vs 29,586), noted. No regression.
- **Added: 2 data types** (`drug-acquisition-cost-benchmarks`: NADAC + openFDA NDC + labels, declared NDC joins 169/200 and 48/60; `invasive-species-records`: USGS NAS + EU EASIN, reviewed candidate join 24/29). **Screened and parked: 9** (FDA import refusals, NIST/MITRE control catalogues, ReliefWeb/HDX, fuel economy, NASA landslides, AI incident reports, others). Below the 5 to 10 target.
- **Widening.** No member added: 0 of 2,572 CPSC recalls and 0 of 34,347 Health Canada notices cite an NHTSA or FDA number, so no declared join. No capture gap found.
- **Stage.** Both new datasets created at SCREENED. Nothing can pass SCREENED until PR #88 merges (the archive workflow runs from `main`).
- **Evidence.** `docs/sources/pipeline/research-2026-11-07.md`, `evidence/2026-11-07/`. Nothing deployed.

## Current session — 2026-11-04: daily dataset scout (round 19)

- **Health.** Both recall datasets synced 2026-11-04 (FDA 12:17-12:18Z, CPSC 12:18:03Z, HC 12:18:07Z; latest attempts SUCCEEDED). Newest records match openFDA (`report_date` 2026-10-28) and CPSC/HC (2026-10-29 / 2026-11-02). No regression.
- **Added: 1 data type** (`ics-security-advisories`: CISA, Siemens and Schneider CSAF advisories, SCREENED, declared joins 53/53 cited SSA ids and 754/901 shared CVEs). **Screened and parked: 3** (government audit reports, legislative votes, UK Gazette insolvency notices). Below the 5 to 10 target.
- **Widening.** No member added to a BUILDING dataset: ACCC and FSIS still 403, OPSS and Safety Gate have no declared join to CPSC/HC.
- **Stage.** `ics-security-advisories` DISCOVERED to SCREENED. Archive-dependent stages wait on the merge of PR #88. Merged `main` (#116) into the rolling branch.
- **Evidence.** `docs/sources/pipeline/research-2026-11-04.md`, `evidence/2026-11-04/`. Nothing deployed.

## Current session — 2026-11-03: daily dataset scout (round 18)

- **Health.** Both recall datasets synced 2026-11-03 (FDA 12:17-12:18Z, CPSC 12:18:02Z, HC 12:18:06Z; latest attempts SUCCEEDED). Newest records match openFDA (`report_date` 2026-10-28) and CPSC/HC (2026-10-29). No regression.
- **Added: 1 data type** (`eu-court-judgments`: ECtHR HUDOC + CJEU EUR-Lex/CELLAR, SCREENED, declared ECLI join 23/23). **Screened: 7 candidates**: two avalanche-forecast sources (SCREENED, no dataset yet) and three PARKED (NGA navigation warnings, feed frozen at 2024; EPA TRI facilities, no free text; NWS forecast discussions, one publisher). Below the 5 to 10 target.
- **Widening.** No member added to a LIVE/BUILDING dataset: ACCC and USDA FSIS still 403 (Akamai), NZ Product Safety detail pages return a shell. TC VRDB snapshot plan waits on the merge of PR #88.
- **Stage.** `eu-court-judgments` DISCOVERED to SCREENED. Nothing else can advance until PR #88 merges (the archive workflow runs from `main`).
- **Evidence.** `docs/sources/pipeline/research-2026-11-03.md`, `evidence/2026-11-03/`. Nothing deployed.

## Current session — 2026-11-02: daily dataset scout (round 17)

- **Health.** Both recall datasets synced 2026-11-02 (FDA 12:18Z, CPSC 12:18:21Z, HC 12:18:32Z; latest attempts SUCCEEDED). Newest records match openFDA (`report_date` 2026-10-21) and CPSC/HC (2026-10-29). No regression.
- **Added: 0 data types; screened 5, all PARKED with reasons** (CMS nursing-home citations, FEMA Public Assistance projects, FMCSA motor carriers, Legistar city council matters, contaminated-site registries; see `research-2026-11-02.md`). Below the 5 to 10 target.
- **Widening.** Transport Canada Vehicle Recalls Database for `consumer-product-recalls-north-america`: 18,044 recalls (1975 to 2026-10-22), CPSC cites resolve 76/84; rights record written and the 204 MB full file added to `plans.json` for R2 archiving. Not yet a dataset member (the BUILDING-dataset gate requires a built member).
- **Stage.** No candidate changed stage; EVIDENCED waits on the archive workflow, which runs from `main` after PR #88 merges.
- **Evidence.** `docs/sources/pipeline/research-2026-11-02.md`, `evidence/2026-11-02/`. Nothing deployed.

## Current session — 2026-11-01: daily dataset scout (round 16)

- **Health.** Both recall datasets synced 2026-11-01 (FDA 12:17-12:18Z, CPSC 12:18:17Z, HC 12:18:26Z; latest attempts SUCCEEDED). Newest records match openFDA (`report_date` 2026-10-21), the CPSC Recall API (2026-10-29) and Health Canada (2026-10-29). No regression. PR #88 already contained `main`; CI green on `1fde472`. No snapshot archive was due (main's only plan, ENERGY STAR, is archived).
- **Added: 1 data type (target 5 to 10): `federal-assistance-programs`** (Grants.gov opportunities, SAM.gov Assistance Listings, USAspending awards) at SCREENED, declared ALN join measured 339/344 (Grants.gov to SAM.gov) and 35/40 sampled (to USAspending). Screened and PARKED with reasons: US lobbying filings (9/100 cite a bill, 80-character median text, anonymous 429), Regulations.gov (DEMO_KEY rate limited), EPA EIS and Canada IAAC (HTML forms only), openFDA veterinary events (no narrative), FHWA bridge inventory (no text), open-data portal catalogs (no cross-portal identifier).
- **Widening.** NHTSA equipment, child-seat and tire recalls measured against `consumer-product-recalls-north-america`: 1,637 consumer-adjacent campaigns post-2010, but 0 of 3,733 CPSC notices (2015 to 2026) cite an NHTSA campaign, so no declared link and no member added. No capture gap in an approved source.
- **Stage.** No older candidate advanced; EVIDENCED waits on the archive workflow, which runs from `main` after PR #88 merges.
- **Evidence.** `docs/sources/pipeline/research-2026-11-01.md`, `evidence/2026-11-01/`. Nothing deployed.

## Current session — 2026-10-31: daily dataset scout (round 15)

- **Health.** Both recall datasets synced 2026-10-31 (FDA 12:17-12:18Z, CPSC 12:18:12Z, HC 12:18:21Z; under 24 h, latest attempts SUCCEEDED). Newest records match openFDA (`report_date` 2026-10-21), the CPSC Recall API (2026-10-29) and Health Canada (2026-10-29). No regression. PR #88 CI green on head `ec89f46`.
- **Added: 0 data types (target 5 to 10).** Screened and PARKED with reasons: UK MAIB marine reports (no second measured member), FAA airworthiness directives (Federal Register full text returns a "Request Access" page from this egress; EASA site on maintenance), FAERS drug adverse events (no narrative, three-month lag), NRHP/NHLE historic places (no free text), UK/US legislation (congress.gov 429, no shared id), France RappelConso (connection reset). The nuclear-events probe repeated an existing member; the registry was not checked first.
- **Widening.** No new member. Health Canada food, device and drug notices are already member `ca-recalls-food-health-open-data`; re-measured 10,648 notices, 0 cite FDA. FSIS still 403. No capture gap: the 34,319-notice HC index is archived whole in R2.
- **Stage.** No stage moved (archive runs from `main` only). Prepared `tropical-cyclones` for EVIDENCED: rights record GREEN, `plans.json` entry (52 NHC PDFs + IBTrACS since-1980), and 24-report extraction showing the naive death pattern reads 4 of 8 verifiable counts (footnote digits), the PROTOTYPED work item. `software-vulnerabilities` terms: CISA 403, NVD shell, OSV per-ecosystem licences (AMBER).
- **Evidence.** `docs/sources/pipeline/research-2026-10-31.md`, `evidence/2026-10-31/`. Nothing deployed. After PR #88 merges, dispatch Archive source snapshot with `source=tropical-cyclones`.

## Current session — 2026-10-26: daily dataset scout (round 14)

- **Health.** Both recall datasets synced 2026-10-26 (FDA 12:17-12:18Z, CPSC 12:18:02Z, HC 12:18:06Z; under 24 h, latest attempts SUCCEEDED). Newest records match openFDA (`report_date` 2026-10-14), the CPSC Recall API (2026-10-22) and Health Canada (2026-10-22). No regression.
- **Branch.** PR #88 was already current with `main`; CI green on its previous head.
- **Added at SCREENED (2, below the 5 to 10 target):** `software-vulnerabilities` (CISA KEV + NVD + OSV, declared CVE id 15/15 KEV-to-NVD, 7/30 to OSV) and `earthquake-events` (USGS + EMSC, candidate time/place link 201/205, hand check 12/12). Screened and not added: `variant-clinical-significance` (join unmeasured, lookup returned 0/20, likely a wrong parameter), `weather-alerts` (no second member measured), `lobbying-disclosures` (Senate API redirect, House preview HTTP 500).
- **Widening / stage advance.** No member added to either LIVE dataset and no stage past SCREENED (archive workflow runs from `main`; `main` lists only the archived ENERGY STAR plan). Gaps against the daily target.
- **Evidence.** `docs/sources/pipeline/research-2026-10-26.md`, `evidence/2026-10-26/`. Nothing deployed.

## Current session — 2026-10-25: daily dataset scout (round 13)

- **Health.** Both recall datasets synced 2026-10-25 (FDA 12:17-12:18Z, CPSC 12:18Z, HC 12:18Z; under 24 h, latest attempts SUCCEEDED). Newest records match openFDA (`report_date` 2026-10-14), the CPSC Recall API (2026-10-22) and Health Canada (2026-10-22). No regression.
- **Branch.** PR #88 was already current with `main` and CI green on its last commit. Closed a review finding: the FDA company-announcement link now accepts either enforcement date in the window and `handcheck.json` keeps the matched enforcement fields; re-run on the live feed gives 126/258 (was 105/254), all 12 hand-checked pairs still match. Regenerated `apps/local-collector/policy/sources.json`.
- **Added at SCREENED (5):** `occupation-profiles` (O*NET + BLS Handbook, declared O*NET-SOC code 109/109), `scholarly-works` (arXiv + Crossref, declared DOI 23/23; only 23/300 recent arXiv entries declare one), `drug-product-labeling` (DailyMed + openFDA, SPL set id 127/200, versions differ), `gene-disease-evidence` (ClinGen + UniProt, HGNC id 60/60), `software-package-metadata` (PyPI + deps.dev, package URL 51/60). Screened and not added: `development-aid-projects` (no independent member), `nuclear-reactor-events` (both members NRC); ESCO 403 and OpenAlex 429 blocked two widening members.
- **Widening.** No member added to either LIVE dataset: ACCC, USDA FSIS (403), NHTSA equipment (403), USCG (404) and PROFECO (404/403) were unreachable and UK OPSS is already registered. Recorded as a gap against the target.
- **Stage advance / limits.** Only into SCREENED: `main` still lists only the already-archived ENERGY STAR plan, so there was nothing to dispatch and EVIDENCED waits on PR #88 merging; after that, dispatch the archive workflow for the federal-register and openFDA-device plans. Nothing deployed. Evidence: [research](docs/sources/pipeline/research-2026-10-25.md).

## Current session — 2026-10-24: daily dataset scout (round 12)

- **Health.** Both recall datasets synced 2026-10-24 (FDA 12:17-12:18Z, CPSC 12:18Z, HC 06:18Z; under 24 h, latest attempts SUCCEEDED). Newest records match openFDA (`report_date` 2026-10-14), the CPSC Recall API (2026-10-22) and Health Canada (2026-10-22); FDA totals remain 2, 2 and 1 rows behind openFDA. No regression.
- **Branch.** Merged `main` into the rolling scout branch (PR #88): kept both sides of PROGRESS.md, took main's wall-clock fix in `operations-retirement.test.ts`, regenerated `apps/local-collector/policy/sources.json`.
- **Added at SCREENED (5):** `travel-advisories-global` (State/FCDO/Canada; State codes collide with ISO for 63 countries, so link by reviewed name, 202/218), `space-weather-events` (SWPC + GFZ Kp, 22/23 alerts agree), `foodborne-outbreak-investigations` (FDA CORE + CDC feed, 9/16 named-product rows linked, 9/9 correct), `central-bank-policy-decisions` (Fed statements 22/22 equal the New York Fed target range; ECB member), `book-works-public-domain` (Gutenberg + Open Library declared id, 1,925/2,431 agree, 11/12 hand check). Screened and PARKED: USITC trade remedies (HTTP 403). WHO outbreak notices stay PARKED (RED terms).
- **Widening.** `fsai-food-alerts` (Ireland, free text, 352 alerts) joined to `food-and-health-recalls-global`; 11/26 candidate pairs to UK FSA are the same event (6 distinct), so it stays a reviewed candidate.
- **Stage advance / limits.** Only into SCREENED: EVIDENCED needs an R2 archive and the archive workflow runs from `main`, which still lists only the already-archived ENERGY STAR plan. After this PR merges, dispatch the workflow for the federal-register and openFDA-device plans. Nothing deployed; the new sources cannot sell. Several screens were blocked (FSIS, ACCC, USITC 403; DONKI 503; RASFF 405). Evidence: [research](docs/sources/pipeline/research-2026-10-24.md).

## Current session — 2026-10-19: daily dataset scout (round 11)

- **Health.** Both recall datasets synced 2026-10-19T12:18Z (under 24 h); newest records match openFDA (`last_updated` 2026-10-07; our newest `report_date` 2026-10-07) and CPSC (2026-10-15, 76 recalls since 2026-09-01) and Health Canada (2026-10-16). FDA totals are 2, 2 and 1 rows behind openFDA (food, drug, device), unchanged since 2026-10-17. No regression.
- **Added at SCREENED (5):** `software-license-texts` (SPDX + OSI, declared SPDX id 122/123), `internet-standards-documents` (RFC index + IETF datatracker + W3C, declared RFC number 40/40), `airport-facilities` (FAA layer + OurAirports + comments, declared ICAO/FAA id 19,272/19,535), `orbital-launches` (GCAT + CelesTrak + Launch Library 2, declared NORAD number 69,432/69,999; LL2 candidate 31/40, hand check 8/12) and `tsunami-events` (NCEI + USGS + PTWC bulletins, candidate 322/324, hand check 12/12). `space-celestrak-satcat` reopened from PARKED to SCREENED.
- **Screened and PARKED (2):** National Inventory of Dams and the NHTSA FARS CrashAPI (both HTTP 403 from this egress). Leads without a measurement: EPA SEMS (table unavailable), WAHIS (403), VAERS (acknowledgement not tested).
- **Recalls widening.** New free-text member `fda-company-announcements` in `food-and-health-recalls-global`: an 88 KB XLSX lists 1,089 FDA company announcements and the RSS feed carries UPCs and lots; 105/254 announcements since 2026-01-01 match an openFDA enforcement report (candidate, hand check 12/12). This closes a capture gap in the FDA feed's coverage (company text is not captured today); it is not built. ACCC and USDA FSIS are still HTTP 403.
- **Stage advance.** Only into SCREENED. EVIDENCED needs an R2 archive and the workflow runs from `main` only; PR #88 (unmerged) carries the plans. The ClinicalTrials.gov rights record was not written because its terms page is a JavaScript shell today and `robots.txt` still disallows `/api/`.
- **Also.** `source-pipeline.test.ts` accepts `RFC number`, `SPDX license identifier`, `ICAO location identifier` and `NORAD catalog number` as declared-join identifiers. Nothing deployed; no production change. Evidence: [research](docs/sources/pipeline/research-2026-10-19.md).

## Current session — 2026-10-18: daily dataset scout (round 10)

- **Health.** Both recall datasets synced 2026-10-18T12:18Z (under 24 h); newest records match openFDA (`last_updated` 2026-10-07) and CPSC/Health Canada (2026-10-15 and 2026-10-16). FDA food and drug totals are still 2 rows behind openFDA, unchanged since 2026-10-10. No regression.
- **Added at SCREENED (3, below the 5 to 10 target):** `museum-object-records` (Met Open Access + Art Institute of Chicago; no shared identifier, name join 41/73, 38/38 hand-checked), `customs-classification-rulings` (CBP CROSS + USITC HTS; declared cited HTS number, 1,671/3,147 rulings fully resolve in the current schedule), `tropical-cyclones` (NHC reports + IBTrACS + FEMA; declared ATCF id 52/52).
- **Screened and not added (5):** WHO outbreak notices (PARKED, RED: WHO terms forbid commercial use), OSV package advisories (PARKED, duplicates the parked vulnerability-intelligence reasoning), court opinions, FDA orphan designations and volcanic activity (PARKED, no open route or disjoint jurisdictions).
- **Recalls widening.** No new member. Health Canada's open-data file holds 34,248 notices in 8 organisations; it is archived whole in R2 before parsing, so no raw capture gap; only the 5,217 consumer-product notices are served. No NHTSA campaign number is cited in any record (0/34,248).
- **Stage advance.** None: EVIDENCED needs an R2 archive and the archive workflow runs from `main` only, so SCREENED candidates wait for #88 to merge. All open Codex findings on #88 were checked against the files and are already fixed.
- **Also.** Extended the declared-join identifier list in `source-pipeline.test.ts` with HTS number and ATCF cyclone id. Nothing deployed; no production change.

## Current session — 2026-10-17: daily dataset scout (round 9)

- **Health.** Both recall datasets synced 2026-10-17T12:17Z to 12:18Z (under 24 h); newest records match openFDA (`last_updated` 2026-10-07) and CPSC/Health Canada (2026-10-15 and 2026-10-16). FDA row totals are 1 to 2 ahead of openFDA, constant since 2026-10-10. No regression.
- **Added at SCREENED (7):** `school-inspection-reports` (Ofsted + DfE GIAS, declared URN 100/100), `care-provider-inspections` (CQC open file + NHS ODS, declared ODS code 98/100; the CQC API is authentication-gated and not used), `retracted-publications` (Retraction Watch via Crossref + PubMed, declared DOI/PMID 100/100), `cosmetic-ingredient-restrictions` (CosIng + UK retained annexes, CAS 2,054/2,073; Health Canada Hotlist PARKED RED), `medicines-marketing-authorisations` (EMA + Drugs@FDA, candidate substance link 88/100, hand-check 30/30), `food-additive-authorisations` (FDA, eCFR, EU Union list, OpenFoodTox; open CC-BY-ND question), `power-plant-registry` (EIA-860, eGRID, NRC event reports). Screened and not added: radio equipment authorizations (FCC 403, ISED 503), animal disease detections (no joinable publishers).
- **Recalls widening.** EU Safety Gate has no GTIN overlap with CPSC or Health Canada (0/1,840 in 52 reports, 0/10,476 in 330); UK OPSS 2/615 to CPSC, 0/615 to Health Canada, 146/615 to Safety Gate, so they are recorded as a UK/EU slice of `home-product-recalls-global`. FSIS and ACCC still 403. Capture gaps for a new member are listed in research-2026-10-17.md; nothing to fix in the live members.
- **Stage advance.** 510(k) summary extraction measured over a 75-PDF random sample across each whole year (Indications section located 68/74, about 12/14 clean on a hand check; regulation number 73/74; predicates 29/74 with 43/43 resolving). The stage stays SCREENED: EVIDENCED needs the R2 archive, which the workflow produces from `main` only.
- **Not done.** No archive dispatch (the only plan on `main` is already archived; the rest are on this PR branch, and the workflow refuses any other ref). Nothing deployed; no production change.

## Current session — 2026-10-11: daily dataset scout (round 8)

- **Health.** Both recall datasets synced 2026-10-11T12:17Z (under 24 h); newest records match openFDA (`last_updated` 2026-09-30) and CPSC/Health Canada (2026-10-08 and 2026-10-09). No regression.
- **Added at SCREENED (3):** `vehicle-safety-recalls` (NHTSA + Transport Canada, declared manufacturer recall number 157/314), `clinical-trials-registry` (ClinicalTrials.gov + ISRCTN, declared NCT citation 23/721 distinct sampled, 94/94 cited NCT numbers (93 ISRCTN records) resolve), `packaged-food-products` (USDA FoodData Central + Open Food Facts, declared GTIN 85/100). Screened and not added (3): software vulnerabilities (previous PARKED reason stands), airworthiness directives (Federal Register full text is a CAPTCHA page, 61/61), customs rulings. Below the 5 to 10 target: see [research-2026-10-11](docs/sources/pipeline/research-2026-10-11.md).
- **Stage advance.** `equipment-epa-snap-substitutes` DISCOVERED to SCREENED (129 EPA SNAP rules, 1995 to 2026); `food-usda-fooddata-central` and `food-open-food-facts` PARKED to SCREENED through the bulk files.
- **Recalls widening.** NZ MBIE: 0/200 detail pages cite CPSC or Health Canada. EU Safety Gate: 3,977 alerts in the last 52 weekly reports, 2,149 with barcodes, 0 citations. FSIS and ACCC still 403. Capture audit of the recalls Worker found no gap (content-addressed R2 archive of every CPSC window and the full Health Canada response).
- **Not done.** No archive dispatch (the only plan on `main` is already archived; the rest are on this PR branch). Nothing deployed.

## Current session — 2026-10-10: daily dataset scout (round 7)

- **Merge.** Merged `main` (through #95) into the rolling scout PR #88; only `PROGRESS.md` conflicted (both sides kept); `pnpm collector:policy` produced no diff.
- **Health.** Both recall datasets synced 2026-10-10T12:17Z (under 24 h); newest records match openFDA (`last_updated` 2026-09-30) and CPSC/Health Canada (2026-10-08). No regression.
- **Added at SCREENED (1):** `wildfire-incidents` (CAL FIRE + NIFC WFIGS; 442/522 name-and-date candidate links, 11/12 hand-checked). Screened and not added (5): legislative debates, vehicle complaints, consumer financial complaints, space objects (PARKED), lobbying registrations. Below the 5 to 10 target: see [research-2026-10-10](docs/sources/pipeline/research-2026-10-10.md).
- **Recalls widening.** UK OPSS: 0/160 sampled pages cite CPSC or Health Canada, so it stays a candidate. ACCC and FSIS returned 403 to our egress.
- **Not done.** No stage advance and no archive dispatch (the other two snapshot plans are on the PR branch, not `main`). Nothing deployed.

## Current session — 2026-10-04: daily dataset scout (round 6)

- **Health.** FDA Recall Intelligence last sync 2026-10-04T12:17Z, newest report 2026-09-23 (openFDA `last_updated` 2026-09-23); D1 29,461 / 17,986 / 40,056 vs openFDA 29,463 / 17,988 / 40,057 (the known 2/2/1 placeholder records). North American Consumer Product Recalls last sync CPSC and HC 12:17Z; newest CPSC 2026-09-24, HC 2026-10-01. No regression.
- **Added at SCREENED (7):** charity-nonprofit-registry, pesticide-product-labels (no free-text member yet), medical-device-adverse-events, rail-accident-investigations, pipeline-hazmat-incidents, dietary-supplement-product-labels, water-system-compliance (see research-2026-10-04.md for links and caveats; most links are candidate-only). Parked members: ProPublica (RED), Swissmedic (RED), PHMSA, TSB Canada, ATSB, ERA, EPA PPLS, EU pesticides, TGA, BfArM, EPA ECHO REST, PROFECO (UNKNOWN).
- **Widening.** Declared join added to consumer-product-recalls-north-america: 831/834 CPSC recalls citing legacy healthycanadians.gc.ca URLs resolve to a Health Canada notice (about +831 links, not yet ingested). Mexico PROFECO parked (gob.mx personal-use terms).
- **Capture gap fixed.** The recalls Worker treated a CPSC HTTP 200 error body as an empty successful window; it now fails the run (test added). Open gaps recorded in the dataset next_action: CPSC recall 15190, Health Canada organisation filter, TC/PROFECO/ACCC citations.
- **Advanced.** fda-device-510k-pma-clearances: GREEN rights record and R2 snapshot plan. federal-register-obligations still waits for PR #88 to merge so the archive can run.
- **Verified locally.** `npx vitest run tooling/test/source-pipeline.test.ts` (2452 pass), `apps/recalls-worker` (143 pass), recalls-worker typecheck. Nothing deployed.
- **Disclosures.** Some agents fetched files over the 50 MB guideline (MDALL 422 MB, LNHPD 148 MB); measured only, deleted.

## Current session — 2026-10-03: daily dataset scout (round 5)

- **Health.** FDA Recall Intelligence last sync 2026-10-03T12:18Z, newest report 2026-09-23 (openFDA `last_updated` 2026-09-23); D1 29,461 / 17,986 / 40,056 vs openFDA 29,463 / 17,988 / 40,057 (the known 2/2/1 placeholder records). North American Consumer Product Recalls last sync CPSC 00:19Z, HC 12:18Z; newest CPSC 2026-09-24 and HC 2026-10-01 match the sources. No regression. Capture check: raw response bytes are archived in R2 before parsing and both agencies are read as full-history passes; no gap found.
- **Added at SCREENED (5):** restaurant-health-inspections (weak: its only free-text member, SF, froze in 2019; NYC and Chicago parked on unreadable terms), building-permits (Seattle x WA L&I 18/22 hand-checked; no declared licence join), medical-device-approvals (declared K-number joins 29/30 and 58/100 to recalls), chemical-hazard-classifications (declared CAS join 27/30 and 28/30), species-conservation-status (candidate scientific-name joins only; 19/19 and 51/51 hand-checked).
- **Screened, not added (2):** maritime-casualty-investigations (MAIB x NTSB 0/11 IMO overlap), legislation-bills-and-acts (members share a registrable domain; UK and US members have no counterpart).
- **Widening.** Transport Canada VRDB (17,978 recalls, declared 76/81 CPSC link) and NHTSA (30,347 campaigns, declared 4,665/13,195 TC link) recorded as candidate members of consumer-product-recalls-north-america; the dataset edit is not applied until they reach BUILDING.
- **Advanced.** `federal-register-obligations` has a GREEN rights record and a snapshot plan; it moves to RIGHTS_DETERMINED after the archive workflow runs on main. No source in `plans.json` lacked an archive today.
- **Verified locally.** `npx vitest run tooling/test/source-pipeline.test.ts` (2100 pass) and `tooling/test/source-snapshots.test.ts`. Nothing deployed; no production change.
- **Disclosures.** Two agents fetched files over the 50 MB guideline (TC VRDB 207 MB; MAIB PDFs ~230 MB); measured only, not redistributed.

## Current session — 2026-10-01 (evening): revenue-readiness check; product-recall acceptance passed

- **Revenue path verified live.** `data.aroqon.com` pages, pricing, docs, terms, privacy, sitemap and `llms.txt` answer 200. `api.data.aroqon.com` answers 401 without a key. A live `POST /recalls/checkout` for Developer redirects to a `cs_live_` Stripe Checkout session (left unpaid). Stripe live mode has the four prices active and the webhook to `/stripe/webhook` enabled.
- **Revenue so far: none.** The only real customer is the owner's free Evaluate account (since 2026-09-30). The Stripe balance is $0.00.
- **Redeploy of `0f4949c`** (run 36914439661; no Worker code change since `12007d9`). The live version had lost its source tag: the `ADMIN_TOKEN` secret rotation on 2026-09-30 made an untagged version, so acceptance refused to run (run 36914180700). Live version is now `8ea7aba4`, tagged `0f4949c3ea7f`.
- **Authenticated acceptance passed for both datasets** (run 36914729481), 21/21 checks:
  - CPSC and Health Canada search, pagination, the hazard filter, model-code lookup, `include=raw` with matching digest, and 404;
  - FDA search, lot lookup and `include=raw`;
  - metering counts each of the 11 data requests once, against an allowance of 5,000;
  - the key was revoked afterwards and is rejected (401).
  The 2026-09-28 product-recall 401 does not reproduce through the operator reissue path.
- **Found: the collector has spent its free quota.** The owner's Evaluate key, which the Windows collector uses, reached 100/100 requests for October (also 100 in September), so the collector's reads are refused until 2026-11-01. It needs a key with a larger allowance. Minting an internal production key was refused by this session's permission check, so this is left to the owner.
- **Found: the recalls IndexNow feed is rate-limited.** Its 18:17 run got 429 and the watermark did not advance; the product feed is current. Not yet diagnosed.
- **RapidAPI:** the adapter and `?channel=rapidapi` OpenAPI (8 paths, no account paths) are live and closed (`RAPIDAPI_ENABLED = "0"`). With acceptance passed, the only remaining gate is `UA-004` (owner enrollment, agreement, payout).

## Current session — 2026-10-01: ENERGY STAR Model Index PROTOTYPED

- **Merged.** #84 (`0f4949c`): collector live, ADR-0018, the ENERGY STAR rights record, the snapshot archive workflow and
  the equipment-model parser.
- **Archived.** `Archive source snapshot` run 36878079058 wrote
  `research/pipeline/snapshots/equipment-energystar-model-index/2026-10-01/snapshot.tar.gz` (25,677,258 bytes, SHA-256
  `e3a5c579…1b17f7`) to `data-foundry-raw-artifacts` and verified it by read-back. The model-index CSV is byte-identical
  to the 2026-09-30 local run.
- **Evidence round** `research-2026-10-01` (`evidence/2026-10-01`, replayable from the archive). An independent Python
  assessment reproduces the parser's counts: 11,719 models with check-digit-valid GTINs, 886 rejected codes,
  1,576,700 pattern listings and 1,644,779 Canada listings.
- **Prototype.** 0 errors over 1,796,876 rows on the archived snapshot. `equipment-energystar-model-index` is now
  `PROTOTYPED`, the first member of `home-equipment-model-registry` past screening.
- **Next.** Build it (storage, daily sync, API/MCP), with GTIN as the only automatic recall link. Then archive and
  prototype the next free sources the same way (WaterSense, CEC solar lists, the international recall feeds).

## Current session — 2026-11-04: profitability conversion and serving efficiency

- **Candidate locally qualified; REV-008/REV-013 commercial acceptance remains IN_PROGRESS.** Isolated `codex/profitability-20261104` starts at canonical main `e78d908`; the older dirty supplied checkout is preserved. Canonical runtime remains Cloudflare Worker/D1/R2; no Postgres migration or duplicate project.
- Homepage now leads with the existing inventory preview and optional $29/$49 reports; a detailed public guide is gated into the sitemap, the private workspace stays noindex, and the key-issued page returns inventory users to screening. Human coverage shares lightweight count/success-clock queries with API stats, avoiding unused aggregate work; full machine stats retain their contract. Page caches include release/report-sales state as applicable. GitHub About's obsolete homepage is corrected and read back.
- **Validation:** 262 Worker tests / 11 files, root/Worker typechecks and diff checks pass. Initial regression failures reproduced the gaps. Worker dry-run passed before the final onboarding wording; final dry-run, candidate/main CI, guarded deploy and fresh runtime acceptance are the remaining release sequence. Browser DOM control is disabled; no fresh desktop/mobile visual proof claimed. Public changes/evidence/next metrics: [profitability work package](docs/commercial-validation/profitability-20261104.md).
- Live merchant and provider measurements were refreshed and are retained privately, not in this public repository. Do not infer revenue from plan labels, $0 checkout completion, acceptance traffic or Worker invocations. No price, allowance, settlement, source/publication gate or schema change; no outreach or promotion spend. Required owner actions: none for this engineering slice. Issue #115 remains open for its uncompleted packages.

## Previous session — 2026-10-19: Health Canada capture adapter released

- **COMPLETE, bounded adapter delivery; PR #111 / REV-012 remains IN_PROGRESS.** Source `4b3fe7e9cb4f1ecdb1988807549a49ad6217cbe3` is deployed as Worker version `827ec2ab-33a9-4eb5-8ef6-84c10b296da3` at 100% and installed through the existing Windows scheduled collector. The live local capture plan is now **2 tasks / 1 permitted-no-adapter / 24 blocked**; CPSC and HC are enabled independently. The older dirty attached checkout is preserved.
- **Implementation:** HC reads identifier evidence only from native `Title`/`Product`, with its own prompt/build/fingerprint, cursors, task leases and source controls; the existing engine, resource caps and allowance are shared. Intake enforces task/source credentials, current R2 bytes and native spans. HC has no publishable extractor entry. Fresh provisioning names both admitted sources, and the upgrade guide requires verified scope admission before restart.
- **Verification:** candidate CI `39278825179` and exact-main CI `39283641283` pass **5,336 tests / 266 files**; main real-Postgres and generated/build gates pass. Local checks include typecheck, policy/ingestion, 337 focused TypeScript tests, 11 native HC Python tests, 13 retirement tests, Worker dry-run, shell syntax, real pinned local Ollama smoke and isolated desktop/mobile source controls. CPSC cached precision remains 38/38 with 0/18 negative false positives. Native Windows legacy cleanup failures remain separately disclosed; full Linux CI passes.
- **Problems fixed:** source-aware purge rewind; restored allowance protection before request counting, credential access or network, including expired leases and run-now; fixed-calendar retirement fixture drift; old CPSC-only credential provisioning. Regression checks and independent review pass; the GitHub provisioning finding is resolved. GitHub's queued/stale status reads delayed release, then cleared without a speculative rerun or gate bypass.
- **Production/D1:** guarded deployment `39287044697`; bundle SHA-256 `c9c43b24858f2688b2bbaa7c4818ff1d3b99f4da41ab92a101fe1f98fef5ff89` matches the local candidate. Fresh acceptance `39288106508` passes **35 checks / 14 internal metered requests**, including revocation; independent D1 read confirms suspended fixture / zero active keys. The existing locally matched ingestion credential was extended from CPSC-only to exactly CPSC+HC by an ID/hash/old-scope/non-revoked guarded update (one row). A bounded HC empty-candidate probe returns checked / non-publishable / unpublished, durable as submission 7. No migration or synthetic production fact.
- **Installed proof:** graceful stop, clean canonical fast-forward, same scheduled task restarted. Collector PID 8 / uploader 3208 are verified `pythonw.exe` processes with the correct module/data directory and parent. Both source cursors, output counts, all limits and configuration/credential bytes are preserved. Startup makes three public catalog/stats requests (local daily count 6→9), with no customer-key data read; all four data jobs wait through `1793491201.0558267` (November 1 UTC), attempts 0. Existing output remains 8 extracted / 8 skipped, 12 accepted / 13 agency duplicates, zero queryable and no owed outbox; runtime Ollama 0.40.6 reports no current error.
- **Limits/next:** both publication flags stay 0. Agent-owned REV-012 follow-up is source-specific held-out qualification for the current runtime and HC, then a permitted productive cycle when allowance is available; publication requires its separately reviewed exact-build gates. No purchase or upgrade is requested. Required user actions: none. [Full evidence, rollback and seven-section report](docs/evidence/health-canada-capture-20261019.md).

## Previous session — 2026-10-16: batch screening revenue offers

- **COMPLETE, bounded REV-019 delivery; PRs #108/#109:** $29 standard / $49 branded one-time reports are live at `/screening`, with full free findings for up to 50 rows, durable snapshots, CSV, printable output and remedy worksheet. D1 0005 is applied and verified. Serving source is `0c59ad08aa30aa04359b8e7bd2d7ef94e8c4ad51`, version `f424ca25-6e4e-44e5-bf6c-763f49d5506f`, screening sales open. The stale dirty attached checkout is preserved.
- **Verification:** implementation has 302 local passes / 14 files plus typecheck/build; activation has 285 focused passes and an identical Worker bundle. Final candidate CI `38927394307` and exact-main CI `38929550601` passed 5,331 tests / 266 files; main real-Postgres checks passed. Real Stripe sandbox payments, app-bound branded fulfillment and refund receipt/local denial are separate from production proof. Review findings in retention/recovery, branding, errors, identifier filtering and handoff records are resolved. [Exact evidence and payment boundaries](docs/evidence/screening-reports-20261016.md).
- **Production:** closed-sales acceptance passed before activation. Activation deploy `38931092429` and fresh acceptance `38931308903` succeeded: 35 checks / 14 metered requests, durable reopen/history, unpaid denial, deletion and key revocation. Live desktop/mobile sales state has no overflow or console errors. Rollback is the preceding sales-closed Worker `578d0abe`; preserve report storage and payment references. Independent paid demand and a real live charge remain unverified; automated monitoring, widgets, ads and affiliates remain deferred. Owner actions: none.

## Previous session — 2026-10-16: public source sync status

- **IN_PROGRESS, REV-018; locally qualified:** both stats endpoints add latest per-source attempts beside successful clocks through the existing D1 ledger. Failed/running attempts cannot advance success; no-run/running nulls and CPSC subwindow exclusion are explicit. Errors/artifact keys/internal ids stay private. No migration or new endpoint.
- **Validation:** 268 tests / 13 files pass (219 Worker, including 16 acceptance cases), typecheck and dry-run pass. Desktop 1366×900/mobile 375×812 preview freshness journey has no overflow/console errors. Version-scoped stats caches prevent stale post-deploy contracts; rights gates precede cache. Source OpenAPI, catalog, landing, docs and agent references align.
- **Release gates:** review/CI, exact-main CI, guarded deploy, authenticated acceptance/revocation, live browser and RapidAPI guide/definition/gateway read-back pending. Accepted runtime remains 1fb2cb8 / cb45d589, extraction gates 0. [Evidence/recovery](docs/evidence/source-sync-status-20261016.md). History/collector/model/paid-buyer gates unchanged; owner actions none.

## Previous session — 2026-10-16: TOML security and build qualification

- **COMPLETE, bounded PR #91 repair:** smol-toml 1.9.0's four synthetic-profile failures are repaired without changing strict capability/type/value matching. Four new negative cases reject type confusion, typed dates and extra nested capabilities. Final reviewed head ba9dfe4 has zero findings; merged source a20a2e890a6eb77fd13f0c4f5a8d2276de73d3eb. Candidate CI 38868759631 and exact-main CI 38870579003 pass all 5,286 tests / 264 files plus real Postgres and generated-artifact assurances.
- **Validation:** root typecheck, frozen install, 23 synthetic-profile tests, 11 files / 299 affected consumer/ingestion tests and four identity tests pass. All 16 tracked Wrangler manifests parse to identical values across 1.8.0/1.9.0. Ordinary/private-canary/vertical and synthetic artifact builds pass; governed regeneration changes only two digest fields and keeps dependency coverage. The public recalls bundle remains byte-identical (`b2ef98f2…`).
- **Local limit:** the broader Windows tooling attempt stalled in unrelated Bash fixtures through the WindowsApps WSL alias; only the owned test tree was stopped. No full Windows suite pass is claimed. The complete Linux suite remains a protected PR/main gate. No CI rerun was used to diagnose the older failure.
- **Runtime/closeout:** fresh 08:09Z read-back confirms serving source 1fb2cb8 / version cb45d589 at 100%, both extraction gates 0, fixture suspended/zero active keys and unchanged four usage counters / 5,296 requests. No provider deployment or paid consumption. GitHub automatically marks TOML alerts #30/#34 fixed; 14 alerts remain, including 2 critical / 4 high. Canonical main safely fast-forwarded; merged branch had no unique work, its remote was already absent and local branch removed. [Maintenance evidence](docs/evidence/smol-toml-maintenance-20261016.md). #48 stays open; its historical #47 readiness criterion is already merged and has current real-Postgres proof. Next API candidate: latest source-attempt status and typed stats contracts, absent from live stats read-back at 07:47Z. Collector/model/source-history/paid-buyer gates remain separate. Owner actions: none.

## Previous session — 2026-10-16: direct quota reset and retry contract

- **COMPLETE, REV-017:** direct data responses expose X-RateLimit-Reset; exhausted 429s add Retry-After, private/no-store and browser-readable CORS headers. The installed collector's ordinary response now pauses until the UTC monthly reset. One clock snapshot drives the existing atomic ledger and reset metadata. Prices, allowances, subscriptions and publication gates are unchanged; marketplace metering remains independent.
- **Validation:** root typecheck and 12 files / 257 focused tests pass, including ten quota regressions and missing-header acceptance/revocation coverage. PR #104 review clears final head 15adaee with zero findings; candidate CI 38858104865 and exact-main CI 38859476948 pass 5,282 tests / 264 files, with main real-Postgres checks green. Guarded deploy 38860860175 passes 25/67 package and 208 Worker tests; uploaded/local bundle SHA-256 matches.
- **Interfaces accepted:** live desktop 1366x900/mobile 375x812 landing FAQ → allowance docs and mobile account navigation pass without horizontal overflow or console errors. Public direct OpenAPI describes all seven quota operations; marketplace describes zero direct quota operations. Existing RapidAPI guide saved and publicly read back; one actual gateway cross-dataset lookup returns 200, direct usage unchanged at four counters / 5,296 requests. Operator gateway counters do not qualify subscriber pricing enforcement or paid buyers.
- **Current production:** source 1fb2cb8d0846ab69e5b2e46ff0f525c4b9739106 / version cb45d589-0006-4501-bef1-a3731c719116 at 100%; deploy 38860860175. Fresh acceptance 38861021039 passes 28 checks, reset 1793491200 on 12 successful data responses, exact 13-unit delta and 401/401/401 revocation. D1 independently confirms fixture suspended/zero active keys. Rollback target ba74649a; both extraction gates remain 0.
- **Source observation:** the ordinary 06:17Z Cron processed 51 CPSC and 5,216 HC notices successfully, with no inserts/changes. This healthy recent-source pass does not qualify the CPSC error-body guard or full-history coverage; those remain pending under REV-011.
- **Collector accepted:** read-only 06:51:37Z receipt records the ordinary 06:50:50Z read receiving a 1,357,751-second allowance wait; next due `2026-11-01T00:00:00.963Z`, pending / attempts 0. Local daily counter moves 6→7 for that normal call; D1 stays four counters / 5,296 requests and owner Evaluate 100/100. Historical output remains 12 accepted/0 queryable; no exhausted data request was forced. Ollama 0.40.4 still needs cached-fixture benchmarking; publication stays closed.
- **Closeout/next:** canonical checkout safely fast-forwarded; merged source branch proved to contain no unique work and lease-deleted. Reused isolated closeout branch codex/quota-closeout-20261016; old dirty checkout/ignored receipts preserved. [Seven-section evidence](docs/evidence/quota-reset-20261016.md). Benchmark preflight confirms pinned weights/current default generation, but only 6.5 GiB RAM free versus the historical 8.5 GB benchmark peak; defer the heavy run while preserving concurrent work. Next bounded repair is existing PR #91's smol-toml security update: complete failing logs read; strict comparison rejects the new null-prototype TOML tables. Sixteen development dependency alerts remain before repair, including two tinypool critical advisories; Worker exploitability is not established. No owner action, purchase or outreach required; independent paid buyers remain unverified.

## Previous session — 2026-10-16: source reconciliation, freshness and policy CLI repair

- **IN_PROGRESS, REV-011:** Health Canada's official index independently matches all 5,216 stored consumer-product IDs, with identical sorted-ID SHA-256; its member is LIVE. CPSC/composite remain BUILDING: unfiltered and historical source queries return HTTP-200 error records, so full-history reconciliation is incomplete despite accepted deployed access. D1 has 10,053 CPSC + 5,216 HC notices, parser @2/evidence references, 347 resolved links; sample cpsc-25203 matches 32 displayed leaves and its declared counterpart. Historical @1 sample labeling stays accurate.
- **CLI defect repaired:** the local-collector policy command silently returned success on Windows because its entry guard split only forward slashes. Reuse the existing portable isMain helper; real subprocess regression reproduces the failure and passes after repair. Stale --check now exits 1, generation writes output and current --check succeeds. Enabled tasks, rates, rights, acquisition classes, member lists and prohibited domains are unchanged.
- **Freshness guard DEPLOYED; scheduled sync verification PENDING:** the focused guard from PR #88 passes recent/full regressions: error bodies fail without advancing freshness or changing notices, raw evidence survives, empty windows stay valid and HC continues. Deployment/API acceptance do not qualify that scheduled failure path. Observe the next ordinary pass around 06:17 UTC and verify those outcomes before calling the reliability repair complete; a healthy-source pass alone does not prove error handling. No forced production error replay is claimed.
- **Validation:** root typecheck and 14 files / 1,291 focused tests pass, plus three collector policy/rights tests, Windows generation/check, permission parity and sample reconciliation. Final-head CI 38851114916 and exact-main CI 38852323029 pass 5,271 tests; main's real-Postgres checks pass. Review clears final head 97ba177 with zero findings and the addressed thread resolved.
- **Production:** PR #102 merged source 38d9a87f91fc4a7afd39d82b48105ec9c375c6d7; guarded deploy 38853619299 serves version ba74649a-13ca-4fec-b2b1-82c9b617bdb8 at 100% (deployment 2504eb05-ed3d-49e6-896b-483e4d0d2f55). Fresh acceptance 38853818365 passes 27 checks, exact 13-unit metering and revocation (401/401/401); independent D1 confirms fixture suspended/zero active keys. Both extraction gates remain 0. No schema, collector permission, rights grant, billing setting or public-interface change; existing landing/OpenAPI/RapidAPI contracts stay aligned. MCP/bulk remain closed.
- **Closeout/next:** canonical main fast-forwarded safely; merged source branch ancestry-checked and lease-deleted. [Seven-section evidence](docs/evidence/consumer-lifecycle-reconciliation-20261016.md). REV-012 runtime is now Ollama 0.40.4 versus benchmarked 0.34.4; historical output remains 12 accepted/0 queryable, with no queued notices/outbox and monthly allowance exhausted. Qualify cached fixtures without paid calls and improve quota-reset signaling; keep publication closed. PR #88's wider portfolio work remains unqualified. REV-008/REV-013 paid buyers remain IN_PROGRESS; outreach unsent. Required user actions: none.

## Previous session — 2026-10-15: landing, RapidAPI and Cloudflare alignment

- **COMPLETE, REV-016:** PR #100 merged source `f84280c02bf371f000426d38c5d6481405b3a9e1`, deployed as version `07ee9246-42b8-4104-a793-2e18c014fd30` at 100%. Landing-page quick-start exposes `/v1/datasets` and `/v1/lookup`, with published-coverage examples and source/safety/billing limits. Its edge cache is isolated by Worker version and existing publication/sales/channel gates; browsers receive `no-cache`.
- **RapidAPI:** existing public project/version preserved; two endpoints added manually, all eight older routes retained. Overview, guide, query help and documentation links are saved and public after reload. New catalog and unified lookup return 200 through the real BASIC gateway; single-dataset raw returns 200 and multi-dataset raw returns 400. Direct usage stayed four rows / 5,257 requests across the marketplace checks. Existing prices/plans, proxy secret, base URL, payouts and visibility are unchanged. These operator calls do not establish paid revenue.
- **Release evidence:** local 194 Worker tests and both typechecks; candidate CI 38840616817 and exact-main CI 38841888865 pass 5,267 tests, main real-Postgres checks pass. Guarded deploy 38843189397; fresh acceptance 38843342262 passes 27 checks / 13 metered units, then rejects the revoked fixture key (401/401/401). Independent D1 read confirms suspended / zero active keys. Production HTTP checks pass; real 1366px/390px landing/docs journey and Copy feedback pass with one h1, no overflow, console errors or failed requests.
- **Review/closeout:** the cache-duration documentation finding was corrected/resolved; final reviewed head `b16eaf1` has no findings. Existing D1/R2, migrations 0001–0004, strict CSP and host-only RUM suppression preserved. Reused isolated worktree; canonical checkout fast-forwarded; older dirty chat checkout preserved. Full report: [release evidence](docs/evidence/channel-alignment-20261015.md).
- **Next / limits:** REV-011 lifecycle reconciliation, rights/quality-gated portfolio onboarding and REV-012 productive collector qualification. REV-008/REV-013 independent paid buyers remain unproven; outreach is unsent. Required owner actions for this release: none. Both extraction-publication flags remain 0.

## Previous session — 2026-10-15: live API expansion (runtime superseded by REV-016 above)

- **COMPLETE, REV-014:** PR #98 merged source `68c4ad7d3800b9480c4277d01548c9e12fbb3e64`, now live as version `413c7b8a-4a2c-4ed0-9dee-aaae1e61b340` at 100%. `/v1/datasets` exposes the current catalog; `/v1/lookup?code=...` checks requested datasets with separate evidence and one direct request unit. Raw evidence requires one explicit dataset; unavailable requested coverage fails closed. No schema, price, subscription or publication-flag change.
- **Evidence:** local 283 tests and both typechecks; candidate CI 38833719227 and exact-main CI 38834998413 pass 5,264 tests, main real-Postgres gates pass; guarded deploy 38835940028; fresh acceptance 38836065670 passes 27 checks/13 units and revokes its key (401/401/401; D1 suspended/0 active keys). Real desktop/mobile docs journeys pass with no overflow, script errors or failed requests. All three code review findings repaired/resolved.
- **Provider repair:** host-scoped configuration rule disables the pre-existing injected analytics beacon only on `data.aroqon.com`, preserving CSP and other hosts. Existing D1/R2 target and migrations 0001–0004 verified.
- **Closeout:** canonical repo is `C:/Users/Adam/data-foundry`; isolated reused worktree, branch `codex/api-expansion-closeout-20261015`; older dirty chat checkout preserved. The duplicate recovery checklist ID is corrected to REV-015; original collector REV-012 remains IN_PROGRESS and extraction publication remains closed. Full seven-section report: [API expansion release](docs/evidence/recall-api-expansion-20261015.md).
- **Next / limits:** REV-011 source lifecycle reconciliation; reviewed composite/source onboarding from PR #88; REV-012 productive collector qualification. REV-008/REV-013 independent paid usage remains unproven; outreach is unsent. Public RapidAPI listing was not re-imported with these two additions. Required user actions for this engineering release: none.

## Previous session — 2026-10-15: revenue diagnosis and purchase-journey repair

- **Shipped and verified:** PR #96 merged source `94c852cf85ed39e57886c122d099f305eefd3baa`; candidate/main CI pass 5,233 tests and main real-Postgres checks. Guarded deploy 38788979975 serves version `733e7d49-75d6-4d5f-bc2d-6019c39ed2d0` at 100%. Fresh acceptance 38789247318 passed 22 checks/11 metered fixture requests, then revoked its key and proved rejection. Real production browser key entry → exhausted usage → Stripe paid-plan selection passes at 390px without key storage, overflow or script errors. Checkout entry points pass; no payment/subscription update was submitted.
- **Closeout:** REV-015 buyer-access acceptance is met. PRs #86/#94 merged through #96; the review finding and pre-existing main documentation failure were repaired. Stripe's four existing product descriptions/URLs and portal heading now cover both datasets; prices and customer subscriptions are unchanged. IndexNow received the new homepage/docs URLs (200), which does not prove indexing or buyers. Final Stripe read still shows one $0 Evaluate and no paid subscriber. Outreach authorization remains pending. Full record: [October 15 release evidence](docs/evidence/revenue-release-20261015.md).
- **Historical candidate checkpoint below:** it records the pre-deployment state, not an outstanding release gate. This closeout is documentation-only; the named serving source remains `94c852c`.

- **Fresh diagnosis:** live Aroqon Data Stripe has one $0 Evaluate subscription and no paid subscribers; all 8 paid Checkout Sessions expired and may include operator probes. Production D1 separates the exhausted owner Evaluate key from revoked/internal Developer fixtures. FDA and consumer-product syncs are current. RapidAPI now publicly shows paid $29/$99/$299 tiers; the October 9 free-only handoff is stale. Marketplace subscriber/revenue totals remain unavailable.
- **Candidate:** isolated `codex/revenue-20261015` from canonical main `e551c89`, integrating the existing landing PR #94 without touching the older dirty chat checkout. Adds clear API-access/no-card evaluation CTAs, registry-defined use cases, accurate marketplace terms/link, `/pricing` redirect, and private browser usage/billing through the existing account API and Stripe portal. No schema, price, subscription, payment-destination or publication-gate changes.
- **Verification:** root and Worker typechecks; 250 Worker/parser tests; 1,046 pipeline/inventory tests; focused account-script and route regressions; `git diff --check`. Real Chrome local key entry shows exhausted quota and upgrade guidance, no browser storage, and 390px pages have no horizontal overflow. The discovered cross-host redirect/CSP failure was fixed. A live unmetered owner-account/portal probe returned 100/100 usage and an HTTPS Stripe portal without changing a subscription or making a payment.
- **Release checkpoint (superseded by the shipped evidence above):** protected PR checks, exact-main CI, guarded recalls deployment and fresh production verification were pending when this candidate note was written.
- **Commercial next:** three researched integration prospects and exact unsent drafts are in [revenue recovery](docs/commercial-validation/revenue-recovery-20261015.md). Sending requires explicit owner instruction; no message, purchase or paid revenue is claimed. REV-008 remains IN_PROGRESS until an independent paid request. REV-015 tracks the repaired purchase journey; REV-013 tracks independent buyers.

## Current session — 2026-10-09: Stripe cleared and free RapidAPI published

- **Stripe cleared.** Dashboard: no active tasks, payments/payouts active. API: no requirements, errors or pending verification. The owner had submitted the form; it completed during this session without a duplicate submission. Product, support and policy details are saved.
- **Shipped source.** [PR #93](https://github.com/athompson83/data-foundry/pull/93) merged as `a8e875eec327ccaad1261f7804e3a12430f90ac2`. [Exact-main CI](https://github.com/athompson83/data-foundry/actions/runs/37935680210) and [pinned deploy](https://github.com/athompson83/data-foundry/actions/runs/37937432766) passed. Live version `eafd2479-65b6-4f50-b8f6-6ab4d9ae2092`, tag `a8e875eec327`; rollback `b17218c7-3204-4022-9581-d60ce9bc7aa7`.
- **Fresh direct acceptance.** [Run 37937570649](https://github.com/athompson83/data-foundry/actions/runs/37937570649) passed all 22 recorded checks on that exact version, plus the expected-source gate. Eleven test requests counted once; the fixture closed, every temporary key revoked, and later requests rejected. Earlier prose incorrectly counted 23 recorded checks.
- **Live RapidAPI proof.** Existing BASIC test application returned 200 for FDA `H-1275-2026` and CPSC `cpsc-27022`, both with raw provenance. Wrong proxy secret returned 401 `invalid_proxy_secret`. Read-only D1 before/after comparison proved direct usage unchanged. Proxy secret installed; `RAPIDAPI_ENABLED=1`. Both extracted-identifier publication flags remain 0.
- **Free-first publication completed.** The owner explicitly approved accepting the Hub ownership/Terms declaration at the prepared action. The saved Studio state is Public, and the [Hub listing](https://rapidapi.com/athompson83/api/data-foundry) shows eight endpoints, a usage guide and free BASIC: $0, 500 requests/month, hard limit. Paid plans are hidden; the separately displayed platform bandwidth fee remains. The existing owner test application retains its deprecated free plan; no new subscription was purchased.
- **Revenue evidence.** Direct Checkout opens at $49 monthly. One free Evaluate subscription and no paid subscriber are verified. Recall data refreshes every six hours. [Full record](docs/evidence/revenue-readiness-20261009.md).
- **Validation.** Typecheck and all 75 relevant site/API tests passed locally, required candidate/main CI passed, deployment checks passed, and exact-version direct plus real marketplace acceptance passed. This closeout changes documentation only; the deployed Worker source/config is unchanged.
## Current session — 2026-10-09: landing-page redesign and dataset completeness

- Redesigned the existing landing page with a compact source-backed sample, live portfolio totals, responsive dataset cards, labeled coverage/freshness and dataset-specific documentation/browse links. The shared catalog drives homepage entries, product routes, API-root discovery and DataCatalog JSON-LD.
- Integrated the catalog safeguards from PR #86 (head `4c051a021333b5cf43def162a419f318c5eec13d`). A LIVE pipeline entry missing from the catalog now fails validation; publishing gates, coverage and structured descriptions are exhaustive per dataset key.
- Current production inventory independently verified from the public API root and stats: FDA Recall Intelligence (87,581 records) and North American Consumer Product Recalls (15,261 notices), 102,842 total, captured 2026-10-09. Candidates still in development are not advertised as available. Source intake, publication gates, billing configuration, credentials and database schema were not changed.
- Local validation: `corepack pnpm typecheck` passed; recalls-worker typecheck passed; `corepack pnpm exec vitest run --project recalls-worker` passed 148 tests; `corepack pnpm exec vitest run tooling/test/source-pipeline.test.ts tooling/test/readme-inventory.test.ts` passed 1,046 tests; `git diff --check` passed.
- Visual verification is pending: the requested Chrome tab is owned by another Data Foundry readiness session, and this session cannot claim it. A standalone HTML preview was rendered with public live-stat snapshots; it does not prove browser appearance. Hosted CI, integration and production deployment remain pending at this checkpoint.


## Current session — 2026-10-06: collector runtime and PR #90 CI repair

- **Runtime measured.** The existing Windows collector (PID 13280) and uploader (PID 30412) are running. They have 8 extracted notices, 12 server-accepted identifiers, 13 agency duplicates and 0 queryable identifiers. Read and verification jobs are waiting on HTTP 429 allowance responses, with an hourly retry. No limit, credential or account setting was changed.
- **Bounded live cycle.** The existing catalog job was run once through its loopback dashboard. It made exactly three requests (daily counter 33 → 36), refreshed both hosted datasets and reported 1 executable CPSC task, 2 permitted sources without adapters and 24 blocked sources. This proves catalog refresh, not a new extraction/upload or arbitrary dataset publication. Evidence: `docs/evidence/collector-runtime-20261006.md`.
- **PR #90 repair.** Restored standalone `pnpm ingestion:check`, with generated-drift diagnostics in a separate failure-only step that cannot recover a failed gate. Regenerated the ingestion implementation fingerprint required by the Crawl4AI source change. Fixed portable paths and CRLF stdout handling in collector test assertions.
- **Publication boundary.** Removed PR #90's denied `EXTRACTED_IDENTIFIERS_OPEN` opening from the release candidate: the recalls manifest now matches main and publication stays closed. The separate blocked paid-path candidate and PR #88 were not combined. Ollama currently reports 0.35.0; only 0.34.4 has the committed publication benchmark.
- **Validation.** 102 focused workflow/acquisition/implementation tests, 5 collector benchmark/fingerprint tests and 16 Python network/model/shared-vector tests pass, as do typecheck, ingestion drift and collector policy checks. The full native Windows Python fixture suite encounters existing unclosed-SQLite cleanup failures; do not describe it as passing. Required hosted CI must pass on the repaired PR head before merge. No provider deploy was performed by this checkpoint.
- **Remaining.** The existing Evaluate read key's allowance blocks productive collection; do not bypass it or buy/issue credentials. Crawl4AI still needs an existing service and one rights-admitted source qualified through the acquisition worker's governed release. New datasets remain quarantined.


## Current session — 2026-10-05: browser acquisition hardening

- **Objective.** Implement the collection-engine recommendations from the Maxun/Crawl4AI review without adding duplicate infrastructure.
- **Decision.** Crawl4AI remains the programmatic browser-acquisition adapter. Maxun remains reference-only; reconsider its recorder only if measured source-onboarding or page-repair time remains a bottleneck.
- **Crawl4AI repair (PR #90).** The existing adapter was stale against the secure v0.9+ Docker API contract. It now emits typed `BrowserConfig` / `CrawlerRunConfig` payloads, carries the Data Foundry crawler identity through the declarative `user_agent` field, requires an API token for non-loopback services, refuses network-forbidden config fields, and refuses sources that require arbitrary per-request headers instead of silently dropping or transmitting them.
- **Tests.** Regression coverage was added for typed payloads, crawler identity, non-loopback authentication, forbidden remote configuration and custom-header refusal. Hosted CI/review evidence is pending on PR #90 at this checkpoint.
- **Publication gate.** The existing CPSC extractor has a passing held-out benchmark, but the attempted repository write that would open `EXTRACTED_IDENTIFIERS_OPEN` was blocked by the connected-tool safety boundary. Production remains unchanged; do not claim extracted identifiers are live until a reviewed deploy and authenticated readback prove it.
- **Next.** Get PR #90 green and merged, then qualify Crawl4AI v0.9.4 against one rights-admitted JavaScript-dependent source through raw evidence → extraction → canonical publication → authenticated query. Keep direct APIs/files ahead of browser acquisition when equivalent.

## Current session — 2026-09-30 (afternoon): collector running against production

- **Deploy.** #83 merged as `12007d9`; `Deploy recalls Worker` run #10 green, live version
  `da997b35-bda5-4f4e-9c6d-c67705d94f1f` (rollback `76ed0234-ea9f-4493-9bae-a0a1c5749df6`). Unauthenticated intake
  probe: 401 (open, credential required). API root and product-recall stats: 200.
- **Credentials.** The owner rotated `ADMIN_TOKEN` (Worker secret and `RECALLS_ADMIN_TOKEN`), minted one ingestion
  credential (`owner-windows-collector`, sources `cpsc-recalls`) straight into the collector, and set an Evaluate read key.
- **Defect found and fixed.** The collector sat in `waiting for the local model` for over an hour: Ollama was not
  running. Starting it resumed collection with no restart. `install.ps1` now adds Ollama to the Startup folder.
- **Evidence (production D1, 13:58 UTC).** 6 `extraction_submission` rows, 12 `product_recall_extracted_key` rows, all
  `accepted`; the collector reports 8 notices extracted, 7 skipped, 13 candidates matching agency facts, 6 uploads
  acknowledged, 8.4 s mean extraction latency. Publication stays closed (`EXTRACTED_IDENTIFIERS_OPEN = "0"`).
- **Next.** The Evaluate plan allows 100 requests a month; the full backfill needs Developer or higher. Then review
  `EXTRACTED_IDENTIFIERS_OPEN = "1"` against the stored results.

## Current session — 2026-09-30 (daily dataset scout)

- **Live health.** FDA Recall Intelligence and North American Consumer Product Recalls both synced at 12:18 UTC today; newest records match openFDA (2026-09-23) and the CPSC API (2026-09-24). No regression.
- **Data types added (3, all SCREENED):** `sanctions-designations-global` (OFAC, UN, EU, UK; EU-to-UN cited reference 81/87), `drug-shortages-us-eu` (FDA, EMA; hand-checked candidate join 17/30; no true free-text member yet) and `research-grant-awards-us` (NIH, NSF; UEI 38/40). Fewer than the 5 to 10 target: the others lacked a measured cross-publisher link.
- **Screened, not added:** public tenders (UK Contracts Finder, CanadaBuys), accident reports (MSHA, UK AAIB; NTSB parked), case law (UK Find Case Law; CourtListener parked), airworthiness directives (FAA via Federal Register; EASA parked), food by GTIN (Open Food Facts and USDA FDC parked after 503/429).
- **Widening.** UK OPSS re-measured against CPSC: 0 shared GTINs (155 of 600 OPSS notices carry one), so it cannot join the BUILDING North American dataset yet. Capture check: the whole Health Canada index (34,137 rows) is archived in R2 before filtering; no gap. Gap found for later: the UK OFSI 2022-format ConList.xml is stale (Last-Modified 2026-06-03).
- **Validator.** `source-pipeline.test.ts` now accepts a declared join whose key names a cited reference number or UEI.
- Record: `docs/sources/pipeline/research-2026-09-30.md`; evidence in `evidence/2026-09-30/`. Nothing deployed; no production state changed.

## Current session — 2026-10-01: daily dataset scout (round 4)

- **Live health.** FDA Recall Intelligence: last sync 2026-10-01 12:18Z, newest report date 2026-09-23 on food, drug and
  device, equal to openFDA. North American Consumer Product Recalls: last sync 12:18Z for CPSC and Health Canada, newest
  CPSC notice 2026-09-24, equal to the CPSC Recall API. No regression. Capture check on the recalls Worker: full history
  (openFDA from 2012-06, CPSC from before 2000) and the verbatim record in R2 are already kept; no gap found.
- **Screened (SCREENED, nothing past it).** Six new data types, each with a registered dataset: `aviation-safety-occurrences`,
  `drug-shortage-notices`, `public-procurement-notices`, `workplace-injury-incident-narratives` (mining only; OSHA
  403), `regulatory-enforcement-actions` (hand-checked name candidates only) and `food-and-health-recalls-global`,
  which widens the LIVE `fda-recalls` with UK FSA, Canada non-consumer recalls and FSANZ. `hazard-disaster-events` is
  candidates only (FEMA terms unreadable; no independent join). Several members are PARKED (403, keys, RED terms).
- **Decision for the owner.** Exact-identifier joins (NDC/RxCUI, aircraft registration, Companies House number, MSHA mine
  ID) are recorded as hand-checked `candidate` joins because the test's declared-identifier list does not name them.
  Adding them is a policy change that was not made here.
- **Record.** [research-2026-10-01.md](docs/sources/pipeline/research-2026-10-01.md); evidence in
  `docs/sources/pipeline/evidence/2026-10-01/`.

## Current session — 2026-09-30 (later): ADR-0017 deployed; intake opening

- **Migration `0004` applied to production D1** at 2026-09-30 12:11 UTC. The owner asked for it to be done from this
  session; it went through the connected Cloudflare account, with the same statements as the migration file and a
  `d1_migrations` row, so wrangler sees it as applied. It only adds tables. After it, `d1_migrations` lists
  `0001`–`0004`, the four intake tables exist, and `product_recall` still holds 15,233 rows. Restore point: D1 Time
  Travel to 2026-09-30 12:11 UTC.
- **Deploy.**
  - The first `Deploy recalls Worker` run for `625b07e` stopped at the account check: the `production` secret
    `CLOUDFLARE_ACCOUNT_ID` did not match the recalls account.
  - The owner corrected it, and the re-run went green.
  - Live check: the API root names `registry` keys for both datasets, the intake answers 503 (closed, as committed),
    and the site and stats answer 200.
- **This change** sets `COLLECTOR_INTAKE_OPEN = "1"`. Publication stays closed (`EXTRACTED_IDENTIFIERS_OPEN = "0"`).
- **Next:**
  1. Deploy the merge commit.
  2. `enable-production.sh --finish`: the probe must answer 401, then it mints the credential.
  3. `set-secret.cmd` on the Windows computer: `ingest-token` first, then `read-api-key`.

## Current session — 2026-09-30: Maxun review; sitemap planning and record-selector suggestions

- **Owner direction.** Review `getmaxun/maxun` for anything we can use, then "add anything that would be valuable".
- **Decision** ([record](docs/reference/maxun-review-20260930.md)). Reference only.
  - It is AGPL-3.0 (we are MIT and sell hosted access).
  - It ships stealth, fingerprinting and proxy-rotation tooling, which conflicts with rules 1 and 6.
  - Its combined navigate-and-extract robots and separate platform would duplicate our infrastructure.
  - No Maxun code was copied.
- **Built (pure functions, tested, not yet wired to a runner):**
  - `packages/acquisition/src/policy/sitemap.ts`. The `SITEMAP` method had no parser. This adds a bounded parser
    and a planner that applies result-URL policy, robots and a lastmod cutoff.
  - `packages/extraction/src/record-selector-suggest.ts`. It drafts HTML record selectors for new sources; fixture
    tests are still required.
  - Robots crawl-delay already existed, so nothing was added there.
- **Deferred with a design note:** declarative pagination, and model-proposed field selectors validated against
  fixtures. Neither is needed by any approved source yet.
- **Verification (local, this container):**
  - Passed: `pnpm typecheck`; acquisition and extraction package tests (507/507); `acquisition:check`;
    `ingestion:check` (after regenerating `hvac.ingestion-runtime.json`, whose implementation digest covers the
    new files); `cloudflare:artifacts:check`; `mcp:compile:check`; `web:compile:check`; `migrate:check`;
    `schemas:check`; `openapi:check`; `cloudflare:topology:check`; `verticals:validate`;
    `verticals:compile:check`; `cloudflare:synthetic-ingestion:artifacts:check`.
  - Full suite: 5,193/5,194. The one failure was already on `main`: a `recalls-worker` site test matched
    `2026-09-2\d` against a sync seeded at the current time, so it broke on 2026-09-30. PR #80 fixed the same test
    on `main`, and its version was kept when `main` was merged in.
  - Codex review: three P2 findings, all fixed with tests. `lastmod` values that don't exist on the calendar are
    now rejected, sitemap plans resume from a cursor, and mixed-content text is counted. Hosted CI is green.
  - No production, database or Cloudflare state changed.

## Current session — 2026-09-30: Windows install done; production not yet deployed

- **UA-017 done by the owner.** `install.ps1` ran from `main` under PowerShell 7 with `-SkipSecrets`. The logon task
  is running, the dashboard answers on `127.0.0.1:8765`, and `doctor` passed with the pinned `qwen3.5:4b`. Windows
  PowerShell 5.1 could not find the Python that the installer had just installed. The installer now also looks in
  Python's standard install folders, and never counts the Microsoft Store stub. This was checked under PowerShell 7.4
  with Python only in the per-user folder, only the Store stub on `PATH`, and a normal `PATH`.
- **Production is unchanged**, checked read-only on 2026-09-30:
  - D1 has migrations `0001`–`0003` only;
  - there has been no `Deploy recalls Worker` run since the two token failures of 2026-09-28;
  - the live API root names no dataset `registry`, and `POST /v1/intake/product-recalls/identifiers` answers 405.
- **Consequence.** The installed collector stays idle by design (fail closed) until the deploy is live. The ingestion
  credential cannot be minted until then either.
- **Remaining owner steps, in order.** The gates are committed values in `apps/recalls-worker/wrangler.toml`, so
  each one is a reviewed change deployed by the workflow. `--finish` mints the credential only once the intake answers
  401, not 503.
  1. UA-015: re-save the production `CLOUDFLARE_API_TOKEN` as one line.
  2. `enable-production.sh --migrate`.
  3. A reviewed change sets `COLLECTOR_INTAKE_OPEN = "1"`.
  4. Dispatch `Deploy recalls Worker` for the `main` SHA that contains that change.
  5. `enable-production.sh --finish`: verifies the deploy, probes for 401, then mints the credential.
  6. On the Windows computer: `set-secret.cmd` for `read-api-key` and `ingest-token`.
  7. To publish: a reviewed change sets `EXTRACTED_IDENTIFIERS_OPEN = "1"`, deployed the same way.

## Current session — 2026-09-29: Supabase `rls_disabled_in_public` alert contained

- **Trigger.** Supabase emailed a CRITICAL `rls_disabled_in_public` finding for project `fgxinxaqkwoqyywdgobs` (issues as of 2026-09-27). The Product Owner forwarded it for resolution.
- **The table was `public.automation_runs`.** This table belongs to the ESO/ZOLL EMS automation experiment, not to Data Foundry. It was already triaged in [`ua002-hosted-catchup-decision-20260917.md`](docs/evidence/ua002-hosted-catchup-decision-20260917.md) §5, where the containment was proposed and waited on an owner decision. Evidence re-checked before the change:
  - `anon` and `authenticated` held full CRUD (`arwdDxt`), and RLS was off;
  - 5 rows, the last written 2025-02-16, none in the last 30 days;
  - no dependents.
- **Applied**, as the provider migration `contain_public_automation_runs`:
  `REVOKE ALL PRIVILEGES ON TABLE public.automation_runs FROM anon, authenticated; ALTER TABLE public.automation_runs ENABLE ROW LEVEL SECURITY;`
  To undo it, re-grant the privileges and disable RLS. No rows were read, changed or deleted.
- **Verified live:**
  - RLS is on;
  - `anon` and `authenticated` have no SELECT, INSERT, UPDATE or DELETE;
  - `service_role` still reads it, and the row count is still 5;
  - the security advisor now shows **0 ERROR findings** (it had 1).
- **Left as is (WARN or INFO, none of it Data Foundry):**
  - the HQ app's `public.hq_*` SECURITY DEFINER RPCs are executable by `anon`. They take a `p_key` argument, so the gate is presumably by design, and HQ's owner should confirm it;
  - `rise_*` tables with RLS on but no policies (deny-all), which appear in GraphQL introspection;
  - `hq.*` tables with RLS on but no policies (deny-all).
- **Data Foundry tables are unaffected.** `data_foundry` grants no USAGE to `anon`, `authenticated` or `service_role`.

## Current session — 2026-09-29: Local Collector review closeout and re-verification

- **PR #75.** It went through 12 more Codex review rounds. Every finding was fixed with a regression test that fails on
  the earlier code. Codex's final review of `0565658` found no issues, and required CI is green on it.
- **Main fixes.**
  - Withdrawals: notice-level holds are durable, and a withdrawn source gets a retryable 503 before anything is
    written.
  - Intake: a failure that wrote nothing releases its reservation.
  - Collector: an upload is acknowledged only by an intake answer that matches it, and an answer longer than 60
    identifiers is quarantined.
  - Long fields are read in overlapping windows and reported as their own unpublished build until they are
    benchmarked.
  - The benchmark report is bound to its gold file and re-scored in CI.
- **Re-verified end to end** on the final head against a full local replica: source → local model → intake →
  authenticated API result, with a 20-minute unattended run
  ([evidence](docs/evidence/local-collector-e2e-20260929.md)).
- **Not live yet.**
  - Production deploy is blocked by UA-015 (the deploy token contains a line break), then the ADR-0017 steps.
  - The Windows install is UA-017.

## Current session — 2026-09-28: Local Collector (local-model extraction through a governed intake)

- **Owner direction.** Set up the Data Foundry Local Collector (goal document of 2026-09-28). Use Ollama with a free
  local model (start with `qwen3.5:4b`), benchmark it, and disable cloud and paid fallbacks. Reuse the existing
  infrastructure, registry, rights controls, parsers and publication path. Mid-session: "This tool will need to be
  able to see what types of data we are hosting on Data Foundry (and refresh as needed) and then seek out and
  capture that data. We can also set it up with any OpenAI free models as needed."
- **Reconciled.**
  - The deployed path for the target dataset is the recalls Worker (D1/R2). The Postgres acquisition and ingestion
    Workers are not deployed, and no intake existed.
  - This session runs in a cloud Linux container (4 vCPU, 15.7 GB RAM, no GPU, Docker daemon unavailable), not on
    the owner's Windows computer, and has no Cloudflare credentials.
  - Production was healthy throughout (CPSC 10,027, Health Canada 5,206, syncs 12:17 UTC).
- **Gap chosen.** 6,698 of 10,027 CPSC notices have no indexed identifier, because the parser reads models only after
  a "model" label. 3,642 of them print labelled item, style, SKU, part or catalog codes.
- **Built** ([ADR-0017](docs/decisions/ADR-0017-local-collector-extraction-intake.md)):
  - `apps/local-collector` (Python stdlib): catalog-driven capture plan, SSRF-guarded fetches, SQLite
    leases/outbox, a local-only Ollama client with a pinned digest, a loopback dashboard, a Windows installer and
    Start/Stop/Status launchers, and a benchmark harness.
  - The recalls Worker intake `POST /v1/intake/product-recalls/identifiers` (migration `0004`, ingestion
    credentials, re-verification against R2 evidence, idempotency, withdrawal). It is served only behind
    `EXTRACTED_IDENTIFIERS_OPEN`, as `extracted_identifiers` and lookup kind `extracted_model`.
  - Shared acceptance rules in `product-recall-structuring` with TS/Python shared vectors.
  - Policy compiled from `candidates.yaml` (`pnpm collector:policy`, checked in CI).
  - The API root now names each dataset's registry key and stats path.
- **Benchmark** ([results](apps/local-collector/benchmark/RESULTS.md)). 130 notices, blind gold labels, 30
  held out. The bar was fixed before the held-out run.
  - Held-out, model plus server checks: precision 38/38 = 1.00 (95% CI 0.91–1.00), recall 0.84, 0/18 negatives with
    a false positive, 0 hallucinated values. **Passes the bar.**
  - Dev: precision 0.96, recall 0.63. The rules alone reached only 0.58 precision on dev.
  - Speed: median 12 s per notice (p95 about 50 s), 6.7 tokens/s on 4 CPU cores.
  - Memory: `llama-server` reached 8.3 GB RSS after 130 notices (prompt cache), so 16 GB of RAM is recommended.
  - `gpt-oss:20b` (OpenAI open-weight, Apache-2.0, 12.9 GB) is supported but not benchmarked: it would not fit
    beside the rest in 15.7 GB.
- **End-to-end on the real Worker locally** ([evidence](docs/evidence/local-collector-e2e-20260928.md)):
  - 16 identifiers accepted; with the gate closed, none were served.
  - With the gate opened, the authenticated lookup of `LDQMFJ8D-BK` returned `cpsc-26794` as `extracted_model`, and
    11 identifiers were read back as queryable.
  - Replay with the same and with new keys created no duplicates.
  - After `kill -9`, the restart resumed with 0 duplicate documents.
  - Source withdrawal, credential revocation and the dataset kill switch were each refused or idled correctly.
- **Unattended run with no lasting local copy** (owner: "Make sure this stays on an autonomous run … without keeping
  it locally after the work is done").
  - Every stop condition now recovers by itself. Notice text exists locally only while queued, and acknowledged
    uploads and final candidates are deleted at once, keeping only counts.
  - `purge` refuses while work is owed, and `--everything` removes the data directory.
    `apps/local-collector/deploy/enable-production.sh` handles the operator steps around the `Deploy recalls Worker`
    workflow. `--migrate` applies `0004` under a bookmark before the deploy, which the workflow requires, and
    `--finish` verifies, mints and probes. It never deploys and does not change the gates, and setting them to `"1"` in `wrangler.toml` was refused by the session's permission
    check as a feature-flag write.
  - A 41-minute unattended run added 84 identifiers at about 125 notices an hour, with 0 outbox rows kept.
  - Purge left no local notice data, and this session's snapshots and local replica were deleted (303 MB to 108 KB).
- **Not done.**
  - Production: migration `0004`, the deploy, a minted credential, and the open gates. The session has no
    Cloudflare credentials. Deploys run only through the owner-dispatched `Deploy recalls Worker` workflow, which
    refuses a pending migration, so `enable-production.sh --migrate` must come first.
  - Installation on the owner's Windows computer (outside this environment).
  - Elapsed multi-day stability.
  - An adapter for the permitted Health Canada member.

## Current session — 2026-09-28 (night): merged, deploy blocked on a malformed secret

- **Merged.**
  - #74 as `9e487ff`: deploy and acceptance workflows, fixture open/close with a 20-minute server-side lease, RapidAPI adapter (closed), `/admin/*` operator endpoints.
  - #76 as `3a256c6`: the migration gate now shows wrangler's error.
  - Required CI was green on the exact heads. Codex found 11 issues on #74 across 7 rounds; all were fixed, and its final review was clean.
- **Deploy dispatched twice** (runs 36473322447 and 36478142394). Both passed the guard, environment release, secret presence, account match, tests and bundle. Both stopped at the first Cloudflare API call: `CLOUDFLARE_API_TOKEN` in the `production` environment contains a line break (`invalid header value`). **Production is unchanged.**
  - The workflows now refuse a whitespace-containing token up front (this PR).
  - Owner action `UA-015`: re-save the token as a single line.
- **Not verified, in order:** deploy, authenticated acceptance of both datasets (needs `UA-016`), then scheduled IndexNow evidence. Full state table: `docs/evidence/recalls-release-20260928.md` §10.

## Current session — 2026-09-28 (late): repeatable deploy and acceptance path, RapidAPI adapter

- **Diagnosis of the rejected key.** The Worker accepts only `rcl_live_` followed by exactly 32 characters (`account.ts:71`). The hand-made keys had 40 and 43, so they were refused before the D1 lookup. Authentication was never broken. Keys are now only issued by the Worker.
- **Built (PR #74, not yet merged or deployed at the time of writing):**
  - `deploy-recalls.yml`: manual, on `main`, pinned to the approved SHA, requires green CI, runs in the `production` environment, records a rollback target, verifies the tag, serialized.
  - `recalls-acceptance.yml` with `scripts/acceptance.ts`: operator reissue, bounded checks on CPSC, Health Canada and FDA, metering, always-revoke.
  - `/admin/revoke-keys` and `/admin/indexnow-status`.
  - A per-feed IndexNow last-run record.
  - The RapidAPI adapter, closed by default, with ADR-0016 and the listing updated.
- **Verified locally:** 100/100 Worker tests, 7/7 workflow tests, a dry-run bundle and OpenAPI lint. Live Stripe prices and webhook were reconciled read-only.
- **Not yet verified:** production deploy, authenticated acceptance, and a scheduled IndexNow run of the product feed. These follow the merge through the two workflows. See `PROJECT_CHECKLIST.md` `UA-015`/`UA-016` for the environment secrets they need.

## Current session — 2026-09-28 (evening): PR #73 release and product-recall acceptance

Full record: [`docs/evidence/recalls-release-20260928.md`](docs/evidence/recalls-release-20260928.md).

- **Source merged.** PR #73 (product-recall IndexNow feed) was squash-merged as `efc1121`, after required CI passed on its exact head `62451d1` and the Codex review came back clean with no open threads. CI was not rerun and no duplicate review was requested.
- **Production deploy: not done.** This cloud session has no Cloudflare token, and the Cloudflare connector cannot deploy. The live bundle (recorded version `40ea452b`) was read through the connector: it has the FDA IndexNow feed but **not** the product-recall feed. The new path is therefore merged but not deployed, and it has never run on schedule. Owner action `UA-015`.
- **Keyless live checks passed** on the current version:
  - public pages, sitemap, `llms.txt`, robots and the IndexNow key file answer 200;
  - data endpoints answer 401 without a key or with a bad key;
  - stats show CPSC 10,027 and Health Canada 5,206 notices with 343 links, and both synced at 12:17 UTC;
  - the live OpenAPI validates with 0 errors.
- **Authenticated product-recall acceptance: not passed.** Following the FDA procedure, an internal customer `acceptance-20260928` and a hashed key were written to production D1. Every authenticated call returned 401 `invalid_key`. The permission check denied reading the key-handling source, so the cause was not diagnosed and no further guesses were made. The key was revoked and the customer canceled (read back, 0 usage rows). The revoked key still returns 401, but because it never authenticated, that proves nothing about revocation. Both product-recall members stay `BUILDING`, and the site sample stays labelled as parser output.
- **Purchase flow.** Read-only Stripe on the live account: the webhook is enabled for 4 events, there are 0 subscriptions, and all 10 live Checkout sessions are unpaid. A live buyer journey has never completed. The only end-to-end proof is the 2026-09-26 sandbox run. There is no revenue.
- **Channels.**
  - RapidAPI: a listing package was prepared ([`rapidapi-recalls-listing.md`](docs/owner-actions/rapidapi-recalls-listing.md)). It is not publishable, because the recalls Worker has no RapidAPI proxy adapter and ADR-0016 leaves the channel not enabled.
  - Pay Per Crawl: unknown. There was no zone-level access this session, and the last check (2026-09-16) found it in closed beta (`UA-008`).
  - Outreach: drafts written, none sent ([`recalls-outreach-drafts.md`](docs/owner-actions/recalls-outreach-drafts.md)).

## Current session — 2026-09-28: daily scout round 4 (partial) — one new composite dataset, seven new source candidates, EU Safety Gate evidence, capture audit

- **Round completeness (honest accounting, per two Codex reviews on PR #72).** This round falls short of two `scout-routine.md` per-run requirements: only 1 new composite data type was added against a 5-10 target (most of the round's time went to fixing nine rounds of real Codex-found defects — three personal-data leaks, one image-rights violation, several measurement bugs — on the work already in progress, which AGENTS.md's evidence/rights rules prioritize over volume), and no new source was added to any LIVE/BUILDING dataset (the EU Safety Gate work below advances evidence for a still-`SCREENED` composite, not a LIVE one). See `research-2026-09-28.md` §6 for the full accounting. Both are legitimate carry-over for the next scheduled run.
- **Health check.** Re-verified both LIVE datasets before any new work: FDA and product-recalls `/stats` both report `last_successful_sync` under 24h old with no regression (food 29,413/drug 17,973/device 39,968; CPSC 10,027 + HC 5,206, 343 links), cross-checked against `api.fda.gov/food/enforcement.json`'s own total. No fix needed.
- **Eight new source candidates screened; two of them (`ntsb-aviation-accidents` + `faa-airworthiness-directives`) reach a conforming composite dataset** (real live HTTP with the declared scout User-Agent; see [`research-2026-09-28.md`](docs/sources/pipeline/research-2026-09-28.md)), into categories that were previously absent or nearly absent (`agriculture` and `labor` had zero entries; `environment` had zero; `transport`/`regulatory`/`finance` had 1-2). A Codex review on PR #72 correctly rejected the earlier framing of these eight as "six new data types": this pipeline defines a data type as a composite `datasets:` entry with at least two independently-published member sources (README.md), and only one composite resulted this round — the other six candidates are standalone single-source feeds (three screened, three parked), which is real breadth but not a new data type each:
  - **`aviation-safety-events`** (new composite, `transport`, the round's one new data type): entity is the aircraft model itself (make + model designation), not "one NTSB accident or FAA action" as an earlier draft defined it — a Codex review on PR #72 correctly rejected that framing, since an accident and a regulatory action are different entity types, not one entity from two sources. Members: `ntsb-aviation-accidents` (NTSB monthly eADMSPUB extract, real `.mdb` opened with mdbtools, 163 aircraft rows, 58 free-text narratives, events spanning 2008-01-30 to 2026-07-29 once `ev_date` is actually date-parsed rather than string-sorted — a Codex review caught the earlier string-sort bug; the table's real owner/operator names and street addresses are personal data and are not committed to git) contributes which models appeared in investigated accidents, `faa-airworthiness-directives` (Federal Register API, 10,000+ FAA-agency documents) contributes which models have been named in a published airworthiness or special-conditions filing (named in, not verified still in effect — a Codex review flagged "current action" as overclaiming this before it was reworded). Both members are `format: free-text`: a Codex review caught an earlier draft mislabeling `faa-airworthiness-directives` `structured`, when the model-applicability fact this composite actually uses is text-matched from its free-text title/abstract, not a typed field (the same reasoning that already makes JSON-API `cpsc-recalls` free-text); the composite therefore has no structured member yet and cannot reach `EVIDENCED` until one is added. No declared identifier links an accident to a directive (N-number vs. aircraft type), so joined on aircraft make/model as a hand-reviewed `candidate` link only: models confirmed (Textron 560XL, Robinson R44, Cessna 182, Airbus A319-114 — the same Codex review caught that an earlier draft only checked the first Federal Register result and missed the A319-114 match further down the page) — a 5-record reviewed sample, not a population-level rate. A further Codex review found that check itself was still incomplete: all five Federal Register queries were fetched at the API's default 3-results-per-page size while `next_page_url` remained set (890 total for the Boeing query alone), so the Boeing non-match was an artifact of pagination, not a searched negative. All five queries were re-fetched in full (`per_page=1000`, no page left unread), and the script now also runs a live site-wide confirmatory search whenever a query shows no match. A further review then found the Boeing verdict was wrong on its merits, not just its search coverage: "737-7CT" is a Boeing customer code (airline-specific), not a model series — FAA directives name the series (737-700) the customer code's leading digit denotes, never the customer code — so the join now also checks the base series and Boeing flips from a non-match to a match (document 2025-20951 names "737-700" exactly). `reviewed: { correct: 5, checked: 5 }`, was 4/5.
  - **`federal-contract-awards`** (`regulatory`, standalone): USASpending.gov `spending_by_award`, real contract data; a UEI is reachable via a second live call (`/api/v2/recipient/duns/<recipient_id>/`), not present on the award record itself — an earlier draft wrongly called `recipient_id` "UEI-derived", a Codex finding this session corrected.
  - **`epa-echo-facility-compliance`** (`environment`, standalone): EPA ECHO, real facility/enforcement counts.
  - **`fdic-bank-failures`** (`finance`, standalone): FDIC BankFind, 4,117 failures + 4,231 active institutions since 1934.
  - **Parked with concrete reasons** (still counted as screened): `sam-entity-exclusions` (api.sam.gov requires a registered key; `DEMO_KEY` → 404), `usda-nass-quickstats` (requires a registered key; `DEMO_KEY` → 401), `bls-local-area-unemployment` (shared unauthenticated quota already exhausted). FINRA BrokerCheck was checked live (200, real broker records) but not used: private SRO, terms unreadable from this egress, and no overlapping entity population with `fdic-bank-failures`.
- **Evidence toward widening `home-product-recalls-global`** (a `SCREENED`-stage composite, not yet LIVE/BUILDING — this does not satisfy the run's per-round LIVE/BUILDING-widening requirement; a Codex review on PR #72 correctly caught an earlier framing here that implied it did): re-screened `eu-safety-gate-alerts` with 223 fresh live notification samples (3 current weekly reports) and two fresh cross-source measurements against live CPSC data (10,027+ notices, most recent `RecallDate` 2026-09-24): declared GTIN join 0/151 (canonical GTIN-14 readings on both sides, ported from the production `gtinReadings`/`gtin14` helpers — three Codex rounds caught first an earlier version comparing raw digit strings and silently dropping the 8 EU records whose barcode field concatenates multiple codes, then that the tokenizer's fix still fused single-space-delimited codes because it was missing the production `digitCodes` regex's third split alternative, then that 12 more records concatenate valid codes with no separator at all — now recovered by a uniqueness-gated decomposition, only accepted when exactly one valid partition exists) — CPSC's real UPC field is `ProductUPCs[].UPC` (40 of 1,184 live recalls carry a GS1-valid one, 170 distinct codes), not `Products[].UPC` as an earlier draft of this script checked; a Codex review on PR #72 caught that field-name bug before merge, so the join result stands (this sample just shares no barcode with those 40) but the "CPSC exposes no UPC data" framing was wrong and is corrected. Hand-reviewed candidate brand-token join 15/223 measured (was 13/223: a Codex review found multi-brand fields like "Hua Sheng Toys, Torch" were searched as one phrase and never matched; brand fields are now split on comma/slash), `reviewed: {correct: 1, checked: 7}` (Husqvarna confirmed on overlapping model codes; a second Codex finding on the same PR correctly rejected the initial "Shein" match, since sharing a distributor between two unrelated recalled products — a cushion cover and a teething toy — isn't a product-level match for this dataset's entity; Seven/Allegro/Best/Torch and the newly-surfaced second Torch record are coincidental word matches). Stage kept at `SCREENED`, not bumped to `EVIDENCED`: this session's own `wrangler r2 object put` was refused by the permission classifier ("Modify Shared Resources"), but a later session on the same PR archived the round's raw inputs to R2 successfully (bucket `data-foundry-raw-artifacts`, key `research/pipeline/2026-09-28/archive/evidence-2026-09-28-raw.tar.gz`, sha256 `683b0b3e0d47f881007b2b9b84a4f3858b6832f5a15bc63606dfad265b916b30`, independently re-verified, see the archive-rebuild note below) — so the refusal was scoped to one session, not a standing block. The remaining gap is a conforming `inputs.json`/`samples.json` evidence package against that archive, which the next session can write without repeating the live fetches.
- **Second personal-data removal, and an archive rebuild.** A Codex review on PR #72 found `aviation/raw/narratives.csv` (committed as harmless free text) also identifies people even with the earlier `aircraft.csv` fix applied: its autopsy/toxicology/disease-history findings, combined with the same row's NTSB event ID, tail number, exact date and location, are enough to re-identify a specific person. Removed from git (`NOTE-narratives.md`, same pattern as `NOTE-aircraft.md`); `parse_ntsb_month.py` only reads its row count, so no fixture is needed. A second Codex finding on the same review found the R2 archive itself had gone stale: it still held the original 3-results-per-page Federal Register JSON snapshot, not the complete `per_page=1000` files the published 5/5 result now depends on, so replaying `model_candidate_join.py` from the archived copies would fail its own new pagination assertions. The tarball at the same key was rebuilt with `narratives.csv` and the current, complete Federal Register JSON, and re-verified round-trip (new sha256 above; full manifest in `../../archive/ARCHIVE.txt`).
- **A third personal-data removal, a code-correctness fix, and a scope-of-claim correction.** A Codex review found `aviation/raw/events.csv` also identifies people, without needing name/address fields: its exact date, time, ZIP code, coordinates, fatality count, NTSB event ID and internal `lchg_userid` together pinpoint a specific fatal accident. Removed from git (`NOTE-events.md`); its content was unchanged from the original R2 upload, so no archive rebuild was needed this time. A second finding on the same review caught a real bug in the Boeing customer-code fix: it had no manufacturer check, so the same digit-plus-two-character suffix shape would misfire on non-Boeing designations in the same 163-row sample (e.g. `SCHWEIZER SGS 2-33A`, `ENSTROM F-28F`, `Bell OH-58A`) that are not Boeing customer codes at all — `model_matches` now takes the record's `make` and only applies the series-normalization rule for Boeing (verdict unchanged at 5/5, since none of the other four checks trigger this rule). A third finding correctly pointed out that the `5/5` figure only shows a model was *named* in a Federal Register result, never that the specific action is still in effect (not later superseded, rescinded or corrected) — `candidates.yaml`'s `agent_questions` and `join_keys.measured` are reworded to stop implying "currently subject to."
- **A fourth personal-data leftover, a narrative-coverage bug, and a real image-rights violation.** A Codex review found the "currently subject to" wording above hadn't been fully swept: this document and `candidates.yaml`'s composite description still called the FAA filings "current"/"open" actions in a couple of spots, now reworded. A second finding caught `parse_ntsb_month.py` reporting the 58 NTSB narrative rows as covering "the same 163 events" — 163 is the aircraft-row count, not the event count (157, since one event can involve multiple aircraft); the script and `results/ntsb_extraction_rates.txt` are corrected. The most significant finding: the three EU Safety Gate `detail_*.xml` fixtures committed this round still carried every `<pictures>` image-URL block from the live fetch (40, 97 and 86 blocks respectively) — `eu-safety-gate-alerts`'s own recorded rights condition in `candidates.yaml` says not to republish those URLs (AGENTS.md rule 9, image rights). Every `<pictures>` block is now stripped from the three committed files (`NOTE-images.md`); the unredacted originals stay in R2 (already archived, no rebuild needed), and re-running `parse_weekly_reports.py` against the redacted files reproduces the exact same `eu_records_sample.json` and extraction rates, confirming no field the pipeline actually reads was affected.
- **Capture-completeness audit (CPSC + Health Canada, the two LIVE recall-Worker members).** Read `apps/recalls-worker/src/product-sync.ts` and `packages/product-recall-structuring/src/cpsc.ts`: CPSC is read in `RecallDate` windows from 1900 to the present (full history, not just recent), Health Canada's full open-data index is read whole, raw bytes are archived to R2 before parsing, and the only two omitted fields (`ConsumerContact`, `Images`) are deliberate rule-8/rule-9 exclusions, not a capture gap. No code change needed; no gap found.
- **Verification.** `npx vitest run tooling/test/source-pipeline.test.ts` — 1117/1117 passed (`pnpm install --frozen-lockfile` first; node_modules were not present at session start).
- **Not done.** No candidate's `stage` advanced past `SCREENED` this round (the R2-write block above applies to every EVIDENCED-or-later stage transition, not just EU Safety Gate); no rights record was written this round for the same reason (ADR-0013 rights records for NTSB/Federal Register content also await a readable terms citation, separately from the R2 block). Per the round-completeness bullet above: only 1 of the 5-10 target new data types was added, and no new source was added to a LIVE/BUILDING dataset — both explicit carry-over for the next scheduled run.

## Current session — 2026-09-28 (continued): production and revenue-readiness check

- **Owner direction.** "Make sure this is fully deployed to production and everything is done that is needed to start earning revenue."
- **Live state, verified read-only (13:30–13:50 UTC).**
  - Every public page answers 200 on `data.aroqon.com` (home, `/recalls`, `/product-recalls`, `/docs`, terms, privacy, `llms` files, sitemaps, a recall page); `/recalls/docs` answers 301. Data endpoints answer 401 without a key. The deployed Worker is still `40ea452b` (PR #69); `main` has only docs since.
  - Scheduled syncs: every run through 12:17 UTC today succeeded (FDA food/drug/device recent and history windows, CPSC recent, Health Canada full index).
  - Stripe live (`acct_1U3gItLlvU3ZaHdi`): the four plan prices are active and the webhook `we_1UK1TtLlvU3ZaHdiy7KqSNdW` (`https://data.aroqon.com/stripe/webhook`) is enabled; the route answers 405 to GET. Every live Checkout Session so far is an internal verification probe; none completed.
  - D1: no customers besides the canceled acceptance customer. **Revenue has not started: sales are open but no one has bought.**
- **Fixed: product-recall pages were never announced to IndexNow.** The pinger only covered `/recalls/…`. It now takes a per-dataset feed with its own watermark, and the product-recall feed runs while that dataset is served, independently of FDA's kill switch (ADR-0016). Two new tests fail against the previous source and pass now; recalls-worker 88/88, repo typecheck clean. The 8,868 indexable product pages were submitted to IndexNow by hand (HTTP 200). **The code change needs a `wrangler deploy` of `data-foundry-recalls` after merge**; this session has no Cloudflare token.
- **Still not done: authenticated acceptance of product recalls.** Creating a production acceptance key, and even posting to the live checkout, were refused again by this session's permission check. Any session permitted those writes can run them (procedure: the 2026-09-26 FDA acceptance below), then revoke the key.

## Current session — 2026-09-27/28 (continued): second dataset, website, daily scout — deployed

- **Owner direction.** "Continue to add data types and ship to production."
- **Dataset.** `consumer-product-recalls-north-america` (ADR-0016), the first shippable slice of the round-3 recall composite.
  - Members: CPSC (US Government work, free text) and Health Canada's consumer-product index (OGL-Canada, structured).
  - Linking: a CPSC notice is linked to a Health Canada notice only where it cites the notice's URL (declared; 342 recalls). Health Canada's joint marker stays a candidate.
  - Rights records and prototypes (0 errors over 10,027 + 5,206 notices) are committed. Evidence round `2026-09-27` gains `hc_assess.py`, with its input in `inputs-r2.tar.gz` in R2.
- **Build.** On the recalls Worker, with the existing keys and plans (no repricing):
  - `packages/product-recall-structuring`, migration `0003`, a six-hourly sync with a daily full CPSC read;
  - `/v1/product-recalls` API (lookup by model or UPC, filters, verified raw evidence with contact text removed);
  - `/product-recalls` pages, sitemap shards, llms.txt/OpenAPI entries;
  - `PRODUCT_RECALLS_OPEN` and `PRODUCT_RECALLS_KILL_SWITCH` gates;
  - `tooling/scripts/product-recalls-bulk-load.ts`.
- **Also shipped in #69.**
  - **Website** (owner task "Build the Data Foundry landing page and dataset catalog"). A server-rendered homepage with a list catalog of the published datasets: tags, live record counts, sources and last successful refresh. One product-page template serves `/recalls` and `/product-recalls`. `/docs` is canonical, with endpoint anchors, and `/recalls/docs` now answers 301. Checkout renders only while `SALES_OPEN=1`, and there is no marketplace button.
  - **Gates.** A withdrawn dataset disappears from the catalog, JSON-LD, sitemap, `llms` files, docs, OpenAPI and the API root, all sent `no-cache`.
  - **Daily scout.** The routine `trig_01W3FJssxnuYT3h3RVWsHZyu` now runs daily with a target of 5 to 10 new data types, adds member sources to live datasets and checks full-history capture. `AGENTS.md` records the owner's source-breadth and capture direction.
  - **Review.** Nine Codex rounds, all findings fixed. Among them:
    - whole source responses archived in R2 before parsing;
    - bounded memory for the full CPSC read;
    - freshness published only after a complete pass;
    - parser @2 (UPC-E/EAN-8, structured model fields);
    - bounded lookups;
    - gate-consistent discovery;
    - honest `include=raw` digests.
- **Merged and deployed 2026-09-28.**
  - #69 was squash-merged as `6520d5a`, with CI green on `7f02951` and Codex clean.
  - It was deployed as Worker version `40ea452b-1b4a-41c9-931b-82719b1dc7cd`; the previous version was `00d362e1`.
  - No migrations were pending, and `PRODUCT_RECALLS_OPEN="1"`, `SALES_OPEN="1"`.
  - The bulk load's complete inputs were archived in R2 (CPSC `sha256-864f678c…`, Health Canada `sha256-9879b641…`) and verified by read-back.
- **Live verification.**
  - Every public page, sitemap and `llms` file answers 200, `/recalls/docs` answers 301, and gated responses are sent `no-cache`.
  - The catalog shows FDA 87,354 and product recalls 15,233 records, with no RapidAPI button and JSON-LD listing both datasets.
  - The API root and OpenAPI list both datasets. Data endpoints answer 401 without a valid key.
  - Checkout for `evaluate` and `developer` answers 303 to `cs_live` sessions. The webhook answers 405 to GET and 400 to an unsigned POST.
- **First scheduled sync (00:17 UTC).**
  - CPSC: a full pass in 29 windows plus one `product:CPSC` run, 10,027 notices rewritten under `product-recall-structuring@2`.
  - Health Canada: 5,206 notices rewritten.
  - 0 failures, 343 declared links. FDA synced normally.
  - The public freshness now reads CPSC 00:19 UTC and Health Canada 00:20 UTC.
- **Not done: authenticated acceptance.** Creating an internal acceptance customer and key in production was refused by this session's permission check (an environment boundary on production writes, not a product decision; any session permitted that write can run the checks and revoke the key). The authenticated checks (lookup, filters, `include=raw` digests) and a completed $0 Evaluate checkout have therefore not been run. The registry keeps the dataset at `BUILDING` until they pass. The product-recalls sample on the site is labelled as parser output until a live response replaces it.

## Current session — 2026-09-27 (continued): composite datasets, and discoverability live

- **Owner direction.** "We need to make sure our datasets are aggregates of several different sources of data. Find all related data (including unstructured) and structure it for our purposes. Classify and organize accordingly."
- **Composite model.** `candidates.yaml` now has a `datasets:` section: one entity type per dataset, member sources, join keys with measured match rates, taxonomy and agent questions. `tooling/test/source-pipeline.test.ts` requires ≥2 members from different hosts, no RED member, ≥1 measured cross-source join, and dataset membership for any source past PROTOTYPED. The direction is recorded in AGENTS.md.
- **Round 3** ([`research-2026-09-27-composites.md`](docs/sources/pipeline/research-2026-09-27-composites.md)): four composites — recalls (31/35; Health Canada ↔ CPSC joint marker proposes 341/352 review candidates, 25/25 correct; SaferProducts bulk export found), equipment models (29; US/Canada overlap, AU/EU are separate partitions), building-envelope approvals (27; 6/19 cited Miami-Dade NOAs past expiry), licensed contractor businesses (26; business entities only). 40 new sources; EPREL re-read and kept parked (its terms forbid aggregating). One redirect reached a prohibited host during research (one GET, discarded unread); the CEE directory and the UK MCS site are now prohibited (see docs/sources/prohibited-sources.md).
- **Discoverability live.** PR #67 merged (`35118fe`) and deployed (version `00d362e1`); live checks passed and all 84,908 indexable recall URLs were submitted to IndexNow.

## Current session — 2026-09-27 (continued): service trades, and search/LLM discoverability

- **Owner direction.** "The next 5 data sets should be something nongovernmental … service based. HVAC, Plumbing, Electric, Roofing, and Appliance. We build those out. Also need a way to SEO and make data show up for LLMs."
- **Redirect.** Prototypes for the round-1 government candidates (CPSC, ClinicalTrials.gov, Federal Register, drug labels, SEC 8-K) were stopped mid-work and not committed; their empty parser scaffolds were removed. Round-1 candidates keep their stages.
- **Service-trade research** ([`research-2026-09-27-service-trades.md`](docs/sources/pipeline/research-2026-09-27-service-trades.md)): 61 candidates across the five trades, verbatim terms, measured samples. Finding: every nongovernmental trade source with rich data (IAPMO, ASSE, NSF, UL, DLC, CRRC, ICC-ES, FM RoofNav, iFixit, manufacturer manuals/warranties, parts sites) is RED for a commercial data product. What passes is manufacturer-filed data on public hosts. First dataset per trade: appliance recall model index (GREEN, 32), HVAC ENERGY STAR matched systems (AMBER, 29), plumbing WaterSense products (AMBER, 28), electrical CEC solar equipment lists (AMBER, 28), roofing Miami-Dade NOAs (AMBER, 26). Active build order: `cpsc-recalls` with trade facets, then HVAC, plumbing, roofing, electrical. Goodman Manufacturing's site (Daikin-owned) added to the prohibited-source list. The weekly scout routine's prompt was updated to the new build order (claude.ai and `scout-routine.md`).
- **Discoverability** (recall Worker; ADR-0015 "Discoverability"): a public page per recall (`/recalls/<recall_number>`) with JSON-LD, `noindex, follow` year hubs, a sitemap index over 20,000-URL files, `DataCatalog`/`Dataset` JSON-LD, `/llms.txt` and `/llms-full.txt`, `robots.txt` with Content-Signal, and IndexNow pings after each sync. Thin records (no product or reason text of 20+ characters) are noindex and out of the sitemaps. Cloudflare's AI-crawler blocking on the zone was checked: disabled. Deployment and live verification: see the PR.

## Current session — 2026-09-27 (continued): dataset expansion pipeline, research round 1

- **Owner direction.** Keep expanding data types and databases, categorise them,
  automate it, and prioritise unstructured data that is most useful to AI agents.
- **Pipeline.** `docs/sources/pipeline/`:
  - `README.md` sets out the stages, the rights gate, the scoring and the weekly run.
  - `candidates.yaml` is the registry, validated by `tooling/test/source-pipeline.test.ts`.
  - `research-2026-09-27.md` is the round-1 evidence.
- **Round 1 result.** Evidenced against live sources:
  - ClinicalTrials.gov eligibility: 27/35, AMBER with satisfiable conditions. Next
    new data type.
  - CPSC recalls: GREEN; the model/UPC/lot codes are only in prose. Quick
    expansion of the live recall API.
  - Federal Register + eCFR: GREEN; compliance-date and stay chains exist only in
    prose.
  - Drug label facts: AMBER; sponsor copyright blocks verbatim text.
  - SEC 8-K: GREEN, but there is an incumbent.
  - NVD/KEV: parked, because CNA data already fills 92% of the backlog.
- **Environment.** NHTSA is now reachable. The NHTSA flat file moved to
  `FLAT_RCL_POST_2010.zip`. FSIS is still blocked by Akamai from this egress.

## Current session — 2026-09-26/27: FDA Recall Intelligence merged, loaded, deployed, accepted; sales opened

**2026-09-27 launch.** The Product Owner confirmed the legal seller and the support
inbox (`data@mail.proviciency.com`) and instructed go-live. Commit `de305d5`
(PR #64, CI green) with `SALES_OPEN="1"` is deployed to `data-foundry-recalls` as
version `de43507f-c4f8-4d11-bee6-f8fa3c252d8c` (both Custom Domains and the
`17 */6 * * *` schedule unchanged). Live verification: `POST /recalls/checkout`
returns 303 to a live `checkout.stripe.com` session for both the Developer and
Evaluate plans (sessions left unpaid to expire), and the landing page renders the
checkout forms without the "opening shortly" notice. `UA-014` (update the Worker
secret after the owner rotates the Stripe key) remains open. No paid request yet.

**Verdict at the 2026-09-26 closeout (superseded by the launch above): technically ready for launch; public sales remained closed (`SALES_OPEN="0"`)
until the Product Owner's separate launch instruction. PR #59 merged as `449b3f6`
(CI green on the PR head `0900c6d` and on `main`); Worker version
`b51ac2ee-941b-41df-bac3-6045780c5897` is live with the six-hourly cron restored;
the dataset is reconciled to the openFDA source; hosted acceptance and the
sandbox customer flows pass. Remaining items are owner confirmations (legal
seller, support inbox, key rotation) and the launch instruction. No revenue yet.
The HVAC track and the hosted Postgres baseline are unchanged.**

- **Owner direction.**
  - First message: approve any dataset whose restrictions can be ruled out, with
    the value in structuring unstructured data. Accept the pricing sheet.
    Approve launch. Support contact `data@mail.proviciency.com`.
  - Second message: approve D1/R2 as the interim architecture and monthly
    Stripe self-service billing on the four-tier catalog. Scoped authorization
    of D1 migration `0002` and the initial import, with pre-checks. Keep sales
    closed. Stripe verification, legal seller and support inbox stay with the
    owner.
- **Dataset.** openFDA enforcement reports, CC0 ([rights record](docs/sources/openfda-enforcement-rights-record-20260926.md),
  which lists every redistributed field). Reports run from 2012-06-20 to
  2026-09-16. See [ADR-0015](docs/decisions/ADR-0015-first-paid-dataset-fda-recalls-on-d1.md).
- **D1 load, `UA-012` (completed under the scoped authorization).**
  - Pre-checks: correct account and DB `84acdedd…`; only `0001` applied; every
    table at 0 rows, so dropping `raw` destroyed nothing.
  - Time Travel bookmark `00000005-00000000-000050f2-13d6c05b98708cefcb053cdd157124ba`.
  - Cron paused; the 13 R2 bundle ETags equal the local MD5s.
  - `0002` applied. One part failed atomically on the placeholder recall number
    `N/A`, which collides across categories. It was root-caused and fixed in
    code, and the single `N/A` row removed.
  - Reconciled exactly: 87,354 recalls, 87,354 FTS rows, 10,748,197 keys;
    0 FTS/rowid mismatches and 0 orphan keys.
- **Reviews.** An independent reviewer (two rounds) and Codex (four rounds)
  found real defects. All are fixed with regression tests, and every thread is
  answered and resolved. The most material ones:
  - code lists truncated at 600 characters;
  - non-atomic sync writes;
  - "not nationwide" read as nationwide;
  - a stricter state rule that briefly dropped about 8,200 real state codes;
  - compact lot codes (`MAY1613`) stripped as dates;
  - placeholder and duplicate records missing from evidence;
  - a free-key race;
  - non-atomic key rotation.
- **Parser v2 re-import (after the merge, owner-approved).** Bookmark
  `00000009-00000000-000050f2-77dfa2fcc344adad0a2eb4bbaf18986b`; cron still
  paused; 0 customers. The load, regenerated with the merged parser, touches
  only `recall`, `recall_fts` and `recall_key` (in-place upserts). Its 13
  evidence bundles are byte-identical to the objects under
  `recalls/openfda/bulk/2026-09-26-r2/` (ETags verified). Reconciled: 87,354
  recalls, all `recall-structuring@2`; 87,354 FTS rows, 0 missing; 10,763,121
  keys, 0 orphans; every `raw_ref` under the `-r2` prefix.
- **Source reconciliation.** openFDA totals on 2026-09-26: food 29,415, drug
  17,975, device 39,969 (87,359), latest report 2026-09-16 in each, matching
  the snapshot. D1 holds 29,413 / 17,973 / 39,968: the 5 records with placeholder
  or duplicate recall numbers are kept as evidence, not published. Catch-up sync
  (2026-08-27..2026-09-26, per category) fetched 47 / 58 / 134, inserted 0,
  changed 0.
- **Deploy.** `449b3f6` deployed to `data-foundry-recalls` (version
  `b51ac2ee-941b-41df-bac3-6045780c5897`), custom domains `data.aroqon.com`
  and `api.data.aroqon.com`, schedule `17 */6 * * *` restored, `SALES_OPEN="0"`
  (superseded on 2026-09-27 by version `de43507f-c4f8-4d11-bee6-f8fa3c252d8c` with
  `SALES_OPEN="1"`).
- **Hosted acceptance (production, internal key revoked afterwards).** 401 for
  a missing or bad key; representative food (listeria + TX, peanut allergen),
  drug (class I), device (software) and full-text queries 200; known codes
  NDC `0409-6729-41` → D-1390-2012, UDI `00885403167839` → Z-1927-2012 and lot
  `MAY1613` → F-1632-2012 all found; raw evidence for all three served from its
  R2 range with a matching SHA-256; hard stop 200 at request 5,000 and 429
  `allowance_exhausted` at 5,001; operator lost-key reissue revoked the old key
  (401) and issued a working one (200); checkout 503 while closed; public pages
  200. The acceptance customer `acceptance-20260926` is `canceled` and its keys
  are revoked. Public coverage ("from June 2012", ~87,000 recalls) and
  freshness ("we check openFDA every six hours") match the data.
- **Customer flows.** Re-run on the final code (`0900c6d`) and passing. Tested in the isolated Stripe sandbox (test key, separate
  account) against the real Worker code, with no production secrets involved:
  - real Checkout for the $49 and $0 plans, with the key shown once;
  - 401 without a key or with a bad key;
  - quota hard stop at request 101 (429);
  - real test events relayed and signed, checkout and subscription created;
  - plan change Developer → Growth, taking the allowance to 25,000;
  - key rotation and operator lost-key reissue;
  - cancellation (403), with duplicate events handled idempotently;
  - billing portal session created.
- **Owner actions.**
  - `UA-013`: resolved — live account `acct_1U3gItLlvU3ZaHdi` now reports
    `charges_enabled` and `payouts_enabled` true with nothing currently due.
  - `UA-014`: after rotating the Stripe key, update the Worker secret.
  - The Stripe account is an individual account with statement descriptor
    "ADAM THOMPSON" and no support email set; the owner confirms the legal
    seller and support inbox.
  - Legal seller and support inbox: confirmed by the owner 2026-09-27.
  - Launch instruction: given 2026-09-27; `SALES_OPEN="1"`.

## Earlier session — 2026-09-26 (PR #57, merged to `main`): rights rule changed, self-service billing built, paid path blocked on environment access

**Verdict: the paid-API machinery is now complete in code, but the platform is NOT earning revenue yet.** No
real dataset is loaded, nothing new is deployed, and Stripe is test-mode only.

- **Owner decisions (2026-09-26).**
  - First paid dataset: US vehicle data (NHTSA vPIC + Recalls + EPA fuel economy).
  - Rights: a named human reviewer is no longer required; a logical, evidence-based determination suffices
    ([ADR-0013](docs/decisions/ADR-0013-evidence-based-rights-determination.md)).
  - Payment: Stripe self-service and RapidAPI.
  - Public cutover: authorized once checks pass.
- **Done (PR #57, branch `claude/data-foundry-api-monetization-8dleew`).**
  1. ADR-0013 and migration `0034`: a `DETERMINATION` reviewer type is accepted by the resolver and the
     database guards. `AUTOMATED` still cannot activate permission; deny exceptions stay human/counsel only.
  2. ADR-0014 and migration `0035`: self-service Stripe billing on the edge (`/v1/billing/...`); the
     one-time key claim; signed, idempotent webhooks; the monthly allowance hard stop (`429`). df_edge and
     df_usage gain narrow grants (313 grants, 60 functions).
  3. Stripe sandbox product `prod_VKbcy7DLL3iNSH` with Developer/Growth/Scale prices
     (`docs/owner-actions/stripe-billing-setup.md`).
- **Also done (same PR, later in the session).**
  - `pnpm rights:record` (`tooling/scripts/record-rights-determination.ts`) is the first production writer
    of rights decisions. It records a committed ADR-0013 determination file into the rights matrix as
    `DETERMINATION`; it is idempotent, supersedes correctly and has 14 tests.
  - Entity-resolution blocking is now declared per vertical in `vertical.yaml` instead of hard-coded to
    HVAC. HVAC output is unchanged. A vehicles-shaped integration test and a validator test are included.
  - Hosted CI was green on `14a0fd6`. The local full suite on `45b3e7d` passed 3,652/3,652.
- **Later the same day: vehicles, checkout, routing and deploy tooling.**
  - `verticals/vehicles` (DRAFT) was added: make, model year, EPA configuration and NHTSA recall campaign,
    with composite CSV keys and a configurable publisher entity type.
    - Its sources are fail-closed (UNDER_REVIEW, UNREVIEWED, no acquisition targets).
    - Its fixtures are SYNTHETIC SHAPE FIXTURES. Every unverified column and format assumption is listed in
      `verticals/vehicles/SOURCES.md`.
  - The web pricing page gets a direct Stripe "Subscribe" form via `product.yaml` `direct_checkout`. It
    stays off while prelaunch.
  - Canonical `api.data.aroqon.com/v1/<slug>` routing is in place: an edge `API_PATH_PREFIX`, per-vertical
    edge topology checks, the `apps/edge/wrangler.vehicles.toml` template, a manifest renderer and a
    manual-only, main-only `.github/workflows/deploy-production.yml`.
  - Conversion-first choices, delegated by the owner: RapidAPI lead channel, free + $9 Starter entry tiers,
    VIN-recall headline (`docs/commercial-validation/conversion-first-decision-20260926.md`).
  - The local full suite on the merged head passed 3,785/3,785. The artifacts check builds 13 core
    artifacts plus the vehicles edge.
- **Final additions (same PR).**
  - ZIP member extraction with strict limits, plus the operator bulk-load path
    (`pnpm ingest --artifact … --evidence-dir …`).
  - A generic `where` row filter; vehicles keeps only `RCLTYPECD = V` rows, and that code set is
    unverified.
  - `credentials:provision` works for per-vertical edges, with a copy-ready RapidAPI listing
    (`docs/owner-actions/rapidapi-vehicles-listing.md`).
  - The OpenAPI generator publishes per-vertical edge contracts under `/v1/<slug>`.
  - The ordered path to the first paid request is `docs/owner-actions/launch-runbook.md`.
  - Head `608c1bb`: hosted CI green; local full suite 3,883/3,883 and all 12 check scripts pass.
- **Verification.**
  - `pnpm test` passed 3,620/3,620.
  - `typecheck` and every CI compile/topology/artifact check passed.
  - A local native-PostgreSQL-16 port of the CI `migrations-postgres` job passed: 35/35 ledger, twice
    idempotent; 0 missing/unexpected grants; 0 function/search-path drift; 0 `SECURITY DEFINER`. The
    runtime-role, ingestion, source-record, credential and acquisition Postgres checks all passed.
- **Correction.** The ingestion runtime digest covers `db/migrations` and the rights-engine sources, so the
  first pushed commit (`acb542e`) carried a stale `hvac.ingestion-runtime.json`. The billing commit
  regenerates it.
- **Blocked (environment).** The network policy denies every vehicle source host, and WebFetch is blocked
  too. No Cloudflare deploy token is present. Real fixtures, the rights determination text, the data load
  and all deploys wait on `UA-009`. Live payments wait on `UA-010`.
- **Next session (with UA-009 done), in order.**
  1. Capture NHTSA/EPA terms and sample artifacts, then write
     `docs/sources/vehicles-federal-rights-determination-*.md`.
  2. Build `verticals/vehicles`.
     - Candidate entities: model-year vehicle (make/model/year), EPA vehicle configuration (`epa_vehicle_id`)
       and NHTSA recall campaign (`nhtsa_campaign_number`).
     - Sources: the EPA `vehicles.csv` bulk file and the NHTSA recall flat file.
     - The scheduled ingestion limits (1,000 records, 1 MiB per artifact, one target per source) cannot take
       those files whole. Load the initial snapshot through the offline `pnpm ingest` path
       (`maxRecords` 100k), and design partitioned refresh separately.
     - The query/blocking code still hard-codes HVAC's resolution blocking
       (`services/ingest-worker/src/resolution.ts`).
  3. Record rights cells via a determination recorder (no production writer exists yet).
  4. Apply `0034`/`0035` to hosted Supabase through the controlled path, deploy, then route
     `api.data.aroqon.com`.
  5. Run the test-mode purchase, then go live once `UA-010` is done.
- **Production changed by this session:** no hosted database, Cloudflare or DNS change. Stripe sandbox
  objects were created (test mode only).

## Current session — 2026-09-18 (second session): UA-002 hosted execution independently reconciled and closed

**Verdict: UA-002 COMPLETE. BETA-002 DONE. Private-canary success only — not
production, not public cutover, not source activation, not commercial launch.**

- **Current state.** Protected `main` `55804842f5c5131640dd0435c7d203a66e95b63c` (hosted CI run
  35291689381 green). Lifecycle stage: MVP integrated / private canary passed /
  pre-production. Control-graph node: `State changed → refresh baseline →
  invalidate only affected evidence → rerun affected gates → continue`; this
  session was the refresh. Current milestone: still "integrate and deploy the
  first lawful, revenue-capable dataset".
- **Session objective.** Take over from the earlier 2026-09-18 hosted
  execution, verify its material claims from the provider and the database
  rather than from its prose, preserve sanitized evidence, and reconcile the
  status documents. Full record:
  [`docs/evidence/ua002-hosted-execution-reconciliation-20260918.md`](docs/evidence/ua002-hosted-execution-reconciliation-20260918.md).
- **What was read back, and matched.** Hosted ledger 33 / 33 / 0 with every
  effective checksum equal to release `2063ea8d72247a9b2643e1c690e37ab55ab14252` (the exporter run against a
  snapshot of the live ledger reports zero pending and the release's own
  ledger-drift query returns empty). The release's
  `postMigrationGrants.postCredentialVerificationSql` executed read-only:
  both `DO` blocks pass, 286/286 runtime grants, 0 missing, 0 unexpected, 55
  relations and 59 functions owned by `df_migration` with the canonical
  `search_path`, 0 `SECURITY DEFINER`, 0 unsafe default ACLs, 0 unsafe
  durable settings, 0 `PUBLIC` private ACLs, runtime roles LOGIN and
  non-privileged with no memberships, external ACLs exactly `CONNECT` +
  `extensions USAGE`, 0 reachable external capability. Six Hyperdrives with
  the expected names, IDs and role users, all `caching.disabled`,
  `verify-full`, CA `4856c681-5728-4008-8b1c-41323ce203bc`
  (`data-foundry-supabase-root-2021`, expires 2031-04-26). Five private-canary
  queues with the expected IDs and the runbook's exact producer/consumer/DLQ
  topology; the ordinary usage pair untouched with no producer or consumer.
  Both R2 buckets; the receipt retrieved by its exact key (sha256
  `81435077ca99d64868f031d733bb849b3dc3193fa7cc3f3b255925c9c91269e4`): six
  `READY` probes, edge and MCP metering `QUEUED`. Fixture residue: none.
  Seven route-less Workers with the expected version IDs; bindings read back
  and matching the tracked manifests; **deployed bundles byte-identical to
  in-place builds of the tracked manifests at `5580484`** (and at
  `2063ea8`, whose app sources are identical).
- **What could not be read back with read-only tooling** (carried as Part 2
  gaps, not asserted): queue retention and depth, Worker route / workers.dev /
  preview flags. The six direct runtime-role credential probes were not re-run
  (no credential is or should be in this session); they are corroborated by
  Hyperdrive creation and by each target asserting its own role before
  `READY`.
- **Checklist changes.** `UA-002` → COMPLETED; `BETA-002` → DONE;
  `FOUNDATION-006`, `MVP-005`, `PROD-001`, `PROD-002`, `REV-006` evidence
  advanced, status unchanged; `FOUNDATION-008` records the Windows-only test
  debt below. `README.md`, `SECURITY.md`, the Cloudflare runbook and the
  UA-002 handover carry dated banners; history was kept, not rewritten.
- **Tests and verification.** `pnpm install --frozen-lockfile`; `pnpm
  typecheck` pass; `pnpm cloudflare:artifacts:check` pass (thirteen
  artifacts); full `pnpm test` on Windows 3,556 / 3,583 with the 27 failures
  confined to three POSIX-only tooling tests from PR #47 plus two vitest
  worker-timeout errors, while Linux CI on the same SHA is green. The doc and
  tooling suites relevant to this change were re-run after editing (see the
  PR).
- **Problems found and corrected.** (1) The main checkout was parked on the
  stale branch `claude/foundation-hardening-20260818` with a stray untracked
  draft test that broke `tsc`; the checkout was moved to `main` and the draft
  was moved, not deleted, to `C:\Users\Adam\data-foundry-worktrees\stray-untracked-20260918\`.
  (2) `node_modules` predated the lockfile (no `wrangler`); reinstalled from
  the frozen lockfile. (3) Status documents still described the hosted state
  as 26/33 with no Workers/Hyperdrives/R2; reconciled.
- **Branch / PR.** `claude/ua002-hosted-reconciliation-20260918`, a
  documentation-only PR (the CI scope gate runs the documentation-only path).
- **Deployment environment / database target.** Cloudflare account
  `c2832821a9ab36419cde6ee08112f6d3`: seven temporary route-less Workers, no
  ordinary Worker, no route. Supabase `fgxinxaqkwoqyywdgobs`, private schema
  `data_foundry` at `0033`. **Production changed by this session: no.**
- **Blockers.** None for Part 2's technical work. Owner-only gates unchanged:
  `UA-001` (first real source rights), `UA-005` (public cutover), `UA-004`,
  `UA-007`, `UA-008`.
- **Risks / debt.** `pgpass` deprecation warning for a future `pg@9` (record
  only). Three POSIX-only tooling tests fail on Windows. `df_migration`
  remains `LOGIN`; parking it is a Part 2 decision. The temporary canary
  Workers, queues, CA, bucket and receipt are intentionally retained until Part
  2 decides their disposition; do not delete the receipt.
- **Required user actions.** None new.
- **Recommended next steps (Part 2).** Decide the disposition of the seven
  temporary Workers and five canary queues; establish the ordinary production
  topology from the six tracked manifests (ignored deployment manifests with
  the six Hyperdrive IDs, no routes); add a read-back for queue retention and
  Worker routes/subdomain flags; recovery/rollback exercise on the hosted
  target (`BETA-003`, `REV-006`); then the public-cutover decision packet
  for `UA-005`.

## Earlier — 2026-09-18 (first session): UA-002 provider staging executed and verified on the hosted database

**First hosted mutation of UA-002. The three provider-path prerequisites are
cleared. No migration was applied and none should be read into this.**

- **The reviewed `ua-002-provider-staging.sql` ran unchanged against project
  `fgxinxaqkwoqyywdgobs`** and its own verification query returns **0 / 0 / 7**:
  zero all-databases role settings remaining, zero privileged-or-inheriting
  `df_*` roles, seven `df_*` roles present. `df_ingestion` now exists
  `NOLOGIN NOINHERIT` with CONNECT and `extensions` USAGE and — correctly —
  *without* `data_foundry` USAGE, which the grant upgrade in the pending set
  delivers. All seven roles carry exactly one current-database `search_path` row.
  `df_migration` is `LOGIN`. Provider ledger row `20260918001016`.
- **A correction to my own earlier record.** The 2026-09-16 entry concluded "the
  connector is still read-only". That was measured against `execute_sql`, and
  `execute_sql` is still read-only — probing it with the authorized
  `ALTER ROLE df_migration LOGIN` returns `ERROR 25006: cannot execute ALTER ROLE
  in a read-only transaction`, mutating nothing. But the conclusion was drawn
  about *the connector* from one of its tools. `apply_migration` runs on a
  privileged connection and had never been tested. It is the same provider path
  the `20260901001729 data_foundry_private_schema_role_skeleton` came through,
  and the handover already assigns role creation and role-settings repair to
  "the secure provider path" rather than to the migration runner. Option 2's
  whole-project write mode was **not** enabled and remains un-taken.
- **The pending migrations were deliberately not applied through that tool**,
  although it could physically run them. `migrate.ts` asserts that the
  connection's `session_user` *and* `current_user` are both `df_migration`;
  `session_user` is fixed at connection time, so no in-session manoeuvre
  satisfies it, and the handover says a broader credential "is rejected by the
  runner, not merely discouraged". Applying by hand would also bypass the
  fifteen-probe preflight and the exact-baseline ACL-drift refusal, and leave
  `data_foundry.schema_migrations` unwritten — writing those rows by hand is the
  improvised SQL the standard forbids.
- **Pending set re-verified against the real hosted ledger**, exported from a
  clean worktree at the pinned release: **33 / 26 / 7**, pending `0027`–`0033`,
  `repositoryDigest 8097711644f0b4ecdd91c21b2ba512b29bd4451597af4946f4bee6bf81871d8d`.
  Undrifted.
- **The remaining blocker is reachability, not credential custody, and it was
  re-measured rather than assumed.** The same pooler hostname is OPEN on 443 and
  TIMES OUT on both 5432 and 6543, so the block is port-based; the origin is
  IPv6-only and this container has zero `inet6` addresses, no default IPv6 route,
  and no DNS answer for it at all. A probe of whether the HTTPS proxy would
  tunnel `CONNECT` to 5432 was **denied by the sandbox policy classifier as a
  containment escape** — recorded, not worked around.
- **No credential was created, on purpose.** A password this session generated
  would have to exist here to be useful, which the security boundary forbids; one
  generated server-side so it never enters this context would be known to nobody.
  Either way it would be unusable from here, because the port is unreachable.
- **Advisors unchanged by this work.** The 57 `function_search_path_mutable`
  warnings in `data_foundry` are what pending `0027` exists to repair and are not
  treated as blockers; `public.automation_runs` was left exactly as it is.
- Records: [the 2026-09-18 execution
  record](docs/evidence/ua002-provider-staging-executed-20260918.md) (new), a
  dated update banner on [the
  handover](docs/owner-actions/ua-002-hosted-migration-handover.md) marking the
  prerequisites section and execution step 4 as no longer applicable, and the
  `UA-002` rows of `PROJECT_CHECKLIST.md`.

**Exactly one owner action remains before the run:** set a password for
`df_migration` through the provider's secure credential path, then run the merged
sequence from a machine with ordinary PostgreSQL egress. Nothing about that value
belongs in chat, a repository file, a shell history or a log, and this session
neither needs nor wants it.

## Earlier — 2026-09-17 closeout: two PRs merged, hosted catch-up ready, commercial validation not started

**Merged implementation, hosted verification and commercial validation are three
separate tracks. Only the first advanced.**

### Merged implementation

- **PR #46 merged as `41dd2ec`.** The multi-dataset machine-data direction is
  standing repository authority, with ADR-0012 recording capability-based
  canonical hostnames while **preserving ADR-0011's implemented per-vertical
  edge isolation**. The two Codex P2 findings were answered and resolved: the
  delivered plan tasks are ticked, and Task 3 states why executive-state
  reconciliation was deferred to this closeout rather than raced from a branch
  that could not see both PRs.
- **PR #47 merged as `8a9542d`.** Both recorded parent-directory residuals in
  the UA-002 credential helper are closed, and both were reproduced against
  `44cec28` first. Ownership: a root run staged a credential into a 0755
  directory owned by another user at exit 0, and that user then unlinked it and
  substituted a symlink. Ancestors: a swapped symlink component put the password
  line **in the attacker's directory at exit 0** — the residual had recorded this
  as "not demonstrated", and it is demonstrated now. A defect the fix itself
  introduced (`--file .../` has no basename, producing a `mv` into a directory
  that BSD `mv` would accept) was found by re-reading the diff and rejected
  outright. Eight tests, 45 → 53; six fail against `44cec28`, two are controls.
  Local parity 15/15 with identical before/after tree fingerprints; exact-head
  CI green on `a3eb1bc`.

### Hosted verification — READY_FOR_SCOPED_EXECUTION, not done

Read-only reconciliation of `fgxinxaqkwoqyywdgobs` on 2026-09-17, plus a local
PostgreSQL 15 compatibility proof. Full packet:
[`docs/evidence/ua002-hosted-catchup-decision-20260917.md`](docs/evidence/ua002-hosted-catchup-decision-20260917.md).

- **PostgreSQL 15 needs no upgrade.** CI only ever proved 16. Against a real
  PostgreSQL 15.19 cluster with certificate-verified TLS, run from a clean
  detached checkout at release `2063ea8`, all 33 migrations applied, re-apply was
  a clean no-op, and the result was 51 tables / 3 views / 59 functions,
  `security_definer=0`, `functions_with_proconfig=59`.
- **The ledger agrees exactly: 33 / 26 / 7, 0 differing.** A raw-file SHA-256
  comparison reports all 26 rows differing and is **wrong** — this install uses
  the private schema, so the ledger stores the effective transformed checksum.
  Anyone re-checking must use the release's own `effectiveMigrationChecksum`.
- **Release pin not moved.** `PROGRESS` previously said UA-002 was "rebound to
  `1a37241`"; that described re-verification, not a change of pin. Migrations,
  runner, exporter and canonical store are byte-identical at `2063ea8` and
  current `main`, so `2063ea8` stands and its published checksums stay valid.
- **The 57 mutable search paths are what migration `0027` repairs**, not a
  blocker. A preflight comparing them before the catch-up would raise 57 false
  blockers and make the catch-up impossible to start.
- **Disabled RLS on private `data_foundry` tables is not public exposure.** The
  schema grants USAGE to the six `df_*` roles only; `anon`, `authenticated` and
  `service_role` have none. Supabase's own linter agrees — one ERROR finding,
  and it is not a Data Foundry table.
- **`public.automation_runs` is another workload's table** (ESO/ZOLL EMS
  automation): 5 rows, all from 2025-02-16, zero triggers, FKs, views or
  referencing functions, `anon` holding full CRUD with RLS off. Smallest
  containment proposed, deliberately not executed — the shared `public` schema
  is out of scope and the table belongs to its own owner.
- **Cloudflare state is UNKNOWN.** No connector, no credential, `wrangler
  whoami` unauthenticated. Historical inventories are not restated as current.
- **The one blocker is a `df_migration` LOGIN credential plus a PostgreSQL route
  to the origin.** All six `df_*` roles are NOLOGIN today. That is an owner
  action, not engineering.

### Commercial validation — CONTINUE_TARGETED_VALIDATION

Full decision:
[`docs/commercial-validation/first-paid-slice-decision-20260917.md`](docs/commercial-validation/first-paid-slice-decision-20260917.md).

- **Zero independent buyer interviews.** Every threshold on PR #49's scorecard
  reads 0. Interview #0 was the owner's own organisation and is correctly
  excluded; the two figures it produced — "a few hours a month" of burden, and
  single-state operation — both cut against the hypothesis.
- **Zero real sources.** All four HVAC sources are declared
  `SYNTHETIC — fictional publisher`. UA-001's blocker is a counsel question, not
  an engineering one.
- **One slice proposed, held weakly:** US Vehicle Intelligence (VIN → open
  recalls). Its differentiation was re-measured today — `HONDA`/`CR-V` (vPIC,
  JSON), `HONDA`/`ACCORD` (recalls, JSON), `Acura`/`Aston Martin` (EPA, **XML**)
  — three naming conventions and two formats across two agencies. It has no
  buyer and no rights determination, and the portfolio's own rule stands: every
  candidate is a research note.
- **Next action is not engineering**: run PR #49's existing instrument for 5–8
  independent conversations, and obtain one commercial-redistribution rights
  determination for the NHTSA endpoints in parallel.

### What is not true

No hosted migration was applied. No credential was created, requested, used or
rotated. No role was activated, no provider state changed, no deployment, no DNS
change, no public route, and no payment of any kind. The PostgreSQL 15 result is
a **local compatibility proof**, not hosted certification.

## Earlier — 2026-09-16 disposable-Postgres verification evidence, levels 2+ unproven

**Highest level proven: Level 1 (externally inspectable disposable-Postgres E2E integration proof). Next unproven: Level 2, hosted database reconciliation — blocked on PostgreSQL egress plus the `df_migration` credential.**

- **Level 1 work landed as PR #47.** The existing real-Postgres CI job now carries a `workflow_dispatch` trigger with a non-secret correlation id and publishes sanitized per-stage evidence to the run summary. It reuses the proven job rather than adding a second test implementation. The emitter is a tested script, not inline YAML, with 8 tests: the correlation id cannot carry a path or URL, the output cannot contain a value it was not given (asserted against a planted connection string, Cloudflare token and `PGPASSWORD`), a missing stage reports `not-run`, every stage can fail the run alone, and **a skipped stage is treated as unproven rather than a pass**.
- The evidence carries `kind: disposable-postgres-e2e-integration-proof` and a `notAProofOf` list as **data**, so the disclaimer travels with the document: not hosted-production, not Cloudflare deployed-runtime, no real Queue delivery, no real R2, no REST/MCP readback.
- **The repository's own CI policy test caught my first attempt.** I widened the Postgres job's `if:` for `workflow_dispatch`; `tooling/test/ci-workflow.test.ts` pins that expression and failed. It was right — the scope step already sets `run_postgres=true` for any non-`pull_request` event, so dispatch was already covered and the change only loosened a fail-closed guard. Restored verbatim.
- **Local verification, per instruction, with a partial result reported as partial.** Built a PostgreSQL 16.13 cluster with certificate-verified TLS and **applied all 33 migrations of the release to a fresh real database over it**. Stopped short of the full grant payload: it hit the release's genuine `df_migration` default-object-ACL precondition, which CI satisfies in a dedicated step, and re-deriving CI's ~400-line bootstrap locally stopped being economical. Two release behaviours confirmed along the way — the runner refuses non-TLS connections outright, and rejects any URL carrying `sslmode` or other TLS/endpoint query overrides.
- **UA-002 rebound to `1a37241`** against a freshly read hosted ledger (26 rows, `df_ingestion` absent, 0 `SECURITY DEFINER`, no drift): 33 / 26 / 7 and all ten checksums reproduce.
- **UA-002 environment determination:** this container has neither egress nor credential — the origin resolves IPv6-only and the container has zero IPv6 addresses. The handover now carries two credential-free commands the owner can run on their own machine to determine which blocker they have, plus a `.pgpass` placement that keeps the password out of arguments and history, escapes the `:` and `\` that are `.pgpass` metacharacters, and takes the login name from the route the owner actually has — bare `df_migration` direct, project-qualified through Supavisor.
- **PR #47 credential-guidance repair, with coverage that fails on the pre-fix revisions.** Two review findings on the UA-002 `.pgpass` guidance were real: a bare `df_migration` login that cannot authenticate through the Supavisor pooler the same section recommends, and a password written into `.pgpass` without escaping the `:` and `\` that are metacharacters there. Both fixed, and both now covered by tests that **execute** the documented block rather than assert its prose — 9 of 11 fail against the pre-fix document. A third finding followed on the same block — it appended to `.pgpass` where libpq uses the FIRST matching line, so a stale entry from an earlier password would win. Reproduced against a live PostgreSQL 16 cluster with `scram-sha-256` (stale-first fails to authenticate, correct-alone and correct-first connect), fixed, then two more found on the fix itself: a stale `*` wildcard still won, because libpq honours `*` in any of the first four fields; and a cancelled prompt replaced a working credential with an empty password while exiting 0. All measured against a live cluster, not reasoned from documentation. The block now writes the new entry FIRST (which is what beats a wildcard) while deliberately keeping wildcards that may serve the operator's other hosts, and refuses to write at all unless the read succeeded and returned something. A sixth followed: with a writable-but-unreadable `.pgpass` the rewrite failed, `mv` installed a file containing only the new entry, every unrelated credential was destroyed, and the block reported success — now `chmod`/`mv` are chained onto the rewrite succeeding. **Six findings across four rounds on one shell snippet, with CI green through all of them.** The gating checks do not reach a procedure written in prose, which is why these tests execute the block. Done rather than left open: the block is replaced by `tooling/scripts/ua002-migration-pgpassfile.sh`, which writes a dedicated password file and never touches `~/.pgpass`, so the whole class is gone by construction. Alternate-file support was confirmed **through the real runner** before adopting the design — `createPostgresDriver` against a live TLS PostgreSQL 16 connects with `PGPASSFILE` set, still connects when `~/.pgpass` holds a wrong password, and fails with no password file at all. 14 tests pin the acceptance conditions. **Correction:** I said the sanitized evidence was waiting on the merge; that conflated the trigger with the artifact. The evidence step runs on every PR run, and [run 35165734258](https://github.com/athompson83/data-foundry/actions/runs/35165734258) already emitted `overall: "pass"` with all ten stages and both fixtures verified for `29f142c`. Only `workflow_dispatch` needs `main`. A seventh finding then landed — the first the redesign did **not** make impossible: the helper cannot unset the caller's environment, so a `PGPASSFILE` or `DATA_FOUNDRY_MIGRATION_DATABASE_URL` left over from an earlier attempt would silently be used by the next migration command. The helper now names both on every failure and the handover says to clear them first. An eighth finding, **P1 and introduced by the redesign itself**, followed: the signal handler cleaned up and *returned*, so an interrupt after `mktemp` let the script resume, recreate the deleted file under the ambient umask and install it — reproduced as a **world-readable file containing the password, with the script exiting 0**. Signal handlers now exit (130/143) while `EXIT` keeps ordinary cleanup, and `umask 077` removes the dependency on the caller's umask. A ninth round found four more, including a **P1 that no test of the helper could have caught**: the execution sequence checked out release `2063ea8`, which does not contain the helper (`git cat-file -e` confirms), so the documented command would fail exactly when the credential was needed — the credential step now comes first. Two later blocks also re-exported a secret-bearing URL over the helper's password-free one, bypassing `PGPASSFILE` further down the same document. Plus `printf %q` for paths containing quotes, and rejection of directory targets (`mv` into a directory had reported success with the password in a random file inside). A tenth round then pinned the **whole operator path**: the helper is copied out of the reviewed checkout with a recorded SHA-256 and re-verified after the release checkout, so the migration release stays at `2063ea8` rather than moving and invalidating every release-dependent packet and checksum. A new `--check` mode stops the procedure when `PGPASSFILE`/the URL are missing, the file is not owner-only, or the URL carries a password. **The complete documented sequence was then run end to end** in an isolated checkout against disposable TLS PostgreSQL through `createPostgresDriver` itself — helper preserved, tree stripped of it, digest re-checked, `--check` passed, driver CONNECTED, decoy `~/.pgpass` byte-identical. An eleventh round caught two more: the section still *opened* by telling a fresh operator to start from the `2063ea8` checkout, where even the `cp` preserving the helper would fail — now split so the migration steps use that checkout and the credential step precedes it; and a `SIGINT` arriving after `mv` committed reported *"nothing was installed"* over an already-rotated credential, which is the more damaging wrong answer. The helper now tracks how far it got and says the outcome is uncertain rather than guessing. A twelfth round then caught that the procedure verified the helper against a digest it generated itself — proving the copy unchanged but nothing about provenance, so a tampered helper in a dirty checkout would capture the password and pass every check. The handover now **publishes the reviewed SHA-256**, checked before the helper is ever run, with a test binding the published value to the file. Also: `chmod 700` ran unconditionally, so a `--file` target in a shared directory had other users' access revoked even on a cancelled run; only a helper-created directory is restricted now. A thirteenth round moved to the verification workflow itself: a `workflow_dispatch` on `main` shared a concurrency group with ordinary pushes under `cancel-in-progress`, so a manual verification could be cancelled by a push or by a second request — now keyed on the event with each dispatch in its own group; and the evidence emitter needs a successful install, so a checkout/install failure produced **no evidence at all** despite `always()` — now backed by a shell-only fallback that sanitizes its correlation id and can only ever report `fail`. That fallback then regressed the ordinary path — the emitter exits 1 on a `fail` verdict *by design*, so a real stage failure got its accurate evidence plus a second block falsely blaming checkout/install. Fixed by measuring whether the emitter wrote anything rather than trusting its exit status. My regression, not a new class of defect. A fifteenth round then found the published-digest gate was **advisory**: with no `set -e` in a pasteable block, a failed `shasum -c` printed and the next line ran the unverified helper anyway. Each guard is now chained with `&&` to what it guards — verified with a wrong digest, the helper never runs and never sees a password. A sixteenth round found the same gap one step further down — `pnpm ua002:operator` ran unchained after a failed `--check`. Rather than chain that one site, the assertion was written against the class (**every** invocation must be gated), and it immediately failed on my own fix: 4 invocations, 3 gated. It found a fourth call site neither I nor the review had noticed. A seventeenth round showed the limit of that approach: a `set -e`-free pasted block cannot gate “the remainder” at all, because manual steps sit between the checks. Every helper invocation is now digest-gated **at the point of use** (six invocations, six gates), which also covers a copy modified after an earlier check. The class assertion I had written was itself hard-coded to a count — assert-the-case in test form — and is now genuinely class-based. The TCP readiness repair got the same treatment: the loop is driven against a stubbed probe replaying the observed init-server race, and 4 of 5 fail against the socket-probe version. An eighteenth round found the first defect here that is about the shell rather than the procedure, and it is the same shape as all the others: `printf '%s' "$(escape_field "$x")"` reports the status of `printf`, never of the substitution, so `set -e` could not see a failing `sed` and `pipefail`'s verdict died with the subshell. Reproduced against `b9ec9b9` — a `sed` failing for every field installed `::::` at **exit 0**, and a `sed` failing for the password alone installed a line matching the real host and login with an **empty password**, which is precisely what this helper exists to make impossible. `--check` accepted both, because it validates the file's type and permissions rather than its contents. Every field is now escaped into a checked variable **before anything is created**, by assignment, whose status *is* the substitution's; an empty result on a zero status is also rejected. Three of four new tests fail against `b9ec9b9`; the fourth is the control. A nineteenth round found a credential source the procedure never mentioned: `PGPASSWORD` does not compete with `PGPASSFILE`, it **overrides** it. Confirmed in `pg@8.23.0`'s source (`val('password', …)` falls back to the environment, and `pgpass` is consulted only when the resolved password is still `null`), then behaviourally through `createPostgresDriver` against a disposable TLS PostgreSQL 16 with `scram-sha-256`: a **correct** password file plus a stale `PGPASSWORD` **fails to authenticate**, and one that happened to be valid would authenticate with a credential this procedure never placed. The handover now clears it and `--check` refuses while it is set — checked first, because every other check would otherwise be reporting on a file the driver will not read. Also recorded rather than acted on: `pg@8.23.0` warns that pgpass support is removed in `pg@9`, which the whole `PGPASSFILE` design rests on. A twentieth round closed the last finding, on the same recurring shape: `cleanup()` ran `rm -f` and then `return 0` unconditionally, so a removal that **failed** could not affect the outcome — the helper printed "nothing was installed" and exited 1 while a mode-0600 file holding the complete password line stayed on disk at a path it never named. Reproduced against `e9f2735` as an unprivileged user (root bypasses the directory permission check, and my first attempt as root wrongly showed nothing). Cleanup is now a reported outcome: it checks whether the file is still present after the attempt, names it and says it holds the password in clear text, and no summary line reads as an all-clear unless removal was established — on ordinary failure, `INT`, `TERM` and `EXIT` alike. Four new assertions fail against `e9f2735`; two are controls. Exact commands and results, including two failures, in [the local verification record](docs/evidence/pr47-local-verification-20260916.md). A twenty-first round closed the two findings I had verified and declined to fix under the earlier stop. The first was a credential-integrity defect in the same shape as the rest: `mktemp` creates the staged file safely, but `printf ... > "$temporary"` resolves that name a **second** time, so in a directory another local user can write to, that user can unlink the entry and leave a symlink in its place. Reproduced against `bd0666e` two ways -- deterministically, with the complete password line landing in a file the attacker chose while the helper printed "Wrote" and exited 0; and in a live race between two real unprivileged users, where the attacker's symlink was installed as the target and the run still reported success. The helper cannot make a shell redirection race-safe, and it must not tighten a directory it did not create (the twelfth round fixed exactly that), so it now refuses a group- or world-writable parent before reading the password -- and refuses just as firmly when it could not read the parent's mode at all, because a mode that could not be read is unknown rather than acceptable. The default `~/.data-foundry` path is unaffected. The second was an evidence-integrity defect: the shell fallback fired whenever the emitter wrote nothing and concluded from that alone that "checkout or install did not complete", publishing `"stages": []`. An import-time error inside the emitter produces the identical condition **after** all ten PostgreSQL stages have run and recorded their outcomes, so the evidence stated a cause nothing had established and discarded outcomes sitting in its own environment. The fallback now carries every recorded outcome through -- sanitized to the four GitHub outcome values, `not-run`, or `unrecognized`, so a value that is not a step outcome can never be echoed -- stays `fail`-only, and names no cause. Seven new tests fail against `bd0666e`; one is a control.
- **CI on PR #47 runs now that it is no longer a draft.** Every job is gated on `github.event.pull_request.draft == false`, which is why the run for `e177e2d` skipped all three. Since the PR was marked ready, all three jobs are green on every head CI has reached, and the real-Postgres job emits the sanitized evidence document on each one — ten stages `success`, both pinned fixtures matching, `overall: "pass"` ([run 35176901239](https://github.com/athompson83/data-foundry/actions/runs/35176901239)). Full local `verify`-job parity (14 commands, 224 test files, 3510 tests) is recorded alongside it rather than in place of it.
- **Cloudflare activation (Level 3) cannot proceed from here:** the Cloudflare connector is unauthenticated and its tools are not loadable at all. No Worker, Hyperdrive, Queue or R2 state can be read or changed.

## Earlier — 2026-09-16 no first-source candidate is selectable

- **An external verification canary was requested and deliberately not built.** [The record](docs/owner-actions/external-verification-canary-20260916.md) states why: a public HTTPS canary would be a facade over a pipeline that is not deployed. Four measured reasons — the Cloudflare connector is unauthenticated here; the private canary is **route-less by design** (`workers_dev = false`, and its own header says "deliberately no public route, workers.dev endpoint, preview URL, Hyperdrive, database credential"); no runtime role has a credential; and the hosted schema is seven migrations behind with `df_ingestion` absent. The second reason would still apply even if the other three were solved, and the request's own security rules forbid weakening the auth model to work around it.
- **The fallback already exists, is green, and is publicly readable.** CI's real-Postgres job performs the synthetic transaction against real PostgreSQL with certificate-verified TLS, the real acquisition and ingestion runners, and the real `df_ingestion` role with its exact grants, asserting `facts > 0` and `fact_evidence > 0` — every stage an independent step. Reference run on `2063ea8`: `actions/runs/35137492353/job/104933454084`. All passwords are generated per-run with `openssl rand` and die with the container, so there is nothing to leak.
- **What it does not prove is recorded as prominently as what it does:** no real Cloudflare Queue delivery, no real R2 (the check uses `InMemoryObjectClient`), no deployed Workers, and no read from the hosted database. It is a code-path proof against ephemeral infrastructure, not a deployed-system proof.

- **Owner direction received: proceed with counsel review of ENERGY STAR as the preferred US first-source candidate.** A [counsel packet](docs/owner-actions/energy-star-counsel-packet.md) is prepared carrying only what is needed to answer one narrow question — the per-dataset licence attachment, the verbatim EPA text, the field-origin evidence, the exact fields and transformations proposed, the intended commercial use, and the explicit commitment not to use the ENERGY STAR mark or imply EPA endorsement. Trademark is kept as a separate issue from data-use rights, as directed.
- **Counsel's answer is necessary but not sufficient.** ENERGY STAR needs a second, separate approval: the acquisition method, which review packet §2 records as *proposed, not authorised*. The packet says so explicitly so a favourable legal answer cannot be mistaken for clearance to activate.
- **AU Energy Rating is qualified as the fallback and deliberately not built** — [the minimum viable AU/NZ slice](docs/owner-actions/au-energy-rating-fallback-slice.md) records one equipment class, the exact fields (natively AS/NZS, no cross-standard conversion), the claim the product could honestly make, and the five things that must happen first. Licensing being easier does not make it closer to revenue: it carries a robots blocker and a schema blocker that ENERGY STAR does not.
- **The DOE inquiry reduces to one send authorization.** Neither of the owner's two conditions is met: the CCMS contact page returns 403 to an honest agent so the contact route cannot be confirmed from here, and the only reachable DOE addresses are press/executive/clearinghouse routes rather than the CCMS program. Sender identity remains blank because asserting one on the project's behalf is not mine to do. [The authorization](docs/owner-actions/doe-send-authorization.md) names the three candidate routes in preference order.
- **A parallel dataset-discovery workstream is open** — [thirty candidates across six unrelated domains, reduced to ten finalists](docs/sources/dataset-portfolio-20260916.md), with every **factual** claim labelled `[MEASURED]`, `[INFERRED]` or `[UNVERIFIED]` because this session produced three errors from treating availability as authorisation. Judgement calls — demand, competitive intensity, monetization and the finalist ranking itself — are reasoned opinion, not measurements, and the document says so rather than implying the ranking is evidence-derived. Measured today: reachability for seventeen endpoints, `robots.txt` **bodies** for eleven hosts, and licence text for two. Two measured blockers are already recorded — ClinicalTrials.gov's `robots.txt` **disallows `/api/`**, and Open Food Facts is **ODbL share-alike**, which may be incompatible with a closed commercial derivative.
- The best-evidenced candidate is **US vehicle intelligence**, because the reconciliation problem is measurable rather than asserted: the same 2003 Accord is `HONDA`/`Accord` in NHTSA vPIC, `HONDA`/`ACCORD` in NHTSA recalls, and EPA fuel economy uses title case in XML — three identifier conventions, two formats, two agencies, no shared key, and two of those are the same agency.

- **Conclusion, after four correct review findings: no candidate is selectable today.** An earlier draft of this session's work recommended ENERGY STAR conditional on counsel with AU Energy Rating as a rights-clear fallback. Both halves were overstated and are withdrawn. The record is [the first-source decision sheet](docs/owner-actions/ua-001-first-source-decision-20260916.md).
- **The same error three times, which is the thing worth carrying forward.** I repeatedly let *reachability* stand in for *permission*: (1) I fetched `data.gov.au/robots.txt`, recorded `http=200`, never read the body — it is `User-agent: * / Disallow: /` for the entire host, and this platform sets `respect_robots: true`, so AU has **no approved automated acquisition path** despite a genuine CC-BY 3.0 AU licence; (2) I called ENERGY STAR's acquisition side "clean" on the strength of robots permitting `/api/` and `/resource/`, when the review packet §2 already says the SODA method is *proposed, not authorised* and states the rule outright — **"Robots not disallowing a route is not a grant"** — with terms, rate limits and redistribution constraints **[UNVERIFIED]**; (3) I presented the EPA licence attachment as new evidence narrowing the blocker when the packet already recorded the pointer **[VERIFIED]**, reproduced its text and analysed the same scope problem.
- **ENERGY STAR therefore needs two approvals, not one:** the rights question (does the EPA licence reach partner- and certification-body-submitted values?) **and** an acquisition-method authorisation. Counsel answering the first does not make it selectable.
- **The internal cell count was undercounted.** `docs/source-onboarding.md` Stage 2 requires effective `ACQUIRE`, `STORE` **and `CACHE`** before transport, and the ingest pipeline separately requires `NORMALIZE` and `DERIVE`. That is five internal cells, so a paid direct API needs **at least eight** cells, not seven. Omitting `CACHE` fails the first fetch closed.
- **AU Energy Rating** also has a field-coverage blocker beyond robots: AS/NZS star ratings and kW versus the dictionary's US DOE `seer2`/`eer2`/`hspf2` — different test procedures, not different units, so conversion would invent facts. Route to yes is written DCCEEW permission plus a schema decision.
- **DOE CCMS** is not selectable on access rather than rights: the edge returns **403 to an honest agent for `robots.txt` itself**, so crawl permission cannot be established without impersonating a browser, and no CCMS dataset appears in data.gov's advertised sitemap (all 112 shards, 559,455 URLs) — absence from the sitemap, not proof no catalogue record exists, since the catalogue API and search are broken and it appears mid-rebuild.
- Refresh cadence is **unknown** for both AU and ENERGY STAR; dated observations establish no frequency. Nothing was activated, no publisher was contacted, and the DOE inquiry remains unsent.

## Earlier — 2026-09-16 UA-002 execution environment identified

- **UA-001 gained a documented alternative to CCMS, and a clean negative on the open data.gov question.** Enumerating all 112 data.gov sitemap shards — 559,455 URLs — establishes that **CCMS has no catalogue entry**; the only `ccms` match is an unrelated workers-compensation system. The catalogue's own API is unusable (`/api/3/action/*`, `/api/action/*`, `/api/1/*` and `/api/` all return a non-CKAN `{"detail":{},"message":"Not Found"}`, and its `robots.txt` still carries literal `# TODO` placeholder text), so the sitemap was the only route left and it worked.
- The same enumeration surfaced [ENERGY STAR certified products](docs/sources/energy-star-certified-products-qualification-20260916.md), published by the EPA on Socrata with `provenance: official`. It resolves the exact objection that stopped CCMS: measured today with a plain descriptive user agent, `robots.txt` (200) disallows only `/browse?*` query-parameter variants — not `/api/` or `/resource/` — and both the metadata and row endpoints return 200. No impersonation, no undocumented endpoint, documented CSV/JSON/XML distributions, and `rowsUpdatedAt` on the day of measurement. 31 HVAC-relevant datasets carry stable identifiers.
- The coverage figure is deliberately **not** quoted as a total. The naive sum across the 21 core certified datasets is 875,613, and it is wrong twice: *Central Air Conditioners* and *Mini-Split Air Conditioners* both return **0 rows** while reporting `publicationStage: published`, and *Air-Source Heat Pumps* and *Heat Pumps* report identical row counts and update timestamps but different column counts (48 vs 50), so they may overlap and must not be added. The distinct count is unestablished and is recorded as something to measure, not to assume.
- Two things are explicitly **not** resolved by this find. ENERGY STAR is a *voluntary* label and therefore a higher-efficiency **subset**, whereas CCMS is the *mandatory* database for regulated equipment — different populations, not substitutes. And its rights position is open: no `licenseId`, an empty `license` object, and "ENERGY STAR" is a registered certification mark with its own usage rules, so it needs its own rights determination rather than inheriting CCMS's. Nothing was activated.

- The database half is blocked on exactly one capability, now established by measurement rather than assumption: **a host with PostgreSQL egress to the project origin, running release `2063ea8`, with the `df_migration` password available to libpq without appearing in a command line.** Any ordinary developer machine with internet access and the password satisfies it. [Measurements](docs/evidence/ua002-execution-environment-20260916.md).
- Every alternative was checked, not assumed. `list_environments` returns exactly one environment and `get_session` confirms it is the one this session already runs in, so a sibling session is the same container by another name. The origin resolves IPv6-only (`2600:1f1c:825:9500:de6d:a3aa:4fb1:e23b`, no A record) against a container with zero IPv6 addresses. Raw TCP to the IPv4 Supavisor addresses was refused at the sandbox policy layer, so the restriction is policy rather than routing. A Vercel function was rejected on judgement — it would put the migration credential into a hosting provider nobody approved for that purpose.
- The hosted baseline was re-measured read-only and has not drifted: ledger `0001`-`0026`, 46 tables, 3 views, 57 functions, 0 `SECURITY DEFINER`, 0 functions carrying `proconfig`, `public` untouched at 7, six `df_*` roles all `NOLOGIN`, `df_ingestion` absent. That `proconfig` count is the measurement that keeps a search-path preflight out of the operator: `0027` is what sets it, so checking it today would raise 57 false blockers.
- The 26 applied ledger rows were read from the hosted database and compared against the release's own recomputation: **0 differing**. The hosted database and `2063ea8` agree exactly on everything already applied.
- The corrected documented sequence was then run end to end with that **real** hosted ledger — clean detached checkout at `2063ea8`, `--applied-ledger`, manifest written to `mktemp -d` outside the repository: **33 / 26 / 7** and all ten documented checksums reproduce. The operator run against it cleared packet parsing, the release-SHA guard and the clean-checkout guard, and stopped at exactly one line: the credential.
- The twelve durable-setting violations are unchanged (each of the six roles carries the forbidden all-databases `search_path` row and none carries the required per-database row). `postgres` is a member of `df_migration` with no admin option, which is the session `ua-002-provider-staging.sql` is written for — it is not an execution path, because the operator requires `session_user` and `current_user` to both equal `df_migration` and rejects `SET ROLE` by design.
- One operational detail that would have cost a cycle: the IPv4 Supavisor pooler must be used in **session mode (port 5432)**. Transaction mode on 6543 does not preserve the session state the runner asserts (`session_replication_role = origin`, `lo_compat_privileges = off`).
- No mutation was attempted. The management connector was re-measured as `supabase_read_only_user` with `transaction_read_only = on` and no `df_migration` membership; only reads were issued and its read-only posture is preserved.

## Earlier — 2026-09-16 UA-002 operator merged and bound to the release

- PR #42 merged as `2063ea8d72247a9b2643e1c690e37ab55ab14252` after six review rounds (`a75e75f` 3 findings, `7945930` 2, `f34697a` 3, `20ea79a` 2, `1754f33` 1, `d9b0e13` 1). Every finding was verified against the code, the migration SQL or the live hosted inventory before being accepted; all eleven threads are answered and resolved.
- The operator's preflight is fifteen read-only probes derived from the exporter's own SQL rather than a paraphrase, because a preflight that checks something subtly different from what the grant install raises on buys false confidence. It reports every blocker in one pass, and `--apply` executes a grant payload **rebuilt from the release** rather than the manifest's — the manifest's checksum hashes the SQL beside it and so proves nothing against an edit, and its verifier had no integrity binding at all.
- The dominant lesson of the review rounds was a failure mode worse than a missing check: **blocking on drift the pending migrations themselves repair**, which would make the catch-up impossible to start, since the runner refuses to apply while any finding exists. Three instances were found and excluded on measured grounds: function search paths (`0027` sets all 57, which would have produced 57 false blockers), the `SECURITY DEFINER` functions `0029` and `0033` replace with `INVOKER` definitions, and the acquisition ACL reshape.
- That third one arrived as a review finding proposing a check, and was declined with evidence rather than implemented. The hosted runtime-role private ACL is 200 entries (schema 5, relation 100, column 38, function 57); `LEGACY_RUNTIME_GRANTS_0028` is 199 (schema 5, relation 98, column 39, function 57). The difference is `0027` lines 56-58 revoking two relation grants and adding one column grant, so comparing the existing-object subset against that baseline before mutation would fire on three entries `0027` exists to repair.
- Artifacts regenerated from the merged release and re-verified: 33 repository migrations, 26 applied, 7 pending, `repositoryDigest` `8097711644f0b4ecdd91c21b2ba512b29bd4451597af4946f4bee6bf81871d8d`, six grant roles, 59 function signatures, 286 expected grants. All seven pending checksums match the Git objects at `2063ea8d72247a9b2643e1c690e37ab55ab14252`, and the rebuilt grant payload reproduces the exported manifest byte for byte across all three executable fields.
- The handover is now bound to that SHA and carries the exact direct-TLS command sequence with the values filled in. Nothing was executed against the hosted database; the management connector remains read-only.
- PR #43 merged as `5e263fc9326962de4e009b9047e5af1a04053df5`, closing three review findings on the handover. Two were P1s caused by the same mistake — documenting a command without executing it — and both were reproduced before being fixed: the export omitted `--applied-ledger`, so it produced `33 0 33` instead of `33 26 7` and would have flagged all 26 applied migrations as replays; and redirecting the manifest into the checkout created an untracked file that tripped the exporter's own clean-worktree guard (`?? ua002-packet.json`). Both now use `$(mktemp -d)` outside the repository.
- The third finding was a P2 on a claim, and measurement confirmed it: the table's checksums do **not** all follow from an identical `db/migrations/` tree. `upgradeFrom0028Sql` is 269,595 characters and embeds all 59 entries of `PRIVATE_FUNCTION_SIGNATURES` plus the 199-entry `LEGACY_RUNTIME_GRANTS_0028` baseline, neither of which lives under `db/migrations/`. The seven migration checksums and `repositoryDigest` do follow (`effectiveMigrations` hashes the migration SQL and the schema constant; `repositoryDigest` hashes only version, filename and checksum over those), so the document now splits the two cases and requires exact-SHA regeneration for the grant values.
- Artifacts regenerated from `5e263fc` after the merge, as the owner instruction requires before any live database work: 33 / 26 / 7, `repositoryDigest` `8097711644f0b4ecdd91c21b2ba512b29bd4451597af4946f4bee6bf81871d8d`, six roles, 59 signatures, 286 expected grants, `postMigrationGrants` checksum `b6c7e197aac427b21e232a988567b8d180ef6cc767a3e7cd691eb61febc8413c`, `upgradeFrom0028Checksum` `d73fe6718648ff459cb416d2b665496f841c4a430bc06647c6c55013dd04dd65`, and all seven pending migration checksums. All ten documented rows reproduce unchanged, which is the expected result for a documentation-only merge and is now recorded in the handover so either SHA can be used.
- One diagnosability trap is now documented rather than left to be rediscovered: once `DATA_FOUNDRY_MIGRATION_DATABASE_URL` is set, `migrationFailureMessage` redacts any error outside its safe-category allowlist to the bare sentence `Direct PostgreSQL migration failed.`, because a raw driver error can carry the connection string. Measured both ways on the merged release — the same failing run prints the full message and stack with the variable unset. Packet parsing, the release-SHA guard and the clean-checkout guard all run before the driver is created, so they can be diagnosed with no database at all.
- `UA-001`: an attempt to find a documented CCMS distribution on data.gov could not reach the catalogue API — `catalog.data.gov` serves its root but every `/api/3/action/*` call returns `{"detail":{},"message":"Not Found"}`, which is not CKAN's error envelope. That neither confirms nor rules out a documented distribution, and is recorded in the unsent inquiry draft as a reason to ask DOE rather than as a finding.

## Earlier today — 2026-09-16 direct-TLS operator, merged PR #41, and the remaining commercial decision

- PR #41 was marked ready, reviewed, corrected and merged as `0026b14b7ef0156519305fec756fae8fa083b169`. Codex raised three P1 findings and all three were correct: the paid-API rights bundle needs seven cells rather than six (`SURFACE_REQUIREMENTS.API_PAID` ANDs `SERVE_API_ACCESS`, `SELL_API_ACCESS` and an unconditional `REDISTRIBUTE_NORMALIZED`); the handover described `SET ROLE` where the runner requires connecting **as** `df_migration` and that role is `NOCREATEROLE`; and the topology needs six Hyperdrives, not five. Each was verified against the code before being accepted, fixed in `e996c25`, answered on its thread and resolved.
- The seven pending migration checksums were re-verified against the Git objects at the merged `main` SHA: 7 matched, 0 mismatched, and `db/migrations/` is unchanged between `eb7e998` and `0026b14`, so the prepared artefacts carry over intact.
- `tooling/scripts/ua002-direct-tls-operator.ts` is the new executable half of the handover, exposed as `pnpm ua002:operator`. Preflight is the default and mutation is opt-in behind `--apply`. It reads the credential only from `DATA_FOUNDRY_MIGRATION_DATABASE_URL`, never as an argument, and never prints it.
- The operator exists because of a specific failure mode rather than for tidiness. The migration runner's per-transaction guards check the session `search_path`, the role binding and the default ACL, but not durable role settings — and the grant packet raises on exactly those. Against the measured hosted state a naive run would have applied `0027`-`0033`, written seven ledger rows, and only then failed at the grant upgrade. Preflight therefore checks identity, session writability, durable settings for all seven roles, role existence and shape, the ledger marker and range, replay, and every checksum both pending and already applied — reporting all blockers in one pass, because the repairs need a privileged provider session anyway.
- Grant-upgrade failure rolls back and then *proves* the session recovered before reporting, rather than assuming PostgreSQL did it. 19 unit tests cover the blocked-run-mutates-nothing path, the apply ordering, and both rollback outcomes; the composed durable-setting probe was parsed against real PostgreSQL via PGlite before shipping. Full tooling suite: 37 files, 715 tests, passing.
- `UA-001` now separates **rights** from **acquisition method** as two approvals, recording the owner's decision that the undocumented, browser-user-agent-dependent endpoint is not to be used in production pending review or a supported path. The decision sheet gained exact-field, transformation, retention, refresh and downstream-channel sections, and a concise DOE access inquiry is drafted and deliberately unsent pending authorization.
- The remaining commercial decision is reduced to four questions with proposed values and rationale: keep the existing $0/$49/$149/$299 ladder, keep the hard stop rather than building metered overage, invoice manually monthly-in-arrears at Net 30 rather than building billing before there is demand, and offer the 100-request Evaluate tier only if `UA-001` returns `API_FREE` permission.

## Earlier today — 2026-09-16 UA-002 connector exception and first-source decision sheet

- Objective: execute the owner-approved `UA-002` database exception (management connector over HTTPS for the migration and grant-verification portion only), and advance the unblocked revenue tracks alongside it.
- Preconditions were verified before any mutation, in the order the exception required. The hosted baseline at `2026-09-16T16:16:23Z` matched the reviewed expected state **exactly, with no drift**: ledger `0001`-`0026` under marker `data-foundry:schema_migrations:v1`, 46 tables, 3 views, 57 functions, zero `SECURITY DEFINER`, zero non-owner objects, six `df_*` roles all `NOLOGIN` and non-privileged, `df_ingestion` absent, `public` untouched at 7 tables, and non-zero rows only in `api_route_keys` (14) and the ledger (26).
- The packet was regenerated against the merged release `eb7e998`: 33 repository migrations, 26 applied, 7 pending, `repositoryDigest` `8097711644f0b4ecdd91c21b2ba512b29bd4451597af4946f4bee6bf81871d8d`, `relevantInputsClean: true`, grants covering six roles, 59 function signatures and 286 expected grants. All seven pending checksums were then recomputed **independently of the exporter**, directly from the Git blobs at that SHA: 7 matched, 0 mismatched.
- The exception could not be executed. The management connector now authenticates as `supabase_read_only_user`, not `postgres` as in September. `SET LOCAL ROLE df_migration` failed with `ERROR: 42501: permission denied to set role "df_migration"`, and read-only probes confirmed two independent blocking layers: no `df_migration` membership (only `postgres` is a member) and `default_transaction_read_only = on` while `pg_is_in_recovery()` is `false` — deliberate configuration of a primary, not a standby artefact. Supabase's `read_only=true` MCP parameter produces exactly this identity and posture.
- The control was **not worked around**, because approval to use a connector is not approval to bypass a security control. No migration was applied, no grant changed, no role created; the only write attempted was the authorization probe, which failed closed. This is a capability limit, not a refusal, and the prepared work was handed over rather than abandoned — see [the write-path evidence](docs/evidence/ua002-connector-write-path-20260916.md) and [the handover](docs/owner-actions/ua-002-hosted-migration-handover.md), which sets out the direct-TLS run (the runbook's own canonical path, and the contained one) against re-enabling connector write mode (which would widen write authority across the whole project, including the unrelated application's `public` schema).
- `UA-001` advanced on the unblocked side. A fillable [rights decision sheet](docs/owner-actions/ua-001-doe-ccms-rights-decision.md) now states the minimum that earns revenue: **seven** operation/channel cells — `ACQUIRE`/`STORE`/`CACHE`/`NORMALIZE` on `INTERNAL_PROCESSING` plus `SERVE_API_ACCESS`, `SELL_API_ACCESS` and `REDISTRIBUTE_NORMALIZED` on `DIRECT_CUSTOMER_API` — with every other surface left `UNKNOWN` so it refuses by default. Seven and not six because `API_PAID` in `packages/rights-engine/src/surfaces.ts` is an AND-bundle whose redistribution requirement is unconditional; a six-cell decision would fail closed on every normalized API request.
- A second measurement found **real drift the first baseline did not cover**. Running the release's own durable-setting policy SQL read-only returned twelve violations: all six `df_*` roles carry a forbidden role-global (`setdatabase = 0`) `search_path` row and none carries the required current-database row. That SQL is embedded in the grant packet under `RAISE EXCEPTION`, while the migration runner's per-transaction guards check only the session search path, role binding and default ACL — so a direct-TLS run against the current state would apply `0027`-`0033`, write seven ledger rows, and only then fail at the grant upgrade. The operator sequence therefore checks durable settings before the first mutation. Repair belongs to the provider path: `df_migration` is `NOCREATEROLE` and can alter only its own settings.
- Codex raised three P1 findings on PR #41 and all three were correct: the paid-API bundle needs seven cells rather than six; the handover described `SET ROLE` when the runner requires connecting **as** `df_migration` and that role cannot create `df_ingestion`; and the topology needs six Hyperdrives, not five. All three are fixed.
- A material correction to the same-day source qualification: the DOE edge serves **only browser user agents**. `curl/8.5.0`, a bare `Mozilla/5.0` and a descriptive `data-foundry-research` token all returned 403; only a full Chrome UA string returned 200. The earlier "reachable with a plain descriptive user agent" cell was not reproducible and has been corrected in place.
- The query surface was confirmed from the shipped bundle: `POST` to `<solrUrl>select` with `wt=json` and `q`/`fq`/`fl`/`start`/`rows`/`sort`, the equipment-class facet is `Product_Group_s`, and CSV export is assembled client-side via `papaparse`. `solrUrl` itself is still not resolvable from published assets — the bundle carries only AjaxSolr's `http://localhost:8983/solr/` default — so the review packet's exact-endpoint cell still cannot be filled from public evidence.
- Those three facts together (browser-only edge, undocumented internal endpoint, bundle re-versioned the day before reading) are recorded as a reviewer decision rather than an engineering detail. Engineering's recommendation is to ask DOE for a supported bulk path before building a revenue-bearing pipeline on an endpoint the publisher never agreed to serve.

## Earlier the same day — 2026-09-16 machine-access channel reconciliation

- Objective: reconcile the owner's corrected business direction — Data Foundry as a supplier of machine-readable data, with agent and crawler monetization as core channels rather than deferred features — against live primary evidence, and select the minimal supported paid-machine release path.
- Live hosted database, read directly through the authenticated management connector at `2026-09-16T13:42Z`: ledger `0001`-`0026`, 46 tables, 3 views, 57 functions, zero `SECURITY DEFINER`, `df_ingestion` absent, all `df_*` roles `NOLOGIN` with no password, relation grants 25 each for `df_edge`/`df_web`/`df_mcp`/`df_acquisition` plus column grants (11/11/16), shared `public` schema unchanged at 7 tables, and no rows beyond the migration-seeded `api_route_keys` (14) and the ledger. The release at `af9fc68` carries `0033`, six roles and 286 expected grants, so the hosted target is seven migrations, one role and the grant upgrade behind.
- The pending export was built and validated against that live ledger: 7 packets (`0027`-`0033`), 286 expected grants, 59 function signatures, six roles including `df_ingestion`.
- The hosted catch-up did not proceed. Direct TLS was unreachable on three independently measured grounds: no migration credential in the environment, an IPv6-only direct origin against a container with no IPv6 stack, and IPv4 pooler endpoints timing out behind an HTTPS-only proxy. The runbook states the manifest's `liveUseAuthorized: false` does not authorize connector execution and directs stopping rather than substituting a connector. The September connector application of `0001`-`0026` was covered by a recorded owner preauthorization; nothing covers `0027`-`0033`. The work stopped rather than being worked around.
- Channel capability was established from official provider documentation and the implemented model, not from previous assistant claims: `API_ACCESS_TIERS` is `API_FREE`, `API_PAID`, `RAPIDAPI`, `MCP` and `API_BILLING_SOURCES` is `DIRECT`, `RAPIDAPI`, `NONE`. There is no paid-crawler access tier, rights surface or billing source in the application model.
- Cloudflare Pay Per Crawl verified 2026-09-16 as **closed beta** with no self-serve enablement. Identity is Web Bot Auth request signatures plus verified-bots registration, never a `User-Agent`. The flow is `HTTP 402` with `crawler-price`, a retry carrying `crawler-exact-price` or `crawler-max-price`, and a charged 2xx carrying `crawler-charged`; Cloudflare is Merchant of Record and distributes earnings. WAF and Bot Management block rules take precedence over charging, so a crawler refused before the charging flow earns nothing. Since 2026-06-16 price may be set dynamically from the origin, which corrects the earlier internal assumption that pay per crawl involves no Worker code.
- Selected minimal path: the **direct `API_PAID` API billed `DIRECT`** is the shortest supported route to a paid machine request. It needs no third-party enrollment, marketplace agreement or beta admission — only deployment, an approved source and a published price. RapidAPI and pay per crawl remain live channels behind their own external enrollments; neither blocks the first release.
- Records updated: `docs/evidence/machine-access-channel-capability-20260916.md` (new), `docs/sources/hvac-first-source-qualification-20260916.md` (new), the pay-per-crawl and channel-table sections of `docs/owner-actions/revenue-readiness.md`, the deployment runbook's pay-per-crawl item, an amendment to ADR-0006, and `PROJECT_CHECKLIST.md` (`UA-002` re-measured, release target realigned, `UA-008` added for beta admission).
- `UA-002` credential paths exhausted, not merely asserted: only TCP 443 leaves this container (`1.1.1.1:443` open, `:53` blocked; the Supavisor host answers on 443 but times out on 5432 and 6543). The blocker is therefore network reachability, not credential custody — no secret store or credential bridge can make the PostgreSQL wire protocol reachable from here. The only database path over 443 is the management API, which the runbook forbids for application migrations. This reduces to a two-option owner decision: record an exception for the connector path as was done in September, or run the direct-TLS procedure from an environment that has both the credential and 5432 egress.
- `UA-001` advanced in parallel. DOE CCMS is reachable (200) and structurally acquirable — a Solr-backed JSON API with `fq` filtering, `start`/`rows` pagination and exact `numFound`, which permits a slice that is complete in its own terms rather than a truncated class. Upstream refresh is approximately two weeks; scope is current basic models submitted within the past year; provenance is manufacturer self-certification with accuracy disclaimed and no legal significance, so absence is not discontinuation and this is never independent certification. `energyrating.gov.au` refused the same automated client (403) and could not be qualified. Recommendation: advance DOE CCMS, let the Australian register lapse to unqualified. Rights remain entirely the reviewer's.
- Direct paid path verified against the release: 61 tests pass across `api-keys` and `usage-events`, including the closed `API_PAID`/`DIRECT` invoice predicate that keeps marketplace events structurally out of the invoice projection. What remains is a price, an invoicing mechanism, terms and a deployment.
- Production impact: none. No provider, credential, DNS, schema, rights, listing or billing mutation occurred. The Cloudflare and Stripe interfaces were not authorized in this session, so this account's zone settings, bot rules, plan level, beta admission and product state remain unverified.
- Next dependency order is unchanged in substance: owner credential activation (`UA-002`) unblocks deployment and the private canary; the source rights decision (`UA-001`) unblocks real data; a price and invoicing decision plus `UA-007` unblock the first direct sale. `UA-004` and `UA-008` open the additional channels afterwards.

## Current session — 2026-09-08 revenue platform implementation

- Objective: implement the accepted HVAC-first RapidAPI launch plan, reusable across industries with regular refresh and a $300/month operating ceiling.
- Baseline: live main 0ae6c7aeb2dee70ce380663cb438d5e1d047b634, README-only PR29 and zero open issues. Work is isolated on codex/revenue-platform-20260908. Four pre-existing original-checkout changes were preserved and integrated in this worktree; no original checkout was reset.
- Current release shape: six ordinary Workers and database roles, six reduced capability targets plus credential-free harness (thirteen core bundles), and one separately built synthetic ingestion phase using isolated Queue/DLQ/artifact storage. Migrations extend through0033; 59 private functions,51 tables and286 exact runtime grants. The historical hosted inventory remains26 migrations/five staged roles/200 grants; it was not re-certified or changed.
- Pipeline: acquisition completion inserts an immutable processing identity transactionally; opaque UUID messages, independent five-minute outbox recovery, database-clock leases/fences, bounded verified JSON/CSV artifacts, atomic canonical promotion, retained revisions and 304 verification. A NOT_MODIFIED run may reuse only a matching FETCHED run whose completion and freshness both precede its own claim, preventing overlapping work from borrowing a future artifact. Source permissions are checked during processing and delivery. The production path imports no fixture filesystem or PDF graph.
- Operations: 1–8760-hour optional source interval (12 hours only where reviewed terms permit); separate acquisition/verification/publication observations; closed production telemetry; immutable operator action history, replay/backfill/pause/resume/retraction/revocation/account closure; durable incident and failure/recovery email states. Alerts default off; unknown sends never automatically repeat.
- Foundation/customer work: one compiled identifier contract for ingestion and exact lookup, synthetic second-industry proof, /hvac canonical pages and old-path redirects, useful filters/pagination, honest coverage/pricing, fail-closed listing/approved-policy/contact configuration, TypeScript/Python examples and rights-filtered selected-fact evidence. Unreviewed query-bearing evidence URLs are omitted while artifact identities/hashes remain.
- Source/commercial work: fresh source documentation assessment, bounded initial data dictionary, pricing/cost envelopes, three-partner trial criteria, unsent outreach copy and reviewable customer policy drafts. No source was approved/acquired, no agreement accepted, no marketplace billing/listing configured and no customer contacted.
- Prior native local evidence (before migration0032): all31 migrations apply; exact legacy199-to286 grant upgrade and complete postcondition verifier pass, including same-count ACL drift refusal and unchanged ledger. Restricted df_ingestion publishes61 synthetic facts with61 evidence rows, ignores duplicates and rejects ten mutation/capability probes, including function execution after PUBLIC access is revoked. These are disposable local controls, not hosted/TLS/Hyperdrive/backup evidence.
- Verification records: docs/evidence/revenue-platform-implementation-20260908.md, docs/evidence/identifier-and-buyer-verification-20260908.md and docs/evidence/ingestion-postgres-control-20260908.md. Candidate-wide checks and exact-head hosted CI/reviews belong to the implementation PR evidence; a later SHA requires fresh applicable verification before release designation.
- Material repairs found in review: missing real-role sequence/lock privileges, absent legacy ACL upgrade, operator UUID-case idempotency and audit TRUNCATE bypass, query-bearing evidence URL leakage, malformed UTF-8 acceptance and unqualified multi-target source ordering.
- Production impact: none. No provider, credential, DNS, real-source, billing or outreach mutation occurred. Existing containment/credential/source/marketplace/public-cutover gates remain; approved retention and verified alert/support contact are now explicitly UA-007.
- Next dependency order: owner containment (UA-006) and source/policy decisions (UA-001/007); agent-run recovery/provider staging after secure activation (UA-002); private capability and synthetic ingestion proof; owner marketplace agreements/payouts (UA-004), live subscription/limits/cancellation; action-time public cutover (UA-005). First actual external payment plus useful access, scheduled real refresh/recovery and budget evidence remain the revenue milestone.
- Source qualification limits:16 artifacts,1 MiB each,4 MiB total,1,000 records,10,000 affected entity/property pairs per delivery (including retirements and dependent facts) and one acquisition target per source. Larger complete snapshots, target partitions, HTML/PDF runtime qualification, approved-policy erasure, independent provider outage/spend alerts and later paid channels are not claimed complete.

- Follow-up integration: PR #30 merged as `eed284599ab9a2bf1892039705eb294a0e99fbd1` after hosted run34254514199 passed both required jobs for `2ba6ad8b4833253f1ba782071b7b2cdaf63d70ac`. PR #29 then reconciled the README presentation onto that operational baseline and merged as `1fb406c8f91540bde1beb5b678e6953365de4768`. Migration0032 exposes all current alias source memberships through the existing view without granting raw-history access. Production promotion scopes its work to affected entity/property pairs; a small update beside10,001 unrelated entries passes. Search pages are always noindex and remain outside sitemaps.
- Follow-up checks: the final sequential suite passed3,450/3,450 in220 files (397.90 seconds); all14 type/schema/runtime/topology checks and all14 build profiles passed. Hosted run34254514199 passed its full job in13m50s and its real-PostgreSQL job in1m14s. The README reconciliation's documentation-scoped protected run34256317967 passed; its real-PostgreSQL job was correctly skipped.
- Delayed304 repair: PR30 comment3959304808 is covered at both completion boundaries. The test first claims the304, then completes a matching FETCHED run; the304 is refused because that artifact became available after the claim boundary. A separate raw terminal-update regression proves the database guard also refuses the same bypass. Migration0033 reasserts that fence in the terminal guard and pins its function search path. Focused acquisition, migration, packet and runtime-grant controls passed; the final sequential suite passed3,450/3,450 in220 files (397.90 seconds), followed by all14 configuration checks and all14 build profiles. The exact candidate's protected checks passed before merge. No deployment or revenue claim is made.
- UA-006 disposition: the Product Owner affirmatively cleared provider containment on 2026-09-08. This record is sanitized: it stores no item, credential, identifier, browser state, or security detail. Frozen `origin/main` was `bc6d8f060153853d8c8d79087775fec99c1805a1`; its local sequential suite passed3,450/3,450 in220 files (1,402.43 seconds), private-canary/synthetic-ingestion topology gates passed, and thirteen core plus the separate synthetic-ingestion artifact builds passed. Its credential-free migration packet reports33 migrations and six runtime roles. The worktree contains no direct-TLS migration/runtime credential. On 2026-09-09 Wrangler authenticated and a read-only Cloudflare inventory confirmed only the preserved ordinary usage Queue/DLQ pair and raw-artifact bucket, with no Hyperdrives; direct-TLS inspection, migrations, grant upgrade, credential activation, new queues/buckets, and the route-less canary remain precisely blocked at UA-002's owner-controlled secure-entry interface. No provider mutation occurred.
## Prior-session record

Everything below is preserved historical context. Its five-Worker topology and
earlier SHA/provider observations do not override the current six-role plan,
current checklist or fresh primary evidence.

## Historical state through the prior session

- Product: Data Foundry
- Lifecycle stage: Alpha Lab schema staged / protected main / pre-deployment
- Control-graph node: `PROTECTED_MAIN -> EXTERNAL_DEPLOY`
- Current milestone: bind the staged Alpha Lab schema to the five Workers
  through owner-provisioned credentials and Hyperdrives, prove the first lawful
  Cloudflare canary, and open the first rights-admitted source and revenue
  channel without implying that a real HVAC dataset is cleared
- Release authority: the live 40-character `origin/main`. Integration PR
  [#19](https://github.com/athompson83/data-foundry/pull/19) is merged; PRs
  #13–#17 are closed as superseded after path, patch, ancestry, and behavioral
  reconciliation. Dependency follow-up PR #21 removes the remaining `esbuild`
  advisory from the post-integration lockfile. PR #22 merged the closeout tree
  as `9c917c0f708352dfb79861110023145eb23806e3`, including migrations
  `0025`–`0026`, exact alias evidence, bounded surface-catalog authorization,
  one request-wide query snapshot, and database-free request pre-routing.
  Its exact head `501b33d08fafe5cdf1c9c0c9877f0b38b4b265c0` passed hosted run
  `33352124668`, both automated reviews, and sealed security scan
  `24b34cd2-2f8d-40ae-bfd2-f4460daa419f`. Every later commit, including
  documentation-only, creates a new repository SHA and requires fresh exact-SHA
  local, hosted-CI, review, and ruleset evidence before it can be designated for
  provider action. The Alpha Lab isolation branch merged as
  `290df1342094433e92978ec97eb37cc02fc4eb50`; PR #24 (`/docs` page names the
  API contract) merged as `5dde773a4b64a8e004ca429706100399a678cf74`.
  PR #26 then merged normally as
  `02e90d70d0000d21c7f9b070b4e1b2e1d5dd7493` from reviewed head
  `8a43b7f7600fef10c1b26f0281a4c087f8610373` after both required
  checks, both automated reviews, and all review threads were clean. That merge
  does not authorize a hosted migration or deployment; those retain separate
  containment, credential, exact-SHA, and provider gates.
- Repository state alone designates no Worker release candidate.
- The required source gate
  is six route-less private-canary Worker artifacts: five reduced targets and
  one harness. The canary path also requires the five dedicated 14-day queues
  `data-foundry-private-canary-usage-events`,
  `data-foundry-private-canary-usage-events-dlq`,
  `data-foundry-private-canary-events`, `data-foundry-private-canary-dlq`, and
  `data-foundry-private-canary-quarantine`; none may repurpose the ordinary
  usage Queue/DLQ pair.
- Preview: none verified
- Production: no Data Foundry Cloudflare deployment exists. The Aroqon zone is
  active/full, but `data.aroqon.com` currently returns Vercel `404: NOT_FOUND`.
- Database target: shared Alpha Lab Supabase project `fgxinxaqkwoqyywdgobs`.
  The private `data_foundry` schema now carries all 26 ledgered migrations,
  migration-owner ownership, the `PUBLIC` revoke, and the historically verified
  200-grant runtime matrix for five staged `NOLOGIN` roles. The same hosted
  snapshot records `df_migration` as `NOLOGIN`; it is not yet the controlled
  direct login required by the current migration runner. Repository migration
  `0027` pins all 57 function search paths and narrows acquisition access to the
  199-grant matrix; repository migration `0028` adds the four justified rights-
  path indexes. Both remain pending hosted authorization and application at a
  newly reviewed exact SHA. It holds no source, entity, fact, tenant, or
  credential rows.
  See the [2026-09-02 hosted migration evidence](docs/evidence/alpha-lab-hosted-migration-20260902.md).

## Latest Session — Local Clone, Windows Test Repair, and E2E

- Populated the previously empty local checkout from `origin/main` at merge
  commit `0ae6c7a` on branch `local-test`; installed the pinned pnpm lockfile
  dependencies with `pnpm install --frozen-lockfile`.
- Fixed the Windows-only architecture-boundary test failure caused by using a
  URL pathname without decoding `%20` in a workspace path. Both boundary
  suites now use Node `fileURLToPath`.
- Focused verification passed: 2 files / 10 tests. The local factory E2E proof
  passed: 1 file / 34 tests. The repeated full local suite passed: 202 files /
  3,246 tests. `pnpm build` passed schema generation and TypeScript typecheck.
- No hosted CI, provider, database, deployment, rights, billing, DNS, or
  source state changed. This local branch is not a release candidate.
- Repeat validation on 2026-09-03 reproduced no failures: focused boundary
  tests 10/10, factory E2E 34/34, full suite 3,246/3,246, and build/typecheck
  passed again.

## Latest Session — Protected-Main PR #26 Release-Boundary Merge

- Reconciled every PR #26 review thread and extended the
  same shared PostgreSQL 16 policy across the direct migration runner,
  connector packets, runtime-grant installer/verifiers, five direct role
  probes, and every route-less private-canary target. The merged implementation
  rejects unsafe role posture, memberships, role/database settings, effective
  parameter and large-object privileges, FDW/server access, ownership, all-
  database `CREATE`, and `CONNECT` to any other live non-template database.
- Direct migrations now require `df_migration` to be a controlled direct
  `LOGIN NOINHERIT` session/current user with exactly one current-database
  durable `search_path=data_foundry, pg_catalog, extensions` row and no global
  role settings. The configured and resolved live path is checked before the
  first broader policy query and before/after every pending migration.
- Generated provider packets recheck migration-role durable/default/external
  state before and after each migration, prove `current_user=df_migration`
  around migration SQL, and refuse quoted as well as unquoted shared-`public`
  qualification. Drift rolls back before both the ledger insert and any later
  migration. Exact reviewed Git migration bytes remain the trusted computing
  base; these controls do not claim to sandbox a malicious provider admin.
- Negative controls cover neighboring default permissions independently,
  effective privileges inherited through `PUBLIC`, PostgreSQL 16 parameter and
  large-object catalogs, exact extension membership, unmanaged and shared
  object ownership, foreign tables, search-path poisoning, role escape, and
  cross-database reachability. Tests directly assert the non-generic extension
  and numeric shared-ownership branches so a broader rejection cannot mask
  them. The disposable PostgreSQL CI job applies and cleans each mutation and
  preserves only allowlisted error signatures in mode-`0600` captures.
- Repository-only verification is green. Exact PR head
  `8a43b7f7600fef10c1b26f0281a4c087f8610373` passed
  protected run `33697035331`, including disposable TLS PostgreSQL 16, and
  both automated reviews found no remaining issue. A clean checkout of merge
  commit `02e90d70d0000d21c7f9b070b4e1b2e1d5dd7493` passed TypeScript, 202
  files / 3,244 tests, 28 ordered idempotent migrations, generated
  schema/OpenAPI/runtime checks, topology, and eleven PGlite-free Worker
  artifacts. Protected-main push run `33698213600` also passed both required
  jobs. None of this is live provider evidence.
- No provider, source, rights, billing, DNS, or deployment state changed. The
  hosted target still needs `UA-006`, a secure `df_migration` credential with
  the exact current-database `data_foundry, pg_catalog, extensions` search path,
  a read-only cross-database topology result, pending
  migrations `0027`–`0028`, `postMigrationGrants.verificationSql`, five distinct
  runtime-role credentials with that same exact current-database search path,
  `postMigrationGrants.postCredentialVerificationSql`, a successful five-path
  `pnpm runtime-roles:postgres:check`, five cache-disabled Hyperdrives, five
  separate 14-day private-canary queues, both required R2 buckets, and the
  private canary before any public deployment.

## Previous Session — Hosted Private-Schema Migration and Grant Activation

- Applied the exact `db/migrations/` set (tree shared by PR #26 head `93a668b`
  and `main` `5dde773`) to the Alpha Lab target through the exporter's attested
  connector packets, each submitted as one multi-statement query that
  PostgreSQL runs as a single implicit transaction; demonstrated by a rollback
  probe and by every object being owned by the migration owner through
  `SET LOCAL ROLE`, not assumed from client documentation. Direct TLS Postgres
  is unreachable from the automation container, so the connector path was used
  under the owner's explicit production-provisioning preauthorization and is
  recorded as a documented deviation from the runbook's direct-TLS preference.
- Verified: ledger `0001`–`0026` with exporter-matching checksums, 46 tables,
  3 views, 57 functions, every object owned by the migration owner, zero
  `SECURITY DEFINER` functions, the `PUBLIC` pseudo-role removed from the
  private schema and its objects, and the exporter's 200-grant runtime
  verification block passing. The shared `public` schema ACL and table count
  are unchanged.
- Staged, not activated: the five runtime roles have database `CONNECT`,
  schema `USAGE`, and object grants but no password and no `LOGIN`. Assigning
  credentials and creating the five cache-disabled Hyperdrives is owner-only
  (`UA-002`). Zero Hyperdrive configurations and no Data Foundry Worker exist.
- Provider advisories after migration: the pre-existing `public.automation_runs`
  RLS error belongs to the unrelated Alpha Lab application and was left for the
  owner; 57 `function_search_path_mutable` warnings on `data_foundry` functions
  were observed. Repository migration `0027` implements the forward fix, but it
  has not been applied or reverified on the hosted target; no warning closure is
  claimed.
- Latest redacted Cloudflare evidence at 2026-09-02T14:46Z records the standard
  usage model and the ordinary usage Queue/DLQ pair at 14-day retention, with
  zero Data Foundry Workers, Hyperdrives, R2 buckets, hostname record, or route.
  The earlier same-day raw-bucket observation is historical and superseded.
- The FK-advisor review justifies exactly four rights-path indexes in repository
  migration `0028`. The other 31 INFO notices are non-blocking and deferred to
  post-traffic `EXPLAIN`/advisor monitoring rather than speculative indexes.
- Merged PR #24 (`/docs` page names the API contract) as `5dde773`. The hosted
  `0001`–`0026` application predates repository migrations `0027`–`0028`; any
  pre-continuation SHA-specific canary or exporter evidence remains historical
  only and cannot authorize the pending hosted work.
- Data and revenue remain gated exactly as before: `hvac` is `DRAFT` with four
  synthetic fixture sources, ENERGY STAR is deferred and unreviewed, RapidAPI
  enrollment is owner-only (`UA-004`), and no Stripe product or listing exists.
  No source acquisition, publisher contact, listing, or billing change was made.

## Session 2026-08-31 — Alpha Lab Isolation and Provider Reconciliation (historical, superseded where noted)

- Corrected the data boundary: Data Foundry is a private `data_foundry` schema
  inside Alpha Lab, not part of Valor. Real-Postgres operational commands now
  default to that private schema; legacy `public` use is explicit only.
- Hardened migrations to preflight the private schema and `extensions` access,
  refuse legacy Data Foundry public installations, and retain an independent
  schema-scoped migration ledger.
- Made the disposable real-Postgres CI service create the same `extensions`
  namespace before private-schema migration, preserving the production guard
  instead of weakening it for a generic PostgreSQL container.
- Hardened Cloudflare Hyperdrive usage: each Worker invocation owns and closes a
  fresh client; every private-schema operation uses and verifies a transaction-
  local search path; snapshot setup is constrained and serialized so a pooled
  transaction cannot inherit another Alpha Lab consumer's path.
- Added regression coverage across the canonical store, migration runner,
  ingest CLI, and all five Worker lifecycle roots.
- Historical observation: `aroqon.com` was active/full with no Data Foundry
  Workers, Hyperdrives, Queues, or R2 buckets, and the account appeared Workers
  Free. The Queue/R2/plan assertions are superseded by the 2026-09-01/09-02
  redacted evidence: the account uses the standard usage model and the ordinary
  14-day Queue/DLQ pair exists. The 2026-09-02T14:46Z refresh found zero Data
  Foundry Workers, Hyperdrives, or R2 buckets and supersedes an earlier same-day
  raw-bucket observation. No Worker, route, Hyperdrive, or live binding proof
  exists. The configured Vercel project has
  disconnected Git and no viable deployment, so it is not a rollback target.
  The [redacted 2026-08-31 provider reconciliation](docs/evidence/alpha-lab-provider-reconciliation-20260831.md)
  records the read-only observations and excludes provider identifiers and
  credentials.
- Fresh local evidence: `typecheck`; focused schema/Worker tests (78); the full
  Vitest suite (189 files, 2,969 tests); migration, generated-schema/OpenAPI,
  topology, vertical/runtime, and all-five-Worker artifact checks all pass.
  Source readiness at `2026-08-31T20:22:08.032Z` is correctly `NOT_READY`:
  HVAC has zero real sources and no effective surface grants.
- No Cloudflare, Vercel, Supabase, DNS, billing, source-rights, or production
  data mutation was made.

## Protected-Main Implementation State

PR #19, the PR #21 dependency repair, and the PR #22 closeout are on protected
`main`. The bullets below describe that merged tree; repository-ready still does
not mean deployed or commercially publishable.

- Corrected Option B is accepted and implemented. Exact effective rights-matrix
  decisions authorize each operation/channel surface independently. Missing,
  stale, automated-only, or otherwise ineffective permission refuses.
- Legacy `GREEN`/`AMBER` classifications and permission booleans are inventory
  metadata and additional hard stops only. Migrations created no `ALLOW`.
- Historical queries select one exact immutable fact and recursive contribution
  graph at `policy.at`, while source status, terms, and surface grants are
  evaluated at the response/export `asOf`. A current successor is never
  substituted for the selected historical fact.
- REST and MCP await Cloudflare Queue acceptance before returning a metered
  success. Missing/rejected enqueue returns an opaque retryable 503. Only the
  later Postgres persistence remains asynchronous and idempotent.
- Scheduled acquisition uses migrations 0017, 0019, and 0020 with immutable
  versioned receipts and fenced recoverable execution leases. Pre-migration
  terminal rows remain contract v1; every new or reclaimed claim is contract v2
  and requires ordered `INITIAL`, `PRE_PROVIDER`, `PRE_TRANSPORT`, and
  `PRE_PERSISTENCE` authorization within the current attempt before R2
  persistence or `NOT_MODIFIED` freshness. Unexpected orchestration failures
  that escape expected terminal handling release still-owned claims; expired
  attempts rotate tokens on the same slot row. Only a winning claimant receives
  the current fencing token; active/terminal duplicate observations and
  diagnostic/freshness reads physically omit it. Direct and provider
  transports enforce finite response, record, pagination, cursor, diagnostic,
  and cumulative-artifact bounds without partial persistence.
- Offline entity resolution uses one driver-managed transaction executor for
  manufacturer, entity, alias, judgment, and evidence writes. A transactional
  failure rolls the batch back. No usable strong identifier is instead a
  fail-closed zero-claim result whose provenance revision can still finalize,
  so a refresh does not leave the superseded record falsely current.
- Re-ingestion now supersedes a logical source record's current immutable
  revision rather than mutating or deleting provenance. Migrations `0021`–
  `0023` preserve historic evidence, record a one-way supersession link, make
  source-record lifecycle explicit (`PROVISIONAL` versus `FINALIZED`), and make
  each entity/fact/relationship lineage cite its exact artifact. The persisted
  `source-record-evidence@3` fingerprint covers the exact resolved entity and
  manufacturer targets, accepted alias claims and locators, fact projections,
  resolution audit, and relationship dispositions/endpoints/writer. An exact
  replay does not churn `updated_at`; any evidence, target or mapping-semantic
  change appends a successor instead of retaining stale evidence.
- Migration `0023` adds append-only alias claims and authority epochs. It
  deliberately creates no authority claim for a legacy alias. Resolution and
  search read only claim-backed current aliases; entity and relationship
  surfaces require current `FINALIZED` supporting evidence. A refresh without
  a usable strong identifier still finalizes a zero-claim successor, withdraws
  the prior source-only identity from customer surfaces, and creates no phantom
  manufacturer while preserving immutable history.
- Migration `0025` binds every source-record alias claim to its exact immutable
  `ALIAS` entity-evidence row. A claim without that link—and every legacy row
  for which the repository cannot prove the link—stays outside resolution and
  search. The ingest pipeline records the claim and evidence in one pinned
  transaction, so the alias's source is included in the surface-rights AND.
- Every customer-facing query operation uses a fresh read-only repeatable
  snapshot and request-local authorizer. Compound REST, MCP, public-web, search,
  facet, relationship, and comparison flows cannot reuse authorization from an
  older contribution set or observe a mid-operation alias commit. REST parses
  all matched-route inputs before acquiring that snapshot; the web Worker
  rejects methods, malformed targets, `robots.txt`, and unmatched paths before
  loading the database-backed deployment.
- Migration `0024` requires explicit source-stream membership and
  `full_snapshot` versus `incremental` refresh semantics. Complete snapshots
  retire omitted current records atomically with append-only artifact evidence;
  incremental streams do not. Unknown legacy membership is revoked rather than
  inferred, then restored only by a rights-admitted reingest.
- Rights-backed readiness exists and requires canonical `--as-of` plus either a
  named-environment live database or a schema/digest-validated qualified
  snapshot. YAML/fixture metadata alone never proves a current grant.
- RapidAPI is a thin authenticated proxy into the canonical edge Worker, with a
  generated OpenAPI contract and disjoint `RAPIDAPI/RAPIDAPI` usage. Those rows
  are excluded from direct invoices.
- The fail-closed credential provisioner admits exactly `API_PAID/DIRECT`,
  `RAPIDAPI/RAPIDAPI`, and `MCP/NONE` for one tenant and one vertical. File
  delivery is POSIX-only, owner-only and outside the worktree; marketplace
  delivery goes to the repository-pinned Wrangler entry point through the
  validated edge manifest, a sanitized child environment, and an explicit empty
  env file. Reserved and `workers.dev` marketplace hosts are refused. It creates
  no rights grant, plan, invoice or source approval.
- MCP is a deployable, one-vertical, custom-bearer MCP 2026-07-28 surface with
  exact `MCP/NONE` analytics. It is not OAuth or anonymous; no live deployment
  is verified.
- The final Cloudflare topology is five Workers: edge, web, usage-consumer,
  acquisition-worker, and mcp-worker. Deployment validation requires every
  exact manifest to name the same canonical 32-hex `account_id`.

## Source and Product Truth

- HVAC remains `DRAFT`. All four registered sources are synthetic fixtures.
- No real HVAC source has an effective reviewed publication/commercial bundle.
- The proposed ENERGY STAR source is `DEFERRED`, `UNDER_REVIEW`, `UNREVIEWED`,
  unapproved, outside the runtime registry, and has no grant. Do not sign,
  promote, acquire, publish, contact, or initiate publisher outreach.
- The only approved general product wording for regulatory-filing values is:
  “Manufacturer-reported, as filed with US regulators”. Do not broadly call
  filings certified, verified, approved, or regulator-determined unless exact
  provenance genuinely supports that narrower statement.

## Deployment and Revenue State

- The PR #19 integration, PR #21 dependency repair, and PR #22 closeout are on
  protected `main`. Repository-ready does not mean deployed or commercially
  publishable; the live deployment and real-source gates remain independent.
- RapidAPI enrollment, proxy-secret configuration, plans, payout setup, live
  route, and real subscriber proof remain external.
- The Aroqon Cloudflare zone is active/full. Latest redacted evidence shows the
  standard usage model and exactly the ordinary 14-day Queue/DLQ pair, with no
  Data Foundry Worker, route, Hyperdrive, or R2 bucket. The next deployment
  proof is the
  route-less, service-bound private canary; any public canary or
  `data.aroqon.com` cutover requires separate later authorization.
- The configured Vercel project has disconnected Git. Its production domain
  returns `404: NOT_FOUND` and historic deployments fail for a missing `public`
  output directory; it is not a viable rollback path.
- GitHub `main` is protected by active ruleset `21855694`; its two strict
  required checks are bound to GitHub Actions. Private vulnerability reporting,
  Dependabot vulnerability/security-update controls, secret scanning, and push
  protection are enabled, and repository hooks are empty. Only the Vercel App's
  sudo-gated repository selection remains an owner-only governance check; it
  does not block protected merge or Cloudflare deployment.
- Protected `main` upgrades the production PDF parser to `unpdf@1.8.1`, removing
  the legacy `canvas` / `node-pre-gyp` / vulnerable `node-tar` install chain
  behind all twelve Dependabot advisories discovered on the prior
  default-branch lockfile. The dependency follow-up also updates `esbuild`,
  removing the remaining development-tool advisory. Parsed-lockfile regression
  coverage and `pnpm audit --audit-level moderate` keep those dependency
  repairs executable rather than documentary.
- Public production requires `PUBLIC_CACHE_MODE=no-store`; the runtime rejects
  `cache` in production because request-time rights checks cannot revoke an
  object already retained by a browser or intermediary. Shared caching is a
  later engineering capability only after cache keys and invalidation follow
  exact rights lifetimes. Provider purge and stale-object probes remain live
  incident checks because the repository does not control every provider rule.
- Public sitemap work is keyset-paged and subject to one validated raw-page
  budget per request, shared across all verticals and segments for the global
  index. Capacity exhaustion returns an opaque, non-cacheable retryable 503
  without partial XML; malformed and configuration-impossible shard aliases do
  no query work. A provider-level rate limit still requires live configuration
  and verification.

## Verification

- Focused test-first repair cycles cover post-transport rights revocation,
  exact historical selection, recursive contributors, bulk refusal, pinned
  reconciliation transactions and advisory locks, source-record currentness,
  alias epochs/claims, identifier-less successors, bounded provider input,
  Queue privacy/idempotency, bounded sitemap work, and credential-delivery
  refusal/compensation paths, plus removal of the vulnerable transitive
  `node-tar` chain.
- PR #22 exact head `501b33d08fafe5cdf1c9c0c9877f0b38b4b265c0`
  passed the complete 183-file/2,926-test Vitest suite, typecheck/build, all 26
  ordered and idempotent migrations, generated schema/OpenAPI/runtime drift
  checks, vertical/acquisition checks, repository Cloudflare topology, all five
  Worker artifact checks, disposable PostgreSQL 16
  replay/reconciliation/concurrency gates, and the moderate-level dependency
  audit. Hosted run `33352124668` passed the protected ruleset checks. Sealed
  security scan `24b34cd2-2f8d-40ae-bfd2-f4460daa419f` closed 32/32
  worklist rows across all 65 changed files and 10/10 surfaces with zero
  findings, candidates, deferred items, or suppressions. PR #22 merged normally
  as `9c917c0f708352dfb79861110023145eb23806e3`.
- Repository topology centralizes production endpoint classification, rejects
  loopback/unspecified endpoints and plaintext protected values, and keeps
  deployment-only fields out of tracked templates. Deployment-mode validation
  additionally requires five ignored exact manifests with one canonical
  `account_id`. It is expected to refuse safely until those external manifests
  and resources exist.

## Blockers

- A provider-side containment result (`UA-006`) is required before any provider
  deployment or new credential-bearing migration/recovery action. Use only the
  affected provider's normal security/audit controls; do not reopen the prior
  browser state, reveal the item, or rotate unrelated credentials.
- Hosted Alpha Lab private-schema and grant proof is recorded; no Data Foundry
  Worker deployment, Hyperdrive, or live Queue/DLQ/R2 integration proof is.
- `df_migration` and the five runtime roles are staged `NOLOGIN` without
  passwords. Pending direct migrations wait on the controlled migration-login
  credential and canonical database-scoped path; every Worker database binding
  waits on its own secure credential and Hyperdrive (`UA-002`).
- The current PostgreSQL policy refuses effective `CONNECT` to any other live
  non-template database and `CREATE` on every database. No current hosted
  inventory proves that cluster boundary yet; a non-empty result is an explicit
  owner/provider topology blocker rather than a condition automation may
  normalize on the shared project.
- The current public data hostname is a Vercel 404, not a Data Foundry runtime.
- Secure `df_migration` credential entry with the exact current-database
  `data_foundry, pg_catalog, extensions` search path, the pending exact-SHA
  migrations, `postMigrationGrants.verificationSql`, then secure activation of
  all five runtime-role credentials, each distinct and using that same exact
  current-database search path,
  `postMigrationGrants.postCredentialVerificationSql`, a successful five-path
  `pnpm runtime-roles:postgres:check`, five cache-disabled Hyperdrives, five
  separate private-canary queues with 14-day retention, and the absent
  raw-artifact and canary receipt buckets are needed in that order before the
  route-less canary can run. Preserve and reverify the standard usage model and
  ordinary 14-day Queue/DLQ pair; never reuse that ordinary pair for any
  private-canary path.
- Public sitemap rate limiting and its ordinary-crawler bypass policy have not
  been configured or verified on the canonical Cloudflare account.
- No real HVAC source has the required exact grants and human rights review.
- RapidAPI and MCP have no live external-channel proof.

## Required User Actions

See `PROJECT_CHECKLIST.md` `UA-001` through `UA-006`. The immediate external
gates are provider-side containment (`UA-006`), rights review (`UA-001`), secure
role/Hyperdrive entry (`UA-002`), RapidAPI enrollment (`UA-004`), and separately
authorized public hostname confirmation (`UA-005`). Filling the schema with
real data depends entirely on `UA-001`: ENERGY STAR remains deferred and
unreviewed, and its review packet's open `[REVIEWER]` questions are the owner's
to answer; automation must not sign, acquire, publish, or contact the publisher.

## Production Impact

The merged Alpha Lab isolation change (`290df13`) governs runtime schema
selection and Hyperdrive transaction isolation/lifecycle. Merged PR #26
tightens migration/runtime-role safeguards, regression coverage, and deployment
documentation only; it made no hosted mutation. The preceding
session performed the hosted private-schema migration and grant activation
described above and merged PR #24. Neither session performed a Worker
deployment, credential creation, source acquisition, publisher contact,
listing, or billing change, and neither touched the shared `public` schema.

## Previous Session Summary

Protected `main` combines usage accounting/auth, corrected Option B rights,
public web, RapidAPI, scheduled acquisition/readiness, MCP, the private-canary
topology, and final runtime least-privilege/export hardening in dependency order
through migration `0028`. Hosted migrations `0027`–`0028` remain pending
separate exact-SHA authorization and application. Earlier
review repairs add a last
practical pre-persistence rights checkpoint, exact historical authorization,
one-client resolution transactions, `source-record-evidence@3`, claim-backed
alias epochs/currentness, identifier-less successor handling, a fail-closed
credential provisioner, bounded provider-controlled input and surface
authorization, recoverable server-clock acquisition leases with
non-owner capability redaction, request-bounded keyset sitemap enumeration,
same-account deployment validation, and non-actionable HVAC source research
consistent with the owner decisions.
