#!/usr/bin/env python3
"""Round 37 (2026-12-01) widening of consumer-product-recalls-north-america with Transport Canada.

CPSC recall notices cite Transport Canada Vehicle Recalls Database (VRDB) notices in Inconjunctions[].URL
(wwwapps.tc.gc.ca/.../detail.aspx?rn=<TC recall number>). This script reads the full CPSC Recall API list and the
two VRDB files (monthly full, 60-day daily), resolves every cited recall number, and counts the VRDB categories
that hold consumer equipment (child car seats, booster seats, tires and the other equipment categories the cited
recalls fall in). Writes widen_measure.json; widen_pairs.json (scratch, not committed) holds the seeded 20-pair sample read for widen_handcheck.json.
"""
import collections, csv, io, json, os, random, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib

cpsc = json.loads(scoutlib.get("cpsc_recalls.json", "https://www.saferproducts.gov/RestWebServices/Recall?format=json", accept="application/json"))
full = scoutlib.get("vrdb_full_monthly.csv", "https://opendatatc.tc.canada.ca/vrdb_full_monthly.csv", timeout=900)
daily = scoutlib.get("vrdb_60days_daily.csv", "https://opendatatc.tc.canada.ca/vrdb_60days_daily.csv")


def rows(body):
    text = body.decode("utf-8-sig", "replace")
    return list(csv.DictReader(io.StringIO(text)))


full_rows, daily_rows = rows(full), rows(daily)
cols = list(full_rows[0].keys())
RN = next(c for c in cols if "RECALL_NUMBER_NUM" in c.upper() or c.upper().startswith("RECALL_NUMBER"))
CAT = next(c for c in cols if "CATEGORY_ETXT" in c.upper())
DATE = next(c for c in cols if "RECALL_DATE" in c.upper())
MAKE = next(c for c in cols if "MAKE_NAME" in c.upper())
MODEL = next(c for c in cols if "MODEL_NAME" in c.upper())
COMMENT = next(c for c in cols if "COMMENT_ETXT" in c.upper())
UNITS = next(c for c in cols if "UNIT" in c.upper() and "AFFECTED" in c.upper())

recalls = {}
for src, rs in (("full", full_rows), ("daily", daily_rows)):
    for r in rs:
        rn = r[RN].strip()
        rec = recalls.setdefault(rn, {"rn": rn, "files": set(), "categories": set(), "makes": set(), "models": set(), "date": r[DATE][:10], "comment": r[COMMENT], "units": r[UNITS]})
        rec["files"].add(src); rec["categories"].add(r[CAT].strip()); rec["makes"].add(r[MAKE].strip()); rec["models"].add(r[MODEL].strip())

cat_recalls = collections.Counter(c for rec in recalls.values() for c in rec["categories"])
citations, resolved, unresolved, no_rn = [], [], [], []
for r in cpsc:
    for i in r.get("Inconjunctions") or []:
        u = i.get("URL") or ""
        if "tc.gc.ca" not in u:
            continue
        m = re.search(r"[?&]rn=(\d+)", u)
        cit = {"cpsc_recall_id": r["RecallID"], "cpsc_recall_number": r["RecallNumber"], "cpsc_date": (r.get("RecallDate") or "")[:10], "tc_url": u}
        citations.append(cit)
        if not m:
            no_rn.append(cit); continue
        cit["tc_recall_number"] = m.group(1)
        (resolved if m.group(1) in recalls else unresolved).append(cit)

res_cats = collections.Counter(c for cit in resolved for c in recalls[cit["tc_recall_number"]]["categories"])
gap_days = []
from datetime import date
for cit in resolved:
    a = date.fromisoformat(cit["cpsc_date"]); b = date.fromisoformat(recalls[cit["tc_recall_number"]]["date"])
    gap_days.append(abs((a - b).days))
gap_days.sort()

random.seed(20261201)
sample = random.sample(resolved, min(20, len(resolved)))
cp = {r["RecallID"]: r for r in cpsc}
pairs = []
for cit in sample:
    c = cp[cit["cpsc_recall_id"]]; t = recalls[cit["tc_recall_number"]]
    pairs.append({"cpsc_recall_number": cit["cpsc_recall_number"], "cpsc_date": cit["cpsc_date"], "cpsc_title": c.get("Title"),
                  "cpsc_products": [p.get("Name") for p in c.get("Products") or []][:3],
                  "cpsc_manufacturers": [p.get("Name") for p in (c.get("Manufacturers") or []) + (c.get("Importers") or []) + (c.get("Distributors") or [])][:3],
                  "tc_recall_number": t["rn"], "tc_date": t["date"], "tc_categories": sorted(t["categories"]), "tc_makes": sorted(t["makes"])[:3],
                  "tc_models": sorted(t["models"])[:4], "tc_comment_start": t["comment"][:300]})
json.dump(pairs, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "widen_pairs.json"), "w"), indent=1, ensure_ascii=False)

equip = {k: v for k, v in cat_recalls.items() if any(w in k.lower() for w in ("seat", "tire", "tyre", "equipment", "restraint"))}
scoutlib.write(__file__, {
    "run_date": "2026-12-01",
    "vrdb_columns": cols,
    "vrdb": {"full_rows": len(full_rows), "daily_rows": len(daily_rows), "distinct_recalls_union": len(recalls),
             "newest_recall_date": max(r["date"] for r in recalls.values()),
             "recalls_only_in_daily": sum(1 for r in recalls.values() if r["files"] == {"daily"}),
             "recalls_by_category": dict(cat_recalls.most_common()), "consumer_equipment_categories": equip},
    "cpsc": {"notices": len(cpsc), "notices_citing_tc": len({c["cpsc_recall_id"] for c in citations}), "tc_citations": len(citations),
             "citations_without_recall_number": len(no_rn), "citations_with_recall_number": len(resolved) + len(unresolved),
             "resolved_to_vrdb_recall": len(resolved), "unresolved": [c["tc_recall_number"] for c in unresolved],
             "resolved_by_tc_category": dict(res_cats.most_common()),
             "date_gap_days_median": gap_days[len(gap_days)//2] if gap_days else None, "date_gap_days_max": gap_days[-1] if gap_days else None,
             "date_gap_within_30_days": sum(1 for g in gap_days if g <= 30),
             "newest_citing_notice": max(c["cpsc_date"] for c in citations)},
    "sample_seed": 20261201,
})
