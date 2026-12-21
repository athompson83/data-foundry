# Rights record — FDA Drug Safety Communications

**Decision:** GREEN for acquisition, storage, deterministic extraction and redistribution of the typed facts listed below, taken from the FDA Drug Safety Communication pages on www.fda.gov, together with the communication's title, date and link to the FDA page. This covers every surface, subject to the conditions below. Determined on 2026-12-20 under [ADR-0013](../decisions/ADR-0013-evidence-based-rights-determination.md). The basis is `US_GOVERNMENT_WORK` and `PUBLISHED_TERMS`: the pages are written by FDA staff, and FDA states that the contents of www.fda.gov "are in the public domain and may be republished, reprinted and otherwise used freely by anyone without the need to obtain permission from FDA". [ADR-0018](../decisions/ADR-0018-free-public-data-presumed-usable.md) (`FREE_PUBLIC_ACCESS`) applies independently, because the pages are free with no key, login or CAPTCHA. No written permission is needed.

FDA's terms would also allow the text itself to be republished. The product still serves typed facts, the title and a link rather than copies of the pages, because FDA warns that copied safety information goes out of date (see Reasoning 2).

## Source

| | |
| --- | --- |
| Publisher | U.S. Food and Drug Administration, Center for Drug Evaluation and Research |
| Endpoints | Listing: `https://www.fda.gov/drugs/drug-safety-and-availability/drug-safety-communications` (one HTML table, columns Date and Title, newest first). Pages: `https://www.fda.gov/drugs/drug-safety-communications/<slug>` (27), `https://www.fda.gov/drugs/drug-safety-and-availability/<slug>` (16) and one under `/drugs/development-approval-process-drugs/`. Cross-check: `https://www.fda.gov/sitemap.xml` (45 pages). No login, key or CAPTCHA on any of them. |
| Reachability, 2026-12-20 | Listing 200 with 44 rows, 2020-01-14 to 2026-11-09 (2020 10, 2021 8, 2022 5, 2023 3, 2024 4, 2025 7, 2026 7). All 44 pages answered 200 (2,473,121 bytes). One row writes its date with a two-digit year ("9-1-21"). The sitemap lists 77 URLs under `/drugs/drug-safety-communications/`: the 27 index pages in that path, 48 Spanish or Chinese pages (translations and their two language index pages) and 2 unrelated pages. No English communication page was found that the index omits. |
| Older communications | The index links "archived versions of Drug Safety Communications published before 2020" only to a web.archive.org copy of the index. Through the scout's proxy, web.archive.org closed the connection twice. FDA's own archive (wayback.archive-it.org/7993, linked from https://www.fda.gov/about-fda/about-website/fdagov-archive) answered "Rate limit reached" to both requests. Neither was retried further. Pre-2020 communications are not acquired. |
| Access notes | All requests carried `User-Agent: data-foundry-scout/1.0 (data@mail.proviciency.com)`, one at a time with at least 1.5 s between page requests. |
| Refresh | Irregular: 3 to 10 communications a year since 2020 (the newest is dated 2026-11-09). The listing table is the change feed. |
| Terms retrieved | <https://www.fda.gov/about-fda/about-website/website-policies> 2026-12-20, 45,467 bytes, SHA-256 `65c0c1d33b675e3485948e11f7630d60711886a94affabf72c530f2ebd834dd3`. Every quote below was checked verbatim against the live page text by `evidence/2026-12-20/dsc_terms.py` (`dsc_terms.json`). |

## Evidence, verbatim

From "Website Policies", section "Linking to or Copying Information on the FDA Website" (<https://www.fda.gov/about-fda/about-website/website-policies>):

> Unless otherwise noted, the contents of the FDA website (www.fda.gov) — both text and graphics — are not copyrighted.

> They are in the public domain and may be republished, reprinted and otherwise used freely by anyone without the need to obtain permission from FDA.

> Credit to the U.S. Food and Drug Administration as the source is appreciated but not required.

> People are also free to link to any URL on FDA's site.

> If a person, nonetheless, decides to copy content or images, FDA strongly recommends that the copied item lists the date that the material was copied and provides a link back to its source on the FDA website.

> Providing consumers or health professionals with advice that is not fully up to date can lead to serious public health consequences.

From the same page, on links:

> Reference in any referred (linked) website to commercial products, services, manufacturers, or companies does not constitute an endorsement by the U.S. government, the Department of Health and Human Services, or FDA.

## Reasoning

1. **Reuse.** The pages are works of the U.S. Government (17 U.S.C. § 105), and FDA states that they are in the public domain and may be republished without permission. There is no limit on commercial use. Credit is "appreciated but not required"; the product gives it anyway.
2. **Currency and safety.** FDA warns that copied advice which is not up to date "can lead to serious public health consequences" and asks that copies carry the date copied and a link back. FDA updates communications in place: several pages carry update notes, and later communications supersede earlier ones (lorcaserin 2020-01-14 and 2020-02-13, umbralisib 2022-02-03 and 2022-06-01, the GLP-1 RA suicidality evaluation 2024-01-11 and the removal of that warning 2026-01-13). Every served record therefore carries the communication date, the date Data Foundry last fetched the page and the FDA URL. Patient or clinical advice text is not republished.
3. **Not for clinical decisions.** A communication describes FDA's action on a date. It is not current prescribing information. Surfaces state that the data is not medical advice and must not be used for clinical decisions, and they point to the current FDA-approved labeling (Drugs@FDA or DailyMed) for that.
4. **No endorsement.** Product and company names are served as named by FDA. Nothing implies that FDA, HHS or the U.S. government endorses Data Foundry. The FDA logo and artwork are not used.
5. **Personal data.** The pages describe aggregate case counts and do not name patients. Some pages quote or name news reports and platforms (for example the 2020-09-24 diphenhydramine page). No names of individuals are extracted.
6. **Images.** Pages carry FDA graphics and podcast links. Images are not cached or republished (rule 9). The terms allow it, but the product does not need it.

## Exact fields redistributed

| Source | Fields |
| --- | --- |
| Listing table | communication date, title, FDA page URL |
| Page (derived, served now) | `communication_date` (from the dated line on the page; it agreed with the listing date for 44/44), `brand_names`, `drug_class`, `removal` flag, `application_numbers` (6-digit NDA/BLA numbers from Drugs@FDA `ApplNo=` links and label PDF names), `label_links` (FDA label PDFs and DailyMed setids that the page links to) |
| Page (derived, held back) | `generic_names` (14/20), `safety_issue` (15/20) and `action_type` (15/20) are served only after their fixes reach at least 18/20 on a new held-out hand check. Until then the title stands in for them, with the link. |
| Data Foundry metadata | fetch date, page SHA-256, the extractor version |
| Not redistributed | page body text (patient and clinical advice, data summaries), PDFs, images, podcasts, translations |

## Measured on 2026-12-20

Scripts: `evidence/2026-12-20/dsc_fetch.py` (acquisition), `dsc_assess.py` (deterministic extraction, replayed from the preserved inputs) -> `dsc_assess.json`; `dsc_terms.py` -> `dsc_terms.json`; hand check `dsc_handcheck.json`. Inputs archive: `data-foundry-raw-artifacts/research/pipeline/2026-12-20/inputs.tar.gz` (612,307 bytes, SHA-256 `a0155fdcdacc48dc3d4800a6942d73eb04af5a837c14335ff5f5b99adf392556`).

- Census: 44 of 44 listed communications, 580,240 characters of page text.
- Hit rates (non-empty over 44): communication date 1.000 (and equal to the listing date for all 44), any drug name 0.795 (generic 0.750, brand 0.682), drug class 0.750, drug name or class 0.977, safety issue 0.955 (30 from the title, 12 from the first sentence of the concern section), action type other than `other` 0.886, application numbers 0.159 (7 pages, 9 distinct numbers), label links 0.205.
- Action types: label change or contraindication 21, boxed warning added or updated 10, under evaluation 4, restriction 2, withdrawal or market removal 2, other 5. 4 actions remove a warning, contraindication or REMS.
- Hand check, 20 held-out communications (correct/checked; an empty value counts as wrong when the page states one): communication date 20/20, generic names 14/20, brand names 16/20, drug class 16/20, safety issue 15/20, action type 15/20, removal 20/20, application numbers 20/20.

## Rights cells

| Operation | Channel | State |
| --- | --- | --- |
| ACQUIRE, STORE, CACHE, NORMALIZE, DERIVE | — | ALLOW (full pages kept in R2 as raw evidence) |
| Public web, search index, free and paid API, RapidAPI, MCP, bulk export | all | ALLOW for the fields above. Each channel is still enabled by its own product decision. Indexable pages stay quality-gated (rule 8). |
| Republication of page text, PDFs or images | all | DENY by product policy. FDA's terms would allow it; the product does not need it, and copied safety advice goes out of date. |

## Conditions

- Send a declared User-Agent with a contact address. Make one request at a time with a pause, and re-fetch only the listing and new or changed pages.
- On every surface, cite "Source: U.S. Food and Drug Administration, Drug Safety Communications. Structured by Data Foundry. Not affiliated with or endorsed by FDA." Show the communication date and the date last fetched, and link to the FDA page.
- State that the data is not for clinical decisions and is not medical advice, and point to current FDA-approved labeling. Mark a communication as superseded when a later communication updates it.
- Do not use the FDA logo or artwork, and do not imply endorsement.
- Serve `generic_names`, `safety_issue` and `action_type` only after their fixes reach at least 18/20 on a new held-out hand check.

**Re-review by:** 2027-12-20, or at once if the FDA website policies section "Linking to or Copying Information on the FDA Website" changes.
