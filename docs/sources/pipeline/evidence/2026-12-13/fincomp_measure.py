"""Round 42 (2026-12-13) scout: financial-consumer-complaints. Stdlib only; run with SCOUT_CACHE set.

Members measured: CFPB Consumer Complaint Database (search API aggregations and the bulk CSV, structured),
Ireland Financial Services and Pensions Ombudsman legally binding decisions (listing pages and a seeded sample of
decision PDFs, free text), FDIC BankFind institutions (structured, reused, firm identity).
Read and parked: UK Financial Ombudsman Service decisions (419k decisions; the legal page forbids reproduction and
storage without permission), Australian AFCA published determinations (every page answers HTTP 403 to the scout).
Joins: CFPB company name to an FDIC institution name (candidate, unique normalised name; hand-checked); FSPO
decisions anonymise the provider ("the Provider"), so they carry no firm to join.
The CFPB bulk CSV has no ZIP-level personal data beyond a 5-digit ZIP and state; FSPO decisions call the parties
"the Complainant" and "the Provider". No personal names are counted or copied.
"""
import collections, csv, io, json, os, random, re, sys, zipfile, zlib, urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as S
import termslib as T

out = {"run_date": "2026-12-13"}
csv.field_size_limit(10**8)
random.seed(20261213)
C = collections.Counter
CACHE = os.environ.get("SCOUT_CACHE", "/tmp")
HC_FILE = os.path.join(CACHE, "fincomp_handcheck_sample.json")
CFPB = "https://www.consumerfinance.gov/data-research/consumer-complaints/search/api/v1/"


def rget(name, url, tries=4):
    """S.get with retries: www.fspo.ie reset the connection once during listing pagination."""
    import time, urllib.error
    for i in range(tries):
        try:
            return S.get(name, url)
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            if i == tries - 1:
                raise
            time.sleep(10 * (i + 1))


def visible(b):
    return T.visible(b.decode("utf-8", "replace"))


# ---------------------------------------------------------------- CFPB
cf = {}
meta = json.loads(S.get("cfpb_s5", CFPB + "?size=0&no_aggs=true&date_received_max=2024-01-01&date_received_min=2023-12-01"))
cf["api_meta"] = meta["_meta"]
cf["api_window_2023_12_total"] = meta["hits"]["total"]["value"]
narr = json.loads(S.get("cfpb_s3", CFPB + "?size=2&has_narrative=true&no_aggs=true&date_received_max=2024-01-01&date_received_min=2023-12-01"))
cf["api_has_narrative_filter_total_same_window"] = narr["hits"]["total"]["value"]
cf["api_hit_fields"] = sorted(narr["hits"]["hits"][0]["_source"].keys())
cf["api_hits_with_complaint_what_happened"] = sum(1 for h in narr["hits"]["hits"] if h["_source"].get("complaint_what_happened"))
newest = json.loads(S.get("cfpb_s1", CFPB + "?size=3&has_narrative=true&sort=created_date_desc&no_aggs=true"))
cf["api_total"] = newest["hits"]["total"]["value"]
cf["api_newest_date_received"] = newest["hits"]["hits"][0]["_source"]["date_received"]
aggs = json.loads(S.get("cfpb_aggs", CFPB + "?size=0"))["aggregations"]
cf["api_aggs_present"] = sorted(aggs)

body = S.get("cfpb_csv_zip", "https://files.consumerfinance.gov/ccdb/complaints.csv.zip", timeout=1800)
zf = zipfile.ZipFile(io.BytesIO(body))
info = zf.infolist()[0]
cf["csv_member"] = {"name": info.filename, "uncompressed_bytes": info.file_size}
rd = csv.reader(io.TextIOWrapper(zf.open(info), encoding="utf-8", newline=""))
hdr = next(rd)
cf["csv_header"] = hdr
cf["csv_has_narrative_column"] = any("narrative" in h.lower() for h in hdr)
ix = {h: i for i, h in enumerate(hdr)}
years, prod, resp, comp, comp_states, pubresp, tags, via = C(), C(), C(), C(), collections.defaultdict(C), C(), C(), C()
dmin, dmax, n, recent = "9999", "0000", 0, 0
for row in rd:
    if len(row) != len(hdr):
        continue
    n += 1
    d = row[ix["Date received"]]
    dmin, dmax = min(dmin, d), max(dmax, d)
    years[d[:4]] += 1
    if d >= "2026-11-13":
        recent += 1
    prod[row[ix["Product"]]] += 1
    resp[row[ix["Company response to consumer"]]] += 1
    c = row[ix["Company"]]
    comp[c] += 1
    comp_states[c][row[ix["State"]]] += 1
    pubresp[bool(row[ix["Company public response"]].strip())] += 1
    tags[row[ix["Tags"]]] += 1
    via[row[ix["Submitted via"]]] += 1
cf["csv_rows"] = n
cf["csv_date_received_min_max"] = [dmin, dmax]
cf["csv_rows_received_2026_11_13_on"] = recent
cf["csv_by_year"] = dict(sorted(years.items()))
cf["csv_products_top12"] = prod.most_common(12)
cf["csv_company_response"] = resp.most_common()
cf["csv_distinct_companies"] = len(comp)
cf["csv_companies_top10"] = comp.most_common(10)
cf["csv_company_public_response_filled"] = pubresp[True]
cf["csv_tags"] = tags.most_common()
cf["csv_submitted_via"] = via.most_common()
out["cfpb"] = cf

out["cfpb_terms"] = {
    "landing": T.check("t___www_consumerfinance_gov_data_research_consumer_complaints_", "https://www.consumerfinance.gov/data-research/consumer-complaints/",
                       ["All complaint data we publish is freely available for anyone to use, analyze, and build on."], ["narrative"]),
    "data_use": T.check("t_https___www_consumerfinance_gov_complaint_data_use_", "https://www.consumerfinance.gov/complaint/data-use/",
                        ["We publish complaints in the Consumer Complaint Database (without information that directly identifies you)."], ["narrative"]),
}
du = visible(S.get("t_https___www_consumerfinance_gov_complaint_data_use_", "https://www.consumerfinance.gov/complaint/data-use/"))
out["cfpb_terms"]["data_use_mentions_of_narrative"] = len(re.findall(r"(?i)narrativ", du))

# ---------------------------------------------------------------- FDIC institutions (reused member)
fd = []
for off in range(0, 30000, 10000):
    j = json.loads(S.get(f"fdic_inst_{off}", "https://api.fdic.gov/banks/institutions?fields=NAME,CERT,CITY,STALP,ACTIVE,FED_RSSD,ENDEFYMD&limit=10000&offset=%d&format=json" % off))
    fd += [r["data"] for r in j["data"]]
out["fdic"] = {"institutions": len(fd), "active": sum(1 for r in fd if r["ACTIVE"] == 1)}

SUFFIX = [(r"\bnational association\b", "na"), (r"\bn a\b", "na"), (r"\bfederal savings bank\b", "fsb"), (r"\bf s b\b", "fsb"),
          (r"\bcompany\b", "co"), (r"\bcorporation\b", "corp"), (r"\bincorporated\b", "inc"), (r"\bthe\b", " ")]


def norm(s):
    s = (s or "").lower().replace("&", " and ")
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    for a, b in SUFFIX:
        s = re.sub(a, b, s)
    return " ".join(s.split())


fidx = collections.defaultdict(list)
for r in fd:
    fidx[norm(r["NAME"])].append(r)
unique, ambiguous, unmatched = {}, 0, 0
for c, cnt in comp.items():
    k = norm(c)
    hits = fidx.get(k, [])
    act = [r for r in hits if r["ACTIVE"] == 1]
    pick = act if act else hits
    if len(pick) == 1:
        unique[c] = pick[0]
    elif pick:
        ambiguous += 1
    else:
        unmatched += 1
covered = sum(comp[c] for c in unique)
st_agree = sum(1 for c, r in unique.items() if comp_states[c].most_common(1)[0][0] == r["STALP"])
out["join_cfpb_fdic_name"] = {
    "rule": "normalised CFPB company name equals a normalised FDIC institution NAME; one active institution (or one inactive when none is active)",
    "cfpb_companies": len(comp), "unique_match": len(unique), "ambiguous_names": ambiguous, "no_match": unmatched,
    "complaints_covered_by_unique_match": covered,
    "matched_active": sum(1 for r in unique.values() if r["ACTIVE"] == 1),
    "top_complaint_state_equals_fdic_state": st_agree,
    "largest_matched": sorted(((comp[c], c, r["NAME"], r["CERT"], r["STALP"]) for c, r in unique.items()), reverse=True)[:10],
}
ms = sorted(unique)
sample = random.sample(ms, 20)
hc = []
for c in sample:
    r = unique[c]
    hc.append({"cfpb_company": c, "cfpb_complaints": comp[c], "cfpb_top_states": comp_states[c].most_common(3),
               "fdic_name": r["NAME"], "fdic_cert": r["CERT"], "fdic_city": r["CITY"], "fdic_state": r["STALP"],
               "fdic_active": r["ACTIVE"], "fdic_end_date": r.get("ENDEFYMD"), "fed_rssd": r.get("FED_RSSD")})
json.dump(hc, open(HC_FILE, "w"), indent=1)
out["join_cfpb_fdic_name"]["handcheck_sample_file"] = os.path.basename(HC_FILE)

# ---------------------------------------------------------------- FSPO Ireland
FSPO = "https://www.fspo.ie/complaint-outcomes/investigation-services/legally-binding-decisions/display.asp"
fs = {"by_year": {}}
rows = []
RX = re.compile(r"Decision Reference (\d{4}-\d{4}) Product Group: (.*?) Sector: (.*?) Product/Service: (.*?) Primary Conduct Complained Of: (.*?) Outcome: (.*?) All Conducts Complained Of: (.*?) Year: (\d{4})")
for y in range(2018, 2027):
    page, pages = 1, 1
    while page <= pages:
        q = urllib.parse.urlencode({"dyear": y, "product": 0, "conduct": 0, "sector": 0, "outcome": 0, "decisionref": "", "mypage": page})
        txt = visible(rget(f"fspo_{y}_{page}", FSPO + "?" + q))
        m = re.search(r"There are (\d+) decisions", txt)
        tot = int(m.group(1)) if m else 0
        if page == 1:
            fs["by_year"][y] = tot
            pages = max(1, -(-tot // 25))
        rows += [dict(zip(["ref", "group", "sector", "product", "conduct", "outcome", "all_conducts", "year"], g)) for g in RX.findall(txt)]
        page += 1
fs["listing_rows_parsed"] = len(rows)
fs["listing_distinct_refs"] = len({r["ref"] for r in rows})
fs["total_by_count"] = sum(fs["by_year"].values())
fs["sector"] = C(r["sector"] for r in rows).most_common()
fs["product_group"] = C(r["group"] for r in rows).most_common(12)
fs["outcome"] = C(r["outcome"] for r in rows).most_common()
fs["primary_conduct_top10"] = C(r["conduct"] for r in rows).most_common(10)
landing = visible(S.get("fspo_dec", "https://www.fspo.ie/decisions/"))
m = re.search(r"Last updated on ([^.]*?) with legally binding decisions up to the end of (\w+ \d{4})", landing)
fs["last_updated"] = m.groups() if m else None


def pdf_text(b):
    """Text of a simple PDF (Word or Aspose output): WinAnsi TrueType fonts and Identity-H fonts with ToUnicode."""
    objs = {}
    for m in re.finditer(rb"(\d+) 0 obj(.*?)endobj", b, flags=re.S):
        objs[int(m.group(1))] = m.group(2)
    for k, v in list(objs.items()):  # object streams
        if b"/ObjStm" in v:
            st = re.search(rb"stream\r?\n(.*)\r?\nendstream", v, flags=re.S)
            first = re.search(rb"/First (\d+)", v)
            try:
                d = zlib.decompress(st.group(1))
            except Exception:
                continue
            nums = list(map(int, d[: int(first.group(1))].split()))
            offs = nums[1::2] + [len(d) - int(first.group(1))]
            for i in range(0, len(nums), 2):
                objs.setdefault(nums[i], d[int(first.group(1)) + nums[i + 1]: int(first.group(1)) + offs[i // 2 + 1]])

    def stream(o):
        st = re.search(rb"stream\r?\n(.*?)\r?\nendstream", objs.get(o, b""), flags=re.S)
        if not st:
            return b""
        try:
            return zlib.decompress(st.group(1))
        except Exception:
            return st.group(1)

    cmaps = {}

    def cmap(o):
        if o in cmaps:
            return cmaps[o]
        d, mp = stream(o), {}
        for blk in re.findall(rb"beginbfchar(.*?)endbfchar", d, flags=re.S):
            for a, u in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", blk):
                mp[int(a, 16)] = bytes.fromhex(u.decode()).decode("utf-16-be", "replace")
        for blk in re.findall(rb"beginbfrange(.*?)endbfrange", d, flags=re.S):
            for a, z, arr in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*\[([^\]]*)\]", blk):
                for i, u in enumerate(re.findall(rb"<([0-9A-Fa-f]+)>", arr)):
                    mp[int(a, 16) + i] = bytes.fromhex(u.decode()).decode("utf-16-be", "replace")
            for a, z, u in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", blk):
                base = int(u, 16)
                for i, c in enumerate(range(int(a, 16), int(z, 16) + 1)):
                    mp[c] = chr(base + i)
        cmaps[o] = mp
        return mp

    fonts = {}
    for v in objs.values():
        for fd_ in re.findall(rb"/Font\s*<<(.*?)>>", v, flags=re.S):
            for nm, o in re.findall(rb"/([\w.+-]+)\s+(\d+) 0 R", fd_):
                fo = objs.get(int(o), b"")
                tu = re.search(rb"/ToUnicode (\d+) 0 R", fo)
                fonts.setdefault(nm, ("cid", cmap(int(tu.group(1)))) if (b"Identity" in fo and tu) else ("ansi", None))
    pages = []
    for v in objs.values():
        if re.search(rb"/Type\s*/Page[^s]", v):
            c = re.search(rb"/Contents\s*(\[[^\]]*\]|\d+ 0 R)", v)
            if c:
                pages.append([int(x) for x in re.findall(rb"(\d+) 0 R", c.group(1))])
    out_t = []
    tok = re.compile(rb"\((?:\\.|[^\\)])*\)|<[0-9A-Fa-f\s]*>|\[|\]|/[\w.+-]+|-?\d*\.?\d+|[A-Za-z\'\"*]+")
    for conts in pages:
        data = b"".join(stream(o) for o in conts)
        font, stack, last_y = ("ansi", None), [], None
        for t in tok.findall(data):
            if t.startswith(b"/"):
                stack.append(t)
            elif t in (b"Tf",):
                nm = stack[-2][1:] if len(stack) >= 2 else b""
                font = fonts.get(nm, ("ansi", None))
                stack = []
            elif t in (b"Tj", b"TJ", b"'", b'"'):
                s = ""
                for x in stack:
                    if x.startswith(b"("):
                        raw = re.sub(rb"\\([nrtbf()\\]|[0-7]{1,3})", lambda m: {b"n": b"\n", b"r": b"", b"t": b" ", b"b": b"", b"f": b"", b"(": b"(", b")": b")", b"\\": b"\\"}.get(m.group(1), bytes([int(m.group(1), 8) & 255]) if m.group(1)[:1].isdigit() else m.group(1)), x[1:-1])
                        if font[0] == "cid":
                            s += "".join(font[1].get(int.from_bytes(raw[i:i + 2], "big"), "") for i in range(0, len(raw) - 1, 2))
                        else:
                            s += raw.decode("cp1252", "replace")
                    elif x.startswith(b"<"):
                        h = re.sub(rb"\s", b"", x[1:-1])
                        if font[0] == "cid":
                            s += "".join(font[1].get(int(h[i:i + 4], 16), "") for i in range(0, len(h) - 3, 4))
                        else:
                            s += bytes.fromhex(h.decode()).decode("cp1252", "replace")
                    elif re.fullmatch(rb"-?\d*\.?\d+", x) and float(x) < -180:
                        s += " "
                out_t.append(s)
                stack = []
            elif t in (b"Tm", b"Td", b"TD", b"T*"):
                try:
                    y = float(stack[-1]) if t == b"Tm" else (last_y + float(stack[-1]) if t != b"T*" else None)
                except (ValueError, IndexError, TypeError):
                    y = None
                if y is None or last_y is None or abs(y - last_y) > 1:
                    out_t.append("\n")
                last_y = y
                stack = []
            elif t in (b"[", b"]"):
                continue
            else:
                stack.append(t)
    return re.sub(r"[ \t]+", " ", "".join(out_t))


AMT = re.compile(r"€\s?\d[\d,]*(?:\.\d{2})?|\bEUR\s?\d[\d,]*|£\s?\d[\d,]*|\$\s?\d[\d,]*")
DATE = re.compile(r"\b\d{1,2}(?:st|nd|rd|th)? (?:January|February|March|April|May|June|July|August|September|October|November|December) \d{4}\b")
PRODUCT = re.compile(r"(?i)\b(mortgage|tracker|credit card|current account|loan|policy|insurance|pension|annuity|investment|bond|overdraft|claim|chargeback|deposit)\b")
OUTCOME = re.compile(r"(?i)\b(complaint is (?:upheld|rejected|substantially upheld|partially upheld)|I uphold|I do not uphold|is rejected|is upheld|partially upheld|substantially upheld)\b")
REDRESS = re.compile(r"(?i)\b(compensatory payment|pay (?:to )?the Complainant|rectify|direct the Provider)\b")
NAMED = re.compile(r"\b(Bank of Ireland|Allied Irish Banks|AIB|Permanent TSB|PTSB|Ulster Bank|KBC|Aviva|Zurich|Irish Life|AXA|Allianz|FBD|RSA|Revolut|An Post|Credit Union)\b")
smp = random.sample(sorted({r["ref"] for r in rows}), 24)
recs = []
for ref in smp:
    url = f"https://fspo.ie/complaint-outcomes/investigation-services/legally-binding-decisions/documents/{ref}.pdf"
    b, err = S.try_get(f"fspo_pdf_{ref}", url, timeout=120)
    if not b:
        recs.append({"ref": ref, "error": err})
        continue
    t = pdf_text(b)
    recs.append({"ref": ref, "pdf_bytes": len(b), "chars": len(t), "amount": bool(AMT.search(t)), "amounts_n": len(AMT.findall(t)),
                 "date": bool(DATE.search(t)), "product_term": bool(PRODUCT.search(t)), "outcome_phrase": bool(OUTCOME.search(t)),
                 "outcome_header": bool(re.search(r"Outcome:\s*(Upheld|Rejected|Partially upheld|Substantially upheld)", t)),
                 "redress_phrase": bool(REDRESS.search(t)), "the_provider_mentions": len(re.findall(r"\bthe Provider\b", t)),
                 "the_complainant_mentions": len(re.findall(r"\bthe Complainants?\b", t)),
                 "named_irish_firm_tokens": sorted(set(NAMED.findall(t))), "mr_ms_initial": len(re.findall(r"\b(?:Mr|Mrs|Ms|Miss)\.? [A-Z]\b", t))})
ok = [r for r in recs if "chars" in r]
lens = sorted(r["chars"] for r in ok)
fs["sample"] = {"n": len(recs), "fetched": len(ok), "chars_total": sum(lens), "chars_min_median_max": [lens[0], lens[len(lens) // 2], lens[-1]] if lens else None,
                "hits": {k: sum(1 for r in ok if r[k]) for k in ["amount", "date", "product_term", "outcome_phrase", "outcome_header", "redress_phrase"]},
                "provider_anonymised": sum(1 for r in ok if r["the_provider_mentions"] > 0),
                "with_named_irish_firm_token": sum(1 for r in ok if r["named_irish_firm_tokens"]),
                "with_mr_ms_initial": sum(1 for r in ok if r["mr_ms_initial"]), "records": recs}
out["fspo"] = fs
out["fspo_terms"] = T.check("fspo_reuse", "https://www.fspo.ie/governance/reuse.asp",
                            ["You may re-use the information on this website free of charge in any format.",
                             "acknowledge the source and our copyright where you supply the information to others"], ["re-use"])

# ---------------------------------------------------------------- UK FOS (parked) and AFCA (parked)
fos = {}
t = visible(S.get("fos_res1", "https://www.financial-ombudsman.org.uk/businesses/resolving-complaint/ombudsman-decisions/search?Keyword=&BusinessName=&Sort=date"))
m = re.search(r"Your search returned (\d+) results", t)
fos["decisions_total"] = int(m.group(1)) if m else None
fos["newest_listed"] = re.findall(r"DRN-\d+ (\d{1,2} \w{3} \d{4})", t)[:1]
p = S.get("fos_pdf1", "https://www.financial-ombudsman.org.uk/decision/DRN-6636016.pdf")
fos["pdf_metadata_keys"] = sorted(set(k.decode() for k in re.findall(rb"/(Outcome|Business|IndustrySector|DecisionDate|ComplaintIssue|ProductType|Identifier)\(", p[:3000])))
fos["listing_initials_only"] = len(re.findall(r"\b(?:Mr|Mrs|Ms|Miss) [A-Z]\b", t))
out["fos"] = fos
out["fos_terms"] = T.check("fos_legal", "https://www.financial-ombudsman.org.uk/legal-policy",
                           ["You must not reproduce our copyright material, or store any part of this site in any other website (or public or private electronic retrieval system), without our prior permission"], ["copyright"])
out["afca"] = {u: S.status(u) for u in ["https://www.afca.org.au/", "https://www.afca.org.au/what-to-expect/search-published-decisions", "https://www.afca.org.au/terms-of-use", "https://service02.afca.org.au/"]}
rb = S.get("afca_robots", "https://www.afca.org.au/robots.txt").decode("utf-8", "replace")
out["afca_robots_content_signal"] = re.findall(r"Content-Signal: .*", rb)

S.write(__file__, out)
