#!/usr/bin/env python3
"""Round 36 (2026-11-29): United States geographic names. USGS GNIS domestic names for four states and the
national description/history file, against the Census Bureau place gazetteer, on the GNIS feature id that the
gazetteer carries as ANSICODE.

Writes gnis_measure.json. Stdlib only.
"""
import collections, io, math, random, re, zipfile
import scoutlib as s
from termslib import check

STATES = ["VT", "AZ", "OH", "GA"]
out = {"run_date": "2026-11-29", "states_read": STATES}


def table(body, member_ends):
    zf = zipfile.ZipFile(io.BytesIO(body))
    name = next(n for n in zf.namelist() if n.endswith(member_ends))
    lines = zf.read(name).decode("utf-8-sig", "replace").split("\n")
    cols = [c.strip() for c in lines[0].split("|")]
    return [dict(zip(cols, [v.strip() for v in ln.split("|")])) for ln in lines[1:] if ln.strip()]

gnis = {}
per_state = {}
for st in STATES:
    rows = table(s.get(f"gnis_{st.lower()}.zip", f"https://prd-tnm.s3.amazonaws.com/StagedProducts/GeographicNames/DomesticNames/DomesticNames_{st}_Text.zip"), f"DomesticNames_{st}.txt")
    per_state[st] = len(rows)
    for r in rows:
        gnis[r["feature_id"].lstrip("0")] = r
out["gnis_domestic_names"] = {"rows_by_state_file": per_state, "distinct_features": len(gnis),
    "by_feature_class_top": collections.Counter(r["feature_class"] for r in gnis.values()).most_common(12),
    "with_a_board_decision": sum(1 for r in gnis.values() if r.get("bgn_authority") == "Board Decision"),
    "bgn_type": dict(collections.Counter(r.get("bgn_type") or "(none)" for r in gnis.values())),
    "with_coordinates": sum(1 for r in gnis.values() if r.get("prim_lat_dec") not in ("", "0", "0.0")),
    "newest_date_edited": max((r["date_edited"][6:] + r["date_edited"][:2] + r["date_edited"][3:5]) for r in gnis.values() if r.get("date_edited"))}
dh = table(s.get("gnis_desc_hist.zip", "https://prd-tnm.s3.amazonaws.com/StagedProducts/GeographicNames/Topical/FeatureDescriptionHistory_National_Text.zip"), "FeatureDescriptionHistory_National.txt")
desc = [r for r in dh if r.get("description")]
hist = [r for r in dh if r.get("history")]
out["gnis_description_history"] = {"rows": len(dh), "with_description": len(desc), "with_history": len(hist), "with_either": sum(1 for r in dh if r.get("description") or r.get("history")),
    "description_characters": sum(len(r["description"]) for r in desc), "history_characters": sum(len(r["history"]) for r in hist),
    "history_starting_named_for": sum(1 for r in hist if re.match(r"Named (for|after)", r["history"])),
    "rows_for_features_of_the_four_states": sum(1 for r in dh if r["feature_id"].lstrip("0") in gnis),
    "of_those_with_text": sum(1 for r in dh if r["feature_id"].lstrip("0") in gnis and (r.get("description") or r.get("history")))}
gaz = [r for r in table(s.get("gaz_place_2026.zip", "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2026_Gazetteer/2026_Gaz_place_national.zip"), "place_national.txt")]
mine = [r for r in gaz if r["USPS"] in STATES]


def km(a, b, c, d):
    p = math.pi / 180
    x = math.sin((c - a) * p / 2) ** 2 + math.cos(a * p) * math.cos(c * p) * math.sin((d - b) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(x))

hit = [(r, gnis[r["ANSICODE"].lstrip("0")]) for r in mine if r["ANSICODE"].lstrip("0") in gnis]
TYPE = r"\b(city|town|village|cdp|borough|municipality|census designated place|of|consolidated government|unified government|\(balance\))\b"
core = lambda n: re.sub(r"\s+", " ", re.sub(TYPE, " ", n.lower())).strip()
dist = sorted(km(float(r["INTPTLAT"]), float(r["INTPTLONG"]), float(g["prim_lat_dec"]), float(g["prim_long_dec"])) for r, g in hit if g.get("prim_lat_dec"))
out["census_place_gazetteer"] = {"rows": len(gaz), "rows_in_the_four_states": len(mine), "by_state": dict(collections.Counter(r["USPS"] for r in mine)),
    "by_functional_status": dict(collections.Counter(r["FUNCSTAT"] for r in gaz)), "with_ansicode": sum(1 for r in gaz if r["ANSICODE"])}
out["join_gnis_feature_id"] = {"gazetteer_places_in_the_four_states": len(mine), "ansicode_found_in_gnis_state_files": len(hit),
    "not_found": [(r["USPS"], r["ANSICODE"], r["NAME"]) for r in mine if r["ANSICODE"].lstrip("0") not in gnis][:15],
    "gnis_feature_class_of_matches": dict(collections.Counter(g["feature_class"] for _, g in hit)),
    "name_equal_after_dropping_the_type_words": sum(1 for r, g in hit if core(r["NAME"]) == core(g["feature_name"])),
    "distance_km_between_census_internal_point_and_gnis_point": {"median": round(dist[len(dist) // 2], 2), "p90": round(dist[int(len(dist) * 0.9)], 2), "max": round(dist[-1], 2)},
    "matches_with_gnis_description_or_history": 0}
withtext = {r["feature_id"].lstrip("0") for r in dh if r.get("description") or r.get("history")}
out["join_gnis_feature_id"]["matches_with_gnis_description_or_history"] = sum(1 for r, g in hit if r["ANSICODE"].lstrip("0") in withtext)
random.seed(20261129)
out["handcheck_sample"] = [{"usps": r["USPS"], "ansicode": r["ANSICODE"], "census_name": r["NAME"], "census_point": [r["INTPTLAT"], r["INTPTLONG"]],
    "gnis_feature_name": g["feature_name"], "gnis_feature_class": g["feature_class"], "gnis_county": g["county_name"], "gnis_point": [g["prim_lat_dec"], g["prim_long_dec"]]}
    for r, g in random.sample(hit, 20)]
hsample = random.sample([r for r in hist if len(r["history"]) > 60], 8)
out["history_text_sample"] = [{"feature_id": r["feature_id"], "history_first_200_characters": r["history"][:200]} for r in hsample]
out["terms"] = {
    "usgs": check("terms_usgs.html", "https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits", [], ("public domain", "copyright", "credit")),
    "census": check("terms_census.html", "https://www.census.gov/about/policies/citation.html", [], ("public domain", "copyright", "citation", "free")),
    "gnis_download_page": check("terms_gnis.html", "https://www.usgs.gov/us-board-on-geographic-names/download-gnis-data", [], ("updated", "public domain", "restriction", "bi-monthly", "refresh")),
}
s.write(__file__, out)
