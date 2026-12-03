#!/usr/bin/env python3
"""Round 38 (2026-12-03): fda-device-510k-pma-clearances, the free-text member's extraction hit rates.

Acquisition only (not replayed from the archive): fetches the 510(k) summary PDF of each of the 30 seeded sample
clearances listed in results/k510_assess.txt from accessdata.fda.gov, converts it with pdftotext -layout, and
measures deterministic extraction of: the clearance's own K-number, predicate K/DEN numbers other than itself,
the 'Indications for Use' statement, the product code the record carries, and a regulation number (21 CFR 8xx.nnnn).
Writes results/k510_pdf_measure.json. PDFs are kept only in SCOUT_CACHE and never committed (rights record: do not
republish summary PDFs). Stdlib plus the pdftotext binary.
"""
import json, os, re, subprocess, sys, tempfile, urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import scoutlib as s

rows = []
for line in open(os.path.join(os.path.dirname(HERE), "results", "k510_assess.txt"), encoding="utf-8"):
    m = re.match(r"^(K\d{6})\t(\S+)\t(\S+)\t", line)
    if m:
        rows.append(m.groups())
assert len(rows) == 30, len(rows)

KN = re.compile(r"\b(?:K|DEN)\s?\d{6}\b")
REG = re.compile(r"\b8\d\d\.\d{3,4}\b")
out = {"run_date": "2026-12-03", "sample": len(rows), "per_pdf": [], "hits": {}}
hits = {"pdf_fetched": 0, "text_extracted": 0, "own_k_number": 0, "predicate_number": 0, "indications_for_use": 0,
        "product_code": 0, "regulation_number": 0}
for k, date, pc in rows:
    yy = int(k[1:3])
    url = f"https://www.accessdata.fda.gov/cdrh_docs/pdf{yy}/{k}.pdf"
    rec = {"k_number": k, "decision_date": date, "url": url}
    try:
        body = s.get(f"k510_{k}.pdf", url, timeout=120)
    except urllib.error.HTTPError as e:
        rec["http_status"] = e.code
        out["per_pdf"].append(rec)
        continue
    rec["bytes"] = len(body)
    if not body.startswith(b"%PDF"):
        rec["not_pdf"] = True
        out["per_pdf"].append(rec)
        continue
    hits["pdf_fetched"] += 1
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(body)
        f.flush()
        text = subprocess.run(["pdftotext", "-layout", f.name, "-"], capture_output=True, text=True).stdout
    flat = re.sub(r"\s+", " ", text)
    rec["characters"] = len(flat)
    if len(flat) < 200:
        rec["image_only"] = True
        out["per_pdf"].append(rec)
        continue
    hits["text_extracted"] += 1
    nums = {re.sub(r"\s", "", n) for n in KN.findall(flat)}
    rec["own_k_number"] = k in nums
    rec["predicates"] = sorted(n for n in nums if n != k)
    rec["indications_for_use"] = bool(re.search(r"indications?\s+for\s+use", flat, re.I))
    rec["product_code"] = bool(re.search(rf"\b{pc}\b", flat))
    rec["regulation_numbers"] = sorted(set(REG.findall(flat)))
    hits["own_k_number"] += rec["own_k_number"]
    hits["predicate_number"] += bool(rec["predicates"])
    hits["indications_for_use"] += rec["indications_for_use"]
    hits["product_code"] += rec["product_code"]
    hits["regulation_number"] += bool(rec["regulation_numbers"])
    out["per_pdf"].append(rec)
out["hits"] = hits
out["fetched"] = s.FETCHED
out["requests"] = {"made_this_run": s.REQUESTS, "bodies_reused_from_same_day_cache": len(s.REUSED)}
json.dump(out, open(os.path.join(os.path.dirname(HERE), "results", "k510_pdf_measure.json"), "w"), indent=1, sort_keys=True)
print(json.dumps(hits, indent=1))
