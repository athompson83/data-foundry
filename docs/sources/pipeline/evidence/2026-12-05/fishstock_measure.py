#!/usr/bin/env python3
"""Round 39 (2026-12-05): fish stock assessments. NOAA Fisheries Stock SMART (every US assessed stock and its
assessments, through the app's own JSON servlet), the ICES Stock Assessment Graphs (SAG) API (every ICES stock
assessment 2015-2026 with its assessment key and advice DOI), the ICES advice records on the ICES Library (figshare
API: the free-text advice headline per stock), and the RAM Legacy Stock Assessment Database v4.66 (Zenodo, CC BY 4.0),
which cites both the ICES assessment key and the NOAA SIS stock name. Writes fishstock_measure.json and
fishstock_handcheck_pairs.json. Stdlib only.

No personal data is written: Stock SMART assessment records carry staff e-mail addresses (created_by, modified_by,
point of contact, *_by); those fields are dropped on read and never counted or copied. RAM's recorder and contacts
columns are likewise not read.
"""
import collections, io, json, os, random, re, sys, urllib.parse, urllib.request, zipfile, time, hashlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as s
from termslib import check

out = {"run_date": "2026-12-05"}
HERE = os.path.dirname(os.path.abspath(__file__))
SIS = "https://apps-st.fisheries.noaa.gov/stocksmart/sis_servlet"
PERSONAL = re.compile(r"(_by$|^created_by$|^modified_by$|point_of_contact|email)", re.I)


def sis(name, param):
    """POST one Stock SMART servlet call (form field jsonParam), cached and recorded like scoutlib.post."""
    body = s.post(name, SIS, {"jsonParam": json.dumps(param)})
    try:
        return json.loads(body.decode("utf-8"))
    except UnicodeDecodeError:  # some assessment records are served as Windows-1252 (e.g. a '½' in a basis text)
        return json.loads(body.decode("cp1252"))


# 1. NOAA Stock SMART
ents = sis("ss_entities.json", {"method": "searchEntities", "entName": "%", "scId": "%", "jurId": "%", "fmpId": "%", "ecoId": "%"})["data"]
ss = {}
for e in ents:
    d = sis(f"ss_entity_{e['id']}.json", {"method": "getDataForEntity", "entityId": e["id"], "categories": []})
    ss[e["id"]] = {"name": e["name"].split(" | ")[0], "entity": d.get("entity") or {}, "asmts": d.get("asmts") or []}
latest = {}
docs = 0
# The servlet answers about one call every 3 s, so the newest assessment's detail is read for a seeded sample of 150
# stocks (every entity's assessment list is read in full above).
random.seed(20261205)
detail_ids = set(random.sample(sorted(k for k, v in ss.items() if v["asmts"]), 150))
for eid, v in ss.items():
    if eid not in detail_ids:
        continue
    a = max(v["asmts"], key=lambda x: (int(x.get("as_year") or 0), int(x["assessment_id"])))
    d = sis(f"ss_asmt_{a['assessment_id']}.json", {"method": "getAsmtById", "entityId": eid, "asmtId": a["assessment_id"]})
    rec = {k: v2 for k, v2 in (d.get("asmt") or {}).items() if not PERSONAL.search(k)}
    rec["_doc_titles"] = [x.get("fl_title") for x in d.get("docList") or []]
    docs += len(rec["_doc_titles"])
    latest[eid] = rec
years = collections.Counter(max(int(a.get("as_year") or 0) for a in v["asmts"]) for v in ss.values() if v["asmts"])
all_asmt_years = collections.Counter(int(a.get("as_year") or 0) for v in ss.values() for a in v["asmts"])
out["noaa_stocksmart"] = {
    "entities": len(ents), "entities_with_assessments": sum(1 for v in ss.values() if v["asmts"]),
    "assessments_total": sum(len(v["asmts"]) for v in ss.values()),
    "assessment_year_range": [min(y for y in all_asmt_years if y), max(all_asmt_years)],
    "assessments_by_year_recent": {y: all_asmt_years[y] for y in sorted(all_asmt_years) if y >= 2022},
    "by_science_center": dict(collections.Counter(v["entity"].get("sc_name") for v in ss.values()).most_common()),
    "by_jurisdiction_top": collections.Counter(v["entity"].get("jur_name") for v in ss.values()).most_common(12),
    "detail_sample_size": len(latest),
    "latest_assessment_year_counts_recent": {y: years[y] for y in sorted(years) if y >= 2022},
    "latest_with_b_bmsy_ratio": sum(1 for r in latest.values() if r.get("as_b_bmsy_ratio")),
    "latest_with_f_fmsy_ratio": sum(1 for r in latest.values() if r.get("as_f_fmsy_ratio")),
    "latest_stock_level_bmsy": dict(collections.Counter(r.get("as_stock_level_bmsy") or "none" for r in latest.values()).most_common()),
    "latest_review_type": collections.Counter(r.get("as_review_type") or "none" for r in latest.values()).most_common(6),
    "latest_model_top": collections.Counter(r.get("as_model") or "none" for r in latest.values()).most_common(8),
    "newest_date_modified": max((r.get("date_modified") or "01/01/1900")[-4:] + (r.get("date_modified") or "")[:5] for r in latest.values()),
    "latest_with_report_titles": sum(1 for r in latest.values() if r["_doc_titles"]), "report_titles": docs,
    "assessment_fields_dropped_as_personal": sorted({k for k in ["created_by", "modified_by", "as_point_of_contact", "as_locked_flag_by"]}),
}

# 2. ICES Stock Assessment Graphs: stock list per assessment year
sag = []
for y in range(2015, 2027):
    sag += json.loads(s.get(f"sag_stocklist_{y}.json", f"https://sag.ices.dk/SAG_API/api/StockList?year={y}"))
akeys = {r["AssessmentKey"]: r for r in sag}
pub = [r for r in sag if (r.get("Status") or "").strip() == "Published"]
out["ices_sag"] = {
    "rows_2015_2026": len(sag), "distinct_assessment_keys": len(akeys), "published": len(pub),
    "distinct_stock_labels": len({r["StockKeyLabel"] for r in sag}),
    "by_year": dict(collections.Counter(r["AssessmentYear"] for r in sag)),
    "purpose": dict(collections.Counter(r.get("Purpose") for r in sag).most_common()),
    "with_link_to_advice": sum(1 for r in sag if r.get("LinkToAdvice")),
    "with_advice_doi": sum(1 for r in sag if "ices.advice." in (r.get("LinkToAdvice") or "")),
    "newest_modified": max((r.get("ModifiedDate") or "")[6:10] + (r.get("ModifiedDate") or "")[3:5] + (r.get("ModifiedDate") or "")[:2] for r in sag),
    "model_type": collections.Counter(r.get("ModelType") for r in sag).most_common(6),
}

# 3. ICES advice (ICES Library on figshare): seeded sample of advice DOIs from published 2023-2026 assessments
cands = sorted({(re.search(r"ices\.advice\.(\d+)", r["LinkToAdvice"]).group(1), r["StockKeyLabel"]) for r in pub
                if r["AssessmentYear"] >= 2023 and re.search(r"ices\.advice\.(\d+)", r.get("LinkToAdvice") or "")})
random.seed(20261205)
sample = random.sample(cands, 80)
adv = []
for aid, label in sample:
    body, err = s.try_get(f"figshare_{aid}.json", f"https://api.figshare.com/v2/articles/{aid}")
    if err:
        adv.append({"id": aid, "label": label, "error": err})
        continue
    d = json.loads(body)
    text = re.sub(r"<[^>]+>", " ", d.get("description") or "")
    adv.append({"id": aid, "label": label, "title": re.sub(r"<[^>]+>", "", d.get("title") or ""), "license": (d.get("license") or {}).get("name"),
                "tags": d.get("tags") or [], "published": d.get("published_date"), "text": text,
                "files": [f["name"] for f in d.get("files") or []]})
ok = [a for a in adv if "text" in a]
arx = {
    "ices_advises_that": re.compile(r"ICES advises that", re.I),
    "catch_limit_in_tonnes": re.compile(r"no more than\s+[\d\s,]+\s*tonnes", re.I),
    "zero_catch": re.compile(r"zero catch|no catch|should be zero", re.I),
    "msy_approach": re.compile(r"MSY approach", re.I),
    "precautionary_approach": re.compile(r"precautionary approach", re.I),
    "management_plan": re.compile(r"management (plan|strategy)", re.I),
    "advice_years_stated": re.compile(r"\b20(2[3-9])\b"),
}
out["ices_advice_figshare"] = {
    "candidate_advice_dois_2023_2026": len(cands), "sampled": len(sample), "fetched": len(ok),
    "errors": collections.Counter(a["error"] for a in adv if "error" in a).most_common(),
    "license": dict(collections.Counter(a["license"] for a in ok)),
    "with_description": sum(1 for a in ok if a["text"].strip()), "description_chars": sum(len(a["text"]) for a in ok),
    "regex_hits": {k: sum(1 for a in ok if p.search(a["text"])) for k, p in arx.items()},
    "tag_names_the_sag_stock_label": sum(1 for a in ok if a["label"] in a["tags"]),
    "pdf_attached": sum(1 for a in ok if any(f.lower().endswith(".pdf") for f in a["files"])),
}

# 4. RAM Legacy Stock Assessment Database v4.66 (Zenodo)
zrec = json.loads(s.get("ram_zenodo_record.json", "https://zenodo.org/api/records/14043031"))
zbody = s.get("ram_v466.zip", "https://zenodo.org/api/records/14043031/files/RAMLDB%20v4.66.zip/content", timeout=900)
z = zipfile.ZipFile(io.BytesIO(zbody))
x = z.read("RAMLDB v4.66/Excel/RAMLDB v4.66 (assessment data only).xlsx")
sheets = dict(re.findall(r'<sheet [^>]*name="([^"]+)"[^>]*r:id="rId(\d+)"', zipfile.ZipFile(io.BytesIO(x)).read("xl/workbook.xml").decode()))


def table(name, keep):
    rows = s.xlsx_rows(x, int(sheets[name]))
    return [{k: v for k, v in zip(rows[0], r) if k in keep} for r in rows[1:]]


stock = table("stock", {"stockid", "tsn", "scientificname", "commonname", "areaid", "stocklong", "region", "primary_country", "state"})
asmt = table("assessment", {"assessid", "assessorid", "stockid", "stocklong", "assessyear", "assesscomments", "notes", "mostrecent", "assessmethod"})
stocks = {r["stockid"]: r for r in stock}
ices_re = re.compile(r"ICES Stock (\S+) in (\d{4}) \(Assessment Key (\d+)\)")
sis_re = re.compile(r"^SIS Stock (.+) from (\d{4}) assessment$")
ram_ices = [(a, ices_re.search(a["assesscomments"] or "")) for a in asmt]
ram_ices = [(a, m) for a, m in ram_ices if m]
ram_sis = [(a, sis_re.match((a["assesscomments"] or "").strip())) for a in asmt]
ram_sis = [(a, m) for a, m in ram_sis if m]
out["ram_legacy"] = {
    "zenodo_version": zrec["metadata"].get("version"), "zenodo_publication_date": zrec["metadata"].get("publication_date"),
    "zenodo_license": (zrec["metadata"].get("license") or {}).get("id"), "zip_bytes": len(zbody),
    "stocks": len(stock), "stocks_current": sum(1 for r in stock if r["state"] == "Current"),
    "regions": len({r["region"] for r in stock}), "assessments": len(asmt),
    "most_recent_flagged": sum(1 for a in asmt if a["mostrecent"] in ("999", "-1")),
    "assessor_top": collections.Counter(a["assessorid"] for a in asmt).most_common(10),
    "newest_assessyear_end": max(a["assessyear"][-4:] for a in asmt if re.match(r"^\d{4}-\d{4}$", a["assessyear"] or "")),
    "assessments_citing_ices_assessment_key": len(ram_ices), "assessments_citing_sis_stock": len(ram_sis),
    "stocks_with_itis_tsn": sum(1 for r in stock if (r["tsn"] or "").isdigit()),
}

# 5. Joins
# a. RAM -> ICES SAG on the cited ICES assessment key (declared)
res = [(a, m, akeys.get(int(m.group(3)))) for a, m in ram_ices]
hit = [(a, m, r) for a, m, r in res if r]
out["join_ram_ices_assessment_key"] = {
    "ram_assessments_citing_a_key": len(res), "distinct_keys_cited": len({m.group(3) for _, m, _ in res}),
    "resolve_to_sag_2015_2026": len(hit),
    "stock_label_agrees": sum(1 for a, m, r in hit if r["StockKeyLabel"] == m.group(1)),
    "assessment_year_agrees": sum(1 for a, m, r in hit if str(r["AssessmentYear"]) == m.group(2)),
    "cited_years": dict(collections.Counter(m.group(2) for _, m, _ in res)),
    "ram_stocks_covered": len({a["stockid"] for a, _, _ in hit}),
    "sag_stock_labels_covered": len({r["StockKeyLabel"] for _, _, r in hit}),
}
# b. RAM -> NOAA Stock SMART on the cited SIS stock name (candidate: a name)
ss_by_name = collections.defaultdict(list)
for eid, v in ss.items():
    ss_by_name[v["name"].strip().lower()].append(eid)
res_b = [(a, m, ss_by_name.get(m.group(1).strip().lower(), [])) for a, m in ram_sis]
hit_b = [(a, m, e) for a, m, e in res_b if len(e) == 1]
out["join_ram_stocksmart_sis_name"] = {
    "ram_assessments_citing_sis_stock": len(res_b), "distinct_sis_names_cited": len({m.group(1) for _, m, _ in res_b}),
    "resolve_to_exactly_one_stocksmart_entity": len(hit_b), "resolve_to_several": sum(1 for _, _, e in res_b if len(e) > 1),
    "distinct_names_resolved": len({m.group(1) for _, m, _ in hit_b}),
    "ram_stocks_covered": len({a["stockid"] for a, _, _ in hit_b}), "stocksmart_entities_covered": len({e[0] for _, _, e in hit_b}),
    "cited_assessment_year_present_in_stocksmart": sum(1 for a, m, e in hit_b if any(x.get("as_year") == m.group(2) for x in ss[e[0]]["asmts"])),
}
# c. ICES SAG -> ICES advice (same publisher): the advice record's tags name the SAG stock label
out["join_sag_advice_doi"] = {"sampled_advice_dois": len(ok), "tag_names_stock_label": out["ices_advice_figshare"]["tag_names_the_sag_stock_label"]}

random.seed(20261205)
pairs = {"ram_ices_assessment_key": [], "ram_stocksmart_sis_name": []}
for a, m, r in random.sample(hit, 20):
    st = stocks.get(a["stockid"], {})
    pairs["ram_ices_assessment_key"].append({"ram_assessid": a["assessid"], "ram_stocklong": a["stocklong"], "ram_scientificname": st.get("scientificname"),
                                             "cited": m.group(0), "sag_stock_label": r["StockKeyLabel"], "sag_year": r["AssessmentYear"],
                                             "sag_description": r["StockDescription"], "sag_species": r.get("SpeciesName")})
for a, m, e in random.sample(hit_b, 20):
    st = stocks.get(a["stockid"], {})
    v = ss[e[0]]
    pairs["ram_stocksmart_sis_name"].append({"ram_assessid": a["assessid"], "ram_stocklong": a["stocklong"], "ram_region": st.get("region"),
                                             "ram_assessor": a["assessorid"], "cited": m.group(0), "stocksmart_entity_id": e[0],
                                             "stocksmart_name": v["name"], "stocksmart_science_center": v["entity"].get("sc_name"),
                                             "stocksmart_jurisdiction": v["entity"].get("jur_name"),
                                             "stocksmart_assessment_years": sorted({x.get("as_year") for x in v["asmts"]})})
pairs["ices_advice_sample_texts"] = [{"id": a["id"], "label": a["label"], "title": a["title"], "text": a["text"][:300]} for a in ok[:20]]
json.dump(pairs, open(os.path.join(HERE, "fishstock_handcheck_pairs.json"), "w"), indent=1, ensure_ascii=False)
out["handcheck_pairs_written_to"] = "fishstock_handcheck_pairs.json"

# 6. Terms
out["terms"] = {
    "ices_data_policy": check("terms_ices.html", "https://www.ices.dk/data/guidelines-and-policy/Pages/ICES-data-policy.aspx",
                              ["All public data are under the Creative Commons ( CC BY 4.0 ) licence"], keywords=("exclusion", "restricted")),
    "ram_zenodo_record": check("terms_ram_zenodo.html", "https://zenodo.org/records/14043031", ["License Creative Commons Attribution 4.0 International"]),
    "cc_by": check("terms_ccby_fish.html", "https://creativecommons.org/licenses/by/4.0/",
                   ["Share — copy and redistribute the material in any medium or format for any purpose, even commercially."]),
    "us_government_works": check("terms_usa_gov.html", "https://www.usa.gov/government-copyright",
                                 ["Government work is something created by a U.S. government officer or employee as part of their official duties."]),
    "ramlegacy_site": check("terms_ramlegacy.html", "https://www.ramlegacy.org/", [], keywords=("licen", "cite", "citation", "terms")),
}
s.write(__file__, out)
