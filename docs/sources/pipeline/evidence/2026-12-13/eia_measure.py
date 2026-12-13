"""Round 42 (2026-12-13) screening: environmental-impact-assessments.

Members measured:
  - US EPA e-NEPA EIS database (cdxapps.epa.gov/cdx-enepa-II): CSV export of the public search, by Federal Register
    date in half-year windows (the search returns at most 500 rows, so a window that reaches 500 is split).
  - Federal Register weekly "Environmental Impact Statements; Notice of Availability" (EPA-written notices published by
    the Office of the Federal Register): document list from the FR API, notice text from govinfo.gov (federalregister.gov
    full-text pages redirect automated clients to a CAPTCHA page, so the API and govinfo are the only routes).
  - Canada CEAA 1992 screenings and class screenings (open.canada.ca, OGL-Canada CSV).
  - Canadian Impact Assessment Registry (iaac-aeic.gc.ca) search page and one project page, terms only (RED).
  - Australia EPBC Act Referrals Spatial Database (DCCEEW ArcGIS MapServer, CC BY 4.0 on data.gov.au).
  - CEQ Permitting Dashboard (permits.performance.gov): reachability only.

Joins: the EIS No. printed in each weekly notice vs the EPA database CEQ Number (exact), and project title tokens between
EPA EISs in states on the Canadian border and CEAA 1992 screenings (candidate, hand-checked).
Contact names and phone numbers in the FR notices, and personal names in CEAA titles, are counted, never copied.
Run: SCOUT_CACHE=<dir> python3 eia_measure.py
"""
import collections, csv, html, http.cookiejar, io, json, os, random, re, statistics, sys, time, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib
from scoutlib import get, try_get, status, write
import termslib

# The EPA search keeps its result set in a server session, so the shared helper's urlopen gets a cookie-aware opener.
urllib.request.install_opener(urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())))

out = {"dataset": "environmental-impact-assessments", "date": "2026-12-13", "seed": 42}
rng = random.Random(42)


def vis(b):
    t = b.decode("utf-8", "replace") if isinstance(b, bytes) else b
    t = re.sub(r"<(script|style).*?</\1>", " ", t, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()


def pct(a, b):
    return f"{a}/{b}"


# ---------------------------------------------------------------- EPA e-NEPA EIS database
EPA = "https://cdxapps.epa.gov/cdx-enepa-II/public/action/eis/search"
csrf = None


def epa_session():
    """Open a search session: the export only answers (instead of redirecting to the CDX login) after one form POST."""
    global csrf
    stamp = int(time.time())  # never reused from the cache: the token belongs to this session
    form = get("epa_search_form_%d.html" % stamp, EPA).decode("utf-8", "replace")
    form = re.search(r'action="/cdx-enepa-II/public/action/eis/search/search".*?</form>', form, re.S).group(0)
    val = lambda n: (re.search(r'name="%s"[^>]*value="([^"]*)"' % n, form) or re.search(r'value="([^"]*)"[^>]*name="%s"' % n, form)).group(1)
    csrf = val("_csrf")
    scoutlib.post("epa_search_post_%d.html" % stamp, EPA + "/search", {"_csrf": csrf, "_sourcePage": val("_sourcePage"), "__fp": val("__fp"),
                                                                       "searchCriteria.ceqNumber": "20260152", "searchRecords": "Search"})
    scoutlib.FETCHED["epa_search_post_%d.html" % stamp]["form"]["_csrf"] = "SESSION"


def epa_window(start, end):
    """Rows of the CSV export for one Federal Register date window (MM/DD/YYYY)."""
    name = "epa_%s_%s.csv" % (start.replace("/", ""), end.replace("/", ""))
    cached = scoutlib.CACHE and os.path.exists(os.path.join(scoutlib.CACHE, name))
    if not cached and csrf is None:
        epa_session()
    q = {"_csrf": csrf or "", "searchCriteria.startFRDate": start, "searchCriteria.endFRDate": end,
         "d-446779-e": "1", "6578706f7274": "1", "searchRecords": "Search"}
    body = get(name, EPA + "/search?" + urllib.parse.urlencode(q))
    scoutlib.FETCHED[name]["url"] = scoutlib.FETCHED[name]["url"].replace("_csrf=" + (csrf or ""), "_csrf=SESSION")
    if body.lstrip()[:1] == b"<":
        raise SystemExit(f"{name}: the export answered HTML (session lost); clear it from the cache and re-run")
    rows = list(csv.reader(io.StringIO(body.decode("latin-1"))))
    return rows[0], rows[1:]


def mdy(s):
    m = re.match(r"(\d\d)/(\d\d)/(\d{4})$", s.strip())
    return f"{m.group(3)}-{m.group(1)}-{m.group(2)}" if m else None


epa_rows, header, windows, split = [], None, [], 0
for year in range(1987, 2027):
    for a, b in (("01/01", "06/30"), ("07/01", "12/31")):
        header, rows = epa_window(f"{a}/{year}", f"{b}/{year}")
        if len(rows) >= 500:  # capped: split into quarters
            split += 1
            rows = []
            for qa, qb in ((a, "03/31" if a == "01/01" else "09/30"), ("04/01" if a == "01/01" else "10/01", b)):
                header, r = epa_window(f"{qa}/{year}", f"{qb}/{year}")
                rows += r
        windows.append(len(rows))
        epa_rows += rows
H = {h: i for i, h in enumerate(header)}
epa = {}
for r in epa_rows:
    epa.setdefault(r[H["CEQ Number"]], r)
by_year = collections.Counter((mdy(r[H["Federal Register Date"]]) or "????")[:4] for r in epa.values())
fr_dates = sorted(d for d in (mdy(r[H["Federal Register Date"]]) for r in epa.values()) if d)
out["epa_eis_database"] = {
    "export_columns": header, "windows": len(windows), "windows_split_at_500_cap": split,
    "rows": len(epa_rows), "distinct_ceq_numbers": len(epa),
    "fr_date_range": [fr_dates[0], fr_dates[-1]] if fr_dates else None,
    "by_fr_year": dict(sorted(by_year.items())),
    "document_type": dict(collections.Counter(r[H["Document"]] for r in epa.values()).most_common(15)),
    "lead_agency_top": dict(collections.Counter(r[H["Lead Agency"]] for r in epa.values()).most_common(12)),
    "lead_agencies_distinct": len({r[H["Lead Agency"]] for r in epa.values()}),
    "state_top": dict(collections.Counter(r[H["State"]] for r in epa.values()).most_common(12)),
    "with_comment_letter_date": sum(1 for r in epa.values() if r[H["EPA Comment Letter Date"]].strip()),
    "with_unique_identification_number": sum(1 for r in epa.values() if r[H["Unique Identification Number"]].strip()),
    "with_cooperating_agencies": sum(1 for r in epa.values() if r[H["Federal Cooperating Agency(ies)"]].strip()),
    "ceq_number_8_digits": sum(1 for k in epa if re.fullmatch(r"\d{8}", k)),
    "since_2026_11_01": sum(1 for d in fr_dates if d >= "2026-11-01"),
    "title_chars_median": statistics.median(len(r[H["Title"]]) for r in epa.values()),
}

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"

# ---------------------------------------------------------------- Federal Register weekly notices
FRAPI = "https://www.federalregister.gov/api/v1/documents.json"
notices = []
for page in (1, 2, 3):
    q = [("conditions[term]", '"Environmental Impact Statements; Notice of Availability"'),
         ("conditions[agencies][]", "environmental-protection-agency"), ("per_page", "1000"), ("page", str(page)),
         ("order", "oldest")] + [("fields[]", f) for f in ("document_number", "publication_date", "title", "type")]
    d = json.loads(get(f"fr_list_p{page}.json", FRAPI + "?" + urllib.parse.urlencode(q)))
    notices += d.get("results", [])
    if not d.get("next_page_url"):
        break
weekly = [n for n in notices if n["title"].strip().lower().startswith("environmental impact statements; notice of availability")]
wy = collections.Counter(n["publication_date"][:4] for n in weekly)
out["fr_weekly_notices"] = {
    "api_count_for_term": d.get("count"), "listed": len(notices), "title_is_weekly_notice": len(weekly),
    "publication_range": [weekly[0]["publication_date"], weekly[-1]["publication_date"]],
    "by_year": dict(sorted(wy.items())),
    "fulltext_route": "federalregister.gov /documents/full_text/* answers 302 to unblock.federalregister.gov (CAPTCHA) for automated clients; govinfo.gov /content/pkg/FR-<date>/html/<doc>.htm is used",
}
sample = rng.sample([n for n in weekly if n["publication_date"] >= "2000-01-01"], 25)
# Notices since 2005 print the 8-digit CEQ number; 1994-2004 notices print 6 digits (YYNNNN), which is 19YY/20YY + NNNN.
# OCR-like typos ("EIS Nl.") occur in the govinfo text, so the letter after "N" is loose.
ENTRY = re.compile(r"EIS N[o0l]\.?\s*(\d{8}|\d{6})\s*,(.*?)(?=EIS N[o0l]\.|Amended Notices?|Dated:|\[FR Doc|$)", re.S)


def ceq8(n):
    return n if len(n) == 8 else ("19" if int(n[:2]) >= 87 else "20") + n
entries, notice_meta = [], []
for n in sorted(sample, key=lambda x: x["publication_date"]):
    url = f"https://www.govinfo.gov/content/pkg/FR-{n['publication_date']}/html/{n['document_number']}.htm"
    body, err = try_get(f"fr_{n['document_number']}.htm", url)
    if body is None:
        notice_meta.append({"doc": n["document_number"], "date": n["publication_date"], "error": err})
        continue
    text = re.sub(r"\[\[Page \d+\]\]", " ", html.unescape(re.sub(r"<[^>]+>", "", body.decode("utf-8", "replace"))))
    text = re.sub(r"\s+", " ", text)
    amended_at = text.find("Amended Notice")
    found = 0
    for m in ENTRY.finditer(text):
        found += 1
        rest = m.group(2).strip()
        parts = [p.strip() for p in rest.split(",")]
        e = {"notice": n["document_number"], "notice_date": n["publication_date"], "eis_no_printed": m.group(1), "eis_no": ceq8(m.group(1)),
             "amended": amended_at >= 0 and m.start() > amended_at, "chars": len(rest)}
        e["doc_type"] = parts[0] if parts else ""
        e["agency"] = parts[1] if len(parts) > 1 else ""
        e["state"] = parts[2] if len(parts) > 2 and re.fullmatch(r"[A-Z]{2}(?:\s*,\s*[A-Z]{2})*|[A-Z]{2}", parts[2]) else ""
        cm = re.search(r"(Comment|Review|Wait) Period Ends:\s*(\d\d/\d\d/\d{4})", rest)
        dm = re.search(rf"(Due):\s*({MONTHS})\s+(\d{{1,2}}),\s*(\d{{4}})", rest)
        e["period_kind"] = cm.group(1) if cm else (dm.group(1) if dm else None)
        e["period_end"] = mdy(cm.group(2)) if cm else (f"{dm.group(4)}-{MONTHS.split('|').index(dm.group(2)) + 1:02d}-{int(dm.group(3)):02d}" if dm else None)
        e["has_contact"] = "Contact:" in rest
        e["has_revision_note"] = bool(re.search(r"Revision to (the )?FR Notice|Extending|Reopening|Correction", rest, re.I))
        # title: between state and "Comment/Review Period" (contact removed, never stored)
        tm = re.search(r"^[^,]*,[^,]*,\s*[A-Z]{2}(?:\s*,\s*[A-Z]{2})*\s*,\s*(.*?),\s*(?:(?:Comment|Review|Wait) Period|Due:)", rest)
        e["title"] = tm.group(1).strip() if tm else None
        entries.append(e)
    notice_meta.append({"doc": n["document_number"], "date": n["publication_date"], "chars": len(text), "eis_entries": found})
ok_notices = [x for x in notice_meta if "chars" in x]
fr = out["fr_weekly_notices"]
fr["sample_seed42"] = {"notices": len(sample), "fetched": len(ok_notices), "errors": [x for x in notice_meta if "error" in x],
                       "notice_chars_median": statistics.median(x["chars"] for x in ok_notices),
                       "entries": len(entries), "entries_per_notice": [x.get("eis_entries") for x in notice_meta],
                       "entry_chars_median": statistics.median(e["chars"] for e in entries)}
fr["extraction_hits"] = {
    "eis_no_printed_8_digits": pct(sum(1 for e in entries if len(e["eis_no_printed"]) == 8), len(entries)),
    "eis_no_printed_6_digits_pre_2005": pct(sum(1 for e in entries if len(e["eis_no_printed"]) == 6), len(entries)),
    "doc_type": pct(sum(1 for e in entries if re.search(r"Draft|Final|Supplement|Revised|Adoption|Second|Third|Programmatic|Legislative|ROD", e["doc_type"], re.I)), len(entries)),
    "agency": pct(sum(1 for e in entries if re.fullmatch(r"[A-Za-z&\-\. ]{2,20}", e["agency"])), len(entries)),
    "state": pct(sum(1 for e in entries if e["state"]), len(entries)),
    "period_end_date": pct(sum(1 for e in entries if e["period_end"]), len(entries)),
    "title": pct(sum(1 for e in entries if e["title"]), len(entries)),
    "contact_present_not_copied": pct(sum(1 for e in entries if e["has_contact"]), len(entries)),
    "amended_entries": sum(1 for e in entries if e["amended"]),
    "revision_or_extension_note": sum(1 for e in entries if e["has_revision_note"]),
}
fr["doc_types"] = dict(collections.Counter(e["doc_type"] for e in entries).most_common(12))
fr["period_kinds"] = dict(collections.Counter(str(e["period_kind"]) for e in entries))

# ---------------------------------------------------------------- Join: EIS No. in notice -> EPA CEQ Number


def toks(s):
    stop = {"the", "and", "of", "for", "to", "in", "at", "on", "a", "project", "eis", "environmental", "impact", "statement", "draft", "final"}
    return {w for w in re.findall(r"[a-z0-9]+", (s or "").lower()) if w not in stop and len(w) > 1}


resolved, title_agree, state_agree, date_agree, pairs = 0, 0, 0, 0, []
for e in entries:
    r = epa.get(e["eis_no"])
    if not r:
        pairs.append({"eis_no": e["eis_no"], "notice_date": e["notice_date"], "resolved": False, "fr_title": e["title"]})
        continue
    resolved += 1
    a, b = toks(e["title"]), toks(r[H["Title"]])
    j = len(a & b) / max(1, len(a | b))
    title_agree += j >= 0.5
    st = e["state"].replace(" ", "")
    state_agree += bool(st) and (st == r[H["State"]].replace(" ", "") or st in r[H["State"]])
    date_agree += mdy(r[H["Federal Register Date"]]) == e["notice_date"]
    pairs.append({"eis_no": e["eis_no"], "resolved": True, "notice_date": e["notice_date"], "amended": e["amended"],
                  "fr_doc_type": e["doc_type"], "fr_agency": e["agency"], "fr_state": e["state"], "fr_title": e["title"],
                  "epa_title": r[H["Title"]], "epa_document": r[H["Document"]], "epa_lead_agency": r[H["Lead Agency"]],
                  "epa_state": r[H["State"]], "epa_fr_date": mdy(r[H["Federal Register Date"]]), "title_jaccard": round(j, 2)})
out["join_eis_no_to_ceq_number"] = {
    "mode": "declared", "resolved": pct(resolved, len(entries)), "title_jaccard_ge_0_5": pct(title_agree, resolved),
    "state_agrees": pct(state_agree, resolved), "fr_date_equal": pct(date_agree, resolved),
    "unresolved": [p for p in pairs if not p["resolved"]],
    "handcheck_sample_seed42": rng.sample([p for p in pairs if p["resolved"]], min(20, resolved)),
}

# ---------------------------------------------------------------- Canada CEAA 1992 screenings (OGL)
CEAA = "https://open.canada.ca/data/dataset/5f676365-2a0f-4195-b174-40b0b5156579/resource/75a175cc-f92e-4f8f-9fbb-daa16e0499cd/download/screenings-and-class-sreenings-dataset2.csv"
b = get("ceaa92_screenings.csv", CEAA, timeout=600)
crows = list(csv.reader(io.StringIO(b.decode("utf-8-sig", "replace"))))
ch, crows = crows[0], crows[1:]
C = {h: i for i, h in enumerate(ch)}
desc = [r[C["Project_Description_as_posted_in_the_Notice_of_Commencement"]] for r in crows]
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
dated = [re.search(rf"({MONTHS}) (\d{{1,2}}), (\d{{4}})", x) for x in desc]
years = collections.Counter(m.group(3) for m in dated if m)
house = sum(1 for r in crows if re.search(r"\b(house|residence|cottage|dwelling|garage)\b", r[C["Project_Title"]], re.I))
out["ceaa92_screenings"] = {
    "url": CEAA, "rows": len(crows), "columns": len(ch),
    "distinct_project_id": len({r[C["Project_ID"]] for r in crows}),
    "ea_type": dict(collections.Counter(r[C["Environmental_Assessment_Type"]] for r in crows).most_common(6)),
    "province_1_top": dict(collections.Counter(r[C["Province_1"]] for r in crows).most_common(10)),
    "decision_top": dict(collections.Counter(r[C["Decision"]][:80] for r in crows).most_common(6)),
    "with_decision": sum(1 for r in crows if r[C["Decision"]].strip()),
    "with_final_decision": sum(1 for r in crows if r[C["Final_Decision"]].strip()),
    "with_lat_1": sum(1 for r in crows if r[C["Latitude_1"]].strip()),
    "with_responsible_authority": sum(1 for r in crows if r[C["Responsible_or_Regulated_Authorities"]].strip()),
    "reference_number_registry_form": sum(1 for r in crows if re.search(r"Registry: \d\d-\d\d-\d+", r[C["Reference_Numbers"]])),
    "description_rows": sum(1 for x in desc if x.strip()), "description_chars": sum(len(x) for x in desc),
    "description_chars_median": statistics.median(len(x) for x in desc if x.strip()),
    "description_date_hit": pct(sum(1 for m in dated if m), len(desc)),
    "description_decision_year_top": dict(sorted(years.items())),
    "outside_canada_location": sum(1 for r in crows if r[C["Outside Canada Location"]].strip()),
    "titles_naming_a_dwelling_possible_private_person": house,
    "decision_date_in_decision_fields": pct(sum(1 for r in crows if re.search(rf"({MONTHS}) \d{{1,2}}, \d{{4}}", r[C["Final_Decision"]] + " " + r[C["Decision"]])), len(crows)),
    "decision_year": dict(sorted(collections.Counter(m.group(1) for m in (re.search(rf"(?:{MONTHS}) \d{{1,2}}, (\d{{4}})", r[C["Final_Decision"]] + " " + r[C["Decision"]]) for r in crows) if m).items())),
    "final_decision_may_exercise": sum(1 for r in crows if "may exercise any power" in r[C["Final_Decision"]]),
    "final_decision_may_not": sum(1 for r in crows if re.search(r"may not exercise|shall not exercise", r[C["Final_Decision"]])),
}
cs = rng.sample(crows, 20)
out["ceaa92_screenings"]["sample20_extraction"] = {
    "decision_date_in_description": pct(sum(1 for r in cs if re.search(rf"({MONTHS}) \d{{1,2}}, \d{{4}}", r[C["Project_Description_as_posted_in_the_Notice_of_Commencement"]])), 20),
    "decision_date_in_decision_text": pct(sum(1 for r in cs if re.search(rf"({MONTHS}) \d{{1,2}}, \d{{4}}", r[C["Final_Decision"]] + " " + r[C["Decision"]])), 20),
    "outcome_in_decision_text": pct(sum(1 for r in cs if re.search(r"may (not )?exercise|has used the class screening report", r[C["Final_Decision"]] + " " + r[C["Decision"]])), 20),
    "description_present": pct(sum(1 for r in cs if r[C["Project_Description_as_posted_in_the_Notice_of_Commencement"]].strip()), 20),
    "authority_named_in_description": pct(sum(1 for r in cs if re.search(r"\b(Agency|Canada|Department|Board|Commission|Authority|Ministry|Service)\b", r[C["Project_Description_as_posted_in_the_Notice_of_Commencement"]])), 20),
    "province": pct(sum(1 for r in cs if r[C["Province_1"]].strip()), 20),
    "sample_project_ids": [r[C["Project_ID"]] for r in cs],
}

# ---------------------------------------------------------------- Join candidate: EPA EIS (border states) vs CEAA 1992 by title tokens
# Rule: the EPA title's first clause (EPA separates clauses with two spaces) and the CEAA title, generic words removed,
# share >= 2 words that occur in fewer than 300 CEAA titles, with token Jaccard >= 0.5; EPA state on the Canadian border
# or "Other". A pair only proposes a link between two assessments of one project; it is never a merge.
STOP2 = {"the", "and", "of", "for", "to", "in", "at", "on", "a", "an", "project", "projects", "eis", "environmental", "impact",
         "statement", "draft", "final", "programmatic", "adoption", "withdrawn", "supplement", "construction", "proposed",
         "new", "improvements", "plan", "study"}


def toks2(s):
    return {w for w in re.findall(r"[a-z0-9]+", (s or "").lower()) if w not in STOP2 and len(w) > 1}


BORDER = {"AK", "WA", "ID", "MT", "ND", "MN", "MI", "NY", "VT", "NH", "ME", "OH", "PA", "WI", "Ot"}
ctitle = [(r[C["Project_ID"]], r[C["Project_Title"]], r[C["Province_1"]], toks2(r[C["Project_Title"]])) for r in crows]
dfreq = collections.Counter(w for *_, t in ctitle for w in t)
index = collections.defaultdict(list)
for i, (*_, t) in enumerate(ctitle):
    for w in t:
        index[w].append(i)
cands = []
epa_border = [r for r in epa.values() if r[H["State"]][:2] in BORDER]
for r in epa_border:
    head = [x for x in re.split(r"\s{2,}", r[H["Title"]].strip()) if x.strip(" -").upper() not in ("PROGRAMMATIC", "ADOPTION", "WITHDRAWN", "LEGISLATIVE", "")]
    a = toks2(head[0] if head else r[H["Title"]])
    if len(a) < 2:
        continue
    hits = collections.Counter(i for w in a if dfreq[w] < 300 for i in index[w])
    for i, k in hits.items():
        bt = ctitle[i][3]
        j = len(a & bt) / len(a | bt)
        if k >= 2 and j >= 0.5:
            cands.append({"ceq_number": r[H["CEQ Number"]], "epa_title": r[H["Title"]], "epa_lead_agency": r[H["Lead Agency"]],
                          "epa_document": r[H["Document"]], "epa_state": r[H["State"]], "epa_fr_date": mdy(r[H["Federal Register Date"]]),
                          "ceaa_project_id": ctitle[i][0], "ceaa_title": ctitle[i][1], "ceaa_province": ctitle[i][2], "jaccard": round(j, 2)})
cands.sort(key=lambda x: (-x["jaccard"], x["ceq_number"], x["ceaa_project_id"]))
top = [c for c in cands if c["jaccard"] >= 0.6]
rest = [c for c in cands if c["jaccard"] < 0.6]
out["join_epa_title_to_ceaa92_title"] = {
    "mode": "candidate", "epa_border_state_eis": len(epa_border), "pairs": len(cands),
    "distinct_epa": len({c["ceq_number"] for c in cands}), "distinct_ceaa": len({c["ceaa_project_id"] for c in cands}),
    "pairs_jaccard_ge_0_6": len(top),
    "handcheck_set": top + random.Random(42).sample(rest, min(20 - len(top), len(rest))),
}

# ---------------------------------------------------------------- Canadian Impact Assessment Registry (RED: canada.ca terms)
eb, err = try_get("iaac_exploration.html", "https://iaac-aeic.gc.ca/050/evaluations/exploration?culture=en-CA")
if eb:
    s = vis(eb)
    out["iaac_registry"] = {
        "search_page_projects": len(re.findall(r"Reference Number: (\d+)", s)),
        "assessment_type": dict(collections.Counter(re.findall(r"Assessment Type: (.*?) Status", s))),
        "status": dict(collections.Counter(re.findall(r"Status: (\w[\w ]*?) Reference", s))),
        "pager_last_page": max([int(x) for x in re.findall(r"GoToPage\((\d+)\)", eb.decode("utf-8", "replace"))] or [0]),
        "results_per_page": 50,
        "links_canada_terms": "https://www.canada.ca/en/transparency/terms.html" in eb.decode("utf-8", "replace"),
        "registry_root_status": status("https://iaac-aeic.gc.ca/050/evaluations/"),
    }
    pb, perr = try_get("iaac_proj_90889.html", "https://iaac-aeic.gc.ca/050/evaluations/proj/90889?culture=en-CA")
    if pb:
        ps = vis(pb)
        out["iaac_registry"]["project_page_90889"] = {
            "chars": len(ps), "fields": [f for f in ("Start date", "Proponent", "Authorities", "Assessment type", "Reference number") if f in ps]}
else:
    out["iaac_registry"] = {"error": err}

# ---------------------------------------------------------------- Australia EPBC referrals
EPBC = "https://gis.environment.gov.au/gispubmap/rest/services/ogc_services/EPBC_Referrals/MapServer/0"
meta = json.loads(get("epbc_layer.json", EPBC + "?f=json"))
cnt = json.loads(get("epbc_count.json", EPBC + "/query?where=1%3D1&returnCountOnly=true&f=json"))
feats = json.loads(get("epbc_all.json", EPBC + "/query?where=1%3D1&outFields=*&returnGeometry=false&f=json", timeout=600))
fa = [f["attributes"] for f in feats["features"]]
yrs = collections.Counter(int(f["YEAR"]) for f in fa if f["YEAR"])
out["epbc_referrals"] = {
    "fields": [f["name"] for f in meta["fields"]], "max_record_count": meta.get("maxRecordCount"),
    "count": cnt.get("count"), "fetched": len(fa), "exceeded_transfer_limit": feats.get("exceededTransferLimit"),
    "distinct_reference_number": len({f["REFERENCE_NUMBER"] for f in fa}),
    "reference_number_form_yyyy_n": sum(1 for f in fa if re.fullmatch(r"\d{4}/\d+", f["REFERENCE_NUMBER"] or "")),
    "year_range": [min(yrs), max(yrs)], "by_year_recent": {y: yrs[y] for y in range(2018, 2027)},
    "referral_decision": dict(collections.Counter(str(f["REFERRAL_DECISION"]) for f in fa).most_common(8)),
    "stage": dict(collections.Counter(str(f["STAGE_NAME"]) for f in fa).most_common(8)),
    "category_top": dict(collections.Counter(str(f["CATEGORY"]) for f in fa).most_common(8)),
    "jurisdiction": dict(collections.Counter(str(f["PRIMARY_JURISDICTION"]) for f in fa).most_common(12)),
    "referral_url_values": dict(collections.Counter(f["REFERRAL_URL"] for f in fa).most_common(3)),
    "copyright_text": json.loads(get("epbc_service.json", EPBC.rsplit("/", 1)[0] + "?f=json")).get("copyrightText"),
}
pkg = json.loads(get("datagovau_referrals.json", "https://data.gov.au/data/api/3/action/package_show?id=referrals-spatial-database"))["result"]
out["epbc_referrals"]["data_gov_au"] = {"license_title": pkg.get("license_title"), "metadata_modified": pkg.get("metadata_modified")}

# ---------------------------------------------------------------- Permitting Dashboard reachability
out["permitting_dashboard"] = {u: status(u) for u in ("https://www.permits.performance.gov/", "https://www.permits.performance.gov/projects")}

# ---------------------------------------------------------------- terms
out["terms"] = {
    "epa_data_license": termslib.check("t_epa_license.html", "https://edg.epa.gov/EPA_Data_License.html",
                                       ["Unless otherwise specified, all data produced by the U.S EPA is by default in the public domain and is not subject to domestic copyright protection"]),
    "federal_register": termslib.check("t_fr_understanding.html", "https://www.federalregister.gov/reader-aids/using-federalregister-gov/understanding-the-federal-register",
                                       ["programmatic access to these sites is limited to access to our extensive developer APIs"]),
    "govinfo": termslib.check("t_govinfo_policies.html", "https://www.govinfo.gov/about/policies",
                              ["Copyright protection under this title is not available for any work of the United States Government"]),
    "ogl_canada": termslib.check("t_ogl.html", "https://open.canada.ca/en/open-government-licence-canada",
                                 ["The Information Provider grants you a worldwide, royalty-free, perpetual, non-exclusive licence to use the Information, including for commercial purposes, subject to the terms below."]),
    "canada_terms": termslib.check("t_canada_terms.html", "https://www.canada.ca/en/transparency/terms.html",
                                   ["Unless otherwise specified, you may not reproduce materials on this site, in whole or in part, for the purposes of commercial redistribution without prior written permission from the copyright administrator."]),
    "epbc_license": termslib.check("t_epbc_pkg.json", "https://data.gov.au/data/api/3/action/package_show?id=referrals-spatial-database",
                                   ["Creative Commons Attribution 4.0 International"]),
}
write(__file__, out)
