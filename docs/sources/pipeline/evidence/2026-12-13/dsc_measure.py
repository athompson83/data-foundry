"""Round 42 (2026-12-13) screening: drug-safety-communications (regulator safety communications about medicines).

Members measured: FDA Drug Safety Communications (www.fda.gov index + pages), MHRA Drug Safety Update (GOV.UK search and
content API), EMA DHPC and referrals JSON (www.ema.europa.eu download files), Health Canada recalls and safety alerts
open-data index ("Marketed health products" slice), openFDA drug label boxed_warning (api.fda.gov). TGA safety alerts
probed. Stdlib only; every request goes through scoutlib (declared UA, one at a time). Run with SCOUT_CACHE=<dir>.
Writes dsc_measure.json and the join pair samples used for the hand check (dsc_handcheck.json is written by hand).
"""
import collections, datetime, html, json, random, re, statistics, sys, os, urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib, termslib  # noqa: E402

random.seed(42)
out = {"dataset": "drug-safety-communications", "run_date": "2026-12-13"}


def vis(markup):
    return termslib.visible(markup)


def dd(s, fmt):
    try:
        return datetime.datetime.strptime(s, fmt).date()
    except Exception:
        return None


def lens(xs):
    xs = [x for x in xs if x]
    return {"n": len(xs), "median": int(statistics.median(xs)) if xs else 0, "min": min(xs) if xs else 0, "max": max(xs) if xs else 0, "total": sum(xs)}


# Action taxonomy applied to titles (and bodies) of every publisher.
ACTIONS = [
    ("boxed_warning_added", r"\badds? (?:a )?boxed warning|requir\w* (?:a )?boxed warning|boxed warning (?:is )?(?:added|updated)|adds boxed warning"),
    ("boxed_warning_removed", r"remov\w* (?:the )?boxed warning|removal of (?:the )?(?:strongest|boxed) warning"),
    ("warning_removed", r"remov\w* [\w\s]{0,40}warning|removal of [\w\s]{0,40}warning"),
    ("withdrawal_or_suspension", r"withdraw|withdrawn|suspend|suspension|revok|market withdrawal|removed from the market"),
    ("restriction", r"restrict|must (?:now )?only be|should not be used|contraindicat|do not use|no longer be used|limit\w* (?:the )?use"),
    ("rems_or_minimisation", r"\bREMS\b|risk evaluation and mitigation|risk minimi[sz]ation|pregnancy prevention|monitoring|educational material"),
    ("label_change_or_new_warning", r"label|prescribing information|product information|warning|warns|new safety information|update"),
    ("under_review", r"evaluat|review|investigat|ongoing|signal"),
]


def actions(text):
    return [k for k, rx in ACTIONS if re.search(rx, text, flags=re.I)]


# ---------------------------------------------------------------- terms
terms = {}
terms["fda_website_policies"] = termslib.check(
    "terms_fda_policies.html", "https://www.fda.gov/about-fda/about-website/website-policies",
    ["They are in the public domain and may be republished, reprinted and otherwise used freely by anyone without the need to obtain permission from FDA."],
    keywords=("copyright", "public domain", "republish"))
terms["openfda"] = termslib.check(
    "terms_openfda.html", "https://open.fda.gov/terms/",
    ["Unless otherwise noted, the content, data, documentation, code, and related materials on openFDA is public domain and made available with a Creative Commons CC0 1.0 Universal dedication."],
    keywords=("public domain", "copyright"))
terms["govuk"] = termslib.check(
    "terms_govuk.html", "https://www.gov.uk/help/terms-conditions",
    ["You can reproduce content published on GOV.UK under the OGL as long as you follow the licence’s conditions."],
    keywords=("OGL", "Open Government"))
terms["ogl_v3"] = termslib.check(
    "terms_ogl3.html", "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/",
    ["exploit the Information commercially and non-commercially for example, by combining it with other Information, or by including it in your own product or application."])
terms["ema_legal_notice"] = termslib.check(
    "terms_ema.html", "https://www.ema.europa.eu/en/about-us/legal-notice",
    ["for non-commercial and commercial purposes, provided that EMA is always acknowledged as the source of the material.",
     "The above-mentioned permissions do not apply to content supplied by third parties."],
    keywords=("reproduc", "third part"))
terms["ogl_canada"] = termslib.check(
    "terms_oglc.html", "https://open.canada.ca/en/open-government-licence-canada",
    ["The Information Provider grants you a worldwide, royalty-free, perpetual, non-exclusive licence to use the Information, including for commercial purposes, subject to the terms below."])
terms["tga_copyright"] = termslib.check("terms_tga.html", "https://www.tga.gov.au/copyright", [], keywords=("commercial",))
out["terms"] = terms

# ---------------------------------------------------------------- TGA probe
tga = {}
for n, u in [("tga_alerts.html", "https://www.tga.gov.au/safety/safety-monitoring-and-information/safety-alerts"),
             ("tga_root.html", "https://www.tga.gov.au/")]:
    b, err = scoutlib.try_get(n, u)
    tga[u] = err or f"HTTP 200, {len(b)} bytes"
out["tga"] = tga

# ---------------------------------------------------------------- FDA DSC
idx = scoutlib.get("fda_dsc_index.html", "https://www.fda.gov/drugs/drug-safety-and-availability/drug-safety-communications").decode("utf-8", "replace")
tb = idx[idx.find("<tbody>"):idx.find("</tbody>")]
fda_rows = []
for date_s, href, title in re.findall(r'<tr><td>([^<]*)</td><td><a href="([^"]+)"[^>]*>(.*?)</a>', tb, flags=re.S):
    d = dd(date_s.strip(), "%m-%d-%Y") or dd(date_s.strip(), "%m-%d-%y")
    fda_rows.append({"date": d.isoformat() if d else date_s, "url": urllib.parse.urljoin("https://www.fda.gov", href),
                     "title": html.unescape(re.sub(r"<[^>]+>|\s+", " ", title)).strip()})
fda = {"index_rows": len(fda_rows), "index_date_min": min(r["date"] for r in fda_rows), "index_date_max": max(r["date"] for r in fda_rows),
       "per_year": dict(sorted(collections.Counter(r["date"][:4] for r in fda_rows).items())),
       "pre_2020_note": "the index links 'archived versions of Drug Safety Communications published before 2020' on web.archive.org" if "published before 2020" in vis(idx) else None}
bodies = []
for i, r in enumerate(fda_rows):
    b, err = scoutlib.try_get(f"fda_dsc_{i:02d}.html", r["url"])
    if err:
        r["error"] = err
        continue
    t = b.decode("utf-8", "replace")
    m = re.search(r'<article.*?</article>', t, flags=re.S) or re.search(r'<main.*?</main>', t, flags=re.S)
    text = vis(m.group(0) if m else t)
    text = text.split("Content current as of")[0]
    r["chars"] = len(text)
    r["actions_title"] = actions(r["title"])
    r["parenthesised"] = re.findall(r"\(([^()]{3,80})\)", r["title"])
    r["cites_fda_label_or_drugsfda"] = bool(re.search(r"accessdata\.fda\.gov/(?:drugsatfda|scripts/cder/daf)", t))
    r["cites_mhra"] = "gov.uk/drug-safety-update" in t
    r["cites_ema"] = "ema.europa.eu" in t
    r["faers_cases_stated"] = bool(re.search(r"\b\d[\d,]* cases?\b", text))
    bodies.append(text)
    r["text_head"] = text[:300]
fda["pages_fetched"] = len(bodies)
fda["page_chars"] = lens([r.get("chars") for r in fda_rows])
fda["title_action_hits"] = dict(collections.Counter(a for r in fda_rows for a in r.get("actions_title", [])))
fda["titles_with_any_action"] = sum(1 for r in fda_rows if r.get("actions_title"))
fda["titles_with_parenthesised_name"] = sum(1 for r in fda_rows if r.get("parenthesised"))
fda["pages_stating_case_counts"] = sum(1 for r in fda_rows if r.get("faers_cases_stated"))
fda["pages_citing_ema"] = sum(1 for r in fda_rows if r.get("cites_ema"))
fda["pages_citing_mhra"] = sum(1 for r in fda_rows if r.get("cites_mhra"))
out["fda_dsc"] = fda

# ---------------------------------------------------------------- MHRA DSU
s = json.loads(scoutlib.get("mhra_search.json", "https://www.gov.uk/api/search.json?filter_document_type=drug_safety_update&count=1000&fields=title,link,public_timestamp,description"))
mh = s["results"]
mhra = {"search_total": s["total"], "rows": len(mh), "date_min": min(r["public_timestamp"] for r in mh)[:10], "date_max": max(r["public_timestamp"] for r in mh)[:10],
        "per_year": dict(sorted(collections.Counter(r["public_timestamp"][:4] for r in mh).items())),
        "title_has_colon_prefix": sum(1 for r in mh if ":" in r["title"]),
        "description_chars": lens([len(r.get("description") or "") for r in mh]),
        "title_action_hits": dict(collections.Counter(a for r in mh for a in actions(r["title"] + " " + (r.get("description") or ""))))}
mh.sort(key=lambda r: r["public_timestamp"], reverse=True)
recent = mh[:200]
sample = mh  # every item: the first 200 (newest) plus all older ones
cites = []
mhra_docs = []
for r in sample:
    slug = r["link"].rsplit("/", 1)[-1]
    b, err = scoutlib.try_get("mhra_c_" + slug[:150] + ".json", "https://www.gov.uk/api/content" + r["link"])
    if err:
        continue
    c = json.loads(b)
    body = (c.get("details") or {}).get("body") or ""
    text = vis(body)
    links = re.findall(r'href="([^"]+)"', body)
    doc = {"link": r["link"], "title": c["title"], "first_published": (c.get("first_published_at") or "")[:10], "chars": len(text),
           "areas": ((c.get("details") or {}).get("metadata") or {}).get("therapeutic_area", []),
           "ema_referral_urls": sorted({re.sub(r"[#?].*$", "", l).rstrip("/").replace("http://", "https://") for l in links if re.search(r"ema\.europa\.eu/(?:en/)?medicines/human/referrals/", l)}),
           "ema_dhpc_urls": sorted({re.sub(r"[#?].*$", "", l).rstrip("/") for l in links if "ema.europa.eu/en/medicines/dhpc/" in l}),
           "ema_any": sum(1 for l in links if "ema.europa.eu" in l),
           "fda_urls": sorted({l for l in links if "fda.gov" in l}),
           "actions": actions(c["title"] + " " + text[:1500]),
           "withdrawn": bool(c.get("withdrawn_notice"))}
    mhra_docs.append(doc)
mhra["content_sampled"] = len(mhra_docs)
mhra["content_sample_recent_from"] = recent[-1]["public_timestamp"][:10]
mhra["body_chars"] = lens([d["chars"] for d in mhra_docs])
mhra["docs_citing_ema_referral"] = sum(1 for d in mhra_docs if d["ema_referral_urls"])
mhra["docs_citing_ema_dhpc"] = sum(1 for d in mhra_docs if d["ema_dhpc_urls"])
mhra["docs_citing_any_ema"] = sum(1 for d in mhra_docs if d["ema_any"])
mhra["docs_citing_fda"] = sum(1 for d in mhra_docs if d["fda_urls"])
mhra["docs_with_any_action"] = sum(1 for d in mhra_docs if d["actions"])
mhra["action_hits_title_plus_lead"] = dict(collections.Counter(a for d in mhra_docs for a in d["actions"]))
mhra["withdrawn_notices"] = sum(1 for d in mhra_docs if d["withdrawn"])
out["mhra_dsu"] = mhra

# ---------------------------------------------------------------- EMA
dh = json.loads(scoutlib.get("ema_dhpc-output-json-report_en.json", "https://www.ema.europa.eu/en/documents/report/dhpc-output-json-report_en.json"))
rf = json.loads(scoutlib.get("ema_referrals-output-json-report_en.json", "https://www.ema.europa.eu/en/documents/report/referrals-output-json-report_en.json"))
D, R = dh["data"], rf["data"]


def emad(s):
    return dd(s, "%d/%m/%Y")


ema = {"dhpc": {"meta": dh["meta"], "rows": len(D), "category": dict(collections.Counter(r["category"] for r in D)),
                "dhpc_type": dict(collections.Counter(r["dhpc_type"] for r in D)),
                "regulatory_outcome": dict(collections.Counter(r["regulatory_outcome"] or "(blank)" for r in D)),
                "with_active_substance": sum(1 for r in D if r["active_substances"]), "with_atc": sum(1 for r in D if r["atc_code_human"]),
                "with_procedure_number": sum(1 for r in D if r["procedure_number"]), "with_referral_name": sum(1 for r in D if r["referral_name"]),
                "first_published_min": min(emad(r["first_published_date"]) for r in D if emad(r["first_published_date"])).isoformat(),
                "first_published_max": max(emad(r["first_published_date"]) for r in D if emad(r["first_published_date"])).isoformat(),
                "per_year": dict(sorted(collections.Counter(r["first_published_date"][-4:] for r in D).items()))},
       "referrals": {"meta": rf["meta"], "rows": len(R), "category": dict(collections.Counter(r["category"] for r in R)),
                     "safety_referral": dict(collections.Counter(r["safety_referral"] for r in R)),
                     "referral_type": dict(collections.Counter(r["referral_type"] for r in R).most_common(8)),
                     "current_status": dict(collections.Counter(r["current_status"] for r in R).most_common(8)),
                     "human_safety_with_prac_recommendation_date": sum(1 for r in R if r["category"] == "Human" and r["safety_referral"] == "Yes" and r["prac_recommendation_date"]),
                     "with_inn": sum(1 for r in R if r["international_non_proprietary_name_inn_common_name"]),
                     "first_published_min": min(emad(r["first_published_date"]) for r in R if emad(r["first_published_date"])).isoformat(),
                     "last_updated_max": max(emad(r["last_updated_date"]) for r in R if emad(r["last_updated_date"])).isoformat()}}
out["ema"] = ema

# ---------------------------------------------------------------- Health Canada
hc_all = json.loads(scoutlib.get("hc_rsam.json", "https://recalls-rappels.canada.ca/sites/default/files/opendata-donneesouvertes/HCRSAMOpenData.json"))
HC = [r for r in hc_all if r["Organization"] == "Marketed health products"]
hc = {"file_rows": len(hc_all), "slice_rows": len(HC), "category": dict(collections.Counter(r["Category"] for r in HC).most_common(8)),
      "issue": dict(collections.Counter(r["Issue"] or "(blank)" for r in HC).most_common(8)),
      "last_updated_min": min(r["Last updated"] for r in HC if r["Last updated"]), "last_updated_max": max(r["Last updated"] for r in HC if r["Last updated"]),
      "per_year_last_updated": dict(sorted(collections.Counter(r["Last updated"][:4] for r in HC).items())),
      "archived": dict(collections.Counter(r["Archived"] for r in HC)),
      "title_parenthesised": sum(1 for r in HC if re.search(r"\([^()]{3,80}\)", r["Title"])),
      "title_risk_of": sum(1 for r in HC if re.search(r"\brisk of\b", r["Title"], flags=re.I)),
      "title_actions": dict(collections.Counter(a for r in HC for a in actions(r["Title"]))),
      "drug_or_biologic_rows": sum(1 for r in HC if re.search(r"Drugs|Biologic", r["Category"]))}
hc_sample = random.sample([r for r in HC if r["Last updated"] >= "2018"], 20)
hc_pages = []
for r in hc_sample:
    b, err = scoutlib.try_get("hc_page_" + r["NID"] + ".html", r["URL"])
    if err:
        hc_pages.append({"nid": r["NID"], "error": err})
        continue
    t = b.decode("utf-8", "replace")
    m = re.search(r"<main.*?</main>", t, flags=re.S)
    text = vis(m.group(0) if m else t)
    hc_pages.append({"nid": r["NID"], "title": r["Title"], "chars": len(text),
                     "has_summary_or_issue": bool(re.search(r"\b(?:Summary|Issue|Key messages?)\b", text)),
                     "dhpc_or_hpc_letter": bool(re.search(r"Dear Health ?care Professional|health professional risk communication|Healthcare professional", text, flags=re.I)),
                     "cites_fda": "fda.gov" in t, "cites_ema": "ema.europa.eu" in t, "actions": actions(r["Title"] + " " + text[:2000])})
hc["sample_pages"] = len(hc_pages)
hc["sample_page_chars"] = lens([p.get("chars") for p in hc_pages])
hc["sample_pages_with_action"] = sum(1 for p in hc_pages if p.get("actions"))
hc["sample_pages_hcp_letter"] = sum(1 for p in hc_pages if p.get("dhpc_or_hpc_letter"))
hc["sample_pages_citing_fda"] = sum(1 for p in hc_pages if p.get("cites_fda"))
out["health_canada"] = hc
out["health_canada_sample"] = hc_pages

# ---------------------------------------------------------------- substance vocabulary and cross-publisher pairs
vocab = set()
for r in D:
    for a in re.split(r"[;,/]| and ", r["active_substances"].lower()):
        a = re.sub(r"\b(hydrochloride|sodium|acetate|maleate|mesylate|sulfate|sulphate|phosphate|citrate|tartrate|besilate|potassium|calcium|dihydrate|monohydrate|pegol)\b", "", a).strip()
        if len(a) >= 5:
            vocab.add(a)
for r in R:
    for a in re.split(r"[;,/]| and ", r["international_non_proprietary_name_inn_common_name"].lower()):
        a = a.strip(" -")
        if 5 <= len(a) <= 40 and "containing" not in a and "medicinal" not in a:
            vocab.add(a)
for r in fda_rows:
    for p in r.get("parenthesised", []):
        for a in re.split(r"[;,/]| and ", p.lower()):
            a = a.strip()
            if 5 <= len(a) <= 40 and not re.search(r"\b(xr|er|glp|ra|rems|otc|pbc|anca)\b", a):
                vocab.add(a)
STOP = {"vaccine", "insulin", "covid", "human", "tablets", "injection"}
vocab = {v for v in vocab if v not in STOP}
out["substance_vocab_size"] = len(vocab)
vrx = re.compile(r"\b(" + "|".join(sorted((re.escape(v) for v in vocab), key=len, reverse=True)) + r")\b", re.I)


def subs(text):
    return {m.lower() for m in vrx.findall(text)}


recs = []
for r in fda_rows:
    recs.append(("FDA", r["date"], r["title"], r["url"], subs(r["title"])))
for r in mh:
    recs.append(("MHRA", r["public_timestamp"][:10], r["title"], "https://www.gov.uk" + r["link"], subs(r["title"] + " " + (r.get("description") or ""))))
for r in D:
    d = emad(r["first_published_date"])
    if r["category"] == "Human" and d:
        recs.append(("EMA-DHPC", d.isoformat(), f'{r["name_of_medicine"]} ({r["active_substances"]}): {r["dhpc_type"]}', r["dhpc_url"], subs(r["active_substances"])))
for r in HC:
    if r["Last updated"]:
        recs.append(("HC", r["Last updated"][:10], r["Title"], r["URL"], subs(r["Title"])))
out["records_with_substance"] = dict(collections.Counter(p for p, _, _, _, s_, in recs if s_))
out["records_total_for_join"] = dict(collections.Counter(p for p, *_ in recs))


def iso(s):
    return datetime.date.fromisoformat(s[:10])


pairs = collections.defaultdict(list)
for i, a in enumerate(recs):
    for b in recs[i + 1:]:
        if a[0] == b[0] or not (a[4] & b[4]):
            continue
        gap = abs((iso(a[1]) - iso(b[1])).days)
        if gap <= 365:
            k = tuple(sorted((a[0], b[0])))
            pairs[k].append({"a": a[:4], "b": b[:4], "shared": sorted(a[4] & b[4]), "gap_days": gap})
out["substance_window_pairs"] = {"-".join(k): len(v) for k, v in pairs.items()}
fda_with_pair = {p["a"][3] if p["a"][0] == "FDA" else p["b"][3] for k, v in pairs.items() if "FDA" in k for p in v}
out["fda_dsc_with_any_counterpart"] = f"{len(fda_with_pair)}/{len(fda_rows)}"
fm = [p for k, v in pairs.items() if k == ("FDA", "MHRA") for p in v]
out["fda_mhra_distinct_fda"] = len({(p["a"] if p["a"][0] == "FDA" else p["b"])[3] for p in fm})
hand = {}
for k, v in pairs.items():
    v.sort(key=lambda p: p["gap_days"])
    hand["-".join(k)] = random.sample(v, min(len(v), 12)) if len(v) > 12 else v
out["handcheck_samples"] = hand

# ---------------------------------------------------------------- declared: MHRA cites EMA referral / DHPC URL
ref_by_url = {r["referral_url"].rstrip("/"): r for r in R}
dhpc_by_url = {r["dhpc_url"].rstrip("/"): r for r in D}
cit = []
for d in mhra_docs:
    for u in d["ema_referral_urls"]:
        u2 = u.replace("/en/medicines/", "/en/medicines/") if "/en/" in u else u.replace("ema.europa.eu/medicines", "ema.europa.eu/en/medicines")
        hit = ref_by_url.get(u2)
        cit.append({"mhra": d["link"], "mhra_title": d["title"], "mhra_date": d["first_published"], "url": u2, "resolves": bool(hit),
                    "ema_inn": hit and hit["international_non_proprietary_name_inn_common_name"], "ema_safety": hit and hit["safety_referral"],
                    "ema_prac_date": hit and hit["prac_recommendation_date"], "ema_name": hit and hit["referral_name"]})
out["mhra_cites_ema_referral"] = {"citations": len(cit), "distinct_urls": len({c["url"] for c in cit}), "resolved": sum(c["resolves"] for c in cit),
                                  "docs": len({c["mhra"] for c in cit}), "unresolved_examples": [c["url"] for c in cit if not c["resolves"]][:8]}
out["mhra_cites_ema_referral_sample"] = random.sample([c for c in cit if c["resolves"]], min(12, sum(c["resolves"] for c in cit)))
dc = []
for d in mhra_docs:
    for u in d["ema_dhpc_urls"]:
        hit = dhpc_by_url.get(u)
        dc.append({"mhra": d["link"], "url": u, "resolves": bool(hit), "ema_substance": hit and hit["active_substances"]})
out["mhra_cites_ema_dhpc"] = {"citations": len(dc), "resolved": sum(c["resolves"] for c in dc), "rows": dc[:10]}

# ---------------------------------------------------------------- openFDA boxed_warning (same publisher as FDA DSC)
ofda = {}
b = json.loads(scoutlib.get("ofda_bw_total.json", "https://api.fda.gov/drug/label.json?search=_exists_:boxed_warning&limit=1"))
ofda["labels_with_boxed_warning"] = b["meta"]["results"]["total"]
ofda["last_updated"] = b["meta"]["last_updated"]
b = json.loads(scoutlib.get("ofda_total.json", "https://api.fda.gov/drug/label.json?limit=1"))
ofda["labels_total"] = b["meta"]["results"]["total"]
bw_checks = []
for r in fda_rows:
    if "boxed_warning_added" not in r.get("actions_title", []):
        continue
    names = [n.strip() for p in r.get("parenthesised", []) for n in re.split(r",| and ", p) if len(n.strip()) > 4]
    m = re.search(r"(?:medicine|drug|for|with|about)\s+([a-z][a-z \-]+?)\s*\(", r["title"], flags=re.I)
    cand = ([re.sub(r"\s+injection$", "", m.group(1).strip(), flags=re.I)] if m else []) + names
    res = None
    for n in cand[:4]:
        q = urllib.parse.quote(f'(openfda.generic_name:"{n}" OR openfda.brand_name:"{n}")')
        body, err = scoutlib.try_get("ofda_bw2_" + re.sub(r"\W+", "_", n.lower()) + ".json", f"https://api.fda.gov/drug/label.json?search={q}+AND+_exists_:boxed_warning&limit=5")
        if body:
            j = json.loads(body)
            res = {"name": n, "labels_with_bw": j["meta"]["results"]["total"],
                   "bw_head": [(" ".join(x.get("boxed_warning", [""]))[:220]) for x in j["results"][:2]],
                   "effective_time": [x.get("effective_time") for x in j["results"][:2]]}
            break
        res = {"name": n, "error": err}
    bw_checks.append({"dsc": r["title"], "date": r["date"], "openfda": res})
ofda["dsc_boxed_warning_titles"] = len(bw_checks)
ofda["dsc_boxed_warning_found_in_openfda"] = sum(1 for c in bw_checks if c["openfda"] and c["openfda"].get("labels_with_bw"))
ofda["checks"] = bw_checks
out["openfda_boxed_warning"] = ofda

out["fda_dsc_rows"] = [{k: r.get(k) for k in ("date", "title", "url", "chars", "actions_title", "parenthesised")} for r in fda_rows]
scoutlib.write(__file__, out)
