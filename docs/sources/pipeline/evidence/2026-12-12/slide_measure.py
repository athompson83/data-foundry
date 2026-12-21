"""Round 41 (2026-12-12) scout: landslides. Stdlib only; run with python3 -I -B and SCOUT_CACHE set.

Members measured: NASA Global Landslide Catalog export (free-text event descriptions, data.nasa.gov legacy CSV),
USGS U.S. Landslide Inventory v3 points (structured, ArcGIS FeatureServer), NOAA NCEI Storm Events "Debris Flow"
rows (free-text narratives), Oregon DOGAMI SLIDO historic landslide points (structured), Wikidata landslide items
(structured, CC0). Read but parked: BGS National Landslide Database (full dataset licensed, price on application);
COOLR viewer host maps.nccs.nasa.gov (unreachable from this egress).
Joins measured: NCEI debris flow to GLC and to USGS inventory points by date (+/-1 day) and distance (candidate);
USGS points of the 'NASA' inventory to GLC events by date and distance (compiled copy); SLIDO dated points to NCEI
Oregon debris flows; Wikidata to GLC. Narratives and descriptions are counted and sampled for the hand check only;
the committed JSON keeps short snippets of agency narratives, not news text, and no person names are counted.
"""
import collections, csv, datetime, gzip, io, json, math, os, random, re, sys, time, urllib.error, urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as S
import termslib as T

out = {"run_date": "2026-12-12"}
csv.field_size_limit(10**8)
random.seed(20261212)
HC_FILE = os.path.join(os.environ.get("SCOUT_CACHE", "/tmp"), "slide_handcheck_sample.json")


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


def q(base, **kw):
    kw.setdefault("f", "json")
    return base + "/query?" + urllib.parse.urlencode(kw)


def arcgis_all(prefix, base, where, fields, page=2000, cap=40):
    rows, off = [], 0
    for _ in range(cap):
        d = json.loads(S.get(f"{prefix}_{off}.json", q(base, where=where, outFields=fields, returnGeometry="false", resultOffset=off, resultRecordCount=page, orderByFields="OBJECTID")))
        feats = [f["attributes"] for f in d.get("features", [])]
        rows += feats
        if not feats or not d.get("exceededTransferLimit"):
            break
        off += len(feats)
    return rows


def stats(prefix, base, field, where="1=1"):
    st = json.dumps([{"statisticType": "count", "onStatisticField": "OBJECTID", "outStatisticFieldName": "n"}])
    d = json.loads(S.get(prefix, q(base, where=where, outStatistics=st, groupByFieldsForStatistics=field)))
    return dict(sorted(((f["attributes"][field], f["attributes"]["n"]) for f in d["features"]), key=lambda x: -x[1]))


def count(prefix, base, where):
    return json.loads(S.get(prefix, q(base, where=where, returnCountOnly="true")))["count"]


def sparql(name, query):
    url = "https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": query, "format": "json"})
    # query.wikidata.org rate-limits this egress to one request a minute (HTTP 429); wait and retry.
    for attempt in range(8):
        try:
            return json.loads(S.get(name, url, accept="application/sparql-results+json"))["results"]["bindings"]
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 7:
                raise
            time.sleep(70)


class Grid:
    """Points bucketed by date and 0.5-degree cell for date +/- days and distance lookups."""

    def __init__(self, rows):
        self.b = collections.defaultdict(list)
        for r in rows:
            self.b[(r["date"], int(r["lat"] // 0.5), int(r["lon"] // 0.5))].append(r)

    def near(self, r, days, kmax):
        res = []
        for dd in range(-days, days + 1):
            d = r["date"] + datetime.timedelta(days=dd)
            ci, cj = int(r["lat"] // 0.5), int(r["lon"] // 0.5)
            for i in (ci - 1, ci, ci + 1):
                for j in (cj - 1, cj, cj + 1):
                    for s in self.b.get((d, i, j), ()):
                        k = km(r["lat"], r["lon"], s["lat"], s["lon"])
                        if k <= kmax:
                            res.append((k, abs(dd), s))
        return sorted(res, key=lambda x: (x[1], x[0]))


def join(name, left, right, days, kmax):
    g = Grid(right)
    pairs = []
    for r in left:
        n = g.near(r, days, kmax)
        if n:
            pairs.append((r, n[0][2], round(n[0][0], 2), n[0][1], len(n)))
    return pairs


# 1. NASA Global Landslide Catalog export -----------------------------------------------------------------
GLC_URL = "https://data.nasa.gov/docs/legacy/Global_Landslide_Catalog_Export/Global_Landslide_Catalog_Export_rows.csv"
meta = json.loads(S.get("glc_package.json", "https://data.nasa.gov/api/3/action/package_show?id=global-landslide-catalog-export"))["result"]
glc_raw = list(csv.DictReader(io.StringIO(S.get("glc_rows.csv", GLC_URL).decode("utf-8", "replace"))))
C = collections.Counter
glc = []
for x in glc_raw:
    m = re.match(r"(\d\d)/(\d\d)/(\d{4})", x["event_date"])
    lat, lon = fnum(x["latitude"]), fnum(x["longitude"])
    if m and lat is not None and lon is not None:
        glc.append({"id": x["event_id"], "date": datetime.date(int(m.group(3)), int(m.group(1)), int(m.group(2))), "lat": lat, "lon": lon,
                    "cc": x["country_code"], "cat": x["landslide_category"], "trig": x["landslide_trigger"], "size": x["landslide_size"],
                    "fat": x["fatality_count"], "title": x["event_title"][:80], "desc": x["event_description"], "acc": x["location_accuracy"],
                    "src": x["source_name"], "admin": x["admin_division_name"]})
desc = [x["event_description"] for x in glc_raw if x["event_description"].strip()]
GRX = {"fatality_words": r"\b(?:killed|dead|died|deaths?|bodies|buried)\b", "road_or_highway": r"\b(?:road|highway|hwy|route|sr ?\d+|i-\d+)\b",
       "house_or_building": r"\b(?:homes?|houses?|buildings?)\b", "rain_words": r"\b(?:rain|rainfall|downpour|storm|monsoon)\b",
       "measurement": r"\b\d+(?:\.\d+)? ?(?:feet|ft|foot|meters?|m|yards?|miles?|km)\b"}
dsample = random.sample(desc, 400)
out["glc"] = {
    "url": GLC_URL, "package_license": meta.get("license_title"), "package_metadata_modified": meta.get("metadata_modified"),
    "package_note_snapshot": ("current as of March 7, 2016" in (meta.get("notes") or "")),
    "package_note_terms": ("you must agree to the" in (meta.get("notes") or "")),
    "rows": len(glc_raw), "columns": len(glc_raw[0]), "with_date_and_coords": len(glc),
    "distinct_event_id": len({x["event_id"] for x in glc_raw}),
    "year_range": [min(x["date"] for x in glc).isoformat(), max(x["date"] for x in glc).isoformat()],
    "last_edited_max": max(x["last_edited_date"][6:10] for x in glc_raw if x["last_edited_date"]),
    "per_year": dict(sorted(C(x["date"].year for x in glc).items())),
    "top_countries": dict(C(x["country_name"] for x in glc_raw).most_common(8)),
    "us_rows": sum(1 for x in glc if x["cc"] == "US"),
    "category": dict(C(x["landslide_category"] for x in glc_raw).most_common(10)),
    "trigger": dict(C(x["landslide_trigger"] for x in glc_raw).most_common(10)),
    "size": dict(C(x["landslide_size"] for x in glc_raw).most_common()),
    "location_accuracy": dict(C(x["location_accuracy"] for x in glc_raw).most_common(8)),
    "with_fatality_count": sum(1 for x in glc_raw if x["fatality_count"].strip()),
    "fatalities_total": int(sum(fnum(x["fatality_count"]) or 0 for x in glc_raw)),
    "with_source_link": sum(1 for x in glc_raw if x["source_link"].strip().startswith("http")),
    "with_description": len(desc), "description_chars": sum(map(len, desc)),
    "description_median_chars": sorted(map(len, desc))[len(desc) // 2],
    "description_sample_400_hits": {k: sum(1 for d in dsample if re.search(v, d, re.I)) for k, v in GRX.items()},
    "import_source": dict(C(x["event_import_source"] for x in glc_raw).most_common(4)),
}
out["nasa_terms"] = T.check("nasa_disclaimer.html", "https://www.nasa.gov/organizations/disclaimer/",
                            ["Unless indicated otherwise, information presented on this site is public information and may be distributed and copied."],
                            keywords=["copyright", "public information"])

# 2. USGS U.S. Landslide Inventory v3 points -------------------------------------------------------------
USGS = "https://services.arcgis.com/v01gqwM5QqNysAAi/arcgis/rest/services/US_Landslide_point_v2/FeatureServer/11"
lyr = json.loads(S.get("usgs_ls_layer.json", USGS + "?f=json"))
inv = stats("usgs_ls_inv.json", USGS, "Inventory")
dated_where = "Date_Min>='2007/01/01' AND Date_Min<'2018/01/01' AND Inventory NOT LIKE 'USGS PR%' AND Inventory NOT LIKE 'USGS CA East%'"
usgs_rows = arcgis_all("usgs_ls_dated", USGS, dated_where, "OBJECTID,USGS_ID,Date_Min,Fatalities,Confidence,LS_Type,Inventory,Info_Sourc,Notes,Lat_N,Lon_W")
usgs = []
for x in usgs_rows:
    m = re.match(r"(\d{4})/(\d\d)/(\d\d)", x["Date_Min"] or "")
    if m and x["Lat_N"] is not None and x["Lon_W"] is not None:
        usgs.append({"id": x["USGS_ID"], "date": datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3))), "lat": x["Lat_N"], "lon": x["Lon_W"],
                     "inv": x["Inventory"], "type": x["LS_Type"], "notes": (x["Notes"] or "")[:160], "src": x["Info_Sourc"]})
out["usgs_inventory"] = {
    "url": USGS, "layer": lyr.get("name"), "fields": [f["name"] for f in lyr["fields"]], "max_record_count": lyr.get("maxRecordCount"),
    "description": lyr.get("description"), "data_last_edit": datetime.datetime.fromtimestamp(lyr["editingInfo"]["dataLastEditDate"] / 1000, datetime.timezone.utc).date().isoformat(),
    "rows": count("usgs_ls_count.json", USGS, "1=1"), "with_date": count("usgs_ls_dated_count.json", USGS, "Date_Min>'1'"),
    "dated_2007_2017": count("usgs_ls_0717.json", USGS, "Date_Min>='2007/01/01' AND Date_Min<'2018/01/01'"),
    "dated_2018_on": count("usgs_ls_2018.json", USGS, "Date_Min>='2018/01/01'"),
    "with_fatalities": count("usgs_ls_fat.json", USGS, "Fatalities>0"),
    "inventories": len(inv), "per_inventory": inv,
    "ls_type_top": dict(list(stats("usgs_ls_type.json", USGS, "LS_Type").items())[:12]),
    "dated_rows_read_for_join": len(usgs), "dated_rows_read_per_inventory": dict(C(x["inv"] for x in usgs).most_common()),
}
out["usgs_terms"] = T.check("usgs_copyright.html", "https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits",
                            ["USGS-authored or produced data and information are considered to be in the U.S. Public Domain"], keywords=["public domain"])

# 3. NOAA NCEI Storm Events: Debris Flow rows ------------------------------------------------------------
BASE = "https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/"
listing = S.get("ncei_stormevents_listing.html", BASE).decode("utf-8", "replace")
latest = {}
for fn, yr, cdate in re.findall(r'href="(StormEvents_details-ftp_v1\.0_d(\d{4})_c(\d{8})\.csv\.gz)"', listing):
    if yr not in latest or cdate > latest[yr][1]:
        latest[yr] = (fn, cdate)
years = [str(y) for y in range(2008, 2018)]
ncei, per_year = [], {}
nhits, nchars, nrows, nn = C(), 0, 0, 0
NRX = {"road_closure": r"\b(?:closed|closure|blocked)\b", "highway_or_route": r"\b(?:highway|hwy|route|interstate|sr[- ]?\d+|us[- ]?\d+|i-\d+)\b",
       "burn_scar": r"\bburn(?:ed)? (?:scar|area)\b", "home_damage": r"\b(?:homes?|houses?|residences?)\b",
       "measurement": r"\b\d+(?:\.\d+)? ?(?:feet|ft|foot|inches|yards?|miles?)\b", "landslide_word": r"\b(?:landslides?|mudslides?|rock ?slides?|rockfalls?|debris flows?|mud ?flows?)\b"}
for yr in years:
    fn = latest[yr][0]
    rows = list(csv.DictReader(io.StringIO(gzip.decompress(S.get("se_" + fn, BASE + fn)).decode("latin-1"))))
    dfl = [r for r in rows if r["EVENT_TYPE"] == "Debris Flow"]
    per_year[yr] = {"file": fn, "rows": len(rows), "debris_flow": len(dfl), "with_begin_latlon": sum(1 for r in dfl if fnum(r["BEGIN_LAT"]) is not None)}
    for r in dfl:
        nrows += 1
        if r["EVENT_NARRATIVE"].strip():
            nn += 1
            nchars += len(r["EVENT_NARRATIVE"])
            for k, v in NRX.items():
                nhits[k] += bool(re.search(v, r["EVENT_NARRATIVE"], re.I))
        lat, lon = fnum(r["BEGIN_LAT"]), fnum(r["BEGIN_LON"])
        if lat is None or lon is None:
            continue
        ym = r["BEGIN_YEARMONTH"]
        ncei.append({"id": r["EVENT_ID"], "date": datetime.date(int(ym[:4]), int(ym[4:]), int(r["BEGIN_DAY"])), "lat": lat, "lon": lon,
                     "state": r["STATE"], "cz": r["CZ_NAME"], "narr": r["EVENT_NARRATIVE"], "loc": r["BEGIN_LOCATION"],
                     "dead": int(r["DEATHS_DIRECT"] or 0) + int(r["DEATHS_INDIRECT"] or 0)})
out["ncei_debris_flow"] = {
    "listing_years": len(latest), "years_read": years, "per_year": per_year, "debris_flow_rows": nrows, "with_begin_latlon": len(ncei),
    "with_event_narrative": nn, "event_narrative_chars": nchars, "narrative_hits": dict(nhits),
    "top_states": dict(C(x["state"] for x in ncei).most_common(10)), "with_deaths": sum(1 for x in ncei if x["dead"]),
}
out["nws_terms"] = T.check("nws_disclaimer.html", "https://www.weather.gov/disclaimer",
                           ["The information on National Weather Service (NWS) Web pages are in the public domain, unless specifically noted otherwise"], keywords=["public domain"])

# 4. Oregon DOGAMI SLIDO historic landslide points --------------------------------------------------------
SLIDO = "https://services8.arcgis.com/8PAo5HGmvRMlF2eU/arcgis/rest/services/SLIDO_Release_4p5_wMetadata_gdb/FeatureServer"
svc = json.loads(S.get("slido_service.json", SLIDO + "?f=json"))
item = json.loads(S.get("slido_item.json", "https://www.arcgis.com/sharing/rest/content/items/2052a56a76c54c1ab261edb04a5d05bb?f=json"))
sl_rows = arcgis_all("slido_pts", SLIDO + "/1", "1=1", "OBJECTID,UNIQUE_ID,REF_ID_COD,SLIDE_NAME,TYPE_MOVE,MOVE_CLASS,YEAR,MONTH,DAY,DATE_RANGE,DAMAGES,COMMENTS,LENGTH_ft,VOLUME_ft3")
sl_pts = json.loads(S.get("slido_pts_geom.json", q(SLIDO + "/1", where="YEAR>=2008 AND YEAR<=2017 AND MONTH IS NOT NULL AND DAY IS NOT NULL", outFields="UNIQUE_ID,YEAR,MONTH,DAY,MOVE_CLASS,COMMENTS,DAMAGES", returnGeometry="true", outSR="4326", resultRecordCount=2000)))
slido = []
for f in sl_pts["features"]:
    a = f["attributes"]
    try:
        d = datetime.date(int(a["YEAR"]), int(a["MONTH"]), int(a["DAY"]))
    except (TypeError, ValueError):
        continue
    slido.append({"id": a["UNIQUE_ID"], "date": d, "lat": f["geometry"]["y"], "lon": f["geometry"]["x"], "cls": a["MOVE_CLASS"],
                  "comments": (a["COMMENTS"] or "")[:160], "damages": (a["DAMAGES"] or "")[:120]})
out["slido"] = {
    "url": SLIDO + "/1", "layers": [l["name"] for l in svc["layers"]], "historic_points": len(sl_rows),
    "with_year": sum(1 for x in sl_rows if (x["YEAR"] or 0) > 0), "with_full_date": sum(1 for x in sl_rows if (x["YEAR"] or 0) > 0 and x["MONTH"] and x["DAY"]),
    "year_range": [min(x["YEAR"] for x in sl_rows if (x["YEAR"] or 0) > 0), max(x["YEAR"] for x in sl_rows if (x["YEAR"] or 0) > 0)],
    "with_slide_name": sum(1 for x in sl_rows if (x["SLIDE_NAME"] or "").strip()),
    "with_comments": sum(1 for x in sl_rows if (x["COMMENTS"] or "").strip()), "with_damages": sum(1 for x in sl_rows if (x["DAMAGES"] or "").strip()),
    "move_class_top": dict(C(x["MOVE_CLASS"] for x in sl_rows).most_common(8)), "distinct_unique_id": len({x["UNIQUE_ID"] for x in sl_rows}),
    "dated_2008_2017_points_read": len(slido), "item_modified": datetime.datetime.fromtimestamp(item["modified"] / 1000, datetime.timezone.utc).date().isoformat(),
    "item_license_is_disclaimer_only": "informational purposes" in (item.get("licenseInfo") or ""),
    "item_access_information": item.get("accessInformation"),
}

# 5. Wikidata landslide items ------------------------------------------------------------------------------
wd = sparql("wd_landslides.json", """SELECT ?item ?itemLabel ?date ?coord ?country ?dead WHERE { ?item wdt:P31/wdt:P279* wd:Q167903 .
 OPTIONAL{?item wdt:P585 ?date} OPTIONAL{?item wdt:P625 ?coord} OPTIONAL{?item wdt:P17 ?country} OPTIONAL{?item wdt:P1120 ?dead}
 SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } }""")
wdi = {}
for x in wd:
    qid = x["item"]["value"].rsplit("/", 1)[1]
    r = wdi.setdefault(qid, {"qid": qid, "label": x["itemLabel"]["value"], "date": None, "lat": None, "lon": None, "cty": set(), "dead": None})
    if "date" in x and re.match(r"\d{4}-\d\d-\d\d", x["date"]["value"]):
        r["date"] = datetime.date.fromisoformat(x["date"]["value"][:10])
    m = re.match(r"Point\(([-\d.eE]+) ([-\d.eE]+)\)", x.get("coord", {}).get("value", ""))
    if m:
        r["lon"], r["lat"] = float(m.group(1)), float(m.group(2))
    if "country" in x:
        r["cty"].add(x["country"]["value"].rsplit("/", 1)[1])
    if "dead" in x:
        r["dead"] = x["dead"]["value"]
wdl = list(wdi.values())
out["wikidata"] = {"items": len(wdl), "with_date": sum(1 for r in wdl if r["date"]), "with_coord": sum(1 for r in wdl if r["lat"] is not None),
                   "with_date_and_coord": sum(1 for r in wdl if r["date"] and r["lat"] is not None),
                   "dated_2007_2017_with_coord": sum(1 for r in wdl if r["date"] and r["lat"] is not None and 2007 <= r["date"].year <= 2017),
                   "with_deaths": sum(1 for r in wdl if r["dead"]), "us_items": sum(1 for r in wdl if "Q30" in r["cty"])}
out["wikidata_terms"] = T.check("wd_copyright.html", "https://www.wikidata.org/wiki/Wikidata:Copyright",
                                ["All structured data from the main, Property, Lexeme, and EntitySchema namespaces is available under the Creative Commons CC0 License"], keywords=["CC0"])

# 6. Parked / unreachable --------------------------------------------------------------------------------
out["bgs_nld_terms"] = T.check("bgs_nld.html", "https://www.bgs.ac.uk/datasets/national-landslide-database/",
                               ["Commercial/academic licence required to access the full dataset, price on application."], keywords=["licence", "price"])
coolr, why = S.try_get("coolr_page.html", "https://gpm.nasa.gov/applications/landslides/coolr")
out["coolr"] = {"page_ok": coolr is not None, "page_names_glc": bool(coolr and b"Global Landslide Catalog" in coolr)}
nccs, why2 = S.try_get("nccs_rest.json", "https://maps.nccs.nasa.gov/server/rest/services?f=json")
out["coolr"]["maps_nccs_rest"] = "ok" if nccs else why2

# 7. Joins ---------------------------------------------------------------------------------------------
glc_us = [x for x in glc if x["cc"] == "US" and 2008 <= x["date"].year <= 2017]
usgs_nasa = [x for x in usgs if x["inv"] == "NASA"]
usgs_other = [x for x in usgs if x["inv"] != "NASA" and 2008 <= x["date"].year <= 2017]
J = {}
p_ng = join("ncei_glc", ncei, glc_us, 1, 25)
J["ncei_debris_flow_to_glc_us"] = {"rule": "same date +/-1 day and <= 25 km", "matched": len(p_ng), "total_ncei_with_latlon": len(ncei),
                                   "glc_us_2008_2017": len(glc_us), "distinct_glc_matched": len({p[1]["id"] for p in p_ng}),
                                   "same_day": sum(1 for p in p_ng if p[3] == 0), "within_5km": sum(1 for p in p_ng if p[2] <= 5),
                                   "within_10km": sum(1 for p in p_ng if p[2] <= 10), "within_10km_distinct_glc": len({p[1]["id"] for p in p_ng if p[2] <= 10})}
p_nu = join("ncei_usgs", ncei, usgs_other, 1, 25)
J["ncei_debris_flow_to_usgs_non_nasa"] = {"rule": "same date +/-1 day and <= 25 km", "matched": len(p_nu), "total_ncei_with_latlon": len(ncei),
                                          "usgs_non_nasa_dated_2008_2017": len(usgs_other), "within_10km": sum(1 for p in p_nu if p[2] <= 10), "per_inventory": dict(C(p[1]["inv"] for p in p_nu).most_common())}
p_ug = join("usgs_glc", usgs_nasa, [x for x in glc if x["cc"] == "US"], 1, 2)
J["usgs_nasa_inventory_to_glc"] = {"rule": "same date +/-1 day and <= 2 km", "matched": len(p_ug), "total": len(usgs_nasa),
                                   "same_day_within_0_1km": sum(1 for p in p_ug if p[3] == 0 and p[2] <= 0.1)}
p_sn = join("slido_ncei", slido, [x for x in ncei if x["state"] == "OREGON"], 1, 25)
J["slido_dated_to_ncei_oregon"] = {"rule": "same date +/-1 day and <= 25 km", "matched": len(p_sn), "total": len(slido),
                                   "ncei_oregon": sum(1 for x in ncei if x["state"] == "OREGON")}
p_sg = join("slido_glc", slido, [x for x in glc if x["cc"] == "US"], 1, 25)
J["slido_dated_to_glc"] = {"rule": "same date +/-1 day and <= 25 km", "matched": len(p_sg), "total": len(slido), "within_1km": sum(1 for p in p_sg if p[2] <= 1)}
wd_dated = [r for r in wdl if r["date"] and r["lat"] is not None]
p_wg = join("wd_glc", wd_dated, glc, 1, 50)
J["wikidata_to_glc"] = {"rule": "same date +/-1 day and <= 50 km", "matched": len(p_wg), "total_wikidata_with_date_and_coord": len(wd_dated),
                        "in_glc_years": sum(1 for r in wd_dated if 2007 <= r["date"].year <= 2017), "within_10km": sum(1 for p in p_wg if p[2] <= 10)}
out["joins"] = J


def pair_ng(p):
    a, b = p[0], p[1]
    return {"ncei_event_id": a["id"], "ncei_date": a["date"].isoformat(), "state": a["state"], "county_zone": a["cz"], "ncei_location": a["loc"],
            "ncei_narrative": a["narr"][:400], "glc_event_id": b["id"], "glc_date": b["date"].isoformat(), "glc_title": b["title"],
            "glc_category": b["cat"], "glc_location_accuracy": b["acc"], "glc_description": b["desc"][:300], "km": p[2], "day_gap": p[3]}


sample = {"ncei_glc": [pair_ng(p) for p in random.sample(p_ng, min(20, len(p_ng)))],
          "ncei_usgs": [{"ncei_event_id": p[0]["id"], "ncei_date": p[0]["date"].isoformat(), "state": p[0]["state"], "county_zone": p[0]["cz"],
                         "ncei_narrative": p[0]["narr"][:400], "usgs_id": p[1]["id"], "usgs_date": p[1]["date"].isoformat(), "inventory": p[1]["inv"],
                         "usgs_type": p[1]["type"], "usgs_notes": p[1]["notes"], "km": p[2], "day_gap": p[3]} for p in random.sample(p_nu, min(10, len(p_nu)))],
          "usgs_glc": [{"usgs_id": p[0]["id"], "usgs_date": p[0]["date"].isoformat(), "usgs_notes": p[0]["notes"][:120], "glc_event_id": p[1]["id"],
                        "glc_date": p[1]["date"].isoformat(), "glc_title": p[1]["title"], "glc_description": p[1]["desc"][:120], "km": p[2]} for p in random.sample(p_ug, min(5, len(p_ug)))],
          "wd_glc": [{"qid": p[0]["qid"], "label": p[0]["label"], "wd_date": p[0]["date"].isoformat(), "glc_event_id": p[1]["id"], "glc_date": p[1]["date"].isoformat(),
                      "glc_title": p[1]["title"], "glc_fatalities": p[1]["fat"], "wd_deaths": p[0]["dead"], "km": p[2]} for p in p_wg[:10]],
          "slido_glc": [{"slido_id": p[0]["id"], "slido_date": p[0]["date"].isoformat(), "slido_class": p[0]["cls"], "slido_comments": p[0]["comments"],
                         "slido_damages": p[0]["damages"], "glc_event_id": p[1]["id"], "glc_date": p[1]["date"].isoformat(), "glc_title": p[1]["title"],
                         "glc_description": p[1]["desc"][:300], "glc_location_accuracy": p[1]["acc"], "km": p[2], "day_gap": p[3]}
                        for p in random.sample(p_sg, min(10, len(p_sg)))]}
json.dump(sample, open(HC_FILE, "w"), indent=1, ensure_ascii=False)
out["handcheck_sample_written_to_cache"] = {k: len(v) for k, v in sample.items()}


def strkeys(o):
    if isinstance(o, dict):
        return {str(k): strkeys(v) for k, v in o.items()}
    if isinstance(o, list):
        return [strkeys(v) for v in o]
    return o


S.write(__file__, strkeys(out))
