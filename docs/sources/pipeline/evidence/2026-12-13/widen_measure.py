"""Round 42 (2026-12-13) widening of consumer-product-recalls-north-america (members cpsc-recalls and
health-canada-consumer-product-recalls) with US Coast Guard recreational boat and associated-equipment recalls.

1. USCG Office of Auxiliary and Boating Safety, Product Assurance Branch, "Recalls" list on uscgboating.org:
   every listing page (structured: number, MIC, company, model, opened date) and a seeded sample of detail pages;
   plus the site's linked "Cases and Campaigns.xlsx" workbook (free text: problem codes and case comments).
2. Linkage: USCG campaigns against Health Canada consumer-product notices and CPSC recalls (candidate: company
   token + model token or two product words; date window 400 days against CPSC RecallDate or HC "Last updated"),
   and any CPSC/HC notice that names the Coast Guard.
3. Capture completeness of the two existing members: the live api.data.aroqon.com /v1/product-recalls/stats counts
   against the full CPSC Recall API and the full Health Canada open-data index, and public notice pages for the
   oldest CPSC recalls and a seeded sample.
Run: SCOUT_CACHE=<scratch dir> python3 -I -B widen_measure.py  (stdlib only; writes widen_measure.json).
Personal data: the workbook's Source column names complainants and its Officer column holds staff initials; detail
pages carry a "Company Official" field. None of these is kept in the output; only firm, model and problem text."""
import collections, datetime as dt, html, json, os, random, re, sys, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as S
import termslib as T

out = {"run_date": "2026-12-13"}
BASE = "https://uscgboating.org/content/"


def vis(b):
    t = b.decode("utf-8", "replace") if isinstance(b, bytes) else b
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", t, flags=re.S)
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t))).strip()


def fold(s):
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


# --- 1a. USCG recall list (all pages) ------------------------------------------------------------------------
first = S.get("uscg_list_0.html", BASE + "recalls.php").decode("utf-8", "replace")
total = int(re.search(r"Records Found:\s*0*(\d+)", vis(first)).group(1))
last = max(int(n) for n in re.findall(r"pageNum_allRecalls=(\d+)", first))
ROW = re.compile(r'<tr class="defaultFont">\s*<td><a[^>]*href="recalls-details\.php\?id=([^"]+)">[^<]*</a></td>\s*<td>(.*?)</td>\s*<td>(.*?)</td>\s*<td>(.*?)</td>\s*<td>(.*?)</td>\s*<td>(.*?)</td>', re.S)
web = []
for p in range(0, last + 1):
    body = first if p == 0 else S.get(f"uscg_list_{p}.html", BASE + f"recalls.php?pageNum_allRecalls={p}&totalRows_allRecalls={total}").decode("utf-8", "replace")
    for rid, mic, co, model, prob, opened in ROW.findall(body):
        web.append({"number": html.unescape(rid).strip(), "mic": vis(mic), "company": vis(co), "model": vis(model), "problem1": vis(prob), "opened": vis(opened)})
wd = sorted(w["opened"] for w in web if re.match(r"\d{4}-\d{2}-\d{2}", w["opened"]))
NUMPAT = collections.Counter(re.sub(r"\d", "9", w["number"]) for w in web)
out["uscg_web_list"] = {
    "records_found_header": total, "listing_pages": last + 1, "rows_read": len(web), "distinct_numbers": len({w["number"] for w in web}),
    "oldest_opened": wd[0] if wd else None, "newest_opened": wd[-1] if wd else None, "rows_without_date": len(web) - len(wd),
    "by_year_recent": {y: c for y, c in sorted(collections.Counter(d[:4] for d in wd).items()) if y >= "2015"},
    "since_2026_01_01": sum(1 for d in wd if d >= "2026-01-01"),
    "number_patterns_top": dict(NUMPAT.most_common(6)), "mf_numbers": sum("MF" in w["number"] for w in web), "cg_numbers": sum("CG" in w["number"] for w in web),
    "rows_with_problem1_text": sum(1 for w in web if w["problem1"]), "rows_with_mic": sum(1 for w in web if w["mic"]),
    "distinct_companies": len({w["company"] for w in web}),
    "examples": web[:3],
}
# Seeded sample of detail pages: which fields are filled.
rnd = random.Random(20261213)
DET = ["MIC:", "Company:", "Model Name:", "Model Year:", "Problem 1:", "Problem 2:", "HIN", "Case Open Date:", "Disposition:", "Case Close Date:", "Units", "Campaign Open Date", "Boat Type", "Campaign Close Date", "Severity:", "Last Date:"]
filled = collections.Counter()
read = 0
for w in rnd.sample(web, min(25, len(web))):
    t = vis(S.get("uscg_det_" + re.sub(r"[^A-Za-z0-9]", "_", w["number"]) + ".html", BASE + "recalls-details.php?id=" + w["number"]))
    read += 1
    for i, lab in enumerate(DET):
        nxt = DET[i + 1] if i + 1 < len(DET) else None
        seg = t.split(lab, 1)[1] if lab in t else ""
        if nxt and nxt in seg:
            seg = seg.split(nxt, 1)[0]
        if lab == "Model Name:":
            seg = seg.split("Model Year:", 1)[0]
        filled[lab.rstrip(":")] += bool(seg.strip())
out["uscg_detail_sample"] = {"seed": 20261213, "read": read, "fields_filled": dict(filled), "note": "detail pages also print a 'Company Official' field (staff initials); not kept"}

# --- 1b. "Cases and Campaigns.xlsx" (linked from the recall list page) ------------------------------------------
xurl = "https://uscgboating.org/downloads/Cases%20and%20Campaigns.xlsx"
out["uscg_list_page_links_workbook"] = "../downloads/Cases and Campaigns.xlsx" in first
xb = S.get("uscg_cases_campaigns.xlsx", xurl)
import io, zipfile
core = zipfile.ZipFile(io.BytesIO(xb)).read("docProps/core.xml").decode("utf-8", "replace")
rows = S.xlsx_rows(xb)
hdr = rows[0]
wb = [dict(zip(hdr, r + [""] * (len(hdr) - len(r)))) for r in rows[1:]]


def xd(s):
    try:
        return (dt.date(1899, 12, 30) + dt.timedelta(days=int(float(s)))).isoformat()
    except (ValueError, OverflowError):
        return None


for r in wb:
    r["_type"] = r["Record Type"].strip().upper()
    r["_open"] = xd(r["Case Open Date"]) or xd(r["Campaign Open Date"])
    r["_camp"] = xd(r["Campaign Open Date"])
    r["_comments"] = r["Comments"].replace("_x000d_", "")
camp = [r for r in wb if r["_type"] == "CAMPAIGN"]
od = sorted(r["_open"] for r in wb if r["_open"])
cd = sorted(r["_camp"] for r in camp if r["_camp"])
CITE = re.compile(r"\b(?:CPSC|Consumer Product Safety|Health Canada|Transport Canada|NHTSA)\b", re.I)
out["uscg_workbook"] = {
    "url": xurl, "created": re.search(r"<dcterms:created[^>]*>([^<]+)", core).group(1), "modified": re.search(r"<dcterms:modified[^>]*>([^<]+)", core).group(1),
    "columns": hdr, "rows": len(wb), "distinct_numbers": len({r["Number"] for r in wb}),
    "record_types": dict(collections.Counter(r["_type"] for r in wb).most_common()),
    "oldest_open": od[0], "newest_open": od[-1], "rows_opened_2019_or_later": sum(1 for d in od if d >= "2019-01-01"),
    "campaigns": len(camp), "campaign_oldest": cd[0] if cd else None, "campaign_newest": cd[-1] if cd else None,
    "campaigns_with_units": sum(1 for r in camp if re.match(r"[1-9]\d*$", r["Units"].strip())),
    "campaign_units_total": sum(int(r["Units"]) for r in camp if re.match(r"\d+$", r["Units"].strip())),
    "rows_with_problem1": sum(1 for r in wb if r["Problem 1"].strip()),
    "problem1_top": dict(collections.Counter(r["Problem 1"].strip().upper() for r in wb if r["Problem 1"].strip()).most_common(12)),
    "rows_with_comments": sum(1 for r in wb if r["_comments"].strip()), "comment_chars_total": sum(len(r["_comments"]) for r in wb),
    "campaign_comment_chars_median": sorted(len(r["_comments"]) for r in camp)[len(camp) // 2] if camp else 0,
    "campaign_comments_with_hin_range": sum(1 for r in camp if re.search(r"\bHIN", r["_comments"], re.I)),
    "campaign_comments_with_remedy_word": sum(1 for r in camp if re.search(r"\b(?:repair|replace|retrofit|inspect|refund|software|update)", r["_comments"], re.I)),
    "comments_citing_cpsc_hc_tc_nhtsa": sum(1 for r in wb if CITE.search(r["_comments"])),
    "personal_data_columns": {"Source_starting_CONSUMER_COMPLAINT": sum(1 for r in wb if r["Source"].upper().startswith("CONSUMER COMPLAINT")),
                              "Source_naming_after_dash": sum(1 for r in wb if re.match(r"CONSUMER COMPLAINT\s*-\s*\S", r["Source"], re.I)),
                              "Officer_filled": sum(1 for r in wb if r["Officer"].strip()), "HIN_filled_in_CASE_rows": sum(1 for r in wb if r["_type"] == "CASE" and r["HIN"].strip())},
}
wnums = {r["Number"].strip().upper() for r in wb}
out["uscg_web_vs_workbook"] = {"web_numbers_in_workbook": sum(1 for w in web if w["number"].upper() in wnums),
                               "web_rows_opened_before_2019_10_18": sum(1 for w in web if w["opened"] and w["opened"] < "2019-10-18")}

# --- 1c. Terms -----------------------------------------------------------------------------------------------
USCG_Q = ["The U.S. Coast Guard's Boating Safety Division (CG-BSX-2) is dedicated to reducing loss of life, injuries, and property damage that occur on U.S. waterways by improving the knowledge, skills, and abilities of recreational boaters.",
          "Download Entire Recall Database Excel"]
out["terms"] = {
    "recall_page": {"url": BASE + "recalls.php", "quotes": {q: (q in vis(first)) for q in USCG_Q}},
    "uscg_mil_disclaim_status": S.status("https://www.uscg.mil/Disclaim/"),
    "overview_uscg_mil_disclaim": T.check("uscg_disclaim.html", "https://www.overview.uscg.mil/Disclaim/", [], ["copyright"]),
    "uscgboating_robots_status": S.status("https://uscgboating.org/robots.txt"),
    "uscgboating_faq": T.check("uscg_faq.html", "https://uscgboating.org/content/frequently-asked-questions.php", [], ["copyright", "public domain", "reproduc"]),
}

# --- 2. Linkage ------------------------------------------------------------------------------------------------
cp = json.loads(S.get("cpsc_all.json", "https://www.saferproducts.gov/RestWebServices/Recall?format=json", timeout=900))
hc = json.loads(S.get("hc_index.json", "https://recalls-rappels.canada.ca/sites/default/files/opendata-donneesouvertes/HCRSAMOpenData.json", timeout=600))
hcc = [h for h in hc if h.get("Organization") == "Consumer product safety"]


def names(lst, key="Name"):
    return " ".join(str(x.get(key, "")) for x in (lst or []) if isinstance(x, dict))


for c in cp:
    c["_text"] = fold(" ".join([c.get("Title") or "", c.get("Description") or "", names(c.get("Products")), names(c.get("Products"), "Model")]))
    c["_firmtext"] = fold(" ".join([c.get("Title") or "", names(c.get("Manufacturers")), names(c.get("Importers")), names(c.get("Distributors")), names(c.get("Retailers"))]))
    c["_date"] = (c.get("RecallDate") or "")[:10]
for h in hcc:
    h["_text"] = fold(" ".join([h.get("Title") or "", h.get("Product") or "", (h.get("URL") or "").rsplit("/", 1)[-1].replace("-", " ")]))
    h["_firmtext"] = h["_text"]
    h["_date"] = (h.get("Last updated") or "")[:10]

out["cites_coast_guard"] = {
    "cpsc": [c["RecallNumber"] + " " + c["_date"] + " " + (c.get("Title") or "") for c in cp if "coast guard" in c["_text"]],
    "hc_consumer": [h["NID"] + " " + (h.get("Title") or "").strip() for h in hcc if "coast guard" in fold(json.dumps(h))],
}

# USCG campaign units: every web-list row (current list), with the workbook's problem and comments attached where the
# number is in the 2019 workbook, plus workbook campaigns absent from the web list. The web list prints 1970-01-01 for
# rows with no date; the workbook date is used for those when it has one, otherwise the row has no date.
wbn = {r["Number"].strip().upper(): r for r in wb}
pool = []
for w in web:
    r = wbn.get(w["number"].upper())
    d = w["opened"] if w["opened"] and w["opened"] != "1970-01-01" else ((r["_camp"] or r["_open"]) if r else None)
    pool.append({"src": "web", "number": w["number"], "company": w["company"], "model": w["model"], "date": d,
                 "problem": (r["Problem 1"] if r else ""), "text": (r["_comments"][:600] if r else "")})
webn = {w["number"].upper() for w in web}
pool += [{"src": "workbook", "number": r["Number"], "company": r["Company"], "model": r["Model Name"], "date": r["_camp"] or r["_open"],
          "problem": r["Problem 1"], "text": r["_comments"][:600]} for r in camp if r["Number"].strip().upper() not in webn]
FIRM_STOP = set("inc inc. llc ltd corp corporation co company boats boat marine industries industry products product group international the of and usa us america "
                "mfg manufacturing yachts yacht recreational rec division div enterprises sales north motor motors mtr prod produ craft".split())
WORD_STOP = set("boat boats model models series with from engine engines motor motors outboard outboards sport marine various certain all etc see docs below listed "
                "multiple multi different comments and the for hp horsepower stroke classic".split())


def firm_tokens(s):
    return {t for t in re.findall(r"[a-z][a-z0-9&'-]{2,}", fold(s)) if t not in FIRM_STOP}


def model_tokens(s):
    """Tokens with a digit: BF250, G2, 150-300, DF300 (hyphenated parts too)."""
    toks = set()
    for t in re.findall(r"[a-z0-9][a-z0-9-]*", fold(s)):
        for x in {t, *t.split("-")}:
            if re.search(r"\d", x) and (len(x) >= 3 or re.search(r"[a-z]", x)) and len(x) >= 2:
                toks.add(x)
    return toks


def word_tokens(s, firm):
    return {t for t in re.findall(r"[a-z][a-z'-]{3,}", fold(s)) if t not in WORD_STOP and t not in FIRM_STOP and t not in firm}


def tokset(t):
    toks = set(re.findall(r"[a-z0-9][a-z0-9&'-]*", t))
    return toks | {x for t in list(toks) for x in t.split("-") if x}


def near(a, b):
    """Firm token equality, or one edit apart for tokens of 7+ letters (TORQUEEDO / Torqeedo)."""
    if a == b:
        return True
    if min(len(a), len(b)) < 7 or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    s_, l_ = sorted((a, b), key=len)
    return any(l_[:i] + l_[i + 1:] == s_ for i in range(len(l_)))


for c in cp:
    c["_tok"], c["_ftok"] = tokset(c["_text"]), tokset(c["_firmtext"])
for h in hcc:
    h["_tok"] = h["_ftok"] = tokset(h["_text"])


def link(u, n, window):
    """One candidate pair or None: a USCG firm token in the notice's firm/title text, plus a shared model token with a
    digit or a shared model word (not a firm word); |date difference| within the window."""
    ft = firm_tokens(u["company"])
    if not ft or not u["date"] or not n["_date"]:
        return None
    hit_f = sorted(f for f in ft if any(t in n["_ftok"] for t in near_vocab(f)))
    if not hit_f:
        return None
    hit_m, hit_w = sorted(model_tokens(u["model"]) & n["_tok"]), sorted(word_tokens(u["model"], ft) & n["_tok"])
    if not (hit_m or hit_w):
        return None
    d = abs((dt.date.fromisoformat(u["date"]) - dt.date.fromisoformat(n["_date"])).days)
    if d > window:
        return None
    return {"uscg": u["number"], "uscg_src": u["src"], "uscg_company": u["company"], "uscg_model": u["model"], "uscg_date": u["date"],
            "uscg_problem": u["problem"], "uscg_text": u["text"][:300], "firm_hit": hit_f, "model_hit": hit_m, "word_hit": hit_w, "days": d}


# Inverted index over notice firm tokens; a USCG firm token reaches every notice holding a token near() it.
inv = collections.defaultdict(set)
notices = [("hc", n) for n in hcc] + [("cpsc", n) for n in cp]
for i, (_, n) in enumerate(notices):
    for t in n["_ftok"]:
        inv[t].add(i)
vocab_by_len = collections.defaultdict(list)
for t in inv:
    vocab_by_len[len(t)].append(t)
_nearcache = {}


def near_vocab(f):
    if f not in _nearcache:
        cand = [f] if f in inv else []
        if len(f) >= 7:
            cand += [t for L in (len(f) - 1, len(f), len(f) + 1) for t in vocab_by_len.get(L, []) if t != f and near(f, t)]
        _nearcache[f] = cand
    return _nearcache[f]


pairs_hc, pairs_cp = [], []
for u in pool:
    idx = set()
    for f in firm_tokens(u["company"]):
        for t in near_vocab(f):
            idx |= inv[t]
    for i in sorted(idx):
        kind, n = notices[i]
        p = link(u, n, 400)
        if not p:
            continue
        if kind == "hc":
            p.update({"other": "hc-" + n["NID"], "other_title": (n.get("Title") or "").strip(), "other_date": n["_date"], "other_url": n.get("URL")})
            pairs_hc.append(p)
        else:
            p.update({"other": "cpsc-" + n["RecallNumber"], "other_title": n.get("Title") or "", "other_date": n["_date"], "other_url": n.get("URL")})
            pairs_cp.append(p)
out["linkage"] = {
    "uscg_units_in_pool": len(pool), "pool_without_date": sum(1 for u in pool if not u["date"]), "web_rows_printing_1970_01_01": sum(1 for w in web if w["opened"] == "1970-01-01"), "pool_from_web_list": sum(1 for u in pool if u["src"] == "web"), "pool_from_workbook_only": sum(1 for u in pool if u["src"] == "workbook"),
    "rule": "USCG company token (stop words removed; one edit allowed for 7+ letters) in the notice title or firm names + a shared USCG model token with a digit or a shared model word that is not a firm word; |date difference| <= 400 days (CPSC RecallDate; HC Last updated, a proxy for the issue date)",
    "hc_pairs": len(pairs_hc), "hc_uscg_units_matched": len({p["uscg"] for p in pairs_hc}), "hc_notices_matched": len({p["other"] for p in pairs_hc}),
    "cpsc_pairs": len(pairs_cp), "cpsc_uscg_units_matched": len({p["uscg"] for p in pairs_cp}), "cpsc_notices_matched": len({p["other"] for p in pairs_cp}),
    "hc_pair_list": pairs_hc, "cpsc_pair_list": pairs_cp,
}

# --- 3. Capture completeness of the existing members ------------------------------------------------------------
stats = json.loads(S.get("live_stats.json", "https://api.data.aroqon.com/v1/product-recalls/stats"))
live = {a["agency"]: a for a in stats["agencies"]}
cds = sorted(c["_date"] for c in cp if c["_date"])
hc_other = [h for h in hc if h.get("Organization") in ("HC", "Communications and Public Affairs Branch")
            and re.search(r"Household|Consumer products|Electronics|Chemicals|Outdoor|Sports|Children|Toys|Clothing|Furniture|Appliances", h.get("Category") or "", re.I)]
out["completeness"] = {
    "live_stats": {k: {"notices": v["notices"], "latest": v["latest"], "no_longer_listed": v["no_longer_listed"]} for k, v in live.items()},
    "live_last_successful_sync": stats.get("last_successful_sync"), "live_cpsc_sync_window": stats["source_sync"]["CPSC"]["latest_attempt"],
    "cpsc_api_full": {"recalls": len(cp), "distinct_recall_ids": len({c["RecallID"] for c in cp}), "oldest": cds[0], "newest": cds[-1],
                      "by_decade": dict(sorted(collections.Counter(d[:3] + "0s" for d in cds).items()))},
    "hc_index": {"rows": len(hc), "consumer_product_safety_rows": len(hcc), "distinct_nid": len({h["NID"] for h in hcc}),
                 "organizations": dict(collections.Counter(h.get("Organization") for h in hc).most_common()),
                 "consumer_like_categories_outside_cps_org": len(hc_other),
                 "consumer_like_outside_examples": [h["NID"] + " [" + (h.get("Organization") or "") + " / " + (h.get("Category") or "") + "] " + (h.get("Title") or "").strip()[:90] for h in hc_other[:12]],
                 "consumer_like_outside_by_category": dict(collections.Counter(h.get("Category") for h in hc_other).most_common())},
}
oldest = sorted(cp, key=lambda c: c["_date"])[:5]
sample = random.Random(20261213).sample(cp, 10)
hsample = random.Random(20261213).sample(hcc, 10)
pages = {}
for c in oldest + sample:
    pages["cpsc-" + c["RecallNumber"] + " (" + c["_date"] + ")"] = S.status("https://data.aroqon.com/product-recalls/cpsc-" + c["RecallNumber"])
for h in hsample:
    pages["hc-" + h["NID"]] = S.status("https://data.aroqon.com/product-recalls/hc-" + h["NID"])
for h in hc_other[:5]:
    pages["hc-" + h["NID"] + " (outside the Consumer product safety organization)"] = S.status("https://data.aroqon.com/product-recalls/hc-" + h["NID"])
out["completeness"]["public_page_status"] = pages
# Recall 15190 was noted on 2026-10-04 as present in the SaferProducts export but absent from the API list.
out["completeness"]["cpsc_15190"] = {"in_api_full": any(c["RecallNumber"] == "15190" for c in cp),
                                     "public_page_status": S.status("https://data.aroqon.com/product-recalls/cpsc-15190")}
live_ids_api = {c["RecallNumber"] for c in cp}
out["completeness"]["cpsc_api_full"]["distinct_recall_numbers"] = len(live_ids_api)
S.write(__file__, out)
