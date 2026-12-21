#!/usr/bin/env python3
"""Round 38 (2026-12-03): aids to navigation. The USCG aids-to-navigation layer curated by NOAA's Marine Cadastre
(Light List numbers, characteristics, free-text remarks), the ten volumes of the NOAA United States Coast Pilot
(free text that names lights with their coordinates), and Wikidata items citing a USCG Light List number (P3723).
Also records the reachability of the USCG NAVCEN Light List, the NGA List of Lights API and the Canadian Coast
Guard List of Lights. Writes aton_measure.json. Stdlib plus the pdftotext binary.
"""
import collections, csv, io, json, math, os, random, re, subprocess, sys, tempfile, time, urllib.error, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as s
from termslib import check

out = {"run_date": "2026-12-03"}


def probe(url):
    """GET without raising: status, bytes, or the transport error."""
    s.REQUESTS += 1
    req = urllib.request.Request(url, headers={"User-Agent": s.UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            code, body = r.status, r.read()
    except urllib.error.HTTPError as e:
        code, body = e.code, e.read()
    except Exception as e:
        time.sleep(0.5)
        return {"url": url, "error": f"{type(e).__name__}: {str(e)[:120]}"}
    time.sleep(0.5)
    return {"url": url, "http_status": code, "bytes": len(body)}


out["blocked_or_unreachable"] = [probe(u) for u in (
    "https://www.navcen.uscg.gov/light-list",
    "https://msi.nga.mil/api/publications/ngalol/lights-buoys?volume=110&output=json",
    "https://www.notmar.gc.ca/list-lights")]

# 1. USCG aids to navigation on NOAA Marine Cadastre (ArcGIS FeatureServer), paged by objectid
FS = "https://coast.noaa.gov/arcgis/rest/services/Hosted/AtoNs/FeatureServer"
item = json.loads(s.get("aton_item.json", "https://www.arcgis.com/sharing/rest/content/items/3b44085a647241509d2f9a9a370c2722?f=json"))
layer = json.loads(s.getz("aton_layer.json", FS + "/0?f=json"))
count = json.loads(s.getz("aton_count.json", FS + "/0/query?where=1%3D1&returnCountOnly=true&f=json"))["count"]
rows, off = [], 0
while off < count:
    q = urllib.parse.urlencode({"where": "1=1", "outFields": "*", "orderByFields": "objectid", "resultOffset": off,
                                "resultRecordCount": 2000, "returnGeometry": "false", "f": "json"})
    page = json.loads(s.getz(f"aton_page_{off}.json", f"{FS}/0/query?{q}"))
    rows += [f["attributes"] for f in page["features"]]
    off += 2000


def wdq(name, query):
    """Wikidata SPARQL as CSV; the endpoint rate-limited to 1 request a minute on 2026-12-03, so a 429 waits 70 s (4 tries)."""
    for attempt in range(4):
        try:
            return list(csv.DictReader(io.StringIO(s.get(name, "https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": query}), accept="text/csv").decode("utf-8"))))
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 3:
                raise
            time.sleep(70)


def dms(v):
    m = re.match(r"(\d+)-(\d+)-([\d.]+)([NSEW])", (v or "").strip())
    if not m:
        return None
    x = int(m[1]) + int(m[2]) / 60 + float(m[3]) / 3600
    return -x if m[4] in "SW" else x


for r in rows:
    r["_lat"], r["_lon"] = dms(r.get("latitude")), dms(r.get("longitude"))
nums = collections.Counter(r["lightlistnumber"] for r in rows if r.get("lightlistnumber") is not None)
out["marinecadastre_atons"] = {
    "item": {"owner": item.get("owner"), "accessInformation": item.get("accessInformation"), "modified_ms": item.get("modified")},
    "layer_last_edit_ms": (layer.get("editingInfo") or {}).get("lastEditDate"), "fields": [f["name"] for f in layer["fields"]],
    "count_reported": count, "rows_read": len(rows), "distinct_objectids": len({r["objectid"] for r in rows}),
    "with_light_list_number": sum(1 for r in rows if r.get("lightlistnumber") is not None),
    "distinct_light_list_numbers": len(nums), "light_list_numbers_on_more_than_one_row": sum(1 for c in nums.values() if c > 1),
    "with_coordinates": sum(1 for r in rows if r["_lat"] is not None and r["_lon"] is not None),
    "with_remark_text": sum(1 for r in rows if (r.get("remark") or "").strip()),
    "remark_characters": sum(len(r.get("remark") or "") for r in rows),
    "with_characteristics": sum(1 for r in rows if (r.get("characteristics") or "").strip()),
    "named_light": sum(1 for r in rows if re.search(r"\bLight\b", r.get("aidname") or "") and not re.search(r"Buoy", r.get("aidname") or "")),
    "named_buoy": sum(1 for r in rows if re.search(r"Buoy", r.get("aidname") or "")),
    "named_daybeacon": sum(1 for r in rows if re.search(r"Daybeacon", r.get("aidname") or "", re.I)),
    "remark_mentions_racon": sum(1 for r in rows if "RACON" in (r.get("remark") or "")),
    "remark_mentions_ais": sum(1 for r in rows if re.search(r"\bAIS\b", r.get("remark") or "")),
    "remark_mentions_fog_signal": sum(1 for r in rows if re.search(r"HORN|BELL|WHISTLE|fog signal", r.get("remark") or "", re.I)),
}

# 2. Wikidata items citing a USCG Light List number (P3723), with coordinates
q = ('SELECT ?item ?v ?label ?coord WHERE { ?item wdt:P3723 ?v . OPTIONAL { ?item rdfs:label ?label FILTER(lang(?label)="en") } '
     'OPTIONAL { ?item wdt:P625 ?coord } }')
wd = wdq("aton_wikidata_p3723.csv", q)
shape = collections.Counter("vol-num" if re.fullmatch(r"\d{1,2}-\d+(\.\d+)?", r["v"]) else "other" for r in wd)
out["wikidata_p3723"] = {"rows": len(wd), "items": len({r["item"] for r in wd}), "distinct_values": len({r["v"] for r in wd}),
                         "value_shape": dict(shape), "with_coordinates": len({r["item"] for r in wd if r["coord"]}),
                         "volumes": dict(collections.Counter(r["v"].split("-")[0] for r in wd if "-" in r["v"]))}


def km(a, b, c, d):
    p = math.pi / 180
    h = math.sin((c - a) * p / 2) ** 2 + math.cos(a * p) * math.cos(c * p) * math.sin((d - b) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


by_num = collections.defaultdict(list)
for r in rows:
    if r.get("lightlistnumber") is not None and r["_lat"] is not None:
        by_num[float(r["lightlistnumber"])].append(r)
join, pairs = collections.Counter(), []
for r in wd:
    m = re.fullmatch(r"(\d{1,2})-(\d+(?:\.\d+)?)", r["v"])
    if not m:
        join["value_not_volume_number"] += 1
        continue
    cands = by_num.get(float(m[2]), [])
    if not cands:
        join["number_absent_from_layer"] += 1
        continue
    if not r["coord"]:
        join["number_present_no_wikidata_coordinates"] += 1
        continue
    lon, lat = map(float, re.findall(r"-?[\d.]+", r["coord"])[:2])
    best = min(cands, key=lambda c: km(lat, lon, c["_lat"], c["_lon"]))
    dist = km(lat, lon, best["_lat"], best["_lon"])
    join["number_present_rows_with_that_number"] += len(cands) > 1
    if dist <= 2:
        join["matched_within_2_km"] += 1
        pairs.append({"qid": r["item"].rsplit("/", 1)[1], "p3723": r["v"], "wikidata_label": r["label"], "objectid": best["objectid"],
                      "lightlistnumber": best["lightlistnumber"], "aidname": best["aidname"], "km": round(dist, 3)})
    else:
        join["number_present_nearest_over_2_km"] += 1
out["join_wikidata_p3723_to_layer"] = {"citations": len(wd), **join}
random.seed(20261203)
out["join_wikidata_p3723_sample_for_handcheck"] = random.sample(pairs, min(20, len(pairs)))

# 3. United States Coast Pilot, volumes 1-10 (PDF -> text): lights named with their coordinates
CP = "https://nauticalcharts.noaa.gov/publications/coast-pilot/files/cp{n}/CPB{n}_WEB.pdf"
LIGHT = re.compile(r"([A-Z][A-Za-z.' ]{2,60}?\bLight)\s*\(\s*(?:\(\d+\)\s*)?(\d{1,2})°(\d{2})'(\d{2}(?:\.\d+)?)\"N\.,\s*(\d{1,3})°(\d{2})'(\d{2}(?:\.\d+)?)\"W\.\)")
cp, mentions = {}, []
for n in range(1, 11):
    body = s.get(f"aton_cp{n}.pdf", CP.format(n=n))
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(body)
        f.flush()
        text = subprocess.run(["pdftotext", f.name, "-"], capture_output=True, check=True).stdout.decode("utf-8", "replace")
    flat = re.sub(r"\s+", " ", text)
    found = [(m[1].strip(), int(m[2]) + int(m[3]) / 60 + float(m[4]) / 3600, -(int(m[5]) + int(m[6]) / 60 + float(m[7]) / 3600)) for m in LIGHT.finditer(flat)]
    cp[f"cp{n}"] = {"pdf_bytes": len(body), "text_characters": len(flat), "light_mentions_with_coordinates": len(found),
                    "distinct_light_names": len({x[0] for x in found}), "mentions_of_word_light": len(re.findall(r"\bLight\b", flat))}
    mentions += [(n,) + x for x in found]
out["coast_pilot"] = {"volumes": cp, "light_mentions_with_coordinates": len(mentions)}

norm = lambda x: re.sub(r"[^a-z0-9]", "", re.sub(r"^(the)\s+", "", (x or "").lower()))
lights = [r for r in rows if r["_lat"] is not None and re.search(r"\bLight\b", r.get("aidname") or "")]
idx = collections.defaultdict(list)
for r in lights:
    idx[norm(r["aidname"])].append(r)
cj, cpairs, seen = collections.Counter(), [], set()
for vol, name, lat, lon in mentions:
    key = (name, round(lat, 3), round(lon, 3))
    if key in seen:
        continue
    seen.add(key)
    cj["distinct_mentions"] += 1
    near = [r for r in lights if abs(r["_lat"] - lat) < 0.02 and abs(r["_lon"] - lon) < 0.03]
    near = [(km(lat, lon, r["_lat"], r["_lon"]), r) for r in near]
    near = [x for x in near if x[0] <= 0.5]
    named = [x for x in near if norm(x[1]["aidname"]) == norm(name)]
    if named:
        cj["name_equal_within_500_m"] += 1
        d, r = min(named, key=lambda x: x[0])
        cpairs.append({"coast_pilot_volume": vol, "coast_pilot_name": name, "objectid": r["objectid"], "lightlistnumber": r["lightlistnumber"],
                       "aidname": r["aidname"], "km": round(d, 3)})
    elif near:
        cj["other_named_light_within_500_m"] += 1
    else:
        cj["no_layer_light_within_500_m"] += 1
out["join_coast_pilot_to_layer"] = dict(cj)
out["join_coast_pilot_sample_for_handcheck"] = random.sample(cpairs, min(20, len(cpairs)))

# 4. Terms
out["terms"] = {
    "marinecadastre_item": check("aton_item_terms.json", "https://www.arcgis.com/sharing/rest/content/items/3b44085a647241509d2f9a9a370c2722?f=json",
                                 ["The information on government web pages is in the public domain and not subject to copyright protection within the United States unless specifically annotated otherwise"]),
    "noaa_ocs_licensing": check("ocs_licensing.html", "https://nauticalcharts.noaa.gov/data/data-licensing.html",
                                ["All data acquired by Coast Survey is formally dedicated to the public domain via the Creative Commons Zero 1.0 Universal Public Domain Dedication (CC0-1.0), which removes all copyright from the data so that it may be used by anyone, for any purpose."]),
    "wikidata": check("wikidata_licensing.html", "https://www.wikidata.org/wiki/Wikidata:Licensing",
                      ["All structured data from the main, Property, Lexeme, and EntitySchema namespaces is available under the Creative Commons CC0 License"]),
    "canada_ca_terms": check("canada_terms.html", "https://www.canada.ca/en/transparency/terms.html",
                             ["Unless otherwise specified, you may not reproduce materials on this site, in whole or in part, for the purposes of commercial redistribution without prior written permission from the copyright administrator."]),
}
s.write(__file__, out)
