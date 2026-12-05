#!/usr/bin/env python3
"""Round 39 (2026-12-05): bathing water sites. The federal German Bathing Water Directive layer (BfG INSPIRE GML, every
German EU bathing water with its EU bathing water identifier), Schleswig-Holstein's bathing-water master data (free-text
site description, known influences and possible pollution, keyed by the same identifier), North Rhine-Westphalia's
bathing-site file (LANUK, EU classification with the identifier), Ireland's EPA bathing water API (free-text
descriptions and annual assessments, Irish EU identifiers), and Natural Resources Wales' bathing waters layer. The
England Environment Agency API and every European Environment Agency host were tried and recorded. Writes
bathing_measure.json. Stdlib only.

No personal data is written: the sources name places, authorities and water bodies only.
"""
import collections, csv, io, json, math, os, random, re, sys, urllib.error, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as s
from termslib import check

out = {"run_date": "2026-12-05"}


def hav(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = math.sin((lat2 - lat1) * p / 2) ** 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2
    return 12742000 * math.asin(math.sqrt(a))


def utm32_to_wgs84(e, n):
    """ETRS89 / UTM zone 32N to lat/lon (Krueger series, adequate to well under a metre)."""
    a, f = 6378137.0, 1 / 298.257222101
    k0, e0, lon0 = 0.9996, 500000.0, math.radians(9)
    n_ = f / (2 - f)
    A = a / (1 + n_) * (1 + n_ ** 2 / 4 + n_ ** 4 / 64)
    b1, b2, b3 = n_ / 2 - 2 * n_ ** 2 / 3 + 37 * n_ ** 3 / 96, n_ ** 2 / 48 + n_ ** 3 / 15, 17 * n_ ** 3 / 480
    xi, eta = n / (k0 * A), (e - e0) / (k0 * A)
    xi_ = xi - sum(b * math.sin(2 * j * xi) * math.cosh(2 * j * eta) for j, b in ((1, b1), (2, b2), (3, b3)))
    eta_ = eta - sum(b * math.cos(2 * j * xi) * math.sinh(2 * j * eta) for j, b in ((1, b1), (2, b2), (3, b3)))
    chi = math.asin(math.sin(xi_) / math.cosh(eta_))
    d1, d2, d3 = 2 * n_ - 2 * n_ ** 2 / 3 - 2 * n_ ** 3, 7 * n_ ** 2 / 3 - 8 * n_ ** 3 / 5, 56 * n_ ** 3 / 15
    lat = chi + d1 * math.sin(2 * chi) + d2 * math.sin(4 * chi) + d3 * math.sin(6 * chi)
    lon = lon0 + math.atan(math.sinh(eta_) / math.cos(xi_))
    return math.degrees(lat), math.degrees(lon)


# 1. BfG: Badegewaesser-DE (Bathing Water Directive), INSPIRE Area Management GML
feed = s.get("bfg_bathing_feed.xml", "https://geoportal.bafg.de/inspire/download/AM/bathingWaters/datasetfeed.xml").decode("utf-8")
gml = s.get("bfg_bathing.gml", "https://geoportal.bafg.de/inspire/download/AM/bathingWaters/AM_bathingWaters-DE.gml", timeout=600).decode("utf-8")
bfg = {}
for blk in re.findall(r"<am:ManagementRestrictionOrRegulationZone .*?</am:ManagementRestrictionOrRegulationZone>", gml, flags=re.S):
    bid = re.search(r"<base2:identifier>([^<]+)</base2:identifier>", blk).group(1).strip()
    pos = re.search(r"<gml:pos>([-\d.]+) ([-\d.]+)</gml:pos>", blk)
    name = re.search(r"<gn:text>([^<]*)</gn:text>", blk)
    auth = re.search(r"<base2:organisationName>\s*<gco:CharacterString>([^<]*)</gco:CharacterString>", blk)
    begin = re.search(r"<gml:begin>.*?<gml:timePosition>([^<]*)</gml:timePosition>", blk, flags=re.S)
    life = re.search(r"<am:beginLifespanVersion>([^<]*)</am:beginLifespanVersion>", blk)
    bfg[bid] = {"name": name.group(1) if name else "", "lat": float(pos.group(1)) if pos else None, "lon": float(pos.group(2)) if pos else None,
                "authority": auth.group(1) if auth else "", "designated": begin.group(1)[:10] if begin else "", "lifespan_begin": life.group(1)[:10] if life else ""}
prefix = collections.Counter(re.match(r"^(DE[A-Z]{2})", k).group(1) if re.match(r"^DE[A-Z]{2}", k) else "other" for k in bfg)
out["bfg_germany"] = {
    "feed_updated": (re.findall(r"<updated>([^<]+)</updated>", feed) or [None])[0],
    "features": len(re.findall(r"<am:ManagementRestrictionOrRegulationZone ", gml)), "distinct_identifiers": len(bfg),
    "identifier_scheme_euProtectedAreaCode": gml.count("<base2:identifierScheme>euProtectedAreaCode</base2:identifierScheme>"),
    "by_state_prefix": dict(prefix.most_common()), "with_point": sum(1 for v in bfg.values() if v["lat"] is not None),
    "competent_authorities": len({v["authority"] for v in bfg.values()}),
    "lifespan_begin_values": dict(collections.Counter(v["lifespan_begin"] for v in bfg.values()).most_common(5)),
    "designated_since_2020": sum(1 for v in bfg.values() if v["designated"] >= "2020"),
}

# 2. Schleswig-Holstein: Badegewaesser Stammdaten (pipe-separated, ISO-8859-1, no header; field names from the
# Frictionless resource the portal publishes next to it)
schema = json.loads(s.get("sh_stammdaten_schema.json", "https://opendata.schleswig-holstein.de/dataset/8049b860-6d5c-4ad8-a584-43bec41a6220/resource/13269a62-71af-499e-b4b2-e28882c4d6c1/download/badegewasser-stammdaten-aktuell.json"))
cols = [f["name"] for f in schema["schema"]["fields"]]
raw = s.get("sh_stammdaten.csv", "https://efi2.schleswig-holstein.de/bg/opendata/v_badegewaesser_odata.csv").decode("iso8859-1")
sh = {}
bad_rows = 0
for row in csv.reader(io.StringIO(raw), delimiter="|", quotechar='"'):
    if len(row) != len(cols):
        bad_rows += 1
        continue
    r = dict(zip(cols, row))
    sh[r["BADEGEWAESSERID"]] = r
TEXT = ("BADESTELLENINFORMATION", "AUSWIRKUNGEN_AUF_BADEGEWAESSER", "MOEGLICHEBELASTUNGEN", "WEITEREBESCHREIBUNG")
rx = {
    "names_cyanobacteria_or_blue_green_algae": re.compile(r"cyanobakter|blaualge", re.I),
    "names_cercariae": re.compile(r"zerkarie", re.I),
    "names_sewage_or_treatment_plant": re.compile(r"kläranlage|abwasser|mischwasser|regenwasser|einleit", re.I),
    "names_waterfowl_or_animals": re.compile(r"vögel|wasservög|möwe|gänse|enten|tiere|hunde", re.I),
    "names_agriculture_or_runoff": re.compile(r"landwirtschaft|abschwemm|gülle|dünge", re.I),
    "states_no_known_impact": re.compile(r"keine auswirkungen", re.I),
    "names_a_lifeguard_or_dlrg": re.compile(r"dlrg|rettungs|badeaufsicht", re.I),
    "states_a_distance_in_m_or_km": re.compile(r"\b\d+[.,]?\d*\s?(m|km)\b"),
}
alltext = {k: " ".join(r[f] for f in TEXT if r[f]) for k, r in sh.items()}
withdrawn = sum(1 for r in sh.values() if r["EUABMELDUNG"].strip())
klass = s.get("sh_einstufung.csv", "https://efi2.schleswig-holstein.de/bg/opendata/v_einstufung_odata.csv").decode("iso8859-1")
kl = [r for r in csv.reader(io.StringIO(klass), delimiter="|") if len(r) >= 4]
out["sh_schleswig_holstein"] = {
    "rows": len(sh), "rows_with_wrong_field_count": bad_rows, "columns": cols,
    "category": dict(collections.Counter(r["GEWAESSERKATEGORIE"] for r in sh.values()).most_common()),
    "withdrawn_from_eu_list": withdrawn, "registered_since_2020": sum(1 for r in sh.values() if r["EUANMELDUNG"][-4:] >= "2020"),
    "free_text": {f: {"rows": sum(1 for r in sh.values() if r[f].strip()), "chars": sum(len(r[f]) for r in sh.values())} for f in TEXT},
    "free_text_regex_hits_rows": {k: sum(1 for t in alltext.values() if p.search(t)) for k, p in rx.items()},
    "profile_review_rows": len(kl), "profile_review_sites": len({r[0] for r in kl}),
    "profile_review_newest_to_year": max(r[2] for r in kl if r[2].isdigit()),
    "profile_review_classes": dict(collections.Counter(r[3] for r in kl).most_common(6)),
}

# 3. North Rhine-Westphalia: LANUK bathing sites with the 2025 EU classification
z = zipfile.ZipFile(io.BytesIO(s.get("nrw2025.zip", "https://www.opengeodata.nrw.de/produkte/umwelt_klima/wasser/oberflaechengewaesser/badegewaesser/Badegewaesser-NRW-2025_EPSG25832_GeoPackage.zip")))
rows = s.xlsx_rows(z.read("badestellen_nrw_2025.xlsx"))
nrw = [dict(zip(rows[0], r)) for r in rows[1:]]
out["nrw_north_rhine_westphalia"] = {
    "zip_members": z.namelist(), "rows": len(nrw), "columns": rows[0],
    "distinct_bathingwaterid": len({r["bathingwaterid"] for r in nrw if r.get("bathingwaterid")}),
    "assessment_year": dict(collections.Counter(str(r.get("jahr")) for r in nrw)),
    "classification": dict(collections.Counter(str(r.get("eu_guete_bezeichnung")) for r in nrw).most_common()),
}

# 4. Ireland EPA bathing water API (locations; alerts)
ie = []
page = 1
while True:
    d = json.loads(s.get(f"ie_locations_p{page}.json", f"https://data.epa.ie/bw/api/v1/locations?page={page}&per_page=100"))
    ie += d["list"]
    if len(ie) >= d["count"] or not d["list"]:
        break
    page += 1
alerts = json.loads(s.get("ie_alerts.json", "https://data.epa.ie/bw/api/v1/alerts?page=1&per_page=100"))
ident = [r for r in ie if (r.get("beach_type") or "").startswith("Identified")]
ie_text = ("beach_description", "annual_water_quality_assessment", "reason_for_all_season_bathing_restriction")
out["ireland_epa"] = {
    "count_reported": d["count"], "rows": len(ie), "identified": len(ident),
    "beach_id_shape_IE": sum(1 for r in ie if re.match(r"^IE[A-Z]{2}BW[A-Z]\d", r.get("beach_id") or "")),
    "free_text": {f: {"rows": sum(1 for r in ie if r.get(f)), "chars": sum(len(r.get(f) or "") for r in ie)} for f in ie_text},
    "current_classification_year": dict(collections.Counter(str(r.get("current_annual_classification_year")) for r in ident)),
    "current_classification": dict(collections.Counter(str(r.get("current_annual_water_quality_classification")) for r in ident).most_common()),
    "short_term_pollution_risk_yes": sum(1 for r in ident if r.get("short_term_pollution_risk") == "Yes"),
    "all_season_restriction_yes": sum(1 for r in ident if r.get("has_all_season_bathing_restriction_in_place") == "Yes"),
    "with_profile_pdf_url": sum(1 for r in ident if r.get("beach_profile_url")),
    "alerts_open_now": alerts.get("count"),
}

# 5. Natural Resources Wales bathing waters (DataMapWales WFS)
wl = json.loads(s.get("wales_bathing.json", "https://datamap.gov.wales/geoserver/ows?service=WFS&version=2.0.0&request=GetFeature&typeNames=geonode:nrw_bathing_waters&outputFormat=application/json"))
wf = [f["properties"] for f in wl["features"]]
out["wales_nrw"] = {"features": len(wf), "fields": sorted(wf[0].keys()) if wf else [],
                    "classification": dict(collections.Counter(str(p.get("classification")) for p in wf).most_common()),
                    "designated_since_2020": sum(1 for p in wf if (p.get("year_of_designation") or 0) >= 2020)}

# 6. Hosts that did not serve data on 2026-12-05
probe = {}
for name, url in (("ea_bathing_water_api", "https://environment.data.gov.uk/doc/bathing-water.json?_pageSize=2"),
                  ("ea_bwq_profiles", "https://environment.data.gov.uk/bwq/profiles/"),
                  ("eea_discodata", "https://discodata.eea.europa.eu/"),
                  ("eea_sdi_catalogue", "https://sdi.eea.europa.eu/catalogue/srv/api/search/records/_search"),
                  ("eea_water_discomap", "https://water.discomap.eea.europa.eu/arcgis/rest/services?f=json")):
    body, err = s.try_get(f"probe_{name}.html", url)
    probe[name] = {"url": url, "result": err or "HTTP 200",
                   "page_title": (re.search(r"<title>([^<]*)</title>", body.decode("utf-8", "replace")) or [None, None])[1] if body else None,
                   "body_says_too_many_requests": bool(body and b"too many requests" in body.lower())}
out["unavailable_hosts"] = probe

# 7. Joins
def join(left_ids, label):
    m = sorted(k for k in left_ids if k in bfg)
    return {"cited": len(left_ids), "resolve_to_bfg": len(m), "missing_sample": sorted(k for k in left_ids if k not in bfg)[:10]}, m

sh_active = {k for k, r in sh.items() if not r["EUABMELDUNG"].strip()}
j1, m1 = join(set(sh), "sh")
j1["active_cited"] = len(sh_active)
j1["active_resolve_to_bfg"] = sum(1 for k in sh_active if k in bfg)
j1["bfg_DESH_records"] = prefix.get("DESH", 0)
d1 = []
for k in m1:
    try:
        d1.append(hav(float(sh[k]["GEOGR_BREITE"].replace(",", ".")), float(sh[k]["GEOGR_LAENGE"].replace(",", ".")), bfg[k]["lat"], bfg[k]["lon"]))
    except (ValueError, TypeError):
        pass
d1.sort()
j1["distance_m"] = {"pairs": len(d1), "p50": round(d1[len(d1) // 2], 1), "p90": round(d1[int(0.9 * (len(d1) - 1))], 1), "within_250_m": sum(1 for x in d1 if x <= 250)}
out["join_sh_bfg"] = j1

nrw_ids = {r["bathingwaterid"]: r for r in nrw if r.get("bathingwaterid")}
j2, m2 = join(set(nrw_ids), "nrw")
j2["bfg_DENW_records"] = prefix.get("DENW", 0)
d2 = []
for k in m2:
    lat, lon = utm32_to_wgs84(float(nrw_ids[k]["e32"]), float(nrw_ids[k]["n32"]))
    d2.append(hav(lat, lon, bfg[k]["lat"], bfg[k]["lon"]))
d2.sort()
j2["distance_m"] = {"pairs": len(d2), "p50": round(d2[len(d2) // 2], 1), "p90": round(d2[int(0.9 * (len(d2) - 1))], 1), "within_250_m": sum(1 for x in d2 if x <= 250)}
out["join_nrw_bfg"] = j2

random.seed(20261205)
pairs = {"sh_bfg": [], "nrw_bfg": []}
for k in random.sample(m1, 20):
    r = sh[k]
    pairs["sh_bfg"].append({"id": k, "sh_name": r["BADEGEWAESSERNAME"], "sh_gemeinde": r["GEMEINDE"], "sh_kreis": r["KREIS"],
                            "bfg_name": bfg[k]["name"], "bfg_authority": bfg[k]["authority"],
                            "distance_m": round(hav(float(r["GEOGR_BREITE"].replace(",", ".")), float(r["GEOGR_LAENGE"].replace(",", ".")), bfg[k]["lat"], bfg[k]["lon"]), 1),
                            "sh_description": r["BADESTELLENINFORMATION"][:160]})
for k in random.sample(m2, 20):
    r = nrw_ids[k]
    lat, lon = utm32_to_wgs84(float(r["e32"]), float(r["n32"]))
    pairs["nrw_bfg"].append({"id": k, "nrw_site": r["messstelle_bezeichnung"], "nrw_water": r["badegewaesser_bezeichnung"],
                             "nrw_class_2025": r["eu_guete_bezeichnung"], "bfg_name": bfg[k]["name"], "bfg_authority": bfg[k]["authority"],
                             "distance_m": round(hav(lat, lon, bfg[k]["lat"], bfg[k]["lon"]), 1)})
json.dump(pairs, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "bathing_handcheck_pairs.json"), "w"), indent=1, ensure_ascii=False)
out["handcheck_pairs_written_to"] = "bathing_handcheck_pairs.json"

# 8. Terms
out["terms"] = {
    "bfg": check("terms_bfg.xml", "https://geoportal.bafg.de/inspire/download/AM/bathingWaters/datasetfeed.xml",
                 ['Dieser Datensatz kann gemäß der Lizenz "Creative Commons Namensnennung – 4.0 International (CC BY 4.0)" (https://creativecommons.org/licenses/by/4.0/) genutzt werden.']),
    "sh": check("terms_sh.html", "https://opendata.schleswig-holstein.de/dataset/8049b860-6d5c-4ad8-a584-43bec41a6220",
                ["Lizenz: Creative Commons Namensnennung – 4.0 International (CC BY 4.0) (Sozialministerium S-H)"]),
    "ireland": check("terms_ie.html", "https://data.epa.ie/api-list/bathing-water-open-data/",
                     ["The data provided in the API is licensed under a Creative Commons Attribution 4.0 International License"]),
    "cc_by": check("terms_ccby.html", "https://creativecommons.org/licenses/by/4.0/",
                   ["Share — copy and redistribute the material in any medium or format for any purpose, even commercially."]),
    "nrw_portal_root": check("terms_nrw.html", "https://www.opengeodata.nrw.de/produkte/", [], keywords=("lizenz", "licen")),
    "wales_capabilities": check("terms_wales.xml", "https://datamap.gov.wales/geoserver/ows?service=WFS&version=2.0.0&request=GetCapabilities", [], keywords=("licence", "open government")),
}
s.write(__file__, out)
