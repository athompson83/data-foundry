#!/usr/bin/env python3
"""Round 38 (2026-12-03): wind turbines. The US Wind Turbine Database (USGS, LBNL, American Clean Power; API),
the FAA Obstruction Evaluation / Airport Airspace Analysis (OE/AAA) archived determinations for the wind-turbine
regions WTE and WTW (one CSV per region and year, with the free-text proposal and location descriptions), EIA-860M
(December 2026 generator inventory) and the NRCan Canadian Wind Turbine Database. Writes wtg_measure.json. Stdlib only.

No personal data is written: the OE/AAA sponsor and representative columns (which can name people) are never
counted or copied; only case numbers, dates, coordinates, heights, structure types and description lengths are.
"""
import collections, csv, gzip, io, json, math, os, random, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as s
from termslib import check, visible

out = {"run_date": "2026-12-03"}
RETRIED = []


def getr(name, url, tries=4):
    """s.get with up to four attempts: the USWTDB API answered HTTP 502 intermittently on 2026-12-03."""
    import time, urllib.error
    for i in range(tries):
        try:
            return s.get(name, url)
        except urllib.error.HTTPError as e:
            if e.code < 500 or i == tries - 1:
                raise
            RETRIED.append({"name": name, "http_status": e.code})
            time.sleep(5 * (i + 1))


HERE = os.path.dirname(os.path.abspath(__file__))

# 1. USWTDB (all records in one API page; the API reports the count separately)
count = json.loads(getr("uswtdb_count.json", "https://energy.usgs.gov/api/uswtdb/v1/turbines?select=count"))[0]["count"]
tur = json.loads(getr("uswtdb_turbines.json", "https://energy.usgs.gov/api/uswtdb/v1/turbines?limit=100000"))
asn_re = re.compile(r"^(\d{4})-([A-Z]{3})-(\d+)-(OE|NRA)$")
asn_shape = collections.Counter()
for t in tur:
    a = (t.get("faa_asn") or "").strip()
    m = asn_re.match(a)
    asn_shape["none" if not a else (m.group(2) if m else "other_shape")] += 1
years = collections.Counter(t["p_year"] for t in tur if t.get("p_year"))
out["uswtdb"] = {
    "api_count": count, "rows": len(tur), "distinct_case_ids": len({t["case_id"] for t in tur}),
    "fields": sorted(tur[0].keys()),
    "with_faa_asn": sum(1 for t in tur if t.get("faa_asn")), "faa_asn_region": dict(asn_shape.most_common()),
    "with_faa_ors": sum(1 for t in tur if t.get("faa_ors")), "with_eia_id": sum(1 for t in tur if t.get("eia_id")),
    "distinct_eia_ids": len({t["eia_id"] for t in tur if t.get("eia_id")}),
    "distinct_projects": len({(t["p_name"], t["t_state"]) for t in tur}), "states": len({t["t_state"] for t in tur}),
    "offshore": sum(1 for t in tur if t.get("t_offshore") == 1), "retrofit": sum(1 for t in tur if t.get("t_retrofit") == 1),
    "with_model": sum(1 for t in tur if t.get("t_model")), "distinct_manufacturers": len({t["t_manu"] for t in tur if t.get("t_manu")}),
    "newest_p_year": max(years), "turbines_in_newest_p_year": years[max(years)],
    "turbines_p_year_2025": years.get(2025, 0),
}
page = visible(getr("uswtdb_data_page.html", "https://energy.usgs.gov/uswtdb/data/").decode("utf-8", "replace"))
m = re.search(r"United States Wind Turbine Database (V[\d.]+) \(([^)]+)\)", page)
out["uswtdb"]["release"] = {"version": m.group(1), "date": m.group(2)} if m else None

# 2. FAA OE/AAA archived determinations, wind-turbine regions WTE and WTW, every year offered
years_per_region = json.loads(s.get("oeaaa_report_years.json", "https://oeaaa.faa.gov/oeaaa/oe3a/external/portal-api/getReportYearsPerRegion.do"))
cases = {}
per_file = {}
cols = None
for region in ("WTE", "WTW"):
    for year in sorted(years_per_region["part77"][region]):
        fname = f"Part77{region}{year}List.gzip"
        body = s.get(f"oeaaa_{fname}", f"https://oeaaa.faa.gov/oeaaa/oe3a-external-api/downloadArchives.do?fname={fname}")
        if body[:2] == b"\x1f\x8b":
            body = gzip.decompress(body)
        rows = list(csv.DictReader(io.StringIO(body.decode("utf-8-sig", "replace"))))
        per_file[fname] = len(rows)
        if rows and cols is None:
            cols = [c.strip() for c in rows[0].keys()]
        for r in rows:
            r = {k.strip(): (v or "").strip() for k, v in r.items() if k}
            cases[r["STUDY (ASN)"]] = r
PERSONAL = {"REPRESENTATIVE NAME", "SPONSOR NAME"}
status = collections.Counter(r["STATUS"] for r in cases.values())
stype = collections.Counter(r["STRUCTURE TYPE"] for r in cases.values())
desc = [r["PROPOSAL DESCRIPTION"] for r in cases.values() if r["PROPOSAL DESCRIPTION"]]
loc = [r["LOCATION DESCRIPTION"] for r in cases.values() if r["LOCATION DESCRIPTION"]]
completion = sorted(r["COMPLETION DATE"] for r in cases.values() if r["COMPLETION DATE"])
entered = sorted(r["ENTERED DATE"] for r in cases.values() if r["ENTERED DATE"])
# deterministic extraction from the free-text proposal description
rx = {
    "names_a_turbine_manufacturer": re.compile(r"\b(vestas|siemens|gamesa|ge\b|general electric|nordex|acciona|suzlon|mitsubishi|goldwind|senvion|repower|enercon|clipper)", re.I),
    "states_a_rotor_diameter_or_hub_height": re.compile(r"\b(rotor|hub height|blade)\b", re.I),
    "states_a_capacity_in_mw": re.compile(r"\b\d+(\.\d+)?\s?mw\b", re.I),
    "cites_another_asn": re.compile(r"\b\d{4}-[A-Z]{3}-\d+-(OE|NRA)\b"),
    "names_a_project_or_wind_farm": re.compile(r"\b(wind (farm|project|energy center|energy facility|power project))\b", re.I),
}
hits = {k: sum(1 for d in desc if p.search(d)) for k, p in rx.items()}
out["oeaaa"] = {
    "files": len(per_file), "rows_per_file": per_file, "cases": len(cases), "columns": cols,
    "columns_withheld_as_personal": sorted(PERSONAL), "by_status_top": status.most_common(8),
    "by_structure_type_top": stype.most_common(8),
    "with_proposal_description": len(desc), "proposal_description_chars": sum(map(len, desc)),
    "with_location_description": len(loc), "location_description_chars": sum(map(len, loc)),
    "proposal_description_extraction_hits": hits,
    "newest_completion_date": completion[-1] if completion else None, "newest_entered_date": entered[-1] if entered else None,
    "cases_entered_2026": sum(1 for d in entered if d.startswith("2026")),
}

# 3. Join A (declared): USWTDB faa_asn -> OE/AAA STUDY (ASN), for turbines whose ASN is in WTE/WTW
def hav(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = math.sin((lat2 - lat1) * p / 2) ** 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2
    return 12742000 * math.asin(math.sqrt(a))

in_scope = [t for t in tur if (asn_re.match(t.get("faa_asn") or "") or [None] * 3)[2] in ("WTE", "WTW")]
matched = [(t, cases[t["faa_asn"]]) for t in in_scope if t["faa_asn"] in cases]
dist = []
for t, c in matched:
    try:
        dist.append(hav(t["ylat"], t["xlong"], float(c["LATITUDE"]), float(c["LONGITUDE"])))
    except ValueError:
        pass
dist.sort()
q = lambda f: round(dist[int(f * (len(dist) - 1))], 1) if dist else None
windmill = sum(1 for _, c in matched if "WINDMILL" in c["STRUCTURE TYPE"].upper() or "WIND" in c["STRUCTURE TYPE"].upper())
out["join_uswtdb_faa_asn"] = {
    "turbines_with_wte_wtw_asn": len(in_scope), "resolve_to_an_oeaaa_case": len(matched),
    "distinct_asns_cited": len({t["faa_asn"] for t in in_scope}),
    "matched_case_structure_type_is_wind": windmill,
    "distance_m_quantiles": {"p50": q(0.5), "p90": q(0.9), "p99": q(0.99)},
    "within_250_m": sum(1 for d in dist if d <= 250),
    "asns_cited_by_more_than_one_turbine": sum(1 for a, n in collections.Counter(t["faa_asn"] for t in in_scope).items() if n > 1),
}
random.seed(20261203)
sample = random.sample(matched, 20)
hc = []
for t, c in sample:
    hc.append({"uswtdb_case_id": t["case_id"], "faa_asn": t["faa_asn"], "uswtdb_project": t["p_name"], "uswtdb_state": t["t_state"],
               "uswtdb_p_year": t["p_year"], "uswtdb_total_height_m": t["t_ttlh"],
               "oeaaa_structure_state": c["STRUCTURE STATE"], "oeaaa_structure_type": c["STRUCTURE TYPE"],
               "oeaaa_status": c["STATUS"], "oeaaa_completion_date": c["COMPLETION DATE"], "oeaaa_date_built": c["DATE BUILT"],
               "oeaaa_agl_height_det_ft": c["AGL HEIGHT DET"],
               "distance_m": round(hav(t["ylat"], t["xlong"], float(c["LATITUDE"]), float(c["LONGITUDE"])), 1),
               "proposal_description": c["PROPOSAL DESCRIPTION"][:200]})
out["join_uswtdb_faa_asn"]["sample_pairs_written_to"] = "wtg_handcheck.json (pairs)"

# 4. EIA-860M: wind generators by EIA plant code. The index page links december_generator2026.xlsx and
# november_generator2026.xlsx, but on 2026-12-03 both redirected to the Electricity home page (HTML); the newest
# workbook that answered is October 2026.
def final(u):
    import urllib.request
    s.REQUESTS += 1
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": s.UA}), timeout=60) as r:
        return {"final_url": r.geturl(), "content_type": r.headers.get("Content-Type")}


out["eia860m_links_that_redirected_to_html"] = {u: final(u) for u in (
    "https://www.eia.gov/electricity/data/eia860m/xls/december_generator2026.xlsx",
    "https://www.eia.gov/electricity/data/eia860m/archive/xls/november_generator2026.xlsx")}
x = s.get("eia860m_october_generator2026.xlsx", "https://www.eia.gov/electricity/data/eia860m/xls/october_generator2026.xlsx")
import zipfile
names = zipfile.ZipFile(io.BytesIO(x)).read("xl/workbook.xml").decode()
sheets = re.findall(r'<sheet [^>]*name="([^"]+)"', names)
op = s.xlsx_rows(x, sheets.index("Operating") + 1)
hdr_i = next(i for i, r in enumerate(op) if "Plant ID" in r)
hdr = op[hdr_i]
rows = [dict(zip(hdr, r)) for r in op[hdr_i + 1:] if len(r) > 3]
wind = [r for r in rows if "Wind" in (r.get("Technology") or "")]
wind_plants = {str(r["Plant ID"]).split(".")[0] for r in wind}
all_plants = {str(r["Plant ID"]).split(".")[0] for r in rows if r.get("Plant ID")}
out["eia860m"] = {"workbook": "october_generator2026.xlsx", "sheets": sheets, "operating_rows": len(rows), "wind_generator_rows": len(wind), "wind_plants": len(wind_plants),
                  "wind_capacity_mw": round(sum(float(r.get("Nameplate Capacity (MW)") or 0) for r in wind), 1),
                  "technologies_with_wind": sorted({r["Technology"] for r in wind})}
eia_ids = {str(t["eia_id"]) for t in tur if t.get("eia_id")}
out["join_uswtdb_eia_plant_code"] = {
    "distinct_uswtdb_eia_ids": len(eia_ids), "resolve_to_an_operating_wind_plant": len(eia_ids & wind_plants),
    "resolve_to_any_operating_plant": len(eia_ids & all_plants),
    "operating_wind_plants_cited_by_uswtdb": len(wind_plants & eia_ids),
}
pname = {}
for r in wind:
    pname[str(r["Plant ID"]).split(".")[0]] = (r.get("Plant Name"), r.get("Plant State"))
eia_pairs = []
by_eia = {}
for t in tur:
    if t.get("eia_id") and str(t["eia_id"]) in wind_plants:
        by_eia.setdefault(str(t["eia_id"]), t)
for k in random.sample(sorted(by_eia), 20):
    t = by_eia[k]
    eia_pairs.append({"eia_plant_code": k, "uswtdb_project": t["p_name"], "uswtdb_state": t["t_state"],
                      "eia_plant_name": pname[k][0], "eia_state": pname[k][1]})

# 5. NRCan Canadian Wind Turbine Database (English XLSX)
pkg = json.loads(s.get("cwtd_package.json", "https://open.canada.ca/data/api/action/package_show?id=79fdad93-9025-49ad-ba16-c26d718cc070"))["result"]
cx = s.get("cwtd_en.xlsx", "https://ftp.cartes.canada.ca/pub/nrcan_rncan/Wind-energy_Energie-eolienne/wind_turbines_database/Wind_Turbine_Database_en.xlsx")
cr = s.xlsx_rows(cx, 1)
ch = cr[0]
crow = [dict(zip(ch, r)) for r in cr[1:] if any(r)]
def col(name):
    return next((c for c in ch if name.lower() in c.lower()), None)
ccomm = col("Commissioning")
cprov = col("Province")
cproj = col("Project name")
out["cwtd"] = {"license_id": pkg.get("license_id"), "metadata_modified": pkg.get("metadata_modified"), "columns": ch, "turbines": len(crow),
               "projects": len({r.get(cproj) for r in crow}) if cproj else None,
               "by_province": dict(collections.Counter(r.get(cprov) for r in crow).most_common()) if cprov else None,
               "newest_commissioning": max((str(r.get(ccomm) or "") for r in crow), default=None) if ccomm else None,
               "with_notes": sum(1 for r in crow if str(r.get("Notes") or "").strip()),
               "notes_chars": sum(len(str(r.get("Notes") or "").strip()) for r in crow),
               "notes_top": collections.Counter(str(r.get("Notes") or "").strip() for r in crow if str(r.get("Notes") or "").strip()).most_common(5),
               "with_model": sum(1 for r in crow if r.get(col("Model") or "") ) if col("Model") else None}

# 6. Terms
out["terms"] = {
    "usgs": check("usgs_copyrights.html", "https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits",
                  ["USGS-authored or produced data and information are considered to be in the U.S. Public Domain"]),
    "eia": check("eia_copyrights.html", "https://www.eia.gov/about/copyrights_reuse.php",
                 ["U.S. government publications are in the public domain and are not subject to copyright protection."]),
    "ogl": check("ogl_canada.html", "https://open.canada.ca/en/open-government-licence-canada",
                 ["You are free to: Copy, modify, publish, translate, adapt, distribute or otherwise use the Information in any medium, mode or format for any lawful purpose."]),
    "faa_oeaaa_privacy": check("oeaaa_privacy.json", "https://oeaaa.faa.gov/oeaaa/oe3a-external-api/getResourceContent.do?contentCategory=PRIVACY", [],
                               ["public", "copyright", "privacy", "personal"]),
}
json.dump({"faa_asn_pairs": hc, "eia_plant_code_pairs": eia_pairs}, open(os.path.join(HERE, "wtg_handcheck_pairs.json"), "w"), indent=1, ensure_ascii=False)
out["retried_after_5xx"] = RETRIED
s.write(__file__, out)
