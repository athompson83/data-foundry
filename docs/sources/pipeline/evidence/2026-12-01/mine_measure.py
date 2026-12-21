#!/usr/bin/env python3
"""Round 37 (2026-12-01): mine sites. MSHA Mines register and accident narratives against EIA coal mine production.

Counts the MSHA Mines and Accidents files, scans the narratives for personal-data patterns (counts only), and
resolves the MSHA ID that each mine row of the EIA 2025 coal production workbook cites. Writes mine_measure.json.
Stdlib only. No names of individuals are written: operator names are only counted.
"""
import collections, csv, io, os, random, re, sys, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as s
from termslib import check

csv.field_size_limit(10**8)
out = {"run_date": "2026-12-01"}


def rows(zbody, member):
    zf = zipfile.ZipFile(io.BytesIO(zbody))
    info = zf.getinfo(member)
    text = zf.read(member).decode("latin-1")
    r = csv.reader(io.StringIO(text), delimiter="|")
    head = next(r)
    good, bad = [], 0
    for x in r:
        if len(x) == len(head):
            good.append(dict(zip(head, x)))
        elif x:
            bad += 1
    return head, good, bad, info.date_time


def ymd(d):  # MM/DD/YYYY -> YYYY-MM-DD
    m = re.match(r"(\d\d)/(\d\d)/(\d{4})", d or "")
    return f"{m.group(3)}-{m.group(1)}-{m.group(2)}" if m else None


# --- MSHA Mines ---------------------------------------------------------------------------------------------
head, mines, bad, zdate = rows(s.get("msha_mines.zip", "https://arlweb.msha.gov/OpenGovernmentData/DataSets/Mines.zip"), "Mines.txt")
by_id = {m["MINE_ID"]: m for m in mines}
dirs = [m["DIRECTIONS_TO_MINE"].strip() for m in mines if m["DIRECTIONS_TO_MINE"].strip()]
status_dates = sorted(d for d in (ymd(m["CURRENT_STATUS_DT"]) for m in mines) if d and d <= "2026-12-01")
out["msha_mines"] = {
    "file_member_date": "%04d-%02d-%02d" % zdate[:3], "columns": len(head), "rows": len(mines), "rows_with_wrong_column_count": bad,
    "distinct_mine_ids": len(by_id), "mine_id_all_7_digits": sum(1 for k in by_id if re.fullmatch(r"\d{7}", k)),
    "by_coal_metal": dict(collections.Counter(m["COAL_METAL_IND"] for m in mines)),
    "by_status": dict(collections.Counter(m["CURRENT_MINE_STATUS"] for m in mines).most_common()),
    "by_type": dict(collections.Counter(m["CURRENT_MINE_TYPE"] for m in mines).most_common()),
    "by_company_type": dict(collections.Counter(m["COMPANY_TYPE"] for m in mines).most_common()),
    "states": len({m["STATE"] for m in mines}),
    "with_coordinates": sum(1 for m in mines if m["LATITUDE"].strip() and m["LONGITUDE"].strip()),
    "with_primary_sic": sum(1 for m in mines if m["PRIMARY_SIC_CD"].strip()),
    "newest_current_status_date": status_dates[-1] if status_dates else None,
    "free_text_directions_to_mine": {"filled": len(dirs), "characters": sum(map(len, dirs))},
    "free_text_nearest_town_filled": sum(1 for m in mines if m["NEAREST_TOWN"].strip()),
    "sole_proprietor_mines_operator_name_is_a_person_counted_only": sum(1 for m in mines if m["COMPANY_TYPE"] == "Sole Proprietor"),
}

# --- MSHA Accidents ------------------------------------------------------------------------------------------
head, acc, bad, zdate = rows(s.get("msha_accidents.zip", "https://arlweb.msha.gov/OpenGovernmentData/DataSets/Accidents.zip"), "Accidents.txt")
narr = [a["NARRATIVE"].strip() for a in acc if a["NARRATIVE"].strip()]
dates = sorted(d for d in (ymd(a["ACCIDENT_DT"]) for a in acc) if d and d <= "2026-12-01")
pd_patterns = {
    "honorific_then_capitalised_word": re.compile(r"\b(?:Mr|Mrs|Ms|Miss)\.?\s+[A-Z][a-z]+"),
    "age_phrase": re.compile(r"\b\d{2}[- ]year[- ]old\b|\bage[d]?\s+\d{2}\b", re.I),
    "phone_number": re.compile(r"\(?\b\d{3}\)?[-. ]\d{3}[-. ]\d{4}\b"),
    "email_address": re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"),
}
pd_hits = {k: sum(1 for t in narr if p.search(t)) for k, p in pd_patterns.items()}
any_hit = sum(1 for t in narr if any(p.search(t) for p in pd_patterns.values()))
acc_ids = collections.Counter(a["MINE_ID"] for a in acc)
recent = [a for a in acc if (ymd(a["ACCIDENT_DT"]) or "") >= "2020-01-01"]
out["msha_accidents"] = {
    "file_member_date": "%04d-%02d-%02d" % zdate[:3], "columns": len(head), "rows": len(acc), "rows_with_wrong_column_count": bad,
    "oldest_accident_date": dates[0], "newest_accident_date": dates[-1],
    "rows_by_calendar_year_2022_on": {y: c for y, c in sorted(collections.Counter(a["CAL_YR"] for a in acc).items()) if y >= "2022"},
    "with_narrative": len(narr), "narrative_characters": sum(map(len, narr)), "narrative_median_characters": sorted(map(len, narr))[len(narr) // 2],
    "with_equipment_manufacturer": sum(1 for a in acc if a["EQUIP_MFR_NAME"].strip() and a["EQUIP_MFR_NAME"].strip() not in ("?", "NO VALUE FOUND")),
    "by_degree_of_injury_top": collections.Counter(a["DEGREE_INJURY"] for a in acc).most_common(8),
    "personal_data_scan_of_narratives": {"patterns": {k: p.pattern for k, p in pd_patterns.items()}, "narratives_matching": pd_hits, "narratives_matching_any": any_hit},
    "distinct_mine_ids": len(acc_ids),
    "mine_ids_resolving_to_mines_register": sum(1 for k in acc_ids if k in by_id),
    "rows_2020_on": len(recent), "rows_2020_on_resolving": sum(1 for a in recent if a["MINE_ID"] in by_id),
}

# --- EIA coal production 2025 --------------------------------------------------------------------------------
eia_rows = s.xlsx_rows(s.get("eia_coalpublic2025.xlsx", "https://www.eia.gov/coal/data/public/xls/coalpublic2025.xlsx"))
hi = next(i for i, r in enumerate(eia_rows) if "MSHA ID" in r)
h = eia_rows[hi]
eia = [dict(zip(h, r + [""] * (len(h) - len(r)))) for r in eia_rows[hi + 1:] if r and r[0].strip()]
STATES = {"Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "Colorado": "CO", "Illinois": "IL", "Indiana": "IN",
          "Kansas": "KS", "Kentucky (East)": "KY", "Kentucky (West)": "KY", "Kentucky": "KY", "Louisiana": "LA", "Maryland": "MD",
          "Mississippi": "MS", "Missouri": "MO", "Montana": "MT", "New Mexico": "NM", "North Dakota": "ND", "Ohio": "OH",
          "Oklahoma": "OK", "Pennsylvania (Anthracite)": "PA", "Pennsylvania (Bituminous)": "PA", "Pennsylvania": "PA", "Tennessee": "TN",
          "Texas": "TX", "Utah": "UT", "Virginia": "VA", "Washington": "WA", "West Virginia (Northern)": "WV",
          "West Virginia (Southern)": "WV", "West Virginia": "WV", "Wyoming": "WY"}
norm = lambda x: re.sub(r"[^a-z0-9]", "", x.lower())
res = []
for e in eia:
    mid = e["MSHA ID"].strip().split(".")[0].zfill(7)
    m = by_id.get(mid)
    res.append((e, mid, m))
matched = [x for x in res if x[2]]
out["eia_coalpublic_2025"] = {
    "title_row": eia_rows[0][0], "source_row": eia_rows[1][0], "mine_rows": len(eia), "distinct_msha_ids": len({x[1] for x in res}),
    "years": dict(collections.Counter(e["Year"] for e in eia)), "by_mine_status": dict(collections.Counter(e["Mine Status"] for e in eia)),
    "by_mine_state_top": collections.Counter(e["Mine State"] for e in eia).most_common(10),
    "total_production_short_tons": sum(int(float(e["Production (short tons)"] or 0)) for e in eia),
    "by_company_type": dict(collections.Counter(e["Company Type"] for e in eia)),
}
out["join_msha_mine_id"] = {
    "eia_rows": len(res), "resolving_to_an_msha_mine": len(matched), "not_found": [x[1] for x in res if not x[2]],
    "resolved_coal_metal_indicator": dict(collections.Counter(x[2]["COAL_METAL_IND"] for x in matched)),
    "resolved_state_agrees": sum(1 for e, _, m in matched if STATES.get(e["Mine State"]) == m["STATE"]),
    "resolved_state_disagrees": [(x[1], e["Mine State"], m["STATE"]) for x in matched for e, m in [(x[0], x[2])] if e["Mine State"] in STATES and STATES[e["Mine State"]] != m["STATE"]],
    "resolved_state_not_mapped_eia_label": dict(collections.Counter(e["Mine State"] for e, _, m in matched if e["Mine State"] not in STATES)),
    "resolved_county_agrees": sum(1 for e, _, m in matched if norm(e["Mine County"]) == norm(m["FIPS_CNTY_NM"])),
    "resolved_name_equal_after_normalising": sum(1 for e, _, m in matched if norm(e["Mine Name"]) == norm(m["CURRENT_MINE_NAME"])),
    "resolved_msha_status": dict(collections.Counter(x[2]["CURRENT_MINE_STATUS"] for x in matched)),
    "resolved_with_an_accident_row_2020_on": len({x[1] for x in matched} & {a["MINE_ID"] for a in recent}),
}
random.seed(20261201)
out["handcheck_sample"] = [{"msha_id": mid, "eia_mine_name": e["Mine Name"], "eia_state": e["Mine State"], "eia_county": e["Mine County"],
    "eia_mine_type": e["Mine Type"], "eia_status": e["Mine Status"], "msha_mine_name": m["CURRENT_MINE_NAME"], "msha_state": m["STATE"],
    "msha_county": m["FIPS_CNTY_NM"], "msha_type": m["CURRENT_MINE_TYPE"], "msha_status": m["CURRENT_MINE_STATUS"], "msha_coal_metal": m["COAL_METAL_IND"]}
    for e, mid, m in random.sample(matched, 20)]

out["terms"] = {
    "msha_open_government_data": check("terms_msha_ogi.html", "https://arlweb.msha.gov/OpenGovernmentData/OGIMSHA.asp",
        ["These files are updated every Friday afternoon unless otherwise noted here."], ("updated", "public", "copyright")),
    "dol_copyright": check("terms_dol_copyright.html", "https://www.dol.gov/general/aboutdol/copyright",
        ["Materials created by the federal government are generally part of the public domain and may be used, reproduced and distributed without permission."], ("public domain", "copyright")),
    "eia_copyright_reuse": check("terms_eia_copyright.html", "https://www.eia.gov/about/copyrights_reuse.php",
        ["U.S. government publications are in the public domain and are not subject to copyright protection."], ("public domain", "copyright", "distribute")),
}
s.write(__file__, out)
