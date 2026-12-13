"""Round 42 (2026-12-13) scout: disease-outbreak-reports. Stdlib only (PDF text via the system pdftotext when present);
run with SCOUT_CACHE set.

Members measured: CDC Health Alert Network notices (free text, 2023 to date on www.cdc.gov), ECDC Communicable
Disease Threats Reports (weekly; landing-page topic list in HTML, body in PDF), CDC National Outbreak Reporting System
on data.cdc.gov (structured, one row per reported US enteric/waterborne outbreak), UKHSA news stories on GOV.UK
(free text, OGL). Read and parked: WHO Disease Outbreak News API (copyright notice forbids commercial use), PAHO
epidemiological alerts (documents under CC BY-NC-SA 3.0 IGO). Africa CDC weekly reports: listing read, no terms page.
Joins: HAN notice to the ECDC CDTR issued 0-21 days later that lists the same disease (candidate, hand-checked from
the PDF text); WHO DON item URLs and CDC HAN references written in the other publishers' texts (counted).
No personal data: the notices name agencies and places; patient details are aggregate counts.
"""
import collections, datetime, json, os, random, re, subprocess, sys, tempfile, time, urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as S
import termslib as T

out = {"run_date": "2026-12-13"}
random.seed(20261213)
C = collections.Counter
CACHE = os.environ.get("SCOUT_CACHE", tempfile.gettempdir())
HC_FILE = os.path.join(CACHE, "outbk_handcheck_sample.json")


def slow_get(name, url, pause=20.0, **kw):
    """www.ecdc.europa.eu answered HTTP 429 to back-to-back requests on 2026-12-13, so ECDC calls wait between requests."""
    cached = os.path.exists(os.path.join(CACHE, name))
    for attempt in range(4):
        b, why = S.try_get(name, url, **kw)
        if not cached:
            time.sleep(pause)
        if b is not None or why != "HTTP 429":
            return b, why
        time.sleep(90 * (attempt + 1))
    return None, "HTTP 429"


def pdf_text(body):
    try:
        with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
            f.write(body)
            f.flush()
            return subprocess.run(["pdftotext", "-q", f.name, "-"], capture_output=True, timeout=120).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return ""


MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
DISEASES = {
    "measles": r"\bmeasles\b", "mpox": r"\bmpox\b|\bmonkeypox\b", "ebola": r"\bebola\b|\bsudan virus\b|\bbundibugyo\b",
    "marburg": r"\bmarburg\b", "avian influenza": r"\bH5N1\b|\bavian influenza\b|\bH5N\d\b|\bH7N9\b|\bH9N2\b|\bnovel influenza\b",
    "dengue": r"\bdengue\b", "oropouche": r"\boropouche\b", "chikungunya": r"\bchikungunya\b", "cholera": r"\bcholera\b",
    "meningococcal disease": r"\bmeningococcal\b", "polio": r"\bpolio\w*\b", "diphtheria": r"\bdiphtheria\b", "pertussis": r"\bpertussis\b",
    "yellow fever": r"\byellow fever\b", "mers": r"\bMERS\b", "covid-19": r"\bCOVID-19\b|\bSARS-CoV-2\b", "hantavirus": r"\bhantavirus\b",
    "west nile": r"\bwest nile\b", "nipah": r"\bnipah\b", "lassa": r"\blassa\b", "rabies": r"\brabies\b", "botulism": r"\bbotulism\b|\bbotulinum\b",
    "salmonella": r"\bsalmonella\b", "listeria": r"\blisteri\w+\b", "e. coli": r"\bE\. coli\b|\bSTEC\b", "legionella": r"\blegionella\b|\blegionnaires\b",
    "candida auris": r"\bcandida auris\b|\bC\. auris\b", "parvovirus b19": r"\bparvovirus\b", "rsv": r"\bRSV\b|\brespiratory syncytial\b",
    "malaria": r"\bmalaria\b", "anthrax": r"\banthrax\b", "plague": r"\bplague\b", "zika": r"\bzika\b", "cchf": r"\bcrimean-congo\b|\bCCHF\b",
    "rift valley fever": r"\brift valley\b", "typhoid": r"\btyphoid\b", "hepatitis": r"\bhepatitis [A-E]\b", "vibrio": r"\bvibrio\b",
    "screwworm": r"\bscrewworm\b|\bcochliomyia\b", "carbapenemase": r"\bcarbapenem\w*\b", "shigella": r"\bshigell\w+\b", "fungal meningitis": r"\bfungal meningitis\b",
}
COUNTRIES = ["United States", "Uganda", "Rwanda", "Democratic Republic of the Congo", "Congo", "Saudi Arabia", "Brazil", "Cuba", "Peru",
             "Bolivia", "Colombia", "Mexico", "Canada", "China", "India", "Bangladesh", "Cambodia", "Viet Nam", "Vietnam", "Tanzania", "Kenya",
             "Ethiopia", "Sudan", "South Sudan", "Nigeria", "Ghana", "Guinea", "Sierra Leone", "Liberia", "Angola", "Mozambique", "Malawi",
             "Zambia", "Zimbabwe", "Burundi", "Haiti", "Dominican Republic", "Argentina", "Chile", "Ecuador", "Venezuela", "Paraguay",
             "Egypt", "Israel", "Yemen", "Afghanistan", "Pakistan", "Indonesia", "Philippines", "Japan", "Australia", "United Kingdom",
             "England", "France", "Spain", "Italy", "Germany", "Portugal", "Netherlands", "Sweden", "Romania", "Poland", "Greece",
             "Ukraine", "Russia", "Türkiye", "Turkey", "Iran", "Iraq", "Equatorial Guinea", "Cameroon", "Gabon", "Senegal", "Mali",
             "Niger", "Chad", "Somalia", "Madagascar", "Thailand", "Malaysia", "Singapore", "Nepal", "Sri Lanka", "Qatar", "Oman"]
CRX = re.compile(r"\b(" + "|".join(re.escape(c) for c in sorted(COUNTRIES, key=len, reverse=True)) + r")\b")
RX = {
    "case_count": r"\b\d[\d,]*\s+(?:[A-Za-z()\-]+\s+){0,3}(?:cases|infections|patients|illnesses)\b",
    "death_count": r"\b\d[\d,]*\s+(?:[A-Za-z()\-]+\s+){0,3}deaths?\b|\b\d[\d,]*\s+(?:people\s+|persons\s+|patients\s+)?(?:have\s+)?died\b|\bCFR\b|case fatality",
    "iso_date": r"\b20\d\d-\d\d-\d\d\b",
    "written_date": rf"\b\d{{1,2}} (?:{MONTHS}) 20\d\d\b|\b(?:{MONTHS}) \d{{1,2}}, 20\d\d\b",
    "pathogen_or_disease": "|".join(DISEASES.values()),
    "country": CRX.pattern,
    "who_don_url": r"who\.int/emergencies/disease-outbreak-news/item/[0-9A-Za-z\-]+",
    "who_don_mention": r"Disease Outbreak News|\bDON\d{3}\b",
    "cdc_han_mention": r"Health Alert Network|\bCDCHAN-\d{5}\b|cdc\.gov/han/",
    "ecdc_mention": r"\bECDC\b|European Centre for Disease Prevention",
}


def hits(texts):
    return {k: sum(1 for t in texts if re.search(v, t, flags=re.I if k not in ("country", "pathogen_or_disease") else re.I)) for k, v in RX.items()}


def diseases_in(text):
    return sorted(k for k, v in DISEASES.items() if re.search(v, text, flags=re.I))


def lens(texts):
    ls = sorted(map(len, texts))
    return {"n": len(ls), "chars": sum(ls), "median": ls[len(ls) // 2] if ls else 0, "min": ls[0] if ls else 0, "max": ls[-1] if ls else 0}


def strip(h):
    return T.visible(h or "")


# 1. CDC Health Alert Network notices -------------------------------------------------------------------------
sm = S.get("han_sitemap.xml", "https://www.cdc.gov/han/wcms-auto-sitemap.xml").decode()
han_urls_all = [u for u in re.findall(r"<loc>(.*?)</loc>", sm) if re.search(r"han\d{5}\.html$", u)]
by_num = {}
for u in sorted(han_urls_all):  # han00520-00523 are listed under both /han/2025/ and /han/php/notices/; keep the /php/notices/ copy
    by_num[re.search(r"han(\d{5})", u).group(1)] = u
han_urls = [by_num[k] for k in sorted(by_num)]
han = []
for u in han_urls:
    num = re.search(r"han(\d{5})", u).group(1)
    page = S.get(f"han_{num}.html", u).decode("utf-8", "replace")
    t = strip(page)
    # cdc:first_published is the page-migration date for the 2023-2024 notices (2024-12-02 for most), so the issue date
    # is read from the "Distributed via the CDC Health Alert Network <date>" line, falling back to the meta tag.
    dist = re.search(rf"Distributed via (?:the )?CDC Health Alert Network\s+((?:{MONTHS})\s+\d{{1,2}},\s+20\d\d)", t)
    first = re.search(r'cdc:first_published" content="([^"]+)"', page)
    raw = dist.group(1) if dist else (first.group(1) if first else None)
    d = datetime.datetime.strptime(re.sub(r"\s+", " ", raw), "%B %d, %Y").date() if raw else None
    title = re.sub(r"\s*\|\s*HAN\s*\|\s*CDC\s*$", "", strip(re.search(r"<title>(.*?)</title>", page, re.S).group(1)))
    title = re.sub(r"^Health Alert Network \(HAN\) - \d{5} \|\s*", "", title)
    body = t[t.find("Distributed via"):] if "Distributed via" in t else t
    body = body[: body.find("Sign up for Email Updates")] if "Sign up for Email Updates" in body else body
    kind = re.search(r"HAN\)?\s+(Health Advisory|Health Update|Health Alert|Info Service)", body)
    han.append({"num": num, "url": u, "date": d.isoformat() if d else None, "title": title, "id_in_text": bool(re.search(rf"CDCHAN-{num}", body)),
                "kind": kind.group(1) if kind else None, "date_from_distribution_line": bool(dist), "text": body, "diseases": diseases_in(title + " " + body[:1500]),
                "countries": sorted(set(CRX.findall(title + " " + body[:1500])) - {"United States"})})
han_texts = [h["text"] for h in han]
han_sample = random.sample(han, min(20, len(han)))
out["cdc_han"] = {
    "sitemap": "https://www.cdc.gov/han/wcms-auto-sitemap.xml", "notices": len(han), "first": min(h["date"] for h in han if h["date"]),
    "last": max(h["date"] for h in han if h["date"]), "number_range": [han[0]["num"], han[-1]["num"]],
    "missing_numbers_in_range": sorted(set(f"{i:05d}" for i in range(int(han[0]["num"]), int(han[-1]["num"]) + 1)) - {h["num"] for h in han}),
    "per_year": dict(sorted(C(h["date"][:4] for h in han if h["date"]).items())), "kind": dict(C(h["kind"] for h in han).most_common()),
    "with_cdchan_id_in_text": sum(h["id_in_text"] for h in han), "date_from_distribution_line": sum(h["date_from_distribution_line"] for h in han),
    "sitemap_han_urls": len(han_urls_all), "with_disease_in_title_or_summary": sum(1 for h in han if h["diseases"]),
    "diseases": dict(C(d for h in han for d in h["diseases"]).most_common()), "with_non_us_country": sum(1 for h in han if h["countries"]),
    "text_length": lens(han_texts), "extraction_hits_all": hits(han_texts),
    "sample_seed": 20261213, "sample_nums": [h["num"] for h in han_sample], "extraction_hits_sample20": hits([h["text"] for h in han_sample]),
    "older_notices_note": "Notices before han00485 (2023) are not in the www.cdc.gov sitemap; earlier issues live on archive.cdc.gov and emergency.cdc.gov (not fetched).",
}
out["cdc_terms"] = T.check("cdc_agencymaterials.html", "https://www.cdc.gov/other/agencymaterials.html",
                           ["Most of the information on the CDC and ATSDR websites is not subject to copyright, is in the public domain, and may be freely used or reproduced without obtaining copyright permission."],
                           keywords=["public domain"])

# 2. ECDC Communicable Disease Threats Reports ----------------------------------------------------------------
idx, _ = slow_get("ecdc_sitemap.xml", "https://www.ecdc.europa.eu/sitemap.xml")
pages = [p.replace("&amp;", "&") for p in re.findall(r"<loc>(.*?)</loc>", idx.decode())]
ecdc_urls = []
for i, p in enumerate(pages):
    b, why = slow_get(f"ecdc_sitemap_{i + 1}.xml", p)
    if b:
        ecdc_urls += re.findall(r"<loc>(https://www\.ecdc\.europa\.eu/en/[^<]*)</loc>", b.decode())
ecdc_urls = sorted(set(ecdc_urls))


def cdtr_end(u):
    m = re.search(r"(20\d\d)-week-(\d{1,2})$", u) or re.search(r"week-(\d{1,2})-.*?(20\d\d)$", u)
    if not m:
        return None
    y, w = (int(m.group(1)), int(m.group(2))) if m.re.pattern.startswith("(20") else (int(m.group(2)), int(m.group(1)))
    try:
        return datetime.date.fromisocalendar(y, w, 5)
    except ValueError:
        return None


cdtr = [{"url": u, "end": cdtr_end(u)} for u in ecdc_urls if "/publications-data/communicable-disease-threats-report" in u]
epi_updates = [u for u in ecdc_urls if "epidemiological-update" in u]
rss, _ = slow_get("ecdc_epi_update_rss.xml", "https://www.ecdc.europa.eu/en/taxonomy/term/1310/feed")
rss_items = re.findall(r"<item>.*?<title>(.*?)</title>.*?<pubDate>(.*?)</pubDate>", rss.decode(), re.S) if rss else []
dated = [c for c in cdtr if c["end"]]
out["ecdc_cdtr"] = {
    "sitemap": "https://www.ecdc.europa.eu/sitemap.xml", "sitemap_urls": len(ecdc_urls), "cdtr_landing_pages": len(cdtr), "cdtr_with_parsed_week": len(dated),
    "cdtr_first_week_end": min(c["end"] for c in dated).isoformat(), "cdtr_last_week_end": max(c["end"] for c in dated).isoformat(),
    "cdtr_per_year": dict(sorted(C(c["end"].year for c in dated).items())), "epidemiological_update_urls": len(epi_updates),
    "epidemiological_update_urls_2023_on": len([u for u in epi_updates if re.search(r"202[3-6]", u)]),
    "epi_update_rss_items": len(rss_items), "epi_update_rss_titles": [re.sub(r"\s+", " ", t) for t, _ in rss_items],
}
out["ecdc_terms"] = T.check("ecdc_copyright.html", "https://www.ecdc.europa.eu/en/copyright",
                            ["Unless otherwise stated, information and documents made publicly available on ECDC web pages and for which ECDC owns the copyright are licenced in accordance with the CC BY 4.0 licence"],
                            keywords=["licen", "third party"])

# 3. Join: HAN notice -> CDTR issued 0-21 days later listing the same disease ---------------------------------
landing = {}


def cdtr_landing(c):
    if c["url"] not in landing:
        b, why = slow_get("cdtr_" + c["url"].rsplit("/", 1)[1][-60:] + ".html", c["url"])
        if b is None:
            landing[c["url"]] = {"error": why}
        else:
            h = b.decode("utf-8", "replace")
            desc = re.search(r'<meta name="description" content="([^"]*)"', h)
            pdf = re.search(r'href="(/sites/default/files/documents/[^"]+\.pdf)"', h)
            landing[c["url"]] = {"description": T.visible(desc.group(1)) if desc else "", "pdf": "https://www.ecdc.europa.eu" + pdf.group(1) if pdf else None}
    return landing[c["url"]]


pairs = []
# ECDC rate-limits this egress (HTTP 429), so only notices about an event outside the US (a non-US country named in the
# title or summary) are paired, against at most the two CDTR issues dated 0-13 days after the notice.
han_disease = [h for h in han if h["diseases"] and h["date"]]
han_intl = [h for h in han_disease if h["countries"]]
for h in han_intl:
    d0 = datetime.date.fromisoformat(h["date"])
    window = sorted((c for c in dated if 0 <= (c["end"] - d0).days <= 13), key=lambda c: c["end"])[:2]
    match = None
    for c in window:
        L = cdtr_landing(c)
        shared = [d for d in h["diseases"] if re.search(DISEASES[d], L.get("description", ""), flags=re.I)]
        if shared:
            match = (c, L, shared)
            break
    pairs.append({"han": h["num"], "han_date": h["date"], "han_title": h["title"], "han_diseases": h["diseases"], "han_countries": h["countries"],
                  "cdtr_window": len(window), "cdtr": match[0]["url"] if match else None, "cdtr_week_end": match[0]["end"].isoformat() if match else None,
                  "cdtr_topics": match[1]["description"] if match else None, "shared_disease": match[2] if match else []})
matched = [p for p in pairs if p["cdtr"]]
# Read the matched CDTR PDF: the paragraphs naming the shared disease, and whether they name the HAN country or cite CDC.
cdtr_texts = {}
for p in matched:
    L = landing[p["cdtr"]]
    if not L.get("pdf"):
        continue
    if L["pdf"] not in cdtr_texts:
        b, why = slow_get("cdtrpdf_" + L["pdf"].rsplit("/", 1)[1], L["pdf"], timeout=180)
        cdtr_texts[L["pdf"]] = pdf_text(b) if b else ""
    txt = cdtr_texts[L["pdf"]]
    paras = [x for x in re.split(r"\n\s*\n", txt) if any(re.search(DISEASES[d], x, flags=re.I) for d in p["shared_disease"])]
    sec = " ".join(re.sub(r"\s+", " ", x) for x in paras)
    p["cdtr_pdf"] = L["pdf"]
    p["cdtr_section_chars"] = len(sec)
    p["cdtr_names_han_country"] = [c for c in p["han_countries"] if c in sec] if p["han_countries"] else ("United States" in sec or "USA" in sec or "US " in sec)
    p["cdtr_cites_cdc"] = bool(re.search(r"\bUS CDC\b|\bCDC\b|Centers for Disease Control", sec))
    p["cdtr_cites_han"] = bool(re.search(RX["cdc_han_mention"], sec, flags=re.I))
    p["excerpt"] = sec[:1500]
json.dump([{k: v for k, v in p.items()} for p in pairs], open(HC_FILE, "w"), indent=1, ensure_ascii=False)
cdtr_all_text = list(t for t in cdtr_texts.values() if t)
out["join_han_cdtr"] = {
    "han_with_disease": len(han_disease), "han_international_paired": len(han_intl), "pairs_with_cdtr_same_disease_0_13_days": len(matched),
    "cdtr_landing_pages_read": len(landing), "cdtr_pdfs_read": len(cdtr_all_text),
    "matched_where_cdtr_names_han_country_or_us": sum(1 for p in matched if p.get("cdtr_names_han_country")),
    "matched_where_cdtr_section_cites_cdc": sum(1 for p in matched if p.get("cdtr_cites_cdc")),
    "matched_where_cdtr_section_cites_han": sum(1 for p in matched if p.get("cdtr_cites_han")),
    "unmatched_han": [(p["han"], p["han_title"][:80]) for p in pairs if not p["cdtr"]],
    "handcheck_sample_file": "outbk_handcheck.json (verdicts by reading the HAN page and the CDTR PDF paragraphs)",
}
out["ecdc_cdtr"]["pdf_text_length"] = lens(cdtr_all_text)
out["ecdc_cdtr"]["pdf_extraction_hits"] = hits(cdtr_all_text)
out["ecdc_cdtr"]["pdf_who_don_urls"] = sum(len(re.findall(RX["who_don_url"], t)) for t in cdtr_all_text)
out["ecdc_cdtr"]["pdf_cdc_han_mentions"] = sum(1 for t in cdtr_all_text if re.search(RX["cdc_han_mention"], t, flags=re.I))
out["cdc_han"]["texts_citing_who_don_url"] = sum(1 for t in han_texts if re.search(RX["who_don_url"], t))
out["cdc_han"]["texts_mentioning_ecdc"] = sum(1 for t in han_texts if re.search(RX["ecdc_mention"], t))
# The HAN page text from strip() has no hrefs; read the raw HTML for WHO DON links.
out["cdc_han"]["html_with_who_don_link"] = sum(1 for h in han if re.search(RX["who_don_url"], open(os.path.join(CACHE, f"han_{h['num']}.html"), encoding="utf-8", errors="replace").read())) if os.environ.get("SCOUT_CACHE") else None

# 4. CDC National Outbreak Reporting System (structured) ------------------------------------------------------
meta = json.loads(S.get("nors_meta.json", "https://data.cdc.gov/api/views/5xkq-dg7x.json"))
NB = "https://data.cdc.gov/resource/5xkq-dg7x.json?"
q = lambda name, soql: json.loads(S.get(name, NB + urllib.parse.urlencode(soql)))
agg = q("nors_agg.json", {"$select": "count(*) as n, min(year) as y0, max(year) as y1, sum(illnesses) as ill, sum(deaths) as dead, sum(hospitalizations) as hosp"})[0]
by_mode = q("nors_mode.json", {"$select": "primary_mode, count(*) as n", "$group": "primary_mode", "$order": "n desc"})
by_year = q("nors_year.json", {"$select": "year, count(*) as n", "$group": "year", "$order": "year"})
top_et = q("nors_etiology.json", {"$select": "etiology, count(*) as n", "$group": "etiology", "$order": "n desc", "$limit": "12"})
row1 = q("nors_rows.json", {"$limit": "25", "$order": "year desc"})
out["cdc_nors"] = {
    "dataset": "https://data.cdc.gov/d/5xkq-dg7x", "name": meta.get("name"), "license": (meta.get("license") or {}).get("name"),
    "rows_updated_at": datetime.datetime.utcfromtimestamp(meta["rowsUpdatedAt"]).date().isoformat() if meta.get("rowsUpdatedAt") else None,
    "columns": [c["fieldName"] for c in meta.get("columns", [])], "rows": int(agg["n"]), "year_range": [agg["y0"], agg["y1"]],
    "sum_illnesses": agg.get("ill"), "sum_hospitalizations": agg.get("hosp"), "sum_deaths": agg.get("dead"),
    "by_primary_mode": {r.get("primary_mode"): int(r["n"]) for r in by_mode}, "by_year_last5": {r["year"]: int(r["n"]) for r in by_year[-5:]},
    "top_etiology": {r.get("etiology"): int(r["n"]) for r in top_et},
    "has_event_identifier_or_han_number": any(re.search(r"han|cdchan|outbreak_id", c["fieldName"], flags=re.I) for c in meta.get("columns", [])),
    "finest_date_field": "year and month" if any(c["fieldName"] == "month" for c in meta.get("columns", [])) else "year",
}

# 5. UKHSA news stories on GOV.UK (free text, OGL) ------------------------------------------------------------
SEARCH = "https://www.gov.uk/api/search.json?"
uk = json.loads(S.get("ukhsa_search.json", SEARCH + urllib.parse.urlencode({
    "filter_organisations": "uk-health-security-agency", "filter_content_store_document_type": "news_story", "q": "outbreak cases",
    "count": "200", "order": "-public_timestamp", "fields": "title,link,public_timestamp,description"})))
uk_all = json.loads(S.get("ukhsa_search_total.json", SEARCH + urllib.parse.urlencode({
    "filter_organisations": "uk-health-security-agency", "filter_content_store_document_type": "news_story", "count": "1", "fields": "public_timestamp",
    "order": "public_timestamp"})))
uk_rows = [r for r in uk["results"] if diseases_in(r["title"] + " " + (r.get("description") or ""))]
uk_sample = random.sample(uk_rows, min(20, len(uk_rows)))
uk_texts = []
for r in uk_sample:
    c = json.loads(S.get("ukhsa_" + r["link"].rsplit("/", 1)[1][:80] + ".json", "https://www.gov.uk/api/content" + r["link"]))
    uk_texts.append(strip((c.get("details") or {}).get("body", "")))
out["ukhsa"] = {
    "search": "GOV.UK search API, organisation uk-health-security-agency, document type news_story", "news_stories_total": uk_all["total"],
    "oldest_news_story": (uk_all["results"][0].get("public_timestamp") or "")[:10] if uk_all["results"] else None,
    "query_outbreak_cases_total": uk["total"], "query_results_read": len(uk["results"]), "with_named_disease": len(uk_rows),
    "diseases": dict(C(d for r in uk_rows for d in diseases_in(r["title"] + " " + (r.get("description") or ""))).most_common(12)),
    "sample20_text_length": lens(uk_texts), "sample20_extraction_hits": hits(uk_texts),
    "sample20_titles": [r["title"] for r in uk_sample],
}
out["govuk_terms"] = T.check("govuk_terms.html", "https://www.gov.uk/help/terms-conditions",
                             ["Most content on GOV.UK is subject to Crown copyright protection and is published under the Open Government Licence ( OGL ), which also sets out which content is exempt."],
                             keywords=["Open Government"])

# 6. WHO Disease Outbreak News (structured JSON API; RED) ----------------------------------------------------
who = []
for skip in range(0, 6000, 100):
    p = json.loads(S.get(f"who_don_{skip}.json", "https://www.who.int/api/news/diseaseoutbreaknews?" + urllib.parse.urlencode(
        {"sf_culture": "en", "$orderby": "PublicationDateAndTime desc", "$top": "100", "$skip": str(skip)})))
    if not p.get("value"):
        break
    who += p["value"]
FIELDS = ["Summary", "Overview", "Epidemiology", "Assessment", "Advice", "Response", "FurtherInformation"]
wdates = sorted((w.get("PublicationDate") or "")[:10] for w in who if w.get("PublicationDate"))
wsample = random.sample([w for w in who if (w.get("PublicationDate") or "") >= "2020"], 20)
wtext = lambda w: " ".join(strip(w.get(f) or "") for f in FIELDS)
out["who_don"] = {
    "api": "https://www.who.int/api/news/diseaseoutbreaknews", "items": len(who), "first": wdates[0], "last": wdates[-1],
    "with_don_id": sum(1 for w in who if w.get("DonId")), "since_2025": sum(1 for d in wdates if d >= "2025"),
    "field_fill": {f: sum(1 for w in who if strip(w.get(f) or "")) for f in FIELDS}, "text_length": lens([wtext(w) for w in who]),
    "sample20_extraction_hits": hits([wtext(w) for w in wsample]),
}
out["who_terms"] = T.check("who_copyright_notice.html", "https://www.who.int/about/policies/copyright-notice",
                           ["Extracts of the information in the web site may be reviewed, reproduced or translated for research or private study but not for sale or for use in conjunction with commercial purposes."],
                           keywords=["commercial"])

# 7. PAHO epidemiological alerts and updates (RED: documents under CC BY-NC-SA 3.0 IGO) -----------------------
ph = S.get("paho_alerts.html", "https://www.paho.org/en/epidemiological-alerts-and-updates").decode("utf-8", "replace")
pdocs = sorted(set(re.findall(r'href="(/en/documents/epi[^"]+)"', ph)))
pdoc = S.get("paho_yf_alert.pdf", "https://www.paho.org/sites/default/files/2026/12/10dec2026pheyellowfeveralertfinalen0.pdf")
ptxt = re.sub(r"\s+", " ", pdf_text(pdoc))
out["paho"] = {"listing": "https://www.paho.org/en/epidemiological-alerts-and-updates", "documents_on_first_page": len(pdocs),
               "first_page_docs": pdocs[:6], "sample_pdf_licence_line": (re.search(r"©[^.]*\. Some rights reserved\. This work is available under license CC BY-NC-SA 3\.0 IGO\.", ptxt) or [None])[0],
               "sample_pdf_extraction_hits": hits([ptxt])}
out["paho_terms"] = T.check("paho_terms.html", "https://www.paho.org/en/terms-and-conditions-use-site", [], keywords=["commercial", "licen"])

# 8. Africa CDC epidemic intelligence weekly reports ---------------------------------------------------------
ah = S.get("africacdc_listing.html", "https://africacdc.org/resources/?wpv_aux_current_post_id=217&wpv_view_count=549&wpv-resource-type=ebs-weekly-reports").decode("utf-8", "replace")
areps = sorted(set(re.findall(r'href="(https://africacdc\.org/download/africa-cdc-epidemic-intelligence-weekly-report-[^"]+)"', ah)))
out["africa_cdc"] = {"listing_reports_on_first_page": len(areps), "examples": areps[:3],
                     "terms_status": {"https://africacdc.org/terms-of-use/": S.status("https://africacdc.org/terms-of-use/")},
                     "footer_terms_links_on_listing": sorted(set(l for l in re.findall(r'href="([^"]+)"', ah) if re.search("terms|copyright|licen|disclaim", l, re.I)))}

S.write(__file__, out)
