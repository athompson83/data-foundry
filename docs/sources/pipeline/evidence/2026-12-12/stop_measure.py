"""Round 41 (2026-12-12) scout: work-stoppages. Stdlib only (plus pdftotext for the FMCS press-release PDFs);
run from this directory with python3 -I -B and SCOUT_CACHE set to a scratch directory.

Members measured: BLS major work stoppages monthly listing and 2026 detail file (structured, with a free-text Note),
the Labor Action Tracker JSON behind striketracker.ilr.cornell.edu (structured, with Notes), FMCS F-7 collective
bargaining notices (structured), FMCS press-release PDFs about strikes (free text), and the Quebec Ministere du
Travail list of strikes and lock-outs (structured, CC BY 4.0). Screened, not added: ESDC Canada work stoppage tables
(aggregates only), ONS labour disputes (aggregates only), NLRB case search (no case number cited by any member).
Joins: BLS to LAT and BLS to F-7 by employer token, state and date window (candidates), FMCS press release to BLS/LAT
by employer token and year (candidate). Names of employer and union representatives (F-7 "Employer Rep",
"Union Rep") and of people quoted in press releases are never parsed into the output.
"""
import collections, csv, datetime as dt, html, io, json, os, random, re, subprocess, sys, tempfile, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as S
import termslib as T

out = {"run_date": "2026-12-12"}
random.seed(20261212)


def xl_date(v):
    try:
        return (dt.date(1899, 12, 30) + dt.timedelta(days=int(float(v)))).isoformat()
    except (TypeError, ValueError):
        v = (v or "").strip()
        return v if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) else None


def sheet_rows(body, sheet=1):
    """Rows of an .xlsx sheet; handles shared strings, inline strings and any attribute order on <c>."""
    zf = zipfile.ZipFile(io.BytesIO(body))
    shared = []
    if "xl/sharedStrings.xml" in zf.namelist():
        for si in re.findall(r"<si>(.*?)</si>", zf.read("xl/sharedStrings.xml").decode("utf-8"), flags=re.S):
            shared.append(html.unescape("".join(re.findall(r"<t[^>]*>(.*?)</t>", si, flags=re.S))))
    xml = zf.read(f"xl/worksheets/sheet{sheet}.xml").decode("utf-8")
    rows = []
    for row in re.findall(r"<row[^>]*>(.*?)</row>", xml, flags=re.S):
        cells = {}
        for m in re.finditer(r"<c ([^>]*?)(?:/>|>(.*?)</c>)", row, flags=re.S):
            attrs, inner = m.group(1), m.group(2) or ""
            ref = re.search(r'r="([A-Z]+)\d+"', attrs)
            if not ref:
                continue
            v = re.search(r"<v>(.*?)</v>", inner, flags=re.S)
            t = re.findall(r"<t[^>]*>(.*?)</t>", inner, flags=re.S)
            if 't="s"' in attrs and v:
                val = shared[int(v.group(1))]
            elif t:
                val = html.unescape("".join(t))
            else:
                val = html.unescape(v.group(1)) if v else ""
            col = 0
            for ch in ref.group(1):
                col = col * 26 + ord(ch) - 64
            cells[col] = val
        if cells:
            rows.append([cells.get(i, "") for i in range(1, max(cells) + 1)])
    return rows


GENERIC = set("""inc llc corp corporation company co ltd the of and a at in for association associations assn department dept group
system systems services service international national american united workers employers employer union local care center centre
centers health healthcare hospital hospitals medical community public school schools district county city state university college
board authority management holdings enterprises industries partners staff faculty academic society north south east west new
operations operating america usa nurses""".split())
PLACE = {w for n in ["Alabama Alaska Arizona Arkansas California Colorado Connecticut Delaware Columbia Florida Georgia Hawaii Idaho Illinois",
                     "Indiana Iowa Kansas Kentucky Louisiana Maine Maryland Massachusetts Michigan Minnesota Mississippi Missouri Montana",
                     "Nebraska Nevada Hampshire Jersey Mexico York Carolina Dakota Ohio Oklahoma Oregon Pennsylvania Rhode Island Tennessee",
                     "Texas Utah Vermont Virginia Washington Wisconsin Wyoming Puerto Rico western eastern northern southern valley bay",
                     "kern santa clara angeles francisco diego long beach chicago"] for w in n.lower().split()}


def toks(s, drop_places=False):
    s = html.unescape(s or "").lower().replace("&", " ")
    return {t for t in re.findall(r"[a-z0-9]+", s) if len(t) >= 4 and t not in GENERIC and not (drop_places and t in PLACE)}


US_STATES = {"Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA", "Colorado": "CO", "Connecticut": "CT",
             "Delaware": "DE", "District of Columbia": "DC", "Florida": "FL", "Georgia": "GA", "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL",
             "Indiana": "IN", "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA", "Maine": "ME", "Maryland": "MD",
             "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN", "Mississippi": "MS", "Missouri": "MO", "Montana": "MT",
             "Nebraska": "NE", "Nevada": "NV", "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY",
             "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR", "Pennsylvania": "PA",
             "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX", "Utah": "UT",
             "Vermont": "VT", "Virginia": "VA", "Washington": "WA", "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY",
             "Puerto Rico": "PR"}


UNION_GENERIC = set("""international union unions association united workers worker local national federation american employees employee
brotherhood council district state professional professionals the and of afl cio region unit joint board america canada""".split())


def utoks(s):
    s = html.unescape(s or "").lower().replace("&", " ")
    return {t for t in re.findall(r"[a-z0-9]+", s) if len(t) >= 4 and t not in UNION_GENERIC}


def states_of(s):
    s = s or ""
    found = set(re.findall(r"\b([A-Z]{2})\b", s)) & set(US_STATES.values())
    for name, ab in US_STATES.items():
        if name in s:
            found.add(ab)
    return found


def days(a, b):
    return (dt.date.fromisoformat(a) - dt.date.fromisoformat(b)).days


# --- 1. BLS major work stoppages --------------------------------------------------------------------------
ml = sheet_rows(S.get("bls_monthly_listing.xlsx", "https://www.bls.gov/web/wkstp/monthly-listing.xlsx"))
hdr = ml[1]
bls = []
for r in ml[2:]:
    if len(r) < 12 or not r[0].strip() or not xl_date(r[9]):
        continue
    bls.append({"employer": r[0].strip(), "states": r[1].strip(), "area": r[2].strip(), "ownership": r[3].strip(), "naics": r[4].strip(),
                "union": r[5].strip(), "union_acronym": r[6].strip(), "local": r[7].strip(), "start": xl_date(r[9]), "end": xl_date(r[10]),
                "workers": r[11].strip(), "days_idle": r[12].strip() if len(r) > 12 else "", "note": (r[13] if len(r) > 13 else "").strip()})
notes = [b["note"] for b in bls if b["note"] not in ("", "-")]
d26 = sheet_rows(S.get("bls_ws2026.xlsx", "https://www.bls.gov/wsp/publications/monthly-details/XLSX/work-stoppages-2026.xlsx"), 2)
d26 = [r for r in d26[2:] if len(r) > 9 and r[0].strip() and xl_date(r[8])]
n_listing = len(bls)
for r in d26:
    bls.append({"employer": r[0].strip(), "states": r[1].strip(), "area": r[2].strip(), "ownership": r[3].strip(), "naics": r[4].strip(),
                "union": r[5].strip(), "union_acronym": r[6].strip(), "local": r[7].strip(), "start": xl_date(r[8]), "end": xl_date(r[9]),
                "workers": r[10].strip(), "days_idle": r[12].strip() if len(r) > 12 else "", "note": (r[13] if len(r) > 13 else "").strip(), "from": "2026 detail"})
out["bls_monthly_listing"] = {"listing_rows": n_listing, "rows_with_2026_detail": len(bls),
    "header": hdr, "first_start": min(b["start"] for b in bls), "last_start": max(b["start"] for b in bls),
    "by_start_year_since_2015": dict(sorted(collections.Counter(b["start"][:4] for b in bls if b["start"] >= "2015").items())),
    "no_end_date": sum(1 for b in bls if not b["end"]),
    "ownership": dict(collections.Counter(b["ownership"] for b in bls)),
    "rows_with_note": len(notes), "note_chars": sum(len(n) for n in notes),
    "note_hits": {"worker count change": sum(1 for n in notes if re.search(r"\b\d[\d,]* (?:more |additional )?(?:workers|nurses|employees|teachers)", n, re.I)),
                  "returned to work": sum(1 for n in notes if re.search(r"return(?:ed)? to work", n, re.I)),
                  "dated step (month name or m/d/yy)": sum(1 for n in notes if re.search(r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December) \d|\b\d{1,2}/\d{1,2}/\d{2,4}\b", n)),
                  "agreement or ratification": sum(1 for n in notes if re.search(r"agreement|ratif|contract", n, re.I)),
                  "lockout": sum(1 for n in notes if re.search(r"lock[- ]?out", n, re.I))},
    "detail_2026_rows": len(d26), "detail_2026_with_notes": sum(1 for r in d26 if len(r) > 13 and r[13].strip() not in ("", "-")),
}
out["bls_terms"] = T.check("bls_copyright.html", "https://www.bls.gov/opub/copyright-information.htm",
                           ["everything that we publish, both in hard copy and electronically, is in the public domain, except for previously copyrighted photographs and illustrations"])

# --- 2. Labor Action Tracker --------------------------------------------------------------------------------
lat_raw = json.loads(S.get("lat_labor_actions.json", "https://striketracker.ilr.cornell.edu/labor_actions.json"))
lat = list(lat_raw.values())
strikes = [x for x in lat if x.get("Action_type") == "Strike"]
src_hosts = collections.Counter(re.sub(r"^www\.", "", re.match(r"https?://([^/]+)", s).group(1)) for x in lat for s in x.get("sources") or [] if re.match(r"https?://", s))
lat_notes = [x["Notes"] for x in lat if (x.get("Notes") or "").strip()]
out["lat"] = {
    "actions": len(lat), "by_type": dict(collections.Counter(x.get("Action_type") for x in lat)),
    "fields": sorted(lat[0].keys()),
    "by_start_year": dict(sorted(collections.Counter((x.get("Start_date") or "")[:4] for x in lat).items())),
    "max_start_date": max((x.get("Start_date") or "") for x in lat),
    "strikes": len(strikes), "strikes_with_participants": sum(1 for x in strikes if x.get("Approximate_Number_of_Participants")),
    "strikes_1000_plus": sum(1 for x in strikes if (x.get("Approximate_Number_of_Participants") or 0) >= 1000),
    "strikes_authorized": dict(collections.Counter(x.get("Authorized") for x in strikes)),
    "strikes_with_labor_org": sum(1 for x in strikes if (x.get("Labor_Organization") or "").strip()),
    "strikes_with_end_date": sum(1 for x in strikes if x.get("End_date")),
    "locations": sum(len(x.get("locations") or []) for x in lat),
    "actions_with_notes": len(lat_notes), "notes_chars": sum(len(n) for n in lat_notes),
    "worker_demands_top": dict(collections.Counter(d for x in lat for d in x.get("Worker_demands") or []).most_common(12)),
    "source_urls": sum(len(x.get("sources") or []) for x in lat), "source_hosts_top": dict(src_hosts.most_common(8)),
    "nlrb_case_number_cited": sum(1 for x in lat if re.search(r"\b\d{2}-(?:CA|CB|RC|RM|RD|CC|CD|CE|CG|CP|UC|AC|UD)-\d{5,6}\b", json.dumps(x))),
}
out["lat_terms"] = T.check("lat_about.html", "https://striketracker.ilr.cornell.edu/about.html",
                           ["Information we gather is from public sources and manually inputted into our tracker."],
                           keywords=["licen", "copyright", "permission", "commercial", "spreadsheet"])

# --- 3. FMCS F-7 notices ------------------------------------------------------------------------------------
docs = S.get("fmcs_documents.html", "https://www.fmcs.gov/resources/documents-and-data/").decode("utf-8", "replace")
f7_links = sorted(set(re.findall(r'href="(https://www\.fmcs\.gov/wp-content/uploads/[^"]*F-?7-Notices[^"]*\.xlsx)"', docs)))
MONTHS = "January February March April May June July August September October November December".split()


def f7_month(u):
    m = re.search(r"/(" + "|".join(MONTHS) + r")-(\d{4})-F7", u)
    return f"{m.group(2)}-{MONTHS.index(m.group(1)) + 1:02d}" if m else None


wanted = sorted(((f7_month(u), u) for u in f7_links if f7_month(u) and f7_month(u) >= "2024-07"), reverse=False)
f7 = []
for ym, u in wanted:
    rows = sheet_rows(S.get(f"f7_{ym}.xlsx", u))
    head = next((i for i, r in enumerate(rows) if r and r[0] == "Notice Date"), None)
    if head is None:
        continue
    cols = rows[head]
    for r in rows[head + 1:]:
        rec = dict(zip(cols, r))
        if not xl_date(rec.get("Notice Date")) or not rec.get("Employer"):
            continue
        # Employer Rep / Union Rep (people) are deliberately not kept.
        f7.append({"month": ym, "notice": xl_date(rec["Notice Date"]), "employer": rec["Employer"].strip(), "city": rec.get("Employer City", "").strip(),
                   "state": rec.get("Employer State", "").strip(), "union": rec.get("Union Name & Local Number", "").strip(),
                   "expiry": xl_date(rec.get("Expiration Date")), "naics": rec.get("NAICS", ""), "industry": rec.get("Industry", ""),
                   "unit_size": rec.get("Bargaining Unit Size", ""), "by": rec.get("Notice Submitted By", ""), "category": rec.get("Category", ""),
                   "healthcare": rec.get("Healthcare Related", "")})
out["fmcs_f7"] = {"files_listed": len(f7_links), "listed_months_first_last": [min(filter(None, map(f7_month, f7_links))), max(filter(None, map(f7_month, f7_links)))],
                  "files_read": len(wanted), "months_read": [w[0] for w in wanted], "notices": len(f7),
                  "columns": cols, "personal_name_columns_not_kept": ["Employer Rep", "Union Rep"],
                  "per_month_median": sorted(collections.Counter(x["month"] for x in f7).values())[len(wanted) // 2] if f7 else 0,
                  "category": dict(collections.Counter(x["category"] for x in f7)), "submitted_by": dict(collections.Counter(x["by"] for x in f7)),
                  "healthcare": dict(collections.Counter(x["healthcare"] for x in f7)),
                  "with_expiry": sum(1 for x in f7 if x["expiry"]), "with_unit_size": sum(1 for x in f7 if str(x["unit_size"]).strip().isdigit()),
                  "industry_top": dict(collections.Counter(x["industry"] for x in f7).most_common(8))}

# --- 4. FMCS press-release PDFs (free text) -------------------------------------------------------------------
pr_media = {}
for q in ("strike", "work stoppage"):
    for m in json.loads(S.get(f"fmcs_media_{q.replace(' ', '_')}.json", "https://www.fmcs.gov/wp-json/wp/v2/media?" + __import__("urllib.parse").parse.urlencode(
            {"search": q, "per_page": 100, "_fields": "date,source_url,title,mime_type"}))):
        if m.get("mime_type") == "application/pdf":
            pr_media[m["source_url"]] = m["date"][:10]


def pdftext(body):
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(body)
        f.flush()
        return subprocess.run(["pdftotext", "-layout", f.name, "-"], capture_output=True, timeout=120).stdout.decode("utf-8", "replace")


prs = []
for i, (u, d) in enumerate(sorted(pr_media.items(), key=lambda x: x[1])):
    b, err = S.try_get(f"fmcs_pr_{i:02d}.pdf", u)
    if b is None:
        prs.append({"url": u, "error": err})
        continue
    t = re.sub(r"\s+", " ", pdftext(b))
    prs.append({"url": u, "media_date": d, "chars": len(t), "text": t})
ok = [p for p in prs if p.get("text")]
out["fmcs_press_releases"] = {
    "pdfs_found": len(pr_media), "read": len(ok), "errors": [p for p in prs if p.get("error")], "chars": sum(p["chars"] for p in ok),
    "hits": {"strike or work stoppage": sum(1 for p in ok if re.search(r"strike|work stoppage", p["text"], re.I)),
             "ended a stoppage": sum(1 for p in ok if re.search(r"end(?:ed|s|ing)? (?:the |a )?(?:\w+ )?(?:strike|work stoppage)|after (?:a |the )?(?:\w+[- ])?(?:day |week )?(?:strike|work stoppage)", p["text"], re.I)),
             "averted a stoppage": sum(1 for p in ok if re.search(r"avert|prevent|avoid", p["text"], re.I)),
             "union local number": sum(1 for p in ok if re.search(r"\bLocal \d+", p["text"])),
             "worker count": sum(1 for p in ok if re.search(r"\b\d[\d,]* (?:workers|employees|nurses|members|teachers)", p["text"], re.I)),
             "full date": sum(1 for p in ok if re.search(r"\b(?:" + "|".join(MONTHS) + r") \d{1,2}, 20\d\d", p["text"]))},
    "release_year_from_file_name": dict(collections.Counter((re.match(r"(20\d\d)-", p["url"].rsplit("/", 1)[-1]) or [None, "none"])[1] for p in ok)),
}

# --- 5. Quebec Ministere du Travail strikes and lock-outs --------------------------------------------------------
qpkg = json.loads(S.get("qc_package.json", "https://www.donneesquebec.ca/recherche/api/3/action/package_show?id=2b9c7a3c-f655-4e3a-9a53-cc28609e4801"))["result"]
# The older CSV files leave commas inside addresses unquoted, so the XLSX copy of each file is read instead.
qres = [r for r in qpkg["resources"] if r["format"].upper() == "XLSX"]
QCOLS = ["acc_master", "acc", "employer", "employer_address", "association", "federation", "status", "sector", "activity", "activity_code", "region",
         "workers", "pd_year", "start", "end", "contract_expiry", "pd_total", "workdays"]
qc, qheaders = [], {}
for r in qres:
    rows = sheet_rows(S.get("qc_" + r["id"][:8] + ".xlsx", r["url"]))
    qheaders[r["name"]] = rows[0]
    for x in rows[1:]:
        if len(x) >= 14 and any(x) and re.fullmatch(r"A[A-Z]\d{8}", (x[1] or "").strip()):
            x = [str(v).strip() for v in x]
            for i in (13, 14, 15):
                if i < len(x) and re.fullmatch(r"\d{5}(?:\.0)?", x[i]):
                    x[i] = xl_date(x[i])
            d = dict(zip(QCOLS, x))
            d["_file"] = r["name"]
            qc.append(d)
q_acc = [x["acc"] for x in qc]
q_start = sorted(x["start"] for x in qc if re.fullmatch(r"\d{4}-\d{2}-\d{2}", x["start"]))
q_latest = [x for x in qc if x["_file"] == qres[0]["name"]]
out["quebec"] = {"licence": qpkg.get("license_id"), "licence_title": qpkg.get("license_title"), "organization": qpkg.get("organization", {}).get("title"),
                 "metadata_modified": qpkg.get("metadata_modified"), "csv_files": [r["name"] for r in qres],
                 "columns_latest": qheaders[qres[0]["name"]], "columns_per_file": {k: len(v) for k, v in qheaders.items()},
                 "rows_all_files": len(qc), "rows_latest_file": len(q_latest), "latest_file": qres[0]["name"],
                 "distinct_accreditation_numbers": len({a for a in q_acc if a}),
                 "accreditation_format_two_letters_8_digits": sum(1 for a in q_acc if re.fullmatch(r"A[A-Z]\d{8}", a or "")),
                 "status": dict(collections.Counter(x["status"] for x in qc)), "sector": dict(collections.Counter(x["sector"] for x in qc)),
                 "start_min": q_start[0] if q_start else None, "start_max": q_start[-1] if q_start else None,
                 "latest_file_ongoing_no_end_date": sum(1 for x in q_latest if not x["end"].strip()),
                 "with_contract_expiry": sum(1 for x in qc if x["contract_expiry"].strip()),
                 "distinct_events_by_master_or_accreditation_and_start": len({(x["acc_master"] or x["acc"], x["start"]) for x in qc}),
                 "federation_top": dict(collections.Counter(x["federation"] for x in qc).most_common(6))}
out["quebec_terms"] = T.check("qc_licence.html", "https://www.donneesquebec.ca/licence/",
                              ["Cette licence permet à d’autres personnes de distribuer, remixer, arranger et adapter votre œuvre, même à des fins commerciales, tant qu’on vous attribue le crédit de la création originale en citant votre nom."])

# --- 6. Screened, not added -------------------------------------------------------------------------------------------
esdc = S.get("esdc_year_sector.html", "https://www.canada.ca/en/employment-social-development/services/collective-bargaining-data/work-stoppages/work-stoppages-year-sector.html").decode("utf-8", "replace")
esdc_rows = re.findall(r"<tr.*?</tr>", esdc[esdc.find("<main"):], flags=re.S)
out["esdc_tables"] = {"table_rows": len(esdc_rows), "first_header_cells": [re.sub(r"<[^>]+>|\s+", " ", c).strip() for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", esdc_rows[1], flags=re.S)][:6] if len(esdc_rows) > 1 else [],
                      "has_employer_column": "Employer" in esdc}
ons, ons_err = S.try_get("ons_labour_disputes.html", "https://www.ons.gov.uk/employmentandlabourmarket/peopleinwork/workplacedisputesandworkingconditions/datasets/labourdisputesbysectorlabd02")
out["ons_labd02"] = {"error": ons_err} if ons is None else {"bytes": len(ons), "xlsx_links": len(set(re.findall(r'href="([^"]+\.xlsx?)"', ons.decode("utf-8", "replace")))),
                                                          "mentions_employer": "employer" in ons.decode("utf-8", "replace").lower(),
                                                          "title": (re.search(r"<title>(.*?)</title>", ons.decode("utf-8", "replace"), re.S) or [None, None])[1]}
out["nlrb_case_search_status"] = S.status("https://www.nlrb.gov/search/case")

# --- 7. Joins -----------------------------------------------------------------------------------------------------------
bls_recent = [b for b in bls if b["start"] >= "2021-01-01"]
lat_s = [x for x in strikes if x.get("Start_date")]
for x in lat_s:
    x["_t"] = toks(x.get("Employer")) | set()
    x["_st"] = {US_STATES.get(l.get("State"), l.get("State")) for l in x.get("locations") or []}
pairs_lat, matched = [], 0
bls_recent = [b for b in bls_recent if b["start"] <= "2026-11-30"]
for b in bls_recent:
    bt, bst = toks(b["employer"]), states_of(b["states"])
    cands = []
    for x in lat_s:
        if not (bt & x["_t"]):
            continue
        dd = abs(days(x["Start_date"], b["start"]))
        if dd > 7:
            continue
        if bst and x["_st"] and not (bst & x["_st"]):
            continue
        cands.append((dd, -len(bt & x["_t"]), x))
    if cands:
        matched += 1
        cands.sort(key=lambda c: (c[0], c[1]))
        x = cands[0][2]
        pairs_lat.append({"bls_employer": b["employer"], "bls_states": b["states"], "bls_start": b["start"], "bls_workers": b["workers"], "bls_union": b["union_acronym"],
                          "lat_id": x["id"], "lat_employer": x["Employer"], "lat_start": x["Start_date"], "lat_labor_org": x.get("Labor_Organization"),
                          "lat_participants": x.get("Approximate_Number_of_Participants"), "lat_states": sorted(s for s in x["_st"] if s),
                          "start_diff_days": cands[0][0], "candidates": len(cands)})
out["join_bls_to_lat"] = {"matched": matched, "total": len(bls_recent), "rule": "distinctive employer token shared, start dates within 7 days, a shared state where both give one",
                          "exact_start_date": sum(1 for p in pairs_lat if p["start_diff_days"] == 0), "single_candidate": sum(1 for p in pairs_lat if p["candidates"] == 1),
                          "by_bls_year": {y: f"{sum(1 for p in pairs_lat if p['bls_start'][:4] == y)}/{sum(1 for b in bls_recent if b['start'][:4] == y)}" for y in sorted({b['start'][:4] for b in bls_recent})}}

f7_min = min(x["notice"] for x in f7)
bls_f7 = [b for b in bls if b["start"] >= "2025-01-01"]
pairs_f7, m7 = [], 0
for b in bls_f7:
    bt, bst = toks(b["employer"], True), states_of(b["states"])
    but = utoks(b["union"]) | utoks(b["union_acronym"])
    cands = [x for x in f7 if len(bt & toks(x["employer"], True)) * 2 >= len(bt) > 0 and (not bst or x["state"] in bst)
             and 0 <= days(b["start"], x["notice"]) <= 548 and but & utoks(x["union"])]
    if cands:
        m7 += 1
        cands.sort(key=lambda x: (-len(bt & toks(x["employer"], True)), days(b["start"], x["notice"])))
        x = cands[0]
        pairs_f7.append({"bls_employer": b["employer"], "bls_states": b["states"], "bls_start": b["start"], "bls_union": b["union"],
                         "f7_employer": x["employer"], "f7_city": x["city"], "f7_state": x["state"], "f7_union": x["union"], "f7_notice": x["notice"],
                         "f7_expiry": x["expiry"], "f7_unit_size": x["unit_size"], "days_notice_before_start": days(b["start"], x["notice"]), "candidates": len(cands)})
out["join_bls_to_f7"] = {"matched": m7, "total": len(bls_f7), "f7_notices_from": f7_min,
                         "rule": "at least half of the BLS employer's distinctive tokens (place names excluded) in the F-7 employer, F-7 employer state among the BLS states, F-7 notice 0 to 548 days before the stoppage start, and a distinctive union-name token shared",
                         "expiry_within_45_days_of_start": sum(1 for p in pairs_f7 if p["f7_expiry"] and abs(days(p["bls_start"], p["f7_expiry"])) <= 45)}

LEGAL = r"\b(?:inc|llc|corp|corporation|company|co|ltd|the)\b\.?"


def nname(s):
    s = re.sub(LEGAL, " ", html.unescape(s or "").lower().replace("&", " and "))
    return " ".join(re.findall(r"[a-z0-9]+", s))


def pr_date(p):
    m = re.match(r"(20\d\d)-(\d\d)-", p["url"].rsplit("/", 1)[-1])
    if m:
        return f"{m.group(1)}-{m.group(2)}-15"
    m = re.search(r"\b(" + "|".join(MONTHS) + r") (\d{1,2}), (20\d\d)", p["text"])
    return f"{m.group(3)}-{MONTHS.index(m.group(1)) + 1:02d}-{int(m.group(2)):02d}" if m else p["media_date"]


pairs_pr, mpr = [], 0
for p in ok:
    pt, pd = " " + nname(p["text"]) + " ", pr_date(p)
    inwin = lambda st: st and -45 <= days(pd, st) <= 400
    hit = [b for b in bls if inwin(b["start"]) and len(nname(b["employer"])) >= 8 and f" {nname(b['employer'])} " in pt]
    hit_l = [x for x in lat_s if inwin(x["Start_date"]) and len(nname(x["Employer"])) >= 8 and f" {nname(x['Employer'])} " in pt]
    if hit or hit_l:
        mpr += 1
        pairs_pr.append({"pr": p["url"].rsplit("/", 1)[-1], "release_date": pd, "bls": [(b["employer"], b["start"]) for b in hit][:3],
                         "lat": [(x["id"], x["Employer"], x["Start_date"]) for x in hit_l][:3]})
out["join_press_release_to_bls_or_lat"] = {"matched": mpr, "total": len(ok), "rule": "the full BLS or LAT employer name (legal suffixes removed, at least 8 characters) appears in the release text, and the stoppage started 400 days before to 45 days after the release month",
                                           "with_bls": sum(1 for p in pairs_pr if p["bls"]), "with_lat": sum(1 for p in pairs_pr if p["lat"])}

random.shuffle(pairs_lat)
random.shuffle(pairs_f7)
out["sample_pairs"] = {"bls_lat": pairs_lat[:14], "bls_f7": pairs_f7[:12], "press_release": pairs_pr}
S.write(__file__, out)
