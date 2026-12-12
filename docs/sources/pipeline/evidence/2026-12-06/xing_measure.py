"""Round 40 (2026-12-06) scout: highway-rail-grade-crossings. Stdlib only; run with python3 -I and SCOUT_CACHE set.

Members measured: FRA crossing inventory (Form 71, current, data.transportation.gov m2f8-22s6, structured), FRA
highway-rail grade crossing incident reports (Form 57, 7wn6-i5b9, typed fields plus a railroad narrative), the
Caltrans / CPUC Highway Rail Crossing layer (data.ca.gov, DOT and CPUC crossing numbers), the DelDOT railroad
crossing layer (data.delaware.gov uryq-y4vw) and the Transport Canada grade crossings inventory (open.canada.ca).
Form 57 user age and gender are not read; narratives are only matched against patterns, never copied.
"""
import collections, csv, io, json, math, os, random, re, sys, urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as S
import termslib as T

out = {"run_date": "2026-12-06"}
rng = random.Random(20261206)
DOT = "https://data.transportation.gov"
XID = re.compile(r"^\d{6}[A-Z]$")


def soql(name, ds, q, fmt="json"):
    url = f"{DOT}/resource/{ds}.{fmt}?" + urllib.parse.urlencode(q)
    b = S.get(name, url, timeout=600)
    return json.loads(b) if fmt == "json" else list(csv.DictReader(io.StringIO(b.decode("utf-8", "replace"))))


def km(a, b):
    (la1, lo1), (la2, lo2) = a, b
    p = math.pi / 180
    h = math.sin((la2 - la1) * p / 2) ** 2 + math.cos(la1 * p) * math.cos(la2 * p) * math.sin((lo2 - lo1) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def fnum(x):
    try:
        v = float(x)
        return v if v != 0 else None
    except (TypeError, ValueError):
        return None


# 1. FRA crossing inventory (Form 71), current -----------------------------------------------------------
meta71 = json.loads(S.get("fra71_meta.json", f"{DOT}/api/views/m2f8-22s6.json"))
agg = lambda name, sel, grp=None, where=None: soql(name, "m2f8-22s6", {k: v for k, v in {"$select": sel, "$group": grp, "$where": where, "$limit": 5000}.items() if v})
inv = {
    "license": meta71.get("license"), "attribution": meta71.get("attribution"), "columns": len(meta71["columns"]),
    "rows_updated_at_epoch": meta71.get("rowsUpdatedAt"),
    "count": agg("fra71_count.json", "count(*) AS n, count(distinct crossingid) AS ids, max(revisiondate) AS newest_revision, min(revisiondate) AS oldest_revision"),
    "by_position": agg("fra71_pos.json", "crossingposition, count(*) AS n", "crossingposition"),
    "by_type": agg("fra71_type.json", "crossingtype, count(*) AS n", "crossingtype"),
    "by_closed": agg("fra71_closed.json", "crossingclosed, count(*) AS n", "crossingclosed"),
    "with_railroad_narrative": agg("fra71_rrn.json", "count(*) AS n", where="railroadnarrative IS NOT NULL"),
    "with_state_narrative": agg("fra71_stn.json", "count(*) AS n", where="statenarrative IS NOT NULL"),
    "with_latlong": agg("fra71_ll.json", "count(*) AS n", where="latitude IS NOT NULL"),
    "with_aadt": agg("fra71_aadt.json", "count(*) AS n", where="annualaveragedailytrafficcount IS NOT NULL"),
}
inv["states"] = len(agg("fra71_states.json", "statename, count(*) AS n", "statename"))
out["fra_inventory"] = inv
rows71 = []
for off in range(0, 1000000, 50000):  # one 439k-row request was cut off by the remote end; page it instead
    page = soql(f"fra71_ids_{off}.csv", "m2f8-22s6", {"$select": "crossingid,statename,countyname,cityname,street,highwayname,railroadcode,crossingclosed,crossingposition,crossingtype,latitude,longitude,revisiondate",
                                                    "$order": "crossingid", "$limit": 50000, "$offset": off}, fmt="csv")
    rows71 += page
    if len(page) < 50000:
        break
by_id = {}
for r in rows71:
    by_id.setdefault(r["crossingid"].strip().upper(), r)
out["fra_inventory_ids"] = {"rows_downloaded": len(rows71), "distinct_ids": len(by_id), "ids_matching_6digits_letter": sum(1 for k in by_id if XID.match(k)),
                            "california_rows": sum(1 for r in by_id.values() if r["statename"] == "CALIFORNIA"), "delaware_rows": sum(1 for r in by_id.values() if r["statename"] == "DELAWARE")}

# 2. FRA Form 57 incident reports --------------------------------------------------------------------
meta57 = json.loads(S.get("fra57_meta.json", f"{DOT}/api/views/7wn6-i5b9.json"))
a57 = lambda name, sel, grp=None, where=None: soql(name, "7wn6-i5b9", {k: v for k, v in {"$select": sel, "$group": grp, "$where": where, "$limit": 5000}.items() if v})
f57 = {
    "license": meta57.get("license"), "attribution": meta57.get("attribution"),
    "count": a57("fra57_count.json", "count(*) AS n, count(distinct gradecrossingid) AS crossings, min(date) AS oldest, max(date) AS newest, sum(totalkilledform57) AS killed, sum(totalinjuredform57) AS injured"),
    "with_narrative": a57("fra57_narr.json", "count(*) AS n", where="narrative IS NOT NULL"),
    "by_year_since_2015": a57("fra57_years.json", "year, count(*) AS n", "year", "year >= '2015'"),
    "by_highway_user_since_2020": a57("fra57_user.json", "highwayuser, count(*) AS n", "highwayuser", "year >= '2020'"),
}
out["fra_form57"] = f57
inc = soql("fra57_ids.csv", "7wn6-i5b9", {"$select": "reportkey,gradecrossingid,year,statename", "$where": "year >= '2015'", "$limit": 200000}, fmt="csv")
ids57 = {r["gradecrossingid"].strip().upper() for r in inc if r["gradecrossingid"].strip()}
out["fra_form57_join_inventory"] = {"incidents_since_2015": len(inc), "with_crossing_id": sum(1 for r in inc if r["gradecrossingid"].strip()),
                                    "distinct_crossing_ids": len(ids57), "ids_in_current_inventory": sum(1 for i in ids57 if i in by_id),
                                    "incidents_whose_id_resolves": sum(1 for r in inc if r["gradecrossingid"].strip().upper() in by_id)}
# Narrative sample: the 300 newest incidents that carry one; patterns only, nothing copied.
narr = soql("fra57_narr_sample.json", "7wn6-i5b9", {"$select": "reportkey,date,narrative", "$where": "narrative IS NOT NULL", "$order": "date DESC", "$limit": 300})
NRX = {
    "gates_down_or_around": r"gates? (?:were |was )?(?:down|lowered|activated)|around (?:the )?(?:lowered )?gates?",
    "stopped_or_stalled_on_track": r"stopped on|stalled|stuck|fouling|on the tracks?",
    "pedestrian_or_trespasser": r"pedestrian|trespass|on foot|walking",
    "emergency_brake": r"emergency(?: brake| application)?",
    "horn_bell": r"\bhorn\b|\bbell\b",
    "speed_mph": r"\b\d{1,3}\s*mph\b",
    "vehicle_kind": r"\b(?:truck|tractor[- ]trailer|semi|car|suv|van|pickup|bus|motorcycle)\b",
    "names_crossing_id": r"\b\d{6}[A-Z]\b",
}
out["fra_form57_narratives"] = {"sampled": len(narr), "newest": narr[0]["date"][:10] if narr else None, "oldest": narr[-1]["date"][:10] if narr else None,
                                "chars": sum(len(n["narrative"]) for n in narr), "median_chars": sorted(len(n["narrative"]) for n in narr)[len(narr) // 2] if narr else 0,
                                "pattern_hits": {k: sum(1 for n in narr if re.search(v, n["narrative"], re.I)) for k, v in NRX.items()}}

# 3. Caltrans / CPUC Highway Rail Crossing layer -------------------------------------------------------
CT = "https://caltrans-gis.dot.ca.gov/arcgis/rest/services/CHrailroad/Highway_Rail_Crossing/FeatureServer/0/query"
ct = []
for off in range(0, 40000, 2000):
    q = {"where": "1=1", "outFields": "DOT_Crossing_Number,CPUC_Crossing_Number,RSSIMS_Crossing_ID,Roadway_Name,City_or_Town,County,Crossing_Status,Grade_Type,Private_Crossing,Primary_Operating_Rail_Org,Latitude,Longitude,Warning_Devices_Category",
         "returnGeometry": "false", "orderByFields": "OBJECTID", "resultOffset": off, "resultRecordCount": 2000, "f": "json"}
    page = json.loads(S.get(f"caltrans_xing_{off}.json", CT + "?" + urllib.parse.urlencode(q)))
    feats = [f["attributes"] for f in page.get("features", [])]
    ct += feats
    if len(feats) < 2000:
        break
ckan = json.loads(S.get("caltrans_ckan.json", "https://data.ca.gov/api/3/action/package_show?id=highway-rail-crossing"))["result"]
def dotno(s):
    s = (s or "").strip().upper().replace("-", "").replace(" ", "")
    return s if XID.match(s) else None
ct_ids = [dotno(r["DOT_Crossing_Number"]) for r in ct]
ct_res = [(r, by_id[i]) for r, i in zip(ct, ct_ids) if i and i in by_id]
d_ct = [km((fnum(r["Latitude"]), fnum(r["Longitude"])), (fnum(f["latitude"]), fnum(f["longitude"]))) for r, f in ct_res
        if fnum(r["Latitude"]) and fnum(r["Longitude"]) and fnum(f["latitude"]) and fnum(f["longitude"])]
d_ct.sort()
out["caltrans"] = {"license_id": ckan.get("license_id"), "license_title": ckan.get("license_title"), "license_url": ckan.get("license_url"), "organization": ckan.get("organization", {}).get("title"),
                   "metadata_modified": ckan.get("metadata_modified"), "rows": len(ct), "with_cpuc_number": sum(1 for r in ct if (r["CPUC_Crossing_Number"] or "").strip()),
                   "with_dot_number_raw": sum(1 for r in ct if (r["DOT_Crossing_Number"] or "").strip()), "with_valid_dot_number": sum(1 for i in ct_ids if i),
                   "distinct_valid_dot_numbers": len({i for i in ct_ids if i}), "dot_number_in_fra_inventory": len(ct_res),
                   "resolved_fra_state_california": sum(1 for _, f in ct_res if f["statename"] == "CALIFORNIA"),
                   "resolved_fra_closed_yes_but_state_open": sum(1 for r, f in ct_res if f["crossingclosed"] == "Yes" and r["Crossing_Status"] == "Open"),
                   "resolved_with_form57_incident_since_2015": sum(1 for _, f in ct_res if f["crossingid"] in ids57),
                   "fra_open_california_ids_not_in_state_layer": len({k for k, f in by_id.items() if f["statename"] == "CALIFORNIA" and f["crossingclosed"] == "No"} - {i for i in ct_ids if i}),
                   "distance_km_p50": round(d_ct[len(d_ct) // 2], 3) if d_ct else None, "distance_km_p90": round(d_ct[int(len(d_ct) * 0.9)], 3) if d_ct else None,
                   "within_0_5_km": sum(1 for d in d_ct if d <= 0.5), "with_both_coordinates": len(d_ct),
                   "status": collections.Counter(r["Crossing_Status"] for r in ct).most_common(), "grade_type": collections.Counter(r["Grade_Type"] for r in ct).most_common(6),
                   "warning_devices": collections.Counter(r["Warning_Devices_Category"] for r in ct).most_common(8)}

# 4. DelDOT railroad crossing layer (data.delaware.gov) ---------------------------------------------------
de = json.loads(S.get("deldot_xing.json", "https://data.delaware.gov/resource/uryq-y4vw.json?$limit=50000"))
de_meta = json.loads(S.get("deldot_meta.json", "https://data.delaware.gov/api/views/uryq-y4vw.json"))
de_ids = [dotno(r.get("crossing")) for r in de]
de_res = [(r, by_id[i]) for r, i in zip(de, de_ids) if i and i in by_id]
d_de = sorted(km((r["the_geom"]["coordinates"][1], r["the_geom"]["coordinates"][0]), (fnum(f["latitude"]), fnum(f["longitude"]))) for r, f in de_res
              if r.get("the_geom") and fnum(f["latitude"]) and fnum(f["longitude"]))
out["deldot"] = {"rows": len(de), "with_valid_dot_number": sum(1 for i in de_ids if i), "distinct_valid_dot_numbers": len({i for i in de_ids if i}),
                 "dot_number_in_fra_inventory": len(de_res), "resolved_fra_closed_yes": sum(1 for _, f in de_res if f["crossingclosed"] == "Yes"), "resolved_fra_state_delaware": sum(1 for _, f in de_res if f["statename"] == "DELAWARE"),
                 "distance_km_p50": round(d_de[len(d_de) // 2], 3) if d_de else None, "within_0_5_km": sum(1 for d in d_de if d <= 0.5), "with_both_coordinates": len(d_de),
                 "newest_date": max((r.get("date") or "")[:10] for r in de), "rr_company": collections.Counter(r.get("rr_company") for r in de).most_common(8),
                 "with_remarks": sum(1 for r in de if r.get("remarks")), "rows_updated_at_epoch": de_meta.get("rowsUpdatedAt"),
                 "esri_endpoint": (de_meta.get("metadata", {}).get("custom_fields", {}).get("Location Intelligence", {}) or {}).get("ESRIAPIEndpoint")}

# 5. Transport Canada grade crossings inventory (open.canada.ca) -----------------------------------------
pkg = json.loads(S.get("tc_ckan.json", "https://open.canada.ca/data/api/action/package_show?id=d0f54727-6c0b-4e5a-aa04-ea1463cf9f4c"))["result"]
tcb = S.get("tc_grade_crossings_2023.csv", "https://open.canada.ca/data/dataset/d0f54727-6c0b-4e5a-aa04-ea1463cf9f4c/resource/a53fda5b-134f-449d-a639-9b896065fc21/download/en-grade-crossing-inventory-2023-update.csv")
tc = list(csv.DictReader(io.StringIO(tcb.decode("utf-8-sig", "replace"))))
out["transport_canada"] = {"license_id": pkg.get("license_id"), "license_title": pkg.get("license_title"), "license_url": pkg.get("license_url"), "org": pkg.get("organization", {}).get("name"),
                           "metadata_modified": pkg.get("metadata_modified"), "resources": [r.get("name") if isinstance(r.get("name"), str) else (r.get("name_translated") or {}).get("en") for r in pkg["resources"]],
                           "columns": list(tc[0].keys()) if tc else [], "rows": len(tc), "distinct_tc_number": len({r["TC Number"] for r in tc}),
                           "province": collections.Counter(r["Province"] for r in tc).most_common(), "access": collections.Counter(r["Access"] for r in tc).most_common(),
                           "jurisdiction": collections.Counter(r["Jurisdiction"] for r in tc).most_common(), "protection": collections.Counter(r["Protection"] for r in tc).most_common(8),
                           "with_accidents": sum(1 for r in tc if (r["Accidents"] or "0") not in ("0", "")), "accidents_total": sum(int(r["Accidents"]) for r in tc if (r["Accidents"] or "").isdigit()),
                           "railway_companies": len({r["Railway Company"].strip() for r in tc})}

# 6. Hand check: 12 Caltrans and 8 DelDOT seeded pairs ------------------------------------------------------
hc = []
for src, pairs, k in (("caltrans", ct_res, 12), ("deldot", de_res, 8)):
    for r, f in rng.sample(sorted(pairs, key=lambda p: p[1]["crossingid"]), k):
        if src == "caltrans":
            s = {"dot": f["crossingid"], "cpuc": r["CPUC_Crossing_Number"], "state_road": r["Roadway_Name"], "state_city": r["City_or_Town"], "state_county": r["County"], "state_rail": r["Primary_Operating_Rail_Org"], "state_status": r["Crossing_Status"]}
            pt = (fnum(r["Latitude"]), fnum(r["Longitude"]))
        else:
            s = {"dot": f["crossingid"], "state_road": r.get("location"), "state_county": r.get("county"), "state_rail": r.get("rr_company")}
            pt = (r["the_geom"]["coordinates"][1], r["the_geom"]["coordinates"][0]) if r.get("the_geom") else (None, None)
        fp = (fnum(f["latitude"]), fnum(f["longitude"]))
        s.update({"source": src, "fra_street": f["street"], "fra_highway": f["highwayname"], "fra_city": f["cityname"], "fra_county": f["countyname"], "fra_railroad": f["railroadcode"],
                  "fra_closed": f["crossingclosed"], "fra_position": f["crossingposition"], "km_apart": round(km(pt, fp), 3) if all(pt) and all(fp) else None})
        hc.append(s)
out["handcheck_pairs"] = hc

# 7. Terms ---------------------------------------------------------------------------------------------
out["terms"] = [
    T.check("terms_usa_gov_copyright.html", "https://www.usa.gov/government-copyright", ["Government work is something created by a U.S. government officer or employee as part of their official duties."]),
    T.check("terms_ogl_canada.html", "https://open.canada.ca/en/open-government-licence-canada", ["You are free to: Copy, modify, publish, translate, adapt, distribute or otherwise use the Information in any medium, mode or format for any lawful purpose."]),
    T.check("terms_delaware_https.html", "https://opendatacouncil.delaware.gov/open-data-portal-terms-of-service/",
            ["All data that has been published on the Open Data Portal has been determined to be public data by the agency providing the data."], keywords=("license", "commercial", "redistribut")),
    # data.ca.gov/pages/terms-of-use answers 404; the dataset page states the licence.
    T.check("terms_data_ca_gov_xing.html", "https://data.ca.gov/dataset/highway-rail-crossing", ["Created March 29, 2025 at 11:16 AM (UTC+00:00) License Creative Commons Attribution"]),
]
S.write(__file__, out)
