#!/usr/bin/env python3
"""Round 39 (2026-12-05): replayable assessment of CMS NADAC over the archived snapshot.

Run from the directory the round archive was extracted into (replay.sh does this). Reads the
fourteen yearly NADAC tables, the First Time NADAC Rates table, the 2026 metastore record and the
public-domain label page exactly as archived on 2026-11-29 by the Archive source snapshot workflow.
Prints a deterministic report. Stdlib only; no network.
"""
import csv, collections, json, random, re

D = "drug-cost-cms-nadac/"
YEARS = range(2013, 2027)
NDC_RE = re.compile(r"^\d{11}$")
DATE_RE = re.compile(r"^\d{2}/\d{2}/\d{4}$")


def iso(d):
    return d[6:10] + "-" + d[0:2] + "-" + d[3:5] if DATE_RE.match(d or "") else None


out = []
total = 0
all_ndc = set()
bad_ndc = bad_price = bad_date = 0
per_year = {}
latest = {}  # ndc -> (effective iso, as-of iso, price, unit, class, otc, description)
class_counts = collections.Counter()
unit_counts = collections.Counter()
expl_counts = collections.Counter()
pharm_counts = collections.Counter()
generic_pairs = 0
for y in YEARS:
    rows = 0
    ndcs = set()
    asof = set()
    eff_min, eff_max = "9999", "0000"
    with open(f"{D}nadac-{y}.csv", newline="", encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            rows += 1
            ndc = (r.get("NDC") or "").strip()
            if not NDC_RE.match(ndc):
                bad_ndc += 1
                continue
            ndcs.add(ndc)
            try:
                price = float(r["NADAC Per Unit"])
            except (TypeError, ValueError):
                bad_price += 1
                continue
            eff, ao = iso(r.get("Effective Date", "")), iso(r.get("As of Date", ""))
            if not eff or not ao:
                bad_date += 1
                continue
            eff_min, eff_max = min(eff_min, eff), max(eff_max, eff)
            asof.add(ao)
            class_counts[r.get("Classification for Rate Setting", "")] += 1
            unit_counts[r.get("Pricing Unit", "")] += 1
            pharm_counts[r.get("Pharmacy Type Indicator", "")] += 1
            for code in re.split(r"[,\s]+", r.get("Explanation Code") or ""):
                if code:
                    expl_counts[code] += 1
            if (r.get("Corresponding Generic Drug NADAC Per Unit") or "").strip():
                generic_pairs += 1
            key = (ao, eff)
            if ndc not in latest or key > latest[ndc][:2]:
                latest[ndc] = (ao, eff, price, r.get("Pricing Unit", ""), r.get("Classification for Rate Setting", ""), r.get("OTC", ""), r.get("NDC Description", ""))
    total += rows
    all_ndc |= ndcs
    per_year[y] = (rows, len(ndcs), len(asof), eff_min, eff_max, max(asof) if asof else None)

out.append("NADAC yearly tables (archived 2026-11-29)")
out.append("year rows distinct_ndc weekly_as_of_dates effective_min effective_max newest_as_of")
for y, v in per_year.items():
    out.append(f"{y} {v[0]} {v[1]} {v[2]} {v[3]} {v[4]} {v[5]}")
out.append(f"total_rows {total}")
out.append(f"distinct_ndc_all_years {len(all_ndc)}")
out.append(f"rows_rejected bad_ndc={bad_ndc} bad_price={bad_price} bad_date={bad_date}")
out.append("classification_for_rate_setting " + json.dumps(dict(sorted(class_counts.items()))))
out.append("pricing_unit " + json.dumps(dict(sorted(unit_counts.items()))))
out.append("pharmacy_type_indicator " + json.dumps(dict(sorted(pharm_counts.items()))))
out.append("explanation_code " + json.dumps(dict(sorted(expl_counts.items()))))
out.append(f"rows_with_corresponding_generic_price {generic_pairs}")

cur = {n: v for n, v in latest.items() if v[0] == per_year[2026][5]}
out.append(f"ndc_priced_in_newest_weekly_file {len(cur)} (as of {per_year[2026][5]})")

with open(D + "nadac-first-time-rates.csv", newline="", encoding="utf-8-sig") as fh:
    ft = list(csv.DictReader(fh))
fk = [k.lstrip("﻿") for k in ft[0].keys()] if ft else []
ind = [r.get("Brief Indication/Description") or "" for r in ft]
out.append(f"first_time_rates rows {len(ft)} columns {len(fk)}")
out.append(f"first_time_rates brief_indication non_empty {sum(1 for s in ind if s.strip())} chars {sum(len(s) for s in ind)}")
reasons = collections.Counter((r.get("Primary Reason Code") or "") for r in ft)
out.append("first_time_rates primary_reason " + json.dumps(dict(reasons.most_common())))

for y in YEARS:
    meta = json.load(open(f"{D}nadac-{y}.metadata.json"))
    out.append(f"metastore_{y} license {meta.get('license')} modified {meta.get('modified')} accessLevel {meta.get('accessLevel')}")
# The plan archived https://www.usa.gov/publicdomain/label/1.0/ as nadac-public-domain-label.html; on 2026-11-29 that URL
# answered a meta-refresh page, so record where it points rather than any licence wording.
label = open(D + "nadac-public-domain-label.html", encoding="utf-8").read()
m = re.search(r"http-equiv=\"refresh\" content=\"0;url='([^']+)'", label)
out.append(f"label_page bytes {len(label)} meta_refresh_to {m.group(1) if m else None}")

# Seeded sample of 30 NDCs priced in the newest weekly file: identity, price and unit as parsed.
random.seed(20261205)
sample = random.sample(sorted(cur), 30)
out.append("sample (seed 20261205): ndc package_5_4_2 nadac_per_unit pricing_unit class otc effective as_of")
ok = 0
for n in sample:
    ao, eff, price, unit, cls, otc, desc = cur[n]
    pkg = f"{n[0:5]}-{n[5:9]}-{n[9:11]}"
    good = NDC_RE.match(n) and price > 0 and unit in ("EA", "ML", "GM") and cls in ("B", "G", "B-ANDA") and otc in ("Y", "N")
    ok += bool(good)
    out.append(f"{n} {pkg} {price} {unit} {cls} {otc} {eff} {ao}")
out.append(f"sample_rows_fully_typed {ok}/30")
print("\n".join(out))
