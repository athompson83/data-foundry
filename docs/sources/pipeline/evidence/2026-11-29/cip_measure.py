#!/usr/bin/env python3
"""Round 36 (2026-11-29): instructional program classifications. The NCES CIP 2020 file against the O*NET
Center's CIP-to-occupation crosswalk, on the six-digit CIP code.

Writes cip_measure.json. Stdlib only.
"""
import collections, csv, io, random, re
import scoutlib as s
from termslib import check

out = {"run_date": "2026-11-29"}
unq = lambda v: re.sub(r'^="?(.*?)"?$', r"\1", v.strip())
raw = s.get("cip2020.csv", "https://nces.ed.gov/ipeds/cipcode/Files/CIPCode2020.csv").decode("utf-8-sig", "replace")
cip = {}
for r in csv.DictReader(io.StringIO(raw)):
    cip[unq(r["CIPCode"])] = {k: (unq(v) if k in ("CIPFamily", "CIPCode") else (v or "").strip()) for k, v in r.items()}
six = {k: v for k, v in cip.items() if re.fullmatch(r"\d\d\.\d{4}", k)}
live = {k: v for k, v in six.items() if not v["Action"].startswith(("Deleted", "Moved to"))}
out["cip2020"] = {"rows": len(cip), "by_code_shape": dict(collections.Counter(("2-digit" if len(k) == 2 else "4-digit" if len(k) == 5 else "6-digit") for k in cip)),
    "six_digit_by_action": dict(collections.Counter(v["Action"] for v in six.values()).most_common()), "six_digit_not_deleted_or_moved": len(live),
    "with_a_definition": sum(1 for v in cip.values() if v["CIPDefinition"]), "definition_characters": sum(len(v["CIPDefinition"]) for v in cip.values()),
    "six_digit_with_instruction_list": sum(1 for v in six.values() if "Includes instruction in" in v["CIPDefinition"]),
    "with_examples": sum(1 for v in cip.values() if v["Examples"]), "with_cross_references": sum(1 for v in cip.values() if v["CrossReferences"])}
rows = s.xlsx_rows(s.get("onet_cip.xlsx", "https://www.onetcenter.org/crosswalks/cip/Education_CIP_to_ONET_SOC.xlsx"))
hdr = next(i for i, r in enumerate(rows) if r and r[0] == "2020 CIP Code")
onet = [r for r in rows[hdr + 1:] if len(r) >= 4 and r[0]]
ocodes = {r[0] for r in onet}
norm = lambda x: re.sub(r"[^a-z0-9]", "", x.lower())
out["onet_crosswalk"] = {"title_rows": [r[0] for r in rows[:hdr]], "pairs": len(onet), "distinct_cip_codes": len(ocodes), "distinct_onet_soc_codes": len({r[2] for r in onet})}
out["join_cip_code"] = {"pairs": len(onet), "pairs_whose_cip_code_is_in_cip_2020": sum(1 for r in onet if r[0] in six), "distinct_codes_found": len(ocodes & set(six)),
    "not_found": sorted(ocodes - set(six))[:20], "found_but_deleted_or_moved_in_cip_2020": sorted(k for k in ocodes & set(six) if k not in live)[:20],
    "found_but_deleted_or_moved_in_cip_2020_count": len([k for k in ocodes & set(six) if k not in live]),
    "pairs_whose_title_equals_the_nces_title_after_normalising": sum(1 for r in onet if r[0] in six and norm(r[1]) == norm(six[r[0]]["CIPTitle"])),
    "live_six_digit_codes_without_an_occupation": len(set(live) - ocodes)}
nces = [r for r in s.xlsx_rows(s.get("nces_cip_soc.xlsx", "https://nces.ed.gov/ipeds/cipcode/Files/CIP2020_SOC2018_Crosswalk.xlsx"), 2)[1:] if len(r) >= 3 and r[0]]
out["nces_cip_soc_crosswalk_same_publisher"] = {"pairs": len(nces), "distinct_cip_codes": len({r[0] for r in nces}), "cip_codes_in_cip_2020": len({r[0] for r in nces} & set(six)),
    "pairs_with_no_occupation_match": sum(1 for r in nces if r[2].startswith("99"))}
random.seed(20261129)
pick = random.sample(sorted({(r[0], r[1]) for r in onet if r[0] in six}), 20)
out["handcheck_sample"] = [{"cip_code": c, "onet_file_title": t, "nces_title": six[c]["CIPTitle"], "nces_definition_first_160_characters": six[c]["CIPDefinition"][:160],
    "occupations_in_the_crosswalk": [r[3] for r in onet if r[0] == c][:3]} for c, t in pick]
out["terms"] = {
    "nces": check("terms_nces.html", "https://nces.ed.gov/help/sitepolicies.asp", [], ("public domain", "copyright", "reproduc", "permission")),
    "onet": check("terms_onet.html", "https://www.onetcenter.org/license_db.html", [], ("Creative Commons", "CC BY", "licen")),
}
s.write(__file__, out)
