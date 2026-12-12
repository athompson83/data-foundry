"""Round 41 (2026-12-12) screening of the `legislative-bills` data type. Stdlib only.

Run from this directory with SCOUT_CACHE pointing at a scratch directory (never inside the repo):
    SCOUT_CACHE=/path/to/cache-bills python3 bills_measure.py
Writes bills_measure.json (counts, hit rates, joins, seeded hand-check sample; no raw bodies).

Members screened:
  * GovInfo BILLSTATUS bulk XML, 119th Congress (reused candidate legislation-us-govinfo-billstatus)
  * GovInfo PLAW public laws, 119th Congress (USLM XML zip): the public law -> bill crosswalk
  * Federal Register API documents citing "Public Law 119-n" (free text; Office of the Federal Register)
  * UK Parliament Bills API (bills, stages, sponsors, publications incl. the Act of Parliament link)
  * legislation.gov.uk UK Public General Acts (reused candidate legislation-uk-gov-acts), year CSV listings
  * California Legislature pubinfo bulk downloads (daily zip)
  * Gated: congress.gov API (DEMO_KEY)
"""
import collections, csv, html, io, json, os, random, re, sys, time, urllib.parse, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib
from scoutlib import get, status, try_get, write
import termslib

random.seed(20261212)
out = {"run_date": time.strftime("%Y-%m-%d"), "data_type": "legislative-bills"}


def pct(a, b):
    return f"{a}/{b}"


def jget(name, url, timeout=120):
    return json.loads(get(name, url, timeout=timeout, accept="application/json"))


def safe(s):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s)[:150]


def norm_title(s):
    return re.sub(r"[^a-z0-9]+", " ", html.unescape(s or "").lower().replace("’", "'")).strip()


# --- 1. Terms ------------------------------------------------------------------------------------------------------
Q_GI = "Copyright protection under this title is not available for any work of the United States Government"
Q_LEG = "All content is available under the Open Government Licence v3.0 except where otherwise stated"
Q_PLAW = "Pursuant to Title 17 Section 105 of the United States Code, this file is not subject to copyright protection and is in the public domain."
Q_FR = "programmatic access to these sites is limited to access to our extensive developer APIs"
out["terms"] = {
    "govinfo_policies": termslib.check("terms_govinfo.html", "https://www.govinfo.gov/about/policies", [Q_GI]),
    "legislation_gov_uk": termslib.check("terms_leg.html", "https://www.legislation.gov.uk/developer/formats/xml", [Q_LEG]),
    "federalregister_understanding": termslib.check("terms_fr.html", "https://www.federalregister.gov/reader-aids/using-federalregister-gov/understanding-the-federal-register", [Q_FR]),
    "parliament_open_parliament_licence": termslib.check("terms_opl.html", "https://www.parliament.uk/site-information/copyright-parliament/open-parliament-licence/", []),
    "bills_api_docs": termslib.check("terms_billsapi.html", "https://bills-api.parliament.uk/index.html", [], ["licen", "copyright", "Open Parliament"]),
    "leginfo_ca_home": termslib.check("terms_leginfo.html", "https://leginfo.legislature.ca.gov/faces/home.xhtml", [], ["copyright", "terms"]),
}
sw = jget("bills_swagger.json", "https://bills-api.parliament.uk/swagger/v1/swagger.json")
out["terms"]["bills_api_swagger_info"] = {k: sw["info"].get(k) for k in ("title", "version", "license", "termsOfService")}

# --- 2. GovInfo PLAW (119th Congress public laws): public law -> bill ----------------------------------------------
plaw_list = jget("plaw_119_public.json", "https://www.govinfo.gov/bulkdata/json/PLAW/119/public")["files"]
pz = zipfile.ZipFile(io.BytesIO(get("PLAW-119-public.zip", "https://www.govinfo.gov/bulkdata/PLAW/119/public/PLAW-119-public.zip")))
laws = {}
for n in pz.namelist():
    if not n.endswith(".xml"):
        continue
    x = pz.read(n).decode("utf-8", "replace")
    pl = re.search(r"<citableAs>Public Law (\d+)[–-](\d+)</citableAs>", x)
    if not pl:
        continue
    stat = re.search(r"<citableAs>(\d+ Stat\. \d+)</citableAs>", x)
    title = re.search(r"<dc:title>(.*?)</dc:title>", x, re.S)
    lh = re.search(r"<legislativeHistory.*?</legislativeHistory>", x, re.S)
    bill = re.search(r"\b(H\. ?R\.|S\.|H\. ?J\. ?Res\.|S\. ?J\. ?Res\.) ?(\d+)", re.sub(r"<[^>]+>", " ", lh.group(0)) if lh else "")
    laws[f"{pl.group(1)}-{pl.group(2)}"] = {"stat": stat.group(1) if stat else None, "approved": (re.search(r"<approvedDate>([\d-]+)</approvedDate>", x) or [None, None])[1],
                                           "title": re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", title.group(1)))) if title else "",
                                           "bill": f"{bill.group(1).replace(' ', '')} {bill.group(2)}" if bill else None}
TYPE = {"H.R.": "hr", "S.": "s", "H.J.Res.": "hjres", "S.J.Res.": "sjres"}
out["govinfo_plaw_119"] = {"files_listed": len(plaw_list), "public_laws_parsed": len(laws), "with_bill_number": sum(1 for v in laws.values() if v["bill"]),
                           "with_statutes_at_large_citation": sum(1 for v in laws.values() if v["stat"]),
                           "approved_range": [min(v["approved"] for v in laws.values() if v["approved"]), max(v["approved"] for v in laws.values() if v["approved"])],
                           "highest_law_number": max(laws, key=lambda k: int(k.split("-")[1]))}

# --- 3. GovInfo BILLSTATUS (119th Congress) ------------------------------------------------------------------------
bs = {}
for t in ("hr", "s", "hjres", "sjres", "hres", "sres", "hconres", "sconres"):
    fl = jget(f"billstatus_119_{t}.json", f"https://www.govinfo.gov/bulkdata/json/BILLSTATUS/119/{t}")["files"]
    dates = sorted(f["formattedLastModifiedTime"] for f in fl if not f["folder"])
    bs[t] = {"files": sum(1 for f in fl if not f["folder"] and f["name"].endswith(".xml"))}
out["govinfo_billstatus_119"] = {"files_by_type": bs, "total_files": sum(v["files"] for v in bs.values())}


def billstatus(bill):
    typ, num = bill.split(" ")
    t = TYPE[typ]
    url = f"https://www.govinfo.gov/bulkdata/BILLSTATUS/119/{t}/BILLSTATUS-119{t}{num}.xml"
    body, err = try_get(f"BILLSTATUS-119{t}{num}.xml", url)
    if body is None:
        return {"error": err}
    x = body.decode("utf-8", "replace")
    laws_cited = re.findall(r"<law>\s*<type>([^<]+)</type>\s*<number>([^<]+)</number>", x) or re.findall(r"<item>\s*<type>(Public Law)</type>\s*<number>([^<]+)</number>", x)
    summ = re.findall(r"<summary>.*?<text>(.*?)</text>.*?</summary>", x, re.S)
    summ_txt = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", html.unescape(s)))).strip() for s in summ]
    return {"title": html.unescape((re.search(r"<title>(.*?)</title>", x, re.S) or [None, ""])[1]).strip(), "laws": [f"{a}:{b}" for a, b in laws_cited],
            "sponsor": bool(re.search(r"<sponsors>\s*<item>", x)), "policy_area": (re.search(r"<policyArea>\s*<name>([^<]+)</name>", x) or [None, None])[1],
            "actions": len(re.findall(r"<actionDate>", x)), "summaries": len(summ_txt), "summary_chars": sum(len(s) for s in summ_txt),
            "latest_action": (re.search(r"<latestAction>\s*<actionDate>([^<]+)</actionDate>", x) or [None, None])[1], "update": (re.search(r"<updateDate>([^<]+)</updateDate>", x) or [None, None])[1]}


# --- 4. Federal Register documents citing "Public Law 119-n" (free text) -------------------------------------------
FR = "https://www.federalregister.gov/api/v1/documents.json"
fr_docs, fr_count = [], {}
for term in ('"Public Law 119"', '"Pub. L. 119"'):
    q = urllib.parse.urlencode({"conditions[term]": term, "per_page": 100, "order": "newest", "fields[]": ["document_number", "publication_date", "type", "title", "raw_text_url", "excerpts", "abstract"]}, doseq=True)
    first = jget(f"fr_{safe(term)}_p1.json", f"{FR}?{q}")
    fr_count[term] = first["count"]
    pages = [first]
    for p in range(2, min(first.get("total_pages", 1), 3) + 1):
        pages.append(jget(f"fr_{safe(term)}_p{p}.json", f"{FR}?{q}&page={p}"))
    for pg in pages:
        fr_docs.extend(pg.get("results", []))
uniq = {d["document_number"]: d for d in fr_docs}
fr_dates = sorted(d["publication_date"] for d in uniq.values())
CITE = re.compile(r"\b(?:Public Law|Pub\. ?L\.|P\.L\.)\s*(?:No\.\s*)?(119)\s*[-–‑]\s*(\d{1,3})\b")
# The full-text endpoints (raw_text_url, body_html_url) answer this egress with a "Request Access" page; only /api/v1 is
# served. So the free text read here is each document's abstract plus the search excerpts (the passages of the full
# text around the matched phrase, returned by the API).
probe = []
for dn in random.sample(sorted(uniq), 3):
    body, err = try_get(f"fr_raw_{dn}.txt", uniq[dn]["raw_text_url"], timeout=120)
    probe.append({"document_number": dn, "error": err, "request_access_page": bool(body and b"Request Access" in body[:2000])})
cites, doc_hits, text_chars, contexts = collections.Counter(), 0, [], {}
for dn, d in sorted(uniq.items()):
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", " ".join([d.get("abstract") or "", d.get("excerpts") or ""]))))
    text_chars.append(len(t))
    found = {f"{m.group(1)}-{m.group(2)}" for m in CITE.finditer(t)}
    if found:
        doc_hits += 1
    for c in found:
        cites[c] += 1
        if c not in contexts:
            m = next(m for m in CITE.finditer(t) if f"{m.group(1)}-{m.group(2)}" == c)
            contexts[c] = {"document_number": dn, "fr_type": d["type"], "publication_date": d["publication_date"], "context": t[max(0, m.start() - 160): m.end() + 80]}
out["federal_register_public_law_citations"] = {
    "search_counts": fr_count, "documents_collected_first_pages": len(uniq), "publication_date_range_collected": [fr_dates[0], fr_dates[-1]] if fr_dates else None,
    "type_top": collections.Counter(d["type"] for d in uniq.values()).most_common(5),
    "full_text_endpoint_probe": probe,
    "abstract_plus_excerpts": {"documents": len(uniq), "with_a_119th_public_law_citation": doc_hits, "median_chars": sorted(text_chars)[len(text_chars) // 2] if text_chars else 0,
                               "distinct_laws_cited": len(cites), "citations": sum(cites.values()), "citations_top": cites.most_common(10)}}

# join: cited public law number -> PLAW (bill) -> BILLSTATUS <laws> item
res, bs_cache = [], {}
for c in sorted(cites, key=lambda k: int(k.split("-")[1])):
    law = laws.get(c)
    row = {"public_law": c, "in_plaw": bool(law), "bill": law and law["bill"], "plaw_title": law and law["title"][:200], **contexts[c]}
    if law and law["bill"]:
        b = bs_cache.setdefault(law["bill"], billstatus(law["bill"]))
        row["billstatus_title"] = b.get("title", "")[:200]
        row["billstatus_cites_same_law"] = any(x.endswith(":" + c) for x in b.get("laws", []))
    res.append(row)
out["joins"] = {"public_law_number_fr_to_billstatus": {
    "distinct_cited_laws_in_plaw": pct(sum(1 for r in res if r["in_plaw"]), len(res)),
    "distinct_cited_laws_whose_billstatus_record_names_the_same_public_law": pct(sum(1 for r in res if r.get("billstatus_cites_same_law")), len(res)),
    "citations_resolved": pct(sum(cites[r["public_law"]] for r in res if r.get("billstatus_cites_same_law")), sum(cites.values())),
    "unresolved": [{k: r.get(k) for k in ("public_law", "in_plaw", "bill", "document_number", "publication_date", "context")} for r in res if not r.get("billstatus_cites_same_law")]}}

# BILLSTATUS field coverage over a seeded sample of enacted bills (plus those already fetched)
enacted = sorted({v["bill"] for v in laws.values() if v["bill"]})
for b in random.sample(enacted, min(30, len(enacted))):
    bs_cache.setdefault(b, billstatus(b))
ok = {k: v for k, v in bs_cache.items() if "error" not in v}
plaw_bill_to_law = collections.defaultdict(set)
for k, v in laws.items():
    if v["bill"]:
        plaw_bill_to_law[v["bill"]].add(k)
out["govinfo_billstatus_119"]["enacted_sample"] = {
    "bills": len(bs_cache), "fetched": len(ok), "with_title": sum(1 for v in ok.values() if v["title"]), "with_sponsor": sum(1 for v in ok.values() if v["sponsor"]),
    "with_policy_area": sum(1 for v in ok.values() if v["policy_area"]), "with_crs_summary": sum(1 for v in ok.values() if v["summaries"]),
    "median_summary_chars": sorted(v["summary_chars"] for v in ok.values())[len(ok) // 2] if ok else 0,
    "law_number_agrees_with_plaw": pct(sum(1 for k, v in ok.items() if any(x.split(":")[1] in plaw_bill_to_law[k] for x in v["laws"])), len(ok)),
    "newest_update": max((v["update"] or "") for v in ok.values()) if ok else None}

# --- 5. UK Parliament Bills API -> legislation.gov.uk -----------------------------------------------------------
B = "https://bills-api.parliament.uk/api/v1"
allb = jget("uk_bills_total.json", f"{B}/Bills?Take=1")
ra = jget("uk_bills_ra_p0.json", f"{B}/Bills?BillStage=11&Take=200&Skip=0&SortOrder=DateUpdatedDescending")
ra_items = list(ra["items"])
skip = 200
while skip < ra["totalResults"] and skip < 1000:
    ra_items.extend(jget(f"uk_bills_ra_p{skip}.json", f"{B}/Bills?BillStage=11&Take=200&Skip={skip}&SortOrder=DateUpdatedDescending")["items"])
    skip += 200
sessions = collections.Counter(i["introducedSessionId"] for i in ra_items)
out["uk_bills_api"] = {"all_bills": allb["totalResults"], "royal_assent_bills": ra["totalResults"], "royal_assent_listed": len(ra_items), "isAct_true": sum(1 for i in ra_items if i["isAct"]),
                       "introduced_session_ids": [min(sessions), max(sessions)] if sessions else None, "newest_update": max(i["lastUpdate"] for i in ra_items)[:19]}
uk_sample = random.sample(ra_items, min(60, len(ra_items)))
act_links, long_titles, leg_years = [], 0, collections.defaultdict(set)
for it in uk_sample:
    bid = it["billId"]
    det = jget(f"uk_bill_{bid}.json", f"{B}/Bills/{bid}")
    if det.get("longTitle"):
        long_titles += 1
    pubs = jget(f"uk_bill_{bid}_pubs.json", f"{B}/Bills/{bid}/Publications").get("publications", [])
    links = [l["url"] for p in pubs if p["publicationType"]["id"] == 6 for l in p.get("links", []) if "legislation.gov.uk" in (l.get("url") or "")]
    m = None
    for u in links:
        m = re.search(r"legislation\.gov\.uk/(ukpga|ukla|asp|nisi|anaw|asc|mwa|ukcm)/(\d{4})/(\d+)", u)
        if m:
            break
    act_links.append({"bill_id": bid, "short_title": det.get("shortTitle"), "long_title": det.get("longTitle") or "", "sponsors": len(det.get("sponsors") or []),
                      "act_publication_links": len(links), "act": f"{m.group(1)}/{m.group(2)}/{m.group(3)}" if m else None})
    if m:
        leg_years[(m.group(1), m.group(2))].add(m.group(3))
out["uk_bills_api"]["sample"] = {"bills": len(uk_sample), "with_long_title": long_titles, "with_sponsor": sum(1 for a in act_links if a["sponsors"]),
                                 "with_act_of_parliament_legislation_gov_uk_link": sum(1 for a in act_links if a["act"]),
                                 "act_types": collections.Counter(a["act"].split("/")[0] for a in act_links if a["act"]).most_common()}

leg = {}
for (typ, yr) in sorted(leg_years):
    for p in range(1, 6):
        body = get(f"leg_{typ}_{yr}_p{p}.csv", f"https://www.legislation.gov.uk/{typ}/{yr}/data.csv" + (f"?page={p}" if p > 1 else ""))
        rows = list(csv.DictReader(io.StringIO(body.decode("utf-8-sig", "replace"))))
        for r in rows:
            mm = re.search(r"/id/([a-z]+/\d{4}/\d+)$", r.get("ID", ""))
            if mm:
                leg[mm.group(1)] = {"title": r["TITLE"], "summary": r.get("SUMMARY", ""), "created": r.get("CreationDate")}
        if len(rows) < 20:
            break
linked = [a for a in act_links if a["act"]]
res_uk = []
for a in linked:
    l = leg.get(a["act"])
    lt_b = norm_title(re.sub(r"^A Bill to\s+", "", a["long_title"]))
    lt_l = norm_title(re.sub(r"^An Act to\s+", "", (l or {}).get("summary", "")))
    res_uk.append({**a, "found": bool(l), "leg_title": l and l["title"], "title_equal": bool(l and norm_title(l["title"]) == norm_title(a["short_title"])), "title_equal_ignoring_year": bool(l and re.sub(r" \d{4}$", "", norm_title(l["title"])) == re.sub(r" \d{4}$", "", norm_title(a["short_title"]))),
                   "long_title_equal": bool(l and lt_b and lt_b == lt_l), "royal_assent_leg": l and l["created"]})
out["joins"]["uk_act_chapter_bills_api_to_legislation_gov_uk"] = {
    "act_links_resolved": pct(sum(1 for r in res_uk if r["found"]), len(res_uk)),
    "short_title_equal": pct(sum(1 for r in res_uk if r["title_equal"]), sum(1 for r in res_uk if r["found"])),
    "short_title_equal_ignoring_year": pct(sum(1 for r in res_uk if r["title_equal_ignoring_year"]), sum(1 for r in res_uk if r["found"])),
    "long_title_equal": pct(sum(1 for r in res_uk if r["long_title_equal"]), sum(1 for r in res_uk if r["found"])),
    "years_listed": len(leg_years), "acts_listed_for_those_years": len(leg)}

# --- 6. California Legislature pubinfo -----------------------------------------------------------------------------
idx = get("ca_index.html", "https://downloads.leginfo.legislature.ca.gov/").decode("utf-8", "replace")
files = re.findall(r'href="(pubinfo_[^"]+)"', idx)
dz = zipfile.ZipFile(io.BytesIO(get("ca_pubinfo_daily_Fri.zip", "https://downloads.leginfo.legislature.ca.gov/pubinfo_daily_Fri.zip")))
bill_rows = [l.split("\t") for l in dz.read("BILL_TBL.dat").decode("utf-8", "replace").splitlines() if l.strip()]
lob = [n for n in dz.namelist() if n.startswith("BILL_VERSION_TBL_") and n.endswith(".lob")]
lob_chars = sorted(len(re.sub(r"<[^>]+>", " ", dz.read(n).decode("utf-8", "replace"))) for n in lob)
out["california_pubinfo"] = {"files_listed": len(files), "session_zips": sorted(f for f in files if re.match(r"pubinfo_\d{4}\.zip", f))[-3:],
                             "daily_zip_members": len(dz.namelist()), "bill_tbl_rows": len(bill_rows), "sessions": collections.Counter(r[1].strip("`") for r in bill_rows if len(r) > 1).most_common(3),
                             "measure_types": collections.Counter(r[3].strip("`") for r in bill_rows if len(r) > 3).most_common(6),
                             "bill_version_text_files": len(lob), "bill_version_text_median_chars": lob_chars[len(lob_chars) // 2] if lob_chars else 0}

# --- 7. Congress.gov API (Library of Congress), shared DEMO_KEY --------------------------------------------------
Q_CG = "Congress.gov maintains data exchanges with both chambers of Congress."
Q_CG2 = "The rate limit is set to 5,000 requests per hour."
out["terms"]["congress_gov_api_readme"] = termslib.check("terms_congress_readme.md", "https://raw.githubusercontent.com/LibraryOfCongress/api.congress.gov/main/README.md", [Q_CG, Q_CG2], ["key", "rate"])
cg_items, cg_err = [], None
for off in (0, 250):
    body, cg_err = try_get(f"congress_law_119_{off}.json", f"https://api.congress.gov/v3/law/119?api_key=DEMO_KEY&format=json&limit=250&offset={off}")
    if body is None:
        break
    j = json.loads(body)
    cg_items.extend(j.get("bills", []))
    cg_total = j.get("pagination", {}).get("count")
    if len(cg_items) >= (cg_total or 0):
        break
CGT = {"HR": "H.R.", "S": "S.", "HJRES": "H.J.Res.", "SJRES": "S.J.Res."}
cg_law = {}
for b in cg_items:
    for l in b.get("laws", []):
        if l.get("type") == "Public Law":
            cg_law[l["number"]] = f"{CGT.get(b.get('type', '').upper(), b.get('type'))} {b.get('number')}"
both_cg = sorted(set(cg_law) & set(laws), key=lambda k: int(k.split("-")[1]))
out["congress_gov_api"] = {"error": cg_err, "bills_with_law": len(cg_items), "public_laws": len(cg_law),
                           "newest_update": max((b.get("updateDate") or "") for b in cg_items) if cg_items else None}
out["joins"]["public_law_number_congress_gov_to_plaw"] = {"congress_gov_laws_in_plaw": pct(len(both_cg), len(cg_law)), "plaw_laws_in_congress_gov": pct(len(both_cg), len(laws)),
                                                         "same_bill_number": pct(sum(1 for k in both_cg if cg_law[k] == laws[k]["bill"]), len(both_cg)),
                                                         "differing": [{"law": k, "congress_gov": cg_law[k], "plaw": laws[k]["bill"]} for k in both_cg if cg_law[k] != laws[k]["bill"]][:10]}
out["gated"] = {"note": "congress.gov needs an api.data.gov key; the shared DEMO_KEY answered this run (it answered HTTP 429 on 2026-10-31)"}

out["handcheck_sample"] = {"public_law_fr_to_billstatus": random.sample(res, min(10, len(res))),
                           "public_law_congress_gov_to_plaw": [{"law": k, "congress_gov_bill": cg_law[k], "plaw_bill": laws[k]["bill"], "plaw_title": laws[k]["title"][:160]} for k in random.sample(both_cg, min(8, len(both_cg)))],
                           "uk_act_chapter": [{k: r[k] for k in ("bill_id", "short_title", "act", "leg_title", "title_equal_ignoring_year", "long_title_equal", "royal_assent_leg")} for r in random.sample(res_uk, min(10, len(res_uk)))],
                           "uk_unresolved_or_unequal": [{k: r[k] for k in ("bill_id", "short_title", "act", "leg_title", "title_equal", "long_title_equal")} for r in res_uk if not (r["found"] and r["title_equal_ignoring_year"])]}
write(__file__, out)
