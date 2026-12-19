#!/usr/bin/env python3
"""Round 43 (2026-12-19), step 3: widening food-and-health-recalls-global.

1. Re-tests USDA FSIS (fsis-recalls / us-fsis-recall-api-2026) from this egress with the declared User-Agent.
2. Measures the food slice of France's RappelConso V2 (fr-rappelconso-v2, DGCCRF) as the fallback new member:
   counts, dates, cadence, identifiers (GTIN, EU health mark), free text.
3. Joins it to existing members: GTIN (declared, product level) against openFDA food enforcement reports
   (fda-recalls), and brand token + date window (candidate) against UK FSA alerts (uk-fsa-food-alerts).
4. Capture completeness of uk-fsa-food-alerts: oldest record the API serves vs the registry claim.
Writes widen_measure.json. Stdlib only."""
import collections, datetime as dt, gzip, io, json, re, unicodedata, zipfile
from scoutlib import get, status, write
from termslib import check

out = {"run_date": "2026-12-19"}
gunzip = lambda b: gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b
D = lambda s: dt.date.fromisoformat(s[:10])

# --- 1. FSIS re-test ---------------------------------------------------------------------------------
fsis = {}
for u in ("https://www.fsis.usda.gov/fsis/api/recall/v/1", "https://www.fsis.usda.gov/robots.txt",
          "https://www.fsis.usda.gov/recalls", "https://www.fsis.usda.gov/policy/fsis-website-policies-and-important-links",
          "https://www.foodsafety.gov/recalls-and-outbreaks"):
    fsis[u] = status(u)
out["fsis_retest_http_status"] = fsis

# --- 2. RappelConso V2, food slice ---------------------------------------------------------------------
DS = "https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/rappelconso-v2-gtin-espaces"
meta = json.loads(gunzip(get("fr_meta.json", DS)))["metas"]["default"]
fr = json.loads(gunzip(get("fr_rc_food.json", DS + '/exports/json?where=categorie_produit%3D%22alimentation%22', timeout=600)))

def gs1_valid(g):
    if not g.isdigit() or len(g) not in (8, 12, 13, 14) or set(g) == {"0"}:
        return False
    t = sum(int(c) * (3 if i % 2 == 0 else 1) for i, c in enumerate(reversed(g[:-1])))
    return (10 - t % 10) % 10 == int(g[-1])

def fr_gtins(r):
    s = set()
    for item in r.get("identification_produits") or []:
        c = (item.split("$")[0] or "").strip().replace(" ", "")
        if gs1_valid(c) and len(c) >= 12:
            s.add(c.zfill(14))
    return s

HM = re.compile(r"\b([a-z]{2})[\s.-]*(\d{2,3}[\s.]?\d{3}[\s.]?\d{3})[\s.-]*(?:ce|ec|eg|ue|eu)\b")
for r in fr:
    r["_g"] = fr_gtins(r)
    r["_hm"] = {f"{a.upper()} {re.sub(r'[^0-9]', '', b)}" for a, b in HM.findall((r.get("marque_salubrite") or "").lower())}
TEXT = ("motif_rappel", "risques_encourus", "description_complementaire_risque", "preconisations_sanitaires", "informations_complementaires_publiques")
dates = sorted(r["date_publication"] for r in fr)
weeks = collections.Counter(D(x).isocalendar()[:2] for x in dates if x >= "2026-01-01")
out["rappelconso_food"] = {
    "metadata": {k: meta.get(k) for k in ("title", "license", "license_url", "modified", "data_processed", "records_count", "publisher")},
    "food_records": len(fr), "distinct_ids": len({r["id"] for r in fr}),
    "oldest_publication": dates[0][:10], "newest_publication": dates[-1][:10],
    "by_year": dict(sorted(collections.Counter(x[:4] for x in dates).items())),
    "published_2026_12_01_or_later": sum(1 for x in dates if x >= "2026-12-01"),
    "weeks_of_2026_with_a_notice": len(weeks), "median_notices_per_week_2026": sorted(weeks.values())[len(weeks) // 2] if weeks else 0,
    "by_subcategory": dict(collections.Counter(r.get("sous_categorie_produit") for r in fr).most_common(12)),
    "records_with_valid_gtin": sum(1 for r in fr if r["_g"]), "distinct_gtin14": len(set().union(*(r["_g"] for r in fr))),
    "records_with_marque_salubrite_text": sum(1 for r in fr if (r.get("marque_salubrite") or "").strip()),
    "records_with_parsed_eu_health_mark": sum(1 for r in fr if r["_hm"]), "distinct_parsed_eu_health_marks": len(set().union(*(r["_hm"] for r in fr))),
    "health_mark_country_prefixes": dict(collections.Counter(h[:2] for r in fr for h in r["_hm"]).most_common(8)),
    "records_with_brand": sum(1 for r in fr if (r.get("marque_produit") or "").strip()),
    "records_with_version_above_1": sum(1 for r in fr if (r.get("numero_version") or 1) > 1),
    "records_with_recall_reason": sum(1 for r in fr if (r.get("motif_rappel") or "").strip()),
    "free_text_characters_by_field": {f: sum(len(r.get(f) or "") for r in fr) for f in TEXT},
    "records_with_image_link": sum(1 for r in fr if r.get("liens_vers_les_images")),
    "records_with_contact_number": sum(1 for r in fr if r.get("numero_contact")),
    "reason_mentions": {k: sum(1 for r in fr if re.search(p, (r.get("motif_rappel") or "") + " " + (r.get("risques_encourus") or ""), re.I))
                        for k, p in (("listeria", r"list[eé]ri"), ("salmonella", r"salmonel"), ("e_coli_stec", r"coli|stec"),
                                     ("ethylene_oxide", r"oxyde d.[eé]thyl|\beto\b"), ("allergen", r"allerg"), ("foreign_body", r"corps [eé]tranger"))},
}
out["terms_check"] = [
    check("etalab_open_licence_2.md", "https://raw.githubusercontent.com/etalab/licence-ouverte/master/open-licence.md",
          ['The "Grantor" grants the "Reuser" the free, non-exclusive right to "Reuse" the "Information" subject of this licence, for commercial or non-commercial purposes, worldwide and for an unlimited period, in accordance with the conditions stated below.']),
    check("ogl3.html", "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/",
          ["exploit the Information commercially and non-commercially for example, by combining it with other Information, or by including it in your own product or application."]),
    # fallback considered: Singapore SFA (website terms vs dataset licence)
    check("sfa_terms.html", "https://www.sfa.gov.sg/terms-of-use",
          ["no part of The Website may be reproduced or reused for any commercial purposes whatsoever without our prior written permission.",
           "You can use, access, download, copy, distribute, transmit, modify, and adapt the datasets, or any derived analyses or applications, whether commercially or non-commercially"]),
]
out["sfa_food_alerts_page_status"] = status("https://www.sfa.gov.sg/food-information/food-alerts-and-recalls")

# --- 3a. GTIN join to openFDA food enforcement ------------------------------------------------------------
zb = get("fda_food_enf.zip", "https://download.open.fda.gov/food/enforcement/food-enforcement-0001-of-0001.json.zip", timeout=600)
z = zipfile.ZipFile(io.BytesIO(zb))
fdaj = json.loads(z.read(z.namelist()[0]))
fda = fdaj["results"]
fda_by_no = {x["recall_number"]: x for x in fda}
fdag = collections.defaultdict(set)
for x in fda:
    t = (x.get("code_info", "") + " " + x.get("product_description", "")).replace("-", "").replace(" ", "")
    for c in re.findall(r"(?<!\d)\d{12,14}(?!\d)", t):
        if gs1_valid(c):
            fdag[c.zfill(14)].add(x["recall_number"])
gt_pairs = sorted({(r["numero_fiche"], g, n) for r in fr for g in r["_g"] if g in fdag for n in fdag[g]})
out["gtin_join_fda"] = {
    "fda_food_enforcement_rows": len(fda), "fda_last_updated": fdaj["meta"]["last_updated"],
    "fda_report_date_range": [min(x["report_date"] for x in fda), max(x["report_date"] for x in fda)],
    "fda_distinct_valid_gtin14_in_code_info_or_description": len(fdag),
    "rc_food_records_with_valid_gtin": out["rappelconso_food"]["records_with_valid_gtin"],
    "rc_notices_with_a_gtin_in_fda": len({p[0] for p in gt_pairs}), "distinct_shared_gtins": len({p[1] for p in gt_pairs}),
    "fda_recall_numbers_matched": len({p[2] for p in gt_pairs}),
    "pairs": [{"rc_notice": a, "rc_date": next(r["date_publication"][:10] for r in fr if r["numero_fiche"] == a),
               "rc_brand": next(r["marque_produit"] for r in fr if r["numero_fiche"] == a),
               "rc_product": next(r["libelle"] for r in fr if r["numero_fiche"] == a)[:80],
               "rc_reason": next(r["motif_rappel"] or "" for r in fr if r["numero_fiche"] == a)[:120],
               "gtin14": g, "fda_recall_number": n, "fda_firm": fda_by_no[n]["recalling_firm"],
               "fda_initiation": fda_by_no[n]["recall_initiation_date"], "fda_product": fda_by_no[n]["product_description"][:120],
               "fda_reason": fda_by_no[n]["reason_for_recall"][:120]} for a, g, n in gt_pairs],
}

# --- 3b. Brand token + date window to UK FSA alerts ------------------------------------------------------
fsaj = json.loads(get("fsa_alerts.json", "https://data.food.gov.uk/food-alerts/id?_limit=5000"))
fsa = fsaj["items"]
norm = lambda s: unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
STOP = set("sans marque marques produit produits france fermier fermiere maison saveurs nature rappel retrait".split())
toks = lambda s: {t for t in re.findall(r"[a-z]{5,}", norm(s)) if t not in STOP}
fsat = [(i["notation"], D(i["created"]), set(re.findall(r"[a-z]{5,}", norm(i["title"] + " " + " ".join(p.get("productName", "") for p in i.get("productDetails", [])) + " " + (i.get("reportingBusiness") or {}).get("commonName", ""))))) for i in fsa]
dfF = collections.Counter(t for _, _, ft in fsat for t in ft)
dfR = collections.Counter(t for r in fr for t in toks(r["marque_produit"]))
base = lambda n: re.sub(r"-update-\d+$", "", n)
units = {}
for r in fr:
    bt = {t for t in toks(r["marque_produit"]) if dfF[t] <= 5 and dfR[t] <= 40}
    if not bt:
        continue
    d = D(r["date_publication"])
    for n, fd, ft in fsat:
        if abs((fd - d).days) <= 45 and bt & ft:
            k = (base(n), norm(r["marque_produit"]).replace("'", ""))
            u = units.setdefault(k, {"fsa_alert": base(n), "fsa_notations": set(), "rc_brand": r["marque_produit"], "rc_notices": set(), "shared_tokens": set()})
            u["fsa_notations"].add(n); u["rc_notices"].add(r["numero_fiche"]); u["shared_tokens"] |= bt & ft
fmap = {i["notation"]: i for i in fsa}
rmap = {r["numero_fiche"]: r for r in fr}
out["brand_join_fsa"] = {
    "rule": "RappelConso brand token (5+ letters, not in a stop list, in at most 5 FSA alerts and 40 RappelConso brands) appears in the FSA alert title, product names or reporting business, alert created within 45 days of the notice",
    "fsa_alerts": len(fsa), "rc_food_notices": len(fr),
    "rc_notices_in_a_pair": len(set().union(*(u["rc_notices"] for u in units.values()))) if units else 0,
    "distinct_fsa_base_alerts_in_a_pair": len({u["fsa_alert"] for u in units.values()}),
    "review_units_base_alert_x_rc_brand": len(units),
    "units": [{"fsa_alert": u["fsa_alert"], "fsa_title": fmap[u["fsa_alert"]]["title"] if u["fsa_alert"] in fmap else fmap[sorted(u["fsa_notations"])[0]]["title"],
               "fsa_created": (fmap.get(u["fsa_alert"]) or fmap[sorted(u["fsa_notations"])[0]])["created"],
               "rc_brand": u["rc_brand"], "rc_notices": sorted(u["rc_notices"]),
               "rc_first_product": rmap[sorted(u["rc_notices"])[0]]["libelle"][:80],
               "rc_first_reason": (rmap[sorted(u["rc_notices"])[0]]["motif_rappel"] or "")[:120],
               "shared_tokens": sorted(u["shared_tokens"])} for k, u in sorted(units.items())],
}

# --- 4. uk-fsa-food-alerts capture completeness ----------------------------------------------------------
created = sorted(i["created"] for i in fsa)
out["uk_fsa_capture"] = {
    "api_limit_requested": fsaj["meta"].get("limit"), "items_returned": len(fsa), "distinct_notations": len({i["notation"] for i in fsa}),
    "oldest_created": created[0], "newest_created": created[-1],
    "by_year": dict(sorted(collections.Counter(c[:4] for c in created).items())),
    "by_type": dict(collections.Counter(t.rsplit("/", 1)[-1] for i in fsa for t in i["type"] if not t.endswith("/Alert")).most_common()),
    "registry_claim_2026_10_01": "1,359 alerts 2018-01-09 to 2026-09-25",
    "oldest_alert_page_status": status(fmap[min(fsa, key=lambda i: i["created"])["notation"]]["alertURL"]),
}
# alert page status for the first alert (by created date) of each year: does the agency still serve the page the API cites?
first_of_year = {}
for i in sorted(fsa, key=lambda i: i["created"]):
    first_of_year.setdefault(i["created"][:4], i)
out["uk_fsa_capture"]["first_alert_of_each_year_page_status"] = {y: {"notation": i["notation"], "alertURL": i["alertURL"], "status": status(i["alertURL"]),
    "alerts_host_url": i["alertURL"].replace("https://www.food.gov.uk/", "https://alerts.food.gov.uk/").lower(),
    "alerts_host_status": status(i["alertURL"].replace("https://www.food.gov.uk/", "https://alerts.food.gov.uk/").lower())} for y, i in sorted(first_of_year.items())}
out["uk_fsa_capture"]["old_alerts_search_page_redirect_status"] = status("https://www.food.gov.uk/news-alerts/search/alerts")
write(__file__, out)
