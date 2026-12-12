#!/usr/bin/env python3
"""Round 38 (2026-12-03): replayable assessment of fda-device-510k-pma-clearances over its R2 archive
(research/pipeline/snapshots/fda-device-510k-pma-clearances/2026-11-29/snapshot.tar.gz).

Run from the directory the archive was extracted into (replay.sh does this). Reads only the archived files,
makes no network request, and prints a deterministic report to stdout (results/k510_assess.txt).
Contact names, addresses and telephone numbers are counted, never printed.
"""
import collections, html, io, json, random, re, zipfile

D = "fda-device-510k-pma-clearances"


def load(path):
    with open(path, "rb") as f:
        z = zipfile.ZipFile(io.BytesIO(f.read()))
    doc = json.loads(z.read(z.namelist()[0]))
    return doc["meta"], doc["results"]


k_meta, k510 = load("fda-device-510k-pma-clearances/device-510k.json.zip")
p_meta, pma = load("fda-device-510k-pma-clearances/device-pma.json.zip")
c_meta, cls = load("fda-device-510k-pma-clearances/device-classification.json.zip")
with open("fda-device-510k-pma-clearances/openfda-terms.html", "rb") as f:
    terms = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", f.read().decode("utf-8", "replace"))))
with open("fda-device-510k-pma-clearances/download.json", "rb") as f:
    dl = json.loads(f.read())

out = []
p = out.append
p("# fda-device-510k-pma-clearances, archived 2026-11-29")
p(f"openFDA last_updated: 510k {k_meta['last_updated']}, pma {p_meta['last_updated']}, classification {c_meta['last_updated']}")
p(f"download.json export_date: 510k {dl['results']['device']['510k']['export_date']}, pma {dl['results']['device']['pma']['export_date']}, classification {dl['results']['device']['classification']['export_date']}")

QUOTE = ("Unless otherwise noted, the content, data, documentation, code, and related materials on openFDA is public domain "
         "and made available with a Creative Commons CC0 1.0 Universal dedication.")
p(f"terms quote present in archived open.fda.gov/terms page: {QUOTE in terms}")

# 510(k)
ks = [r["k_number"] for r in k510]
dates = sorted(r.get("decision_date") or "" for r in k510)
p("")
p("## 510(k) / De Novo")
p(f"records {len(k510)}, distinct k_number {len(set(ks))}, meta total {k_meta['results']['total']}")
p(f"k_number prefix: {dict(sorted(collections.Counter(k[:1] for k in ks).items()))}")
KSHAPE = re.compile(r"[KD]\d{6}")
p(f"k_number shape [KD] + 6 digits: {sum(1 for k in ks if KSHAPE.fullmatch(k))}")
p(f"decision_date oldest {next(d for d in dates if d)}, newest {dates[-1]}; decided in 2026: {sum(1 for d in dates if d.startswith('2026'))}")
p(f"statement_or_summary: {dict(sorted(collections.Counter(r.get('statement_or_summary') or '(empty)' for r in k510).items()))}")
p(f"decision_code top 6: {collections.Counter(r.get('decision_code') for r in k510).most_common(6)}")
p(f"clearance_type: {collections.Counter(r.get('clearance_type') for r in k510).most_common(5)}")
p(f"third_party_flag Y: {sum(1 for r in k510 if r.get('third_party_flag') == 'Y')}; expedited_review_flag Y: {sum(1 for r in k510 if r.get('expedited_review_flag') == 'Y')}")
codes = {r["product_code"] for r in cls}
with_pc = [r for r in k510 if r.get("product_code")]
p(f"product_code present {len(with_pc)}; resolves to a classification product_code {sum(1 for r in with_pc if r['product_code'] in codes)}")
p(f"openfda.device_class present {sum(1 for r in k510 if (r.get('openfda') or {}).get('device_class'))}; openfda.regulation_number present {sum(1 for r in k510 if (r.get('openfda') or {}).get('regulation_number'))}")
p(f"personal-data fields non-empty (excluded from redistribution): contact {sum(1 for r in k510 if r.get('contact'))}, address_1 {sum(1 for r in k510 if r.get('address_1'))}")
p(f"distinct applicants {len({(r.get('applicant') or '').strip().upper() for r in k510})}")

# PMA
pn = [r["pma_number"] for r in pma]
orig = [r for r in pma if not (r.get("supplement_number") or "").strip()]
pd = sorted(r.get("decision_date") or "" for r in pma)
p("")
p("## PMA")
p(f"records {len(pma)}, distinct pma_number {len(set(pn))}, originals (no supplement_number) {len(orig)}, supplements {len(pma) - len(orig)}")
PSHAPE = re.compile(r"[PHN]\d{6}")
p(f"pma_number shape [PHN] + 6 digits: {sum(1 for x in pn if PSHAPE.fullmatch(x))}; prefix {dict(sorted(collections.Counter(x[:1] for x in pn).items()))}")
p(f"decision_date oldest {next(d for d in pd if d)}, newest {pd[-1]}")
p(f"supplement_type top 5: {collections.Counter(r.get('supplement_type') for r in pma).most_common(5)}")
p(f"product_code resolves {sum(1 for r in pma if r.get('product_code') in codes)} of {sum(1 for r in pma if r.get('product_code'))}")

# Free text inside the archive: the PMA approval-order statement and the classification definition
ao = [r.get("ao_statement") or "" for r in pma]
ao_ne = [t for t in ao if t.strip()]
KN = re.compile(r"\b[KD]\d{6}\b")
PN = re.compile(r"\b[PH]\d{6}(?:/S\d{3})?\b")
p("")
p("## Free text in the archive")
p(f"PMA ao_statement non-empty {len(ao_ne)} of {len(ao)}, characters {sum(len(t) for t in ao_ne)}")
p(f"ao_statement opening 'Approval for' {sum(1 for t in ao_ne if t.strip().lower().startswith('approval for'))}")
p(f"ao_statement citing a 510(k)/De Novo number {sum(1 for t in ao_ne if KN.search(t))}; citing a PMA number {sum(1 for t in ao_ne if PN.search(t))}")
cited_k = [m for t in ao_ne for m in KN.findall(t)]
kset = set(ks)
p(f"K/D numbers cited in ao_statement {len(cited_k)}, resolving to a 510(k) record {sum(1 for k in cited_k if k in kset)}")
defs = [r.get("definition") or "" for r in cls]
p(f"classification records {len(cls)}, distinct product_code {len(codes)}, with definition text {sum(1 for t in defs if t.strip())}")
p(f"device_class: {dict(sorted(collections.Counter(r.get('device_class') for r in cls).items()))}")
p(f"regulation_number present {sum(1 for r in cls if r.get('regulation_number'))}; implant_flag Y {sum(1 for r in cls if r.get('implant_flag') == 'Y')}; life_sustain_support_flag Y {sum(1 for r in cls if r.get('life_sustain_support_flag') == 'Y')}")

# Seeded sample: 30 510(k) clearances decided 2015 or later that filed a Summary (their summary PDF is public)
random.seed(20261203)
pool = sorted(r["k_number"] for r in k510 if r.get("statement_or_summary") == "Summary" and (r.get("decision_date") or "") >= "2015-01-01" and r["k_number"].startswith("K"))
sample = sorted(random.sample(pool, 30))
by = {r["k_number"]: r for r in k510}
p("")
p(f"## Seeded sample (seed 20261203): 30 of {len(pool)} Summary clearances decided 2015-01-01 or later")
for k in sample:
    r = by[k]
    p(f"{k}\t{r.get('decision_date')}\t{r.get('product_code')}\t{r.get('decision_code')}\t{r['product_code'] in codes}")
print("\n".join(out))
