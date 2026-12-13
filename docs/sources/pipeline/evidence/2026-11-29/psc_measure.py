#!/usr/bin/env python3
"""Round 36 (2026-11-29): federal Product and Service Codes. The GSA PSC Manual workbook against the PSC tree
of USAspending.gov (Treasury), on the four-character code.

Writes psc_measure.json. Stdlib only.
"""
import collections, json, random, re
import scoutlib as s
from termslib import check

out = {"run_date": "2026-11-29"}
home = s.get("psc_manual_page.html", "https://www.acquisition.gov/psc-manual").decode("utf-8", "replace")
link = re.search(r'href="(/sites/default/files/manual/[^"]+\.xlsx)"', home).group(1)
rows = s.xlsx_rows(s.get("psc_manual.xlsx", "https://www.acquisition.gov" + link))
cols = rows[0]
recs = [dict(zip(cols, r + [""] * (len(cols) - len(r)))) for r in rows[1:] if r and r[0]]
for r in recs:  # numeric product codes are stored as numbers ("1005" may arrive as "1005.0")
    r["PSC CODE"] = re.sub(r"\.0$", "", r["PSC CODE"].strip())
K = {"code": "PSC CODE", "name": "PRODUCT AND SERVICE CODE NAME", "end": "END DATE", "full": "PRODUCT AND SERVICE CODE FULL NAME (DESCRIPTION)",
     "inc": "PRODUCT AND SERVICE CODE INCLUDES", "exc": "PRODUCT AND SERVICE CODE EXCLUDES", "notes": "PRODUCT AND SERVICE CODE NOTES", "ps": "PSC Category: Service (S)/Product (P)"}
active = [r for r in recs if not r[K["end"]].strip()]
man = collections.defaultdict(list)
for r in recs:
    man[r[K["code"]].strip()].append(r)
act = {r[K["code"]].strip(): r for r in active}
out["psc_manual"] = {"workbook_link": link, "columns": cols, "rows": len(recs), "distinct_codes": len(man), "rows_without_an_end_date": len(active), "distinct_active_codes": len(act),
    "active_by_code_length": dict(collections.Counter(len(k) for k in act)), "active_by_product_or_service": dict(collections.Counter(r[K["ps"]] for r in active)),
    "active_with_includes_text": sum(1 for r in active if r[K["inc"]].strip()), "active_with_excludes_text": sum(1 for r in active if r[K["exc"]].strip()),
    "active_with_notes": sum(1 for r in active if r[K["notes"]].strip()),
    "free_text_characters": sum(len(r[K["full"]]) + len(r[K["inc"]]) + len(r[K["exc"]]) + len(r[K["notes"]]) for r in active)}
tree = {}
calls = 0


def walk(path, anc):
    global calls
    calls += 1
    url = "https://api.usaspending.gov/api/v2/references/filter_tree/psc/" + "/".join(p.replace(" ", "%20") for p in path) + ("/" if path else "")
    for n in json.loads(s.get("usaspending_psc_" + ("_".join(path) or "root").replace(" ", "_") + ".json", url))["results"]:
        if n["count"] == 0 or len(n["id"]) == 4:
            tree[n["id"]] = {"description": n["description"], "ancestors": n["ancestors"]}
        else:
            walk(path + [n["id"]], anc + [n["id"]])

walk([], [])
four = {k: v for k, v in tree.items() if len(k) == 4}
out["usaspending_psc_tree"] = {"requests_to_walk_the_tree": calls, "leaf_nodes": len(tree), "four_character_codes": len(four),
    "by_branch": dict(collections.Counter(v["ancestors"][0] for v in four.values())), "leaves_of_another_length": sorted(k for k in tree if len(k) != 4)[:20]}
hit = [k for k in four if k in man]
norm = lambda x: re.sub(r"[^a-z0-9]", "", x.lower())
out["join_psc_code"] = {"usaspending_four_character_codes": len(four), "found_in_the_psc_manual": len(hit), "found_as_an_active_code": sum(1 for k in four if k in act),
    "found_only_as_an_ended_code": sum(1 for k in hit if k not in act), "not_found": sorted(k for k in four if k not in man)[:25], "not_found_count": len(four) - len(hit),
    "active_manual_codes_of_four_characters_not_in_usaspending": len([k for k in act if len(k) == 4 and k not in four]),
    "name_equal_after_normalising": sum(1 for k in hit if norm(four[k]["description"]) in {norm(r[K["name"]]) for r in man[k]})}
random.seed(20261129)
out["handcheck_sample"] = [{"psc_code": k, "usaspending_description": four[k]["description"], "manual_name": man[k][-1][K["name"]], "manual_end_date": man[k][-1][K["end"]],
    "manual_includes_first_120_characters": man[k][-1][K["inc"]][:120]} for k in random.sample(sorted(hit), 20)]
out["terms"] = {
    "gsa": check("terms_gsa.html", "https://www.gsa.gov/website-information/website-policies", [], ("public domain", "copyright", "reproduc", "public information")),
    "usaspending": check("terms_usaspending.html", "https://www.usaspending.gov/about", [], ("public domain", "open data", "free", "licen")),
    "usaspending_api": check("terms_usaspending_api.html", "https://api.usaspending.gov/", [], ("public domain", "open", "free", "rate limit", "licen")),
}
s.write(__file__, out)
