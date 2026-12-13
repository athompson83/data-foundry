#!/usr/bin/env python3
"""Round 38 (2026-12-03): industrial pollutant releases. US EPA Toxics Release Inventory basic data file (reporting
year 2024, all US), Canada's National Pollutant Release Inventory (ECCC bulk files: facility geolocations and the
free-text comments facilities file with their reports), and Australia's National Pollutant Inventory (DCCEEW on
data.gov.au: facilities and the emission-reduction techniques file with its free-text facility comments).
Writes prtr_measure.json and the hand-check pairs prtr_handcheck_pairs.json. Stdlib only.

The three inventories share no identifier. The cross-publisher join measured here is the parent or operating company
name, which is a review candidate only (AGENTS.md rules 3 and 7). No personal data is written: TRI, NPRI and NPI report
facilities and companies; free-text comments are counted and measured, and only a few company-level excerpts are kept.
"""
import collections, csv, io, json, os, random, re, sys, time, urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as s
from termslib import check

out = {"run_date": "2026-12-03"}
HERE = os.path.dirname(os.path.abspath(__file__))
csv.field_size_limit(10_000_000)


def has(v):
    """TRI writes NA for an absent parent company."""
    return bool(v and v.strip() and v.strip().upper() != "NA")


def rows_of(body, enc="utf-8-sig"):
    return list(csv.DictReader(io.StringIO(body.decode(enc, "replace"))))


# 1. US EPA TRI basic data file, reporting year 2024 (the newest the download service answered; 2025 is probed)
TRI = "https://data.epa.gov/efservice/downloads/tri/mv_tri_basic_download/{y}_US/csv"
out["tri_year_probe"] = {y: s.status(TRI.format(y=y)) for y in (2025,)}
tri = rows_of(s.get("tri_2024_us.csv", TRI.format(y=2024)))
k = lambda name: next(c for c in tri[0] if c.split(". ", 1)[-1] == name)
F = {n: k(n) for n in ("YEAR", "TRIFD", "FRS ID", "FACILITY NAME", "ST", "PARENT CO NAME", "STANDARD PARENT CO NAME",
                        "FOREIGN PARENT CO NAME", "STANDARD FOREIGN PARENT CO NAME", "PRIMARY NAICS", "CHEMICAL", "CAS#",
                        "DOC_CTRL_NUM", "TOTAL RELEASES", "CARCINOGEN", "CLASSIFICATION")}
out["tri_2024"] = {
    "rows": len(tri), "columns": len(tri[0]), "years": dict(collections.Counter(r[F["YEAR"]] for r in tri)),
    "distinct_trifd": len({r[F["TRIFD"]] for r in tri}), "distinct_frs_id": len({r[F["FRS ID"]] for r in tri if r[F["FRS ID"]]}),
    "distinct_form_doc_ctrl_num": len({r[F["DOC_CTRL_NUM"]] for r in tri}),
    "distinct_chemicals": len({r[F["CHEMICAL"]] for r in tri}), "rows_with_cas": sum(1 for r in tri if r[F["CAS#"]].strip()),
    "states": len({r[F["ST"]] for r in tri}),
    "rows_with_standard_parent": sum(1 for r in tri if has(r[F["STANDARD PARENT CO NAME"]])),
    "rows_with_foreign_parent": sum(1 for r in tri if has(r[F["FOREIGN PARENT CO NAME"]])),
    "distinct_standard_parents": len({r[F["STANDARD PARENT CO NAME"]] for r in tri if has(r[F["STANDARD PARENT CO NAME"]])}),
    "distinct_foreign_parents": len({r[F["STANDARD FOREIGN PARENT CO NAME"]] or r[F["FOREIGN PARENT CO NAME"]] for r in tri if has(r[F["FOREIGN PARENT CO NAME"]])}),
    "carcinogen_rows": sum(1 for r in tri if r[F["CARCINOGEN"]] == "YES"),
    "total_releases_lb": round(sum(float(r[F["TOTAL RELEASES"]] or 0) for r in tri)),
    "by_classification": dict(collections.Counter(r[F["CLASSIFICATION"]] for r in tri)),
}

# 2. Canada NPRI (ECCC). Package metadata, facility geolocations, and the comments file (free text).
NPRI = ("https://data-donnees.az.ec.gc.ca/api/file?path=%2Fsubstances%2Fplansreports%2Freporting-facilities-pollutant-release-"
        "and-transfer-data%2Fbulk-data-files-for-all-years-releases-disposals-transfers-and-facility-locations%2F")
pkg = json.loads(s.get("npri_package.json", "https://open.canada.ca/data/api/action/package_show?id=40e01423-7728-429c-ac9d-2954385ccdfb"))["result"]
out["npri_package"] = {"title": pkg["title"], "license_id": pkg.get("license_id"), "metadata_modified": pkg.get("metadata_modified"),
                       "date_published": pkg.get("date_published"), "resources": [r["name"] for r in pkg["resources"]]}
geo = rows_of(s.get("npri_geolocations.csv", NPRI + "NPRI-INRP_GeolocationsGeolocalisation_1993-present.csv"), "latin-1")
gcol = lambda frag: next(c for c in geo[0] if frag.lower() in c.lower())
G = {"year": gcol("Year of last filed report"), "id": gcol("NPRI ID"), "company": gcol("Company Name"), "naics": gcol("NAICS / Code SCIAN")}
gy = collections.Counter(r[G["year"]] for r in geo)
out["npri_geolocations"] = {"rows": len(geo), "columns": list(geo[0].keys()), "distinct_npri_ids": len({r[G["id"]] for r in geo}),
                            "newest_last_report_year": max(gy), "facilities_last_reporting_newest_year": gy[max(gy)], "oldest_last_report_year": min(gy),
                            "distinct_companies": len({r[G["company"]] for r in geo})}
com = rows_of(s.get("npri_comments.csv", NPRI + "NPRI-INRP_CommentsCommentaires_1997-present.csv"), "latin-1")
ccol = lambda frag: next(c for c in com[0] if frag.lower() in c.lower())
C = {"year": ccol("Reporting_Year"), "id": ccol("NPRI_ID"), "company": ccol("Company_Name"), "type": ccol("Comment_Type_Name (English)"),
     "text": ccol("Comment / Commentaires"), "cas": ccol("CAS_Number")}
cy = collections.Counter(r[C["year"]] for r in com)
texts = [r[C["text"]] for r in com if r[C["text"]].strip()]
rx = {
    "states_a_quantity_with_unit": re.compile(r"\b\d[\d,.]*\s?(tonnes?|kg|t\b|g\b|%|percent|m3)", re.I),
    "states_a_year_over_year_change": re.compile(r"\b(increase|decrease|higher|lower|reduc)", re.I),
    "names_an_estimation_method": re.compile(r"\b(emission factor|mass balance|engineering estimate|monitoring|stack test|CEMS|source test)", re.I),
    "names_a_cause_production_or_shutdown": re.compile(r"\b(production|shutdown|shut down|turnaround|maintenance|outage|closure|closed)", re.I),
}
known_ids = {r[G["id"]] for r in geo}
out["npri_comments"] = {
    "rows": len(com), "columns": list(com[0].keys()), "newest_year": max(cy), "rows_newest_year": cy[max(cy)], "oldest_year": min(cy),
    "distinct_npri_ids": len({r[C["id"]] for r in com}), "by_comment_type": dict(collections.Counter(r[C["type"]] for r in com).most_common()),
    "with_text": len(texts), "text_chars": sum(map(len, texts)),
    "extraction_hits": {k2: sum(1 for t in texts if p.search(t)) for k2, p in rx.items()},
    "npri_ids_found_in_geolocations": len({r[C["id"]] for r in com} & known_ids),
}

# 3. Australia NPI (DCCEEW via data.gov.au)
apkg = json.loads(s.get("npi_package.json", "https://data.gov.au/data/api/3/action/package_show?id=npi"))["result"]
res = {r["name"]: r["url"] for r in apkg["resources"] if (r.get("format") or "").upper() == "CSV"}
out["npi_package"] = {"title": apkg["title"], "license_id": apkg.get("license_id"), "metadata_modified": apkg.get("metadata_modified"),
                      "csv_resources": sorted(res)}
fac = rows_of(s.get("npi_facilities.csv", res["Facilities"]))
ert = rows_of(s.get("npi_emission_reduction_techniques.csv", res["Emission Reduction Techniques"]))
ly = collections.Counter(r["latest_report_year"] for r in fac)
etext = [r["comment_by_facility"] for r in ert if r["comment_by_facility"].strip()]
out["npi"] = {
    "facilities": len(fac), "facility_columns": list(fac[0].keys()), "with_abn": sum(1 for r in fac if r["abn"].strip()),
    "newest_latest_report_year": max(ly), "facilities_reporting_newest_year": ly[max(ly)],
    "ert_rows": len(ert), "ert_columns": list(ert[0].keys()), "ert_reports": len({r["report_id"] for r in ert}),
    "ert_report_years_top": collections.Counter(r["report_year"] for r in ert).most_common(3),
    "ert_with_comment": len(etext), "ert_comment_chars": sum(map(len, etext)),
    "ert_comment_states_install_year_or_upgrade": sum(1 for t in etext if re.search(r"\b(19|20)\d{2}\b|upgrad|install", t, re.I)),
    "ert_facility_ids_in_facilities": len({r["facility_id"] for r in ert} & {r["facility_id"] for r in fac}),
}

# 4. Candidate join: company names across the three inventories (normalised; a review candidate, never a merge)
SUFFIX = r"\b(INCORPORATED|INC|LTD|LTEE|LIMITED|CORPORATION|CORP|CO|COMPANY|LLC|L L C|LP|L P|ULC|PLC|PTY|THE|HOLDINGS?|GROUP|SA|AG|NV|BV|GMBH|CANADA|USA|US|AUSTRALIA|NORTH AMERICA)\b"
def norm(x):
    x = re.sub(r"[^A-Z0-9 ]", " ", (x or "").upper().replace("&", " AND "))
    x = re.sub(SUFFIX, " ", x)
    return re.sub(r"\s+", " ", x).strip()

tri_par = collections.defaultdict(set)
for r in tri:
    for col in ("STANDARD PARENT CO NAME", "STANDARD FOREIGN PARENT CO NAME", "FOREIGN PARENT CO NAME"):
        v = r[F[col]].strip()
        if has(v) and norm(v) and len(norm(v)) >= 4:
            tri_par[norm(v)].add(v)
latest_geo = {}
for r in geo:
    if r[G["id"]] not in latest_geo or r[G["year"]] > latest_geo[r[G["id"]]][G["year"]]:
        latest_geo[r[G["id"]]] = r
npri_co = collections.defaultdict(set)
for r in latest_geo.values():
    n = norm(r[G["company"]])
    if n and len(n) >= 4:
        npri_co[n].add(r[G["id"]])
npi_co = collections.defaultdict(set)
for r in fac:
    n = norm(r["registered_business_name"])
    if n and len(n) >= 4:
        npi_co[n].add(r["facility_id"])
both = sorted(set(tri_par) & set(npri_co))
out["join_company_name_tri_npri"] = {
    "tri_distinct_parent_names_normalised": len(tri_par), "npri_distinct_company_names_normalised": len(npri_co),
    "shared_normalised_names": len(both), "npri_facilities_under_a_shared_name": sum(len(npri_co[n]) for n in both),
}
both_au = sorted(set(tri_par) & set(npi_co))
both_ca_au = sorted(set(npri_co) & set(npi_co))
out["join_company_name_tri_npi"] = {"shared_normalised_names": len(both_au), "npi_facilities_under_a_shared_name": sum(len(npi_co[n]) for n in both_au)}
out["join_company_name_npri_npi"] = {"shared_normalised_names": len(both_ca_au)}

random.seed(20261203)
tri_naics = collections.defaultdict(set)
for r in tri:
    for col in ("STANDARD PARENT CO NAME", "STANDARD FOREIGN PARENT CO NAME", "FOREIGN PARENT CO NAME"):
        if has(r[F[col]]):
            tri_naics[norm(r[F[col]])].add(r[F["PRIMARY NAICS"]][:3])
pairs = []
for n in random.sample(both, min(20, len(both))):
    ids = sorted(npri_co[n])
    g = latest_geo[ids[0]]
    pairs.append({"normalised": n, "tri_parent_names": sorted(tri_par[n])[:3], "tri_naics3": sorted(tri_naics[n])[:6],
                  "npri_company": g[G["company"]], "npri_ids": ids[:5], "npri_naics": g[G["naics"]], "npri_latest_year": g[G["year"]]})

# 5. Terms
out["terms"] = {
    "epa": check("epa_data_license.html", "https://edg.epa.gov/EPA_Data_License.html",
                 ["Unless otherwise specified, all data produced by the U.S EPA is by default in the public domain and is not subject to domestic copyright protection under 17 U.S.C."]),
    "ogl": check("ogl_canada.html", "https://open.canada.ca/en/open-government-licence-canada",
                 ["You are free to: Copy, modify, publish, translate, adapt, distribute or otherwise use the Information in any medium, mode or format for any lawful purpose."]),
    "cc_by_4": check("cc_by_4.html", "https://creativecommons.org/licenses/by/4.0/",
                     ["Share — copy and redistribute the material in any medium or format for any purpose, even commercially."]),
}
json.dump({"company_name_pairs_tri_npri": pairs}, open(os.path.join(HERE, "prtr_handcheck_pairs.json"), "w"), indent=1, ensure_ascii=False)
s.write(__file__, out)
