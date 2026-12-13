#!/usr/bin/env python3
"""Round 37 (2026-12-01): historic places. The National Register of Historic Places listed-properties spreadsheet
(NPS), the nomination-form text PDFs on NPGallery (NPS), the National Archives catalog descriptions of the
nomination files (NARA), Wikidata items citing an NRHP reference number (P649) or a National Heritage List for
England entry (P1216), and the NHLE listed-building layer (Historic England). Writes hist_measure.json. Stdlib only.

Only identifiers, property names, places and counts are written: nomination forms name owners and preparers, and
the NARA reference-unit contacts are not kept.
"""
import collections, csv, datetime, io, json, os, random, re, sys, time, urllib.error, urllib.parse, urllib.request, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as s
from termslib import check

out = {"run_date": "2026-12-01"}
SEED = 20261201
g = lambda r, i: (r[i] if len(r) > i else "").strip()
xl = lambda v: (datetime.date(1899, 12, 30) + datetime.timedelta(days=int(float(v)))).isoformat() if v else None
norm = lambda x: re.sub(r"[^a-z0-9]", "", (x or "").lower())


def probe(url):
    s.REQUESTS += 1
    req = urllib.request.Request(url, headers={"User-Agent": s.UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            code, body = r.status, r.read()
    except urllib.error.HTTPError as e:
        code, body = e.code, e.read()
    time.sleep(0.5)
    return {"url": url, "http_status": code, "bytes": len(body), "cloudflare_challenge": b"Just a moment" in body and b"_cf_chl_opt" in body}


def wdqs(name, query):
    """Wikidata Query Service, which answered HTTP 429 ("1 req / min") on 2026-12-01: wait a minute before each uncached query."""
    url = "https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": query})
    if not (s.CACHE and os.path.exists(os.path.join(s.CACHE, name))):
        for attempt in range(6):
            time.sleep(65 if attempt == 0 else 120)
            try:
                return list(csv.DictReader(io.StringIO(s.get(name, url, accept="text/csv").decode("utf-8"))))
            except urllib.error.HTTPError as e:
                if e.code != 429:
                    raise
                out.setdefault("wdqs_http_429_retries", 0)
                out["wdqs_http_429_retries"] += 1
    return list(csv.DictReader(io.StringIO(s.get(name, "https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": query}), accept="text/csv").decode("utf-8"))))


# 1. NPS National Register spreadsheets
page = s.get("nps_nr_data_downloads.html", "https://www.nps.gov/subjects/nationalregister/data-downloads.htm").decode("utf-8", "replace")
links = sorted(set(re.findall(r'href="(/subjects/nationalregister/upload/[^"]+\.xlsx)"', page)))
listed_url = "https://www.nps.gov" + next(l for l in links if "national-register-listed_" in l)
removed_url = "https://www.nps.gov" + next(l for l in links if "national-register-removed_" in l)
rows = s.xlsx_rows(s.get("nps_nr_listed.xlsx", listed_url))
head, rows = rows[0], rows[1:]
removed = s.xlsx_rows(s.get("nps_nr_removed.xlsx", removed_url))[1:]
by_ref, by_pid = {}, collections.defaultdict(list)
for r in rows:
    by_ref.setdefault(g(r, 0), r)
    by_pid[g(r, 23)].append(r)
removed_refs = {g(r, 0) for r in removed}
dates = [xl(g(r, 19)) for r in rows if g(r, 19)]
lastupd = re.search(r"Last updated:\s*([A-Za-z]+ \d+, \d{4})", re.sub(r"<[^>]+>", " ", page))
out["nps_listed"] = {
    "spreadsheet_url": listed_url, "page_last_updated": lastupd.group(1) if lastupd else None, "columns": head,
    "rows": len(rows), "distinct_ref_numbers": len(by_ref), "distinct_property_ids": len(by_pid),
    "rows_whose_ref_differs_from_property_id": sum(1 for r in rows if g(r, 0) != g(r, 23)),
    "by_prefix": dict(collections.Counter(g(r, 1) or "(none)" for r in rows).most_common()),
    "by_category": dict(collections.Counter(g(r, 12).upper() for r in rows).most_common(8)),
    "states_and_territories": len({g(r, 3) for r in rows}),
    "restricted_address": sum(1 for r in rows if g(r, 9) not in ("", "0", "False")),
    "with_nhl_designation": sum(1 for r in rows if g(r, 20)),
    "with_nara_catalog_link": sum(1 for r in rows if "catalog.archives.gov/id/" in g(r, 13)),
    "with_area_of_significance": sum(1 for r in rows if g(r, 11)),
    "with_other_names": sum(1 for r in rows if g(r, 21)),
    "newest_listed_date": max(dates), "listed_in_2025": sum(1 for d in dates if d.startswith("2025")),
    "listed_in_2026": sum(1 for d in dates if d.startswith("2026")),
}
out["nps_removed"] = {"spreadsheet_url": removed_url, "rows": len(removed)}

# 2. NARA catalog descriptions of the nomination files (cited by the NPS spreadsheet's External Link)
random.seed(SEED)
with_nara = [r for r in rows if "catalog.archives.gov/id/" in g(r, 13)]
nara = {"sampled": 0, "answered": 0, "note_cites_the_ref_number": 0, "with_digital_object": 0, "digital_object_named_for_ref": 0,
        "pdf_bytes_total": 0, "use_restriction_status": collections.Counter(), "access_restriction_status": collections.Counter()}
for r in random.sample(with_nara, 30):
    na = re.search(r"/id/(\d+)", g(r, 13)).group(1)
    nara["sampled"] += 1
    body, err = s.try_get(f"nara_{na}.json", f"https://catalog.archives.gov/proxy/records/search?naId={na}")
    if err:
        continue
    hits = json.loads(body)["body"]["hits"]["hits"]
    if not hits:
        continue
    rec = hits[0]["_source"]["record"]
    nara["answered"] += 1
    if g(r, 0) in (rec.get("scopeAndContentNote") or "") or g(r, 23) in (rec.get("scopeAndContentNote") or ""):
        nara["note_cites_the_ref_number"] += 1
    objs = rec.get("digitalObjects") or []
    if objs:
        nara["with_digital_object"] += 1
        nara["pdf_bytes_total"] += sum(o.get("objectFileSize") or 0 for o in objs)
        if any(o.get("objectFilename", "").split(".")[0] in (g(r, 0), g(r, 23)) for o in objs):
            nara["digital_object_named_for_ref"] += 1
    nara["use_restriction_status"][(rec.get("useRestriction") or {}).get("status")] += 1
    nara["access_restriction_status"][(rec.get("accessRestriction") or {}).get("status")] += 1
nara["use_restriction_status"], nara["access_restriction_status"] = dict(nara["use_restriction_status"]), dict(nara["access_restriction_status"])
out["nara_catalog_sample"] = nara


# 3. NPGallery nomination-form text PDFs: is there a PDF, and does it carry a text layer?
def pdf_text_chars(b):
    chars, pages = 0, len(re.findall(rb"/Type\s*/Page[^s]", b))
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", b, re.S):
        try:
            d = zlib.decompress(m.group(1))
        except Exception:
            continue
        if b"BT" in d and (b"Tj" in d or b"TJ" in d):
            chars += sum(len(p) for p in re.findall(rb"\((.*?)(?<!\\)\)", d))
    return pages, chars


random.seed(SEED + 1)
npg = {"sampled": 0, "pdf_returned": 0, "with_text_layer_over_1000_chars": 0, "text_layer_chars_total": 0, "bytes_total": 0,
       "pages_total": 0, "not_pdf_or_error": collections.Counter(), "by_listing_decade": collections.Counter(), "text_by_listing_decade": collections.Counter()}
for r in random.sample([r for r in rows if not g(r, 1)], 25):  # ordinary listings (no SG/MP/AD prefix)
    ref = g(r, 0)
    npg["sampled"] += 1
    dec = (xl(g(r, 19)) or "????")[:3] + "0s"
    npg["by_listing_decade"][dec] += 1
    body, err = s.try_get(f"npgallery_{ref}_text.pdf", f"https://npgallery.nps.gov/NRHP/GetAsset/NRHP/{ref}_text", timeout=180)
    if err or not body or not body.startswith(b"%PDF"):
        npg["not_pdf_or_error"][err or "not a PDF"] += 1
        continue
    npg["pdf_returned"] += 1
    npg["bytes_total"] += len(body)
    pages, chars = pdf_text_chars(body)
    npg["pages_total"] += pages
    npg["text_layer_chars_total"] += chars
    if chars > 1000:
        npg["with_text_layer_over_1000_chars"] += 1
        npg["text_by_listing_decade"][dec] += 1
for k in ("not_pdf_or_error", "by_listing_decade", "text_by_listing_decade"):
    npg[k] = dict(sorted(npg[k].items()))
out["npgallery_text_sample"] = npg
out["npgallery_asset_detail"] = probe("https://npgallery.nps.gov/AssetDetail/NRIS/99000150")

# 4. Wikidata items citing an NRHP reference number (P649)
q = 'SELECT ?item ?ref ?label WHERE { ?item wdt:P649 ?ref . OPTIONAL { ?item rdfs:label ?label FILTER(lang(?label)="en") } }'
wd = wdqs("wikidata_p649.csv", q)
pairs = {(r["item"].rsplit("/", 1)[1], r["ref"]): r["label"] for r in wd}
res = collections.Counter()
matched = []
for (qid, ref), label in pairs.items():
    r = by_ref.get(ref) or (by_pid[ref][0] if by_pid.get(ref) else None)
    if not r and len(ref) < 8 and ref.isdigit():
        r = by_ref.get(ref.zfill(8)) or (by_pid[ref.zfill(8)][0] if by_pid.get(ref.zfill(8)) else None)
        if r:
            res["resolved_after_zero_padding"] += 1
    if r:
        res["resolved_to_listed"] += 1
        matched.append((qid, ref, label, r))
    elif ref in removed_refs:
        res["resolved_to_removed"] += 1
    else:
        res["not_found"] += 1
out["wikidata_p649"] = {"rows": len(wd), "items": len({q for q, _ in pairs}), "distinct_ref_numbers": len({r for _, r in pairs}),
                        "items_with_more_than_one_ref": sum(1 for c in collections.Counter(q for q, _ in pairs).values() if c > 1)}
out["join_wikidata_p649_to_nps_listed"] = dict(res, citations=len(pairs),
    label_equals_nps_name_after_normalising=sum(1 for qid, ref, label, r in matched if norm(label) == norm(g(r, 2))),
    listed_refs_cited_by_wikidata=len({g(r, 23) for *_, r in matched}), listed_property_ids=len(by_pid))
random.seed(SEED)
sample = random.sample(matched, 20)
vals = " ".join(f"wd:{qid}" for qid, *_ in sample)
q2 = ('SELECT ?item ?placeLabel ?stateLabel WHERE { VALUES ?item { %s } OPTIONAL { ?item wdt:P131 ?place . '
      'OPTIONAL { ?place wdt:P131* ?state . ?state wdt:P31 wd:Q35657 } } '
      'SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } }') % vals
loc = collections.defaultdict(set)
for r in wdqs("wikidata_p649_sample_places.csv", q2):
    qid = r["item"].rsplit("/", 1)[1]
    for k in ("placeLabel", "stateLabel"):
        if r.get(k):
            loc[qid].add(r[k])
out["handcheck_sample_wikidata_nrhp"] = [{"wikidata": qid, "nrhp_ref": ref, "wikidata_label": label, "wikidata_located_in": sorted(loc[qid]),
                                          "nps_name": g(r, 2), "nps_other_names": g(r, 21), "nps_city": g(r, 5), "nps_county": g(r, 4), "nps_state": g(r, 3),
                                          "nps_category": g(r, 12)} for qid, ref, label, r in sample]

# 5. England: Wikidata P1216 against the NHLE layers (Historic England, ArcGIS Online)
NH = "https://services-eu1.arcgis.com/ZOdPfBS3aqqDYPUQ/arcgis/rest/services/National_Heritage_List_for_England_NHLE_v02_VIEW/FeatureServer"
svc = json.loads(s.get("nhle_service.json", NH + "?f=json"))
item = json.loads(s.get("nhle_item.json", f"https://www.arcgis.com/sharing/rest/content/items/{svc['serviceItemId']}?f=json"))
counts = {}
for lid, name in [(l["id"], l["name"]) for l in svc["layers"] if l["id"] in (0, 6, 7, 8, 9, 10)]:
    counts[name] = json.loads(s.get(f"nhle_count_{lid}.json", f"{NH}/{lid}/query?where=1%3D1&returnCountOnly=true&f=json"))["count"]
q3 = 'SELECT ?item ?le ?label WHERE { ?item wdt:P1216 ?le . OPTIONAL { ?item rdfs:label ?label FILTER(lang(?label)="en") } }'
wde = wdqs("wikidata_p1216.csv", q3)
random.seed(SEED)
esample = random.sample([r for r in wde if r["le"].isdigit()], 200)
found = {}
for lid in (0, 6, 7, 8):
    want = [r["le"] for r in esample if r["le"] not in found]
    if not want:
        break
    form = {"where": f"ListEntry IN ({','.join(want)})", "outFields": "*", "returnGeometry": "false", "f": "json"}
    for f in json.loads(s.post(f"nhle_sample_layer{lid}.json", f"{NH}/{lid}/query", form))["features"]:  # POST: the IN list is too long for a GET
        found[str(f["attributes"]["ListEntry"])] = (lid, f["attributes"])
out["nhle"] = {"layer_counts": counts, "item_title": item.get("title"),
               "item_modified": datetime.datetime.utcfromtimestamp(item["modified"] / 1000).date().isoformat() if item.get("modified") else None,
               "license_info_text": re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", item.get("licenseInfo") or "")).strip(),
               "access_information_text": re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", item.get("accessInformation") or "")).strip()}
out["wikidata_p1216"] = {"rows": len(wde), "items": len({r["item"] for r in wde}), "distinct_list_entries": len({r["le"] for r in wde})}
out["join_wikidata_p1216_to_nhle_sample"] = {"sampled": len(esample), "found": len(found),
    "found_by_layer": dict(collections.Counter(v[0] for v in found.values())),
    "label_equals_nhle_name_after_normalising": sum(1 for r in esample if r["le"] in found and norm(r["label"]) == norm(found[r["le"]][1]["Name"]))}
out["historic_england_list_entry_page"] = probe("https://historicengland.org.uk/listing/the-list/list-entry/1025371")

# 6. Terms
out["terms"] = {
    "nps_disclaimer": check("terms_nps_disclaimer.html", "https://www.nps.gov/aboutus/disclaimer.htm",
                            ["Thus, material created by the National Park Service and presented on this website, unless otherwise indicated, is generally considered in the public domain."],
                            ("public domain", "copyright", "credit", "information presented")),
    "wikidata": check("terms_wikidata_licensing.html", "https://www.wikidata.org/wiki/Wikidata:Licensing",
                      ["All structured data from the main, Property, Lexeme, and EntitySchema namespaces is available under the Creative Commons CC0 License"], ("CC0",)),
}
s.write(__file__, out)
