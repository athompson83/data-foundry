"""Round 39 (2026-12-05) scout: dams. Stdlib only; run with python3 -I and SCOUT_CACHE set.

Members measured: USACE National Inventory of Dams CSV (structured), Bureau of Reclamation Projects &
Facilities dam pages (free text plus the "National ID Number" they cite), Colorado DWR Dam Safety
jurisdictional dams (structured, nid_id), Wikidata items with a National Inventory of Dams ID (P9439).
Owner, contact, inspector and engineer columns can name people: they are never counted or copied.
Dam photos embedded in the USBR pages are not stored or used (image rights).
"""
import csv, html, io, json, math, os, re, sys, urllib.parse, collections

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as S

out = {"run_date": "2026-12-05"}


def text(b):
    t = b.decode("utf-8", "replace")
    t = re.sub(r"<script.*?</script>", "", t, flags=re.S)
    t = re.sub(r"<style.*?</style>", "", t, flags=re.S)
    t = re.sub(r"<[^>]+>", " ", t)
    return html.unescape(re.sub(r"\s+", " ", t)).strip()


def km(a, b, c, d):
    r = math.radians
    x = math.sin(r(c - a) / 2) ** 2 + math.cos(r(a)) * math.cos(r(c)) * math.sin(r(d - b) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(x))


def fnum(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


# 1. NID ------------------------------------------------------------------------------------------
raw = S.get("nid_nation.csv", "https://nid.sec.usace.army.mil/api/nation/csv").decode("utf-8", "replace")
first, rest = raw.split("\n", 1)
nid = list(csv.DictReader(io.StringIO(rest)))
by_nid = {r["NID ID"].strip().upper(): r for r in nid if r["NID ID"].strip()}
def iso(s):
    m = re.match(r"(\d\d)/(\d\d)/(\d{4})$", s.strip())
    return f"{m.group(3)}-{m.group(1)}-{m.group(2)}" if m else None
insp_all = [iso(r["Last Inspection Date"]) for r in nid if iso(r["Last Inspection Date"])]
insp = sorted(x for x in insp_all if x <= "2026-12-05")
upd = sorted(x for x in (iso(r["Data Last Updated"]) for r in nid) if x)
out["nid"] = {
    "first_line": first.strip(), "rows": len(nid), "distinct_nid_id": len(by_nid), "rows_without_nid_id": sum(1 for r in nid if not r["NID ID"].strip()),
    "rows_associated_structure": sum(1 for r in nid if r["Is Associated Structure?"] == "Yes"), "columns": len(rest.split("\n", 1)[0].split('","')),
    "states": len({r["State"] for r in nid}),
    "hazard": collections.Counter(r["Hazard Potential Classification"] for r in nid).most_common(),
    "condition": collections.Counter(r["Condition Assessment"] for r in nid).most_common(),
    "with_federal_id": sum(1 for r in nid if r["Federal ID"].strip()),
    "with_state_or_federal_agency_id": sum(1 for r in nid if r["State or Federal Agency ID"].strip()),
    "federal_agency_owners_bureau_of_reclamation": sum(1 for r in nid if "Reclamation" in r["Federal Agency Owners"]),
    "colorado_rows": sum(1 for r in nid if r["State"] == "Colorado"),
    "newest_last_inspection": insp[-1] if insp else None, "last_inspection_filled": len(insp_all), "last_inspection_after_run_date": len(insp_all) - len(insp),
    "last_inspection_in_2026": sum(1 for x in insp if x.startswith("2026")),
    "newest_data_last_updated": upd[-1] if upd else None,
    "rows_updated_2026": sum(1 for u in upd if u.startswith("2026")),
    "primary_purpose_hydroelectric": sum(1 for r in nid if r["Primary Purpose"] == "Hydroelectric"),
    "purposes_include_hydroelectric": sum(1 for r in nid if "Hydroelectric" in r["Purposes"]),
    "person_name_columns_excluded": ["Owner Names", "Designer Names"],
}

# 2. Bureau of Reclamation dam pages (free text) --------------------------------------------------
idx = S.get("usbr_dams_index.html", "https://www.usbr.gov/projects/facilities.php?type=Dam").decode("utf-8", "replace")
dams = sorted({int(i): n for i, n in re.findall(r"index\.php\?id=(\d+)'>([^<]+)", idx)}.items())
out["usbr_index"] = {"dams_listed": len(dams)}
step = max(1, len(dams) // 60)
sample = dams[::step][:60]
RX = {
    "construction_or_completion_year": r"(?:construct\w*|complet\w*|built)[^.]{0,80}\b(18|19|20)\d\d\b",
    "modification_or_safety_of_dams": r"(?i)modif\w+|rehabilit\w+|safety of dams|raised|SOD ",
    "geology_or_foundation": r"(?i)geolog\w+|foundation|bedrock|alluvi\w+",
    "dam_type_words": r"(?i)earthfill|rockfill|concrete (?:arch|gravity)|zoned earth|embankment",
    "spillway": r"(?i)spillway",
    "capacity_acre_feet": r"(?i)[\d,]+ acre-f(?:ee|oo)t",
}
rows = []
for did, name in sample:
    b, err = S.try_get(f"usbr_dam_{did}.html", f"https://www.usbr.gov/projects/index.php?id={did}", timeout=120)
    rec = {"usbr_id": did, "usbr_name": html.unescape(name).strip()}
    if not b:
        rec["error"] = err; rows.append(rec); continue
    t = text(b)
    rec["page_bytes"] = len(b)
    nidm = re.search(r"National ID Number ([A-Z]{2}\d{4,6}[A-Z]?)", t)
    rec["national_id"] = nidm.group(1) if nidm else None
    ov = re.search(r" Overview (.*?) (?:General Project|Contact Owner|Dimensions )", t)
    rec["overview_chars"] = len(ov.group(1)) if ov else 0
    ovt = ov.group(1) if ov else ""
    rec["hits"] = {k: bool(re.search(v, ovt)) for k, v in RX.items()}
    st = re.search(r"State: ([A-Za-z ]+?) Region:", t)
    rec["state"] = st.group(1).strip() if st else None
    lo, la = re.search(r"Longitude (-?[\d.]+)", t), re.search(r"Latitude (-?[\d.]+)", t)
    rec["lat"], rec["lon"] = (float(la.group(1)) if la else None), (float(lo.group(1)) if lo else None)
    n = by_nid.get(rec["national_id"]) if rec["national_id"] else None
    if n:
        rec["nid_name"] = n["Dam Name"]; rec["nid_state"] = n["State"]; rec["nid_fed_owner"] = n["Federal Agency Owners"]
        a, o = fnum(n["Latitude"]), fnum(n["Longitude"])
        rec["km_apart"] = round(km(rec["lat"], rec["lon"], a, o), 3) if None not in (rec["lat"], rec["lon"], a, o) else None
    rows.append(rec)
ok = [r for r in rows if "page_bytes" in r]
cited = [r for r in ok if r["national_id"]]
matched = [r for r in cited if "nid_name" in r]
d = sorted(r["km_apart"] for r in matched if r.get("km_apart") is not None)
out["usbr_pages"] = {
    "sampled": len(sample), "read": len(ok), "bytes_total": sum(r["page_bytes"] for r in ok),
    "with_overview": sum(1 for r in ok if r["overview_chars"]), "overview_chars": sum(r["overview_chars"] for r in ok),
    "regex_hits": {k: sum(1 for r in ok if r["hits"][k]) for k in RX},
    "cite_national_id": len(cited), "national_id_resolves_in_nid": len(matched),
    "same_state": sum(1 for r in matched if r["nid_state"] and r["nid_state"] in (r["state"] or "")),
    "unresolved_national_ids": [r["national_id"] for r in cited if "nid_name" not in r],
    "nid_lists_reclamation_as_federal_owner": sum(1 for r in matched if "Reclamation" in (r["nid_fed_owner"] or "")),
    "km_p50": d[len(d) // 2] if d else None, "km_p90": d[int(len(d) * 0.9)] if d else None, "within_1km": sum(1 for x in d if x <= 1.0),
}
out["usbr_rows"] = [{k: r.get(k) for k in ("usbr_id", "usbr_name", "state", "national_id", "nid_name", "nid_state", "km_apart", "overview_chars")} for r in rows]

# 3. Colorado DWR Dam Safety jurisdictional dams ---------------------------------------------------
co = json.loads(S.get("co_dams.json", "https://data.colorado.gov/resource/mgjv-xmr5.json?$limit=50000"))
co_ids = [r.get("nid_id", "").strip() for r in co]
cm = []
for r in co:
    v = r.get("nid_id", "").strip()
    if not v:
        continue
    key = v.upper() if v[:2].isalpha() else "CO" + v.zfill(5)
    n = by_nid.get(key)
    if n:
        a, o, la, lo = fnum(n["Latitude"]), fnum(n["Longitude"]), fnum(r.get("latdecdeg")), fnum(r.get("longdecdeg"))
        cm.append({"co_damid": r["damid"], "co_name": r.get("dam_name"), "co_hazard": r.get("hazard_class"), "co_height_ft": r.get("dam_height"),
                   "co_year": r.get("year_completed"), "nid_id": key, "nid_name": n["Dam Name"], "nid_state": n["State"], "nid_hazard": n["Hazard Potential Classification"],
                   "nid_height_ft": n["Dam Height (Ft)"], "nid_year": n["Year Completed"],
                   "km_apart": round(km(la, lo, a, o), 3) if None not in (a, o, la, lo) else None})
d2 = sorted(x["km_apart"] for x in cm if x["km_apart"] is not None)
out["colorado"] = {
    "rows": len(co), "physical_status": collections.Counter(r.get("physical_status") for r in co).most_common(),
    "with_nid_id": sum(1 for v in co_ids if v), "nid_id_resolves": len(cm),
    "nid_state_colorado": sum(1 for x in cm if x["nid_state"] == "Colorado"),
    "km_p50": d2[len(d2) // 2] if d2 else None, "km_p90": d2[int(len(d2) * 0.9)] if d2 else None, "within_1km": sum(1 for x in d2 if x <= 1.0),
    "same_year_completed": sum(1 for x in cm if x["co_year"] and x["nid_year"] and str(int(float(x["co_year"]))) == x["nid_year"]),
    "hazard": collections.Counter(r.get("hazard_class") for r in co).most_common(),
    "overall_condition": collections.Counter(r.get("overall_condition") for r in co).most_common(),
    "newest_last_inspection": max((r.get("last_inspection_date", "")[:10] for r in co), default=None),
    "with_restriction": sum(1 for r in co if r.get("current_restriction") not in (None, "No")),
    "person_name_columns_excluded": ["primary_name", "primary_contact", "inspector", "assigned_to"],
}
# A sampled dam whose name is a person's name ("SURNAME, FIRST") is dropped from the copied sample.
out["colorado_pairs_sample"] = [x for x in cm[:: max(1, len(cm) // 25)][:25] if not re.search(r"^[A-Z]+, [A-Z]+$", x["co_name"] or "")]

# 4. Wikidata items with a National Inventory of Dams ID (P9439) -----------------------------------
q = """SELECT ?item ?nid ?itemLabel WHERE { ?item wdt:P9439 ?nid .
 SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } }"""
wb, err = S.try_get("wd_p9439.json", "https://query.wikidata.org/sparql?format=json&query=" + urllib.parse.quote(q), timeout=120)
if wb:
    wd = json.loads(wb)["results"]["bindings"]
    items = {}
    for b in wd:
        items.setdefault(b["item"]["value"].rsplit("/", 1)[1], (b["nid"]["value"].strip().upper(), b["itemLabel"]["value"]))
    res = [(q_, v, l) for q_, (v, l) in items.items() if v in by_nid]
    out["wikidata"] = {"items": len(items), "nid_id_resolves": len(res),
                       "sample": [{"qid": a, "nid_id": v, "wikidata_label": l, "nid_name": by_nid[v]["Dam Name"], "nid_state": by_nid[v]["State"]} for a, v, l in res[:: max(1, len(res) // 20)][:20]]}
else:
    out["wikidata"] = {"error": err}

# 5. Terms ----------------------------------------------------------------------------------------
terms = {}
for name, url, needles in [
    ("doi_copyright", "https://www.doi.gov/copyright", ["materials produced by federal agencies are in the public domain and may be reproduced without permission", "not all materials appearing on this web site are in the public domain"]),
    ("usbr_disclaimer", "https://www.usbr.gov/main/disclaimer.html", ["utilizes the same Disclaimer Policy"]),
    ("co_about", "https://data.colorado.gov/Water/DWR-Dam-Safety-Jurisdictional-Dam/mgjv-xmr5/about_data", ['"license":{"@type":"CreativeWork","name":"Public Domain"}', '"Update Schedule":"Every day"']),
    ("wikidata_copyright", "https://www.wikidata.org/wiki/Wikidata:Copyright", ["Creative Commons CC0 License"]),
    ("nid_home", "https://nid.sec.usace.army.mil/", ["Terms", "Disclaimer", "public domain"]),
]:
    b, err = S.try_get(name + ".html", url)
    if not b:
        terms[name] = {"url": url, "error": err}; continue
    t = b.decode("utf-8", "replace") if name in ("co_about", "nid_home") else text(b)
    terms[name] = {"url": url, "chars": len(t), "found": {n: (n in t) for n in needles}}
out["terms"] = terms

S.write(__file__, out)
