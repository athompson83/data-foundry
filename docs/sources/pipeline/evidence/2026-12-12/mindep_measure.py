"""Round 41 (2026-12-12) scout: mineral-deposits. Stdlib only; run with python3 -I -B and SCOUT_CACHE set.

Members measured: USGS Mineral Resources Data System flattened CSV (structured with free-text geology fields),
USGS USMIN Mineral Deposit Database commodity packages (structured with free-text description summaries), US DOL
MSHA Mines register (structured, reused), Geoscience Australia critical-minerals mines and deposits layers
(structured, CC BY 4.0), Wikidata items with P14486 Mineral Resources Data System deposit ID (structured, CC0).
Read and parked: BC MINFILE (catalogue licence 'Access Only'; the copyright page forbids reproduction without
permission), Ontario Mineral Inventory (King's Printer licence), Mindat terms (HTTP 403 to the scout).
Joins: Wikidata P14486 to MRDS dep_id (declared); MRDS references citing a BC MINFILE number to the MINFILE layer
(declared, RED target); MSHA metal/nonmetal mines to MRDS by name, state and distance (candidate); Geoscience
Australia sites to MRDS Australia by name and distance (candidate); USMIN sites to MRDS (same publisher).
MRDS 'reporter' and MSHA operator names are personal or company names and are not counted or copied.
"""
import collections, csv, io, json, math, os, random, re, sys, time, urllib.error, urllib.parse, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as S
import termslib as T

out = {"run_date": "2026-12-12"}
csv.field_size_limit(10**8)
random.seed(20261212)
C = collections.Counter
HC_FILE = os.path.join(os.environ.get("SCOUT_CACHE", "/tmp"), "mindep_handcheck_sample.json")


def km(a, b, c, d):
    r = math.pi / 180
    x = math.sin((c - a) * r / 2) ** 2 + math.cos(a * r) * math.cos(c * r) * math.sin((d - b) * r / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(min(1, x)))


def fnum(s):
    try:
        v = float(s)
        return v if v == v else None
    except (TypeError, ValueError):
        return None


STOP = r"\b(?:the|mine|mines|quarry|quarries|pit|pits|no|number|inc|co|company|corp|llc|ltd|plant|mill|deposit|prospect|property|claims?|group|project|operation|underground|open|surface|and|of|shaft|prospects|occurrence|area)\b"


def norm(s):
    s = (s or "").lower().replace("&", " and ")
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(STOP, " ", re.sub(r"[^a-z0-9 ]", " ", s))
    return " ".join(s.split())


def name_ok(a, b):
    a, b = norm(a), norm(b)
    return bool(a) and bool(b) and (a == b or (len(a) >= 4 and len(b) >= 4 and (a in b or b in a)))


def sparql(name, query):
    url = "https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": query, "format": "json"})
    for attempt in range(8):  # query.wikidata.org rate-limits this egress to one request a minute (HTTP 429)
        try:
            return json.loads(S.get(name, url, accept="application/sparql-results+json"))["results"]["bindings"]
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 7:
                raise
            time.sleep(70)


class Grid:
    def __init__(self, rows, cell=0.1):
        self.c, self.b = cell, collections.defaultdict(list)
        for r in rows:
            self.b[(int(r["lat"] // cell), int(r["lon"] // cell))].append(r)

    def near(self, lat, lon, kmax):
        ci, cj, res = int(lat // self.c), int(lon // self.c), []
        span = max(1, int(kmax / (111 * self.c)) + 1)
        for i in range(ci - span, ci + span + 1):
            for j in range(cj - span, cj + span + 1):
                for s in self.b.get((i, j), ()):
                    k = km(lat, lon, s["lat"], s["lon"])
                    if k <= kmax:
                        res.append((k, s))
        return sorted(res, key=lambda x: x[0])


# 1. USGS MRDS -----------------------------------------------------------------------------------------------
MRDS_URL = "https://mrdata.usgs.gov/mrds/mrds-csv.zip"
zf = zipfile.ZipFile(io.BytesIO(S.get("mrds_csv.zip", MRDS_URL)))
mrds_raw = list(csv.DictReader(io.TextIOWrapper(zf.open("mrds.csv"), encoding="latin-1")))
page = S.get("mrds_index.html", "https://mrdata.usgs.gov/mrds/").decode("utf-8", "replace")
mrds = []
for x in mrds_raw:
    lat, lon = fnum(x["latitude"]), fnum(x["longitude"])
    if lat is not None and lon is not None:
        mrds.append({"id": x["dep_id"], "name": x["site_name"], "lat": lat, "lon": lon, "country": x["country"], "state": x["state"],
                     "county": x["county"], "commod": "; ".join(c for c in (x["commod1"], x["commod2"], x["commod3"]) if c), "dev": x["dev_stat"]})
by_dep = {x["dep_id"]: x for x in mrds_raw}
FREE = ["ore_ctrl", "alteration", "structure", "tectonic", "hrock_type", "orebody_fm", "conc_proc", "ref", "model", "dep_type"]
mrds_sample = random.sample(mrds_raw, 2000)
out["mrds"] = {
    "url": MRDS_URL, "page_says_updates_ceased_2011": "ceased systematic updates to MRDS" in page, "rows": len(mrds_raw), "columns": len(mrds_raw[0]),
    "distinct_dep_id": len(by_dep), "with_coordinates": len(mrds), "with_mrds_id": sum(1 for x in mrds_raw if x["mrds_id"]),
    "with_mas_id": sum(1 for x in mrds_raw if x["mas_id"]), "top_countries": dict(C(x["country"] for x in mrds_raw).most_common(10)),
    "countries": len({x["country"] for x in mrds_raw}), "dev_stat": dict(C(x["dev_stat"] for x in mrds_raw).most_common()),
    "score": dict(sorted(C(x["score"] for x in mrds_raw).items())), "commod1_top": dict(C(x["commod1"] for x in mrds_raw).most_common(12)),
    "with_commodity": sum(1 for x in mrds_raw if x["commod1"] or x["commod2"] or x["commod3"]),
    "free_text_fill": {k: sum(1 for x in mrds_raw if x[k].strip()) for k in FREE},
    "free_text_chars": sum(len(x[k]) for x in mrds_raw for k in FREE),
    "ref_mentions_msha_text": sum(1 for x in mrds_raw if re.search(r"\bMSHA\b", x["ref"])),
    "ref_with_msha_style_7_digit_id": sum(1 for x in mrds_raw if re.search(r"\bMSHA\b[^.;]{0,30}\b\d{7}\b", x["ref"])),
}
out["usgs_terms"] = T.check("usgs_copyright.html", "https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits",
                            ["USGS-authored or produced data and information are considered to be in the U.S. Public Domain"], keywords=["public domain"])

# 2. USGS USMIN Mineral Deposit Database ----------------------------------------------------------------------
dep_page = S.get("usmin_deposit_index.html", "https://mrdata.usgs.gov/deposit/").decode("utf-8", "replace")
csv_zips = sorted(set(re.findall(r'href="(https://www\.sciencebase\.gov/catalog/file/get/[0-9a-f]+\?name=[^"]+CSV\.zip)"', dep_page)))
sites, descr, locpt = [], [], []
usmin_failed = {}
for u in csv_zips:
    zb, why = S.try_get("usmin_" + u.rsplit("=", 1)[1], u, timeout=180)
    if zb is None:  # www.sciencebase.gov answered HTTP 502 for some packages on 2026-12-12; recorded, not retried in a loop
        usmin_failed[u.rsplit("=", 1)[1]] = why
        continue
    z = zipfile.ZipFile(io.BytesIO(zb))
    for n in z.namelist():
        base = n.rsplit("/", 1)[-1]
        if base not in ("Site.csv", "Descr_Sum.csv", "Loc_Pt.csv"):
            continue
        rows = list(csv.DictReader(io.TextIOWrapper(z.open(n), encoding="utf-8-sig", errors="replace")))
        pkg = u.rsplit("=", 1)[1].replace("_CSV.zip", "")
        rows = [{(k or "").replace("*", "").strip(): v for k, v in r.items()} for r in rows]  # header spellings differ by package ('Site_ID *', 'Site_ID')
        for r in rows:
            r["_pkg"] = pkg
        {"Site.csv": sites, "Descr_Sum.csv": descr, "Loc_Pt.csv": locpt}[base].extend(rows)
site_by = {}
for r in sites:
    lat, lon = fnum(r.get("Approx_Lat")), fnum(r.get("Approx_Lon"))
    if lat is not None and lon is not None:
        site_by[r["Site_ID"]] = {"id": r["Site_ID"], "name": r["Site_Name"], "other": r.get("Other_Name", ""), "lat": lat, "lon": lon, "commod": r.get("Commodity", ""), "pkg": r["_pkg"]}
dtexts = [r["Descr"] for r in descr if r.get("Descr") and r["Descr"] != "<Null>"]
DRX = {"tonnage": r"\b\d[\d,.]* ?(?:tonnes|metric tons|short tons|tons|Mt)\b", "grade": r"\b\d+(?:\.\d+)? ?(?:%|percent|ppm|g/t|grams per)\b",
       "year": r"\b(?:18|19|20)\d\d\b", "company": r"\b(?:Inc|Ltd|Corp|Corporation|Company|LLC)\b", "ni_43_101_or_jorc": r"\bNI ?43-101\b|\bJORC\b|\bS-K 1300\b"}
out["usmin"] = {
    "index_url": "https://mrdata.usgs.gov/deposit/", "commodity_packages": len(csv_zips), "packages_failed": usmin_failed, "packages": [u.rsplit("=", 1)[1] for u in csv_zips],
    "site_rows": len(sites), "distinct_site_id": len({r["Site_ID"] for r in sites}), "sites_with_coords": len(site_by),
    "loc_pt_rows": len(locpt), "loc_pt_feature_types": dict(C(r.get("Ftr_Type") for r in locpt).most_common(8)),
    "descr_rows": len(descr), "descr_types": dict(C(r.get("Descr_Type") for r in descr).most_common(8)),
    "descr_chars": sum(map(len, dtexts)), "descr_median_chars": sorted(map(len, dtexts))[len(dtexts) // 2] if dtexts else 0,
    "descr_hits": {k: sum(1 for d in dtexts if re.search(v, d)) for k, v in DRX.items()},
    "site_other_name_mentions_mrds": sum(1 for r in sites if re.search(r"\bMRDS\b", r.get("Other_Name", "") + r.get("Remarks", ""))),
    "rows_mentioning_msha": sum(1 for r in sites + locpt if re.search(r"\bMSHA\b", " ".join(str(v) for v in r.values()))),
}

# 3. MSHA Mines register (reused candidate mine-msha-mines-register) ------------------------------------------
mz = zipfile.ZipFile(io.BytesIO(S.get("msha_mines.zip", "https://arlweb.msha.gov/OpenGovernmentData/DataSets/Mines.zip")))
mtxt = mz.read("Mines.txt").decode("latin-1")
mr = csv.reader(io.StringIO(mtxt), delimiter="|")
mhead = next(mr)
mines = [dict(zip(mhead, x)) for x in mr if len(x) == len(mhead)]
msha = []
for m in mines:
    lat, lon = fnum(m["LATITUDE"]), fnum(m["LONGITUDE"])
    if lat is None or lon is None or lat == 0:
        continue
    lon = -abs(lon) if m["STATE"] not in ("GU", "MP", "AS") else lon
    msha.append({"id": m["MINE_ID"], "name": m["CURRENT_MINE_NAME"], "lat": lat, "lon": lon, "state": m["STATE"], "cm": m["COAL_METAL_IND"],
                 "status": m["CURRENT_MINE_STATUS"], "type": m["CURRENT_MINE_TYPE"], "sic": m["PRIMARY_SIC"] if "PRIMARY_SIC" in m else m.get("PRIMARY_SIC_CD", "")})
out["msha"] = {"rows": len(mines), "with_coords": len(msha), "metal_nonmetal_with_coords": sum(1 for m in msha if m["cm"] == "M"),
               "coal_with_coords": sum(1 for m in msha if m["cm"] == "C")}

# 4. Geoscience Australia critical minerals mines and deposits ---------------------------------------------
GA = "https://services.ga.gov.au/gis/rest/services/AustralianCriticalMineralsOperatingMinesAndDeposits/MapServer"
ga_svc = json.loads(S.get("ga_service.json", GA + "?f=json"))
ga = []
ga_layers = {}
for lyr in ga_svc["layers"]:
    d = {}
    for attempt in range(4):  # this MapServer answered HTTP 500 JSON errors intermittently on 2026-12-12; a failed answer is retried under a new cache name
        b, why = S.try_get(f"ga_layer_{lyr['id']}_a{attempt}.json", GA + f"/{lyr['id']}/query?" + urllib.parse.urlencode({"where": "objectid>0", "outFields": "*", "returnGeometry": "false", "f": "json"}), timeout=120)
        d = json.loads(b) if b else {"error": why}
        if "features" in d:
            break
        time.sleep(5)
    if "features" not in d:
        ga_layers[lyr["name"]] = {"error": d.get("error")}
        continue
    rows = [f["attributes"] for f in d["features"]]
    ga_layers[lyr["name"]] = {"rows": len(rows), "fields": [f["name"] for f in d["fields"]]}
    for a in rows:
        name = a.get("projectname") or a.get("ProjectName") or a.get("name") or a.get("NAME") or ""
        lat, lon = fnum(a.get("latitude") or a.get("Latitude")), fnum(a.get("longitude") or a.get("Longitude"))
        if lat is not None and lon is not None:
            ga.append({"id": f"{lyr['name']}:{a.get('objectid') or a.get('OBJECTID')}", "name": name, "lat": lat, "lon": lon, "layer": lyr["name"],
                       "state": a.get("state") or a.get("STATE"), "commod": a.get("commodities") or a.get("Commodities") or a.get("COMMODITIES") or ""})
desc_text = ga_svc.get("serviceDescription", "")
out["ga_critical_minerals"] = {"url": GA, "layers": ga_layers, "rows_with_coords": len(ga),
                               "service_says_cc_by_4": "Creative Commons Attribution 4.0 International Licence" in (desc_text + (ga_svc.get("copyrightText") or "")),
                               "status_as_at_december_2025": "as at December 202" in desc_text}
out["ga_terms"] = T.check("ga_service_terms.json", GA + "?f=json",
                          ["This product is released under the Creative Commons Attribution 4.0 International Licence."], keywords=["Creative Commons"])

# 5. Wikidata P14486 -----------------------------------------------------------------------------------------
wd = sparql("wd_mrds.json", """SELECT ?i ?iLabel ?v ?coord ?mindat WHERE { ?i wdt:P14486 ?v . OPTIONAL{?i wdt:P625 ?coord}
 OPTIONAL{?i wdt:P6265 ?mindat} SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } }""")
wdi = {}
for x in wd:
    qid = x["i"]["value"].rsplit("/", 1)[1]
    r = wdi.setdefault(qid, {"qid": qid, "label": x["iLabel"]["value"], "ids": set(), "lat": None, "lon": None, "mindat": False})
    r["ids"].add(x["v"]["value"])
    m = re.match(r"Point\(([-\d.eE]+) ([-\d.eE]+)\)", x.get("coord", {}).get("value", ""))
    if m:
        r["lon"], r["lat"] = float(m.group(1)), float(m.group(2))
    r["mindat"] |= "mindat" in x
wdl = list(wdi.values())
wd_pairs = [(r, i) for r in wdl for i in r["ids"]]
wd_hit = [(r, i, by_dep[i]) for r, i in wd_pairs if i in by_dep]
dists = [km(r["lat"], r["lon"], fnum(m["latitude"]), fnum(m["longitude"])) for r, i, m in wd_hit if r["lat"] is not None and fnum(m["latitude"]) is not None]
out["wikidata"] = {"items": len(wdl), "id_values": len(wd_pairs), "with_coord": sum(1 for r in wdl if r["lat"] is not None),
                   "with_mindat_locality_id": sum(1 for r in wdl if r["mindat"])}
out["wikidata_terms"] = T.check("wd_copyright.html", "https://www.wikidata.org/wiki/Wikidata:Copyright",
                                ["All structured data from the main, Property, Lexeme, and EntitySchema namespaces is available under the Creative Commons CC0 License"], keywords=["CC0"])

# 6. Parked: BC MINFILE, Ontario Mineral Inventory, Mindat ---------------------------------------------------
MF = "https://openmaps.gov.bc.ca/geo/pub/WHSE_MINERAL_TENURE.MINFIL_MINERAL_FILE/ows"
mf = []
for start in range(0, 20000, 5000):
    d = json.loads(S.get(f"minfile_{start}.json", MF + "?" + urllib.parse.urlencode({"service": "WFS", "version": "2.0.0", "request": "GetFeature",
        "typeName": "pub:WHSE_MINERAL_TENURE.MINFIL_MINERAL_FILE", "outputFormat": "json", "count": 5000, "startIndex": start, "sortBy": "OBJECTID",
        "propertyName": "MINFILE_NUMBER,MINFILE_NAME1,MINFILE_NAME2,STATUS_DESCRIPTION,COMMODITY_DESCRIPTION1,DEPOSIT_TYPE_DESCRIPTION1,LATITUDE_DECIMAL,LONGITUDE_DECIMAL"})))
    mf += [f["properties"] for f in d["features"]]
    if len(d["features"]) < 5000:
        break
mf_by = {re.sub(r"\s+", "", p["MINFILE_NUMBER"]): p for p in mf}
cat = json.loads(S.get("bc_minfile_pkg.json", "https://catalogue.data.gov.bc.ca/api/3/action/package_show?id=minfile-mineral-occurrence-database"))["result"]
summ = S.get("minfile_082ESE034.html", "https://minfile.gov.bc.ca/Summary.aspx?minfilno=082ESE034").decode("utf-8", "replace")
out["bc_minfile"] = {"wfs_rows": len(mf), "distinct_minfile_number": len(mf_by), "status": dict(C((p["STATUS_DESCRIPTION"] or "").strip() for p in mf).most_common(8)),
                     "catalogue_license": cat.get("license_title"), "summary_page_has_capsule_geology": "Capsule Geology" in summ,
                     "summary_page_chars": len(T.visible(summ))}
out["bc_copyright_terms"] = T.check("bc_copyright.html", "https://www2.gov.bc.ca/gov/content?id=1AAACC9C65754E4D89A118B875E0FBDA",
                                    ["It may not be reproduced or redistributed without the prior written permission of the Province of British Columbia."], keywords=["access only"])
on = json.loads(S.get("on_omi_pkg.json", "https://data.ontario.ca/api/3/action/package_show?id=mineral-deposit-inventory-of-ontario"))["result"]
out["ontario_omi"] = {"license": on.get("license_title"), "resources": [r.get("format") for r in on.get("resources", [])]}
out["mindat_terms_status"] = S.status("https://www.mindat.org/a/terms")

# 7. Joins --------------------------------------------------------------------------------------------------
J = {}
J["wikidata_p14486_to_mrds_dep_id"] = {"id_values": len(wd_pairs), "resolved": len(wd_hit), "items_resolved": len({r["qid"] for r, _, _ in wd_hit}),
                                       "name_ok": sum(1 for r, i, m in wd_hit if name_ok(r["label"], m["site_name"])),
                                       "with_both_coords": len(dists), "within_1km": sum(1 for d in dists if d <= 1), "within_10km": sum(1 for d in dists if d <= 10),
                                       "country": dict(C(m["country"] for _, _, m in wd_hit).most_common(6))}
cite = []
for x in mrds_raw:
    for mm in re.finditer(r"Min(?:e)?file[^0-9]{0,40}?(0\d\d[A-Z]{0,3} ?\d{3})", x["ref"], re.I):
        cite.append((x, re.sub(r"\s+", "", mm.group(1)).upper()))
cite_hit = [(x, n, mf_by[n]) for x, n in cite if n in mf_by]
J["mrds_ref_minfile_number_to_bc_minfile"] = {"mrds_rows_citing": len({x["dep_id"] for x, _ in cite}), "citations": len(cite), "resolved": len(cite_hit),
                                              "name_ok": sum(1 for x, n, p in cite_hit if name_ok(x["site_name"], p["MINFILE_NAME1"]) or name_ok(x["site_name"], p["MINFILE_NAME2"]))}
mf_pts = [{"id": re.sub(r"\s+", "", p["MINFILE_NUMBER"]), "name": (p["MINFILE_NAME1"] or "").strip(), "name2": (p["MINFILE_NAME2"] or "").strip(),
           "lat": p["LATITUDE_DECIMAL"], "lon": p["LONGITUDE_DECIMAL"]} for p in mf if p["LATITUDE_DECIMAL"] is not None]
g = Grid(mf_pts)
mrds_bc = [x for x in mrds if x["country"] == "Canada" and x["state"] == "British Columbia"]
bc_pairs = []
for x in mrds_bc:
    c = [(k, s) for k, s in g.near(x["lat"], x["lon"], 5) if name_ok(x["name"], s["name"]) or name_ok(x["name"], s["name2"])]
    if c:
        bc_pairs.append((x, c[0][1], round(c[0][0], 2)))
J["mrds_bc_to_minfile_name_5km"] = {"total": len(mrds_bc), "matched": len(bc_pairs)}

# MSHA metal/nonmetal -> MRDS (US) by normalised name, same state and <= 5 km
ST = {"Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA", "Colorado": "CO", "Connecticut": "CT", "Delaware": "DE", "Florida": "FL",
      "Georgia": "GA", "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL", "Indiana": "IN", "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA", "Maine": "ME",
      "Maryland": "MD", "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN", "Mississippi": "MS", "Missouri": "MO", "Montana": "MT", "Nebraska": "NE", "Nevada": "NV",
      "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY", "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR",
      "Pennsylvania": "PA", "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX", "Utah": "UT", "Vermont": "VT", "Virginia": "VA",
      "Washington": "WA", "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY", "Puerto Rico": "PR"}
mrds_us = [dict(x, st=ST.get(x["state"])) for x in mrds if x["country"] == "United States"]

# MSHA (or its predecessor MESA) mine ID written into an MRDS reference -> MSHA Mines register (exact 7-digit id)
msha_by = {m["MINE_ID"]: m for m in mines}
mcite = []
for x in mrds_raw:
    for mm in re.finditer(r"\b(?:MSHA|MESA)\b[^.;]{0,40}?\b(\d{7})\b", x["ref"]):
        mcite.append((x, mm.group(1)))
mhit = [(x, i, msha_by[i]) for x, i in mcite if i in msha_by]


def mdist(x, m):
    a, b, c, d = fnum(x["latitude"]), fnum(x["longitude"]), fnum(m["LATITUDE"]), fnum(m["LONGITUDE"])
    return None if None in (a, b, c, d) or c == 0 else km(a, b, c, -abs(d))


md = [mdist(x, m) for x, i, m in mhit]
J["mrds_ref_msha_mine_id_to_msha_register"] = {"mrds_rows_citing": len({x["dep_id"] for x, _ in mcite}), "citations": len(mcite), "distinct_ids": len({i for _, i in mcite}),
    "resolved": len(mhit), "state_agrees": sum(1 for x, i, m in mhit if ST.get(x["state"]) == m["STATE"]), "name_ok": sum(1 for x, i, m in mhit if name_ok(x["site_name"], m["CURRENT_MINE_NAME"])),
    "with_both_coords": sum(1 for d in md if d is not None), "within_5km": sum(1 for d in md if d is not None and d <= 5),
    "msha_status_of_resolved": dict(C(m["CURRENT_MINE_STATUS"] for _, _, m in mhit).most_common(6))}
gu = Grid(mrds_us)
mnm = [m for m in msha if m["cm"] == "M"]
ms_pairs, ms_geo = [], 0
for m in mnm:
    near = gu.near(m["lat"], m["lon"], 5)
    if near:
        ms_geo += 1
    c = [(k, s) for k, s in near if s["st"] == m["state"] and name_ok(m["name"], s["name"])]
    if c:
        ms_pairs.append((m, c[0][1], round(c[0][0], 2), len(c)))
J["msha_metal_nonmetal_to_mrds_name_state_5km"] = {"total_msha_mnm_with_coords": len(mnm), "any_mrds_within_5km": ms_geo, "matched": len(ms_pairs),
                                                     "distinct_mrds_matched": len({p[1]["id"] for p in ms_pairs}), "within_1km": sum(1 for p in ms_pairs if p[2] <= 1),
                                                     "msha_status_of_matched": dict(C(p[0]["status"] for p in ms_pairs).most_common(6)),
                                                     "mrds_dev_stat_of_matched": dict(C(p[1]["dev"] for p in ms_pairs).most_common(6))}
mrds_au = [x for x in mrds if x["country"] == "Australia"]
ga_g = Grid(mrds_au)
ga_pairs = []
for s in ga:
    c = [(k, x) for k, x in ga_g.near(s["lat"], s["lon"], 10) if name_ok(s["name"], x["name"])]
    if c:
        ga_pairs.append((s, c[0][1], round(c[0][0], 2)))
J["ga_critical_minerals_to_mrds_australia_name_10km"] = {"total_ga": len(ga), "mrds_australia_with_coords": len(mrds_au), "matched": len(ga_pairs),
                                                         "per_layer": dict(C(p[0]["layer"] for p in ga_pairs))}
us_pairs = []
for s in site_by.values():
    c = [(k, x) for k, x in gu.near(s["lat"], s["lon"], 5) if name_ok(s["name"], x["name"])]
    if c:
        us_pairs.append((s, c[0][1], round(c[0][0], 2)))
J["usmin_site_to_mrds_name_5km_same_publisher"] = {"total": len(site_by), "matched": len(us_pairs)}
out["joins"] = J

sample = {
    "wd_mrds": [{"qid": r["qid"], "label": r["label"], "dep_id": i, "mrds_name": m["site_name"], "mrds_country": m["country"], "mrds_state": m["state"],
                 "mrds_commod": m["commod1"], "km": round(km(r["lat"], r["lon"], fnum(m["latitude"]), fnum(m["longitude"])), 2) if r["lat"] is not None and fnum(m["latitude"]) is not None else None}
                for r, i, m in random.sample(wd_hit, min(10, len(wd_hit)))],
    "mrds_minfile": [{"dep_id": x["dep_id"], "mrds_name": x["site_name"], "minfile": n, "minfile_name": (p["MINFILE_NAME1"] or "").strip(), "minfile_name2": (p["MINFILE_NAME2"] or "").strip(),
                      "minfile_status": (p["STATUS_DESCRIPTION"] or "").strip(), "km": round(km(fnum(x["latitude"]), fnum(x["longitude"]), p["LATITUDE_DECIMAL"], p["LONGITUDE_DECIMAL"]), 2)} for x, n, p in cite_hit],
    "msha_mrds": [{"msha_mine_id": m["id"], "msha_name": m["name"], "msha_state": m["state"], "msha_status": m["status"], "msha_type": m["type"],
                   "dep_id": s["id"], "mrds_name": s["name"], "mrds_county": s["county"], "mrds_commod": s["commod"], "mrds_dev": s["dev"], "km": k, "candidates": n}
                  for m, s, k, n in random.sample(ms_pairs, min(20, len(ms_pairs)))],
    "mrds_msha_id": [{"dep_id": x["dep_id"], "mrds_name": x["site_name"], "mrds_state": x["state"], "mrds_county": x["county"], "cited_id": i,
                      "ref_snippet": re.search(r".{0,60}" + i + r".{0,20}", x["ref"]).group(0), "msha_name": m["CURRENT_MINE_NAME"], "msha_state": m["STATE"],
                      "msha_county": m["FIPS_CNTY_NM"], "msha_status": m["CURRENT_MINE_STATUS"], "km": (round(mdist(x, m), 2) if mdist(x, m) is not None else None)}
                     for x, i, m in random.sample(mhit, min(20, len(mhit)))],
    "ga_mrds": [{"ga_id": s["id"], "ga_name": s["name"], "ga_state": s["state"], "ga_commod": s["commod"], "dep_id": x["id"], "mrds_name": x["name"],
                 "mrds_commod": x["commod"], "mrds_dev": x["dev"], "km": k} for s, x, k in random.sample(ga_pairs, min(10, len(ga_pairs)))],
    "bc_name": [{"dep_id": x["id"], "mrds_name": x["name"], "minfile": s["id"], "minfile_name": s["name"], "km": k} for x, s, k in random.sample(bc_pairs, min(5, len(bc_pairs)))],
}
json.dump(sample, open(HC_FILE, "w"), indent=1, ensure_ascii=False)
out["handcheck_sample_written_to_cache"] = {k: len(v) for k, v in sample.items()}


def strkeys(o):
    if isinstance(o, dict):
        return {str(k): strkeys(v) for k, v in o.items()}
    if isinstance(o, list):
        return [strkeys(v) for v in o]
    return o


S.write(__file__, strkeys(out))
