#!/usr/bin/env python3
"""Round 38 (2026-12-03): aircraft-wildlife strikes.

Members: the FAA National Wildlife Strike Database (the public MS Access download from wildlife.faa.gov: coded fields,
and the free-text REMARKS and COMMENTS of each report) and Transport Canada's CADORS open data (occurrences, aircraft
and event names; the wildlife-strike events). Measures the declared join between them: the aircraft registration and
the occurrence date of a strike that both publishers recorded.

Writes strike_measure.json. Stdlib only, except that the Access file is read with mdbtools' `mdb-export`
(apt package mdbtools), which must be on PATH.

No personal data is written: the FAA REPORTED_NAME / REPORTED_TITLE fields are only counted (redacted or not), the
CADORS `owner` column is not read, and registrations appear only in the hand-check file of aircraft registration marks.
"""
import collections, csv, io, json, os, random, re, subprocess, sys, tempfile, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as s
from termslib import check

csv.field_size_limit(1 << 30)
out = {"run_date": "2026-12-03"}

# 1. FAA National Wildlife Strike Database
app = json.loads(s.get("faa_wildlife_appData.json", "https://wildlife.faa.gov/assets/appData.json"))
zbody = s.get("faa_wildlife_database.zip", "https://wildlife.faa.gov/assets/database.zip")
tmp = tempfile.mkdtemp(prefix="faa_wl_")
with zipfile.ZipFile(io.BytesIO(zbody)) as z:
    members = [{"name": i.filename, "bytes": i.file_size, "date": "%04d-%02d-%02d" % i.date_time[:3]} for i in z.infolist()]
    z.extract("Public.accdb", tmp)
accdb = os.path.join(tmp, "Public.accdb")
tables = subprocess.run(["mdb-tables", "-1", accdb], capture_output=True, text=True, check=True).stdout.split()
rows = list(csv.DictReader(io.StringIO(subprocess.run(["mdb-export", accdb, "STRIKE_REPORTS"], capture_output=True, text=True, check=True).stdout)))


def mdy(v):
    m = re.match(r"(\d\d)/(\d\d)/(\d\d)", v or "")
    if not m:
        return None
    yy = int(m.group(3))
    return "%04d-%s-%s" % (2000 + yy if yy < 50 else 1900 + yy, m.group(1), m.group(2))


for r in rows:
    r["_date"] = mdy(r["INCIDENT_DATE"])
years = collections.Counter(r["INCIDENT_YEAR"] for r in rows)
dates = sorted(r["_date"] for r in rows if r["_date"])
lup = sorted(d for d in (mdy(r["LUPDATE"]) for r in rows) if d)
icao = lambda a: bool(re.fullmatch(r"[A-Z]{4}", a or ""))
remarks = [r["REMARKS"].strip() for r in rows if r["REMARKS"].strip()]
out["faa_nwsd"] = {
    "app_version": app.get("version"), "zip_members": members, "tables": tables,
    "rows": len(rows), "distinct_index_nr": len({r["INDEX_NR"] for r in rows}), "columns": len(rows[0]),
    "oldest_incident_date": dates[0], "newest_incident_date": dates[-1], "newest_lupdate": lup[-1],
    "rows_by_year_recent": {y: years[y] for y in sorted(years)[-7:]},
    "airport_id_icao_form": sum(1 for r in rows if icao(r["AIRPORT_ID"])), "airport_id_zzzz_unknown": sum(1 for r in rows if r["AIRPORT_ID"] == "ZZZZ"),
    "distinct_airport_ids": len({r["AIRPORT_ID"] for r in rows}),
    "airport_id_canadian_C": sum(1 for r in rows if re.fullmatch(r"C[A-Z]{3}", r["AIRPORT_ID"] or "")),
    "with_registration": sum(1 for r in rows if r["REG"].strip()),
    "with_species_id": sum(1 for r in rows if r["SPECIES_ID"].strip()), "distinct_species": len({r["SPECIES_ID"] for r in rows}),
    "unknown_species_rows": sum(1 for r in rows if r["SPECIES"].lower().startswith("unknown")),
    "with_remarks": len(remarks), "remarks_chars": sum(map(len, remarks)),
    "with_comments": sum(1 for r in rows if r["COMMENTS"].strip()),
    "indicated_damage": sum(1 for r in rows if r["INDICATED_DAMAGE"] == "1"),
    "damage_level": dict(collections.Counter(r["DAMAGE_LEVEL"] for r in rows)),
    "with_fatalities": sum(1 for r in rows if (r["NR_FATALITIES"] or "0").strip() not in ("", "0")),
    "with_injuries": sum(1 for r in rows if (r["NR_INJURIES"] or "0").strip() not in ("", "0")),
    "by_source": dict(collections.Counter(r["SOURCE"] for r in rows).most_common(8)),
    "reporter_role_values_top": collections.Counter(r["PERSON"] for r in rows).most_common(8),
    "reported_name_redacted": sum(1 for r in rows if r["REPORTED_NAME"] == "REDACTED"),
    "reported_name_empty": sum(1 for r in rows if not r["REPORTED_NAME"].strip()),
    "reported_name_other_nonempty": sum(1 for r in rows if r["REPORTED_NAME"].strip() and r["REPORTED_NAME"] != "REDACTED"),
}

# 1b. Free text: what the REMARKS state that the coded fields leave empty (seeded sample of 400 remarks)
random.seed(20261203)
samp = random.sample([r for r in rows if r["REMARKS"].strip()], 400)
pat = {"latin_binomial_in_parentheses": r"\(([A-Z][a-z]+ [a-z]+)\)", "engine_ingestion": r"\bingest", "aborted_takeoff_or_return": r"\b(abort|rejected take|RTO|returned to|return to)\b",
       "precautionary_landing_or_emergency": r"\b(emergency|precautionary|diverted)\b", "time_hhmm": r"\b([01]\d|2[0-3]):?[0-5]\d\b", "feather_lab": r"smithsonian|feather"}
hits = {k: 0 for k in pat}
gap = {"phase_empty_but_remarks_name_phase": 0, "phase_empty": 0}
for r in samp:
    t = r["REMARKS"]
    for k, p in pat.items():
        hits[k] += bool(re.search(p, t, re.I if k != "latin_binomial_in_parentheses" else 0))
    if not r["PHASE_OF_FLIGHT"].strip():
        gap["phase_empty"] += 1
        gap["phase_empty_but_remarks_name_phase"] += bool(re.search(r"\b(take ?off|takeoff|landing|approach|climb|taxi|landing roll|descent|en route)\b", t, re.I))
out["faa_remarks_sample"] = {"sampled": len(samp), "hits": hits, **gap}
# 20 seeded rows for the hand check that each remark describes the strike coded in its own row (remark cut to 240 characters)
random.seed(202612031)
out["faa_remarks_row_handcheck_sample"] = [{"index_nr": r["INDEX_NR"], "date": r["_date"], "airport_id": r["AIRPORT_ID"], "phase": r["PHASE_OF_FLIGHT"],
                                            "species": r["SPECIES"], "damage_level": r["DAMAGE_LEVEL"], "remarks_240": r["REMARKS"][:240]} for r in random.sample(samp, 20)]

# 2. Transport Canada CADORS open data
TC = "https://opendatatc.tc.canada.ca/"
occ = list(csv.DictReader(io.StringIO(s.get("cadors_occurrence.csv", TC + "CADORS_Occurrence_Information.csv").decode("utf-8-sig"))))
acft = list(csv.DictReader(io.StringIO(s.get("cadors_aircraft.csv", TC + "CADORS_Aircraft_Information.csv").decode("utf-8-sig"))))
ev = list(csv.DictReader(io.StringIO(s.get("cadors_events.csv", TC + "CADORS_Occurrence_Event_Information.csv").decode("utf-8-sig"))))
names = collections.Counter(e["event_name_enm"] for e in ev)
wild_names = sorted(n for n in names if re.search(r"wildlife|bird", n, re.I))
wild = {e["cadorsnumber"] for e in ev if e["event_name_enm"] in wild_names}
occ_by = {o["cadorsnumber"]: o for o in occ}
wdates = sorted(occ_by[c]["occurrencedate"] for c in wild if c in occ_by and occ_by[c]["occurrencedate"])
wyears = collections.Counter(d[:4] for d in wdates)
out["cadors"] = {
    "occurrence_rows": len(occ), "distinct_cadors_numbers": len(occ_by), "aircraft_rows": len(acft), "event_rows": len(ev),
    "oldest_occurrence": min(o["occurrencedate"] for o in occ if o["occurrencedate"]), "newest_occurrence": max(o["occurrencedate"] for o in occ if o["occurrencedate"]),
    "wildlife_event_names": {n: names[n] for n in wild_names}, "wildlife_occurrences": len(wild),
    "wildlife_newest": wdates[-1] if wdates else None, "wildlife_by_year_recent": {y: wyears[y] for y in sorted(wyears)[-7:]},
    "wildlife_with_aerodrome_id": sum(1 for c in wild if occ_by.get(c, {}).get("aerodromeid")),
    "wildlife_with_tsb_occurrence_number": sum(1 for c in wild if occ_by.get(c, {}).get("tsboccurrencenumber")),
    "aircraft_columns": list(acft[0].keys()), "occurrence_columns": list(occ[0].keys()),
}


def reg(v):
    return re.sub(r"[^A-Z0-9]", "", (v or "").upper())


# 3. Join (declared): the same aircraft registration mark on the same occurrence date
faa_key = collections.defaultdict(list)
for r in rows:
    g = reg(r["REG"])
    if len(g) >= 3 and r["_date"]:
        faa_key[(g, r["_date"])].append(r)
cad_pairs = []
for a in acft:
    c = a["cadorsnumber"]
    if c not in wild or c not in occ_by:
        continue
    for col in ("aircraftregistration", "foreignaircraftregistration"):
        g = reg(a[col])
        if len(g) >= 3:
            g2 = g if not (col == "aircraftregistration" and not g.startswith("C")) else "C" + g  # CADORS stores Canadian marks without the C- nationality prefix in some rows
            for cand in {g, g2}:
                for r in faa_key.get((cand, occ_by[c]["occurrencedate"]), []):
                    cad_pairs.append((c, a, r))
seen = {}
for c, a, r in cad_pairs:
    seen.setdefault((c, r["INDEX_NR"]), (c, a, r))
pairs = list(seen.values())
cad_with_reg = {a["cadorsnumber"] for a in acft if a["cadorsnumber"] in wild and (reg(a["aircraftregistration"]) or reg(a["foreignaircraftregistration"]))}
out["join_registration_and_date"] = {
    "cadors_wildlife_occurrences_with_a_registration": len(cad_with_reg),
    "cadors_wildlife_with_foreign_registration": sum(1 for a in acft if a["cadorsnumber"] in wild and reg(a["foreignaircraftregistration"])),
    "faa_rows_with_registration_and_date": sum(len(v) for v in faa_key.values()),
    "matched_pairs": len(pairs), "distinct_cadors_matched": len({c for c, _, _ in pairs}), "distinct_faa_matched": len({r["INDEX_NR"] for _, _, r in pairs}),
    "matched_where_faa_airport_is_canadian": sum(1 for _, _, r in pairs if re.fullmatch(r"C[A-Z]{3}", r["AIRPORT_ID"] or "")),
    "matched_where_airport_ids_equal": sum(1 for c, _, r in pairs if occ_by[c]["aerodromeid"] and occ_by[c]["aerodromeid"] == r["AIRPORT_ID"]),
}
random.seed(20261203)
out["join_registration_and_date"]["handcheck_sample"] = [
    {"cadors_number": c, "faa_index_nr": r["INDEX_NR"], "date": occ_by[c]["occurrencedate"], "registration_mark": reg(a["aircraftregistration"]) or reg(a["foreignaircraftregistration"]),
     "cadors_aerodrome": occ_by[c]["aerodromeid"], "cadors_location": occ_by[c]["occurrencelocation"][:80], "cadors_make_model": f'{a["aircraft_make_name_nm"]} {a["aircraft_model_name_nm"]}',
     "cadors_phase": a["phasenamee"], "faa_airport": r["AIRPORT_ID"], "faa_airport_name": r["AIRPORT"], "faa_aircraft": r["AIRCRAFT"], "faa_phase": r["PHASE_OF_FLIGHT"],
     "faa_species": r["SPECIES"]} for c, a, r in random.sample(pairs, min(20, len(pairs)))]

# 3b. Candidate: Canadian airport ICAO location identifier + date (strikes FAA holds at Canadian airports)
ca_faa = [r for r in rows if re.fullmatch(r"C[A-Z]{3}", r["AIRPORT_ID"] or "") and r["_date"]]
cad_ad = collections.Counter((occ_by[c]["aerodromeid"], occ_by[c]["occurrencedate"]) for c in wild if c in occ_by and occ_by[c]["aerodromeid"])
out["join_icao_and_date"] = {"faa_rows_at_canadian_airports": len(ca_faa),
                             "faa_rows_with_a_cadors_wildlife_occurrence_same_aerodrome_same_date": sum(1 for r in ca_faa if cad_ad.get((r["AIRPORT_ID"], r["_date"])))}
wild_by_ad = collections.defaultdict(list)
for c in wild:
    if c in occ_by and occ_by[c]["aerodromeid"]:
        wild_by_ad[(occ_by[c]["aerodromeid"], occ_by[c]["occurrencedate"])].append(c)
acft_by = collections.defaultdict(list)
for a in acft:
    acft_by[a["cadorsnumber"]].append(a)
out["join_icao_and_date"]["pairs_for_handcheck"] = [
    {"faa_index_nr": r["INDEX_NR"], "date": r["_date"], "airport": r["AIRPORT_ID"], "faa_aircraft": r["AIRCRAFT"], "faa_operator": r["OPERATOR"], "faa_phase": r["PHASE_OF_FLIGHT"],
     "cadors_number": c, "cadors_events": sorted(e["event_name_enm"] for e in ev if e["cadorsnumber"] == c),
     "cadors_aircraft": [f'{a["aircraft_make_name_nm"]} {a["aircraft_model_name_nm"]}'.strip() for a in acft_by[c]], "cadors_operator": [a["operator"] for a in acft_by[c]],
     "cadors_phase": [a["phasenamee"] for a in acft_by[c]]}
    for r in ca_faa for c in wild_by_ad.get((r["AIRPORT_ID"], r["_date"]), [])]

# 4. Terms
out["terms"] = {
    "ogl_canada": check("ogl_canada.html", "https://open.canada.ca/en/open-government-licence-canada",
                        ["The Information Provider grants you a worldwide, royalty-free, perpetual, non-exclusive licence to use the Information, including for commercial purposes, subject to the terms below.",
                         "This licence does not grant you any right to use: Personal Information;"]),
    "usa_gov_copyright": check("usagov_copyright.html", "https://www.usa.gov/government-copyright",
                               ["Government work is something created by a U.S. government officer or employee as part of their official duties."]),
    "faa_site_pages": [check("faa_web_policies.html", "https://www.faa.gov/web_policies", [])],
}
s.write(__file__, out)
