"""Round 45 (2026-12-21) scout: patent-office-appeal-decisions (decisions of patent office appeal and trial boards).
Stdlib only; PDF text uses the system `pdftotext` through subprocess.

Run from this directory: SCOUT_CACHE=<dir> python3 ptab_measure.py  -> ptab_measure.json

Members measured live:
  1. USPTO PTAB precedential and informative decisions page (uspto.gov, prose list items under statutory topic
     headings, each linking the decision PDF); the AIA trial PDFs and a stride sample of ex parte appeal PDFs are read.
  2. Federal Circuit opinions and orders table (cafc.uscourts.gov wpDataTables endpoint the public page itself calls,
     filtered to Origin = PTO); opinions of candidate PTAB pairs are read for the cited PTAB case number.
  3. German Federal Patent Court (BPatG) decisions on rechtsprechung-im-internet.de (BMJ / Federal Office of Justice):
     the rii-toc.xml table of contents and one XML zip per decision for a stride sample of nullity cases on European
     patents (Aktenzeichen "Ni ... (EP)").
  4. PubChem patent records (NCBI; Google Patents Research Data, CC BY 4.0) as the free patent-family linking member:
     US patents named in PTAB decisions and EP patents named in BPatG decisions.
Status checks and terms: USPTO Open Data Portal PTAB API (key), EPO Boards of Appeal website and bulk data set,
EPO Register and OPS, UK IPO decision search (CAPTCHA), Unified Patent Court, CourtListener API.
Personal names (inventors in ex parte captions, judges, interference parties) are not extracted into the output.
"""
import html, json, re, shutil, subprocess, time, urllib.error, urllib.parse, urllib.request, zipfile, io
from collections import Counter

import scoutlib
from scoutlib import get, try_get, status, write
import termslib

out = {"round": "2026-12-21", "dataset": "patent-office-appeal-decisions"}
UA = scoutlib.UA


def text(markup):
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", markup, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()


def pdftext(body):
    if not shutil.which("pdftotext"):
        return ""
    p = subprocess.run(["pdftotext", "-layout", "-", "-"], input=body, capture_output=True, timeout=120)
    return p.stdout.decode("utf-8", "replace")


def safe(s):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s)[:120]


def get_retry(name, url, tries=4, pause=15):
    """rechtsprechung-im-internet.de resets some connections mid-exchange; retry a transient reset a few times."""
    last = None
    for i in range(tries):
        try:
            return get(name, url, timeout=120), None
        except urllib.error.HTTPError as e:
            return None, f"HTTP {e.code}"
        except Exception as e:  # connection reset / timeout: transient, not a block
            last = type(e).__name__
            time.sleep(pause)
    return None, last


# ---------------------------------------------------------------- 1. USPTO PTAB precedential / informative decisions
PTAB_PAGE = "https://www.uspto.gov/patents/ptab/precedential-informative-decisions"
page = get("ptab_prec_page.html", PTAB_PAGE).decode("utf-8", "replace")
clean = re.sub(r"<script.*?</script>|<style.*?</style>", "", page, flags=re.S)
# walk headings and list items in document order so each item keeps its topic (statutory section) and designation
tokens = re.finditer(r"<(h[2-5]|summary)[^>]*>(.*?)</\1>|<li[^>]*>(.*?)</li>", clean, flags=re.S)
topic, desig, items = None, None, {}
for m in tokens:
    if m.group(1):
        h = text(m.group(2))
        if h in ("Precedential", "Informative"):
            desig = h
        else:
            topic = h
        continue
    li = m.group(3)
    a = re.search(r'href="([^"]+\.pdf)"', li, flags=re.I)
    if not a:
        continue
    url = urllib.parse.urljoin("https://www.uspto.gov/", html.unescape(a.group(1)))
    t = text(li)
    rec = items.setdefault(url, {"url": url, "text": t, "topics": [], "designations": []})
    if topic and topic not in rec["topics"]:
        rec["topics"].append(topic)
    if desig and desig not in rec["designations"]:
        rec["designations"].append(desig)

PROC = re.compile(r"\b(IPR|PGR|CBM|DER)(\d{4})-(\d{5})\b")


def kind(t):
    if PROC.search(t):
        return PROC.search(t).group(1)
    if re.match(r"(?i)ex parte", t):
        return "EX_PARTE"
    if re.search(r"\bInt\. \d", t):
        return "INTERFERENCE"
    return "OTHER"


MONTHS = {m: i for i, m in enumerate("January February March April May June July August September October November December".split(), 1)}


def first_date(t):
    m = re.search(r"\((%s) (\d{1,2}), (\d{4})\)" % "|".join(MONTHS), t)
    return f"{m.group(3)}-{MONTHS[m.group(1)]:02d}-{int(m.group(2)):02d}" if m else None


ptab = []
for url, rec in items.items():
    t = rec["text"]
    k = kind(t)
    parties = None
    if k in ("IPR", "PGR", "CBM", "DER"):
        pm = re.match(r"(.+?) v\. (.+?), (?:Case )?(?:IPR|PGR|CBM|DER)\d", t)
        parties = [pm.group(1), pm.group(2)] if pm else None
    ptab.append({"url": url, "kind": k, "proceedings": ["%s%s-%s" % g for g in PROC.findall(t)],
                 "appeal_no": (re.search(r"\b(\d{4}-\d{4,6})\b", t).group(1) if k == "EX_PARTE" and re.search(r"\b(\d{4}-\d{4,6})\b", t) else None),
                 "decision_date": first_date(t), "designations": rec["designations"], "topics": rec["topics"],
                 "dedesignated": "de-designated" in t.lower(), "parties": parties,
                 "topic_note": (re.search(r"\[([^\]]+)\]\s*$", t).group(1) if re.search(r"\[([^\]]+)\]\s*$", t) else None)})
ptab.sort(key=lambda r: (r["decision_date"] or "", r["url"]))
kinds = Counter(r["kind"] for r in ptab)
topic_counts = Counter(tp for r in ptab for tp in r["topics"])
out["uspto_ptab_list"] = {
    "url": PTAB_PAGE, "list_items_with_pdf": sum(1 for _ in re.finditer(r"<li[^>]*>(?:(?!</li>).)*?\.pdf", clean, flags=re.S | re.I)),
    "distinct_decision_pdfs": len(ptab), "by_kind": dict(kinds),
    "designations": dict(Counter(d for r in ptab for d in r["designations"])),
    "dedesignated": sum(r["dedesignated"] for r in ptab),
    "with_decision_date": sum(1 for r in ptab if r["decision_date"]),
    "decision_date_range": [min(r["decision_date"] for r in ptab if r["decision_date"]), max(r["decision_date"] for r in ptab if r["decision_date"])],
    "topics_top": topic_counts.most_common(25),
    "statutory_topic_items": {s: sum(1 for r in ptab if any(s in tp for tp in r["topics"])) for s in ["§ 101", "§ 102", "§ 103", "§ 112", "§ 251", "§ 171"]},
}

# Read the decision PDFs: every AIA trial decision, plus a stride sample of 20 ex parte appeals.
trials = [r for r in ptab if r["kind"] in ("IPR", "PGR", "CBM", "DER")]
exparte = [r for r in ptab if r["kind"] == "EX_PARTE"]
step = max(1, len(exparte) // 20)
ex_sample = exparte[::step][:20]
PAT = re.compile(r"\bPatent (?:No\. )?((?:RE|D)?\d{1,2},\d{3},\d{3}|RE\d{2},\d{3}|D\d{3},\d{3}) ?(B1|B2|E|S1|S)?\b")
APP = re.compile(r"\bApplication (?:No\. )?(\d{2}/\d{3},\d{3})\b")
STAT = re.compile(r"35 U\.\s?S\.\s?C\.\s?§§?\s?(101|102|103|112|251|171|161)\b")
OUTCOME = [
    ("all_challenged_claims_unpatentable", r"(?:has|have) (?:shown|demonstrated|proven)[^.]{0,120}?(?:all )?(?:of )?(?:the )?challenged claims[^.]{0,60}unpatentable"),
    ("not_shown_unpatentable", r"(?:has|have) not (?:shown|demonstrated|proven)[^.]{0,160}unpatentable"),
    ("some_claims_unpatentable", r"claims? [0-9][0-9, –\-and]*(?:of the ’\d{3} patent )?(?:are|is|have been shown to be) unpatentable"),
    ("institution_denied", r"(?i)(?:petition is denied|deny(?:ing)? institution|institution (?:of inter partes review )?is denied|DENIED)"),
    ("institution_granted", r"(?i)(?:inter partes review is instituted|we institute|institution is granted|GRANTED)"),
    ("affirmed", r"(?i)\bwe affirm\b|\bis affirmed\b|\bAFFIRMED\b"),
    ("reversed", r"(?i)\bwe reverse\b|\bis reversed\b|\bREVERSED\b"),
]
DTYPE = [("final_written_decision", r"FINAL WRITTEN DECISION"), ("institution_decision", r"(?i)Decision\s+(?:Granting|Denying)\s+Institution|DECISION\s+Denying|DECISION\s+Granting"),
         ("decision_on_appeal", r"DECISION ON APPEAL"), ("director_review", r"(?i)Director Review"), ("rehearing", r"(?i)Rehearing"),
         ("precedential_opinion_panel", r"(?i)Precedential Opinion Panel")]
pdfs = []
for r in trials + ex_sample:
    body, err = try_get("ptab_pdf_" + safe(r["url"].rsplit("/", 1)[-1]), r["url"], timeout=120)
    rec = {"url": r["url"], "kind": r["kind"], "proceedings": r["proceedings"], "error": err}
    if body:
        t = pdftext(body)
        head = t[:6000]
        rec.update({
            "bytes": len(body), "chars": len(t),
            "patents": sorted({(m.group(1).replace(",", ""), m.group(2) or "") for m in PAT.finditer(head)}),
            "applications": sorted(set(APP.findall(head))),
            "statutes": sorted(set(STAT.findall(t))),
            "decision_types": [k for k, p in DTYPE if re.search(p, head)],
            "outcomes": [k for k, p in OUTCOME if re.search(p, t[-15000:])],
            "claims_phrase": bool(re.search(r"\bclaims? \d+(?:[–\-, ]+(?:and )?\d+)*", t)),
            "case_in_caption": sorted(set("%s%s-%s" % g for g in PROC.findall(head))),
            "appeal_in_caption": sorted(set(re.findall(r"\bAppeal (?:No\. )?(\d{4}-\d{4,6})\b", head))),
        })
    pdfs.append(rec)
ok = [p for p in pdfs if p.get("chars")]
tri = [p for p in ok if p["kind"] != "EX_PARTE"]
exo = [p for p in ok if p["kind"] == "EX_PARTE"]
out["uspto_ptab_pdfs"] = {
    "fetched": len(pdfs), "with_text": len(ok), "errors": Counter(p["error"] for p in pdfs if p["error"]),
    "aia_trial": {"read": len(tri), "with_patent_number": sum(1 for p in tri if p["patents"]),
                  "with_case_number_in_caption": sum(1 for p in tri if p["case_in_caption"]),
                  "with_statute": sum(1 for p in tri if p["statutes"]), "statutes": dict(Counter(s for p in tri for s in p["statutes"])),
                  "decision_types": dict(Counter(d for p in tri for d in p["decision_types"])),
                  "outcomes": dict(Counter(o for p in tri for o in p["outcomes"])),
                  "with_any_outcome_phrase": sum(1 for p in tri if p["outcomes"]),
                  "distinct_patents": len({x for p in tri for x in p["patents"]})},
    "ex_parte_sample": {"read": len(exo), "with_application_number": sum(1 for p in exo if p["applications"]),
                        "with_patent_number": sum(1 for p in exo if p["patents"]),
                        "with_appeal_number": sum(1 for p in exo if p["appeal_in_caption"]),
                        "statutes": dict(Counter(s for p in exo for s in p["statutes"])),
                        "outcomes": dict(Counter(o for p in exo for o in p["outcomes"])),
                        "with_any_outcome_phrase": sum(1 for p in exo if p["outcomes"])},
    "median_chars": sorted(p["chars"] for p in ok)[len(ok) // 2] if ok else 0,
}
out["uspto_ptab_terms"] = termslib.check("ptab_terms_uspto.html", "https://www.uspto.gov/terms-use-uspto-websites", [
    "Pursuant to federal law, most government-produced materials appearing on this website are not subject to copyright restrictions within the United States and are therefore in the public domain.",
    "USPTO’s online databases are not designed or intended to be a source for bulk downloads of USPTO data when accessed through the website’s interfaces.",
], keywords=("public domain", "bulk"))

# ---------------------------------------------------------------- 2. Federal Circuit opinions with Origin = PTO
CAFC_PAGE = "https://www.cafc.uscourts.gov/home/case-information/opinions-orders/"
cpage = get("cafc_page.html", CAFC_PAGE).decode("utf-8", "replace")
nonce = re.search(r'name="wdtNonceFrontendServerSide_1" value="([0-9a-f]+)"', cpage).group(1)
COLS = ["Release_Date", "Appeal_Number", "Origin", "Document_Type", "Case_Name", "Status", "File_Path"]
cafc_rows, total_pto = [], None
for start in range(0, 6000, 1000):
    f = {"draw": "1", "start": str(start), "length": "1000", "wdtNonce": nonce, "order[0][column]": "0", "order[0][dir]": "desc",
         "search[value]": "", "search[regex]": "false"}
    for i, c in enumerate(COLS):
        f.update({f"columns[{i}][data]": str(i), f"columns[{i}][name]": c, f"columns[{i}][searchable]": "true",
                  f"columns[{i}][orderable]": "true", f"columns[{i}][search][value]": "PTO" if c == "Origin" else "",
                  f"columns[{i}][search][regex]": "false"})
    j = json.loads(scoutlib.post(f"cafc_pto_{start}.json", "https://www.cafc.uscourts.gov/wp-admin/admin-ajax.php?action=get_wdtable&table_id=1", f))
    total_pto = int(j["recordsFiltered"])
    for row in j["data"]:
        mm, dd, yy = row[0].split("/")
        cafc_rows.append({"date": f"{yy}-{mm}-{dd}", "appeal": row[1], "origin": row[2], "type": row[3],
                          "name": text(row[4]), "status": row[5], "pdf": "https://www.cafc.uscourts.gov/" + row[6]})
    if start + 1000 >= total_pto:
        break
out["cafc_pto"] = {"records_filtered_origin_pto": total_pto, "rows_read": len(cafc_rows),
                   "by_type": dict(Counter(r["type"] for r in cafc_rows)), "by_status": dict(Counter(r["status"] for r in cafc_rows)),
                   "date_range": [min(r["date"] for r in cafc_rows), max(r["date"] for r in cafc_rows)],
                   "in_re_ex_parte_appeals": sum(1 for r in cafc_rows if r["name"].upper().startswith("IN RE"))}

STOP = {"the", "inc", "llc", "ltd", "corp", "corporation", "co", "company", "of", "and", "a", "l.p.", "lp", "plc", "gmbh", "ag", "sa", "s.a.",
        "limited", "technologies", "technology", "international", "holdings", "group", "systems", "patent", "owner", "us", "usa", "america"}


def party_key(p):
    words = [w for w in re.findall(r"[a-z0-9]+", p.lower()) if w not in STOP and len(w) >= 3]
    return words[0] if words else None


pairs = []
for r in ptab:
    if not r["parties"] or not r["decision_date"]:
        continue
    k1, k2 = party_key(r["parties"][0]), party_key(r["parties"][1])
    if not k1 or not k2:
        continue
    for c in cafc_rows:
        n = " " + re.sub(r"[^a-z0-9]+", " ", c["name"].lower()) + " "
        if c["type"] in ("OPINION", "RULE 36 JUDGMENT") and f" {k1} " in n and f" {k2} " in n and r["decision_date"] < c["date"] <= f"{int(r['decision_date'][:4]) + 4}{r['decision_date'][4:]}":
            pairs.append({"ptab_url": r["url"], "proceedings": r["proceedings"], "ptab_date": r["decision_date"], "keys": [k1, k2],
                          "cafc_appeal": c["appeal"], "cafc_date": c["date"], "cafc_type": c["type"], "cafc_name": c["name"], "cafc_pdf": c["pdf"]})
pdf_by_url = {p["url"]: p for p in pdfs}
checked = []
for pr in pairs[:30]:
    body, err = try_get("cafc_pdf_" + safe(pr["cafc_pdf"].rsplit("/", 1)[-1]), pr["cafc_pdf"], timeout=120)
    t = pdftext(body) if body else ""
    flat = re.sub(r"\s+", " ", t)
    cited = [p for p in pr["proceedings"] if p in flat or p.replace("-", "- ") in flat]
    pats = [n for n, _ in pdf_by_url.get(pr["ptab_url"], {}).get("patents", [])]
    pat_cited = [n for n in pats if n.isdigit() and f"{int(n):,}" in flat]
    any_ipr = sorted(set("%s%s-%s" % g for g in PROC.findall(flat)))
    snippet = None
    if cited:
        i = flat.find(cited[0])
        snippet = flat[max(0, i - 160): i + 80]
    checked.append({**pr, "error": err, "chars": len(t), "cites_ptab_case_number": cited, "cites_patent_number": pat_cited,
                    "ptab_case_numbers_in_opinion": any_ipr[:8],
                    "affirmed": bool(re.search(r"\bAFFIRMED\b", t)), "reversed": bool(re.search(r"\bREVERSED\b", t)),
                    "vacated": bool(re.search(r"\bVACATED\b", t)), "snippet": snippet})
out["ptab_cafc_join"] = {
    "ptab_trial_items_with_parties": sum(1 for r in ptab if r["parties"]),
    "candidate_pairs_party_keys": len(pairs), "distinct_ptab_items_with_candidate": len({p["ptab_url"] for p in pairs}),
    "pdfs_read": len(checked), "opinions_citing_ptab_case_number": sum(1 for c in checked if c["cites_ptab_case_number"]),
    "opinions_citing_ptab_patent_number": sum(1 for c in checked if c["cites_patent_number"]),
    "pairs": checked,
}

# ---------------------------------------------------------------- 3. BPatG decisions (rechtsprechung-im-internet.de)
toc, err = get_retry("rii_toc.xml", "https://www.rechtsprechung-im-internet.de/rii-toc.xml")
bp = []
if toc:
    for it in re.findall(r"<item>(.*?)</item>", toc.decode("utf-8", "replace"), flags=re.S):
        g = dict(re.findall(r"<(gericht|entsch-datum|aktenzeichen|link|modified)>(.*?)</\1>", it))
        if g.get("gericht", "").startswith("BPatG"):
            bp.append(g)
az = [b.get("aktenzeichen", "") for b in bp]
ni_ep = sorted([b for b in bp if re.search(r"\bNi\b", b.get("aktenzeichen", "")) and "(EP)" in b.get("aktenzeichen", "")], key=lambda b: (b["entsch-datum"], b["link"]))
out["bpatg_toc"] = {
    "toc_error": err, "bpatg_items": len(bp),
    "by_register": {"Ni (nullity)": sum(1 for a in az if re.search(r"\bNi\b", a)), "Ni (EP)": len(ni_ep),
                    "W (pat) (appeals from DPMA)": sum(1 for a in az if "W (pat)" in a), "ZA (pat)": sum(1 for a in az if "ZA (pat)" in a),
                    "Gbm/GbmA? (utility model)": sum(1 for a in az if "Gbm" in a), "other": 0},
    "date_range": [min(b["entsch-datum"] for b in bp), max(b["entsch-datum"] for b in bp)] if bp else None,
    "newest_modified": max(b["modified"] for b in bp) if bp else None,
    "by_year": dict(sorted(Counter(b["entsch-datum"][:4] for b in bp).items())),
}
step = max(1, len(ni_ep) // 50)
ni_sample = ni_ep[::step][:38]  # 38 of the 50-stride read before the round deadline
EPN = re.compile(r"(?:europäische[nm]? Patent(?:s)?|Patent)\s+(?:EP\s?)?((?:EP\s?)?\d\s?\d{3}\s?\d{3})\b")
EPN2 = re.compile(r"\bEP\s?(\d\s?\d{3}\s?\d{3})\b")
PRIO_US = re.compile(r"\bUS\s?(?:\d{2}/\d{3}[ ,.]?\d{3}|\d{2}/\d{6}|\d{4}/\d{7}|\d{1,2}[ ,.]\d{3}[ ,.]\d{3}|\d{8})")
TNUM = re.compile(r"\b([TGJR])\s?(\d{1,4})\s?/\s?(\d{2})\b")
bpatg = []
for b in ni_sample:
    body, e2 = get_retry("rii_" + safe(b["link"].rsplit("/", 1)[-1]), b["link"].replace("http://", "https://"))
    rec = {"aktenzeichen": b["aktenzeichen"], "date": b["entsch-datum"], "link": b["link"], "error": e2}
    if body:
        z = zipfile.ZipFile(io.BytesIO(body))
        x = z.read([n for n in z.namelist() if n.endswith(".xml")][0]).decode("utf-8", "replace")
        fld = lambda tag: text((re.search(rf"<{tag}>(.*?)</{tag}>", x, flags=re.S) or [None, ""])[1])
        tenor, gruende = fld("tenor"), fld("entscheidungsgruende") + " " + fld("gruende") + " " + fld("tatbestand")
        allt = tenor + " " + gruende
        ep = EPN2.findall(tenor) or EPN2.findall(allt)
        epn = re.sub(r"\s", "", ep[0]) if ep else None
        outcome = []
        if re.search(r"für nichtig erklärt", tenor):
            outcome.append("declared_void_in_whole_or_part")
        if re.search(r"teilweise für nichtig|dadurch teilweise für nichtig|insoweit für nichtig|mit der Maßgabe", tenor):
            outcome.append("partly_void_or_limited")
        if re.search(r"Klage wird abgewiesen|Klagen werden abgewiesen", tenor):
            outcome.append("action_dismissed")
        if re.search(r"erledigt|zurückgenommen", tenor):
            outcome.append("settled_or_withdrawn")
        rec.update({"ecli": fld("ecli"), "doktyp": fld("doktyp"), "senate": fld("spruchkoerper"), "norm": fld("norm"),
                    "title_line": fld("titelzeile")[:200], "ep_number": epn, "ep_numbers_in_text": len(set(re.sub(r"\s", "", e) for e in EPN2.findall(allt))),
                    "us_priority_mentions": sorted(set(re.sub(r"\s", "", m) for m in PRIO_US.findall(allt)))[:6],
                    "has_priority_word": "Priorität" in allt,
                    "epo_case_numbers": sorted(set("%s %s/%s" % (a, n.zfill(4), y) for a, n, y in TNUM.findall(allt)))[:12],
                    "mentions_opposition": bool(re.search(r"Einspruch", allt)),
                    "epc_articles": sorted(set(re.findall(r"Art\.? ?(\d{2,3}) (?:Abs\.? ?\d )?(?:Buchst\.? ?[a-e] )?(?:EPÜ|EuPatÜbk)", fld("norm") + " " + allt))),
                    "outcome": outcome, "bgh_followup": "BGH" in fld("vorinstanz"), "chars": len(allt)})
    bpatg.append(rec)
okb = [r for r in bpatg if r.get("chars")]
out["bpatg_sample"] = {
    "population_ni_ep": len(ni_ep), "sampled": len(ni_sample), "read": len(okb), "errors": Counter(r["error"] for r in bpatg if r["error"]),
    "with_ecli": sum(1 for r in okb if r["ecli"].startswith("ECLI:DE:BPatG")), "with_ep_number": sum(1 for r in okb if r["ep_number"]),
    "doktyp": dict(Counter(r["doktyp"] for r in okb)), "outcomes": dict(Counter(o for r in okb for o in r["outcome"])),
    "with_outcome": sum(1 for r in okb if r["outcome"]), "with_norm": sum(1 for r in okb if r["norm"]),
    "epc_articles": dict(Counter(a for r in okb for a in r["epc_articles"]).most_common(12)),
    "with_us_priority_number": sum(1 for r in okb if r["us_priority_mentions"]),
    "citing_epo_case_number": sum(1 for r in okb if r["epo_case_numbers"]),
    "mentioning_opposition": sum(1 for r in okb if r["mentions_opposition"]),
    "with_bgh_followup": sum(1 for r in okb if r["bgh_followup"]),
    "median_chars": sorted(r["chars"] for r in okb)[len(okb) // 2] if okb else 0,
}
out["bpatg_terms"] = termslib.check("ptab_terms_rii.html", "https://www.rechtsprechung-im-internet.de/jportal/portal/page/bsjrsprod.psml", [
    "Die Entscheidungen stehen in allen angebotenen Formaten zur freien Nutzung und Weiterverwendung zur Verfügung.",
    "Die Entscheidungen sind anonymisiert und werden grundsätzlich ungekürzt veröffentlicht.",
], keywords=("Nutzung", "anonymisiert"))


# ---------------------------------------------------------------- 4. PubChem patent families (linking member)
def pubchem(pid):
    body, e = try_get("pubchem_" + pid + ".json", f"https://pubchem.ncbi.nlm.nih.gov/rest/pug_view/data/patent/{pid}/JSON", timeout=60)
    if not body:
        return None, e
    d = json.loads(body)
    fam, title, lic = [], d.get("Record", {}).get("RecordTitle"), None
    for s in d.get("Record", {}).get("Section", []):
        if s.get("TOCHeading") == "Patent Family":
            for info in s.get("Information", []):
                fam += [v["String"] for v in info.get("Value", {}).get("StringWithMarkup", [])]
    for ref in d.get("Record", {}).get("Reference", []):
        if ref.get("SourceName") == "Google Patents":
            lic = ref.get("LicenseNote")
    return {"title": title, "family": fam, "license": lic}, None


us_pats = sorted({(n, k) for p in tri for n, k in p["patents"] if k})[:15]
pc_us = []
for n, k in us_pats:
    pid = f"US-{n}-{k}"
    rec, e = pubchem(pid)
    pc_us.append({"id": pid, "error": e, "title": rec and rec["title"], "family_size": rec and len(rec["family"]),
                  "ep_members": rec and sorted({re.sub(r"-[A-Z]\d?$", "", f) for f in rec["family"] if f.startswith("EP-")}),
                  "license": rec and rec["license"]})
ep_pats = sorted({r["ep_number"] for r in okb if r.get("ep_number")})[:15]
pc_ep = []
for n in ep_pats:
    pid = f"EP-{n}-B1"
    rec, e = pubchem(pid)
    pc_ep.append({"id": pid, "error": e, "title": rec and rec["title"], "family_size": rec and len(rec["family"]),
                  "us_members": rec and sorted({f for f in rec["family"] if f.startswith("US-") and re.match(r"US-\d{7,8}-B\d", f)}),
                  "license": rec and rec["license"]})
ptab_us_set = {n for p in tri for n, _ in p["patents"]}
bpatg_ep_set = {r["ep_number"] for r in okb if r.get("ep_number")}
ep_from_us = {e.split("-")[1] for r in pc_us if r["ep_members"] for e in r["ep_members"]}
us_from_ep = {u.split("-")[1] for r in pc_ep if r["us_members"] for u in r["us_members"]}
out["pubchem_family"] = {
    "ptab_us_patents_looked_up": len(pc_us), "ptab_us_found": sum(1 for r in pc_us if r["title"]),
    "ptab_us_with_ep_family_member": sum(1 for r in pc_us if r["ep_members"]),
    "bpatg_ep_patents_looked_up": len(pc_ep), "bpatg_ep_found_as_B1": sum(1 for r in pc_ep if r["title"]),
    "bpatg_ep_with_us_granted_family_member": sum(1 for r in pc_ep if r["us_members"]),
    "cross_board_ptab_us_family_ep_in_bpatg_sample": sorted(ep_from_us & bpatg_ep_set),
    "cross_board_bpatg_ep_family_us_in_ptab_list": sorted(us_from_ep & ptab_us_set),
    "license_notes": sorted({r["license"] for r in pc_us + pc_ep if r["license"]}),
    "us": pc_us, "ep": pc_ep,
}
out["pubchem_terms"] = termslib.check("ptab_terms_ncbi.html", "https://www.ncbi.nlm.nih.gov/home/about/policies/", [
    "Databases of molecular data on the NCBI Web site include such examples as nucleotide sequences (GenBank), protein sequences, macromolecular structures, molecular variation, gene expression, and mapping data.",
], keywords=("copyright", "restrictions", "freely"))

# ---------------------------------------------------------------- 5. Parked members: status and terms
out["status_checks"] = {
    "uspto_odp_ptab_api": status("https://api.uspto.gov/api/v1/patent/trials/decisions/search?q=IPR2018-00582"),
    "uspto_data_portal_ptab": status("https://data.uspto.gov/ptab"),
    "epo_register": status("https://register.epo.org/application?number=EP10789211&tab=main"),
    "epo_ops_family": status("https://ops.epo.org/3.2/rest-services/family/publication/docdb/EP.1576858.B1"),
    "ukipo_patent_decisions": status("https://www.ipo.gov.uk/p-challenge-decision-results.htm"),
    "upc_decisions": status("https://www.unifiedpatentcourt.org/en/decisions-and-orders"),
    "courtlistener_api": status("https://www.courtlistener.com/api/rest/v4/search/?q=%22IPR2018-00582%22&type=o"),
    "jpo_jplatpat": status("https://www.j-platpat.inpit.go.jp/"),
}
epo_dec = get("epo_boa_t230001eu1.html", "https://www.epo.org/en/boards-of-appeal/decisions/t230001eu1").decode("utf-8", "replace")
ev = text(epo_dec)
out["epo_boa_page_example"] = {
    "url": "https://www.epo.org/en/boards-of-appeal/decisions/t230001eu1",
    "labelled_fields": [f for f in ["European Case Law Identifier", "Date of decision", "Case number", "Application number", "IPC class", "Board",
                                    "Relevant legal provisions", "Keywords", "Cited cases", "Order", "Opponent name"] if f in ev],
    "ecli": (re.search(r"ECLI:EP:BA:\d{4}:[A-Z0-9.]+", ev) or [None])[0],
    "order": (re.search(r"Order (For these reasons it is decided that:.*?)(?:$)", ev[:ev.find("Order") + 400]) or [None, None])[1],
}
out["epo_terms"] = termslib.check("ptab_terms_epo_web.html", "https://www.epo.org/en/terms-of-use/terms-and-conditions-use-website-european-patent-office", [
    "Your right of use does not include permission to copy all - or a substantial part of - the data, data structures and software from the Office or EPO databases accessible from the website and, in particular, does not permit you to use data mining, robots or similar tools for gathering and extracting data except where this is a specific feature of the service provided.",
    "To make commercial use of the content of the Office or EPO databases accessible from the website to provide the EPO or third parties with database‑search or information‑retrieval services, including marketing‑related activities such as search aids, you must conclude a separate licence agreement with the EPO.",
    "(a) access and display the information online for private and commercial purposes (b) download and print the information for private and commercial purposes and (c) process the information for private and commercial purposes.",
], keywords=("data mining", "licence agreement"))
out["epo_bulk"] = termslib.check("ptab_epo_bulk_page.html", "https://www.epo.org/en/searching-for-patents/data/bulk-data-sets/boards-of-appeal-decisions", [
    "This product is extracted twice a year from the EPO databases and contains the full text of decisions of the EPO boards of appeal, in XML format.",
    "Currently the product contains more than 40 000 decisions.",
    "The terms and conditions for licensing of EPO databases apply",
], keywords=("40 000", "licensing"))
out["epo_raw_terms"] = termslib.check("ptab_terms_epo_raw.html", "https://www.epo.org/en/service-support/ordering/raw-data-terms-and-conditions", [
    "Acceptance of the present terms and conditions and provision of all required contact and, where applicable, invoicing details by the user (\"the licensee\") constitutes an offer to the EPO to conclude a contract for the licensing of the selected EPO database.",
    "The licensee may use the EPO database for his own internal business purposes or to create his own product, this being defined as the licensee's own machine-readable database, publication, service or other product which contains or is made on the basis of data from the EPO database.",
    "The licensee must not make the EPO database or a copy thereof or the data as such available to the public.",
], keywords=("licensee",))

# Keep the output small: drop per-item PDF details except a compact sample
out["uspto_ptab_pdfs"]["sample"] = [{k: p.get(k) for k in ("url", "kind", "proceedings", "patents", "applications", "statutes", "decision_types", "outcomes")} for p in ok]
out["bpatg_sample"]["items"] = [{k: r.get(k) for k in ("aktenzeichen", "date", "ecli", "doktyp", "ep_number", "us_priority_mentions", "epo_case_numbers", "outcome", "epc_articles", "title_line", "link", "error")} for r in bpatg]
out["uspto_ptab_list"]["items"] = [{k: r[k] for k in ("url", "kind", "proceedings", "appeal_no", "decision_date", "designations", "topics", "dedesignated")} for r in ptab]
write(__file__, out)
