"""Round 40 (2026-12-06) scout: drought-conditions. Stdlib only; run with python3 -I and SCOUT_CACHE set.

Members measured: U.S. Drought Monitor county statistics by FIPS (structured, NDMC web service), the USDM
weekly national narrative (free text, XML), NOAA NCEI Storm Events "Drought" entries with their narratives
(free text, by NWS forecast zone) mapped to county FIPS through the NWS zone-county correlation file, and the
Agriculture and Agri-Food Canada Canadian Drought Monitor (structured, OGL). USDA FSA disaster designations are
tried once. Narrative authors are not counted or copied.
"""
import csv, gzip, html, io, json, os, re, sys, urllib.parse, collections, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as S

out = {"run_date": "2026-12-06"}
csv.field_size_limit(10**8)


def text(b):
    t = b.decode("utf-8", "replace")
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", t, flags=re.S)
    t = re.sub(r"<[^>]+>", " ", t)
    return html.unescape(re.sub(r"\s+", " ", t)).strip()


# 0. robots.txt of the USDM site (/data/ is disallowed; the narrative XML lives under /services/data/) --
rob = S.get("usdm_robots.txt", "https://droughtmonitor.unl.edu/robots.txt").decode("utf-8-sig", "replace")
out["usdm_robots_disallow"] = sorted(set(re.findall(r"Disallow: (\S+)", rob)))

# 1. NWS zone-county correlation file ----------------------------------------------------------------
zc = S.get("nws_zone_county_bp16ap26.dbx", "https://www.weather.gov/source/gis/Shapefiles/County/bp16ap26.dbx").decode("latin-1")
zone_cty = collections.defaultdict(set)
st_abbr = {}
for line in zc.splitlines():
    p = line.split("|")
    if len(p) >= 7 and re.fullmatch(r"\d{5}", p[6]):
        zone_cty[(p[0], p[1].zfill(3))].add(p[6])
        st_abbr[p[6][:2]] = p[0]
out["nws_zone_county"] = {"zones": len(zone_cty), "zone_county_pairs": sum(len(v) for v in zone_cty.values()), "counties": len({c for v in zone_cty.values() for c in v})}

# 2. NCEI Storm Events Drought entries, 2025 and 2026 --------------------------------------------------
BASE = "https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/"
listing = S.get("ncei_stormevents_listing.html", BASE).decode("utf-8", "replace")
latest = {}
for fn, yr, cdate in re.findall(r'href="(StormEvents_details-ftp_v1\.0_d(\d{4})_c(\d{8})\.csv\.gz)"', listing):
    if yr not in latest or cdate > latest[yr][1]:
        latest[yr] = (fn, cdate)
dr = []
NRX = {"usdm_named": r"drought monitor|\bUSDM\b", "d_category": r"\bD[0-4]\b|severe drought|extreme drought|exceptional drought",
       "crop_or_livestock": r"\b(?:crops?|corn|soybeans?|wheat|cotton|hay|pasture|cattle|livestock)\b", "burn_ban_or_fire": r"burn ban|wildfire|fire danger",
       "water_restriction": r"water (?:restriction|conservation)|stock ponds?|reservoir", "rainfall_deficit": r"(?:below|deficit)[^.]{0,40}(?:normal|inches)|percent of normal"}
hits = collections.Counter()
for yr in ("2025", "2026"):
    fn = latest[yr][0]
    rows = list(csv.DictReader(io.StringIO(gzip.decompress(S.get("se_" + fn, BASE + fn)).decode("latin-1"))))
    for r in rows:
        if r["EVENT_TYPE"] != "Drought":
            continue
        b = datetime.datetime.strptime(r["BEGIN_DATE_TIME"][:9], "%d-%b-%y").date()
        e = datetime.datetime.strptime(r["END_DATE_TIME"][:9], "%d-%b-%y").date()
        dr.append({"event_id": r["EVENT_ID"], "episode_id": r["EPISODE_ID"], "state": r["STATE"], "state_fips": r["STATE_FIPS"].zfill(2), "cz_type": r["CZ_TYPE"],
                   "cz_fips": r["CZ_FIPS"].zfill(3), "cz_name": r["CZ_NAME"], "begin": b, "end": e, "wfo": r["WFO"],
                   "ev_chars": len(r["EVENT_NARRATIVE"]), "ep_chars": len(r["EPISODE_NARRATIVE"])})
        nt = r["EVENT_NARRATIVE"] + " " + r["EPISODE_NARRATIVE"]
        for k, v in NRX.items():
            hits[k] += bool(re.search(v, nt, re.I))
eps = {d["episode_id"] for d in dr}
out["ncei_drought"] = {"files": {y: latest[y][0] for y in ("2025", "2026")}, "rows": len(dr), "episodes": len(eps),
                       "cz_type": dict(collections.Counter(d["cz_type"] for d in dr)), "states": len({d["state"] for d in dr}),
                       "with_event_narrative": sum(1 for d in dr if d["ev_chars"]), "with_episode_narrative": sum(1 for d in dr if d["ep_chars"]),
                       "event_narrative_chars": sum(d["ev_chars"] for d in dr), "newest_end": str(max(d["end"] for d in dr)),
                       "per_month": dict(sorted(collections.Counter(d["begin"].strftime("%Y-%m") for d in dr).items())),
                       "narrative_regex_hits_rows": dict(hits)}

# 3. USDM county statistics by FIPS (percent of area, cumulative D0-D4), 2025-01-01 to 2026-12-01 -----
states = sorted(set(st_abbr.values()) - {"AS", "GU", "MP", "VI", "UM", "MH", "FM", "PW"})
usdm = {}
errors = {}
for st in states:
    url = f"https://usdmdataservices.unl.edu/api/CountyStatistics/GetDroughtSeverityStatisticsByAreaPercent?aoi={st}&startdate=1/1/2025&enddate=12/1/2026&statisticsType=1"
    try:
        b = S.get(f"usdm_county_{st}_2025_2026.json", url, timeout=300, accept="application/json")
    except Exception as e:
        errors[st] = type(e).__name__; continue
    for r in json.loads(b):
        usdm[(r["fips"], r["mapDate"][:10])] = r
weeks = sorted({k[1] for k in usdm})
fips = {k[0] for k in usdm}
last = weeks[-1]
lastw = [r for (f, w), r in usdm.items() if w == last]
out["usdm_county"] = {"state_requests": len(states), "errors": errors, "rows": len(usdm), "counties": len(fips), "weeks": len(weeks), "first_week": weeks[0], "last_week": last,
                      "last_week_counties": len(lastw), "last_week_any_d1": sum(1 for r in lastw if r["d1"] > 0), "last_week_any_d2": sum(1 for r in lastw if r["d2"] > 0),
                      "last_week_any_d3": sum(1 for r in lastw if r["d3"] > 0), "last_week_any_d4": sum(1 for r in lastw if r["d4"] > 0),
                      "fields": sorted(lastw[0].keys()) if lastw else []}
by_fips = collections.defaultdict(list)
for (f, w), r in usdm.items():
    by_fips[f].append((w, r))

# 4. Join: Storm Events drought zone -> county FIPS (NWS correlation) -> USDM county weeks in the event window
jr = []
for d in dr:
    if d["cz_type"] == "Z":
        st = st_abbr.get(d["state_fips"])
        ctys = zone_cty.get((st, d["cz_fips"]), set())
    else:
        ctys = {d["state_fips"] + d["cz_fips"]}
    rec = {"event_id": d["event_id"], "state": d["state"], "zone_or_county": d["cz_type"] + d["cz_fips"], "cz_name": d["cz_name"], "begin": str(d["begin"]), "end": str(d["end"]),
           "counties": len(ctys), "county_fips": sorted(ctys), "counties_in_usdm": 0, "max_d2": None, "max_d3": None, "weeks_in_window": 0}
    lo = d["begin"] - datetime.timedelta(days=6)
    for c in ctys:
        ws = [r for w, r in by_fips.get(c, []) if lo <= datetime.date.fromisoformat(w) <= d["end"]]
        if by_fips.get(c):
            rec["counties_in_usdm"] += 1
            rec.setdefault("usdm_county_names", []).append(by_fips[c][0][1]["county"] + ", " + by_fips[c][0][1]["state"])
        if ws:
            rec["weeks_in_window"] = max(rec["weeks_in_window"], len(ws))
            rec["max_d2"] = max(rec["max_d2"] or 0, max(r["d2"] for r in ws))
            rec["max_d3"] = max(rec["max_d3"] or 0, max(r["d3"] for r in ws))
    jr.append(rec)
mapped = [r for r in jr if r["counties"]]
resolved = [r for r in mapped if r["counties_in_usdm"]]
out["ncei_drought_to_usdm"] = {"drought_rows": len(jr), "zone_resolves_to_county_fips": len(mapped), "some_county_in_usdm": len(resolved),
                               "county_fips_pairs": sum(r["counties"] for r in mapped), "county_fips_in_usdm": sum(r["counties_in_usdm"] for r in mapped),
                               "usdm_d2_or_worse_in_window": sum(1 for r in resolved if (r["max_d2"] or 0) > 0),
                               "usdm_d2_ge_50pct_in_window": sum(1 for r in resolved if (r["max_d2"] or 0) >= 50),
                               "usdm_d3_or_worse_in_window": sum(1 for r in resolved if (r["max_d3"] or 0) > 0),
                               "no_d2_in_window": sum(1 for r in resolved if not (r["max_d2"] or 0))}
out["ncei_drought_to_usdm_sample"] = jr[:: max(1, len(jr) // 40)][:40]
out["ncei_drought_unresolved_zones"] = sorted({(r["state"], r["zone_or_county"]) for r in jr if not r["counties"]})[:30]

# 5. USDM weekly national narrative (XML), the 26 newest weeks ------------------------------------------
summ = S.get("usdm_summary_page.html", "https://droughtmonitor.unl.edu/Summary.aspx").decode("utf-8", "replace")
dates = re.findall(r'<option(?: selected="selected")? value="(\d{8})">', summ)
STN = ["Alabama", "Alaska", "Arizona", "Arkansas", "California", "Colorado", "Connecticut", "Delaware", "Florida", "Georgia", "Hawaii", "Idaho", "Illinois", "Indiana", "Iowa", "Kansas", "Kentucky", "Louisiana", "Maine", "Maryland", "Massachusetts", "Michigan", "Minnesota", "Mississippi", "Missouri", "Montana", "Nebraska", "Nevada", "New Hampshire", "New Jersey", "New Mexico", "New York", "North Carolina", "North Dakota", "Ohio", "Oklahoma", "Oregon", "Pennsylvania", "Rhode Island", "South Carolina", "South Dakota", "Tennessee", "Texas", "Utah", "Vermont", "Virginia", "Washington", "West Virginia", "Wisconsin", "Wyoming", "Puerto Rico"]
nar = []
WRX = {"improvement": r"\bimprove", "degradation": r"\bdegrad|deteriorat|expan", "d_category": r"\bD[0-4]\b", "precip_amount": r"\b\d+(?:\.\d+)?(?: to \d+(?:\.\d+)?)? inch", "impact": r"\b(?:crops?|pasture|livestock|streamflow|reservoir|wildfire|burn ban|groundwater)\b"}
wh = collections.Counter()
for dt in dates[:26]:
    b, err = S.try_get(f"usdm_summary_{dt}.xml", f"https://droughtmonitor.unl.edu/services/data/summary/xml/usdm_summary_{dt}.xml")
    if not b:
        nar.append({"date": dt, "error": err}); continue
    t = b.decode("utf-8", "replace")
    regions = re.findall(r'<region name="([^"]+)">(.*?)</region>', t, re.S)
    body = re.sub(r"<name>.*?</name>|<affiliation>.*?</affiliation>", "", t, flags=re.S)
    plain = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body)))
    named = [s for s in STN if re.search(r"\b" + s + r"\b", plain)]
    for k, v in WRX.items():
        wh[k] += bool(re.search(v, plain))
    nar.append({"date": dt, "chars": len(plain), "regions": len(regions), "states_named": len(named)})
ok = [n for n in nar if "chars" in n]
out["usdm_narrative"] = {"weeks_listed": len(dates), "oldest_listed": dates[-1] if dates else None, "newest_listed": dates[0] if dates else None,
                         "weeks_read": len(ok), "chars": sum(n["chars"] for n in ok), "regions_per_week": collections.Counter(n["regions"] for n in ok).most_common(),
                         "errors": [n for n in nar if "error" in n], "median_states_named": sorted(n["states_named"] for n in ok)[len(ok) // 2] if ok else None, "weeks_with": dict(wh)}
# Consistency (not a record link): states the narrative names vs. states with any county in D1+ that week.
# (The narrative is dated the Thursday release; the map date is the Tuesday before.)

# 6. Canadian Drought Monitor (AAFC) ----------------------------------------------------------------
pk = json.loads(S.get("cdm_package.json", "https://open.canada.ca/data/api/action/package_show?id=292646cd-619f-4200-afb1-8b2c52f984a2"))["result"]
yrs = {}
AB = "https://agriculture.canada.ca/atlas/data_donnees/canadianDroughtMonitor/data_donnees/geoJSON/areasofDrought/"
idx = S.get("cdm_geojson_areas.html", AB).decode("utf-8", "replace")
for y in re.findall(r'href="(\d{4})/"', idx):
    li = S.get(f"cdm_geojson_areas_{y}.html", AB + y + "/").decode("utf-8", "replace")
    yrs[y] = sorted(set(re.findall(r'href="([^"?/][^"]*\.(?:geojson|json|zip))"', li)))
newest = sorted(f for y in yrs for f in yrs[y])
lastf = max(yrs) if yrs else None
gj = None
if lastf and yrs[lastf]:
    fname = sorted(yrs[lastf])[-1]
    b, err = S.try_get("cdm_" + fname, AB + lastf + "/" + fname)
    if b and fname.endswith(".zip"):
        import zipfile
        zf = zipfile.ZipFile(io.BytesIO(b))
        feats = []
        for n in zf.namelist():
            if n.endswith("json"):
                feats.extend(json.loads(zf.read(n))["features"])
        gj = {"features": feats, "members": zf.namelist()}
out["canadian_drought_monitor"] = {"title": pk["title"] if isinstance(pk["title"], str) else pk.get("title_translated", {}).get("en"), "license_id": pk.get("license_id"),
                                   "metadata_modified": pk.get("metadata_modified"), "frequency": pk.get("frequency"), "resources": len(pk.get("resources", [])),
                                   "geojson_years": {y: len(v) for y, v in yrs.items()},
                                   "newest_file": (lastf + "/" + sorted(yrs[lastf])[-1]) if lastf and yrs[lastf] else None,
                                   "newest_features": len(gj["features"]) if gj else None,
                                   "newest_properties": sorted(gj["features"][0]["properties"].keys()) if gj and gj["features"] else None,
                                   "newest_zip_members": gj.get("members") if gj else None, "newest_categories": collections.Counter(str(f["properties"].get("DM", f["properties"].get("dm", ""))) for f in gj["features"]).most_common() if gj else None}

# 7. USDA FSA secretarial disaster designations (tried once) ------------------------------------------
fsa = {}
for name, url in [("fsa_designation_page", "https://www.fsa.usda.gov/resources/disaster-assistance-program/disaster-designation-information"),
                  ("fsa_home", "https://www.fsa.usda.gov/")]:
    b, err = S.try_get(name + ".html", url, timeout=60)
    fsa[name] = {"url": url, "bytes": len(b) if b else 0, "error": err}
out["usda_fsa"] = fsa

# 8. Terms ----------------------------------------------------------------------------------------
terms = {}
for name, url, needles in [
    ("usdm_permission", "https://droughtmonitor.unl.edu/About/Permission.aspx", ["authorized for use by third parties, including by commercial and non-commercial entities", "courtesy of NDMC"]),
    ("nws_disclaimer", "https://www.weather.gov/disclaimer", ["are in the public domain", "claim it is your own"]),
    ("ogl_canada", "https://open.canada.ca/en/open-government-licence-canada", ["You are free to", "copy, modify, publish, translate, adapt, distribute"]),
]:
    b, err = S.try_get(name + ".html", url)
    if not b:
        terms[name] = {"url": url, "error": err}; continue
    t = text(b)
    terms[name] = {"url": url, "chars": len(t), "found": {n: (t[max(0, t.find(n) - 150): t.find(n) + 250] if n in t else None) for n in needles}}
out["terms"] = terms
S.write(__file__, out)
