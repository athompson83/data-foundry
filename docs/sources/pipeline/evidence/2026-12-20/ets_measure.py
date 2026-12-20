"""Round 44 (2026-12-20) scout: emissions-trading-installations (installations and aircraft operators covered by a
greenhouse-gas emissions trading or reporting scheme, with annual verified emissions, free allocation, surrenders and
compliance status). Stdlib only.

Run from this directory: SCOUT_CACHE=<dir> python3 ets_measure.py  -> ets_measure.json

Members measured live:
  1. EU Union Registry public data (DG CLIMA): the data-download index, the daily operators and operators-yearly-activity
     CSV extracts (Azure blob), and the 2025 compliance workbook.
  2. UK ETS Registry public reports: the 2021-2026 compliance report (emissions and surrenders) and the 2025 OHA
     allocation report.
  3. Environment Agency climate change civil penalties (data.gov.uk package, quarterly xlsx in zips): free-text
     non-compliance descriptions.
  4. US EPA GHGRP via Envirofacts (data.epa.gov/efservice): facility counts by year, California facilities with
     sector/gas emissions for 2023.
  5. CARB Mandatory Reporting Regulation (MRR) annual summary workbook for 2023 and 2024.
  6. Australian Clean Energy Regulator Safeguard Mechanism 2024-25 baselines and emissions table (CSV) and the
     section 72C (more than 30% ACCU surrender) explanation letters (PDF prose).
  7. Environment and Climate Change Canada GHGRP facility workbook 2004-present.
Status checks: RGGI COATS, Swiss emissions registry.
Joins: UK ETS permit ID = EU Union Registry permit identifier (GB/XI registries, pre-2021 EU ETS);
EA civil penalty participant = UK ETS account holder (candidate, by name); EPA GHGRP California facility = CARB MRR
facility (candidate, by ZIP and name tokens); CER explanation letter = CER table facility (candidate, by name).
No personal names, e-mails or phone numbers are copied out: they are counted only.
"""
import csv, datetime, gzip, html, io, json, random, re, statistics, zipfile, zlib
from collections import Counter

import scoutlib
from scoutlib import get, try_get, write, xlsx_rows
import termslib

out = {"round": "2026-12-20", "dataset": "emissions-trading-installations"}
rng = random.Random(20261220)


def num(s):
    try:
        return float(str(s).replace(",", ""))
    except ValueError:
        return None


def med(xs):
    return statistics.median(xs) if xs else None


def text(markup):
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", markup, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()


STOP = {"the", "of", "and", "inc", "llc", "lp", "co", "company", "corp", "corporation", "ltd", "limited", "plc", "llp",
        "facility", "plant", "station", "uk", "group", "holdings", "in", "liquidation", "formerly", "formally", "t", "a", "s"}


def tokens(s):
    return {w for w in re.findall(r"[a-z0-9]+", (s or "").lower()) if w not in STOP and len(w) > 1}


def norm_company(s):
    s = re.sub(r"\(.*?\)", " ", (s or "").lower())
    return " ".join(w for w in re.findall(r"[a-z0-9]+", s) if w not in STOP)


def excel_date(v):
    n = num(v)
    return (datetime.date(1899, 12, 30) + datetime.timedelta(days=int(n))).isoformat() if n and n > 20000 else None


# ---------------------------------------------------------------- 1. EU Union Registry (EUTL)
idx = json.loads(get("eutl_index", "https://union-registry-data.ec.europa.eu/api/data-download"))
links = {x["name"]: x["url"] for x in idx}
out["eutl_index"] = {"entries": len(idx), "names": sorted(links)}
ops = list(csv.DictReader(io.StringIO(gzip.decompress(get("eutl_operators", links["Operators Daily"])).decode("utf-8"))))
act = Counter(r["ACTIVITY_TYPE_CODE"] for r in ops)
out["eutl_operators"] = {
    "rows": len(ops),
    "snapshot_dates": sorted({r["SNAPSHOT_DATE"] for r in ops}),
    "distinct_installation_keys": len({(r["REGISTRY_CODE"], r["INSTALLATION_IDENTIFIER"]) for r in ops}),
    "registries": len({r["REGISTRY_CODE"] for r in ops}),
    "by_registry_top": Counter(r["REGISTRY_CODE"] for r in ops).most_common(8),
    "aircraft_operators_activity_10": act.get("10", 0),
    "activity_codes": len(act),
    "with_permit_identifier": sum(1 for r in ops if r["PERMIT_IDENTIFIER"].strip()),
    "with_eprtr_identifier": sum(1 for r in ops if r["EPER_IDENTIFICATION"].strip()),
    "with_account_holder_lei": sum(1 for r in ops if r["ACCOUNT_HOLDER_LEI"].strip()),
    "with_company_registration_number": sum(1 for r in ops if r["ACCOUNT_HOLDER_COMPANY_REGISTRATION_NUMBER"].strip()),
    "with_permit_revocation_date": sum(1 for r in ops if r["PERMIT_REVOCATION_DATE"].strip()),
    "still_emitting_last_year_2025_or_later": sum(1 for r in ops if (num(r["YEAR_OF_LAST_EMISSIONS"]) or 0) >= 2025),
}
yac = list(csv.DictReader(io.StringIO(gzip.decompress(get("eutl_yearly", links["Operators Yearly Activity Daily"])).decode("utf-8"))))
years = Counter(r["PERIOD_YEAR"] for r in yac)
y25 = [r for r in yac if r["PERIOD_YEAR"] == "2025"]
ve25 = [num(r["VERIFIED_EMISSIONS"]) for r in y25 if num(r["VERIFIED_EMISSIONS"]) is not None]
out["eutl_yearly_activity"] = {
    "rows": len(yac),
    "years": [min(years), max(years)],
    "rows_by_year_sample": {y: years[y] for y in ("2005", "2013", "2021", "2024", "2025", "2026", "2030") if y in years},
    "y2025_rows": len(y25),
    "y2025_with_verified_emissions": len(ve25),
    "y2025_verified_emissions_total_t": round(sum(ve25)),
    "y2025_with_free_allocation_gt0": sum(1 for r in y25 if (num(r["ALLOCATION"]) or 0) > 0),
    "y2025_with_surrendered_gt0": sum(1 for r in y25 if (num(r["SURR_ALL"]) or 0) > 0),
    "y2025_surrendered_lt_verified": sum(1 for r in y25 if num(r["VERIFIED_EMISSIONS"]) is not None and num(r["SURR_ALL"]) is not None and num(r["SURR_ALL"]) < num(r["VERIFIED_EMISSIONS"])),
    "y2025_excluded_yes": sum(1 for r in y25 if r["EXCLUDED"] == "YES"),
}
# climate.ec.europa.eu (CloudFront) answered HTTP 429 to the script on 2026-12-20 after one earlier probe fetch of
# this workbook had succeeded the same day; that same-day body is reused from SCOUT_CACHE when present.
cbody, cerr = try_get("eutl_compliance_2025", links["Compliance 2025"])
comp = xlsx_rows(cbody, 1) if cbody else [[], []]
hdr = comp[1]
crow = [dict(zip(hdr, r)) for r in comp[2:] if len(r) > 3 and r[2]]
out["eutl_compliance_2025"] = {
    "error": cerr,
    "rows": len(crow),
    "columns": hdr,
    "compliance_code": Counter(r.get("COMPLIANCE_CODE", "") for r in crow).most_common(12),
    "latest_year_2025": sum(1 for r in crow if r.get("COMPLIANCE_STATUS_LATEST_YEAR") == "2025"),
}
eu_by_permit = {}
for r in ops:
    if r["REGISTRY_CODE"] in ("GB", "XI") and r["PERMIT_IDENTIFIER"].strip():
        eu_by_permit.setdefault(r["PERMIT_IDENTIFIER"].strip().upper(), []).append(r)

# ---------------------------------------------------------------- 2. UK ETS Registry public reports
UKR = "https://reports.view-emissions-trading-registry.service.gov.uk/ets-reports"
s5 = get("uk_section5", f"{UKR}/section5/section5.html").decode("utf-8", "replace")
comp_href = re.search(r'href="([^"]+\.xlsx)"', s5).group(1)
ukc_book = get("uk_compliance", "https://reports.view-emissions-trading-registry.service.gov.uk" + comp_href)
ukc = xlsx_rows(ukc_book, 3)
uh = ukc[0]
uk = [dict(zip(uh, r)) for r in ukc[1:] if len(r) > 5 and r[4]]
oha = [r for r in uk if r["Account type"] == "OPERATOR_HOLDING_ACCOUNT"]
aoha = [r for r in uk if r["Account type"] != "OPERATOR_HOLDING_ACCOUNT"]
out["uk_compliance_report"] = {
    "file": comp_href,
    "rows": len(uk),
    "installations_oha": len(oha),
    "aircraft_operators_aoha": len(aoha),
    "by_regulator": Counter(r["Regulator"] for r in uk).most_common(),
    "with_recorded_emissions_2025": sum(1 for r in uk if num(r.get("Recorded emissions 2025")) is not None),
    "recorded_emissions_2025_total_t": round(sum(num(r.get("Recorded emissions 2025")) or 0 for r in uk)),
    "surrender_status_2025": Counter(r.get("Static surrender status 2025", "") for r in uk).most_common(),
    "permit_pattern_UK_x_IN": sum(1 for r in oha if re.fullmatch(r"UK-[EWSN]-IN-\d+", r["Permit ID or Monitoring plan ID"].strip())),
    "columns": uh,
}
s1 = get("uk_section1", f"{UKR}/section1/section1.html").decode("utf-8", "replace")
a25 = [h for h in re.findall(r'href="([^"]+\.xlsx)"', s1) if "_2025_" in h][0]
alloc = xlsx_rows(get("uk_oha_alloc_2025", "https://reports.view-emissions-trading-registry.service.gov.uk" + a25), 1)
ah = alloc[0]
al = [dict(zip(ah, r)) for r in alloc[1:] if len(r) > 3 and r[1]]
out["uk_oha_allocations_2025"] = {
    "file": a25, "rows": len(al), "columns": [c for c in ah if "Contact" not in c] + ["(sales contact e-mail and phone columns: counted only)"],
    "allocation_entitlement_2025_total": round(sum(num(r.get("Allocation Entitlement_2025")) or 0 for r in al)),
    "with_allocation_gt0": sum(1 for r in al if (num(r.get("Allocation Entitlement_2025")) or 0) > 0),
    "with_sales_contact_email": sum(1 for r in al if (r.get("UKA Sales Contact Email") or "").strip()),
    "installation_ids_in_compliance_report": len({r["Installation ID"] for r in al} & {r["Operator ID"] for r in oha}),
}

# Join 1: UK ETS permit ID = EU Union Registry permit identifier (GB / XI)
uk_permits = {}
for r in oha:
    p = r["Permit ID or Monitoring plan ID"].strip().upper()
    if p:
        uk_permits.setdefault(p, r)
matched = sorted(p for p in uk_permits if p in eu_by_permit)
inst_id_overlap = len({r["Operator ID"] for r in oha} & {r["INSTALLATION_IDENTIFIER"] for r in ops if r["REGISTRY_CODE"] in ("GB", "XI")})
name_agree = sum(1 for p in matched if tokens(uk_permits[p]["Installation name"]) & tokens(eu_by_permit[p][0]["INSTALLATION_NAME"]))
sample = rng.sample(matched, min(20, len(matched)))
out["join_uk_permit_to_eutl"] = {
    "uk_installation_permits": len(uk_permits),
    "eutl_gb_xi_permits": len(eu_by_permit),
    "matched": len(matched),
    "matched_with_one_eutl_row": sum(1 for p in matched if len(eu_by_permit[p]) == 1),
    "matched_names_share_a_token": name_agree,
    "uk_installation_id_equal_to_eutl_gb_installation_identifier": inst_id_overlap,
    "uk_with_eutl_2020_verified_emissions": None,  # filled below
    "sample": [{"permit": p, "uk_installation": uk_permits[p]["Installation name"], "eutl_installation": eu_by_permit[p][0]["INSTALLATION_NAME"],
                "eutl_registry": eu_by_permit[p][0]["REGISTRY_CODE"], "eutl_installation_identifier": eu_by_permit[p][0]["INSTALLATION_IDENTIFIER"],
                "eutl_last_emissions_year": eu_by_permit[p][0]["YEAR_OF_LAST_EMISSIONS"], "uk_first_year": uk_permits[p]["First Year of Operation"],
                "uk_2021": uk_permits[p].get("Recorded emissions 2021")} for p in sample],
}
ve2020 = {(r["REGISTRY_CODE"], r["INSTALLATION_IDENTIFIER"]): num(r["VERIFIED_EMISSIONS"]) for r in yac if r["PERIOD_YEAR"] == "2020" and r["REGISTRY_CODE"] in ("GB", "XI")}
out["join_uk_permit_to_eutl"]["uk_with_eutl_2020_verified_emissions"] = sum(
    1 for p in matched if any(ve2020.get((e["REGISTRY_CODE"], e["INSTALLATION_IDENTIFIER"])) is not None for e in eu_by_permit[p]))
for s in out["join_uk_permit_to_eutl"]["sample"]:
    s["eutl_2020"] = ve2020.get((s["eutl_registry"], s["eutl_installation_identifier"]))

# ---------------------------------------------------------------- 3. Environment Agency civil penalties (free text)
pkg = json.loads(get("ea_pkg", "https://ckan.publishing.service.gov.uk/api/action/package_show?id=climate-change-civil-penalties"))["result"]
extras = {e["key"]: e["value"] for e in pkg.get("extras", [])}
pen = []
files = []
for res in pkg["resources"]:
    z = zipfile.ZipFile(io.BytesIO(get("ea_" + re.sub(r"\W+", "_", res["name"]), res["url"].replace(" ", "%20"))))
    for n in z.namelist():
        b = z.read(n)
        wb = zipfile.ZipFile(io.BytesIO(b)).read("xl/workbook.xml").decode()
        sheets = re.findall(r'<sheet name="([^"]+)" sheetId="\d+" r:id="rId(\d+)"', wb)
        files.append({"resource": res["name"], "file": n, "sheets": [s for s, _ in sheets]})
        for name, rid in sheets:
            try:
                rows = xlsx_rows(b, int(rid))
            except KeyError:
                continue
            if not rows or not rows[0] or rows[0][0] != "Participant":
                continue
            for r in rows[1:]:
                if len(r) >= 2 and r[0].strip() and r[1].strip():
                    pen.append({"resource": res["name"], "sheet": name, "participant": r[0].strip(), "text": r[1].strip(),
                                "value": num(r[2]) if len(r) > 2 else None, "published": excel_date(r[3]) if len(r) > 3 else None})
uniq = {}
for p in pen:
    uniq.setdefault((p["sheet"], p["participant"], p["text"], p["value"]), p)
pen_u = list(uniq.values())
out["ea_civil_penalties"] = {
    "licence_extra": extras.get("licence"), "frequency": extras.get("frequency-of-update"), "metadata_modified": pkg.get("metadata_modified"),
    "files": files,
    "rows_all_files": len(pen), "distinct_penalties": len(pen_u),
    "by_sheet": Counter(p["sheet"] for p in pen_u).most_common(),
    "published_dates": [min(p["published"] for p in pen_u if p["published"]), max(p["published"] for p in pen_u if p["published"])],
    "text_chars_total": sum(len(p["text"]) for p in pen_u),
    "text_chars_median": med([len(p["text"]) for p in pen_u]),
    "penalty_value_total_gbp": round(sum(p["value"] or 0 for p in pen_u), 2),
    "mentions_surrender": sum(1 for p in pen_u if "surrender" in p["text"].lower()),
    "mentions_scheme_year": sum(1 for p in pen_u if re.search(r"\b20\d\d\b", p["text"])),
    "mentions_permit_or_installation_id": sum(1 for p in pen_u if re.search(r"UK-[EWSN]-(IN|AV)-\d+|\b10\d{5}\b", p["text"])),
}
# Join 3 (candidate): EA participant name = UK ETS account holder name
uk_holders = {}
for r in uk:
    uk_holders.setdefault(norm_company(r["Account Holder Name"]), []).append(r)
ukpen = [p for p in pen_u if p["sheet"].startswith("UK ETS")]
hits = [p for p in ukpen if norm_company(p["participant"]) in uk_holders]
hc = []
for p in hits:
    yr = re.search(r"(20\d\d) (?:reportable emissions|Scheme Year)", p["text"])
    accts = uk_holders[norm_company(p["participant"])]
    st = sorted({a.get(f"Static surrender status {int(yr.group(1)) + 1}", "") for a in accts}) if yr and int(yr.group(1)) < 2025 else []
    st_y = sorted({a.get(f"Static surrender status {yr.group(1)}", "") for a in accts}) if yr else []
    hc.append({"participant": p["participant"], "sheet": p["sheet"], "scheme_year": yr.group(1) if yr else None,
               "text": p["text"][:160], "uk_accounts": len(accts), "uk_account_types": sorted({a["Account type"] for a in accts}),
               "uk_status_that_year": st_y, "uk_status_next_year": st})
out["join_ea_penalty_to_uk_registry"] = {
    "uk_ets_penalties": len(ukpen), "matched_by_normalised_name": len(hits),
    "matched_one_uk_account": sum(1 for x in hc if x["uk_accounts"] == 1),
    "surrender_failures_with_scheme_year": sum(1 for x in hc if x["scheme_year"] and "surrender" in x["text"].lower()),
    "surrender_failures_with_registry_status_B_or_C_that_year": sum(1 for x in hc if x["scheme_year"] and "surrender" in x["text"].lower() and set(x["uk_status_that_year"]) & {"B", "C"}),
    "matches": hc}

# ---------------------------------------------------------------- 4. EPA GHGRP (Envirofacts)
EF = "https://data.epa.gov/efservice"
counts = {}
for y in (2010, 2022, 2023, 2024):
    counts[y] = json.loads(get(f"ghgrp_count_{y}", f"{EF}/pub_dim_facility/year/=/{y}/COUNT/JSON"))[0]["TOTALQUERYRESULTS"]
ca = json.loads(get("ghgrp_ca_2023", f"{EF}/pub_dim_facility/year/=/2023/state/=/CA/pub_facts_sector_ghg_emission/JSON"))
ca_fac = {}
for r in ca:
    f = ca_fac.setdefault(r["facility_id"], {"name": r["facility_name"], "zip": (r["zip"] or "")[:5], "city": r["city"], "frs_id": r["frs_id"],
                                              "subparts": r["reported_subparts"], "co2e": 0.0, "comments": r.get("comments")})
    f["co2e"] += r["co2e_emission"] or 0
ca_all = json.loads(get("ghgrp_ca_2023_dim", f"{EF}/pub_dim_facility/year/=/2023/state/=/CA/JSON"))
out["ghgrp"] = {
    "facilities_by_year": counts,
    "latest_year_with_rows": max(y for y, c in counts.items() if c),
    "ca_2023_facilities": len(ca_all),
    "ca_2023_facilities_with_sector_emissions": len(ca_fac),
    "ca_2023_with_frs_id": sum(1 for r in ca_all if r.get("frs_id")),
    "ca_2023_with_comments": sum(1 for r in ca_all if r.get("comments")),
    "ca_2023_co2e_total_t": round(sum(f["co2e"] for f in ca_fac.values())),
    "fields": sorted(ca_all[0].keys()) if ca_all else [],
}

# ---------------------------------------------------------------- 5. CARB MRR
page = get("carb_mrr_page", "https://ww2.arb.ca.gov/mrr-data").decode("utf-8", "replace")
xl = {}
for h in re.findall(r'href="(//ww2\.arb\.ca\.gov/sites/default/files/classic/cc/reporting/ghg-rep/reported-data/[^"]+\.xlsx)"', page):
    m = re.search(r"/(\d{4})-ghg", h)
    if m and "entity" not in h:
        xl.setdefault(m.group(1), "https:" + h)
out["carb_mrr_page"] = {"workbooks": len(xl), "years": [min(xl), max(xl)]}
carb = {}
for y in ("2023", "2024"):
    rows = xlsx_rows(get(f"carb_mrr_{y}", xl[y]), 3)
    hi = next(i for i, r in enumerate(rows) if len(r) > 2 and r[1] == "ARB ID")
    h = [re.sub(r"\s+", " ", c).strip() for c in rows[hi]]
    data = [dict(zip(h, r)) for r in rows[hi + 1:] if len(r) > 2 and re.fullmatch(r"\d+", r[1] or "")]
    carb[y] = data
    out[f"carb_mrr_{y}"] = {
        "released_note": rows[0][1][:120] if rows and len(rows[0]) > 1 else None,
        "rows": len(data), "distinct_arb_id": len({r["ARB ID"] for r in data}),
        "verification": Counter(r.get("Emissions Data", "") for r in data).most_common(8),
        "ael_yes": sum(1 for r in data if (r.get("AEL") or "").strip() == "Yes"),
        "total_covered_emissions_t": round(sum(num(r.get("Total Covered Emissions")) or 0 for r in data)),
        "with_covered_emissions_gt0": sum(1 for r in data if (num(r.get("Total Covered Emissions")) or 0) > 0),
        "sector_top": Counter(r.get("Industry Sector", "") for r in data).most_common(8),
        "with_zip": sum(1 for r in data if re.match(r"\d{5}", r.get("Zip Code", "") or "")),
    }
# Join 4 (candidate): GHGRP CA 2023 facility = CARB MRR 2023 facility, same ZIP and >= half the name tokens shared
by_zip = {}
for r in carb["2023"]:
    by_zip.setdefault((r.get("Zip Code") or "")[:5], []).append(r)
jm = []
for fid, f in sorted(ca_fac.items()):
    best = None
    for r in by_zip.get(f["zip"], []):
        a, b = tokens(f["name"]), tokens(r["Facility Name"])
        j = len(a & b) / len(a | b) if a | b else 0
        if j >= 0.5 and (best is None or j > best[0]):
            best = (j, r)
    if best:
        tot = num(best[1].get("Total CO2e (combustion, process, vented, and supplier)"))
        jm.append({"ghgrp_facility_id": fid, "ghgrp_name": f["name"], "zip": f["zip"], "arb_id": best[1]["ARB ID"],
                   "carb_name": best[1]["Facility Name"], "jaccard": round(best[0], 2), "ghgrp_co2e": round(f["co2e"]),
                   "carb_total_co2e": round(tot) if tot is not None else None,
                   "ratio": round(f["co2e"] / tot, 3) if tot else None})
same_zip = sum(1 for f in ca_fac.values() if f["zip"] in by_zip)
within10 = [m for m in jm if m["ratio"] and 0.9 <= m["ratio"] <= 1.1]
out["join_ghgrp_to_carb"] = {
    "ghgrp_ca_2023_facilities": len(ca_fac), "with_a_carb_row_in_same_zip": same_zip, "matched": len(jm),
    "matched_emissions_within_10pct": len(within10),
    "matched_ghgrp_sector_co2e_zero": sum(1 for m in jm if not m["ghgrp_co2e"]),
    "distinct_arb_ids_matched": len({m["arb_id"] for m in jm}),
    "sample": rng.sample(jm, min(20, len(jm))),
}

# ---------------------------------------------------------------- 6. Australian Safeguard Mechanism (CER)
CER = "https://cer.gov.au"
sg = get("cer_safeguard_data", f"{CER}/markets/reports-and-data/safeguard-data").decode("utf-8", "replace")
out["cer_safeguard_pages"] = {"year_pages": sorted(set(re.findall(r"(20\d\d-\d\d)-baselines-and-emissions-data|reported-emissions-(20\d\d-\d\d)", sg)))}
p25 = get("cer_2024_25_page", f"{CER}/markets/reports-and-data/safeguard-data/2024-25-baselines-and-emissions-data").decode("utf-8", "replace")
tab = list(csv.DictReader(io.StringIO(get("cer_table_2024_25", f"{CER}/document/baselines-and-emissions-table-2024-25").decode("utf-8-sig"))))
notes = [r["Notes"] for r in tab if r["Notes"].strip() not in ("", "-")]
out["cer_table_2024_25"] = {
    "rows": len(tab), "columns": list(tab[0].keys()) if tab else [],
    "covered_emissions_total_t": round(sum(num(r["Covered emissions"]) or 0 for r in tab)),
    "baseline_total_t": round(sum(num(r["Baseline emissions number"]) or 0 for r in tab)),
    "with_smcs_issued_gt0": sum(1 for r in tab if (num(r["SMCs issued"]) or 0) > 0),
    "with_accus_surrendered_gt0": sum(1 for r in tab if (num(r["ACCUs surrendered"]) or 0) > 0),
    "covered_above_baseline": sum(1 for r in tab if (num(r["Covered emissions"]) or 0) > (num(r["Baseline emissions number"]) or 0)),
    "net_position_gt0": sum(1 for r in tab if (num(r["Net position number"]) or 0) > 0),
    "by_state": Counter(r["State/Territory of operation"] for r in tab).most_common(),
    "with_notes_text": len(notes), "notes_chars_median": med([len(n) for n in notes]),
    "distinct_responsible_emitters": len({r["Responsible emitter"] for r in tab}),
}
letters = sorted(set(re.findall(r'href="(/document/2024-25-30-explanation-letter-[a-z0-9-]+)"', p25)))
lt = []


def pdf_text_chars(b):
    """Crude stdlib measure: decompress Flate streams and count characters inside Tj/TJ string operands."""
    n, fonts = 0, b.count(b"/Font")
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", b, flags=re.S):
        try:
            d = zlib.decompress(m.group(1))
        except Exception:
            continue
        for s in re.findall(rb"\((.*?)(?<!\\)\)\s*Tj|\[(.*?)\]\s*TJ", d, flags=re.S):
            n += sum(len(x) for x in re.findall(rb"\((.*?)(?<!\\)\)", s[1])) if s[1] else len(s[0])
            n += sum(len(x) // 2 for x in re.findall(rb"<([0-9A-Fa-f]+)>", s[1] or b""))
    return n, fonts


slug_names = {re.sub(r"[^a-z0-9]+", "-", r["Facility name"].lower()).strip("-"): r["Facility name"] for r in tab}
for path in letters:
    body, err = try_get("cer_" + path.rsplit("/", 1)[1], CER + path)
    if err:
        lt.append({"path": path, "error": err})
        continue
    chars, fonts = pdf_text_chars(body)
    slug = path.split("explanation-letter-", 1)[1]
    hit = slug_names.get(slug) or next((v for k, v in slug_names.items() if k.startswith(slug) or slug.startswith(k)), None)
    lt.append({"path": path, "bytes": len(body), "is_pdf": body[:4] == b"%PDF", "font_refs": fonts, "text_operand_chars": chars,
               "facility_in_table": hit})
ok = [x for x in lt if "error" not in x]
out["cer_section72c_letters_2024_25"] = {
    "linked": len(letters), "fetched": len(ok),
    "with_text_operands": sum(1 for x in ok if x["text_operand_chars"] > 0),
    "no_text_operands_image_only": sum(1 for x in ok if x["text_operand_chars"] == 0),
    "text_operand_chars_median": med([x["text_operand_chars"] for x in ok if x["text_operand_chars"] > 0]),
    "unmatched": [x["path"] for x in ok if not x["facility_in_table"]],
    "matched_to_table_facility_by_name": sum(1 for x in ok if x["facility_in_table"]),
    "records": lt,
}

# ---------------------------------------------------------------- 7. Canada GHGRP (ECCC)
cab = get("ca_ghgrp_xlsx", "https://data-donnees.az.ec.gc.ca/api/file?path=%2Fsubstances%2Fmonitor%2Fgreenhouse-gas-reporting-program-ghgrp-facility-greenhouse-gas-ghg-data%2FPDGES-GHGRP-GHGEmissionsGES-2004-Present.xlsx")
car = xlsx_rows(cab, 3)
ch = [c.split(" / ")[0] for c in car[0]]
cad = [dict(zip(ch, r)) for r in car[1:] if r and r[0]]
yrs = Counter(r["Reference Year"] for r in cad)
out["canada_ghgrp"] = {
    "rows": len(cad), "years": [min(yrs), max(yrs)], "rows_latest_year": yrs[max(yrs)],
    "distinct_ghgrp_id": len({r["GHGRP ID No."] for r in cad}),
    "latest_with_npri_id": sum(1 for r in cad if r["Reference Year"] == max(yrs) and r.get("Facility NPRI ID") not in ("", "0", None)),
    "latest_with_business_number": sum(1 for r in cad if r["Reference Year"] == max(yrs) and (r.get("Reporting Company Business Number") or "0") != "0"),
    "personal_contact_columns": [c for c in ch if c.startswith("Public Contact")],
    "latest_with_contact_email": sum(1 for r in cad if r["Reference Year"] == max(yrs) and (r.get("Public Contact Email") or "").strip()),
    "columns": len(ch),
}

# ---------------------------------------------------------------- status checks
out["status"] = {
    "rggi_coats_index": scoutlib.status("https://rggi-coats.org/eats/rggi/index.cfm"),
}
chp = get("ch_registry_welcome", "https://www.emissionsregistry.admin.ch/").decode("utf-8", "replace")
out["status"]["swiss_registry_public_links"] = sorted(set(h for h in re.findall(r'href="(/crweb/public/[^"?]+)', chp)))

# ---------------------------------------------------------------- terms
out["terms"] = {
    "ec_legal_notice": termslib.check("t_ec", "https://commission.europa.eu/legal-notice_en", [
        "content owned by the EU on this website is licensed under the Creative Commons Attribution 4.0 International (CC BY 4.0) licence . This means that reuse is allowed, provided appropriate credit is given and changes are indicated."]),
    "uk_registry": termslib.check("t_ukreg", "https://view-emissions-trading-registry.service.gov.uk/", [
        "All content is available under the Open Government Licence v3.0 , except where otherwise stated"]),
    "ea_package_notes": {"url": "https://ckan.publishing.service.gov.uk/api/action/package_show?id=climate-change-civil-penalties",
                         "attribution_in_notes": re.search(r"Attribution statement:[^\n]*", pkg.get("notes", "")).group(0) if "Attribution statement" in pkg.get("notes", "") else None,
                         "licence": extras.get("licence"), "access_constraints": extras.get("access_constraints")},
    "usa_gov": termslib.check("t_usa", "https://www.usa.gov/government-copyright", [
        "Government work is something created by a U.S. government officer or employee as part of their official duties."]),
    "carb": termslib.check("t_carb", "https://ww2.arb.ca.gov/privacy-conditions-use", [
        "In order to use any information on this website not owned or created by the CARB, you must seek permission directly from the owning (or holding) sources."]),
    "cer": termslib.check("t_cer", "https://cer.gov.au/about-us/our-policies/copyright", [
        "You can use most of the content on our website under the Creative Commons Attribution 4.0 international license unless it's marked otherwise."]),
    "ogl_canada": termslib.check("t_oglc", "https://open.canada.ca/en/open-government-licence-canada", [
        "The Information Provider grants you a worldwide, royalty-free, perpetual, non-exclusive licence to use the Information, including for commercial purposes"]),
}

write(__file__, out)
