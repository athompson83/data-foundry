#!/usr/bin/env python3
"""Round 41 (2026-12-12): replayable assessment of federal-register-obligations over its R2 archive
(research/pipeline/snapshots/federal-register-obligations/2026-11-29/snapshot.tar.gz, 395 files: 394 monthly
Federal Register RULE metadata files 1994-01 to 2026-10, the GovInfo public-domain notice and manifest.json).

Run from the directory the archive was extracted into (replay.sh does this). Reads only the archived files, makes
no network request, and prints deterministic JSON to stdout (results/fr_assess.json).

Measures: rules per year, date range, field coverage, and deterministic extraction from the `dates` and `abstract`
text of effective dates (checked against the API's `effective_on`), compliance dates, comment deadlines of direct
final rules, temporary-rule end dates, and delay/stay/postponement actions with the FR citations they amend.
A seeded sample of 30 rules (10 random, 10 with a compliance clause, 10 with a delay/stay action) is printed in
full for the hand check.
"""
import collections, glob, hashlib, html, json, random, re

D = "federal-register-obligations"

with open("federal-register-obligations/manifest.json", "rb") as f:
    manifest = json.loads(f.read())
with open("federal-register-obligations/govinfo-public-domain-notice.html", "rb") as f:
    notice = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", f.read().decode("utf-8", "replace"))))

files = sorted(glob.glob("federal-register-obligations/fr-rules-*.json"))
rows, empty_months, months, truncated = [], [], 0, []
for path in files:
    with open(path, "rb") as f:
        doc = json.loads(f.read())
    months += 1
    got = doc.get("results") or []
    if not got:
        empty_months.append(path[-12:-5])
    if doc.get("count", 0) != len(got):
        truncated.append(path[-12:-5])
    rows.extend(got)

MONTH = (r"(January|February|March|April|May|June|July|August|September|October|November|December|"
         r"Jan\.|Feb\.|Mar\.|Apr\.|Jun\.|Jul\.|Aug\.|Sept\.|Sep\.|Oct\.|Nov\.|Dec\.)")
DATE = re.compile(MONTH + r"\s+(\d{1,2}),?\s+(\d{4})")
MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
SENT = re.compile(r"(?<!\bU\.S)(?<!\bNo)(?<!\bJan)(?<!\bFeb)(?<!\bMar)(?<!\bApr)(?<!\bJun)(?<!\bJul)(?<!\bAug)"
                  r"(?<!\bSept)(?<!\bSep)(?<!\bOct)(?<!\bNov)(?<!\bDec)(?<!\be\.g)(?<!\bi\.e)(?<!\bp\.m)(?<!\ba\.m)"
                  r"(?<=[.;])\s+(?=[A-Z(])")
FRCITE = re.compile(r"\b(\d{1,3}) FR (\d{1,6})\b")
COMPLY = re.compile(r"complian|\bcomply\b", re.I)
EFFECT = re.compile(r"\beffective\b|\beffectiveness\b", re.I)
COMMENT = re.compile(r"comments?\b[^.]{0,80}\b(received|postmarked|submitted|due)|adverse comment", re.I)
CONDITIONAL = re.compile(r"^\s*(If|In the event|Should|Unless)\b", re.I)
ACTION_TITLE = re.compile(r"\b(delay|postponement|stay|suspension|extension|deferral)s?\s+of\s+(the\s+)?(certain\s+)?"
                          r"([a-z-]+\s+){0,3}(effective|compliance|applicability|implementation)", re.I)
ACTION_TITLE_START = re.compile(r"^(partial\s+|temporary\s+|administrative\s+|further\s+)*(delay|postponement|stay)\b", re.I)
ACTION_TEXT = [
    re.compile(r"(effective|compliance|applicability|implementation)\s+dates?\b[^.;]{0,160}?\b(is|are|has been|have been|"
               r"was|were|will be|is being|are being)\s+(further\s+|hereby\s+|temporarily\s+)?"
               r"(delayed|postponed|stayed|extended|deferred|suspended)", re.I),
    re.compile(r"\b(delays?|delaying|postpones?|postponing|stays?|staying|extends?|extending|defers?|deferring)\s+(the\s+)?"
               r"([a-z-]+\s+){0,3}(effective|compliance|applicability|implementation)\s+dates?", re.I),
]
ACTION_KIND = re.compile(r"delay|postpon|stay|extend|extension|defer|suspend|suspension", re.I)


def iso(m):
    return f"{int(m.group(3)):04d}-{MONTHS[m.group(1)[:3].lower()]:02d}-{int(m.group(2)):02d}"


def sentences(text):
    return [s for s in SENT.split(text or "") if s.strip()]


def extract(r):
    dates_text = r.get("dates") or ""
    abstract = r.get("abstract") or ""
    out = {"effective": None, "effective_until": None, "compliance": [], "compliance_without_date": False,
           "comment_deadline": None, "action": None, "action_cites": []}
    for s in sentences(dates_text):
        ds = list(DATE.finditer(s))
        if EFFECT.search(s) and ds and out["effective"] is None and not CONDITIONAL.search(s):
            first = ds[0]
            out["effective"] = iso(first)
            m = re.search(r"\b(through|until|to)\s*$", s[first.end():ds[1].start()]) if len(ds) > 1 else None
            if m:
                out["effective_until"] = iso(ds[1])
        if COMPLY.search(s):
            at = COMPLY.search(s).start()
            later = [iso(d) for d in ds if d.start() > at or not EFFECT.search(s[:d.start()])]
            if later:
                out["compliance"].extend(x for x in later if x not in out["compliance"])
            else:
                out["compliance_without_date"] = True
        if COMMENT.search(s) and ds and out["comment_deadline"] is None:
            at = COMMENT.search(s).start()
            after = [d for d in ds if d.start() > at]
            if after:
                out["comment_deadline"] = iso(after[0])
    texts = [r.get("title") or ""] + [s for s in sentences(dates_text) + sentences(abstract) if not CONDITIONAL.search(s)]
    hit = None
    if ACTION_TITLE.search(texts[0]) or ACTION_TITLE_START.search(texts[0]):
        hit = texts[0]
    else:
        for s in texts[1:]:
            if any(p.search(s) for p in ACTION_TEXT):
                hit = s
                break
    if hit:
        kind = ACTION_KIND.search(hit).group(0).lower()
        out["action"] = {"delay": "delay", "postpon": "postponement", "stay": "stay", "extend": "extension",
                         "extension": "extension", "defer": "deferral", "suspend": "suspension",
                         "suspension": "suspension"}[kind]
        out["action_cites"] = sorted({f"{a} FR {b}" for a, b in FRCITE.findall(dates_text + " " + abstract)})
    return out


res = {"source": D}
res["archive_files"] = {"listed_in_manifest": len(manifest["files"]), "monthly_rule_files": months,
                        "months_with_no_rules": empty_months, "months_where_count_exceeds_rows": truncated}
QUOTE = "Copyright protection under this title is not available for any work of the United States Government"
res["terms_quote_in_archived_govinfo_notice"] = QUOTE in notice
res["rules"] = len(rows)
res["distinct_document_numbers"] = len({r["document_number"] for r in rows})
dupes = collections.Counter(r["document_number"] for r in rows)
res["document_numbers_in_two_months"] = sorted(k for k, v in dupes.items() if v > 1)
pubs = sorted(r["publication_date"] for r in rows)
res["publication_date_range"] = [pubs[0], pubs[-1]]
res["rules_per_year"] = dict(sorted(collections.Counter(p[:4] for p in pubs).items()))
res["types"] = dict(collections.Counter(r["type"] for r in rows))

def present(k):
    return sum(1 for r in rows if r.get(k) not in (None, "", []))
res["field_coverage"] = {k: present(k) for k in ["document_number", "title", "citation", "agency_names", "cfr_references",
                         "abstract", "dates", "effective_on", "docket_ids", "regulation_id_numbers", "full_text_xml_url",
                         "correction_of", "html_url"]}
res["cfr_references_with_title_and_part"] = sum(1 for r in rows if any(c.get("title") and c.get("part") for c in r.get("cfr_references") or []))
recent = [r for r in rows if r["publication_date"] >= "2025-10-01"]
res["last_12_months_2025_10_to_2026_09"] = {"rules": sum(1 for r in recent if r["publication_date"] < "2026-10-01"),
                                            "rules_2026_10": sum(1 for r in recent if r["publication_date"] >= "2026-10-01")}

ex = {r["document_number"] + "|" + r["publication_date"]: extract(r) for r in rows}
with_dates = [r for r in rows if r.get("dates")]
eff = [(r, ex[r["document_number"] + "|" + r["publication_date"]]) for r in with_dates]
eff_found = [(r, e) for r, e in eff if e["effective"]]
both = [(r, e) for r, e in eff_found if r.get("effective_on")]
citations = {r.get("citation") for r in rows if r.get("citation")}
actions = [(r, e) for r, e in eff if e["action"]] + [(r, ex[r["document_number"] + "|" + r["publication_date"]]) for r in rows
           if not r.get("dates") and ex[r["document_number"] + "|" + r["publication_date"]]["action"]]
cites = [c for _, e in actions for c in e["action_cites"]]
res["extraction_all_rules"] = {
    "rules_with_dates_text": len(with_dates),
    "effective_date_found_in_dates_text": len(eff_found),
    "effective_date_found_and_api_effective_on_present": len(both),
    "effective_date_equals_api_effective_on": sum(1 for r, e in both if e["effective"] == r["effective_on"]),
    "api_effective_on_absent_but_found_in_text": sum(1 for r, e in eff_found if not r.get("effective_on")),
    "temporary_rule_end_date": sum(1 for _, e in eff if e["effective_until"]),
    "compliance_clause": sum(1 for _, e in eff if e["compliance"] or e["compliance_without_date"]),
    "compliance_date_found": sum(1 for _, e in eff if e["compliance"]),
    "compliance_date_after_effective_date": sum(1 for _, e in eff if e["compliance"] and e["effective"] and max(e["compliance"]) > e["effective"]),
    "compliance_clause_without_date": sum(1 for _, e in eff if e["compliance_without_date"] and not e["compliance"]),
    "comment_deadline_direct_final": sum(1 for _, e in eff if e["comment_deadline"]),
    "delay_stay_action": len(actions),
    "delay_stay_action_by_kind": dict(sorted(collections.Counter(e["action"] for _, e in actions).items())),
    "delay_stay_action_by_decade": dict(sorted(collections.Counter(r["publication_date"][:3] + "0s" for r, _ in actions).items())),
    "delay_stay_action_citing_fr": sum(1 for _, e in actions if e["action_cites"]),
    "delay_stay_cited_fr_citations": len(cites),
    "delay_stay_cited_fr_citation_equals_an_archived_rule_citation": sum(1 for c in cites if c in citations),
}

random.seed(20261212)
pool_any = sorted((r for r in with_dates), key=lambda r: (r["publication_date"], r["document_number"]))
pool_comply = [r for r in pool_any if ex[r["document_number"] + "|" + r["publication_date"]]["compliance"] or ex[r["document_number"] + "|" + r["publication_date"]]["compliance_without_date"]]
pool_action = [r for r in pool_any if ex[r["document_number"] + "|" + r["publication_date"]]["action"]]
picked = []
for label, pool in (("random", pool_any), ("compliance", pool_comply), ("action", pool_action)):
    chosen = [r for r in random.sample(pool, 14) if r not in picked][:10]
    picked.extend(chosen)
    for r in chosen:
        r["_stratum"] = label
res["sample"] = [{"stratum": r["_stratum"], "document_number": r["document_number"], "publication_date": r["publication_date"],
                  "citation": r.get("citation"), "title": r.get("title"), "effective_on": r.get("effective_on"),
                  "dates": r.get("dates"), "abstract_sha256": hashlib.sha256((r.get("abstract") or "").encode()).hexdigest()[:16],
                  "extracted": ex[r["document_number"] + "|" + r["publication_date"]]} for r in picked]
print(json.dumps(res, indent=1, ensure_ascii=False, sort_keys=False))
