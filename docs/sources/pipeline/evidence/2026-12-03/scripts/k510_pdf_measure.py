#!/usr/bin/env python3
"""Round 38 (2026-12-03): fda-device-510k-pma-clearances, the free-text member's extraction hit rates.

Replayed from the round archive (run from its extraction root): reads the 30 sampled summary PDFs under
fda-device-510k-pma-clearances/summary-pdfs/ (fetched by k510_pdf_fetch.py) and the 510(k) partition, converts each PDF
with pdftotext -layout, and measures deterministic extraction of: the clearance's own K-number, predicate K/DEN
numbers other than itself (and whether each resolves to an earlier 510(k) in the partition), the 'Indications for
Use' statement, the product code the record carries, and a regulation number (21 CFR 8xx.nnnn). Prints a
deterministic JSON report to stdout (results/k510_pdf_measure.json). Stdlib plus the pdftotext binary.
"""
import io, json, os, re, subprocess, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
rows = [m.groups() for m in (re.match(r"^(K\d{6})\t(\S+)\t(\S+)\t", ln) for ln in open(os.path.join(os.path.dirname(HERE), "results", "k510_assess.txt"), encoding="utf-8")) if m]
assert len(rows) == 30, len(rows)
with open(os.path.join("fda-device-510k-pma-clearances", "device-510k.json.zip"), "rb") as f:
    z = zipfile.ZipFile(io.BytesIO(f.read()))
k510 = {r["k_number"]: r for r in json.loads(z.read(z.namelist()[0]))["results"]}

KN = re.compile(r"\b(?:K|DEN)\s?\d{6}\b")
REG = re.compile(r"\b8\d\d\.\d{3,4}\b")
hits = {"pdf_present": 0, "text_extracted": 0, "own_k_number": 0, "predicate_number": 0, "indications_for_use": 0,
        "product_code": 0, "regulation_number": 0}
per, predicates, resolved, earlier = [], 0, 0, 0
for k, date, pc in rows:
    path = os.path.join("fda-device-510k-pma-clearances", "summary-pdfs", f"{k}.pdf")
    rec = {"k_number": k, "decision_date": date}
    if not os.path.exists(path):
        per.append(rec)
        continue
    hits["pdf_present"] += 1
    text = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, text=True).stdout
    flat = re.sub(r"\s+", " ", text)
    rec["characters"] = len(flat)
    if len(flat) < 200:
        per.append(rec)
        continue
    hits["text_extracted"] += 1
    nums = {re.sub(r"\s", "", n) for n in KN.findall(flat)}
    rec["own_k_number"] = k in nums
    rec["predicates"] = sorted(n for n in nums if n != k)
    rec["indications_for_use"] = bool(re.search(r"indications?\s+for\s+use", flat, re.I))
    rec["product_code"] = bool(re.search(rf"\b{pc}\b", flat))
    rec["regulation_numbers"] = sorted(set(REG.findall(flat)))
    for n in rec["predicates"]:
        predicates += 1
        if n in k510:
            resolved += 1
            earlier += (k510[n].get("decision_date") or "") < date
    hits["own_k_number"] += rec["own_k_number"]
    hits["predicate_number"] += bool(rec["predicates"])
    hits["indications_for_use"] += rec["indications_for_use"]
    hits["product_code"] += rec["product_code"]
    hits["regulation_number"] += bool(rec["regulation_numbers"])
    per.append(rec)
print(json.dumps({"sample": len(rows), "hits": hits, "predicate_numbers": predicates, "predicates_resolving": resolved,
                  "predicates_decided_earlier": earlier, "per_pdf": per}, indent=1, sort_keys=True))
