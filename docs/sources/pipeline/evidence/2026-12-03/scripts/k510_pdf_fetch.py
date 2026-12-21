#!/usr/bin/env python3
"""Round 38 (2026-12-03): acquisition only. Fetches the 510(k) summary PDF of each of the 30 seeded sample clearances
listed in results/k510_assess.txt from accessdata.fda.gov (declared User-Agent, one request at a time) into
$SCOUT_CACHE as k510_<K>.pdf, and prints each URL, byte count and SHA-256. The PDFs are stored privately in the
round's R2 archive (the rights record allows STORE and CACHE; it forbids republishing them), and
k510_pdf_measure.py is replayed from that archive.
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import scoutlib as s

ks = [m.group(1) for m in (re.match(r"^(K\d{6})\t", ln) for ln in open(os.path.join(os.path.dirname(HERE), "results", "k510_assess.txt"), encoding="utf-8")) if m]
assert len(ks) == 30, len(ks)
for k in ks:
    s.get(f"k510_{k}.pdf", f"https://www.accessdata.fda.gov/cdrh_docs/pdf{int(k[1:3])}/{k}.pdf", timeout=120)
print(json.dumps(s.FETCHED, indent=1, sort_keys=True))
