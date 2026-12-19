# Rights record — SEC EDGAR Form 8-K item events (Items 1.05, 1.03, 4.01)

**Decision:** GREEN for acquisition, storage, deterministic extraction and redistribution of the typed facts listed below, taken from Form 8-K and 8-K/A filings on EDGAR, together with the filing identifiers and the link to the filing on sec.gov. This covers every surface, subject to the conditions below. Determined on 2026-12-19 under [ADR-0013](../decisions/ADR-0013-evidence-based-rights-determination.md). The basis is `PUBLISHED_TERMS`: the SEC states that information on sec.gov "may be copied or further distributed by users of the web site without the SEC’s permission". [ADR-0018](../decisions/ADR-0018-free-public-data-presumed-usable.md) (`FREE_PUBLIC_ACCESS`) applies independently, because EDGAR is free with no key, login or CAPTCHA. No written permission is needed.

The filings themselves are written by the filers, not by SEC staff, so the decision does not rest on 17 U.S.C. § 105. What is redistributed is limited to facts (dates, court, chapter, case number, auditor firm names, yes/no flags), filing identifiers and links. Filer exhibits (press releases, agreements, auditor letters) and the filing text are not republished.

## Source

| | |
| --- | --- |
| Publisher | U.S. Securities and Exchange Commission (EDGAR); content filed by registrants |
| Endpoints | `https://efts.sec.gov/LATEST/search-index` (EDGAR full-text search; `items=<n.nn>&forms=8-K&dateRange=custom&startdt&enddt&from`, 100 hits per page, no key). Primary documents at `https://www.sec.gov/Archives/edgar/data/<cik>/<accession>/<file>`. `https://data.sec.gov/submissions/` lists items per filing by CIK and is the planned incremental feed. No login, key or CAPTCHA on any of them. |
| Reachability, 2026-12-19 | Search 200. With the `items` filter and no text query it returned 87 Item 1.05 filings (61 8-K, 26 8-K/A) from 2023-12-18 to 2026-12-08, 161 Item 1.03 filings from 2025-01-01 to 2026-12-18 and 289 Item 4.01 filings from 2026-06-01 to 2026-12-17. All 327 sampled primary documents answered 200 (15,668,139 bytes). |
| Access notes | All requests carried `User-Agent: data-foundry-scout/1.0 (data@mail.proviciency.com)`, one at a time with at least 0.5 s between requests. efts.sec.gov answered an intermittent HTTP 403 "Access Denied" (Akamai) under paging; it was retried after 10 s or more and then answered 200. Result offsets of about 900 and above were refused with 403 or 500, so listings are cut into date ranges of fewer than 900 hits. The CDN cache key of efts.sec.gov ignores the `items` parameter: two items queried with the same date range returned the first item's cached hits. Each item therefore uses its own date range, and every hit is checked against its `items` list. |
| Refresh | Continuous; filings appear on EDGAR on the filing day (the newest sampled 1.03 filing is dated 2026-12-18). |
| Terms retrieved | <https://www.sec.gov/about/privacy-information> 2026-12-19, 92,706 bytes, SHA-256 `addc6411037b2296e1361845ed0bccfe6ca2ce65204fceda38cb26f340d9a1d2`. <https://www.sec.gov/os/accessing-edgar-data> redirects to <https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data>, retrieved 2026-12-19, 80,091 bytes, SHA-256 `58ca06ff91be0a9b9398237477aa20dca566b4d7b9c409f97cbf055691373a56`. Every quote below was checked verbatim against the live page text by `evidence/2026-12-19/sec8k_terms.py` (`sec8k_terms.json`). |

## Evidence, verbatim

From "Privacy and Information Security", Website Dissemination (<https://www.sec.gov/about/privacy-information>):

> Information presented on sec.gov is considered public information and may be copied or further distributed by users of the web site without the SEC’s permission.

> Please consider appropriate citation to the SEC as the source.

> Please do not use the SEC seal or any of the other logos or artwork from this site.

> In addition, please be advised that “SEC,” the EDGAR logo, and the names EDGAR, EDGARLink, and EDGARLink Online are the SEC's registered trademarks.

From the same page, on automated access:

> Current guidelines limit users to a total of no more than 10 requests per second, regardless of the number of machines used to submit requests.

From "Accessing EDGAR Data" (<https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data>):

> Anyone can access and download this information for free or query it through a variety of EDGAR public searches

> Current max request rate: 10 requests/second.

> Please declare your user agent in request headers

> Download only what you need and please moderate requests to minimize server load.

## Reasoning

1. **Reuse.** The SEC states that information on sec.gov may be copied or further distributed without its permission. It asks for a citation and states no limit on commercial use. EDGAR is free and open, which also satisfies ADR-0018.
2. **Filer authorship.** 8-K text is written by the registrants. Data Foundry redistributes only facts that the federal securities laws require registrants to disclose publicly, together with the identifiers and the URL of the filing. Facts are not protected by copyright. Exhibits and narrative text are not republished. They are kept in R2 as raw evidence for reprocessing, under rule 10.
3. **Trademarks.** "SEC", "EDGAR" and the EDGAR logo are registered trademarks, and the SEC seal and logos may not be used. Product names, page titles and marks therefore never use them. The SEC is named only as the source in the citation.
4. **Personal data.** 8-Ks name individuals: officers who sign the filing, court-appointed receivers and trustees, directors, and in some 1.05 filings a former employee or a threat actor. None of these names is extracted or served. Auditor fields carry the audit firm's name. Some small PCAOB-registered firms are named after one person (for example "<name>, CPA"). These names are served as firm names only, and they are reviewed before any page that carries them is made indexable.
5. **Access.** The declared User-Agent with contact is sent on every request. Requests are made one at a time, well under the 10 requests per second limit, and only the primary document of each listed filing is downloaded.

## Exact fields redistributed

| Source | Fields |
| --- | --- |
| EDGAR filing header (search hit / submissions) | accession number, CIK, filer (company) name, form type (`8-K`, `8-K/A`), filing date, item numbers, primary document URL on sec.gov |
| Item 1.05 (derived) | `discovery_date` (day or month), `materiality` (`material` / `undetermined` / `not_material`), flags `ransomware`, `data_affected`, `operations_disrupted`, `law_enforcement`; the disclosure date is the filing date |
| Item 1.03 (derived) | `court`, `chapter` (7 / 11 / 15 / CCAA), `case_number`, `petition_date`; `event` is served only after the event classifier is fixed (see measured precision) |
| Item 4.01 (derived) | `change` (`dismissed` / `resigned` / `declined` / `engaged_only`), `former_auditor`, `new_auditor` (firm names), flags `adverse_or_disclaimer`, `going_concern`, `disagreements`, `reportable_events`; `change_date` is served only after its fix |
| Not redistributed | filing narrative text, exhibits (EX-99 press releases, EX-16 auditor letters, EX-2/EX-10 agreements), images, the names of any individual |

## Measured on 2026-12-19

Scripts: `evidence/2026-12-19/sec8k_fetch.py` (acquisition), `sec8k_assess.py` (deterministic extraction, replayed from the preserved inputs) -> `sec8k_assess.json`; hand check `sec8k_handcheck.json`.

- Item sections located: 1.05 87/87, 1.03 117/120, 4.01 119/120.
- Hit rates (non-null over all sampled filings): 1.05 discovery date 0.805, materiality 0.851; 1.03 court 0.858, chapter 0.858, petition date 0.867, case number 0.392 (many filings name the caption but no case number); 4.01 former auditor 0.833, new auditor 0.783, change 0.975.
- Hand check, 20 held-out filings per item (correct/checked, a null counts as wrong when the filing states a value): 1.05 discovery date 17/20, materiality 17/20, ransomware 20/20, data affected 17/20, operations disrupted 20/20, law enforcement 19/20. 1.03 court 18/20, chapter 20/20, case number 19/20, petition date 16/20, event 10/20. 4.01 change 18/20, former auditor 17/20, new auditor 18/20, adverse/disclaimer 20/20, going concern 20/20, disagreements 17/20, reportable events 16/20, change date 12/20.

## Rights cells

| Operation | Channel | State |
| --- | --- | --- |
| ACQUIRE, STORE, CACHE, NORMALIZE, DERIVE | — | ALLOW (full primary documents kept in R2 as raw evidence) |
| Public web, search index, free and paid API, RapidAPI, MCP, bulk export | all | ALLOW for the fields above. Each channel is still enabled by its own product decision; indexable pages stay quality-gated (rule 8). |
| Republication of filing text or exhibits | all | DENY by product policy. The SEC terms would allow it; the product does not need it and it would carry filer-authored material. |

## Conditions

- Send a declared User-Agent with a contact address on every request. Make requests one at a time, at no more than 5 requests a second (half the SEC limit). Download only the documents needed. Back off at least 10 s after an HTTP 403, 429 or 5xx.
- Cite the source on every surface: "Source: U.S. Securities and Exchange Commission, EDGAR filings by the named registrants. Structured by Data Foundry. Not affiliated with or endorsed by the SEC." Show the filing date and link to the filing on sec.gov.
- Never use "SEC" or "EDGAR" in a product, trade or domain name, and never use the SEC seal, the EDGAR logo or other SEC artwork.
- Serve extracted facts with the accession number and filing URL as provenance. Do not republish narrative text or exhibits.
- Do not extract or serve the names of individuals. Review sole-practitioner audit firm names before pages that carry them become indexable.
- Serve the 1.03 `event` and 4.01 `change_date` fields only after their fixes reach at least 18/20 on a new held-out hand check.

**Re-review by:** 2027-12-19, or at once if the SEC website dissemination statement, the trademark notice or the EDGAR fair-access policy changes.
