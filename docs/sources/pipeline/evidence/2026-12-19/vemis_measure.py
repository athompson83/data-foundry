"""Round 43 (2026-12-19) scout: vehicle-emissions-certifications.

Members measured: US EPA annual certification data (light-duty vehicle models, heavy-duty engines), CARB executive-order
summary workbooks (light-duty test groups and models, heavy-duty and off-road CI engine families), CARB light-duty
executive-order PDFs (free text; a seeded sample of the ZEV orders, the only ones whose PDF links the workbook lists),
fueleconomy.gov (vehicles.csv / emissions.csv) and the EEA CO2 monitoring data for cars.

Joins: the EPA test group / engine family name (a 12-character identifier EPA assigns under 40 CFR 86.1803-01 and CARB
prints on its executive orders) between CARB EO PDFs and EPA light-duty models, between the CARB summary workbook and EPA,
and between CARB heavy-duty engine families and EPA heavy-duty engines.

Run: cd docs/sources/pipeline/evidence/2026-12-19 && SCOUT_CACHE=... python3 vemis_measure.py
Stdlib only; PDFs are converted with the pdftotext binary (poppler) through subprocess when it is installed.
"""
import collections, datetime, io, os, random, re, shutil, statistics, subprocess, tempfile, time, zipfile
import scoutlib as s
import termslib

EPA_PAGE = "https://www.epa.gov/compliance-and-fuel-economy-data/annual-certification-data-vehicles-engines-and-equipment"
EPA_LD_MODELS = "https://www.epa.gov/system/files/documents/2026-03/light-duty-vehicle-models-2014-present.xlsx"
EPA_HD_ENGINES = "https://www.epa.gov/system/files/documents/2026-03/heavy-duty-gas-and-diesel-engines-2015-present.xlsx"
CARB_LDV = "https://ww2.arb.ca.gov/sites/default/files/classic/msprog/nvepb/executive_orders/EO%20Summaries/LDV_EO_Summary.xlsx"
CARB_CIHD = "https://ww2.arb.ca.gov/sites/default/files/classic/msprog/nvepb/executive_orders/EO%20Summaries/CIHD_EO_Summary.xlsx"
CARB_LD_PAGE = "https://ww2.arb.ca.gov/applications/new-vehicle-and-engine-certification-executive-orders-light-duty-vehicles"
FE_VEHICLES = "https://www.fueleconomy.gov/feg/epadata/vehicles.csv.zip"
FE_EMISSIONS = "https://www.fueleconomy.gov/feg/epadata/emissions.csv.zip"
EEA_SQL = "https://discodata.eea.europa.eu/sql?query=SELECT%20TOP%205%20*%20FROM%20%5BCO2Emission%5D.%5Blatest%5D.%5Bco2cars%5D"

TG = re.compile(r"\b[A-Z][A-Z0-9]{3}[A-Z0-9][0-9]{2}\.[0-9][A-Z0-9]{3}\b")
CARB_DELAY = 5  # robots.txt Crawl-delay for User-agent: *

out = {"run_date": "2026-12-19"}


def xdate(v):
    try:
        return (datetime.date(1899, 12, 30) + datetime.timedelta(days=int(float(v)))).isoformat()
    except Exception:
        return None


def table(rows, header_row):
    head = rows[header_row]
    return [dict(zip(head, r + [""] * (len(head) - len(r)))) for r in rows[header_row + 1:] if any(r)]


# --- EPA light-duty models --------------------------------------------------------------------------------------
page = s.get("epa_page.html", EPA_PAGE).decode("utf-8", "replace")
out["epa_page"] = {"xlsx_links": len(set(re.findall(r'href="([^"]+\.xlsx)"', page))), "zip_links": len(set(re.findall(r'href="([^"]+\.zip)"', page)))}
ld = table(s.xlsx_rows(s.get("epa_ld_models.xlsx", EPA_LD_MODELS)), 0)
epa_tg = collections.defaultdict(list)
for r in ld:
    epa_tg[r["Certified Engine Family/Testgroup"].strip().upper()].append(r)
std = collections.Counter(r["Exhaust Standard"] for r in ld)
out["epa_ld_models"] = {
    "rows": len(ld),
    "columns": list(ld[0].keys()),
    "model_years": dict(sorted(collections.Counter(r["Model Year"] for r in ld).items())),
    "distinct_test_groups": len(epa_tg),
    "distinct_certificate_numbers": len({r["Certificate Number"] for r in ld if r["Certificate Number"]}),
    "certificate_equals_testgroup_plus_suffix": sum(1 for r in ld if r["Certificate Number"].upper().startswith(r["Certified Engine Family/Testgroup"].upper() + "-")),
    "manufacturers": len({r["Manufacturer Name"] for r in ld}),
    "carlines": len({(r["Division"], r["Carline"]) for r in ld}),
    "exhaust_standard_top": std.most_common(12),
    "exhaust_standard_california_rows": sum(v for k, v in std.items() if "california" in k.lower() or "lev" in k.lower()),
    "exhaust_standard_federal_rows": sum(v for k, v in std.items() if k.lower().startswith("federal")),
    "testgroup_regex_valid": sum(1 for t in epa_tg if TG.fullmatch(t)),
}

# --- EPA heavy-duty engines -------------------------------------------------------------------------------------
hd = table(s.xlsx_rows(s.get("epa_hd_engines.xlsx", EPA_HD_ENGINES)), 0)
epa_ef = {}
for r in hd:
    epa_ef.setdefault(r["Engine Family"].strip().upper(), r)
out["epa_hd_engines"] = {
    "rows": len(hd),
    "distinct_engine_families": len(epa_ef),
    "distinct_certificates": len({r["Certificate No."] for r in hd}),
    "model_years": dict(sorted(collections.Counter(r["Model Year"] for r in epa_ef.values()).items())),
    "date_issued_range": [min(filter(None, (xdate(r["Date Issued"]) for r in hd))), max(filter(None, (xdate(r["Date Issued"]) for r in hd)))],
    "fuel_types": collections.Counter(r["Fuel Type"] for r in epa_ef.values()).most_common(8),
}

# --- CARB light-duty EO summary -------------------------------------------------------------------------------------
ldv_body = s.get("carb_ldv_eo_summary.xlsx", CARB_LDV)
zf = zipfile.ZipFile(io.BytesIO(ldv_body))
sheets = re.findall(r'<sheet [^>]*name="([^"]*)"', zf.read("xl/workbook.xml").decode())
rows1 = s.xlsx_rows(ldv_body, 1)
noz = [r for r in table(rows1, 2) if r["Test Group"]]
zev = [r for r in table(s.xlsx_rows(ldv_body, 3), 2) if r["Test Group"]]
zev_pdf = [r for r in table(s.xlsx_rows(ldv_body, 4), 1)]
zev_pdf = [dict(zip(["EO Number", "EO Signed Date", "Year", "Manufacturer", "Test Group", "Vehicle Class", "ZEV Fuel Type", "url"], list(r.values()))) for r in zev_pdf]
zev_pdf = [r for r in zev_pdf if r["url"].lower().endswith(".pdf")]
models = [r for r in table(s.xlsx_rows(ldv_body, 15), 2) if r["Test Group"]]
dates = sorted(filter(None, (xdate(r["EO Signed Date"]) for r in noz + zev)))
out["carb_ldv_summary"] = {
    "revised_line": rows1[1][0],
    "sheets": [n for n in sheets if "Repor" not in n],
    "non_zev_test_group_rows": len(noz),
    "non_zev_distinct_eo": len({r["EO Number"] for r in noz}),
    "non_zev_distinct_test_groups": len({r["Test Group"].upper() for r in noz}),
    "zev_rows": len(zev),
    "zev_rows_with_pdf_url": len(zev_pdf),
    "vehicle_model_rows_non_zev": len(models),
    "years_non_zev": dict(sorted(collections.Counter(r["Year"] for r in noz).items())),
    "signed_date_range": [dates[0], dates[-1]] if dates else None,
    "signed_since_2026_11_01": sum(1 for d in dates if d >= "2026-11-01"),
    "ftp_category_top": collections.Counter(r["FTP Category"] for r in noz if r["Year"] >= "2024").most_common(10),
    "manufacturers_non_zev": len({r["Manufacturer"] for r in noz}),
}

# --- Join: CARB summary test group -> EPA light-duty models (model years both cover) -------------------------------
def summary_join(rows):
    ok = [r for r in rows if "2014" <= r["Year"] <= "2027"]
    tgs = {(r["Year"], r["Test Group"].strip().upper()) for r in ok}
    hit = {t for t in tgs if t[1] in epa_tg}
    year_agree = {t for t in hit if any(e["Model Year"] == t[0] for e in epa_tg[t[1]])}
    by_year = collections.defaultdict(lambda: [0, 0])
    for t in tgs:
        by_year[t[0]][1] += 1
        by_year[t[0]][0] += t in hit
    return {"pairs": len(tgs), "matched": len(hit), "matched_same_model_year": len(year_agree), "by_year": {k: f"{v[0]}/{v[1]}" for k, v in sorted(by_year.items())}}


out["join_carb_summary_to_epa_ld"] = {"non_zev": summary_join(noz), "zev": summary_join(zev)}

# --- CARB heavy-duty and off-road CI EO summary ----------------------------------------------------------------------
cihd_body = s.get("carb_cihd_eo_summary.xlsx", CARB_CIHD)
onhd = [r for r in table(s.xlsx_rows(cihd_body, 1), 2) if r["Engine Family"]]
ofci = [r for r in table(s.xlsx_rows(cihd_body, 4), 2) if r["Engine Family"]]
out["carb_cihd_summary"] = {
    "revised_line": s.xlsx_rows(cihd_body, 1)[1][0],
    "onhd_engine_family_rows": len(onhd),
    "onhd_distinct_eo": len({r["EO Number"] for r in onhd}),
    "onhd_years": dict(sorted(collections.Counter(r["Year"] for r in onhd).items())),
    "ofci_engine_family_rows": len(ofci),
    "onhd_regulation": collections.Counter(r["Regulation"] for r in onhd).most_common(6),
    "onhd_engine_models_see_attachment": sum(1 for r in onhd if r["Engine Models"].strip().lower() == "see attachment"),
}
cands = [r for r in onhd if "2015" <= r["Year"] <= "2027"]
hit = [r for r in cands if r["Engine Family"].strip().upper() in epa_ef]
lag = []
for r in hit:
    c, e = xdate(r["EO Signed Date"]), xdate(epa_ef[r["Engine Family"].strip().upper()]["Date Issued"])
    if c and e:
        lag.append((datetime.date.fromisoformat(c) - datetime.date.fromisoformat(e)).days)
by_year = collections.defaultdict(lambda: [0, 0])
for r in cands:
    by_year[r["Year"]][1] += 1
    by_year[r["Year"]][0] += r in hit
out["join_carb_onhd_to_epa_hd"] = {
    "carb_engine_families_my2015_2027": len(cands), "matched": len(hit),
    "by_year": {k: f"{v[0]}/{v[1]}" for k, v in sorted(by_year.items())},
    "carb_signed_minus_epa_issued_days_median": statistics.median(lag) if lag else None,
    "carb_after_epa": sum(1 for x in lag if x > 0), "same_day": sum(1 for x in lag if x == 0), "carb_before_epa": sum(1 for x in lag if x < 0),
    "manufacturer_examples": [[r["Year"], r["Manufacturer"], r["Engine Family"], r["EO Number"], epa_ef[r["Engine Family"].strip().upper()]["Certificate No."]] for r in random.Random(20261219).sample(hit, min(10, len(hit)))],
}

# --- CARB EO PDFs (free text): seeded sample of ZEV orders MY2019-2027 ---------------------------------------------
pdf_tool = shutil.which("pdftotext")
pool = sorted((r for r in zev_pdf if "2019" <= r["Year"] <= "2027"), key=lambda r: r["EO Number"])
sample = random.Random(20261219).sample(pool, 30)
pdf_rows = []
for r in sample:
    name = "carb_eo_" + re.sub(r"[^A-Za-z0-9.-]", "_", r["EO Number"]) + ".pdf"
    cached = s.CACHE and os.path.exists(os.path.join(s.CACHE, name))
    body, err = s.try_get(name, r["url"].replace(" ", "%20"))
    if not cached:
        time.sleep(CARB_DELAY)
    rec = {"eo": r["EO Number"], "year": r["Year"], "summary_test_group": r["Test Group"], "url": r["url"], "error": err}
    if body and pdf_tool:
        with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
            f.write(body)
            f.flush()
            text = subprocess.run([pdf_tool, "-layout", f.name, "-"], capture_output=True, timeout=60).stdout.decode("utf-8", "replace")
        tgs = sorted(set(TG.findall(text)))
        # Labelled extraction: the row after the "TEST GROUP INFORMATION" header starts with the model year, then the
        # test group; spaces inside the token (scanned orders) are removed, nothing else is corrected.
        lab = None
        m = re.search(r"TEST GROUP INFORMATION.*?\n\s*(\d{4})\s{2,}(.+?)\s{2,}", text, flags=re.S)
        if m:
            lab = re.sub(r"\s+", "", m.group(2)).upper()
        m2 = re.search(r"Test Group:\s*(\S+)", text)  # 2025+ layout: "Model Year: 2027   Test Group: VHYXT00.0402"
        if m2:
            lab = m2.group(1).upper()
        vm = re.search(r"VEHICLE MODEL INFORMATION(.*?)13 CCR abc", text, flags=re.S)
        model_lines = [l for l in (vm.group(1).splitlines() if vm else []) if re.search(r"\b(PC|LDT\d?|MDV\d?|MDPV|HDV)\b\s+(ZEV|NEV\+?)", l)]
        if lab and lab not in tgs:
            tgs = sorted(set(tgs) | {lab})
        eo_compact = r["EO Number"].replace("-", "")
        rec.update({
            "bytes": len(body), "text_chars": len(text), "pages": text.count("\f"),
            "test_groups_in_text": tgs,
            "labelled_test_group": lab,
            "labelled_equals_summary": lab == r["Test Group"].upper(),
            "vehicle_model_rows": len(model_lines),
            "ccr_sections_cited": sorted(set(re.findall(r"(?:13 CCR (?:Section |§)?|§)(19\d\d(?:\.\d)?)", text)))[:10],
            "layout": "2025+ field labels" if m2 else ("table" if m else "other"),
            "emergency_regulation_paragraph": "Emergency Vehicle Emissions Regulation" in text,
            # Scanned orders print the letter O for zero; mapping O->0 at the digit positions (6, 7, 9) is a correction,
            # so a match through it is reported separately and is not counted in the declared join.
            "ocr_corrected": (lambda t: (t[:5] + t[5:7].replace("O", "0") + t[7] + t[8].replace("O", "0") + t[9:]) if len(t) == 12 else t)(lab) if lab else None,
            "summary_tg_in_text": r["Test Group"].upper() in tgs,
            "eo_number_in_text": bool(re.search(r"A-?\s?0*" + re.escape(r["EO Number"].split("-")[1].lstrip("0")) + r"-0*" + re.escape(r["EO Number"].split("-")[2].lstrip("0")), text)) or eo_compact in text.replace("-", ""),
            "model_year_in_text": r["Year"] in text,
            "executed_date": (re.search(r"Executed at [^\n]*?(?:this|on)\s+([^\n]{5,60})", text) or re.search(r"(?:day of)\s+([A-Z][a-z]+\s+\d{4})", text) or [None, None])[1],
            "words_vehicle_models": "MODEL" in text.upper(),
            "epa_match": [t for t in tgs if t in epa_tg],
            "epa_match_same_year": [t for t in tgs if any(e["Model Year"] == r["Year"] for e in epa_tg.get(t, []))],
            "epa_carlines": sorted({e["Division"] + " " + e["Carline"] for t in tgs for e in epa_tg.get(t, []) if e["Model Year"] == r["Year"]})[:6],
            "epa_certificates": sorted({e["Certificate Number"] for t in tgs for e in epa_tg.get(t, []) if e["Model Year"] == r["Year"]})[:4],
            "epa_exhaust_standard": sorted({e["Exhaust Standard"] for t in tgs for e in epa_tg.get(t, []) if e["Model Year"] == r["Year"]}),
            "head": re.sub(r"\s+", " ", text)[:240],
        })
    pdf_rows.append(rec)
ok = [p for p in pdf_rows if "text_chars" in p]
out["carb_eo_pdfs"] = {
    "pdftotext": bool(pdf_tool),
    "pool_zev_pdf_my2019_2027": len(pool), "sampled": len(sample), "fetched": sum(1 for p in pdf_rows if not p["error"]), "errors": collections.Counter(p["error"] for p in pdf_rows if p["error"]),
    "text_chars_total": sum(p["text_chars"] for p in ok), "text_chars_median": statistics.median(p["text_chars"] for p in ok) if ok else None,
    "with_any_test_group": sum(1 for p in ok if p["test_groups_in_text"]),
    "labelled_test_group_found": sum(1 for p in ok if p["labelled_test_group"]),
    "labelled_equals_summary": sum(1 for p in ok if p["labelled_equals_summary"]),
    "labelled_fails_regex": [p["labelled_test_group"] for p in ok if p["labelled_test_group"] and not TG.fullmatch(p["labelled_test_group"])],
    "vehicle_model_rows_total": sum(p["vehicle_model_rows"] for p in ok),
    "layouts": collections.Counter(p["layout"] for p in ok),
    "emergency_regulation_paragraph": sum(1 for p in ok if p["emergency_regulation_paragraph"]),
    "ocr_corrected_differs": sum(1 for p in ok if p["ocr_corrected"] and p["ocr_corrected"] != p["labelled_test_group"]),
    "ocr_corrected_differs_then_equals_summary": sum(1 for p in ok if p["ocr_corrected"] and p["ocr_corrected"] != p["labelled_test_group"] and p["ocr_corrected"] == p["summary_test_group"].upper()),
    "ocr_corrected_differs_then_in_epa_same_year": sum(1 for p in ok if p["ocr_corrected"] and p["ocr_corrected"] != p["labelled_test_group"] and any(e["Model Year"] == p["year"] for e in epa_tg.get(p["ocr_corrected"], []))),
    "unmatched_epa": [[p["eo"], p["year"], p["labelled_test_group"]] for p in ok if not p["epa_match_same_year"]],
    "pdfs_with_model_rows": sum(1 for p in ok if p["vehicle_model_rows"]),
    "summary_test_group_printed": sum(1 for p in ok if p["summary_tg_in_text"]),
    "eo_number_printed": sum(1 for p in ok if p["eo_number_in_text"]),
    "model_year_printed": sum(1 for p in ok if p["model_year_in_text"]),
    "executed_date_found": sum(1 for p in ok if p["executed_date"]),
    "test_groups_printed_total": sum(len(p["test_groups_in_text"]) for p in ok),
    "join_pdf_test_group_to_epa_ld": {"pdfs_with_tg": sum(1 for p in ok if p["test_groups_in_text"]),
                                       "pdfs_matched": sum(1 for p in ok if p["epa_match"]),
                                       "pdfs_matched_same_model_year": sum(1 for p in ok if p["epa_match_same_year"]),
                                       "test_groups_matched": sum(len(p["epa_match"]) for p in ok)},
    "rows": pdf_rows,
}

# --- fueleconomy.gov ------------------------------------------------------------------------------------------------
fe = {}
for name, url in [("fe_vehicles.zip", FE_VEHICLES), ("fe_emissions.zip", FE_EMISSIONS)]:
    body, err = s.try_get(name, url)
    rec = {"url": url, "error": err}
    if body:
        z = zipfile.ZipFile(io.BytesIO(body))
        lines = z.read(z.namelist()[0]).decode("latin-1").splitlines()
        head = lines[0].split(",")
        rec.update({"bytes": len(body), "rows": len(lines) - 1, "columns": head})
        if "efid" in head:
            i = head.index("efid")
            ids = {l.split(",")[i].strip().upper() for l in lines[1:] if len(l.split(",")) > i}
            rec["distinct_efid"] = len(ids)
            rec["efid_in_epa_ld_models"] = sum(1 for t in ids if t in epa_tg)
    fe[name] = rec
out["fueleconomy"] = fe

# --- EEA CO2 monitoring (type-approval numbers) ---------------------------------------------------------------------
body, err = s.try_get("eea_co2cars.json", EEA_SQL)
out["eea_co2cars"] = {"url": EEA_SQL, "error": err, "bytes": len(body) if body else None,
                      "maintenance_page": bool(body and b"Temporary disruption" in body), "json": bool(body and body.lstrip()[:1] in (b"{", b"["))}

# --- terms -----------------------------------------------------------------------------------------------------------
out["terms"] = [
    termslib.check("terms_epa_edg.html", "https://edg.epa.gov/EPA_Data_License.html",
                   ["Unless otherwise specified, all data produced by the U.S EPA is by default in the public domain and is not subject to domestic copyright protection under 17 U.S.C."]),
    termslib.check("terms_carb.html", "https://ww2.arb.ca.gov/privacy-conditions-use",
                   ["CARB shall not be responsible for any errors or omission in the content of CARBIS and reserves the right to make changes without notice.",
                    "The contents of the CARBIS do not necessarily reflect the views and policies of CARB, nor does any mention of trade names or commercial products constitute endorsement or recommendation of use."],
                   ("copyright", "reproduc", "commercial")),
]
for name, url in [("terms_fe.html", "https://www.fueleconomy.gov/feg/privacy.shtml"), ("terms_eea.html", "https://www.eea.europa.eu/en/legal-notice")]:
    quotes = ["Information, documents and material available on this website and for which the EEA holds the rights of use are public and may be re-used without prior permission, free of charge, for commercial or non-commercial purposes, provided that the EEA is always acknowledged as the original source of the material and that the original meaning or message of the content is not distorted."] if "eea" in name else []
    out["terms"].append(termslib.check(name, url, quotes, ("reuse", "re-use", "copyright", "permitted", "commercial")))

s.write(__file__, out)
