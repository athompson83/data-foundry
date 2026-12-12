"""Round 40 (2026-12-06) scout: tornadoes. Stdlib only; run with python3 -I and SCOUT_CACHE set.

Members measured: NOAA NCEI Storm Events details files (structured rows with episode and event narratives),
the NWS Damage Assessment Toolkit tornado tracks (structured, with free-text survey comments), Wikidata
tornado items (structured, CC0) and the ECCC Canadian National Tornado Database 1980-2009 (structured, OGL).
The SPC tornado database is not fetched: https://www.spc.noaa.gov/robots.txt disallows every user agent.
No person names are counted or copied; narratives and comments are counted, not stored.
"""
import csv, gzip, html, io, json, math, os, re, sys, urllib.parse, collections, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as S

out = {"run_date": "2026-12-06"}
csv.field_size_limit(10**8)


def text(b):
    t = b.decode("utf-8", "replace")
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", t, flags=re.S)
    t = re.sub(r"<[^>]+>", " ", t)
    return html.unescape(re.sub(r"\s+", " ", t)).strip()


def km(a, b, c, d):
    r = math.pi / 180
    x = math.sin((c - a) * r / 2) ** 2 + math.cos(a * r) * math.cos(c * r) * math.sin((d - b) * r / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(min(1, x)))


def fnum(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


# 0. robots.txt of the SPC host (the tornado database is not fetched when it disallows us) --------
spc_robots = S.get("spc_robots.txt", "https://www.spc.noaa.gov/robots.txt").decode("utf-8", "replace")
grp = spc_robots.split("User-agent: *", 1)[1].split("User-agent:", 1)[0] if "User-agent: *" in spc_robots else ""
out["spc_robots"] = {"url": "https://www.spc.noaa.gov/robots.txt", "star_group_disallows_root": bool(re.search(r"^Disallow: /\s*$", grp, re.M)),
                     "star_group": [l for l in grp.strip().splitlines() if l.strip()][:4]}

# 1. Wikidata tornado items ----------------------------------------------------------------------
q = """SELECT ?i ?iLabel ?cls ?d ?s ?c ?cty ?stLabel ?loc ?locLabel WHERE { ?i wdt:P31 ?cls . ?cls wdt:P279* wd:Q8081 .
 OPTIONAL{?i wdt:P585 ?d} OPTIONAL{?i wdt:P580 ?s} OPTIONAL{?i wdt:P625 ?c} OPTIONAL{?i wdt:P17 ?cty}
 OPTIONAL{?i wdt:P131* ?st . ?st wdt:P31 wd:Q35657} OPTIONAL{?i wdt:P276 ?loc}
 SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } }"""
wd = json.loads(S.get("wd_tornado.json", "https://query.wikidata.org/sparql?format=json&query=" + urllib.parse.quote(q), accept="application/sparql-results+json"))
items = {}
for x in wd["results"]["bindings"]:
    qid = x["i"]["value"].rsplit("/", 1)[1]
    r = items.setdefault(qid, {"qid": qid, "label": x["iLabel"]["value"], "cls": set(), "d": set(), "cty": set(), "st": set(), "c": None})
    r["cls"].add(x["cls"]["value"].rsplit("/", 1)[1])
    for k in ("d", "s"):
        if k in x and re.match(r"\d{4}-\d\d-\d\d", x[k]["value"]):
            r["d"].add(x[k]["value"][:10])
    if "cty" in x:
        r["cty"].add(x["cty"]["value"].rsplit("/", 1)[1])
    if "stLabel" in x:
        r["st"].add(x["stLabel"]["value"])
    if "c" in x:
        m = re.match(r"Point\(([-\d.]+) ([-\d.]+)\)", x["c"]["value"])
        if m:
            r["c"] = (float(m.group(2)), float(m.group(1)))
US_STATES = ["Alabama", "Alaska", "Arizona", "Arkansas", "California", "Colorado", "Connecticut", "Delaware", "Florida", "Georgia", "Hawaii", "Idaho", "Illinois", "Indiana", "Iowa", "Kansas", "Kentucky", "Louisiana", "Maine", "Maryland", "Massachusetts", "Michigan", "Minnesota", "Mississippi", "Missouri", "Montana", "Nebraska", "Nevada", "New Hampshire", "New Jersey", "New Mexico", "New York", "North Carolina", "North Dakota", "Ohio", "Oklahoma", "Oregon", "Pennsylvania", "Rhode Island", "South Carolina", "South Dakota", "Tennessee", "Texas", "Utah", "Vermont", "Virginia", "Washington", "West Virginia", "Wisconsin", "Wyoming"]
for r in items.values():
    # A state named in the label is used only to narrow candidates (a review join, never an automatic link).
    r["label_states"] = [s for s in US_STATES if re.search(r"\b" + s + r"\b", r["label"])]
us = [r for r in items.values() if "Q30" in r["cty"]]
# Precise dates only: Wikidata gives some old items a 1 January placeholder date.
def wd_date(r):
    ds = sorted(d for d in r["d"] if not d.endswith("-01-01"))
    return ds[0] if ds else None
out["wikidata"] = {"items": len(items), "classes": collections.Counter(c for r in items.values() for c in r["cls"]).most_common(6),
                   "countries": collections.Counter(c for r in items.values() for c in r["cty"]).most_common(10),
                   "with_date": sum(1 for r in items.values() if r["d"]), "with_coordinates": sum(1 for r in items.values() if r["c"]),
                   "us_items": len(us), "us_with_precise_date": sum(1 for r in us if wd_date(r)),
                   "us_precise_date_1950_on": sum(1 for r in us if wd_date(r) and wd_date(r) >= "1950"),
                   "us_with_state_via_P131": sum(1 for r in us if r["st"]), "us_with_state_in_label": sum(1 for r in us if r["label_states"])}

# 2. NCEI Storm Events details files ---------------------------------------------------------------
BASE = "https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/"
listing = S.get("ncei_stormevents_listing.html", BASE).decode("utf-8", "replace")
latest = {}
for fn, yr, cdate in re.findall(r'href="(StormEvents_details-ftp_v1\.0_d(\d{4})_c(\d{8})\.csv\.gz)"', listing):
    if yr not in latest or cdate > latest[yr][1]:
        latest[yr] = (fn, cdate)
out["ncei_listing"] = {"detail_years": len(latest), "first_year": min(latest), "last_year": max(latest),
                       "newest_compiled": max(c for _, c in latest.values()), "files_2026": latest.get("2026")}
wd_years = sorted({wd_date(r)[:4] for r in us if wd_date(r) and wd_date(r) >= "1950"})
years = sorted(set(wd_years) | {str(y) for y in range(2015, 2027)})
tor = []  # tornado segment rows
per_year = {}
narr = {"rows": 0, "event_narrative": 0, "episode_narrative": 0, "event_chars": 0, "episode_chars": 0}
NRX = {"ef_rating_text": r"\bEF-?[0-5U]\b|\bF[0-5]\b", "path_length_text": r"\b\d+(?:\.\d+)? miles?\b", "path_width_text": r"\b\d+ (?:yards?|yds?)\b",
       "peak_wind_text": r"\b\d{2,3} ?mph\b", "damage_indicator_text": r"\b(?:roof|trees?|mobile home|manufactured home|barn|power poles?|outbuildings?)\b"}
nhits = collections.Counter()
for yr in years:
    if yr not in latest:
        continue
    fn = latest[yr][0]
    body = gzip.decompress(S.get("se_" + fn, BASE + fn))
    rows = list(csv.DictReader(io.StringIO(body.decode("latin-1"))))
    t = [r for r in rows if r["EVENT_TYPE"] == "Tornado"]
    per_year[yr] = {"rows": len(rows), "tornado_rows": len(t), "with_begin_latlon": sum(1 for r in t if fnum(r["BEGIN_LAT"]) is not None),
                    "with_event_narrative": sum(1 for r in t if r["EVENT_NARRATIVE"].strip()),
                    "f_scale": dict(collections.Counter(r["TOR_F_SCALE"] for r in t))}
    for r in t:
        rec = {k: r[k] for k in ("EVENT_ID", "EPISODE_ID", "STATE", "STATE_FIPS", "CZ_FIPS", "CZ_NAME", "BEGIN_DATE_TIME", "CZ_TIMEZONE", "TOR_F_SCALE", "TOR_LENGTH", "TOR_WIDTH", "BEGIN_LOCATION", "END_LOCATION", "TOR_OTHER_CZ_FIPS", "WFO")}
        rec["lat"], rec["lon"] = fnum(r["BEGIN_LAT"]), fnum(r["BEGIN_LON"])
        rec["date"] = datetime.datetime.strptime(r["BEGIN_DATE_TIME"][:9], "%d-%b-%y").date()
        y = int(yr)
        rec["date"] = rec["date"].replace(year=y) if rec["date"].year != y and rec["date"].month == int(r["BEGIN_YEARMONTH"][4:]) else rec["date"]
        rec["narr_lc"] = (r["EVENT_NARRATIVE"] + " " + r["EPISODE_NARRATIVE"]).lower()
        if int(yr) >= 2015:
            narr["rows"] += 1
            if r["EVENT_NARRATIVE"].strip():
                narr["event_narrative"] += 1; narr["event_chars"] += len(r["EVENT_NARRATIVE"])
                for k, v in NRX.items():
                    nhits[k] += bool(re.search(v, r["EVENT_NARRATIVE"], re.I))
            if r["EPISODE_NARRATIVE"].strip():
                narr["episode_narrative"] += 1; narr["episode_chars"] += len(r["EPISODE_NARRATIVE"])
        tor.append(rec)
out["ncei_years_read"] = years
out["ncei_tornado_per_year"] = {y: per_year[y] for y in per_year if y >= "2015"}
out["ncei_tornado_rows_read"] = len(tor)
narr["regex_hits_in_event_narratives"] = dict(nhits)
out["ncei_narratives_2015_2026"] = narr
recent = [r for r in tor if r["date"].year >= 2015]
out["ncei_2015_2026"] = {"tornado_segments": len(recent), "distinct_event_id": len({r["EVENT_ID"] for r in recent}),
                         "distinct_episode_id": len({r["EPISODE_ID"] for r in recent}),
                         "crosses_into_other_county": sum(1 for r in recent if r["TOR_OTHER_CZ_FIPS"].strip()),
                         "newest_begin": str(max(r["date"] for r in recent))}
by_date = collections.defaultdict(list)
for r in tor:
    by_date[r["date"]].append(r)

# 3. Wikidata -> Storm Events (candidate: date +-1 day, US state, then nearest point or place in label) --
def wd_pairs():
    pairs = []
    for r in us:
        d = wd_date(r)
        if not d or d < "1950" or d[:4] not in latest:
            continue
        d0 = datetime.date.fromisoformat(d)
        states = {s.upper() for s in (r["st"] or set(r["label_states"]))}
        cands = [x for dd in (-1, 0, 1) for x in by_date.get(d0 + datetime.timedelta(days=dd), []) if not states or x["STATE"] in states]
        rec = {"qid": r["qid"], "wikidata_label": r["label"], "wikidata_date": d, "states": sorted(states), "candidates": len(cands), "basis": None}
        if cands:
            words = [w for w in re.findall(r"[A-Za-z][A-Za-z.' -]+", re.sub(r"\b(?:tornado|tornadoes|outbreak|of|the|and|\d{4})\b", " ", r["label"], flags=re.I))]
            places = [w.strip().lower() for p in words for w in p.split(",") if len(w.strip()) > 3 and w.strip() not in US_STATES]
            best = None
            if r["c"]:
                pts = [x for x in cands if x["lat"] is not None]
                if pts:
                    best = min(pts, key=lambda x: km(r["c"][0], r["c"][1], x["lat"], x["lon"]))
                    rec["basis"] = "nearest begin point"; rec["km"] = round(km(r["c"][0], r["c"][1], best["lat"], best["lon"]), 1)
            if best is None:
                named = [x for x in cands if any(p in (x["CZ_NAME"] + " " + x["BEGIN_LOCATION"] + " " + x["END_LOCATION"]).lower() or p in x["narr_lc"] for p in places)]
                if named:
                    best = max(named, key=lambda x: (x["TOR_F_SCALE"][-1:] if x["TOR_F_SCALE"][-1:].isdigit() else "", fnum(x["TOR_LENGTH"]) or 0))
                    rec["basis"] = "place in label named in county, location or narrative"; rec["named_candidates"] = len(named)
                elif len(cands) == 1:
                    best = cands[0]; rec["basis"] = "only tornado that day in the state"
            if best:
                rec.update({"se_event_id": best["EVENT_ID"], "se_state": best["STATE"], "se_county": best["CZ_NAME"], "se_begin": best["BEGIN_DATE_TIME"],
                            "se_f_scale": best["TOR_F_SCALE"], "se_length_mi": best["TOR_LENGTH"], "se_begin_location": best["BEGIN_LOCATION"], "se_end_location": best["END_LOCATION"]})
        pairs.append(rec)
    return pairs
wpairs = wd_pairs()
out["wikidata_to_storm_events"] = {"us_items_1950_on_in_years_read": len(wpairs), "with_candidate_same_or_adjacent_day_and_state": sum(1 for p in wpairs if p["candidates"]),
                                   "with_one_candidate": sum(1 for p in wpairs if p["candidates"] == 1), "proposed_link": sum(1 for p in wpairs if p.get("se_event_id")),
                                   "basis": dict(collections.Counter(p["basis"] for p in wpairs if p.get("se_event_id"))),
                                   "nearest_point_km_le_10": sum(1 for p in wpairs if p.get("km") is not None and p["km"] <= 10)}
out["wikidata_pairs"] = wpairs

# 4. NWS Damage Assessment Toolkit tornado tracks ---------------------------------------------------
FS = "https://services.dat.noaa.gov/arcgis/rest/services/nws_damageassessmenttoolkit/DamageViewer/FeatureServer"
meta = json.loads(S.get("dat_fs.json", FS + "?f=json"))
lay = json.loads(S.get("dat_layer1.json", FS + "/1?f=json"))
dat = []
off = 0
while True:
    qs = urllib.parse.urlencode({"where": "1=1", "outFields": "wfo,objectid,event_id,stormdate,starttime,startlat,startlon,endlat,endlon,length,width,efscale,efnum,qc,maxwind,comments",
                                 "returnGeometry": "false", "orderByFields": "objectid", "resultOffset": off, "resultRecordCount": 2000, "f": "json"})
    page = json.loads(S.get(f"dat_lines_{off}.json", FS + "/1/query?" + qs))
    feats = [f["attributes"] for f in page.get("features", [])]
    dat.extend(feats)
    if len(feats) < 2000:
        break
    off += 2000
def dms(ms):
    return datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).date() if ms else None
for a in dat:
    a["_d"] = dms(a.get("starttime")) or dms(a.get("stormdate"))
yrs = collections.Counter(a["_d"].year for a in dat if a["_d"])
out["nws_dat"] = {"service_description_head": meta.get("serviceDescription", "")[:300], "copyright_text": meta.get("copyrightText"),
                  "lines": len(dat), "with_date": sum(1 for a in dat if a["_d"]), "oldest": str(min(a["_d"] for a in dat if a["_d"])), "newest": str(max(a["_d"] for a in dat if a["_d"])),
                  "per_year_2015_on": {y: yrs[y] for y in sorted(yrs) if y >= 2015},
                  "efscale": collections.Counter((a.get("efscale") or "").strip() for a in dat).most_common(12),
                  "qc_y": sum(1 for a in dat if a.get("qc") == "Y"), "with_start_point": sum(1 for a in dat if a.get("startlat") and a.get("startlon")),
                  "with_comments": sum(1 for a in dat if (a.get("comments") or "").strip()), "comment_chars": sum(len(a.get("comments") or "") for a in dat),
                  "event_id_numeric": sum(1 for a in dat if re.fullmatch(r"\d{5,8}", (a.get("event_id") or "").strip())),
                  "comment_hits": {k: sum(1 for a in dat if re.search(v, a.get("comments") or "", re.I)) for k, v in NRX.items()}}
# DAT -> Storm Events (candidate: Storm Events begin date within one day of the DAT start, begin points <= 5 km)
pts_by_date = collections.defaultdict(list)
for r in tor:
    if r["lat"] is not None and r["date"].year >= 2015:
        pts_by_date[r["date"]].append(r)
dpairs = []
tested = 0
for a in dat:
    if not a["_d"] or a["_d"].year < 2015 or not a.get("startlat") or not a.get("startlon"):
        continue
    if not (-130 < a["startlon"] < -60 and 17 < a["startlat"] < 50):
        continue
    tested += 1
    c = [x for dd in (-1, 0, 1) for x in pts_by_date.get(a["_d"] + datetime.timedelta(days=dd), [])]
    c = [(km(a["startlat"], a["startlon"], x["lat"], x["lon"]), x) for x in c]
    c = [cx for cx in c if cx[0] <= 5]
    if c:
        dk, x = min(c, key=lambda cx: cx[0])
        dpairs.append({"dat_objectid": a["objectid"], "dat_wfo": a.get("wfo"), "dat_event_id": a.get("event_id"), "dat_start_utc_date": str(a["_d"]), "dat_ef": a.get("efscale"),
                       "dat_length_mi": a.get("length"), "se_event_id": x["EVENT_ID"], "se_state": x["STATE"], "se_county": x["CZ_NAME"], "se_begin": x["BEGIN_DATE_TIME"],
                       "se_f_scale": x["TOR_F_SCALE"], "se_length_mi": x["TOR_LENGTH"], "se_wfo": x["WFO"], "km": round(dk, 2), "candidates_within_5km": len(c)})
out["nws_dat_to_storm_events"] = {"dat_lines_2015_on_with_conus_start_point": tested, "with_storm_events_begin_within_5km_and_1_day": len(dpairs),
                                  "one_candidate": sum(1 for p in dpairs if p["candidates_within_5km"] == 1),
                                  "km_le_1": sum(1 for p in dpairs if p["km"] <= 1), "same_ef_digit": sum(1 for p in dpairs if (p["dat_ef"] or "")[-1:] == p["se_f_scale"][-1:]),
                                  "same_wfo": sum(1 for p in dpairs if (p["dat_wfo"] or "").upper() == p["se_wfo"].upper())}
out["nws_dat_pairs_sample"] = dpairs[:: max(1, len(dpairs) // 40)][:40]

# 5. ECCC Canadian National Tornado Database, verified events 1980-2009 ---------------------------
# The catalogue path (data-donnees.ec.gc.ca/data/...) answers with an HTML shell; the file API serves the CSV.
EC = "https://data-donnees.az.ec.gc.ca/api/file?path=/weather/products/canadian-national-tornado-database-verified-events-1980-2009-public/canadian-national-tornado-database-verified-events-1980-2009-public-gis-en/GIS_CAN_VerifiedTornadoes_1980-2009.csv"
ecb = S.get("eccc_tornado_events.csv", EC)
ect = ecb.decode("utf-8-sig", "replace")
ecr = list(csv.DictReader(io.StringIO(ect)))
hdr = list(ecr[0].keys()) if ecr else []
out["eccc"] = {"rows": len(ecr), "header": hdr}
def col(r, *names):
    for n in names:
        for k in r:
            if k and k.strip().upper() == n:
                return r[k]
    return ""
ec_dates = collections.defaultdict(list)
for r in ecr:
    y, m, d = col(r, "YYYY_LOCAL"), col(r, "MM_LOCAL"), col(r, "DD_LOCAL")
    try:
        dd = datetime.date(int(float(y)), int(float(m)), int(float(d)))
    except Exception:
        continue
    r["_d"] = dd
    ec_dates[dd].append(r)
out["eccc"].update({"with_date": sum(len(v) for v in ec_dates.values()),
                    "provinces": collections.Counter(col(r, "PROVINCE", "PROV") for r in ecr).most_common(12),
                    "fujita": collections.Counter(col(r, "FUJITA", "F_SCALE", "FSCALE") for r in ecr).most_common(8)})
ca = [r for r in items.values() if "Q16" in r["cty"]]
cpairs = []
for r in ca:
    d = wd_date(r)
    if not d:
        continue
    d0 = datetime.date.fromisoformat(d)
    cands = [x for dd in (-1, 0, 1) for x in ec_dates.get(d0 + datetime.timedelta(days=dd), [])]
    rec = {"qid": r["qid"], "wikidata_label": r["label"], "wikidata_date": d, "in_eccc_period": "1980" <= d <= "2009-12-31", "candidates": len(cands)}
    if cands:
        best = max(cands, key=lambda x: str(col(x, "FUJITA", "F_SCALE", "FSCALE")))
        rec.update({"eccc_date": str(best["_d"]), "eccc_province": col(best, "PROVINCE", "PROV"), "eccc_near": col(best, "NEAR_CMMTY", "NEAR_CMMNTY", "COMMUNITY", "NEAR_CITY"),
                    "eccc_fujita": col(best, "FUJITA", "F_SCALE", "FSCALE")})
    cpairs.append(rec)
out["wikidata_to_eccc"] = {"canadian_items": len(ca), "with_precise_date": len(cpairs), "in_1980_2009": sum(1 for p in cpairs if p["in_eccc_period"]),
                           "with_candidate": sum(1 for p in cpairs if p["candidates"])}
out["wikidata_eccc_pairs"] = cpairs

# 6. Terms pages ---------------------------------------------------------------------------------
terms = {}
for name, url, needles in [
    ("nws_disclaimer", "https://www.weather.gov/disclaimer", ["are in the public domain", "claim it is your own"]),
    ("wikidata_copyright", "https://www.wikidata.org/wiki/Wikidata:Copyright", ["Creative Commons CC0 License"]),
    ("ogl_canada", "https://open.canada.ca/en/open-government-licence-canada", ["You are free to", "copy, modify, publish, translate, adapt, distribute"]),
    ("eswd_home", "https://eswd.eu/", ["As a guest you can only browse recent events", "Request restricted public access"]),
]:
    b, err = S.try_get(name + ".html", url)
    if not b:
        terms[name] = {"url": url, "error": err}; continue
    t = text(b)
    terms[name] = {"url": url, "chars": len(t), "found": {n: (t[max(0, t.find(n) - 150): t.find(n) + 250] if n in t else None) for n in needles}}
out["terms"] = terms
for p in out["wikidata_pairs"]:
    p.pop("narr_lc", None)
S.write(__file__, out)
