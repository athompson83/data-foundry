"""Round 45 (2026-12-21) scout: agricultural-market-price-reports (prefix agmkt).

Measures, with live requests and the declared User-Agent (scoutlib):
  * USDA AMS LMR DataMart (mpr.datamart.ams.usda.gov, public JSON): report catalogue, latest report rows for nine
    mandatory-price-reporting slugs, and the year-ago LM_CT150 issue.
  * USDA AMS Market News PDF reports (www.ams.usda.gov/mnreports/ams_<slug>.pdf): the same nine slugs as fixed-width
    text (pdftotext -layout), agreement of each DataMart price row with a line of the PDF; and the Iowa Daily Cash
    Grain Bids report (slug 2850, no DataMart counterpart) parsed for state average and regional corn/soybean bids.
  * European Commission DG AGRI agri-food data portal API (beef, cereal, raw milk prices).
  * FAO GIEWS FPMA tool API (series catalogue and the series it attributes to the European Commission DG AGRI).
  * Statistics Canada table 32-10-0077-01 farm product prices (full CSV zip).
  * Status checks of the parked members (MARS API, My Market News, AHDB, Bord Bia, AMS legacy text files) and terms.

Join measured: FAO FPMA monthly raw-milk national averages (source cited as EC DG AGRI) = EC rawMilk monthly price for
the same member state and month (candidate: country + product + month + value). Intra-AMS: PDF report line =
DataMart row for the same slug and report date.

Needs pdftotext (poppler-utils) on PATH. Run: SCOUT_CACHE=<dir> python3 agmkt_measure.py
"""
import collections, io, json, os, re, statistics, subprocess, sys, tempfile, urllib.error, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib  # noqa: E402
from scoutlib import get, try_get, status  # noqa: E402
import termslib  # noqa: E402

DM = "https://mpr.datamart.ams.usda.gov/services/v1.1/reports"
EC = "https://api.tech.ec.europa.eu/agrifood/api"
FPMA = "https://fpma.fao.org/giews/v4/global/price_module/api/v1"
out = {"round": "2026-12-21", "dataset": "agricultural-market-price-reports"}


def pdf_text(body):
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(body)
        f.flush()
        return subprocess.run(["pdftotext", "-layout", f.name, "-"], capture_output=True, check=True).stdout.decode("utf-8", "replace")


def num(s):
    return float(s.replace(",", "")) if s not in (None, "") else None


# ---------------------------------------------------------------- USDA AMS LMR DataMart
catalogue = json.loads(get("dm_reports.json", DM))
codes = {}
for r in catalogue:
    m = re.search(r"\((LM_[A-Z]{2}\d{3}|[A-Z]{2}_[A-Z]{2}\d{3})\)\s*$", r["report_title"])
    if m:
        codes[r["slug_id"]] = m.group(1)
pub_years = collections.Counter(r["published_date"][6:10] for r in catalogue)
market_types = collections.Counter(mt for r in catalogue for mt in r["market_types"])
out["datamart_catalogue"] = {
    "reports": len(catalogue),
    "with_report_code_in_title": len(codes),
    "published_in_2026": pub_years.get("2026", 0),
    "published_year_counts": dict(sorted(pub_years.items())),
    "market_types": dict(market_types.most_common()),
}

# Nine current LMR reports: (slug, DataMart section that carries the price rows)
SLUGS = [(2477, "Detail"), (2466, "Detail"), (2481, "Detail"), (2485, "Detail"), (2487, "Detail"),
         (2488, "Detail"), (2524, "Weekly Volume and Weighted Average Price of Barrows/Gilts by Purchase Type"),
         (2511, "Barrows/Gilts"), (2453, "Current Cutout Values")]
PRICE_KEYS = re.compile(r"(weighted_avg_price|^wtd_avg_\d|wtd_avg_price|avg_price|base_price|net_price|price_avg|cutout_value|_cutout$|^choice_|^select_)")
VOL_KEYS = ("head_count", "head_count_number", "number_trades", "total_pounds", "load_count", "loads")
def rdate(row):
    return next((row[k] for k in ("report_date", "report_date_end", "report_end_date", "for_date_begin") if row.get(k)), None)


per_slug, mismatches, pdf_rows_sample, row_ids = {}, [], [], []
for slug, section in SLUGS:
    urllib_section = section.replace(" ", "%20")  # DataMart wants the slash in a section name unescaped
    body, err = try_get(f"dm_{slug}_latest.json", f"{DM}/{slug}/{urllib_section}?lastReports=1")
    pdf, perr = try_get(f"ams_{slug}.pdf", f"https://www.ams.usda.gov/mnreports/ams_{slug}.pdf")
    rec = {"code": codes.get(str(slug), codes.get(slug)), "section": section, "datamart_error": err, "pdf_error": perr}
    if body is None or pdf is None:
        per_slug[slug] = rec
        continue
    j = json.loads(body)
    rows = j.get("results", [])
    text = pdf_text(pdf)
    lines = text.splitlines()
    pdf_date = re.search(r"(January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, \d{4}", text)
    code_in_pdf = rec["code"] in text if rec["code"] else False
    slug_in_pdf = f"viewreport/{slug}" in text.lower()
    checked = matched = 0
    for row in rows:
        prices = [(k, v) for k, v in row.items() if v not in (None, "", "0.00") and isinstance(v, str) and PRICE_KEYS.search(k) and re.fullmatch(r"-?[\d,]+\.\d{2}", v)]
        if not prices:
            continue
        vol = next((row[k] for k in VOL_KEYS if row.get(k) not in (None, "", "0")), None)
        k, v = prices[0]
        checked += 1
        hit = any(v in ln and (vol is None or vol in ln) for ln in lines)
        if not hit and vol is not None:  # the volume may sit on the line above a wrapped price line
            hit = any(v in ln for ln in lines) and vol in text
        matched += hit
        ident = {"slug_id": slug, "report_date": rdate(row), "field": k, "value": v, "volume": vol,
                 "class": row.get("class_description") or row.get("classification_desc") or row.get("purchase_type") or row.get("type"),
                 "grade": row.get("grade_description") or row.get("selling_basis_description") or row.get("selling_basis_desc"), "in_pdf": hit}
        row_ids.append(ident)
        if not hit:
            mismatches.append(ident)
    rec.update({"datamart_rows": len(rows), "datamart_report_date": rdate(rows[0]) if rows else None,
                "pdf_bytes": len(pdf), "pdf_lines": len(lines), "pdf_pages": text.count("\f") + 1,
                "pdf_report_date": pdf_date.group(0) if pdf_date else None, "pdf_cites_report_code": code_in_pdf,
                "pdf_cites_viewreport_slug": slug_in_pdf, "price_rows_checked": checked, "price_rows_found_in_pdf": matched})
    per_slug[slug] = rec
out["ams_pdf_vs_datamart"] = {
    "per_slug": per_slug,
    "total_checked": sum(r.get("price_rows_checked", 0) for r in per_slug.values()),
    "total_matched": sum(r.get("price_rows_found_in_pdf", 0) for r in per_slug.values()),
    "same_issue_date": sum(1 for r in per_slug.values() if r.get("pdf_report_date") and r.get("datamart_report_date")),
    "mismatches_sample": mismatches[:25],
}
out["_row_ids"] = row_ids

# 5-area steers, week ending 2026-12-13 (ISO week 50) and the year-ago issue
def ct150_steers(rows):
    return {r["grade_description"].strip(): (r["weighted_avg_price"], r["head_count"]) for r in rows
            if r["class_description"] == "STEER" and r["selling_basis_description"] == "LIVE FOB"}
now = json.loads(get("dm_2477_latest.json", f"{DM}/2477/Detail?lastReports=1"))["results"]
ago = json.loads(get("dm_2477_20251215.json", f"{DM}/2477/Detail?q=report_date=12/15/2025"))["results"]
out["ct150_week50"] = {"report_date_now": now[0]["report_date"], "steers_live_fob_now": ct150_steers(now),
                       "report_date_year_ago": ago[0]["report_date"] if ago else None, "steers_live_fob_year_ago": ct150_steers(ago)}

# Iowa Daily Cash Grain Bids (slug 2850): free text with no DataMart counterpart
ia = pdf_text(get("ams_2850.pdf", "https://www.ams.usda.gov/mnreports/ams_2850.pdf"))
state = re.search(r"State Average Price: Corn -- \$([\d.]+) \(([-+.\dA-Z]+)\) ([^|]+)\| Soybeans -- \$([\d.]+) \(([-+.\dA-Z]+)\) (.+)", ia)
region_rows = re.findall(r"^\s*(Northwest|North Central|Northeast|Southwest|South Central|Southeast|West Central|Central|East Central)\s+Bid\s+(-?[\d.]+[A-Z])(?: to (-?[\d.]+[A-Z]))?.*?\s(\d+\.\d{4})(?:-(\d+\.\d{4}))?\s.*?\s(\d+\.\d{4}) (\d+\.\d{4})\s", ia, flags=re.M)
out["ams_iowa_cash_grain_2850"] = {
    "report_date": (re.search(r"Grain Report for (\d+/\d+/\d{4})", ia) or [None, None])[1],
    "state_average": {"corn": state.group(1), "corn_basis": state.group(2), "corn_change": state.group(3).strip(),
                      "soybeans": state.group(4), "soybeans_basis": state.group(5), "soybeans_change": state.group(6).strip()} if state else None,
    "regional_bid_rows_parsed": len(region_rows),
    "regional_rows_sample": [dict(zip(["region", "basis_low", "basis_high", "price_low", "price_high", "average", "year_ago"], r)) for r in region_rows[:8]],
    "lines": len(ia.splitlines()),
}

# ---------------------------------------------------------------- European Commission agri-food data portal
def ec_price(s):
    return float(s.replace("€", "").replace(".", "").replace(",", ".")) if "," in s else float(s.replace("€", "").replace(",", ""))

beef = json.loads(get("ec_beef_IE_2026w48_50.json", f"{EC}/beef/prices?memberStateCodes=IE&beginDate=23/11/2026&endDate=13/12/2026"))
beef_ago = json.loads(get("ec_beef_IE_2025w50.json", f"{EC}/beef/prices?memberStateCodes=IE&beginDate=08/12/2025&endDate=14/12/2025"))
def pick(rows, code, week):
    return [r["price"] for r in rows if r.get("productCode") == code and r.get("weekNumber") == week]
out["ec_beef_ie"] = {"rows": len(beef), "weeks": sorted({r["weekNumber"] for r in beef}),
                     "categories": dict(collections.Counter(r["category"] for r in beef)),
                     "product_codes": len({r["productCode"] for r in beef}),
                     "young_bulls_R3_week50_2026": pick(beef, "AR3", 50), "young_bulls_R3_week50_2025": pick(beef_ago, "AR3", 50)}
cer = json.loads(get("ec_cereal_FR_2026w50.json", f"{EC}/cereal/prices?memberStateCodes=FR&beginDate=07/12/2026&endDate=13/12/2026"))
cer_ago = json.loads(get("ec_cereal_FR_2025w50.json", f"{EC}/cereal/prices?memberStateCodes=FR&beginDate=08/12/2025&endDate=14/12/2025"))
out["ec_cereal_fr"] = {"rows_week_2026_12_07": len(cer), "products_markets": sorted({(r["productName"], r["marketName"], r["stageName"]) for r in cer}),
                       "week_numbers_reported": sorted({r["weekNumber"] for r in cer}),
                       "milling_wheat_rouen_2026": [r["price"] for r in cer if r["productName"] == "Milling wheat" and r["marketName"] == "Rouen"],
                       "milling_wheat_rouen_2025": [r["price"] for r in cer_ago if r["productName"] == "Milling wheat" and r["marketName"] == "Rouen"]}
MS = ["AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "ES", "FI", "FR", "GR", "HR", "HU", "IE", "IT", "LT", "LU", "LV", "MT", "NL", "PL", "PT", "RO", "SE", "SI", "SK"]
milk = json.loads(get("ec_rawmilk_2025_2026.json", f"{EC}/rawMilk/prices?memberStateCodes={','.join(MS)}&beginDate=01/01/2025&endDate=30/11/2026"))
ec_milk = {(r["memberStateCode"], r["year"], r["month"]): ec_price(r["price"]) for r in milk if r["product"] == "Raw milk"}
out["ec_raw_milk"] = {"rows": len(milk), "raw_milk_values": len(ec_milk), "member_states": len({k[0] for k in ec_milk}),
                      "products": dict(collections.Counter(r["product"] for r in milk)),
                      "latest_month": max((k[1], k[2]) for k in ec_milk)}

# ---------------------------------------------------------------- FAO GIEWS FPMA
series = json.loads(get("fpma_series.json", f"{FPMA}/FpmaSerie/?format=json"))["results"]
src = collections.Counter(s["source_name"] for s in series)
ec_series = [s for s in series if "Directorate-General for Agriculture" in s["source_name"]]
out["fpma_catalogue"] = {"series": len(series), "countries": len({s["iso3_country_code"] for s in series}), "sources": len(src),
                         "price_types": dict(collections.Counter(s["price_type"] for s in series)),
                         "periodicity": dict(collections.Counter(p["period"] for s in series for p in s["periodicity"])),
                         "series_citing_ec_dg_agri": len(ec_series),
                         "ec_series_source_urls": dict(collections.Counter(s["source_url"] for s in ec_series)),
                         "ec_series_commodities": dict(collections.Counter(s["commodity_name"] for s in ec_series)),
                         "series_citing_usda": {k: v for k, v in src.items() if "USDA" in k},
                         "series_with_latest_end_2026": sum(1 for s in series if any(p["end_date"] >= "2026-01-01" for p in s["periodicity"]))}
ISO3 = {"AUT": "AT", "BEL": "BE", "BGR": "BG", "CYP": "CY", "CZE": "CZ", "DEU": "DE", "DNK": "DK", "EST": "EE", "ESP": "ES", "FIN": "FI", "FRA": "FR",
        "GRC": "GR", "HRV": "HR", "HUN": "HU", "IRL": "IE", "ITA": "IT", "LTU": "LT", "LUX": "LU", "LVA": "LV", "MLT": "MT", "NLD": "NL", "POL": "PL",
        "PRT": "PT", "ROU": "RO", "SWE": "SE", "SVN": "SI", "SVK": "SK"}
milk_series = sorted((s for s in ec_series if s["commodity_name"] == "Milk (raw)"), key=lambda s: s["iso3_country_code"])
prices = json.loads(get("fpma_milk_prices.json", f"{FPMA}/FpmaSeriePrice/?format=json&uuid__in={','.join(s['uuid'] for s in milk_series)}"))["results"]
by_uuid = {p["uuid"]: p["datapoints"] for p in prices}
pairs, eq, near, lagged, diffs = [], 0, 0, 0, []
for s in milk_series:
    ms = ISO3[s["iso3_country_code"]]
    for d in by_uuid.get(s["uuid"], []):
        y, m = int(d["date"][:4]), int(d["date"][5:7])
        if y < 2025 or (ms, y, m) not in ec_milk:
            continue
        e, f = ec_milk[(ms, y, m)], round(d["price_value"], 2)
        same = abs(e - f) < 0.005
        prev = ec_milk.get((ms, y, m - 1) if m > 1 else (ms, y - 1, 12))
        is_lag = (not same) and prev is not None and abs(prev - f) < 0.005
        eq += same
        lagged += is_lag
        near += (not same) and abs(e - f) <= 0.10
        if not same:
            diffs.append(round(f - e, 2))
        pairs.append({"ms": ms, "month": f"{y}-{m:02d}", "fpma_uuid": s["uuid"], "fpma_datapoint_id": d["id"], "fpma": f, "ec": e, "equal": same, "equals_ec_previous_month": is_lag})
out["join_fpma_vs_ec_raw_milk"] = {"fpma_series": len(milk_series), "pairs": len(pairs), "equal": eq, "within_0_10_not_equal": near,
                                   "unequal_but_equal_to_ec_previous_month": lagged, "countries": len({p["ms"] for p in pairs}),
                                   "diff_median_unequal": statistics.median(diffs) if diffs else None,
                                   "pairs_sample": pairs[:: max(1, len(pairs) // 40)][:40]}
out["_pairs"] = pairs

# ---------------------------------------------------------------- Statistics Canada 32-10-0077-01
z = zipfile.ZipFile(io.BytesIO(get("statcan_32100077.zip", "https://www150.statcan.gc.ca/n1/tbl/csv/32100077-eng.zip")))
import csv  # noqa: E402
rows = list(csv.DictReader(io.TextIOWrapper(z.open("32100077.csv"), encoding="utf-8-sig")))
live = [r for r in rows if r["TERMINATED"] != "t"]
with_value = [r for r in rows if r["VALUE"]]
latest = max(r["REF_DATE"] for r in with_value)
ab_steers = {r["REF_DATE"]: r["VALUE"] for r in rows if r["GEO"] == "Alberta" and r["Farm products"] == "Steers for slaughter [111111113]" and r["REF_DATE"] >= "2025-09"}
out["statcan_32100077"] = {"rows": len(rows), "rows_with_value": len(with_value), "rows_not_terminated": len(live),
                           "products": len({r["Farm products"] for r in rows}), "products_not_terminated": len({r["Farm products"] for r in live}),
                           "geos": sorted({r["GEO"] for r in rows}), "ref_date_min": min(r["REF_DATE"] for r in rows), "ref_date_max": latest,
                           "units": dict(collections.Counter(r["UOM"] for r in rows)), "status_flags": dict(collections.Counter(r["STATUS"] for r in rows)),
                           "vectors": len({r["VECTOR"] for r in rows}), "alberta_slaughter_steers_recent": ab_steers,
                           "zip_members": z.namelist()}

# ---------------------------------------------------------------- parked members and legacy files
def probe(name, url):
    body, err = try_get(name, url, timeout=60)
    return {"url": url, "result": err or f"HTTP 200, {len(body)} bytes", "head": body[:240].decode("utf-8", "replace") if body else None}
out["parked_probes"] = {
    "mars_api_reports": probe("mars_reports.json", "https://marsapi.ams.usda.gov/services/v1.2/reports"),
    "mymarketnews_viewreport_2477": probe("mmn_2477.html", "https://mymarketnews.ams.usda.gov/viewReport/2477"),
    "ams_legacy_text_lm_ct150": probe("lm_ct150.txt", "https://www.ams.usda.gov/mnreports/lm_ct150.txt"),
    "ams_legacy_text_gx_gr110": probe("gx_gr110.txt", "https://www.ams.usda.gov/mnreports/gx_gr110.txt"),
    "bordbia_cattle_prices": probe("bordbia.html", "https://www.bordbia.ie/farmers-growers/prices-markets/cattle-trade-prices/"),
    "ahdb_gb_deadweight": probe("ahdb_gb_deadweight.html", "https://ahdb.org.uk/beef/gb-deadweight-cattle-prices"),
}

# ---------------------------------------------------------------- terms
out["terms"] = {
    "usa_gov": termslib.check("t_usagov.html", "https://www.usa.gov/government-copyright",
                              ["Government work is something created by a U.S. government officer or employee as part of their official duties.",
                               "You cannot use government materials in a way that implies endorsement by a government agency, official, or employee."]),
    "ec_legal_notice": termslib.check("t_ec.html", "https://commission.europa.eu/legal-notice_en",
                                      ["content owned by the EU on this website is licensed under the Creative Commons Attribution 4.0 International (CC BY 4.0) licence",
                                       "This means that reuse is allowed, provided appropriate credit is given and changes are indicated."]),
    "fao_db_terms": termslib.check("t_fao.html", "https://www.fao.org/contact-us/terms/db-terms-of-use/en/",
                                   ["all datasets disseminated through FAO corporate statistical databases (see examples in Annex 1) are licensed under the Creative Commons Attribution-4.0 International licence (CC BY 4.0)",
                                    "Datasets shall not be used for or in conjunction with the promotion of a commercial enterprise and/or its product(s) or services (s), and/or in any way that suggests that FAO endorses any specific company, products or services.",
                                    "FAO corporate statistical databases may include data provided by third parties which may not be redistributed or reused without the consent of the original data provider"],
                                   keywords=["FPMA", "GIEWS", "Annex"]),
    "statcan_licence": termslib.check("t_statcan.html", "https://www.statcan.gc.ca/en/reference/licence",
                                      ["Subject to this licence, Statistics Canada grants you a worldwide, royalty-free, non-exclusive licence to: use, reproduce, publish, freely distribute, or sell the Information"]),
    "ahdb_terms": termslib.check("t_ahdb.html", "https://ahdb.org.uk/terms-and-conditions",
                                 ["You may not, except with our prior written permission: 5.5.1 commercially exploit any content owned or licensed by AHDB",
                                  "You must not copy, modify, republish, sell or commercially use content without permission unless the relevant licence terms allow it."]),
}
out["terms_status_codes"] = {"ams_policies": status("https://www.ams.usda.gov/policies"), "usda_policies_and_links": status("https://www.usda.gov/policies-and-links")}

row_ids = out.pop("_row_ids")
pairs = out.pop("_pairs")
if scoutlib.CACHE:  # full identifier lists for samples.json, kept beside the cache, not in the evidence dir
    json.dump({"ams_rows": row_ids, "fpma_ec_milk_pairs": pairs}, open(os.path.join(scoutlib.CACHE, "agmkt_ids.json"), "w"))
scoutlib.write(__file__, out)
