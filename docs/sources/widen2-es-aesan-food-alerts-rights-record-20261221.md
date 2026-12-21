# Rights record — AESAN alertas alimentarias (Spain)

**Decision:** GREEN for acquisition, storage, deterministic extraction and redistribution of the typed facts listed below, taken from the food alert pages of the Agencia Española de Seguridad Alimentaria y Nutrición (AESAN) on www.aesan.gob.es, together with each alert's verbatim Spanish title, its date and a link to the AESAN page. This covers every surface, subject to the conditions below. Determined on 2026-12-21 under [ADR-0013](../decisions/ADR-0013-evidence-based-rights-determination.md). The basis is `PUBLISHED_TERMS`: the AESAN aviso legal states that the information on the site "es susceptible de reutilización" and authorises its reproduction, modification, distribution and communication "para usos comerciales y no comerciales", subject to three conditions (no distortion, cite the source, state the date of last update). [ADR-0018](../decisions/ADR-0018-free-public-data-presumed-usable.md) (`FREE_PUBLIC_ACCESS`) applies independently, because the pages are free with no key, login or CAPTCHA. No written permission is needed.

## Source

| | |
| --- | --- |
| Publisher | Agencia Española de Seguridad Alimentaria y Nutrición (AESAN), Spain |
| Endpoints | Listing: `https://www.aesan.gob.es/alertas/buscador-alertas?itemsPage=2000` (one card per alert: path, title, type icon, date; every alert in one GET). Pages: `https://www.aesan.gob.es/alertas/<yyyy>_<n>[_Amp...]`. Cross-check: `https://www.aesan.gob.es/sitemap.xml` (1,615 URLs). No login, key or CAPTCHA on any of them. |
| Reachability, 2026-12-21 | Listing 200 with 194 cards (194 distinct paths), 2025-01-02 to 2026-12-18 (2025 83, 2026 111; an alert in 39 weeks of 2026). All 194 pages answered 200 (24,228,748 bytes of HTML). The sitemap lists the same 194 alert pages: none missing from the listing and none in the listing missing from the sitemap. |
| Older alerts | `/alertas/2024_93` and `/alertas/2024_01` answer 404. The site holds only alerts from 2025 onward; earlier alerts are not acquired from this source. |
| Access notes | All requests carried `User-Agent: data-foundry-scout/1.0 (data@mail.proviciency.com)`, one at a time with at least 1.5 s between page requests. |
| Refresh | Weekly or more often (111 alerts in 2026, in 39 of 51 weeks). The listing is the change feed; updates ("Ampliación"), corrections ("Corrección de errores") and withdrawals of an alert ("Retirada de la alerta") are separate pages under the same SCIRI reference. |
| Terms retrieved | <https://www.aesan.gob.es/aviso-legal> 2026-12-21, 120,027 bytes. Every quote below was checked verbatim against the live page text by `evidence/2026-12-21/aesan_terms.py` (`aesan_terms.json`, which records the SHA-256). |

## Evidence, verbatim

From the aviso legal, section "Derechos de Propiedad Intelectual y de Propiedad Industrial" (<https://www.aesan.gob.es/aviso-legal>):

> La información disponible en este sitio web, salvo indicación expresa en contrario, es susceptible de reutilización; quedando autorizada su reproducción total o parcial, modificación, distribución y comunicación, para usos comerciales y no comerciales, con sujeción a las siguientes condiciones:

> Queda prohibida en cualquier circunstancia la desnaturalización del contenido de la información.

> El usuario queda obligado a citar la fuente de los documentos objeto de la reutilización.

> El usuario queda obligado a mencionar la fecha de la última actualización de los documentos objeto de la reutilización.

> Tanto el diseño del Portal y sus códigos fuente, como los logos, marcas, elementos gráficos asociados a campañas institucionales, y demás signos distintivos que aparecen en el mismo, pertenecen a la Agencia Española de Seguridad Alimentaria y Nutrición o entidades colaboradoras y están protegidos por los correspondientes derechos de propiedad intelectual e industrial.

From the opening disclaimers of the same page:

> Tampoco garantiza que éste se encuentre siempre y en todos los casos actualizado, aunque hará todo lo posible para subsanar los errores técnicos y velará por la actualidad y exactitud de sus contenidos.

## Reasoning

1. **Reuse.** The aviso legal grants reuse for commercial and non-commercial purposes, including reproduction, modification and distribution, "salvo indicación expresa en contrario". `aesan_terms.py` scanned the body of all 194 alert pages for reuse, copyright or intellectual-property wording and found none, so no alert carries a contrary notice.
2. **No distortion ("desnaturalización").** The product serves each typed fact beside the alert's verbatim Spanish title and the AESAN link, keeps the alert type, notice kind and SCIRI reference exactly as published, and never merges an update, correction or withdrawal into a different event: they are versions of one alert under its SCIRI reference. Parsed values (brand, product, lot, dates, GTIN, origin, hazard, regions) are extractions, labelled as Data Foundry's; any English label or translation is marked as ours, and the Spanish text stays authoritative. Fields whose measured precision is below the serving bar are held back rather than served approximately (see Conditions).
3. **Cite the source.** Every record and surface carries "Fuente / Source: Agencia Española de Seguridad Alimentaria y Nutrición (AESAN), alertas alimentarias" with the alert URL.
4. **Date of last update.** Every record carries the alert date shown on the page (the "fecha de la última actualización" of that document; an update is a new dated page), the date of the newest update page under the same SCIRI reference, and the date Data Foundry last fetched the page.
5. **Logos and marks.** The AESAN logo, design and institutional graphics are protected; they are not used. Brand names of food operators are served as facts that identify the recalled product, not as marks of Data Foundry, and nothing implies AESAN endorses Data Foundry.
6. **Images.** 186 of 194 pages show product photographs (605 `<img>` in alert bodies), mostly supplied by the operators. They are not cached or republished (AGENTS.md rule 9); the archive holds the HTML only, and surfaces link to the AESAN page.
7. **Personal data.** The alerts name food business operators, brands and, for supplements, the regulator (AEMPS). The extractor's screen over all 194 bodies found no e-mail address, no phone number and no honorific before a name. No field extracts a natural person. A brand value is the trade name printed on the product; where a trade name is a person's name it is served only as that product's brand.
8. **Currency and safety.** AESAN does not guarantee the site is always up to date. Surfaces state that the data reflects AESAN's alert pages on the dates shown, link to the current page, and mark alerts that a later update, correction or withdrawal changed.

## Exact fields redistributed

| Source | Fields |
| --- | --- |
| Listing card | alert path and URL, title (verbatim), date, alert type |
| Page (derived, served now) | `sciri_ref` (20/20 on hand check), `alert_date` (20/20; equal to the listing date 194/194), `alert_type` (20/20), `notice_kind` (20/20), `brands` (20/20), `products` (20/20), `gtins` (check-digit-valid, 20/20), `origin_countries` (20/20), `hazard_class` (19/20), `hazard_agents` (18/20), `lots` (18/20, verbatim lot strings and lot-scope statements), `distribution` (comunidades autónomas or national flag, 18/20) |
| Page (derived, held back) | `dates` (best-before and use-by, 17/20) is served only after its fixes reach at least 18/20 on a new held-out hand check. Until then the verbatim lot strings carry the dates where the page pairs them. |
| Page text | The verbatim Spanish alert text may be served with the source, date and link (the terms allow it); images and AESAN graphics are not. |
| Data Foundry metadata | fetch date, page SHA-256, extractor version |
| Not redistributed | product images, AESAN logos and design, linked third-party pages (AEMPS, company notices) |

## Measured on 2026-12-21

Scripts: `evidence/2026-12-21/aesan_fetch.py` (acquisition), `aesan_assess.py` (deterministic extraction, replayed from the preserved inputs) -> `aesan_assess.json`; `aesan_terms.py` -> `aesan_terms.json`; hand check `aesan_handcheck.json`. Inputs archive: `data-foundry-raw-artifacts/research/pipeline/2026-12-21/inputs.tar.gz` (2,845,959 bytes, SHA-256 `f80b881d972457a4c1964d7c381139db20146d30545494c7cf10cc9502339fad`), read back with a matching SHA-256; `replay.sh` reproduced `aesan_assess.json` byte for byte.

- Census: 194 of 194 listed alerts, 544,900 characters of alert text.
- Hit rates (non-empty over 194): SCIRI reference 1.000 (147 distinct), alert date 1.000 (equal to the listing date 194/194), alert type 0.995 (one update page has no category), brand 0.928, product 0.959, lot 0.845, best-before or use-by date 0.691, check-digit-valid GTIN 0.088 (17 alerts, 22 distinct), origin country 0.943, hazard class other than `other` 0.995, distribution regions or national 0.737.
- Notice kinds: alert 152, update 39, correction 2, withdrawal of an alert 1.
- Hazard classes: allergen 79, microbiological 69, foreign body 17, pharmacological substance 13, chemical or toxin 11, composition 3, choking 1, other 1.
- Hand check, 20 held-out alerts (correct/checked; an empty value counts as wrong when the page states one): SCIRI reference, alert date, alert type, notice kind, brands, products, GTINs and origin 20/20; hazard class 19/20; lots, hazard agents and distribution 18/20; dates 17/20.

## Rights cells

| Operation | Channel | State |
| --- | --- | --- |
| ACQUIRE, STORE, CACHE, NORMALIZE, DERIVE | — | ALLOW (full HTML pages kept in R2 as raw evidence; images not fetched) |
| Public web, search index, free and paid API, RapidAPI, MCP, bulk export | all | ALLOW for the fields above with source, dates and link. Each channel is still enabled by its own product decision. Indexable pages stay quality-gated (rule 8). |
| Verbatim Spanish alert text | all | ALLOW with source, dates and link, unmodified |
| Product images, AESAN logos and design | all | DENY (rule 9; protected marks) |

## Conditions

- Send a declared User-Agent with a contact address. Make one request at a time with a pause, and re-fetch only the listing and new or changed pages.
- On every surface, cite "Fuente / Source: Agencia Española de Seguridad Alimentaria y Nutrición (AESAN), alertas alimentarias. Structured by Data Foundry. Not affiliated with or endorsed by AESAN." Show the alert date, the date of the newest update under the same SCIRI reference and the date last fetched, and link to the AESAN page.
- Do not distort: keep the verbatim Spanish title beside parsed fields, mark translations and English labels as Data Foundry's, keep updates, corrections and withdrawals as versions of one alert under its SCIRI reference, and do not serve a field below the serving bar.
- Do not cache or republish product images or AESAN logos, design or graphics.
- Serve `dates` only after its fixes reach at least 18/20 on a new held-out hand check (measured 17/20 on 2026-12-21).

**Re-review by:** 2027-12-21, or at once if the AESAN aviso legal section "Derechos de Propiedad Intelectual y de Propiedad Industrial" changes or an alert page carries a contrary reuse notice.
