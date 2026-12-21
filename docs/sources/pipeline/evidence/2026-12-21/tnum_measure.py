"""Round 45 (2026-12-21) scout: telephone-numbering-allocations (prefix tnum). Stdlib only, plus the
poppler `pdftotext` binary for the NANPA planning letters and the CNAC terms PDF.

Measures the members of the data type "one block of telephone numbers allocated in a national numbering plan":
  - NANPA CO code assignment records (US and territories, tab-delimited, all states utilised codes)
  - NANPA planning letters (prose PDFs: new area codes, overlays, test NPA-NXX codes with exchange area and carrier)
  - CNAC CO code status (Canada, CSV of every NPA-NXX)
  - NAD New Zealand Number Register (CSV export per service category)
  - ITU-T national numbering plan communications (Word/PDF prose; terms read)
  - ARCEP MAJNUM.csv (France; terms read)
  - Ofcom numbering data and ACMA (status only)
and the joins between them. Run with SCOUT_CACHE set to reuse bodies on a re-run the same day.
"""
import collections, csv, html, io, json, os, re, subprocess, sys, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as s  # noqa: E402
import termslib  # noqa: E402

out = {"round": "2026-12-21", "dataset": "telephone-numbering-allocations", "members": {}, "joins": {}, "parked": {}}


def text_of(markup):
    return termslib.visible(markup)


def pdftext(body):
    return subprocess.run(["pdftotext", "-layout", "-", "-"], input=body, capture_output=True).stdout.decode("utf-8", "replace")


def norm_company(name):
    n = name.upper()
    n = re.sub(r"\bD/?B/?A\b.*", "", n)  # keep the legal name before any trade name
    n = re.sub(r"[^A-Z0-9 ]", " ", n)
    stop = {"INC", "LLC", "LTD", "LP", "CORP", "CORPORATION", "CO", "COMPANY", "THE", "OF", "AND", "CANADA", "LIMITED", "LTEE", "ULC", "PARTNERSHIP", "INCORPORATED", "COMMUNICATIONS", "TELECOM", "WIRELESS", "TELEPHONE", "S", "A", "L", "P"}
    return {t for t in n.split() if t not in stop and len(t) > 1}


# ---------------------------------------------------------------- NANPA CO code assignment records
nanpa_page = s.get("nanpa_cocodes_assign.html", "https://www.nanpa.com/reports/co-code-reports/cocodes_assign").decode("utf-8", "replace")
nanpa_vis = text_of(nanpa_page)
zbody = s.get("nanpa_all.zip", "https://reports.nanpa.com/public/CoCodeAssignment_Utilized_AllStates_Public.zip")
zf = zipfile.ZipFile(io.BytesIO(zbody))
info = zf.infolist()[0]
lines = zf.read(info.filename).decode("latin1").splitlines()
header = [h.strip() for h in lines[0].split("\t")]
nanpa = []
for line in lines[1:]:
    if not line.strip():
        continue
    c = [x.strip().strip('"').strip() for x in line.split("\t")]
    nanpa.append(dict(zip(["state", "npanxx", "ocn", "company", "ratecenter", "effective", "use", "assigned", "initial_growth", "pooled", "in_service"], c)))
by_npanxx = {r["npanxx"]: r for r in nanpa}
assigned = [r for r in nanpa if r["use"] == "AS"]
dates = sorted(f"{d[6:]}-{d[:2]}-{d[3:5]}" for d in (r["assigned"] for r in assigned) if re.match(r"\d\d/\d\d/\d{4}$", d))
nanpa_ocns = collections.defaultdict(set)
for r in assigned:
    nanpa_ocns[r["ocn"]].add(r["company"])
companies = collections.Counter(r["company"] for r in assigned)
corp = re.compile(r"\b(INC|LLC|L\.L\.C|LTD|LP|L\.P|CORP|CORPORATION|CO|COMPANY|COOP|COOPERATIVE|ASSOCIATION|AUTHORITY|PARTNERSHIP|DBA|D/B/A|TELEPHONE|TEL|COMMUNICATIONS|WIRELESS|NETWORKS?|SERVICES|SYSTEMS|TELECOM|PLLC|CITY|COUNTY|DEPARTMENT|BOARD|UTILITIES|HOLDINGS|GROUP|SOLUTIONS|BROADBAND|CELLULAR|MOBILE|FIBER|CABLE|VOICE|DIGITAL|TECHNOLOGIES|TECHNOLOGY|ENTERPRISES|MULTIPLE OCN LISTING|CO-OP|PCS|TELCO|LEC|CLEC|INTERNET|AT&T|VERIZON|T-MOBILE|BELL|TELEPHONE CO)\b", re.I)
no_corp_token = sorted(c for c in companies if not corp.search(c))
out["members"]["tnum-nanpa-co-code-assignments"] = {
    "file": info.filename, "file_timestamp_in_zip": "%04d-%02d-%02d %02d:%02d" % info.date_time[:5], "header": header,
    "rows": len(nanpa), "use_counts": dict(collections.Counter(r["use"] for r in nanpa)),
    "in_service_counts": dict(collections.Counter(r["in_service"] for r in nanpa)),
    "pooled_counts": dict(collections.Counter(r["pooled"] for r in nanpa)),
    "states_and_territories": len({r["state"] for r in nanpa}), "npas": len({r["npanxx"][:3] for r in nanpa}),
    "assigned_rows": len(assigned), "assigned_with_assign_date": len(dates), "assign_date_min": dates[0] if dates else None, "assign_date_max": dates[-1] if dates else None,
    "assigned_in_2026": sum(1 for d in dates if d.startswith("2026")),
    "distinct_ocns_assigned": len(nanpa_ocns), "distinct_company_names_assigned": len(companies),
    "rows_with_effective_date": sum(1 for r in nanpa if r["effective"]),
    "top_companies": companies.most_common(8),
    "company_names_without_corporate_token": {"count": len(no_corp_token), "names": no_corp_token[:40]},
    "page_note": nanpa_vis[nanpa_vis.find("Note that these files"):nanpa_vis.find("Note that these files") + 400],
    "sample_rows": [by_npanxx[k] for k in ["212-555", "212-736", "907-201", "684-258", "340-712"] if k in by_npanxx],
}

# ---------------------------------------------------------------- NANPA planning letters
pl_page = s.get("nanpa_planning_letters.html", "https://www.nanpa.com/npa-relief/planning-letters").decode("utf-8", "replace")
pl_rows = []
for tr in re.findall(r"<tr.*?</tr>", pl_page, flags=re.S):
    cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip() for c in re.findall(r"<td.*?</td>", tr, flags=re.S)]
    link = re.search(r'href="([^"]*planning_letters/[^"]+\.pdf)"', tr)
    if len(cells) >= 3 and link:
        pl_rows.append({"date": cells[0], "number": cells[1], "subject": cells[2], "url": "https://www.nanpa.com" + link.group(1) if link.group(1).startswith("/") else link.group(1)})
CA_PROV = {"Alberta": "AB", "British Columbia": "BC", "Manitoba": "MB", "New Brunswick": "NB", "Newfoundland": "NL", "Nova Scotia": "NS", "Prince Edward Island": "PE", "Ontario": "ON", "Québec": "QC", "Quebec": "QC", "Saskatchewan": "SK", "Northwest Territories": "NT", "Yukon": "YT", "Nunavut": "NU"}
test_re = re.compile(r"^\s*(\d{3})[- ](\d{3})(?:[- ](?:\d{4}|[A-Z]{4}))?\s{2,}(\S.*?)\s{2,}(\S.*?)\s*$")
letters = []
for row in pl_rows:
    name = "pl_" + row["url"].rsplit("/", 1)[1]
    body, err = s.try_get(name, row["url"])
    rec = dict(row)
    if body is None:
        rec["error"] = err
        letters.append(rec)
        continue
    t = pdftext(body)
    frm = re.search(r"From:\s*(.+)", t)
    # Letters without a From line are NANPA's own; the Canadian letters since 2022 name the Canadian Numbering Administrator.
    rec["from"] = frm.group(1).strip() if frm else ("(no text layer)" if len(t.strip()) < 200 else "(no From line: NANPA)")
    rec["chars"] = len(t)
    rec["names_contacts"] = bool(re.search(r"SERVICE PROVIDER CONTACTS|E-MAIL", t))
    rec["prose_test_numbers"] = sorted(set(re.findall(r"(?i)test number[^.]{0,120}?\b(\d{3}-\d{3}-\d{4})\b", re.sub(r"\s+", " ", t))))
    rec["province"] = sorted({v for k, v in CA_PROV.items() if k in row["subject"]})
    tests = []
    for ln in t.splitlines():
        m = test_re.match(ln)
        if m and not re.match(r"(?i)test number", ln.strip()):
            a, c = m.group(3).strip(), m.group(4).strip()
            if re.search(r"(?i)\b(telus|bell|rogers|videotron|vidéotron|sasktel|eastlink|freedom|mobility)\b", a) and not re.search(r"(?i)\b(telus|bell|rogers|videotron|vidéotron|sasktel|eastlink|freedom|mobility)\b", c):
                a, c = c, a  # PL-612 prints the carrier before the exchange area
            tests.append({"npanxx": f"{m.group(1)}-{m.group(2)}", "area": a, "carrier": c})
    rec["test_codes"] = tests
    letters.append(rec)
fetched_letters = [l for l in letters if "chars" in l]
cna_letters = [l for l in fetched_letters if l.get("from") and "Canadian Numbering" in l["from"]]
out["members"]["tnum-nanpa-planning-letters"] = {
    "listed": len(pl_rows), "fetched": len(fetched_letters), "errors": [l for l in letters if "error" in l],
    "date_range_listed": [pl_rows[-1]["date"], pl_rows[0]["date"]] if pl_rows else None,
    "from_counts": dict(collections.Counter(str(l.get("from")) for l in fetched_letters)),
    "letters_with_canadian_province": len([l for l in fetched_letters if l["province"]]),
    "letters_with_test_code_table": len([l for l in fetched_letters if l["test_codes"]]),
    "letters_without_text_layer": [l["number"] for l in fetched_letters if l["from"] == "(no text layer)"],
    "letters_with_contact_list": len([l for l in fetched_letters if l["names_contacts"]]),
    "letters_with_prose_test_number": len([l for l in fetched_letters if l["prose_test_numbers"]]),
    "test_codes_total": sum(len(l["test_codes"]) for l in fetched_letters),
    "chars_total": sum(l["chars"] for l in fetched_letters), "chars_max": max((l["chars"] for l in fetched_letters), default=0),
    "subject_kinds": dict(collections.Counter(("overlay" if "overlay" in l["subject"].lower() else "non-geographic" if "non-geographic" in l["subject"].lower() else "split" if "split" in l["subject"].lower() else "other") for l in pl_rows)),
    "letters": [{k: l.get(k) for k in ("number", "date", "subject", "from", "province", "test_codes", "prose_test_numbers", "url")} for l in letters],
}

# ---------------------------------------------------------------- CNAC CO code status
cnac_page = s.get("cnac_co_code_status.html", "https://www.cnac.ca/co_codes/co_code_status.htm").decode("utf-8", "replace")
cz = zipfile.ZipFile(io.BytesIO(s.get("cnac_all.zip", "https://www.cnac.ca/data/COCodeStatus_ALL.zip")))
cinfo = cz.infolist()[0]
creader = list(csv.reader(io.StringIO(cz.read(cinfo.filename).decode("utf-8-sig", "replace"))))
cheader, cdate = creader[0], creader[1][-1]
cnac = [dict(zip(["npa", "nxx", "status", "pooled", "exchange", "province", "company", "ocn", "assigned", "remarks"], r)) for r in creader[2:] if len(r) >= 9]
cnac_by = {f"{r['npa']}-{r['nxx']}": r for r in cnac}
cin = [r for r in cnac if r["company"]]
cdates = sorted(r["assigned"] for r in cin if re.match(r"\d{4}-\d\d-\d\d$", r["assigned"]))
cnac_ocns = collections.defaultdict(set)
for r in cin:
    cnac_ocns[r["ocn"]].add(r["company"])
out["members"]["tnum-cnac-co-code-status"] = {
    "file": cinfo.filename, "data_date": cdate, "header": cheader, "rows": len(cnac), "npas": len({r["npa"] for r in cnac}),
    "status_counts": dict(collections.Counter(r["status"] for r in cnac)), "province_counts": dict(collections.Counter(r["province"] for r in cin)),
    "rows_with_company": len(cin), "distinct_ocns": len(cnac_ocns), "distinct_companies": len({r["company"] for r in cin}),
    "assigned_date_min": cdates[0] if cdates else None, "assigned_date_max": cdates[-1] if cdates else None,
    "assigned_in_2026": sum(1 for d in cdates if d.startswith("2026")),
    "rows_with_remarks": sum(1 for r in cnac if r["remarks"]), "remarks_top": collections.Counter(r["remarks"] for r in cnac if r["remarks"]).most_common(8),
    "wireless_company_rows": sum(1 for r in cin if "wireless" in r["company"].lower() or "mobility" in r["company"].lower()),
    "per_npa_csv_links_on_page": len(set(re.findall(r"COCodeStatus_NPA\d{3}\.csv", cnac_page))),
    "sample_rows": [cnac_by[k] for k in ["204-201", "416-555", "568-410", "403-555"] if k in cnac_by],
}

# ---------------------------------------------------------------- NANPA NPA database (area codes)
npa_raw = s.get("nanpa_npa_report.csv", "https://reports.nanpa.com/public/npa_report.csv").decode("latin1")
npa_lines = list(csv.reader(io.StringIO(npa_raw)))
npa_file_date = npa_lines[0][1] if len(npa_lines[0]) > 1 else None
npa_db = [dict(zip(npa_lines[1], r)) for r in npa_lines[2:] if r and r[0].strip()]
npa_by = {r["NPA_ID"]: r for r in npa_db}
in_service = [r for r in npa_db if r["IN_SERVICE"] == "Y"]
out["members"]["tnum-nanpa-npa-database"] = {
    "file_date": npa_file_date, "columns": npa_lines[1], "rows": len(npa_db), "assigned": sum(1 for r in npa_db if r["ASSIGNED"] == "Yes"),
    "in_service": len(in_service), "use_counts": dict(collections.Counter(r["USE"] for r in npa_db if r["ASSIGNED"] == "Yes")),
    "type_of_code_counts": dict(collections.Counter(r["type_of_code"] for r in npa_db)),
    "country_counts_in_service": dict(collections.Counter(r["COUNTRY"] for r in in_service)),
    "planned_not_in_service": sorted(r["NPA_ID"] for r in npa_db if r["ASSIGNED"] == "Yes" and r["IN_SERVICE"] != "Y"),
    "rows_citing_planning_letters": sum(1 for r in npa_db if r["PLANNING_LETTERS"].strip()),
    "rows_with_overlay_complex": sum(1 for r in npa_db if r["OVERLAY_COMPLEX"].strip()),
    "rows_with_notes": sum(1 for r in npa_db if r["NOTES"].strip()),
    "sample_rows": [{k: npa_by[n][k] for k in ("NPA_ID", "type_of_code", "USE", "LOCATION", "COUNTRY", "IN_SERVICE_DT", "PLANNING_LETTERS", "OVERLAY_COMPLEX", "SERVICE")} for n in ("212", "568", "535", "684", "340") if n in npa_by],
}

# ---------------------------------------------------------------- NAD New Zealand Number Register
nad_page = s.get("nad_number_register.html", "https://www.nad.org.nz/number-register").decode("utf-8", "replace")
cat_ids = sorted({int(x) for x in re.findall(r"export\?ServiceCategoryID=(\d+)", nad_page)})
nad = []
nad_cats = {}
for cid in cat_ids:
    body, err = s.try_get(f"nad_cat{cid}.csv", f"https://www.nad.org.nz/number-register/export?ServiceCategoryID={cid}")
    if body is None:
        nad_cats[cid] = err
        continue
    rows = list(csv.DictReader(io.StringIO(body.decode("utf-8-sig", "replace"))))
    nad_cats[cid] = len(rows)
    for r in rows:
        r["category_id"] = cid
        nad.append(r)
labels = dict(re.findall(r"ServiceCategoryID=(\d+)\">\s*([^<]{2,20}?)\s*<", nad_page))
nad_assigned = [r for r in nad if r.get("status") not in ("spare", "")]
out["members"]["tnum-nad-nz-number-register"] = {
    "category_ids": cat_ids, "rows_per_category": nad_cats, "category_labels": labels, "rows": len(nad),
    "columns": list(nad[0].keys()) if nad else [], "status_counts": dict(collections.Counter(r.get("status") for r in nad)),
    "applicants": dict(collections.Counter(r.get("applicant_name") for r in nad_assigned).most_common(30)),
    "rows_with_date": sum(1 for r in nad if r.get("date")), "date_min": min((r["date"] for r in nad if r.get("date")), default=None), "date_max": max((r["date"] for r in nad if r.get("date")), default=None),
    "rows_with_lica": sum(1 for r in nad if r.get("lica")),
    "sample_rows": nad_assigned[:3] + [r for r in nad_assigned if r.get("servicecategory_code") not in ("1",)][:4],
}

# ---------------------------------------------------------------- ITU-T national numbering plans (prose; RED by terms)
itu_docs = {}
for key, url in [("as", "https://www.itu.int/dms_pub/itu-t/oth/02/02/T02020000040001MSWE.doc"), ("vi", "https://www.itu.int/dms_pub/itu-t/oth/02/02/T02020000DF0001MSWE.doc"),
                 ("gu", "https://www.itu.int/dms_pub/itu-t/oth/02/02/T02020000590001MSWE.doc")]:
    b = s.get(f"itu_{key}.doc", url)
    itu_docs[key] = re.sub(r"[^\x20-\x7e\n\t]+", " ", b.decode("latin1"))
nzb = s.get("itu_nz.docx", "https://www.itu.int/dms_pub/itu-t/oth/02/02/T02020000990003MSWE.docx")
nzxml = zipfile.ZipFile(io.BytesIO(nzb)).read("word/document.xml").decode("utf-8")
nzrows = []
for tr in re.findall(r"<w:tr[ >].*?</w:tr>", nzxml, flags=re.S):
    cells = [html.unescape("".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", tc))).strip() for tc in re.findall(r"<w:tc>.*?</w:tc>", tr, flags=re.S)]
    if cells and re.fullmatch(r"\d{2,3}", cells[0]):
        nzrows.append({"ndc": cells[0], "max": cells[1], "min": cells[2], "usage": cells[3] if len(cells) > 3 else "", "info": cells[4] if len(cells) > 4 else ""})
itu_list = s.get("itu_nnp_index.html", "https://www.itu.int/oth/T0202.aspx?parent=T0202").decode("utf-8", "replace")
countries = re.findall(r"parent=T0202[0-9A-F]{6}\"[^>]*>", itu_list)
as_rows = re.findall(r"(\d{3}) ([A-Z][A-Za-z /]+?) (ASTCA|Blue Sky)", itu_docs["as"])
vi_rows = re.findall(r"\+1 340 (\d{3}) XXXX", itu_docs["vi"])
itu_terms = termslib.check("itu_terms.html", "https://www.itu.int/en/about/Pages/terms-of-use.aspx",
                           ["ITU grants you permission to download, copy and use content for personal, educational, or non-commercial purposes provided that you acknowledge the source and maintain all copyright and other proprietary notices.",
                            "You may not modify, reproduce, distribute, sell, transmit, create derivative works or use the content for any commercial purpose without obtaining prior written permission from ITU."])
out["parked"]["tnum-itu-national-numbering-plans"] = {
    "index_country_links": len(set(countries)), "american_samoa_nxx_rows": as_rows, "usvi_nxx": vi_rows,
    "guam_doc_names_a_contact_person": "Mr. Carl P. Leon Guerrero" in itu_docs["gu"],
    "nz_2025_plan_rows": len(nzrows), "nz_usage_counts": dict(collections.Counter(r["usage"].strip() for r in nzrows)), "nz_rows": nzrows, "terms": itu_terms,
}

# ---------------------------------------------------------------- ARCEP MAJNUM (RED by site terms)
maj = s.get("arcep_majnum.csv", "https://extranet.arcep.fr/uploads/MAJNUM.csv").decode("latin1")
mrows = list(csv.DictReader(io.StringIO(maj), delimiter=";"))
mdates = sorted(f"{d[6:]}-{d[3:5]}-{d[:2]}" for d in (r.get("Date_Attribution", "") for r in mrows) if re.match(r"\d\d/\d\d/\d{4}$", d))
arcep_terms = termslib.check("arcep_mentions_legales.html", "https://www.arcep.fr/mentions-legales.html",
                             ["Les informations présentées sur ce site sont des données publiques qui ne peuvent être utilisées à des fins commerciales ou publicitaires."])
out["parked"]["tnum-arcep-majnum"] = {
    "rows": len(mrows), "columns": list(mrows[0].keys()) if mrows else [], "operators": len({r["Mnémo"] for r in mrows}),
    "territories": dict(collections.Counter(r["Territoire"] for r in mrows)), "first_digit_counts": dict(collections.Counter(r["Tranche_Debut"][:2] for r in mrows)),
    "date_min": mdates[0] if mdates else None, "date_max": mdates[-1] if mdates else None, "terms": arcep_terms,
}
dg_body, dg_err = s.try_get("datagouv_search.json", "https://www.data.gouv.fr/api/1/datasets/?q=MAJNUM", timeout=60)
out["parked"]["tnum-arcep-majnum"]["data_gouv_fr_listing"] = dg_err or "reached"

# ---------------------------------------------------------------- Ofcom, ACMA (status only)
out["parked"]["tnum-ofcom-numbering-data"] = {"status": s.status("https://www.ofcom.org.uk/phones-and-broadband/phone-numbers/numbering-data")}
acma_body, acma_err = s.try_get("acma_numbering.html", "https://www.acma.gov.au/numbering-plan-and-number-allocation", timeout=60)
out["parked"]["tnum-acma-numbering"] = {"result": acma_err or f"{len(acma_body)} bytes"}

# ---------------------------------------------------------------- Terms of the members
cnac_terms_text = re.sub(r"\s+", " ", pdftext(s.get("cnac_terms.pdf", "https://www.cnac.ca/CNAC_Website_Terms_of_Use.pdf")))
nad_terms_page = text_of(s.get("nad_terms.html", "https://www.nad.org.nz/terms-and-conditions").decode("utf-8", "replace"))
out["terms"] = {
    "cnac": {"url": "https://www.cnac.ca/CNAC_Website_Terms_of_Use.pdf", "version_line": re.search(r"\(Version[^)]*\)", cnac_terms_text).group(0),
             "mentions_reproduction_or_licence": bool(re.search(r"reproduc|licen[cs]e to|copyright in the|may not copy", cnac_terms_text, re.I)),
             "quote_present": "You agree to use our website for legitimate purposes and not for any illegal or unauthorized purpose" in cnac_terms_text},
    "nad": {"url": "https://www.nad.org.nz/terms-and-conditions", "page_is_privacy_statement": nad_terms_page.count("Privacy Statement") > 0,
            "footer_quote_present": "NAD © 2020 Number Administration Deed. All rights reserved" in text_of(nad_page),
            "mentions_reuse": bool(re.search(r"reuse|re-use|reproduc|commercial", nad_terms_page, re.I))},
    "nanpa": {"footer_links": sorted(set(re.findall(r'href="(/(?:privacy_policy|neutrality|about|sitemap|terms[^"]*))"', nanpa_page))),
              "has_terms_link": bool(re.search(r'href="[^"]*terms', nanpa_page, re.I)),
              "privacy_policy_mentions_reuse": None},
}
priv = text_of(s.get("nanpa_privacy.html", "https://www.nanpa.com/privacy_policy").decode("utf-8", "replace"))
out["terms"]["nanpa"]["privacy_policy_mentions_reuse"] = bool(re.search(r"copyright|reproduc|commercial use|reuse", priv, re.I))

# ---------------------------------------------------------------- Joins
# A. OCN (NECA/iconectiv company code) cited in both NANPA and CNAC: measured, no overlap expected across the border.
shared = sorted(o for o in cnac_ocns if o in nanpa_ocns and o not in ("", "MULT"))
out["joins"]["ocn_cnac_nanpa"] = {"cnac_ocns": len(cnac_ocns), "nanpa_ocns": len(nanpa_ocns), "shared": len(shared), "shared_ocns": shared}

# A2. NANPA NPA database (NPA_ID + LOCATION, Canadian rows) against CNAC CO code rows (NPA + Province).
PROV_NAME = {"ALBERTA": "AB", "BRITISH COLUMBIA": "BC", "MANITOBA": "MB", "NEW BRUNSWICK": "NB", "NEWFOUNDLAND": "NL", "NEWFOUNDLAND AND LABRADOR": "NL", "NOVA SCOTIA": "NS",
             "PRINCE EDWARD ISLAND": "PE", "ONTARIO": "ON", "QUEBEC": "QC", "SASKATCHEWAN": "SK", "NORTHWEST TERRITORIES": "NT", "YUKON": "YT", "NUNAVUT": "NU",
             "NOVA SCOTIA/PRINCE EDWARD ISLAND": "NS PE", "NOVA SCOTIA - PRINCE EDWARD ISLAND": "NS PE", "NORTHWEST TERRITORIES, YUKON & NUNAVUT": "NT YT NU", "YUKON, NW TERR. & NUNAVUT": "NT YT NU"}
cnac_npa_prov = collections.defaultdict(collections.Counter)
for r in cin:
    cnac_npa_prov[r["npa"]][r["province"]] += 1
a2 = []
for r in npa_db:
    if r["COUNTRY"].upper() != "CANADA" or r["ASSIGNED"] != "Yes" or r["USE"] != "G":
        continue
    loc = r["LOCATION"].upper().strip()
    provs = set((PROV_NAME.get(loc) or "").split()) or {v for k, v in PROV_NAME.items() if k in loc and " " not in v}
    c = cnac_npa_prov.get(r["NPA_ID"], collections.Counter())
    a2.append({"npa": r["NPA_ID"], "nanpa_location": r["LOCATION"], "nanpa_in_service": r["IN_SERVICE"], "nanpa_in_service_dt": r["IN_SERVICE_DT"], "nanpa_overlay_complex": r["OVERLAY_COMPLEX"],
               "nanpa_provinces": sorted(provs), "cnac_codes_with_company": sum(c.values()), "cnac_provinces": dict(c), "match": bool(provs & set(c)), "in_cnac_file": r["NPA_ID"] in {x["npa"] for x in cnac}})
ins = [x for x in a2 if x["nanpa_in_service"] == "Y"]
out["joins"]["nanpa_npa_database_cnac"] = {"canadian_geographic_npas": len(a2), "in_service": len(ins), "in_service_matched": sum(1 for x in ins if x["match"]),
                                           "planned_in_cnac_file": f"{sum(1 for x in a2 if x['nanpa_in_service'] != 'Y' and x['in_cnac_file'])}/{sum(1 for x in a2 if x['nanpa_in_service'] != 'Y')}",
                                           "cnac_npas_not_in_nanpa_canadian_list": sorted({x["npa"] for x in cnac} - {x["npa"] for x in a2}), "items": a2}

# A3. NANPA NPA database PLANNING_LETTERS (cited planning letter numbers) against the planning-letter list.
listed = {re.sub(r"\D", "", l["number"]) for l in pl_rows}
cites = []
for r in npa_db:
    for n in re.findall(r"\d+", r["PLANNING_LETTERS"]):
        cites.append((r["NPA_ID"], n))
recent = [c for c in cites if int(c[1]) >= min(int(x) for x in listed)]
out["joins"]["nanpa_npa_database_planning_letters"] = {"citations": len(cites), "citations_in_listed_range": len(recent), "resolved": sum(1 for c in recent if c[1] in listed),
                                                       "unresolved": [c for c in recent if c[1] not in listed][:20]}

# A4. NANPA CO codes (NPA of NPA-NXX + State) against the NPA database (NPA_ID + LOCATION) — same publisher.
co_npa_state = collections.defaultdict(collections.Counter)
for r in assigned:
    co_npa_state[r["npanxx"][:3]][r["state"]] += 1
a4 = [{"npa": n, "co_states": dict(c), "npa_db_location": npa_by[n]["LOCATION"] if n in npa_by else None} for n, c in sorted(co_npa_state.items())]
out["joins"]["nanpa_co_npa_database_same_publisher"] = {"co_npas": len(a4), "in_npa_db": sum(1 for x in a4 if x["npa_db_location"] is not None),
                                                        "state_equal": sum(1 for x in a4 if x["npa_db_location"] in x["co_states"]), "not_equal": [x for x in a4 if x["npa_db_location"] not in x["co_states"]][:30]}

# B. Planning-letter test codes (NPA-NXX + exchange area + carrier) against the CO code registers.
def area_match(a, b):
    import unicodedata
    a, b = (re.sub(r"[^A-Z]", "", unicodedata.normalize("NFKD", x).encode("ascii", "ignore").decode().upper()) for x in (a, b))
    return bool(a) and bool(b) and (a.startswith(b[:8]) or b.startswith(a[:8]))


pl_ca, pl_us = [], []
for l in fetched_letters:
    for t in l["test_codes"]:
        if t["npanxx"] in cnac_by or l["province"]:
            r = cnac_by.get(t["npanxx"])
            pl_ca.append({"letter": l["number"], **t, "cnac": {k: r[k] for k in ("status", "exchange", "province", "company", "ocn", "assigned")} if r else None,
                          "carrier_token_overlap": bool(r and norm_company(t["carrier"]) & norm_company(r["company"])), "area_match": bool(r and area_match(t["area"], r["exchange"]))})
        else:
            r = by_npanxx.get(t["npanxx"])
            pl_us.append({"letter": l["number"], **t, "nanpa": {k: r[k] for k in ("state", "company", "ocn", "ratecenter", "assigned", "use")} if r else None,
                          "carrier_token_overlap": bool(r and norm_company(t["carrier"]) & norm_company(r["company"]))})
for l in fetched_letters:
    if l["province"]:
        continue
    for num in l["prose_test_numbers"]:
        r = by_npanxx.get(num[:7])
        pl_us.append({"letter": l["number"], "npanxx": num[:7], "test_number": num, "area": None, "carrier": None,
                      "nanpa": {k: r[k] for k in ("state", "company", "ocn", "ratecenter", "assigned", "use")} if r else None, "carrier_token_overlap": False,
                      "npa_db": {k: npa_by[num[:3]][k] for k in ("LOCATION", "IN_SERVICE", "IN_SERVICE_DT")} if num[:3] in npa_by else None})
out["joins"]["planning_letter_test_codes_cnac"] = {"test_codes": len(pl_ca), "in_cnac": sum(1 for x in pl_ca if x["cnac"]),
                                                   "in_cnac_with_company": sum(1 for x in pl_ca if x["cnac"] and x["cnac"]["company"]),
                                                   "carrier_token_overlap": sum(1 for x in pl_ca if x["carrier_token_overlap"]), "area_match": sum(1 for x in pl_ca if x["area_match"]), "items": pl_ca}
out["joins"]["planning_letter_test_codes_nanpa_same_publisher"] = {"test_codes": len(pl_us), "in_nanpa": sum(1 for x in pl_us if x["nanpa"]),
                                                                   "carrier_token_overlap": sum(1 for x in pl_us if x["carrier_token_overlap"]), "items": pl_us[:60]}

# C. Planning-letter overlays (new NPA + overlaid NPAs + province) against CNAC NPAs and provinces.
npa_prov = collections.defaultdict(set)
for r in cin:
    npa_prov[r["npa"]].add(r["province"])
ov = []
for l in fetched_letters:
    if not l["province"]:
        continue
    m = re.search(r"NPA (\d{3}) to Overlay(?: NPA)? ([\d/ ]+)", l["subject"])
    if not m:
        continue
    for npa in [m.group(1)] + re.findall(r"\d{3}", m.group(2)):
        ov.append({"letter": l["number"], "npa": npa, "role": "new" if npa == m.group(1) else "overlaid", "letter_provinces": l["province"],
                   "cnac_provinces": sorted(npa_prov.get(npa, [])), "match": bool(set(l["province"]) & npa_prov.get(npa, set()))})
out["joins"]["planning_letter_overlay_npa_cnac"] = {"npas": len(ov), "matched": sum(1 for x in ov if x["match"]),
                                                    "overlaid_matched": f"{sum(1 for x in ov if x['match'] and x['role'] == 'overlaid')}/{sum(1 for x in ov if x['role'] == 'overlaid')}",
                                                    "new_matched": f"{sum(1 for x in ov if x['match'] and x['role'] == 'new')}/{sum(1 for x in ov if x['role'] == 'new')}", "items": ov}

# D. ITU American Samoa / USVI NXX lists against NANPA (ITU is RED: evidence only).
d_items = []
for nxx, loc, op in as_rows:
    r = by_npanxx.get(f"684-{nxx}")
    d_items.append({"npanxx": f"684-{nxx}", "itu_locality": loc.strip(), "itu_operator": op, "nanpa": {k: r[k] for k in ("company", "ocn", "ratecenter", "use")} if r else None})
for nxx in vi_rows:
    r = by_npanxx.get(f"340-{nxx}")
    d_items.append({"npanxx": f"340-{nxx}", "itu_operator": "Virgin Islands Telephone Corporation", "nanpa": {k: r[k] for k in ("company", "ocn", "ratecenter", "use")} if r else None})
out["joins"]["itu_nxx_nanpa_evidence_only"] = {"codes": len(d_items), "assigned_in_nanpa": sum(1 for x in d_items if x["nanpa"] and x["nanpa"]["use"] == "AS"), "items": d_items}

# E. ITU NZ dialling plan (NDC, usage) against NAD register blocks (ITU is RED: evidence only).
itu_ndc = {r["ndc"]: (r["usage"] + " " + r["info"]).strip() for r in nzrows}
kind_of_cat = {"02": "mobile", "03": "geographic", "04": "geographic", "06": "geographic", "07": "geographic", "09": "geographic"}
e_items, e_counter = [], collections.Counter()
for r in nad_assigned:
    cat = r.get("servicecategory_code", "")
    if cat not in kind_of_cat or not r.get("code"):
        continue
    digits = cat[1] + re.sub(r"\D", "", r["code"])
    ndc = next((d for d in (digits[:3], digits[:2]) if d in itu_ndc), None)
    usage = itu_ndc.get(ndc, "")
    ok = ndc is not None and (("Mobile" in usage or "mobile" in usage) if kind_of_cat[cat] == "mobile" else "Geographic" in usage)
    e_counter[(cat, "consistent" if ok else ("no NDC in ITU table" if ndc is None else "type differs"))] += 1
    if len(e_items) < 400 and (not ok or len(e_items) < 30):
        e_items.append({"nad_category": cat, "nad_code": r["code"], "applicant": r.get("applicant_name"), "lica": r.get("lica"), "itu_ndc": ndc, "itu_usage": usage, "consistent": ok})
out["joins"]["itu_nz_ndc_nad_evidence_only"] = {"itu_ndcs": len(nzrows), "nad_blocks_checked": sum(e_counter.values()),
                                               "by_category": {f"{k[0]}|{k[1]}": v for k, v in sorted(e_counter.items())}, "items": e_items[:60]}

s.write(__file__, out)
