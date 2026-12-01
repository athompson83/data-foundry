#!/usr/bin/env python3
"""Round 37 (2026-12-01): meteorites. The Meteoritical Society's records (as republished by NASA on data.nasa.gov),
Wikidata items that cite a Meteoritical Bulletin Database id (P824), and the NASA JSC Antarctic Meteorite API
(classifications and free-text petrographic descriptions). Also records the state of the Meteoritical Bulletin
Database pages themselves. Writes met_measure.json. Stdlib only.

No personal data is written: the JSC description authors are read only to be excluded from the counts.
"""
import collections, csv, io, json, os, random, re, sys, time, urllib.error, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as s
from termslib import check

out = {"run_date": "2026-12-01"}


def probe(url):
    """GET without raising: status, bytes, and whether the body is a Cloudflare managed challenge."""
    s.REQUESTS += 1
    req = urllib.request.Request(url, headers={"User-Agent": s.UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            code, body = r.status, r.read()
    except urllib.error.HTTPError as e:
        code, body = e.code, e.read()
    time.sleep(0.5)
    return {"url": url, "http_status": code, "bytes": len(body),
            "cloudflare_challenge": b"Just a moment" in body and b"_cf_chl_opt" in body}


# 1. Meteoritical Bulletin Database (Meteoritical Society, hosted by LPI/USRA)
robots = s.get("lpi_robots.txt", "https://www.lpi.usra.edu/robots.txt").decode("utf-8", "replace")
out["metbull"] = {
    "pages": [probe(u) for u in ("https://www.lpi.usra.edu/meteor/", "https://www.lpi.usra.edu/meteor/metbull.php?code=1",
                                 "https://www.lpi.usra.edu/meteor/about.php")],
    "robots_disallow_lines_for_meteor": [ln.strip() for ln in robots.splitlines() if ln.lower().startswith("disallow") and "/meteor/" in ln],
}

# 2. NASA Meteorite Landings (data.nasa.gov, legacy Socrata gh4g-9sfh, now a CKAN package)
pkg = json.loads(s.get("nasa_meteorite_package.json", "https://data.nasa.gov/api/3/action/package_show?id=meteorite-landings"))["result"]
rows = list(csv.DictReader(io.StringIO(s.get("nasa_meteorite_landings.csv", "https://data.nasa.gov/docs/legacy/meteorite_landings/Meteorite_Landings.csv").decode("utf-8-sig"))))
nasa = {r["id"]: r for r in rows}
years = collections.Counter(int(r["year"]) for r in rows if r["year"].strip().isdigit())
plausible = [y for y in years if y <= 2026]
out["nasa_landings"] = {
    "package": {"license_title": pkg.get("license_title"), "metadata_modified": pkg.get("metadata_modified"),
                "notes_names_meteoritical_society": "from The Meteoritical Society" in (pkg.get("notes") or ""),
                "resources": [r["url"] for r in pkg.get("resources", [])]},
    "rows": len(rows), "distinct_ids": len(nasa), "columns": list(rows[0].keys()),
    "by_nametype": dict(collections.Counter(r["nametype"] for r in rows)), "by_fall": dict(collections.Counter(r["fall"] for r in rows)),
    "with_coordinates": sum(1 for r in rows if r["reclat"] and r["reclong"] and not (float(r["reclat"]) == 0 and float(r["reclong"]) == 0)),
    "with_mass": sum(1 for r in rows if r["mass (g)"]), "distinct_classes": len({r["recclass"] for r in rows}),
    "classes_top": collections.Counter(r["recclass"] for r in rows).most_common(10),
    "newest_plausible_year": max(plausible), "rows_in_newest_plausible_year": years[max(plausible)],
    "years_after_2026": {str(y): c for y, c in years.items() if y > 2026}, "max_id": max(int(i) for i in nasa),
}

# 3. Wikidata items citing a Meteoritical Bulletin Database id (P824)
q = ('SELECT ?item ?mb ?label ?coord WHERE { ?item wdt:P824 ?mb . '
     'OPTIONAL { ?item rdfs:label ?label FILTER(lang(?label)="en") } OPTIONAL { ?item wdt:P625 ?coord } }')
wd = list(csv.DictReader(io.StringIO(s.get("wikidata_p824.csv", "https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": q}), accept="text/csv").decode("utf-8"))))
items = {}
for r in wd:
    it = items.setdefault(r["item"], {"qid": r["item"].rsplit("/", 1)[1], "mb": set(), "label": r["label"], "coord": r["coord"]})
    it["mb"].add(r["mb"])
out["wikidata_p824"] = {"rows": len(wd), "items": len(items), "distinct_ids": len({r["mb"] for r in wd}),
                        "items_with_more_than_one_id": sum(1 for i in items.values() if len(i["mb"]) > 1),
                        "with_coordinates": sum(1 for i in items.values() if i["coord"])}

# 4. NASA JSC Antarctic Meteorite API: every US Antarctic sample, by collection site
API = "https://curator.jsc.nasa.gov/rest/antmetapi/samples"
sites = json.loads(s.get("jsc_sites.json", f"{API}/listcollectionsites"))
samples = []
for site in sites:
    body = s.get(f"jsc_site_{site['SITECODE']}.json", f"{API}/samplesbycollectionsite/{urllib.parse.quote(site['SITECODE'])}")
    for r in json.loads(body):
        r["_sitename"] = site["SITENAME"]
        samples.append(r)
jsc = {r["SAMPLEID"]: r for r in samples}
nl = collections.Counter(r["NLYEAR"] for r in samples if r.get("NLYEAR"))
out["jsc_antarctic"] = {"collection_sites": len(sites), "samples": len(samples), "distinct_sample_ids": len(jsc),
                        "by_class1": dict(collections.Counter((r["CLASS1NAME"] or "").strip() for r in samples).most_common(12)),
                        "with_pairing": sum(1 for r in samples if (r.get("PAIR") or "").strip()),
                        "at_smithsonian": sum(1 for r in samples if (r.get("ATSMITHSONIAN") or "").strip() == "X"),
                        "newest_newsletter_year": max(nl), "samples_in_newest_newsletter_year": nl[max(nl)],
                        "newsletters": len({r["NEWSLETTER"] for r in samples if r.get("NEWSLETTER")})}

# 4b. Free-text petrographic descriptions on a seeded sample of 60 samples
random.seed(20261201)
TEXT = ("MACDESC", "THINSECTIONDESC", "OXYGENISOTOPEDESC", "THERMOLUMINISCENCEDESC", "ALUMINUMDESC", "RELCASSIFICATIONNOTES", "NOTES")
pet = {"sampled": 0, "answered": 0, "with_any_description": 0, "characters": collections.Counter(), "with_field": collections.Counter(),
       "thin_section_states_a_classification": 0}
for sid in random.sample(sorted(jsc), 60):
    pet["sampled"] += 1
    body, err = s.try_get(f"jsc_petdesc_{sid}.json", f"{API}/samplepetdesc/{urllib.parse.quote(sid)}")
    if err or not body:
        continue
    recs = json.loads(body)
    if not recs:
        continue
    pet["answered"] += 1
    r = recs[0]
    any_text = False
    for f in TEXT:
        v = (r.get(f) or "").strip()
        if v:
            any_text = True
            pet["with_field"][f] += 1
            pet["characters"][f] += len(v)
    pet["with_any_description"] += any_text
    if re.search(r"\bclassified as\b|\bis an? [A-Z]", r.get("THINSECTIONDESC") or ""):
        pet["thin_section_states_a_classification"] += 1
pet["characters_total"] = sum(pet["characters"].values())
pet["characters"], pet["with_field"] = dict(pet["characters"]), dict(pet["with_field"])
out["jsc_petrographic_sample"] = pet

# 5. Join A (declared): the Meteoritical Bulletin id a Wikidata item cites, against the NASA landings id
norm = lambda x: re.sub(r"[^a-z0-9]", "", re.sub(r"\s+meteorite$", "", (x or "").lower()))
pairs = [(it, mb) for it in items.values() for mb in sorted(it["mb"])]
matched = [(it, mb) for it, mb in pairs if mb in nasa]
out["join_wikidata_p824_to_nasa_id"] = {
    "citations": len(pairs), "resolving_to_a_nasa_row": len(matched), "not_in_nasa_file": len(pairs) - len(matched),
    "not_in_nasa_file_with_id_above_nasa_max": sum(1 for it, mb in pairs if mb not in nasa and mb.isdigit() and int(mb) > out["nasa_landings"]["max_id"]),
    "not_in_nasa_file_label_says_crater": sum(1 for it, mb in pairs if mb not in nasa and "crater" in (it["label"] or "").lower()),
    "label_equals_nasa_name_after_normalising": sum(1 for it, mb in matched if norm(it["label"]) == norm(nasa[mb]["name"])),
}
random.seed(20261201)
out["handcheck_sample_wikidata"] = [{"wikidata": it["qid"], "metbull_id": mb, "wikidata_label": it["label"], "wikidata_coord": it["coord"],
                                     "nasa_name": nasa[mb]["name"], "nasa_class": nasa[mb]["recclass"], "nasa_year": nasa[mb]["year"],
                                     "nasa_lat": nasa[mb]["reclat"], "nasa_long": nasa[mb]["reclong"]} for it, mb in random.sample(matched, 20)]

# 6. Join B (candidate): the JSC sample number, written out with the site name, against the NASA landings name
by_name = {norm(r["name"]): r for r in rows}
mt = lambda x: re.sub(r"\bMt\.?\s", "Mount ", x)
jm_raw, jm_mt = [], []
for r in samples:
    num = r["SAMPLENUMBER"].split(" ", 1)[1] if " " in r["SAMPLENUMBER"] else ""
    full = f"{r['_sitename']} {num}"
    if norm(full) in by_name:
        jm_raw.append((r, by_name[norm(full)]))
    elif norm(mt(full)) in by_name:
        jm_mt.append((r, by_name[norm(mt(full))]))
nasa_years = {r["YEAR"] for r in samples}
out["join_jsc_sample_to_nasa_name"] = {
    "jsc_samples": len(samples), "matched_by_site_name_and_number": len(jm_raw), "matched_after_mt_to_mount": len(jm_mt),
    "matched_total": len(jm_raw) + len(jm_mt),
    "jsc_samples_collected_after_2012": sum(1 for r in samples if r.get("YEAR") and r["YEAR"] > 2012),
    "same_year": sum(1 for r, n in jm_raw + jm_mt if str(r.get("YEAR")) == n["year"]),
}
matched_ids = {r["SAMPLEID"] for r, _ in jm_raw + jm_mt}
out["join_jsc_sample_to_nasa_name"]["unmatched_by_collection_year_top"] = collections.Counter(r.get("YEAR") for r in samples if r["SAMPLEID"] not in matched_ids).most_common(8)
random.seed(20261201)
out["handcheck_sample_jsc"] = [{"jsc_sample": r["SAMPLENUMBER"], "jsc_site": r["_sitename"], "jsc_classification": (r["CLASSIFICATION"] or "").strip(),
                                "jsc_year": r.get("YEAR"), "jsc_original_mass_g": r.get("ORIGINALMASS"), "nasa_id": n["id"], "nasa_name": n["name"],
                                "nasa_class": n["recclass"], "nasa_year": n["year"], "nasa_mass_g": n["mass (g)"]} for r, n in random.sample(jm_raw + jm_mt, 20)]

# 7. Terms
out["terms"] = {
    "wikidata": check("terms_wikidata_licensing.html", "https://www.wikidata.org/wiki/Wikidata:Licensing",
                      ["All structured data from the main, Property, Lexeme, and EntitySchema namespaces is available under the Creative Commons CC0 License"],
                      ("CC0", "licen")),
    "nasa_jsc_api": check("terms_jsc_api.html", "https://curator.jsc.nasa.gov/antmet/api/index.cfm", [], ("licen", "copyright", "public domain", "terms")),
    "nasa_media": check("terms_nasa_guidelines.html", "https://www.nasa.gov/nasa-brand-center/images-and-media/", [],
                        ("copyright", "public domain", "not copyrighted", "generally")),
}
s.write(__file__, out)
