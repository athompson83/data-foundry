#!/usr/bin/env python3
"""Round 38 (2026-12-03): shipwrecks. NOAA Office of Coast Survey charted wrecks (ENC Direct, six scale bands; the
AWOIS service is retired), the Australasian Underwater Cultural Heritage Database (per-wreck pages with free-text
history), the Western Australian Museum shipwrecks layer, and Wikidata shipwreck items (instance of Q852190) and items
citing an Australian National Shipwreck ID (P2457). Writes wreck_measure.json. Stdlib only.

No personal data is written: the WA Museum master and owner fields are read only to be counted.
"""
import collections, csv, html, io, json, math, os, random, re, sys, time, urllib.error, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as s
from termslib import check, visible

out = {"run_date": "2026-12-03"}
random.seed(20261203)


def wdq(name, query):
    """Wikidata SPARQL as CSV; the endpoint rate-limited to 1 request a minute on 2026-12-03, so a 429 waits 70 s."""
    for attempt in range(4):
        try:
            return list(csv.DictReader(io.StringIO(s.get(name, "https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": query}), accept="text/csv").decode("utf-8"))))
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 3:
                raise
            time.sleep(70)


def km(a, b, c, d):
    p = math.pi / 180
    h = math.sin((c - a) * p / 2) ** 2 + math.cos(a * p) * math.cos(c * p) * math.sin((d - b) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


# 1. NOAA ENC Direct: wreck points in every scale band
B = "https://encdirect.noaa.gov/arcgis/rest/services/encdirect"
enc, bands = [], {}
for band in ("overview", "general", "coastal", "approach", "harbour", "berthing"):
    meta = json.loads(s.get(f"wreck_enc_{band}.json", f"{B}/enc_{band}/MapServer?f=json"))
    lid = next(l["id"] for l in meta["layers"] if l["name"].endswith("Wreck_point"))
    n = json.loads(s.get(f"wreck_enc_{band}_count.json", f"{B}/enc_{band}/MapServer/{lid}/query?where=1%3D1&returnCountOnly=true&f=json"))["count"]
    lmeta = json.loads(s.get(f"wreck_enc_{band}_layer.json", f"{B}/enc_{band}/MapServer/{lid}?f=json"))
    oid = next(f["name"] for f in lmeta["fields"] if f["type"] == "esriFieldTypeOID")
    got, off = [], 0
    while off < n:
        q = urllib.parse.urlencode({"where": "1=1", "outFields": "*", "orderByFields": oid, "resultOffset": off, "resultRecordCount": 1000, "outSR": 4326, "f": "json"})
        page = json.loads(s.get(f"wreck_enc_{band}_{off}.json", f"{B}/enc_{band}/MapServer/{lid}/query?{q}"))
        for f in page["features"]:
            a = f["attributes"]
            a["_band"], a["_x"], a["_y"], a["_oid"] = band, f["geometry"]["x"], f["geometry"]["y"], a.get(oid)
            got.append(a)
        off += 1000
    bands[band] = {"layer_id": lid, "count": n, "read": len(got)}
    enc += got
sord = sorted(a["SORDAT"] for a in enc if a.get("SORDAT"))
out["noaa_enc_wrecks"] = {
    "bands": bands, "features": len(enc),
    "distinct_positions_5dp": len({(round(a["_y"], 5), round(a["_x"], 5)) for a in enc}),
    "with_objnam": sum(1 for a in enc if (a.get("OBJNAM") or "").strip()),
    "distinct_objnam": len({a["OBJNAM"].strip() for a in enc if (a.get("OBJNAM") or "").strip()}),
    "with_inform_text": sum(1 for a in enc if (a.get("INFORM") or "").strip()),
    "inform_characters": sum(len(a.get("INFORM") or "") for a in enc),
    "by_catwrk": dict(collections.Counter(str(a.get("CATWRK")) for a in enc).most_common(8)),
    "by_watlev": dict(collections.Counter(str(a.get("WATLEV")) for a in enc).most_common(8)),
    "with_valsou": sum(1 for a in enc if a.get("VALSOU") is not None),
    "sordat_newest": sord[-1] if sord else None, "sordat_from_2025": sum(1 for x in sord if x >= "2025"),
    "inform_sample": [a["INFORM"][:160] for a in random.sample([a for a in enc if (a.get("INFORM") or "").strip()], 8)],
}

# 2. Wikidata: shipwreck items with coordinates, and items citing an Australian National Shipwreck ID (P2457)
wsw = wdq("wreck_wikidata_q852190.csv", 'SELECT ?item ?label ?coord WHERE { ?item wdt:P31 wd:Q852190 . ?item wdt:P625 ?coord . '
          'OPTIONAL { ?item rdfs:label ?label FILTER(lang(?label)="en") } }')
wan = wdq("wreck_wikidata_p2457.csv", 'SELECT ?item ?v ?label WHERE { ?item wdt:P2457 ?v . OPTIONAL { ?item rdfs:label ?label FILTER(lang(?label)="en") } }')
out["wikidata"] = {"shipwreck_items_with_coordinates": len({r["item"] for r in wsw}), "rows": len(wsw),
                   "p2457_rows": len(wan), "p2457_items": len({r["item"] for r in wan}), "p2457_distinct_ids": len({r["v"] for r in wan}),
                   "p2457_numeric": sum(1 for r in wan if r["v"].isdigit())}

# 3. Join B (candidate): Wikidata shipwreck items in US waters (lon -180..-60, lat 15..72) against ENC wrecks named the same within 2 km
norm = lambda x: re.sub(r"[^a-z0-9]", "", re.sub(r"\b(the|ss|uss|sv|mv|fv|wreck of( the)?)\b|\(.*?\)|wreck", "", (x or "").lower()))
named = [a for a in enc if (a.get("OBJNAM") or "").strip()]
us_items, jb, pairs = {}, collections.Counter(), []
for r in wsw:
    m = re.fullmatch(r"Point\((-?\d+(?:\.\d+)?(?:E-?\d+)?) (-?\d+(?:\.\d+)?(?:E-?\d+)?)\)", r["coord"])
    if not m:  # a coordinate on another globe or with an explicit reference system
        jb["coordinate_not_earth_point"] += 1
        continue
    lon, lat = float(m[1]), float(m[2])
    if -180 <= lon <= -60 and 15 <= lat <= 72:
        us_items.setdefault(r["item"], (r["label"], lat, lon))
for item, (label, lat, lon) in us_items.items():
    jb["us_items"] += 1
    near = [(km(lat, lon, a["_y"], a["_x"]), a) for a in named if abs(a["_y"] - lat) < 0.05 and abs(a["_x"] - lon) < 0.07]
    near = [x for x in near if x[0] <= 2]
    hit = [x for x in near if norm(x[1]["OBJNAM"]) and norm(x[1]["OBJNAM"]) == norm(label)]
    if hit:
        jb["name_equal_within_2_km"] += 1
        d, a = min(hit, key=lambda x: x[0])
        pairs.append({"qid": item.rsplit("/", 1)[1], "wikidata_label": label, "enc_band": a["_band"], "enc_objectid": a["_oid"],
                      "objnam": a["OBJNAM"], "km": round(d, 3)})
    elif near:
        jb["other_named_wreck_within_2_km"] += 1
out["join_wikidata_to_enc"] = dict(jb)
out["join_wikidata_to_enc_sample_for_handcheck"] = random.sample(pairs, min(20, len(pairs)))

# 4. Australasian Underwater Cultural Heritage Database: wreck pages for 20 sampled P2457 citations and 10 random ids
AU = "https://www.environment.gov.au/shipwreck/public/wreck/wreck.do?key={}"
FIELD = lambda t, k: (re.search(re.escape(k) + r":\s*(.*?)\s+(?:[A-Z][a-z]+(?: [a-z()]+)*:|Expand All)", t) or [None, None])[1]
num = [r for r in wan if r["v"].isdigit()]
samp = random.sample(num, min(20, len(num)))
au, ja, apairs = [], collections.Counter(), []
for r in samp + [{"v": str(k), "label": None, "item": None} for k in random.sample(range(1, 9000), 10)]:
    before = s.REQUESTS
    try:
        body = s.get(f"wreck_auchd_{r['v']}.html", AU.format(r["v"]), timeout=90)
    except Exception as e:
        au.append({"id": r["v"], "error": type(e).__name__})
        continue
    if s.REQUESTS > before:
        time.sleep(10)  # robots.txt Crawl-delay: 10
    t = visible(body.decode("utf-8", "replace"))
    rec = {"id": r["v"], "bytes": len(body), "shipwreck_id": FIELD(t, "Shipwreck Id number"), "vessel_name": FIELD(t, "Vessel name"),
           "year_wrecked": FIELD(t, "Year wrecked"), "jurisdiction": FIELD(t, "Jurisdiction"),
           "general_history_chars": len(FIELD(t, "General History") or "")}
    au.append(rec)
    if r["item"]:
        ja["cited"] += 1
        if rec["shipwreck_id"] == r["v"]:
            ja["page_resolves_to_same_id"] += 1
            apairs.append({"qid": r["item"].rsplit("/", 1)[1], "p2457": r["v"], "wikidata_label": r["label"], "auchd_vessel_name": rec["vessel_name"],
                           "auchd_year_wrecked": rec["year_wrecked"], "name_equal": norm(rec["vessel_name"]) == norm(r["label"])})
out["auchd"] = {"pages_read": len(au), "with_shipwreck_id": sum(1 for x in au if x.get("shipwreck_id")),
                "with_general_history": sum(1 for x in au if x.get("general_history_chars")),
                "general_history_chars": sum(x.get("general_history_chars", 0) for x in au),
                "with_year_wrecked": sum(1 for x in au if x.get("year_wrecked")),
                "jurisdictions": dict(collections.Counter(x.get("jurisdiction") for x in au)), "records": au}
out["join_p2457_to_auchd"] = {**ja, "label_equals_vessel_name": sum(1 for p in apairs if p["name_equal"]), "pairs": apairs}
pkg = json.loads(s.get("wreck_datagovau_pkg.json", "https://data.gov.au/data/api/3/action/package_show?id=australian-national-shipwrecks"))["result"]
out["auchd"]["data_gov_au_package"] = {"license_title": pkg.get("license_title"), "metadata_modified": pkg.get("metadata_modified"),
                                       "organization": (pkg.get("organization") or {}).get("title")}

# 5. Western Australian Museum shipwrecks (WAM-002), ArcGIS
WA = "https://public-services.slip.wa.gov.au/public/rest/services/SLIP_Public_Services/People_and_Society/MapServer/0"
wa = json.loads(s.get("wreck_wam_all.json", WA + "/query?" + urllib.parse.urlencode({"where": "1=1", "outFields": "*", "returnGeometry": "false", "resultRecordCount": 10000, "f": "json"})))
war = [f["attributes"] for f in wa["features"]]
urls = collections.Counter(re.sub(r"\d+", "N", a.get("url") or "") for a in war)
out["wa_museum"] = {"rows": len(war), "exceeded_transfer_limit": wa.get("exceededTransferLimit", False),
                    "distinct_unique_num": len({a.get("unique_num") for a in war}),
                    "with_sinking_text": sum(1 for a in war if (a.get("sinking") or "").strip()),
                    "with_when_lost": sum(1 for a in war if (a.get("when_lost") or "").strip()),
                    "with_coordinates": sum(1 for a in war if a.get("lat") and a.get("long")),
                    "with_master_or_owner_personal_names": sum(1 for a in war if (a.get("master") or a.get("owner") or "").strip()),
                    "url_shapes": dict(urls.most_common(5))}
pk = json.loads(s.get("wreck_datagovau_wam_pkg.json", "https://data.gov.au/data/api/3/action/package_show?id=shipwrecks"))["result"]
out["wa_museum"]["data_gov_au_package"] = {"license_title": pk.get("license_title"), "metadata_modified": pk.get("metadata_modified")}

# 5b. Join C (candidate): WA Museum wrecks against Wikidata shipwreck items named the same within 5 km
wj, wpairs = collections.Counter(), []
wd_pts = []
for r in wsw:
    m = re.fullmatch(r"Point\((-?[\d.]+(?:E-?\d+)?) (-?[\d.]+(?:E-?\d+)?)\)", r["coord"])
    if m:
        wd_pts.append((r["item"], r["label"], float(m[2]), float(m[1])))
for a in war:
    try:
        lat, lon = float(a["lat"]), float(a["long"])
    except (TypeError, ValueError):
        continue
    wj["wa_rows_with_coordinates"] += 1
    near = [(km(lat, lon, y, x), it, lb) for it, lb, y, x in wd_pts if abs(y - lat) < 0.1 and abs(x - lon) < 0.1]
    near = [n for n in near if n[0] <= 5]
    hit = [n for n in near if norm(n[2]) and norm(n[2]) == norm(a.get("name"))]
    if hit:
        wj["name_equal_within_5_km"] += 1
        d, it, lb = min(hit)
        wpairs.append({"wam_unique_num": a.get("unique_num"), "wam_name": a.get("name"), "wam_when_lost": a.get("when_lost"), "qid": it.rsplit("/", 1)[1], "wikidata_label": lb, "km": round(d, 3)})
    elif near:
        wj["other_wikidata_wreck_within_5_km"] += 1
out["join_wam_to_wikidata"] = dict(wj)
out["join_wam_to_wikidata_sample_for_handcheck"] = random.sample(wpairs, min(20, len(wpairs)))

# 6. Terms
out["terms"] = {
    "noaa_ocs_licensing": check("ocs_licensing.html", "https://nauticalcharts.noaa.gov/data/data-licensing.html",
                                ["All data acquired by Coast Survey is formally dedicated to the public domain via the Creative Commons Zero 1.0 Universal Public Domain Dedication (CC0-1.0), which removes all copyright from the data so that it may be used by anyone, for any purpose."]),
    "awois_retired": check("wreck_awois_page.html", "https://nauticalcharts.noaa.gov/data/wrecks-and-obstructions.html",
                           ["OCS is no longer updating the data and information contained in the AWOIS application, and has therefore retired the AWOIS service."]),
    "data_gov_au_ansdb": check("wreck_datagovau_page.html", "https://data.gov.au/data/dataset/australian-national-shipwrecks",
                               ["This data has been licensed under the Creative Commons Attribution 3.0 Australia Licence."]),
    "wikidata": check("wikidata_licensing.html", "https://www.wikidata.org/wiki/Wikidata:Licensing",
                      ["All structured data from the main, Property, Lexeme, and EntitySchema namespaces is available under the Creative Commons CC0 License"]),
}
s.write(__file__, out)
