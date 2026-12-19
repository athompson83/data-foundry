"""Round 43 (2026-12-19) scout: oil-chemical-spill-incidents.

Measures NOAA IncidentNews (incidents.csv), the US Coast Guard National Response Center yearly workbooks (CY19 to CY26),
the BSEE offshore incident statistics workbook (CY2024), and probes the parked candidates (Texas RRC H-8 loss reports,
Alberta AER FIS release report, Nigeria NOSDRA Oil Spill Monitor, Natural Resources Wales pollution incidents).
Joins: NRC report numbers cited in IncidentNews narratives resolved against NRC SEQNOS (declared); BSEE spill incidents
to NRC reports on OCS area + block within 2 days (candidate). Stdlib only. Narrative snippets for the hand check are
written to $SCOUT_CACHE/spill_pairs.json (not committed), never into the committed output.
Run: cd docs/sources/pipeline/evidence/2026-12-19 && SCOUT_CACHE=... python3 spill_measure.py
"""
import collections, csv, datetime, io, json, os, re, statistics, zipfile
import scoutlib
from scoutlib import get, try_get, write, xlsx_rows
import termslib

out = {"run": "2026-12-19", "dataset": "oil-chemical-spill-incidents"}
CACHE = os.environ.get("SCOUT_CACHE")


def sheet_index(body):
    """{sheet name: worksheet number} using the workbook relationship targets."""
    z = zipfile.ZipFile(io.BytesIO(body))
    wb = z.read("xl/workbook.xml").decode("utf-8")
    rels = z.read("xl/_rels/workbook.xml.rels").decode("utf-8")
    target = {m.group(1): m.group(2) for m in re.finditer(r'<Relationship [^>]*Id="([^"]+)"[^>]*Target="([^"]+)"', rels)}
    target.update({m.group(2): m.group(1) for m in re.finditer(r'<Relationship [^>]*Target="([^"]+)"[^>]*Id="([^"]+)"', rels)})
    res = {}
    for m in re.finditer(r'<sheet [^>]*name="([^"]+)"[^>]*r:id="([^"]+)"', wb):
        t = target.get(m.group(2), "")
        n = re.search(r"sheet(\d+)\.xml", t)
        if n:
            res[m.group(1)] = int(n.group(1))
    return res


def table(body, sheet):
    rows = xlsx_rows(body, sheet)
    h = rows[0]
    return [dict(zip(h, r + [""] * (len(h) - len(r)))) for r in rows[1:]]


def xl_date(v):
    try:
        return datetime.date(1899, 12, 30) + datetime.timedelta(days=int(float(v)))
    except Exception:
        return None


def nrc_date(v):
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", v or "")
    if m:
        return datetime.date(int(m.group(3)), int(m.group(1)), int(m.group(2)))
    return xl_date(v) if v else None


# ---------------- NOAA IncidentNews ----------------
TERMS = {}
TERMS["noaa"] = termslib.check("spill_noaa_raw_index.html", "https://incidentnews.noaa.gov/raw/index",
                               ["The contents are in the public domain; there is no copyright restriction."])
inc = list(csv.DictReader(io.StringIO(get("spill_noaa_incidents.csv", "https://incidentnews.noaa.gov/raw/incidents.csv").decode("utf-8-sig"))))
years = collections.Counter(r["open_date"][:4] for r in inc)
desc = [r["description"] for r in inc]
measures = ["measure_skim", "measure_shore", "measure_bio", "measure_disperse", "measure_burn"]
tags = collections.Counter(t for r in inc for t in r["tags"].split("|") if t)
NRC_CTX = re.compile(r"\bNRC\b[^.]{0,60}?((?:#?\s*\d{6,7}[\s,;and&#]*)+)", re.I)
cites = {}
for r in inc:
    ids = set()
    for m in NRC_CTX.finditer(r["description"]):
        ids.update(re.findall(r"\d{6,7}", m.group(1)))
    if ids:
        cites[r["id"]] = sorted(ids)
cite_years = collections.Counter(next(x for x in inc if x["id"] == k)["open_date"][:4] for k in cites)
out["noaa_incidentnews"] = {
    "rows": len(inc), "distinct_ids": len({r["id"] for r in inc}),
    "open_date_min": min(r["open_date"] for r in inc if r["open_date"]), "open_date_max": max(r["open_date"] for r in inc if r["open_date"]),
    "rows_by_year_2016_2026": {y: years[y] for y in sorted(years) if y >= "2016"},
    "threat": dict(collections.Counter(r["threat"] or "(blank)" for r in inc)),
    "tags_top": tags.most_common(12),
    "with_lat_lon": sum(1 for r in inc if r["lat"] and r["lon"]),
    "with_commodity": sum(1 for r in inc if r["commodity"]),
    "with_max_ptl_release_gallons": sum(1 for r in inc if r["max_ptl_release_gallons"]),
    "with_any_response_measure_true": sum(1 for r in inc if any(r[m] == "1" for m in measures)),
    "response_measure_true": {m: sum(1 for r in inc if r[m] == "1") for m in measures},
    "description_rows": sum(1 for d in desc if d.strip()), "description_chars": sum(len(d) for d in desc),
    "description_median_chars": statistics.median(len(d) for d in desc),
    "description_regex_rows": {
        "volume_gallons_or_barrels": sum(1 for d in desc if re.search(r"\b\d[\d,.]*\s*(gallons?|gal|barrels?|bbls?)\b", d, re.I)),
        "vessel_word": sum(1 for d in desc if re.search(r"\b(vessel|barge|tanker|tug|ship|fishing)\b", d, re.I)),
        "pipeline_word": sum(1 for d in desc if re.search(r"\bpipeline|flowline\b", d, re.I)),
        "platform_or_well": sum(1 for d in desc if re.search(r"\bplatform|wellhead|well\b", d, re.I)),
        "uscg_named": sum(1 for d in desc if re.search(r"Coast Guard|USCG", d)),
        "phone_pattern": sum(1 for d in desc if re.search(r"\(?\b\d{3}\)?[-. ]\d{3}[-. ]\d{4}\b", d)),
    },
    "incidents_citing_nrc_number": len(cites), "nrc_numbers_cited": sum(len(v) for v in cites.values()),
    "incidents_citing_nrc_by_year": dict(sorted(cite_years.items())),
}

# ---------------- NRC yearly workbooks ----------------
TERMS["nrc"] = termslib.check("spill_nrc_home.html", "https://nrc.uscg.mil/",
                              ["The spreadsheets posted to the NRC website contain INITIAL incident data that has not been validated or investigated by a federal/state response agency."])
nrc_years = {}
seq_info = {}  # seqnos -> (year, date, state)
area_index = collections.defaultdict(list)  # (area, block) -> [(date, seqnos)]
cy26 = {}
for yy in ["19", "20", "21", "22", "23", "24", "25", "26"]:
    body, err = try_get(f"spill_nrc_CY{yy}.xlsx", f"https://nrc.uscg.mil/FOIAFiles/CY{yy}.xlsx", timeout=600)
    if body is None:
        nrc_years["CY" + yy] = {"error": err}
        continue
    idx = sheet_index(body)
    calls = table(body, idx["CALLS"])
    commons = table(body, idx["INCIDENT_COMMONS"])
    cdate = {}
    for c in commons:
        cdate[c["SEQNOS"]] = (nrc_date(c["INCIDENT_DATE_TIME"]), c["LOCATION_STATE"])
    for c in calls:
        d, st = cdate.get(c["SEQNOS"], (None, ""))
        seq_info[c["SEQNOS"]] = ("CY" + yy, d or xl_date(c["DATE_TIME_RECEIVED"]), st)
    rec = {"bytes": len(body), "calls_rows": len(calls), "distinct_seqnos": len({c["SEQNOS"] for c in calls}),
           "calltype": dict(collections.Counter(c["CALLTYPE"] for c in calls))}
    dates = [xl_date(c["DATE_TIME_RECEIVED"]) for c in calls]
    dates = [d for d in dates if d]
    rec["received_min"], rec["received_max"] = str(min(dates)), str(max(dates))
    if yy in ("24", "26"):
        incs = table(body, idx["INCIDENTS"])
        for i in incs:
            a = re.sub(r",.*$", "", i.get("LOCATION_AREAID", "")).upper().replace(" AREA", "").strip()
            b = (i.get("LOCATION_BLOCKID") or "").strip().lstrip("0")
            if a and b:
                d = cdate.get(i["SEQNOS"], (None, ""))[0]
                area_index[(a, b)].append((d, i["SEQNOS"]))
        rec["incidents_rows_with_ocs_area_and_block"] = sum(1 for i in incs if i.get("LOCATION_AREAID") and i.get("LOCATION_BLOCKID"))
    if yy == "26":
        mats = table(body, idx["MATERIAL_INVOLVED"])
        details = table(body, idx["INCIDENT_DETAILS"])
        dd = [c["DESCRIPTION_OF_INCIDENT"] for c in commons]
        oil = re.compile(r"OIL|DIESEL|GASOLINE|FUEL|CRUDE|CONDENSATE|HYDRAULIC|LUBE|ASPHALT|KEROSENE|JET", re.I)
        cy26 = {
            "incident_types_top": collections.Counter(c["TYPE_OF_INCIDENT"] for c in commons).most_common(10),
            "incident_cause_top": collections.Counter(c["INCIDENT_CAUSE"] for c in commons).most_common(10),
            "description_rows": sum(1 for d in dd if d.strip()), "description_chars": sum(len(d) for d in dd),
            "description_median_chars": statistics.median(len(d) for d in dd),
            "description_phone_pattern_rows": sum(1 for d in dd if re.search(r"\(?\b\d{3}\)?[-. ]\d{3}[-. ]\d{4}\b", d)),
            "with_lat_deg": sum(1 for c in commons if c["LAT_DEG"]),
            "with_location_state": sum(1 for c in commons if c["LOCATION_STATE"]),
            "material_rows": len(mats), "material_incidents": len({m["SEQNOS"] for m in mats}),
            "material_rows_oil_like_name": sum(1 for m in mats if oil.search(m["NAME_OF_MATERIAL"])),
            "material_rows_reached_water_yes": sum(1 for m in mats if m["IF_REACHED_WATER"] == "YES"),
            "material_rows_amount_gt_0": sum(1 for m in mats if (m["AMOUNT_OF_MATERIAL"] or "0").replace(".", "", 1).isdigit() and float(m["AMOUNT_OF_MATERIAL"]) > 0),
            "material_rows_real_cas": sum(1 for m in mats if m["CAS_NUMBER"] and m["CAS_NUMBER"] != "000000-00-0"),
            "details_with_body_of_water": sum(1 for d in details if d.get("BODY_OF_WATER")),
            "details_with_remedial_action_text": sum(1 for d in details if d.get("DESC_REMEDIAL_ACTION")),
            "details_with_state_agency_report_num": sum(1 for d in details if d.get("STATE_AGENCY_REPORT_NUM")),
            "details_remedial_action_chars": sum(len(d.get("DESC_REMEDIAL_ACTION", "")) for d in details),
        }
    nrc_years["CY" + yy] = rec
out["nrc"] = {"years": nrc_years, "cy26_detail": cy26}

# Declared join: IncidentNews cited NRC numbers -> NRC SEQNOS (CY19..CY26 loaded)
pairs_out = {"declared": [], "candidate": []}
in_window = {k: v for k, v in cites.items() if next(x for x in inc if x["id"] == k)["open_date"] >= "2019-01-01"}
resolved_inc, nums, nums_res, gaps = 0, 0, 0, []
state_match = 0
state_comparable = 0
for k, ids in in_window.items():
    row = next(x for x in inc if x["id"] == k)
    od = datetime.date.fromisoformat(row["open_date"])
    hit = False
    for s in ids:
        nums += 1
        if s in seq_info:
            nums_res += 1
            hit = True
            y, d, st = seq_info[s]
            if d:
                gaps.append(abs((od - d).days))
            loc_state = re.search(r",\s*([A-Z]{2})\b", row["location"])
            if loc_state and st:
                state_comparable += 1
                state_match += loc_state.group(1) == st
            pairs_out["declared"].append({"incidentnews_id": k, "open_date": row["open_date"], "location": row["location"], "nrc": s,
                                          "nrc_year": y, "nrc_incident_date": str(d), "nrc_state": st})
    resolved_inc += hit
out["join_incidentnews_nrc_declared"] = {
    "incidentnews_incidents_2019_on_citing_nrc": len(in_window), "incidents_with_a_resolving_number": resolved_inc,
    "numbers_cited": nums, "numbers_resolving_to_nrc_seqnos": nums_res,
    "date_gap_days_median": statistics.median(gaps) if gaps else None,
    "date_gap_within_3_days": sum(1 for g in gaps if g <= 3), "date_gap_count": len(gaps),
    "resolved_numbers_with_state_in_both": state_comparable, "resolved_numbers_with_same_state": state_match,
}

# ---------------- BSEE offshore incidents ----------------
TERMS["bsee"] = termslib.check("spill_bsee_disclaimer.html", "https://www.bsee.gov/bsee.gov/privacy-disclaimer",
                               ["Information presented on this website is considered public information and may be distributed or copied."])
page = get("spill_bsee_stats.html", "https://www.bsee.gov/stats-facts/offshore-incident-statistics").decode("utf-8", "replace")
xlsx_links = sorted(set(re.findall(r'href="([^"]+\.xlsx)"', page)))
bsee = get("spill_bsee_cy2024.xlsx", "https://www.bsee.gov/sites/bsee.gov/files/2026-04/cy-2024-excel-spreadsheet.xlsx", timeout=600)
brows = xlsx_rows(bsee, 1)
bh = brows[1]
bt = [dict(zip(bh, r + [""] * (len(bh) - len(r)))) for r in brows[2:] if r and r[0]]
summ = [r["Incident Summary"] for r in bt]
SPILL = re.compile(r"\bspill|sheen|\bbbls?\b|barrels?\b|gallons?\b|discharg|released? .{0,30}(oil|fluid|diesel|condensate)", re.I)
spill_rows = [r for r in bt if SPILL.search(r["Incident Summary"]) or r.get("Leak") == "Y" or r.get("Overboard Fluid") == "Y" or r.get("Upset H2O") == "Y"]
bd = [xl_date(r["Date"]) for r in bt]
bd = [d for d in bd if d]
out["bsee_cy2024"] = {
    "xlsx_links_on_stats_page": len(xlsx_links), "rows": len(bt), "distinct_sn_ev_masters": len({r["SN_EV_MASTERS"] for r in bt}),
    "date_min": str(min(bd)), "date_max": str(max(bd)), "columns": len([h for h in bh if h]),
    "has_spill_volume_column": any("Spill Volume" in h for h in bh),
    "summary_chars": sum(len(s) for s in summ), "summary_median_chars": statistics.median(len(s) for s in summ),
    "summary_redacted_name_rows": sum(1 for s in summ if "[REDACTED_NAME]" in s),
    "summary_redacted_internal_id_rows": sum(1 for s in summ if "[REDACTED_INTERNAL_ID]" in s),
    "summary_mentions_nrc": sum(1 for s in summ if re.search(r"\bNRC\b|National Response Center", s)),
    "spill_related_rows": len(spill_rows),
    "flags_Y": {f: sum(1 for r in bt if r.get(f) == "Y") for f in ["Leak", "Overboard Fluid", "Upset H2O", "Pipeline", "Motor Vessel", "Fire", "Explosion"]},
    "with_area_and_block": sum(1 for r in bt if r["Area Name"].strip() and r["Block"].strip()),
    "with_lease": sum(1 for r in bt if r["Lease"].strip()),
    "operators_distinct": len({r["Operator Name"] for r in bt}),
}

# Candidate join: BSEE spill rows -> NRC CY24 (and CY26 index) same OCS area + block, incident date within 2 days
cand, matched = 0, 0
for r in spill_rows:
    a = re.sub(r",.*$", "", r["Area Name"]).upper().replace(" AREA", "").strip()
    b = r["Block"].strip().lstrip("0")
    d = xl_date(r["Date"])
    if not (a and b and d):
        continue
    cand += 1
    hits = [s for (nd, s) in area_index.get((a, b), []) if nd and abs((nd - d).days) <= 2]
    if hits:
        matched += 1
        pairs_out["candidate"].append({"bsee": r["SN_EV_MASTERS"], "date": str(d), "area": a, "block": b, "operator": r["Operator Name"],
                                       "nrc": hits, "bsee_summary": r["Incident Summary"][:400]})
out["join_bsee_nrc_candidate"] = {"bsee_spill_rows_with_area_block_date": cand, "with_nrc_report_same_area_block_within_2_days": matched,
                                  "nrc_cy24_cy26_area_block_keys": len(area_index)}
# NRC narratives for the candidate pairs, kept out of the committed output
nrc_desc = {}
for yy in ["24"]:
    body = get(f"spill_nrc_CY{yy}.xlsx", f"https://nrc.uscg.mil/FOIAFiles/CY{yy}.xlsx")
    want = {s for p in pairs_out["candidate"] for s in p["nrc"]}
    for c in table(body, sheet_index(body)["INCIDENT_COMMONS"]):
        if c["SEQNOS"] in want:
            nrc_desc[c["SEQNOS"]] = c["DESCRIPTION_OF_INCIDENT"][:400]
for p in pairs_out["candidate"]:
    p["nrc_descriptions"] = {s: nrc_desc.get(s, "") for s in p["nrc"]}
if CACHE:  # narratives stay outside the repository
    json.dump(pairs_out, open(os.path.join(CACHE, "spill_pairs.json"), "w"), indent=1)
out["declared_pairs_sample"] = [{k: v for k, v in p.items() if k != "location"} for p in pairs_out["declared"][:40]]
out["candidate_pairs_ids"] = [{"bsee": p["bsee"], "date": p["date"], "area": p["area"], "block": p["block"], "nrc": p["nrc"]} for p in pairs_out["candidate"]]

# ---------------- Parked probes ----------------
TERMS["rrc"] = termslib.check("spill_rrc_site_policies.html", "https://www.rrc.texas.gov/site-policies/",
                              ["RRC grants permission to copy and distribute the information on its website for noncommercial use, as long as the content remains unaltered and is not presented in a misleading way."])
h8 = get("spill_rrc_h8_2026.xlsx", "https://www.rrc.texas.gov/media/tuxfgic4/h8s_2026.xlsx")
h8t = table(h8, 1)
h8page = get("spill_rrc_h8.html", "https://www.rrc.texas.gov/oil-and-gas/compliance-enforcement/h-8/").decode("utf-8", "replace")
out["rrc_h8"] = {"yearly_xlsx_links": len(set(re.findall(r'href="(/media/[^"]+h8s[^"]+\.xlsx)"', h8page))), "rows_2026": len(h8t),
                 "date_max_2026": max((r["DateofLoss"][6:10] + r["DateofLoss"][:2] + r["DateofLoss"][3:5]) for r in h8t if r["DateofLoss"]),
                 "type_liquid": dict(collections.Counter(r["TypeLiquid"] for r in h8t)),
                 "water_yes": sum(1 for r in h8t if r["Water"] == "Yes"), "remarks_chars": sum(len(r["Remarks"]) for r in h8t)}
TERMS["aer"] = termslib.check("spill_aer_copyright.html", "https://www.aer.ca/copyright-and-disclaimer",
                              ["Reproduction of multiple copies of materials on this site, in whole or in part, for the purposes of commercial redistribution is prohibited except with prior written permission of the AER"])
aer = get("spill_aer_fis.csv", "https://static.aer.ca/prd/documents/data/FIS_EDD_Release_Report.csv", timeout=600).decode("utf-8", "replace")
ar = list(csv.reader(io.StringIO(aer)))
out["aer_fis"] = {"rows": len(ar) - 1, "columns": len(ar[0]),
                  "incident_type": dict(collections.Counter(r[1] for r in ar[1:] if len(r) > 1).most_common(6)),
                  "years_min_max": [min(r[10][-4:] for r in ar[1:] if len(r) > 10 and r[10]), max(r[10][-4:] for r in ar[1:] if len(r) > 10 and r[10])]}
b, e = try_get("spill_nosdra_home.html", "https://oilspillmonitor.ng/")
out["nosdra"] = {"http": e or 200, "bytes": len(b or b""), "verification_page": bool(b and b"Please wait while your request is being verified" in b)}
b, e = try_get("spill_nrw_sharefile.html", "https://naturalresourceswales.sharefile.eu/public/share/web-sf6ca79a442924e38bf08d8149b48c200")
out["nrw_pollution_incidents"] = {"http": e or 200, "aws_waf_challenge_script": bool(b and b"awswaf.com" in b)}
out["terms"] = TERMS
write(__file__, out)
