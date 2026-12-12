"""Round 39 (2026-12-05) scout: bank-failures. Stdlib only; run with python3 -I and SCOUT_CACHE set.

Members measured: FDIC BankFind failures API (structured), FDIC failed-bank pages and failure press
releases (free text), Wikidata items carrying an FDIC Certificate ID (P11175, structured, CC0), FDIC OIG
failed-bank reviews (free text), NCUA credit-union liquidation press releases (free text) with the NCUA
call-report FOICU file. No person names are counted or copied.
"""
import csv, html, io, json, os, re, sys, urllib.parse, zipfile, collections, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as S

out = {"run_date": "2026-12-05"}


def text(b):
    t = b.decode("utf-8", "replace")
    m = re.search(r"<main.*?</main>", t, re.S)
    t = m.group(0) if m else t
    t = re.sub(r"<script.*?</script>", "", t, flags=re.S)
    t = re.sub(r"<[^>]+>", " ", t)
    return html.unescape(re.sub(r"\s+", " ", t)).strip()


def norm(s):
    s = html.unescape(s or "").lower().replace("&", " and ")
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    stop = {"the", "of", "a", "and", "inc", "na", "n", "fsb", "ssb", "co", "company"}
    return " ".join(w for w in s.split() if w not in stop)


# 1. FDIC BankFind failures API -----------------------------------------------------------------
api = json.loads(S.get("fdic_failures.json", "https://api.fdic.gov/banks/failures?limit=10000&sort_by=FAILDATE&sort_order=DESC"))
rows = [d["data"] for d in api["data"]]
def pdate(s):
    m, d, y = s.split("/")
    return datetime.date(int(y), int(m), int(d))
for r in rows:
    r["_d"] = pdate(r["FAILDATE"])
api_by_cert = {}
for r in rows:
    if r.get("CERT"):
        api_by_cert.setdefault(int(r["CERT"]), []).append(r)
dates = sorted(r["_d"] for r in rows)
out["fdic_api"] = {
    "total_meta": api["meta"]["total"], "rows": len(rows),
    "distinct_cert": len(api_by_cert), "rows_with_cert": sum(1 for r in rows if r.get("CERT")),
    "oldest": str(dates[0]), "newest": str(dates[-1]),
    "restype": collections.Counter(r["RESTYPE"] for r in rows).most_common(),
    "restype1": collections.Counter(r["RESTYPE1"] for r in rows).most_common(),
    "since_2000": sum(1 for r in rows if r["_d"].year >= 2000),
    "in_2025": sum(1 for r in rows if r["_d"].year == 2025), "in_2026": sum(1 for r in rows if r["_d"].year == 2026),
    "with_cost": sum(1 for r in rows if r.get("COST") not in (None, "")),
    "with_acquirer": sum(1 for r in rows if (r.get("BIDNAME") or "").strip()),
    "index_created": api["meta"]["index"]["createTimestamp"],
}

# 2. FDIC failed-bank list, per-bank pages and press releases (free text) -------------------------
csvb = S.get("fdic_banklist.csv", "https://www.fdic.gov/bank-failures/download-data.csv")
crow = list(csv.reader(io.StringIO(csvb.decode("cp1252", "replace"))))
hdr = [h.strip().strip("\xa0").strip("�").strip() for h in crow[0]]
csvrows = [dict(zip(hdr, r)) for r in crow[1:] if r]
csv_certs = [int(r["Cert"]) for r in csvrows]
out["fdic_csv"] = {"header": hdr, "rows": len(csvrows), "certs_in_api": sum(c in api_by_cert for c in set(csv_certs)), "distinct_certs": len(set(csv_certs))}
pages = {}
for pg in range(0, 40):
    b = S.get(f"fdic_fbl_page{pg}.html", f"https://www.fdic.gov/bank-failures/failed-bank-list?page={pg}")
    t = b.decode("utf-8", "replace")
    found = re.findall(r'views-field-title"><a href="([^"]+)" hreflang="en">(.*?)</a>.*?views-field-field-cert">\s*(\d+)', t, re.S)
    if not found or all(int(c) in pages for _, _, c in found):
        break
    for href, name, cert in found:
        pages.setdefault(int(cert), []).append(href)
out["fdic_list_pages"] = {"listing_pages": pg, "certs_with_page": len(pages), "page_links": sum(len(v) for v in pages.values()), "new_style_pages": sum(1 for v in pages.values() if v[0].startswith("/bank-failures/")), "legacy_pages": sum(1 for v in pages.values() if "/resources/resolutions/" in v[0]),
                          "certs_in_api": sum(c in api_by_cert for c in pages)}
# Sample: the 60 newest failures in the CSV (it is newest first) -> bank page -> official press release
RX = {
    "closed_by_chartering_authority": r"was closed (?:today )?by the ([A-Z][A-Za-z ,.&'-]{3,90}?)(?:,| which)",
    "acquirer_agreement": r"entered into (?:a purchase and assumption )?agreement with ([A-Z][^.]{3,120}?) to assume",
    "total_assets": r"\$[\d.,]+ (?:million|billion) in total assets",
    "total_deposits": r"\$[\d.,]+ (?:million|billion) in total deposits",
    "dif_cost_estimate": r"cost to the Deposit Insurance Fund[^.]*?(?:will be|is) \$[\d.,]+ (?:million|billion)",
    "branch_count": r"\b(?:\w+|\d+) branch(?:es)? ",
    "payout_or_no_acquirer": r"(?:did not receive any bids|no other bank|mail checks|paying agent|direct payout)",
}
sample = []
for r in csvrows[:60]:
    c = int(r["Cert"])
    href = (pages.get(c) or [None])[0]
    rec = {"cert": c, "bank": r["Bank Name"].strip(), "closing": r["Closing Date"].strip(), "page": href}
    if href:
        slug = href.rstrip("/").rsplit("/", 1)[1].replace(".html", "")
        pb, err = S.try_get(f"fdic_bank_{slug}.html", href if href.startswith("http") else "https://www.fdic.gov" + href)
        if pb:
            rec["page_chars"] = len(text(pb))
            pr = re.findall(r'href="((?:https://www\.fdic\.gov)?/news/(?:press-releases|news/press)/\d{4}/[^"]+)"', pb.decode("utf-8", "replace"))
            pr = [u for u in pr if not re.search(r"fdic-(issues|survey|announces)-", u)]
            if pr:
                url = pr[0] if pr[0].startswith("http") else "https://www.fdic.gov" + pr[0]
                rec["press_release"] = url
                b, err = S.try_get("fdic_pr_" + url.rsplit("/", 1)[1] + ".html", url)
                if b:
                    t = text(b)
                    rec["pr_chars"] = len(t)
                    rec["pr_hits"] = {k: bool(re.search(v, t)) for k, v in RX.items()}
                    m = re.search(RX["closed_by_chartering_authority"], t)
                    rec["closed_by"] = m.group(1).strip() if m else None
                    rec["pr_names_bank"] = norm(r["Bank Name"]).split()[0] in norm(t)
                else:
                    rec["pr_error"] = err
        else:
            rec["page_error"] = err
    sample.append(rec)
prs = [s for s in sample if "pr_chars" in s]
out["fdic_free_text_sample"] = {
    "sampled_newest_failures": len(sample), "with_bank_page": sum(1 for s in sample if "page_chars" in s),
    "with_press_release_link": sum(1 for s in sample if "press_release" in s), "press_releases_read": len(prs),
    "bank_page_chars": sum(s.get("page_chars", 0) for s in sample), "press_release_chars": sum(s["pr_chars"] for s in prs),
    "regex_hits": {k: sum(1 for s in prs if s["pr_hits"][k]) for k in RX},
    "press_release_names_bank": sum(1 for s in prs if s["pr_names_bank"]),
    "closed_by": collections.Counter(s.get("closed_by") for s in prs).most_common(12),
    "oldest_sampled_closing": sample[-1]["closing"],
}
out["fdic_free_text_sample_rows"] = [{k: s.get(k) for k in ("cert", "bank", "closing", "page", "press_release")} for s in sample[:25]]

# 3. Wikidata items with an FDIC Certificate ID (P11175) ------------------------------------------
q = """SELECT ?item ?cert ?itemLabel ?dissolved WHERE { ?item wdt:P11175 ?cert .
 OPTIONAL { ?item wdt:P576 ?dissolved } SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } }"""
wd = json.loads(S.get("wd_p11175.json", "https://query.wikidata.org/sparql?format=json&query=" + urllib.parse.quote(q), accept="application/sparql-results+json"))
wrows = {}
for b in wd["results"]["bindings"]:
    wrows.setdefault(b["item"]["value"].rsplit("/", 1)[1], {"cert": b["cert"]["value"], "label": b["itemLabel"]["value"], "dissolved": b.get("dissolved", {}).get("value", "")[:10]})
wd_match = []
for qid, w in wrows.items():
    c = int(w["cert"]) if w["cert"].isdigit() else None
    if c in api_by_cert:
        f = api_by_cert[c][0]
        wd_match.append({"qid": qid, "cert": c, "wikidata_label": w["label"], "wikidata_dissolved": w["dissolved"],
                         "fdic_name": f["NAME"], "fdic_citystate": f["CITYST"], "fdic_faildate": str(f["_d"]), "fdic_acquirer": f.get("BIDNAME")})
out["wikidata"] = {"items": len(wrows), "with_dissolved_date": sum(1 for w in wrows.values() if w["dissolved"]),
                   "numeric_cert": sum(1 for w in wrows.values() if w["cert"].isdigit()),
                   "cert_resolves_to_fdic_failure": len(wd_match),
                   "matched_with_wikidata_dissolved_date": sum(1 for m in wd_match if m["wikidata_dissolved"]),
                   "dissolved_year_equals_fail_year": sum(1 for m in wd_match if m["wikidata_dissolved"][:4] == m["fdic_faildate"][:4])}
out["wikidata_matches"] = wd_match

# 4. FDIC OIG failed-bank reports (material loss, in-depth and failed bank reviews) ----------------
oig = []
for p in range(0, 20):
    b = S.get(f"oig_bf_p{p}.html", f"https://www.fdicoig.gov/reports-publications/bank-failures?page={p}")
    t = b.decode("utf-8", "replace")
    items = re.findall(r'href="(/reports-publications/bank-failures/[^"?]+)"[^>]*>\s*(.*?)\s*</a>', t, re.S)
    new = [(h, html.unescape(re.sub(r"<[^>]+>", "", n)).strip()) for h, n in items]
    new = [x for x in new if x[1]]
    if not new:
        break
    tt = text(b)
    for h, n in new:
        m = re.search(re.escape(n) + r" Report Number (\S+(?: Memorandum No\. \S+)?)", tt)
        d = re.search(r"([A-Z][a-z]+ \d{1,2}, \d{4}) " + re.escape(n), tt)
        oig.append({"href": h, "title": n, "report_number": m.group(1) if m else None, "date": d.group(1) if d else None})
seen = set(); oig = [o for o in oig if not (o["href"] in seen or seen.add(o["href"]))]
out["fdic_oig"] = {"listing_pages": p, "reports": len(oig),
                   "material_loss_review": sum(1 for o in oig if "aterial" in o["title"]),
                   "failed_bank_review": sum(1 for o in oig if "ailed" in o["title"]),
                   "in_depth_review": sum(1 for o in oig if "n-Depth" in o["title"] or "In Depth" in o["title"]),
                   "with_date": sum(1 for o in oig if o["date"]), "with_report_number": sum(1 for o in oig if o["report_number"])}
yrs = sorted(datetime.datetime.strptime(o["date"], "%B %d, %Y").date() for o in oig if o["date"])
out["fdic_oig"].update({"oldest": str(yrs[0]) if yrs else None, "newest": str(yrs[-1]) if yrs else None})
# Candidate join: the bank named in the report title (normalised) equals an FDIC failure name, and the
# failure falls within 4 years before the report date.
def oig_bank(title):
    t = re.sub(r"^(Material Loss Review of the|Material Loss Review of|Material Loss Review -|In-Depth Review of the Failure of|In-Depth Review of|Failed Bank Review[ ,\-–]*)\s*", "", title.strip(), flags=re.I)
    t = re.sub(r"\s*\(.*?\)\s*$", "", t)
    t = re.sub(r"\s+of New York$", "", t)
    parts = [x.strip() for x in re.split(r"[,|]", t)]
    return parts[0], parts[1:] if len(parts) > 1 else []
by_name = collections.defaultdict(list)
for r in rows:
    by_name[norm(r["NAME"])].append(r)
oig_pairs = []
for o in oig:
    nm, rest = oig_bank(o["title"])
    od = datetime.datetime.strptime(o["date"], "%B %d, %Y").date() if o["date"] else None
    cands = [r for r in by_name.get(norm(nm), []) + [r for k, v in by_name.items() if k != norm(nm) and len(norm(nm)) > 6 and k.startswith(norm(nm) + " ") for r in v] if od is None or (od - datetime.timedelta(days=4 * 365) <= r["_d"] <= od)]
    # When the title names a city, the FDIC record must be in that city (resolves reports with no date).
    city = norm(rest[0]) if rest else ""
    if city:
        cands = [r for r in cands if norm(r["CITY"]) == city]
    o["candidates"] = len(cands)
    if len(cands) >= 1:
        f = sorted(cands, key=lambda r: r["_d"])[-1]
        oig_pairs.append({"oig_title": o["title"], "oig_date": o["date"], "oig_report_number": o["report_number"], "oig_href": o["href"],
                          "fdic_cert": f["CERT"], "fdic_name": f["NAME"], "fdic_citystate": f["CITYST"], "fdic_faildate": str(f["_d"]), "candidates": len(cands)})
out["fdic_oig_join"] = {"reports": len(oig), "title_names_city": sum(1 for o in oig if oig_bank(o["title"])[1]), "with_candidate": len(oig_pairs), "with_one_candidate": sum(1 for x in oig_pairs if x["candidates"] == 1)}
out["fdic_oig_pairs"] = oig_pairs
out["fdic_oig_unmatched_titles"] = [o["title"] for o in oig if not o["candidates"]][:40]

# 5. NCUA press releases: liquidations, conservatorships, assisted mergers --------------------------
nc = []
for p in range(0, 40):
    b = S.get(f"ncua_pr_p{p}.html", f"https://ncua.gov/news/press-releases?page={p}&sort=date&dir=desc&sq=")
    links = sorted(set(re.findall(r'href="(/newsroom/press-release/\d{4}/[^"#?]+)"', b.decode("utf-8", "replace"))))
    if not links:
        break
    nc.extend(links)
nc = list(dict.fromkeys(nc))
EVT = re.compile(r"(credit-union-closes|liquidat|conserv|-closes-|assumes-members|merges)")
evt = [u for u in nc if EVT.search(u)]
out["ncua_listing"] = {"listing_pages": p, "press_releases": len(nc), "years": dict(collections.Counter(u.split("/")[3] for u in nc)),
                       "failure_event_slugs": len(evt),
                       "kind": dict(collections.Counter(("liquidation/closure" if re.search("closes|liquidat", u) else "conservatorship" if "conserv" in u else "merger") for u in evt))}
zb = S.get("ncua_call_2026_06.zip", "https://ncua.gov/files/publications/analysis/call-report-data-2026-06.zip")
z = zipfile.ZipFile(io.BytesIO(zb))
fo = [n for n in z.namelist() if n.upper().startswith("FOICU")][0]
foicu = list(csv.DictReader(io.StringIO(z.read(fo).decode("latin-1"))))
cu_by = collections.defaultdict(list)
STATES = {}
def cunorm(s):
    s = norm(s)
    return re.sub(r"\b(federal credit union|credit union|fcu)\b", "", s).strip()
for r in foicu:
    cu_by[(cunorm(r["CU_NAME"]), r["CITY"].strip().lower())].append(r)
NCRX = {
    "liquidated_or_closed": r"\b(?:liquidated|liquidate|closed)\b",
    "conservatorship": r"conservatorship|conserved",
    "assuming_credit_union": r"(?:assum(?:e|ed|es) the members|purchase and assumption|will assume)",
    "members_count": r"\b[\d,]+ members\b",
    "assets_amount": r"assets of \$[\d.,]+(?: million| billion)?",
    "insolvent_or_reason": r"insolven|no prospect for restoring viable|unsafe and unsound|fraud",
    "city_state": r"\bin ([A-Z][A-Za-z.' ]+), ([A-Z][a-z]+(?: [A-Z][a-z]+)?)\b",
}
ncs = []
for u in evt:
    b, err = S.try_get("ncua_" + u.rsplit("/", 1)[1] + ".html", "https://ncua.gov" + u)
    if not b:
        ncs.append({"url": u, "error": err}); continue
    t = text(b)
    t = t.split(" Latest News ")[0]
    h = re.search(r"\(([A-Z][a-z]+\.? \d{1,2}, \d{4})\)", t)
    rec = {"url": u, "chars": len(t), "date": h.group(1) if h else None, "hits": {k: bool(re.search(v, t)) for k, v in NCRX.items()}}
    nm = re.search(r"([A-Z0-9][A-Za-z0-9&.' -]*?(?:Federal )?Credit Union)", t)
    rec["cu_named"] = nm.group(1).strip() if nm else None
    cs = re.search(NCRX["city_state"], t)
    rec["city"], rec["state"] = (cs.group(1), cs.group(2)) if cs else (None, None)
    c = cu_by.get((cunorm(rec["cu_named"]), (rec["city"] or "").strip().lower())) if rec["cu_named"] else None
    rec["call_report_candidates"] = len(c or [])
    if c:
        rec["call_report_cu_number"] = c[0]["CU_NUMBER"]; rec["call_report_city"] = c[0]["CITY"]; rec["call_report_state"] = c[0]["STATE"]
    ncs.append(rec)
ok = [r for r in ncs if "chars" in r]
out["ncua_events"] = {"read": len(ok), "chars": sum(r["chars"] for r in ok), "regex_hits": {k: sum(1 for r in ok if r["hits"][k]) for k in NCRX},
                      "names_a_credit_union": sum(1 for r in ok if r["cu_named"]),
                      "in_june_2026_call_report_by_name_and_city": sum(1 for r in ok if r["call_report_candidates"]),
                      "unique_name_match": sum(1 for r in ok if r["call_report_candidates"] == 1),
                      "foicu_rows": len(foicu), "foicu_cycle": foicu[0].get("CYCLE_DATE")}
out["ncua_event_rows"] = [{k: r.get(k) for k in ("url", "date", "cu_named", "city", "state", "call_report_candidates", "call_report_cu_number", "call_report_city", "call_report_state")} for r in ncs]

# 6. Terms pages ---------------------------------------------------------------------------------
terms = {}
for name, url, needles in [
    ("fdic_website_policies", "https://www.fdic.gov/about/website-policies", ["Access to or use of the FDIC website constitutes consent", "makes no express or implied warranty", "copyright"]),
    ("fdic_oig_information_quality", "https://www.fdicoig.gov/information-quality", ["considered public information and may be distributed"]),
    ("wikidata_copyright", "https://www.wikidata.org/wiki/Wikidata:Copyright", ["Creative Commons CC0 License"]),
    ("ncua_privacy", "https://ncua.gov/privacy", ["copyright", "public domain", "Website Privacy Policy"]),
]:
    t = text(S.get(name + ".html", url))
    terms[name] = {"url": url, "chars": len(t), "found": {n: (t[t.find(n) - 200 if t.find(n) > 200 else 0: t.find(n) + 250] if n in t else None) for n in needles}}
out["terms"] = terms

S.write(__file__, out)
