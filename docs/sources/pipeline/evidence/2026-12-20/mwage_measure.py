"""Round 44 (2026-12-20) scout: minimum-wage-rates (statutory minimum wage rates by jurisdiction and worker class).

Run from this directory: SCOUT_CACHE=<dir> python3 mwage_measure.py  -> mwage_measure.json

Members measured live (one request at a time, declared User-Agent, via scoutlib):
  1. US DOL Wage and Hour Division: state minimum wage laws page, the 1968-2024 state history tables and the
     tipped-employee table (HTML prose and tables).
  2. GOV.UK National Minimum Wage and National Living Wage rates (GOV.UK content API JSON; rates in an HTML body).
  3. Employment and Social Development Canada "Historical minimum wage rates in Canada" (open.canada.ca CSV).
  4. Nova Scotia Labour, Skills and Immigration minimum wage history (data.novascotia.ca Socrata JSON).
  5. Oregon BOLI minimum wage schedule page (HTML table of standard, Portland metro and nonurban rates).
  6. Eurostat earn_mw_cur (monthly minimum wages, half-yearly, JSON-stat).
  7. ILOSTAT EAR_INEE_CUR_NB_A (monthly minimum wage by currency, annual, rplumber CSV) and its source dictionary.
  8. OECD DSD_EARNINGS@MW_CURP (minimum wages at current prices, SDMX CSV).
  9. Colorado state minimum wage by year (data.colorado.gov), recorded because its metadata names FRED/DOL as source.
Status checks: Fair Work Ombudsman and Fair Work Commission (Australia), the Canada.ca minimum wage service page, and
the OECD and ILO terms pages.

Joins measured on jurisdiction + effective date + rate (no register identifier exists for a rate, so every join is a
review candidate): GOV.UK vs OECD (UK), Eurostat vs ILOSTAT (Europe), ESDC vs Nova Scotia (NS), DOL vs Oregon BOLI
(Oregon), DOL federal vs OECD (USA).
"""
import csv, html, io, json, re
from collections import Counter

from scoutlib import get, status, try_get, write
import termslib

out = {"round": "2026-12-20", "dataset": "minimum-wage-rates", "as_of": "2026-12-20"}
TODAY = "2026-12-20"


def text(markup):
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", markup, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()


def tables(markup):
    """Every <table> as a list of rows of cell texts."""
    res = []
    for tb in re.findall(r"<table.*?</table>", markup, flags=re.S):
        rows = [[text(c) for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", r, flags=re.S)] for r in re.findall(r"<tr.*?</tr>", tb, flags=re.S)]
        res.append([r for r in rows if r])
    return res


def money(s):
    m = re.search(r"(\d+(?:\.\d+)?)", (s or "").replace(",", ""))
    return float(m.group(1)) if m else None


MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"], 1)}

# ---------------------------------------------------------------- 1. US DOL WHD
DOL = "https://www.dol.gov/agencies/whd"
state = get("dol_state", f"{DOL}/minimum-wage/state").decode("utf-8")
st = text(state)
out["dol_state_page"] = {
    "bytes": len(state),
    "basic_minimum_rate_statements": len(re.findall(r"Basic Minimum Rate \(per hour\)", st)),
    "dollar_amounts": len(re.findall(r"\$\d+(?:\.\d+)?", st)),
    "mentions_effective_or_adjusted": len(re.findall(r"effective|adjusted annually|indexed|cost of living|CPI", st, flags=re.I)),
    "oregon_statement": re.search(r"Oregon Basic Minimum Rate \(per hour\): .*?(?= Premium)", st).group(0) if "Oregon Basic" in st else None,
}
hist = get("dol_history", f"{DOL}/state/minimum-wage/history").decode("utf-8")
htabs = [t for t in tables(hist) if t and t[0][0].startswith("State or other")]
dol_hist = {}
years = []
for t in htabs:
    ys = [re.match(r"\d{4}", h).group(0) for h in t[0][1:]]
    years += ys
    for row in t[1:]:
        j = re.sub(r"\s*\(.*?\)|\s*\d$", "", row[0]).strip()
        for y, v in zip(ys, row[1:]):
            dol_hist.setdefault(j, {})[y] = v
cells = [v for j in dol_hist.values() for v in j.values()]
out["dol_history"] = {
    "tables": len(htabs),
    "jurisdiction_rows": len(dol_hist),
    "year_columns": len(years),
    "year_range": [min(years), max(years)],
    "cells": len(cells),
    "cells_with_a_rate": sum(1 for v in cells if re.search(r"\d", v)),
    "cells_no_state_minimum": sum(1 for v in cells if v.strip() in ("...", "…")),
    "cells_with_footnote_or_multiple_rates": sum(1 for v in cells if re.search(r"\([a-z]\)|&|-|/|\[", v)),
    "footnote_paragraphs": len(re.findall(r"<p>\s*\([a-z]\)", hist)),
}
tip = get("dol_tipped", f"{DOL}/state/minimum-wage/tipped").decode("utf-8")
tt = tables(tip)[0]
out["dol_tipped"] = {
    "rows": len(tt) - 1,
    "header": tt[0],
    "federal": tt[1],
    "rows_with_cash_wage": sum(1 for r in tt[1:] if len(r) > 3 and "$" in r[3]),
    "oregon": next((r for r in tt if r[0].startswith("Oregon")), None),
    "page_mentions_effective_date": re.findall(r"[Ee]ffective [A-Z][a-z]+ \d{1,2}, \d{4}", text(tip))[:5],
}
# ---------------------------------------------------------------- 2. GOV.UK
gov = json.loads(get("govuk_nmw", "https://www.gov.uk/api/content/national-minimum-wage-rates"))
body = gov["details"]["body"]
body = body if isinstance(body, str) else body[0]["content"]
uk_rates = []
for t in tables(body):
    head = t[0]
    for row in t[1:]:
        for cls, val in zip(head[1:], row[1:]):
            uk_rates.append({"period": row[0], "worker_class": cls, "gbp_per_hour": money(val)})
out["govuk"] = {
    "content_id": gov["content_id"], "public_updated_at": gov["public_updated_at"], "updated_at": gov["updated_at"],
    "schema_name": gov["schema_name"], "body_chars": len(text(body)),
    "tables": len(tables(body)), "rate_cells": len(uk_rates),
    "periods": sorted({r["period"] for r in uk_rates}),
    "worker_classes": sorted({r["worker_class"] for r in uk_rates}),
    "eligibility_prose_sentences": len(re.findall(r"[Aa]pprentices are entitled|You must be at least|aged \d+ (?:and over|or over)", text(body))),
}


def uk_start(period):
    """'April 2026' or 'April 2025 to March 2026' -> (year, month) the rate starts."""
    m = re.match(r"(\w+) (\d{4})", period)
    return int(m.group(2)), MONTHS[m.group(1).lower()]


headline = {}  # year the rate starts in April -> top adult (NLW) hourly rate
for r in uk_rates:
    if re.match(r"(21|23|25) and over", r["worker_class"]):
        headline[uk_start(r["period"])[0]] = r["gbp_per_hour"]
out["govuk"]["headline_rate_by_april"] = dict(sorted(headline.items()))

# ---------------------------------------------------------------- 3. ESDC Canada
pkg = json.loads(get("esdc_pkg", "https://open.canada.ca/data/api/3/action/package_show?id=390ee890-59bb-4f34-a37c-9732781ef8a0"))["result"]
esdc_url = next(r["url"] for r in pkg["resources"] if r["url"].endswith("wages_general-2.csv"))
esdc = list(csv.DictReader(io.StringIO(get("esdc_csv", esdc_url).decode("utf-8-sig"))))
out["esdc"] = {
    "license_id": pkg["license_id"], "metadata_modified": pkg["metadata_modified"], "frequency": pkg.get("frequency"),
    "rows": len(esdc), "columns": list(esdc[0].keys()),
    "jurisdictions": Counter(r["jurisdiction"] for r in esdc).most_common(),
    "effective_date_range": [min(r["effective_date"] for r in esdc), max(r["effective_date"] for r in esdc)],
    "forthcoming_rows_after_today": sum(1 for r in esdc if r["effective_date"] > TODAY),
    "rows_without_rate": sum(1 for r in esdc if not r["wage"].strip()),
    "rows_with_note": sum(1 for r in esdc if r["note"].strip()),
    "note_chars_max": max(len(r["note"]) for r in esdc),
}
svc = get("canada_service_general", "https://minwage-salairemin.service.canada.ca/en/general.html").decode("utf-8")
out["canada_service_page"] = {"bytes": len(svc), "table_data_rows": len(re.findall(r"<td", svc)), "note": "table rendered client-side; static HTML has headers only"}

# ---------------------------------------------------------------- 4. Nova Scotia
ns_meta = json.loads(get("ns_view", "https://data.novascotia.ca/api/views/nwgz-2j48.json"))
ns = json.loads(get("ns_rows", "https://data.novascotia.ca/resource/nwgz-2j48.json?$limit=5000"))
out["nova_scotia"] = {
    "license": ns_meta.get("license"), "department": ns_meta["metadata"]["custom_fields"]["Detailed Metadata"]["Department"],
    "rows_updated_at": ns_meta.get("rowsUpdatedAt"), "rows": len(ns),
    "effective_date_range": [min(r["effective_date"][:10] for r in ns), max(r["effective_date"][:10] for r in ns)],
    "classes": Counter((r.get("gender"), r.get("age"), r.get("experience_level")) for r in ns).most_common(8),
    "zones": len({r.get("provincial_zone") for r in ns}),
}

# ---------------------------------------------------------------- 5. Oregon BOLI
ors = get("oregon_schedule", "https://www.oregon.gov/boli/workers/Pages/minimum-wage-schedule.aspx").decode("utf-8")
orow = []
for t in tables(ors):
    for row in t:
        m = re.match(r"(\w+) (\d{1,2}), (\d{4})", row[0])
        if m and len(row) >= 4 and "$" in row[1]:
            orow.append({"effective": f"{m.group(3)}-{MONTHS[m.group(1).lower()]:02d}-{int(m.group(2)):02d}",
                         "standard": money(row[1]), "portland_metro": money(row[2]), "nonurban": money(row[3]), "raw": row[1:4]})
out["oregon_boli"] = {"rows": len(orow), "table": orow, "indexation_prose": "CPI" in text(ors) and "rounded to the nearest five cents" in text(ors)}
orp = get("oregon_page", "https://www.oregon.gov/boli/workers/pages/minimum-wage.aspx").decode("utf-8")
out["oregon_boli"]["main_page_states_tip_credit_illegal"] = "Tip credits are illegal in Oregon" in text(orp)

# ---------------------------------------------------------------- 6. Eurostat
es = json.loads(get("eurostat_earn_mw_cur", "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/earn_mw_cur?format=JSON&lang=EN"))
dims, size = es["id"], es["size"]
cats = [sorted(es["dimension"][k]["category"]["index"].items(), key=lambda x: x[1]) for k in dims]
esv = {}
for k, v in es["value"].items():
    k, idx = int(k), []
    for s in reversed(size):
        idx.append(k % s)
        k //= s
    key = tuple(cats[i][j][0] for i, j in enumerate(reversed(idx)))
    esv[key] = v
nac = {(g, t): v for (f, c, g, t), v in esv.items() if c == "NAC"}
out["eurostat"] = {
    "updated": es["updated"], "dimensions": dict(zip(dims, size)), "values": len(es["value"]),
    "nac_values": len(nac), "geos": [c[0] for c in cats[dims.index("geo")]],
    "time_range": [cats[dims.index("time")][0][0], cats[dims.index("time")][-1][0]],
    "uk_last_period": max(t for (g, t) in nac if g == "UK"),
    "status_flags": Counter(es.get("status", {}).values()).most_common(),
}

# ---------------------------------------------------------------- 7. ILOSTAT
ilo = list(csv.DictReader(io.StringIO(get("ilo_cur", "https://rplumber.ilo.org/data/indicator/?id=EAR_INEE_CUR_NB_A&format=.csv").decode("utf-8-sig"))))
toc = [r for r in csv.DictReader(io.StringIO(get("ilo_toc", "https://rplumber.ilo.org/metadata/toc/indicator/?lang=en&format=.csv").decode("utf-8-sig"))) if r["id"] == "EAR_INEE_CUR_NB_A"][0]
srcdic = {r[0]: r[1] for r in csv.reader(io.StringIO(get("ilo_source_dic", "https://rplumber.ilo.org/metadata/dic/?var=source&lang=en&format=.csv").decode("utf-8-sig")))}
lcu = [r for r in ilo if r["classif1"] == "CUR_TYPE_LCU"]
out["ilostat"] = {
    "indicator_label": toc["indicator.label"], "description": toc["description.label"][:400], "last_update": toc["last.update"],
    "rows": len(ilo), "lcu_rows": len(lcu), "ref_areas": len({r["ref_area"] for r in lcu}),
    "year_range": [min(r["time"] for r in lcu), max(r["time"] for r in lcu)],
    "source_types": Counter(srcdic.get(r["source"], "?").split(" - ")[0] for r in lcu).most_common(),
    "rows_with_indicator_note": sum(1 for r in lcu if r["note_indicator"]),
}

# ---------------------------------------------------------------- 8. OECD
oe = list(csv.DictReader(io.StringIO(get("oecd_mw_curp", "https://sdmx.oecd.org/public/rest/data/OECD.ELS.SAE,DSD_EARNINGS@MW_CURP,1.0/all?format=csvfilewithlabels").decode("utf-8-sig"))))
out["oecd"] = {
    "rows": len(oe), "ref_areas": len({r["REF_AREA"] for r in oe}),
    "year_range": [min(r["TIME_PERIOD"] for r in oe if r["TIME_PERIOD"]), max(r["TIME_PERIOD"] for r in oe)],
    "rows_without_period": sum(1 for r in oe if not r["TIME_PERIOD"]),
    "pay_periods": Counter(r["Pay period"] for r in oe).most_common(),
    "measures": Counter(r["Measure"] for r in oe).most_common(),
}
oecd_h = {(r["REF_AREA"], r["TIME_PERIOD"]): float(r["OBS_VALUE"]) for r in oe if r["PAY_PERIOD"] == "H" and r["OBS_VALUE"]}

# ---------------------------------------------------------------- 9. Colorado (derived)
co_meta = json.loads(get("co_view", "https://data.colorado.gov/api/views/cz77-cmtz.json"))
co = json.loads(get("co_rows", "https://data.colorado.gov/resource/cz77-cmtz.json?$limit=5000"))
cf = co_meta["metadata"]["custom_fields"]
out["colorado"] = {"license": co_meta.get("license"), "rows": len(co), "years": [co[0]["observationdate"][:4], co[-1]["observationdate"][:4]],
                   "publisher": cf["Publisher"]["Publisher Name"], "data_source": cf["Contributing Agency Information"]["Data Source"]}

# ---------------------------------------------------------------- status checks (parked members, terms)
def safe_status(url):
    """HTTP status, or the error type when the connection fails (a timeout is recorded, not hidden)."""
    try:
        return status(url)
    except Exception as e:
        return type(e).__name__


out["status_checks"] = {
    "fairwork_ombudsman_minimum_wages": safe_status("https://www.fairwork.gov.au/pay-and-wages/minimum-wages"),
    "fairwork_commission_annual_wage_reviews": safe_status("https://www.fwc.gov.au/hearings-decisions/major-cases/annual-wage-reviews"),
    "oecd_terms": safe_status("https://www.oecd.org/en/about/terms-conditions.html"),
    "ilostat_terms": safe_status("https://ilostat.ilo.org/about/terms-of-use/"),
    "nova_scotia_csv_export": safe_status("https://data.novascotia.ca/api/views/nwgz-2j48/rows.csv?accessType=DOWNLOAD"),
}
out["terms"] = {
    "dol": termslib.check("t_dol", "https://www.dol.gov/general/aboutdol/copyright", ["Materials created by the federal government are generally part of the public domain and may be used, reproduced and distributed without permission."]),
    "govuk": termslib.check("t_govuk", "https://www.gov.uk/help/terms-conditions", ["Most content on GOV.UK is subject to Crown copyright protection and is published under the Open Government Licence"]),
    "ogl_uk": termslib.check("t_ogl", "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/", ["exploit the Information commercially and non-commercially for example, by combining it with other Information, or by including it in your own product or application"]),
    "ogl_canada": termslib.check("t_oglc", "https://open.canada.ca/en/open-government-licence-canada", ["The Information Provider grants you a worldwide, royalty-free, perpetual, non-exclusive licence to use the Information, including for commercial purposes, subject to the terms below."]),
    "ogl_nova_scotia": termslib.check("t_ogns", "https://novascotia.ca/opendata/licence.asp", ["The Information Provider grants you a worldwide, royalty-free, perpetual, non-exclusive licence to use the Information, including for commercial purposes, subject to the terms below."]),
    "eurostat": termslib.check("t_estat", "https://ec.europa.eu/eurostat/web/main/help/copyright-notice", ["Reuse of statistical data, metadata, publications, and other dissemination tools published on this website for commercial or non-commercial purposes is authorised provided the source is acknowledged."]),
    "oregon": termslib.check("t_or", "https://www.oregon.gov/pages/terms-and-conditions.aspx", ["Most information collected by state government is assumed to be open to the public unless specifically exempted."]),
}

# ================================================================ joins
joins = {}
# J1 GOV.UK vs OECD GBR hourly. OECD reports a calendar-year average: 3 months at the rate from April of Y-1, 9 at April of Y.
j = []
for y in range(2019, 2027):
    if y in headline and (y - 1) in headline and ("GBR", str(y)) in oecd_h:
        calc = round(0.25 * headline[y - 1] + 0.75 * headline[y] + 1e-9, 2)
        j.append({"year": y, "govuk_derived": calc, "oecd": oecd_h[("GBR", str(y))], "match": abs(calc - oecd_h[("GBR", str(y))]) < 0.006})
joins["govuk_vs_oecd_gbr"] = {"rule": "OECD GBR hourly (Y) == round(0.25*NLW(April Y-1)+0.75*NLW(April Y), 2)", "matched": sum(x["match"] for x in j), "total": len(j), "rows": j}

# J2 Eurostat vs ILOSTAT, monthly national currency, same country and year.
ISO3 = {"BE": "BEL", "BG": "BGR", "CZ": "CZE", "DK": "DNK", "DE": "DEU", "EE": "EST", "IE": "IRL", "EL": "GRC", "ES": "ESP", "FR": "FRA", "HR": "HRV", "IT": "ITA", "CY": "CYP", "LV": "LVA", "LT": "LTU", "LU": "LUX", "HU": "HUN", "MT": "MLT", "NL": "NLD", "AT": "AUT", "PL": "POL", "PT": "PRT", "RO": "ROU", "SI": "SVN", "SK": "SVK", "FI": "FIN", "SE": "SWE", "IS": "ISL", "NO": "NOR", "CH": "CHE", "UK": "GBR", "ME": "MNE", "MD": "MDA", "MK": "MKD", "AL": "ALB", "RS": "SRB", "TR": "TUR", "UA": "UKR", "US": "USA"}
ilo_lcu = {}
for r in lcu:
    if r["obs_value"]:
        ilo_lcu.setdefault((r["ref_area"], r["time"]), float(r["obs_value"]))
pairs, m1, m2, either = [], 0, 0, 0
for (g, t), v in sorted(nac.items()):
    if not t.endswith("S1"):
        continue
    y = t[:4]
    k = (ISO3.get(g), y)
    if k not in ilo_lcu:
        continue
    s1, s2, iv = v, nac.get((g, f"{y}-S2")), ilo_lcu[k]
    a = abs(iv - s1) <= max(0.5, 0.0005 * iv)
    b = s2 is not None and abs(iv - s2) <= max(0.5, 0.0005 * iv)
    m1 += a; m2 += b; either += a or b
    pairs.append({"geo": g, "year": y, "eurostat_S1": s1, "eurostat_S2": s2, "ilo": iv, "eq_S1": a, "eq_S2": b})
joins["eurostat_vs_ilostat"] = {
    "rule": "ILO monthly LCU (country ISO3, year Y) equal (|diff| <= max(0.5, 0.05%)) to Eurostat NAC Y-S1 or Y-S2",
    "country_years": len(pairs), "countries": len({p["geo"] for p in pairs}), "eq_S1": m1, "eq_S2": m2, "eq_either": either,
    "year_range": [min(p["year"] for p in pairs), max(p["year"] for p in pairs)] if pairs else None,
    "mismatch_sample": [p for p in pairs if not (p["eq_S1"] or p["eq_S2"])][:8],
    "mismatch_by_geo": Counter(p["geo"] for p in pairs if not (p["eq_S1"] or p["eq_S2"])).most_common(),
    "mismatch_before_2005": sum(1 for p in pairs if not (p["eq_S1"] or p["eq_S2"]) and p["year"] < "2005"),
    "recent_2024_2026": {"total": sum(1 for p in pairs if p["year"] >= "2024"), "eq_either": sum(1 for p in pairs if p["year"] >= "2024" and (p["eq_S1"] or p["eq_S2"]))},
}

# J3 ESDC Nova Scotia rows vs Nova Scotia open data (same effective date and rate, any NS class).
ns_set = {(r["effective_date"][:10], round(float(r["minimum_wage_rate"]), 2)) for r in ns if r.get("minimum_wage_rate")}
ns_dates = {d for d, _ in ns_set}
esdc_ns = [r for r in esdc if r["jurisdiction"] == "Nova Scotia" and r["wage"].strip()]
j3 = [{"date": r["effective_date"], "rate": money(r["wage"]), "date_in_ns": r["effective_date"] in ns_dates,
       "match": (r["effective_date"], round(money(r["wage"]), 2)) in ns_set} for r in esdc_ns]
joins["esdc_vs_nova_scotia"] = {"matched": sum(x["match"] for x in j3), "date_found": sum(x["date_in_ns"] for x in j3), "total": len(j3),
                                "since_2000": {"matched": sum(x["match"] for x in j3 if x["date"] >= "2000"), "total": sum(1 for x in j3 if x["date"] >= "2000")},
                                "unmatched": [x for x in j3 if not x["match"]][:15]}

# J4 DOL history (Oregon year columns) vs Oregon BOLI schedule (standard rate in force at the end of that year).
j4 = []
for y, v in sorted(dol_hist.get("Oregon", {}).items()):
    in_force = [r for r in orow if r["effective"] <= f"{y}-12-31" and r["standard"] is not None]
    if not in_force or y < orow[0]["effective"][:4]:
        continue
    boli = max(in_force, key=lambda r: r["effective"])
    jan = [r for r in orow if r["effective"] <= f"{y}-01-01"]
    jan1 = max(jan, key=lambda r: r["effective"])["standard"] if jan else None
    j4.append({"year": y, "dol": money(v), "boli_standard_in_force_dec31": boli["standard"], "boli_effective": boli["effective"],
               "boli_standard_in_force_jan1": jan1, "match": money(v) == boli["standard"], "match_jan1": money(v) == jan1})
cur = next((r for r in orow if r["effective"] == "2026-07-01"), None)
dol_or = [float(x) for x in re.findall(r"\$(\d+\.\d+)", out["dol_state_page"]["oregon_statement"] or "")]
joins["dol_vs_oregon_boli"] = {
    "history": {"matched": sum(x["match"] for x in j4), "matched_jan1": sum(x["match_jan1"] for x in j4), "total": len(j4), "rows": j4},
    "current_three_regions": {"dol_state_page": dol_or, "boli_2026_07_01": [cur["standard"], cur["portland_metro"], cur["nonurban"]] if cur else None,
                              "matched": sum(1 for v in dol_or if cur and v in (cur["standard"], cur["portland_metro"], cur["nonurban"])), "total": 3},
}

# J5 DOL federal (history year columns) vs OECD USA hourly.
j5 = [{"year": y, "dol": money(v), "oecd": oecd_h.get(("USA", y)), "match": money(v) == oecd_h.get(("USA", y))}
      for y, v in sorted(dol_hist.get("Federal", {}).items()) if ("USA", y) in oecd_h and money(v) is not None and "&" not in v]
joins["dol_federal_vs_oecd_usa"] = {"matched": sum(x["match"] for x in j5), "total": len(j5), "mismatches": [x for x in j5 if not x["match"]]}

# Colorado vs DOL (not an independent check: the Colorado dataset names FRED, which republishes DOL).
coy = {r["observationdate"][:4]: float(r["stateminimumwagerate"]) for r in co}
j6 = [(y, money(v), coy[y]) for y, v in dol_hist.get("Colorado", {}).items() if y in coy and money(v) is not None]
joins["colorado_vs_dol_not_independent"] = {"matched": sum(1 for _, a, b in j6 if a == b), "total": len(j6)}

# J7 OECD monthly (calendar-year average) vs Eurostat NAC, only for country-years with no mid-year change (S1 == S2) and the
# same currency, so the OECD average must equal the single rate in force all year.
oecd_m = {(r["REF_AREA"], r["TIME_PERIOD"]): (float(r["OBS_VALUE"]), r["UNIT_MEASURE"]) for r in oe if r["PAY_PERIOD"] == "M" and r["OBS_VALUE"]}
j7 = []
for (g, t), s1 in sorted(nac.items()):
    if not t.endswith("S1") or (ISO3.get(g), t[:4]) not in oecd_m:
        continue
    s2 = nac.get((g, f"{t[:4]}-S2"))
    ov, cur_ = oecd_m[(ISO3[g], t[:4])]
    if s2 != s1 or cur_ != "EUR" or t[:4] < "2015":
        continue
    j7.append({"geo": g, "year": t[:4], "eurostat": s1, "oecd": ov, "match": abs(ov - s1) <= max(0.5, 0.0005 * s1)})
joins["oecd_vs_eurostat_euro_area"] = {
    "rule": "OECD monthly EUR (Y) equal to Eurostat NAC when Y-S1 == Y-S2 (no mid-year change), 2015 on",
    "matched": sum(x["match"] for x in j7), "total": len(j7), "countries": len({x["geo"] for x in j7}),
    "mismatch_sample": [x for x in j7 if not x["match"]][:8]}

out["joins"] = joins
write(__file__, out)
