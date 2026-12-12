"""Round 41 (2026-12-12) screening of the `trademark-registrations` data type. Stdlib only.

Run from this directory with SCOUT_CACHE pointing at a scratch directory (never inside the repo):
    SCOUT_CACHE=/path/to/cache-tmark python3 tmark_measure.py
Writes tmark_measure.json (counts, hit rates, joins, seeded hand-check sample; no raw bodies).

Members screened:
  * CIPO trademarks researcher datasets (TM_application_main, TM_priority_claim, TM_claim; OGL-Canada), opic-cipo.ca
  * IP Australia IPGOD 2022 trade mark tables (CC BY 2.5 AU), data.gov.au
  * UK IPO trade mark open data release, International Registrations file (2018 snapshot, gov.uk)
  * USPTO Trademark Official Gazette PDF (weekly; sampled by HTTP byte ranges), uspto.gov
  * Gated / parked: USPTO ODP bulk files and TSDR API, WIPO Madrid Monitor, EUIPO, UK IPO case search
"""
import collections, csv, datetime, hashlib, io, json, os, random, re, ssl, sys, time, urllib.error, urllib.request, zipfile, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib
from scoutlib import UA, get, status, try_get, write
import termslib

csv.field_size_limit(1 << 30)
random.seed(20261212)
CACHE = os.environ.get("SCOUT_CACHE")
out = {"run_date": time.strftime("%Y-%m-%d"), "data_type": "trademark-registrations"}

# opic-cipo.ca serves only its leaf certificate; the public intermediates were committed in round 2026-11-16
# (dpat_measure.py). We add them to the default trust store; verification stays on.
_dpat = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "2026-11-16", "dpat_measure.py")).read()
CTX = ssl.create_default_context()
CTX.load_verify_locations(cadata=re.search(r'INTERMEDIATES = """(.*?)"""', _dpat, re.S).group(1))


def _record(name, url, body, extra=None):
    scoutlib.FETCHED[name] = {"url": url, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(), **(extra or {})}


def cached(name):
    p = os.path.join(CACHE, name) if CACHE else None
    if p and os.path.exists(p):
        scoutlib.REUSED.append(name)
        return open(p, "rb").read()
    return None


def store(name, body):
    if CACHE:
        open(os.path.join(CACHE, name), "wb").write(body)


def cget(name, url, timeout=900):
    """GET from opic-cipo.ca with the intermediate-augmented context."""
    body = cached(name)
    if body is None:
        scoutlib.REQUESTS += 1
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
            body = r.read()
        time.sleep(0.5)
        store(name, body)
    _record(name, url, body)
    return body


def rget(name, url, start, length, timeout=300):
    """HTTP Range GET of `length` bytes from `start` (sampling a large PDF without mirroring it)."""
    body = cached(name)
    if body is None:
        scoutlib.REQUESTS += 1
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Range": f"bytes={start}-{start + length - 1}"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
        time.sleep(0.5)
        store(name, body)
    _record(name, url, body, {"range": [start, start + length - 1]})
    return body


def head(url, ctx=None):
    scoutlib.REQUESTS += 1
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=60, context=ctx) as r:
            return {"status": r.status, "content_type": r.headers.get("Content-Type"), "content_length": r.headers.get("Content-Length"), "last_modified": r.headers.get("Last-Modified")}
    except urllib.error.HTTPError as e:
        return {"status": e.code}
    except Exception as e:
        return {"error": type(e).__name__}


def digits(s):
    d = re.sub(r"\D", "", s or "")
    return d.lstrip("0") or ("0" if d else "")


def norm_mark(s):
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def pct(a, b):
    return f"{a}/{b}"


# --- 1. Terms ------------------------------------------------------------------------------------------------------
Q_OGL1 = "You are free to: Copy, modify, publish, translate, adapt, distribute or otherwise use the Information in any medium, mode or format for any lawful purpose."
Q_OGL2 = "This licence does not grant you any right to use: Personal Information; third party rights the Information Provider is not authorized to license;"
Q_CIPO = "We provide new and updated records on a quarterly basis."
Q_AU = "License Creative Commons Attribution 2.5 Australia"
Q_UK = "All content is available under the Open Government Licence v3.0"
Q_USPTO = "Pursuant to federal law, most government-produced materials appearing on this website are not subject to copyright restrictions within the United States and are therefore in the public domain."
Q_USPTO2 = "Public domain information may be freely distributed and copied, but it is requested that in any subsequent use the United States Patent and Trademark Office (USPTO) be given appropriate acknowledgement"
Q_WIPO1 = "The complete Madrid backfile is available for a fee, but we cannot at this time provide free access to the full collection."
Q_WIPO2 = "our terms of use specifically disallow direct automatic querying"
out["terms"] = {
    "ogl_canada": termslib.check("terms_ogl_canada.html", "https://open.canada.ca/en/open-government-licence-canada", [Q_OGL1, Q_OGL2]),
    "cipo_dataset_page": termslib.check("terms_cipo_page.html", "https://ised-isde.canada.ca/site/canadian-intellectual-property-office/en/canadian-intellectual-property-statistics/trademarks-researcher-datasets-applications-and-registrations-csv-and-txt", [Q_CIPO], ["licen", "Open Government"]),
    "ipgod2022_page": termslib.check("terms_ipgod2022.html", "https://data.gov.au/data/dataset/ipgod2022", [Q_AU]),
    "ukipo_release_page": termslib.check("terms_ukipo.html", "https://www.gov.uk/government/publications/ipo-trade-mark-data-release", [Q_UK]),
    "uspto_terms": termslib.check("terms_uspto.html", "https://www.uspto.gov/terms-use-uspto-websites", [Q_USPTO, Q_USPTO2]),
    "wipo_madrid_monitor": termslib.check("terms_madrid_monitor.html", "https://www3.wipo.int/madrid/monitor/en/", [Q_WIPO1, Q_WIPO2]),
}

# --- 2. Gated or blocked endpoints ----------------------------------------------------------------------------------
gate = {}
waf, err = try_get("uspto_odp_casefile.html", "https://data.uspto.gov/ui/datasets/products/files/TRCFECO2/2023/case_file.csv.zip")
gate["uspto_case_files_dataset_csv_zip"] = {"bytes": len(waf or b""), "is_html_app_shell": bool(waf and waf.lstrip().lower().startswith(b"<!doctype html")), "aws_waf_challenge_script": bool(waf and b"awswaf" in waf), "error": err}
gate["uspto_tsdr_api_status"] = status("https://tsdrapi.uspto.gov/ts/cd/casestatus/sn97000000/info.xml")
gate["uspto_odp_api_status"] = status("https://api.uspto.gov/api/v1/datasets/products/search?q=trademark")
gate["tsdr_statusview_status"] = status("https://tsdr.uspto.gov/statusview/sn97000000")
gate["euipo_home_status"] = status("https://www.euipo.europa.eu/")
gate["ukipo_tm_case_search_status"] = status("https://trademarks.ipo.gov.uk/ipo-tmcase")
out["gated_endpoints"] = gate

# --- 3. USPTO Trademark Official Gazette (free text PDF, sampled by byte ranges) -----------------------------------
tmog_page = get("tmog_index.html", "https://www.uspto.gov/learning-and-resources/official-gazette/trademark-official-gazette-tmog").decode("utf-8", "replace")
issues = sorted(set(re.findall(r"/web/trademarks/tmog/(\d{8})_OG\.pdf", tmog_page)), reverse=True)
latest = issues[0]
OG = f"https://www.uspto.gov/web/trademarks/tmog/{latest}_OG.pdf"
og_head = head(OG)
og_size = int(og_head.get("content_length") or 0)
CHUNK, STEP, TEXT_END = 2_500_000, 5_000_000, 100_000_000  # the text pages come first; mark images follow


def og_tokens(stream):
    toks = []
    for m in re.finditer(rb"\(((?:\\.|[^\\)])*)\) Tj", stream):
        s = re.sub(rb"\\([()\\])", rb"\1", m.group(1))
        if len(s) > 1 and s[0] == 0:  # Identity-H glyph ids of the embedded TrueType subset: glyph id + 29 = code point
            s = "".join(chr(((s[i] << 8) | s[i + 1]) + 29) for i in range(0, len(s) - 1, 2))
        else:
            s = s.decode("latin-1")
        s = s.strip()
        if s:
            toks.append(s)
    return toks


def after(t, label, n=1):
    return [t[i + n] for i, x in enumerate(t) if x == label and i + n < len(t)]


DATE_TOKEN = re.compile(r"^[A-Z]{3}\. \d{2}, \d{4}$")


def parse_record(t):
    """One gazette entry: the tokens from one "Mark Literal(s)" label to the next (entries can share or span pages)."""
    if "Serial Number" not in t:
        return None
    ser = after(t, "Serial Number")[0]
    if not re.fullmatch(r"\d{8}", ser):
        return None
    di = next((i for i, x in enumerate(t) if DATE_TOKEN.match(x)), None)  # the issue date follows the reason line(s)
    head_toks = t[1:di] if di else t[1:3]
    # the reason line starts with "Published for Opposition" or "Trademark ..."; anything before it is the mark literal
    ri = next((i for i, x in enumerate(head_toks) if re.match(r"(Published for Opposition|Trademark |Registration|Notice|Cancell|Correction|Renew|Amend|Section )", x)), len(head_toks))
    rec = {"serial": ser, "mark": " ".join(head_toks[:ri]), "reason": " ".join(head_toks[ri:]), "filing_date": (after(t, "Application Filing Date") or [""])[0],
           "registration": (after(t, "Registration Number") or [""])[0],
           "classes": sorted({m.group(1) for x in t for m in [re.match(r"^(\d{1,2}|A|B|200) - Primary Classes", x)] if m}),
           "owner": (after(t, "Owner Name") or [""])[0], "legal_entity": (after(t, "Legal Entity") or [""])[0],
           "irn": [x for x in after(t, "International Registration Number") if re.fullmatch(r"\d{6,8}", x)],
           "foreign": []}
    cur = {}
    for i, x in enumerate(t[:-1]):  # foreign blocks: the country label closes each block
        if x in ("Foreign Application Number", "Foreign Registration Number", "Foreign Application Filing Date", "Foreign Application/ Registration County"):
            cur[x] = t[i + 1]
            if x == "Foreign Application/ Registration County":
                rec["foreign"].append(cur)
                cur = {}
    gs, on = [], False  # goods and services free text: lines after "For" up to "International Classes"
    for x in t:
        if x == "For":
            on = True
            continue
        if x == "International Classes":
            on = False
        elif on:
            gs.append(x)
    rec["goods_services_chars"] = len(" ".join(gs))
    return rec


tm_records, chunks_with_text, streams_total = {}, 0, 0
for off in range(0, min(TEXT_END, og_size or TEXT_END), STEP):
    body = rget(f"tmog_{latest}_{off}.bin", OG, off, CHUNK)
    toks = []
    n_text = 0
    for s in re.findall(rb"stream\r?\n(.*?)endstream", body, re.S):
        try:
            d = zlib.decompress(s)
        except Exception:
            continue
        if b" Tj" not in d:
            continue
        n_text += 1
        toks.extend(og_tokens(d))
    cuts = [i for i, x in enumerate(toks) if x == "Mark Literal(s)"]
    for a, b in zip(cuts, cuts[1:]):  # the first partial entry and the last (possibly cut) entry of a chunk are dropped
        rec = parse_record(toks[a:b])
        if rec:
            tm_records[rec["serial"]] = rec
    chunks_with_text += 1 if n_text else 0
    streams_total += n_text

recs = list(tm_records.values())
reasons = collections.Counter(("registration" if "Registration Issued" in r["reason"] else "published_for_opposition" if "Published for Opposition" in r["reason"] else "other") for r in recs)
entities = collections.Counter(r["legal_entity"].upper() for r in recs)
for_canada = [(r, f) for r in recs for f in r["foreign"] if f.get("Foreign Application/ Registration County", "").upper() == "CANADA"]
for_aus = [(r, f) for r in recs for f in r["foreign"] if f.get("Foreign Application/ Registration County", "").upper() == "AUSTRALIA"]
tm_irns = {digits(i): r for r in recs for i in r["irn"]}
out["uspto_tmog"] = {
    "issue": latest, "issues_listed": len(issues), "newest_issue_listed": issues[0], "oldest_issue_listed": issues[-1],
    "pdf_head": og_head, "sampled": {"chunk_bytes": CHUNK, "step_bytes": STEP, "text_region_end_bytes": TEXT_END, "chunks_with_text": chunks_with_text, "text_page_streams": streams_total},
    "records_parsed": len(recs), "reasons": dict(reasons),
    "hits": {k: pct(sum(1 for r in recs if r[k]), len(recs)) for k in ("mark", "filing_date", "classes", "owner", "legal_entity")},
    "registration_numbers_on_registrations": pct(sum(1 for r in recs if r["registration"] and "Registration Issued" in r["reason"]), reasons["registration"]),
    "reason_top": collections.Counter(r["reason"][:60] for r in recs).most_common(8),
    "goods_services_text": {"records_with_text": pct(sum(1 for r in recs if r["goods_services_chars"]), len(recs)), "median_chars": sorted(r["goods_services_chars"] for r in recs)[len(recs) // 2] if recs else 0},
    "serial_79_madrid_section66a": sum(1 for r in recs if r["serial"].startswith("79")),
    "records_with_international_registration_number": len([r for r in recs if r["irn"]]),
    "records_with_foreign_application_or_registration": sum(1 for r in recs if r["foreign"]),
    "foreign_country_top": collections.Counter(f.get("Foreign Application/ Registration County", "").upper() for r in recs for f in r["foreign"]).most_common(12),
    "legal_entity_top": entities.most_common(10),
    "owner_individual_share": pct(entities.get("INDIVIDUAL", 0), len(recs)),
}

# --- 4. CIPO trademarks researcher datasets ------------------------------------------------------------------------
CIPO_BASE = "https://opic-cipo.ca/cipo/client_downloads/TM_CSV_2025_01_28/"
cipo_page = get("terms_cipo_page.html", out["terms"]["cipo_dataset_page"]["url"]).decode("utf-8", "replace")
cipo_folders = sorted(set(re.findall(r"TM_CSV_(\d{4}_\d{2}_\d{2})", cipo_page)))
m = re.search(r"data extracted on ([A-Z][a-z]+ \d{1,2}, \d{4})", re.sub(r"\s+", " ", cipo_page))
out["cipo"] = {"folders_listed_on_page": cipo_folders, "page_says_data_extracted_on": m.group(1) if m else None,
               "old_open_canada_2024_08_20_main_zip": head("https://opic-cipo.ca/cipo/client_downloads/TM_CSV_2024_08_20/TM_application_main_2024-08-20.zip", CTX)}

# IPGOD links first, so the CIPO pass keeps only the application numbers other members cite.
AU = "https://data.gov.au/data/dataset/49017fd0-e7be-4fc0-88c8-046fc366d980/resource/"
au_links = get("au_tm_links.csv", AU + "423ab970-a593-472b-b9a3-4a9e204ad20c/download/trade-mark-application-links.csv", timeout=900)
link_types = collections.Counter()
au_irn = collections.defaultdict(set)   # IRN -> AU application numbers (madrid_import)
au_prio_ca = collections.defaultdict(set)  # CIPO application number cited as convention priority -> AU applications
au_prio_us = 0
for r in csv.DictReader(io.StringIO(au_links.decode("utf-8", "replace"))):
    lt = r["link_type"]
    link_types[lt] += 1
    if lt == "madrid_import":
        au_irn[digits(r["linked_application_number"])].add(r["application_number"])
    elif lt == "convention_priority" and r["linked_application_country"] == "ca":
        au_prio_ca[digits(r["linked_application_number"])].add(r["application_number"])
    elif lt == "convention_priority" and r["linked_application_country"] == "us":
        au_prio_us += 1
del au_links

# CIPO priority claims: cited priority applications (country, number, date) and goods/services lines
pz = zipfile.ZipFile(io.BytesIO(cget("ca_priority_claim.zip", CIPO_BASE + "TM_priority_claim_2025-01-28.zip")))
prio_country, ca_prio_au, prio_rows, gs_lines = collections.Counter(), {}, 0, 0
with pz.open(pz.namelist()[0]) as fh:
    rd = csv.reader(io.TextIOWrapper(fh, encoding="utf-8", errors="replace"), delimiter="|", quoting=csv.QUOTE_NONE)
    next(rd)
    for row in rd:
        if len(row) < 10:
            continue
        prio_rows += 1
        prio_country[row[2]] += 1
        if row[9].strip():
            gs_lines += 1
        if row[2] == "AU" and digits(row[3]):
            ca_prio_au.setdefault(digits(row[3]), (digits(row[0]), row[4]))
out["cipo"]["priority_claim"] = {"rows": prio_rows, "rows_with_goods_services_text": gs_lines, "country_top": prio_country.most_common(10), "distinct_au_priority_numbers": len(ca_prio_au)}

need_ca_apps = set(au_prio_ca) | {digits(f.get("Foreign Application Number", "")) for _, f in for_canada} | {v[0] for v in ca_prio_au.values()}
main_zip = cget("ca_application_main.zip", CIPO_BASE + "TM_application_main_2025-01-28.zip")
zf = zipfile.ZipFile(io.BytesIO(main_zip))
rows = statuses = None
ca_rows, ca_status, ca_years, ca_irn, ca_apps, ca_reg = 0, collections.Counter(), collections.Counter(), {}, {}, 0
ca_newest_filing, ca_with_verbal = "", 0
with zf.open(zf.namelist()[0]) as fh:
    rd = csv.reader(io.TextIOWrapper(fh, encoding="utf-8", errors="replace"), delimiter="|", quoting=csv.QUOTE_NONE)
    hdr = next(rd)
    for row in rd:
        ca_rows += 1
        app, filing, regno, wipo, irn, verbal = row[0], row[1], row[8], row[15], row[24], row[26]
        ca_status[wipo] += 1
        ca_years[filing[:4]] += 1
        if filing > ca_newest_filing and filing[:4].isdigit():
            ca_newest_filing = filing
        if regno.strip():
            ca_reg += 1
        if verbal.strip():
            ca_with_verbal += 1
        a = digits(app)
        if irn.strip():
            ca_irn[digits(irn)] = (a, verbal.strip(), filing, regno)
        if a in need_ca_apps:
            ca_apps[a] = (verbal.strip(), filing, regno, row[3])
del main_zip, zf
out["cipo"]["application_main"] = {"columns": len(hdr), "rows": ca_rows, "with_registration_number": ca_reg, "with_verbal_element": ca_with_verbal,
                                   "with_international_registration_number": len(ca_irn), "newest_filing_date": ca_newest_filing,
                                   "filing_years_since_2015": {y: ca_years[y] for y in sorted(ca_years) if y >= "2015"},
                                   "wipo_status_code_top": ca_status.most_common(8)}

# CIPO claims: free-text claim sentences ("Used in CANADA since ...") against the structured claim date
cz = zipfile.ZipFile(io.BytesIO(cget("ca_claim.zip", CIPO_BASE + "TM_claim_2025-01-28.zip")))
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"], 1)}
claim_n = claim_dated = claim_agree = 0
claim_kinds = collections.Counter()
with cz.open(cz.namelist()[0]) as fh:
    rd = csv.reader(io.TextIOWrapper(fh, encoding="utf-8", errors="replace"), delimiter="|", quoting=csv.QUOTE_NONE)
    next(rd)
    for row in rd:
        if len(row) < 6:
            continue
        claim_n += 1
        txt = row[1]
        k = re.match(r"(Used in [A-Z ]+ since|Date of first use in [A-Z ]+|Declaration of Use filed|Proposed Use in [A-Z ]+|Registered in|Used in)", txt)
        claim_kinds[k.group(1).split(" since")[0] if k else "other"] += 1
        dm = re.search(r"(January|February|March|April|May|June|July|August|September|October|November|December) (\d{1,2}), (\d{4})", txt)
        if dm and row[5]:
            claim_dated += 1
            if f"{dm.group(3)}-{MONTHS[dm.group(1).lower()]:02d}-{int(dm.group(2)):02d}" == row[5]:
                claim_agree += 1
        if claim_n >= 400_000:
            break
out["cipo"]["claim_text_first_400k_rows"] = {"rows": claim_n, "kind_top": claim_kinds.most_common(8), "rows_with_full_date_in_text": claim_dated, "text_date_equals_structured_claim_date": pct(claim_agree, claim_dated)}

# --- 5. IP Australia IPGOD 2022 -----------------------------------------------------------------------------------
pkg = json.loads(get("ipgod2022_package.json", "https://data.gov.au/data/api/3/action/package_show?id=ipgod2022"))["result"]
out["ipgod"] = {"license_id": pkg.get("license_id"), "license_title": pkg.get("license_title"), "metadata_modified": pkg.get("metadata_modified"),
                "tm_resources": {r["name"]: {"size": r.get("size"), "last_modified": r.get("last_modified")} for r in pkg["resources"] if "trade" in r["name"].lower()},
                "link_types": dict(link_types), "madrid_import_distinct_irn": len(au_irn), "convention_priority_ca_distinct": len(au_prio_ca), "convention_priority_us_rows": au_prio_us}
newest = [p["name"] for p in json.loads(get("ipgod_search.json", "https://data.gov.au/data/api/3/action/package_search?q=ipgod&rows=20"))["result"]["results"]]
out["ipgod"]["ipgod_packages_found"] = sorted(newest)

need_au = set()
for irn in set(ca_irn) & set(au_irn):
    need_au |= au_irn[irn]
need_au |= {a for s in au_prio_ca.values() for a in s}
need_au |= set(ca_prio_au)
need_au |= {a for i in tm_irns if i in au_irn for a in au_irn[i]}
au_app = get("au_tm_application.csv", AU + "71f3c2ba-c390-44bb-8713-1fe4c42dd238/download/trade-mark-application.csv", timeout=1800)
au_status, au_years, au_rows, au_info = collections.Counter(), collections.Counter(), 0, {}
au_newest = ""
for r in csv.DictReader(io.StringIO(au_app.decode("utf-8", "replace"))):
    au_rows += 1
    au_status[r["status"]] += 1
    f = r["earliest_filed_date"][:10]
    au_years[f[:4]] += 1
    au_newest = max(au_newest, f)
    if r["application_number"] in need_au:
        au_info[r["application_number"]] = {"filed": f, "priority": r["priority_date"][:10], "status": r["status"]}
del au_app
au_desc = get("au_tm_description.csv", AU + "474471f2-8325-491f-af82-feb3ed91acec/download/trade-mark-application-description.csv", timeout=1800)
desc_types = collections.Counter()
for r in csv.DictReader(io.StringIO(au_desc.decode("utf-8", "replace"))):
    desc_types[r["description_type"]] += 1
    a = r["application_number"]
    if a in au_info and r["description_type"] == "trade_mark_word_mark_phrase":
        au_info[a]["mark"] = r["description_value"]
del au_desc
party = rget("au_tm_party_first3mb.csv", AU + "9197f81e-8c43-4146-a6b4-e0d380f9dc1d/download/trade-mark-party-activity.csv", 0, 3_000_000).decode("utf-8", "replace")
party_rows = list(csv.DictReader(io.StringIO(party.rsplit("\n", 1)[0])))
owners = [r for r in party_rows if r["party_role_category"] in ("applicant", "owner")]
out["ipgod"].update({"application_rows": au_rows, "newest_earliest_filed_date": au_newest, "status": au_status.most_common(10),
                     "filed_years_since_2015": {y: au_years[y] for y in sorted(au_years) if y >= "2015"}, "description_types": desc_types.most_common(8),
                     "party_sample_first_3mb": {"rows": len(party_rows), "role_categories": collections.Counter(r["party_role_category"] for r in party_rows).most_common(6),
                                                "applicant_or_owner_rows": len(owners), "party_type": collections.Counter(r["party_type"] for r in owners).most_common(4)}})

# --- 6. UK IPO open data, International Registrations (2018) -------------------------------------------------------
uk = zipfile.ZipFile(io.BytesIO(get("uk_ir.zip", "https://assets.publishing.service.gov.uk/media/5a82a5f4e5274a2e8ab589f5/opendataIR.zip")))
uk_txt = uk.read(uk.namelist()[0]).decode("utf-16")
uk_rows = list(csv.reader(io.StringIO(uk_txt), delimiter="|", quoting=csv.QUOTE_NONE))
uk_h = [h.strip() for h in uk_rows[0]]
uk_irn, uk_status, uk_dates = {}, collections.Counter(), []
for row in uk_rows[1:]:
    if len(row) < 12:
        continue
    d = dict(zip(uk_h, row))
    i = digits(d["Trade Mark"].strip().replace("WO", ""))
    uk_irn[i] = {"mark": d["Mark Text"].strip(), "status": d["Status"].strip(), "designated": d["Date of Designation"].strip()}
    uk_status[d["Status"].strip()] += 1
    uk_dates.append(d["Date of Designation"].strip())
uk_dates = sorted(x for x in uk_dates if re.match(r"\d{4}-\d{2}-\d{2}", x))
out["ukipo_ir"] = {"columns": uk_h[:12] + ["Class1..Class45"], "rows": len(uk_irn), "status": uk_status.most_common(6), "designation_date_range": [uk_dates[0], uk_dates[-1]] if uk_dates else None,
                   "names_are_owner_names_including_individuals": True}

# --- 7. Joins ----------------------------------------------------------------------------------------------------
joins, hand = {}, {}


def mark_cmp(a, b):
    na, nb = norm_mark(a), norm_mark(b)
    return "equal" if na and na == nb else "contains" if na and nb and (na in nb or nb in na) else "empty" if not na or not nb else "differ"


# (a) Madrid international registration number: CIPO main IRN = IPGOD madrid_import linked number
both = sorted(set(ca_irn) & set(au_irn))
cmp_a = collections.Counter()
pairs_a = []
for irn in both:
    a = ca_irn[irn]
    for au in sorted(au_irn[irn]):
        inf = au_info.get(au, {})
        c = mark_cmp(a[1], inf.get("mark", ""))
        cmp_a[c] += 1
        pairs_a.append({"irn": irn, "cipo_application": a[0], "cipo_mark": a[1], "cipo_filing": a[2], "au_application": au, "au_mark": inf.get("mark", ""), "au_filed": inf.get("filed"), "au_status": inf.get("status"), "mark_compare": c})
joins["madrid_irn_cipo_to_ipgod"] = {"cipo_irns_found_in_ipgod": pct(len(both), len(ca_irn)), "ipgod_irns_found_in_cipo": pct(len(both), len(au_irn)),
                                     "pairs": len(pairs_a), "mark_compare_over_pairs": dict(cmp_a),
                                     "note": "CIPO extract is 2024-11 and IPGOD is 2022-06; only IRs designating both offices before mid-2022 can appear in both."}
verif_a = [p for p in pairs_a if p["au_mark"] and p["cipo_mark"]]
joins["madrid_irn_cipo_to_ipgod"]["pairs_with_both_marks"] = len(verif_a)
hand["madrid_irn_cipo_to_ipgod"] = random.sample(verif_a, 10)

# (b) Madrid IRN: UK IPO IR file (2018) = CIPO IRN
both_b = sorted(set(uk_irn) & set(ca_irn))
cmp_b = collections.Counter(mark_cmp(uk_irn[i]["mark"], ca_irn[i][1]) for i in both_b)
joins["madrid_irn_ukipo_to_cipo"] = {"uk_irns_found_in_cipo": pct(len(both_b), len(uk_irn)), "mark_compare": dict(cmp_b)}
hand["madrid_irn_ukipo_to_cipo"] = [{"irn": i, "uk_mark": uk_irn[i]["mark"], "uk_designated": uk_irn[i]["designated"], "cipo_application": ca_irn[i][0], "cipo_mark": ca_irn[i][1], "cipo_filing": ca_irn[i][2], "mark_compare": mark_cmp(uk_irn[i]["mark"], ca_irn[i][1])} for i in random.sample([i for i in both_b if uk_irn[i]["mark"] and ca_irn[i][1]], 8)]
both_b2 = set(uk_irn) & set(au_irn)
joins["madrid_irn_ukipo_to_ipgod"] = {"uk_irns_found_in_ipgod": pct(len(both_b2), len(uk_irn))}

# (c) cited priority application number: USPTO TMOG foreign application (Canada) = CIPO application number
res_c = []
for r, f in for_canada:
    a = digits(f.get("Foreign Application Number", ""))
    hit = ca_apps.get(a)
    tm_fd = f.get("Foreign Application Filing Date", "")
    try:
        tm_fd_iso = datetime.datetime.strptime(tm_fd.replace(".", ""), "%b %d, %Y").strftime("%Y-%m-%d")
    except ValueError:
        tm_fd_iso = ""
    res_c.append({"serial": r["serial"], "tmog_mark": r["mark"], "foreign_application": a, "foreign_registration": f.get("Foreign Registration Number", ""), "foreign_filing": tm_fd_iso,
                  "cipo_mark": hit[0] if hit else None, "cipo_filing": hit[1] if hit else None, "cipo_registration": hit[2] if hit else None,
                  "filing_date_equal": bool(hit and hit[1] == tm_fd_iso), "registration_equal": bool(hit and f.get("Foreign Registration Number") and digits(hit[2]) == digits(f.get("Foreign Registration Number"))),
                  "mark_compare": mark_cmp(r["mark"], hit[0]) if hit else None})
uniq_c = {(x["serial"], x["foreign_application"]): x for x in res_c}.values()
joins["priority_application_tmog_to_cipo"] = {"tmog_canada_foreign_applications_resolved_in_cipo": pct(sum(1 for x in uniq_c if x["cipo_filing"]), len(uniq_c)),
                                              "filing_date_equal": pct(sum(1 for x in uniq_c if x["filing_date_equal"]), sum(1 for x in uniq_c if x["cipo_filing"])),
                                              "registration_number_equal_where_cited": pct(sum(1 for x in uniq_c if x["registration_equal"]), sum(1 for x in uniq_c if x["cipo_filing"] and x["foreign_registration"])),
                                              "registration_number_equal_where_both_present": pct(sum(1 for x in uniq_c if x["registration_equal"]), sum(1 for x in uniq_c if x["cipo_registration"] and x["foreign_registration"])),
                                              "mark_compare": dict(collections.Counter(x["mark_compare"] for x in uniq_c if x["cipo_filing"]))}
joins["priority_application_tmog_to_cipo"]["mismatches"] = [x for x in uniq_c if x["cipo_filing"] and (not x["filing_date_equal"] or x["mark_compare"] == "differ")]
hand["priority_application_tmog_to_cipo"] = random.sample([x for x in uniq_c if x["cipo_filing"]], min(12, sum(1 for x in uniq_c if x["cipo_filing"])))

# (d) TMOG international registration numbers against the CIPO, IPGOD and UK IR sets
joins["madrid_irn_tmog_to_others"] = {"tmog_irns": len(tm_irns), "in_cipo": sum(1 for i in tm_irns if i in ca_irn), "in_ipgod": sum(1 for i in tm_irns if i in au_irn), "in_ukipo_2018": sum(1 for i in tm_irns if i in uk_irn),
                                      "tmog_irn_range": [min(tm_irns, key=int), max(tm_irns, key=int)] if tm_irns else None,
                                      "cipo_irn_max": max(ca_irn, key=int), "ipgod_irn_max": max((i for i in au_irn if i.isdigit()), key=int)}
joins["madrid_irn_tmog_to_others"]["cipo_mark_compare"] = dict(collections.Counter(mark_cmp(r["mark"], ca_irn[i][1]) for i, r in tm_irns.items() if i in ca_irn))
joins["madrid_irn_tmog_to_others"]["ipgod_mark_compare"] = dict(collections.Counter(mark_cmp(r["mark"], au_info.get(a, {}).get("mark", "")) for i, r in tm_irns.items() if i in au_irn for a in au_irn[i]))
hand["madrid_irn_tmog_to_cipo"] = [{"irn": i, "serial": r["serial"], "tmog_mark": r["mark"], "cipo_application": ca_irn[i][0], "cipo_mark": ca_irn[i][1], "mark_compare": mark_cmp(r["mark"], ca_irn[i][1])} for i, r in sorted(tm_irns.items()) if i in ca_irn]

# (e) cited priority application number: CIPO priority claim (country AU) = IPGOD application number, date checked
res_e = []
for aun, (caapp, pdate) in ca_prio_au.items():
    inf = au_info.get(aun)
    res_e.append({"au_application": aun, "cipo_application": caapp, "cipo_priority_date": pdate, "au_filed": inf and inf["filed"], "au_mark": inf and inf.get("mark"), "found": bool(inf), "date_equal": bool(inf and inf["filed"] == pdate)})
found_e = [x for x in res_e if x["found"]]
joins["priority_application_cipo_to_ipgod"] = {"cipo_au_priority_numbers_found_in_ipgod": pct(len(found_e), len(res_e)), "filing_date_equal": pct(sum(1 for x in found_e if x["date_equal"]), len(found_e))}
sample_e = random.sample(found_e, min(8, len(found_e)))
for x in sample_e:
    v = ca_apps.get(x["cipo_application"])
    x["cipo_mark"] = v[0] if v else None
hand["priority_application_cipo_to_ipgod"] = sample_e

# (f) IPGOD convention priority (ca) = CIPO application number
res_f = [(c, a) for c, s in au_prio_ca.items() for a in s]
f_found = [(c, a) for c, a in res_f if c in ca_apps]
f_date = sum(1 for c, a in f_found if au_info.get(a, {}).get("priority") == ca_apps[c][1])
joins["priority_application_ipgod_to_cipo"] = {"ipgod_ca_priority_rows_resolved_in_cipo": pct(len(f_found), len(res_f)), "au_priority_date_equals_cipo_filing": pct(f_date, len(f_found))}
hand["priority_application_ipgod_to_cipo"] = [{"cipo_application": c, "cipo_mark": ca_apps[c][0], "cipo_filing": ca_apps[c][1], "au_application": a, "au_mark": au_info.get(a, {}).get("mark"), "au_priority": au_info.get(a, {}).get("priority")} for c, a in random.sample(f_found, min(8, len(f_found)))]

out["joins"] = joins
out["handcheck_sample"] = hand
write(__file__, out)
