"""Round 45 (2026-12-21) scout: harmonised-standards-references (prefix hstd). Stdlib only.

Measures, with live requests:
  1. European Commission (DG GROW) harmonised-standards summary lists: every legislation page linked from the hub, and
     its "Summary list as xlsx" file.
  2. Commission implementing decisions in the Official Journal, fetched as English XHTML from the Publications Office
     CELLAR (content negotiation), for the decisions cited by the summary lists of a fixed set of acts.
  3. UK designated standards (Department for Business and Trade) on GOV.UK: every "Designated standards: ..." publication
     from the content API, its consolidated list (.ods or .xlsx), and a sample of notice-of-publication PDFs.
  4. FDA recognised consensus standards: the Federal Register "Modifications to the List of Recognized Standards" notices
     (FR API listing, GovInfo text) and a status probe of the FDA database.
  5. OSHA NRTL test-standards list and CPSC certification-rule page (status / content probes).
  6. Terms pages, quoted verbatim.

Joins measured:
  - EU list row -> the implementing decision it cites (decision number names the act; CELEX 3YYYYDNNNN) -> every
    reference of the row's standard appears in the decision text (declared: the cited decision reference number).
  - EU list <-> UK consolidated list on the cited standard reference number, normalised (declared: the reference
    number is the standard's own designation, issued by CEN/CENELEC/ETSI).
  - FDA FR recognition entries <-> EU medical-device lists on the international base designation (ISO/IEC number and
    part, without the EN prefix and edition): candidate, hand-checked.

Run: SCOUT_CACHE=<dir> python3 hstd_measure.py   (writes hstd_measure.json next to this file)
"""
import collections, html, io, json, os, re, subprocess, sys, urllib.parse, zipfile, hashlib, time, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib  # noqa: E402
from scoutlib import get, try_get, status, xlsx_rows, write  # noqa: E402
import termslib  # noqa: E402

out = {"round": "2026-12-21", "dataset": "harmonised-standards-references"}
EC = "https://single-market-economy.ec.europa.eu"


def text_of(markup):
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", markup, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()


# ------------------------------------------------------------------ designation normalisation (deterministic)
DASHES = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2212"), "-")
REF_LINE = re.compile(r"^(?:EN|HD|ES|ETSI|CEN|CLC|CWA|ISO|IEC)\b[A-Z0-9 /.\-]*?\d[\w.\-]*(?:[:\s]\d{4}(?:-\d{2})?)?(?:[/+][A-Z0-9.:\- ]+)*\s*$")


def norm(ref):
    """Upper case, unify dashes and spaces, no spaces round ':' '/' '+'."""
    r = ref.translate(DASHES).upper().replace("\u00a0", " ")
    r = re.sub(r"\s+", " ", r).strip().strip(",;.")
    r = re.sub(r"\s*([:/+])\s*", r"\1", r)
    return r


def components(ref):
    """'EN IEC 62368-1:2020+A11:2020' -> ['EN IEC 62368-1:2020', 'EN IEC 62368-1:2020/A11:2020']."""
    r = norm(ref)
    parts = r.split("+")
    base = parts[0].split("/")[0]
    out_ = [parts[0]]
    for p in parts[1:]:
        out_.append(base + "/" + p)
    return out_


def is_ref(line):
    s = line.strip().translate(DASHES)
    return bool(s) and len(s) <= 90 and bool(REF_LINE.match(s.upper())) and bool(re.search(r"\d", s))


def split_block(block):
    """EU summary-list cell: reference, title, amendment lines, restriction/notice prose."""
    lines = [l.strip() for l in block.replace("\r", "").split("\n")]
    refs, title, notes = [], None, []
    for i, l in enumerate(lines):
        if not l:
            continue
        if i == 0 or (is_ref(l) and not notes):
            for c in components(l):
                refs.append(c)
        elif title is None and not notes and not re.match(r"^(Restriction|Notice|Warning|Note)", l):
            title = l
        else:
            notes.append(l)
    return refs, title, " ".join(notes)


def version_key(refs):
    return frozenset(r for r in refs if "/AC" not in r)  # corrigenda do not change the version cited


def iso_date(s):
    import datetime
    s = (s or "").strip()
    if re.fullmatch(r"\d{5}(?:\.0)?", s):  # Excel serial day number
        return (datetime.date(1899, 12, 30) + datetime.timedelta(days=int(float(s)))).isoformat()
    m = re.match(r"^(\d{1,2})[./](\d{1,2})[./](\d{4})$", s)
    return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}" if m else (s or None)


# ------------------------------------------------------------------ 1. EU summary lists
def polite_get(name, url):
    """try_get() with a longer pause for single-market-economy.ec.europa.eu, which answered HTTP 429 at a 0.5 s pace."""
    if not (scoutlib.CACHE and os.path.exists(os.path.join(scoutlib.CACHE, name))):
        time.sleep(2.5)
    return try_get(name, url)


def colmap(header):
    """Column positions by header wording (the EU and UK lists use several layouts)."""
    h = [re.sub(r"\s+", " ", x or "").strip().lower() for x in header]
    def first(*keys, exclude=()):
        for i, x in enumerate(h):
            if any(k in x for k in keys) and not any(e in x for e in exclude):
                return i
        return None
    return {"legislation": first("legislation"), "eso": first("eso"),
            "combined": first("reference and title"), "refs": first("reference number of the designated", "reference number of the standard", "reference and title"),
            "title": first("title of the designated", "title of the standard"),
            "start": first("date of start of presumption", "start of legal effect", exclude=("restriction", "informative")),
            "pub_oj": first("publication oj reference", "oj reference for publication in oj"), "pub_decision": first("publication decision reference"),
            "notice": first("notice of publication reference", "publication notice reference", exclude=("restriction", "informative", "removal", "withdrawal")),
            "pub_date": first("publication oj date", "notice publication date", "publication notice date"),
            "restriction": first("restriction", exclude=("date", "notice", "oj reference")),
            "end": first("removal from publication", "date of withdrawal", "end of legal effect"),
            "wd_oj": first("withdrawal oj reference", "oj reference for withdrawal"), "wd_decision": first("withdrawal decision reference"),
            "wd_date": first("withdrawal oj date", "removal notice date", "removal notice  date"),
            "removal_notice": first("reference for removal", "reference for withdrawal", "removal notice reference"),
            "superseded": first("reference of superseded standard")}


def cell(r, cm, k):
    i = cm.get(k)
    return (r[i] if i is not None and i < len(r) else "").strip()


def dash(v):
    return None if v.strip() in ("", "-", "–") else v.strip()


def parse_list(rows):
    """Rows of one EU or UK list -> (header, layout, records). Handles the combined 'Reference and title' cell and the
    split reference/title columns."""
    hdr = next((i for i, r in enumerate(rows[:8]) if r and r[0].strip().lower().startswith("legislation")), None)
    if hdr is None:
        return None, None, []
    cm = colmap(rows[hdr])
    layout = "combined reference-and-title cell" if cm["combined"] is not None else "split reference and title columns"
    recs = []
    for r in rows[hdr + 1:]:
        if cm["combined"] is not None:
            blk = cell(r, cm, "combined")
            if not blk:
                continue
            refs, title, notes = split_block(blk)
        else:
            raw = cell(r, cm, "refs")
            if not raw:
                continue
            refs = []
            for part in re.split(r",\s*\n|\n|,\s+(?=[A-Z]{2,})", raw):
                if part.strip():
                    refs.extend(components(part))
            title, notes = cell(r, cm, "title"), dash(cell(r, cm, "restriction")) or ""
        recs.append({"legislation": cell(r, cm, "legislation"), "eso": cell(r, cm, "eso"), "refs": refs, "title": title,
                     "notes": notes, "start": iso_date(cell(r, cm, "start")),
                     "pub_oj": cell(r, cm, "pub_oj") or (dash(cell(r, cm, "notice")) or ""),
                     "pub_decision": cell(r, cm, "pub_decision"), "pub_oj_date": iso_date(cell(r, cm, "pub_date")),
                     "end": iso_date(dash(cell(r, cm, "end")) or ""), "wd_oj": dash(cell(r, cm, "wd_oj")) or dash(cell(r, cm, "removal_notice")) or "",
                     "wd_decision": cell(r, cm, "wd_decision"), "wd_oj_date": iso_date(cell(r, cm, "wd_date")),
                     "superseded": dash(cell(r, cm, "superseded"))})
    return rows[hdr], layout, recs


hub = get("ec_hub.html", f"{EC}/single-market/goods/european-standards/harmonised-standards_en").decode("utf-8", "replace")
pages = sorted(set(re.findall(r'href="(?:https://single-market-economy\.ec\.europa\.eu)?(/single-market/goods/european-standards/harmonised-standards/[a-z0-9\-]+_en)"', hub)))
eu_rows, eu_pages = [], {}
for p in pages:
    slug = p.rsplit("/", 1)[1][:-3]
    body, err = polite_get(f"ec_{slug}.html", EC + p)
    if body is None:
        eu_pages[slug] = {"error": err}
        continue
    h = body.decode("utf-8", "replace")
    xl = [u for u in re.findall(r'href="([^"]*document/download/[^"]*)"', h)
          if "xlsx" in urllib.parse.unquote(html.unescape(u)).lower() and "legend" not in u.lower()]
    xl = list(dict.fromkeys(xl))
    info = {"xlsx_links": len(xl), "eli_decisions_linked": len(set(re.findall(r"eli/dec_impl/(\d{4}/\d+)/oj", h)))}
    eu_pages[slug] = info
    for k, u in enumerate(xl):
        u = html.unescape(u)
        u = u if u.startswith("http") else EC + u
        xb, err = polite_get(f"ec_{slug}_{k}.xlsx", u)
        if xb is None:
            info.setdefault("xlsx_errors", []).append(err)
            continue
        try:
            rows = xlsx_rows(xb)
        except Exception as e:  # not an xlsx
            info.setdefault("xlsx_errors", []).append(type(e).__name__)
            continue
        info.setdefault("generated", []).append(rows[0][0] if rows and rows[0] else None)
        header, layout, recs = parse_list(rows)
        if header is None:
            info.setdefault("xlsx_errors", []).append("no header row")
            continue
        info.setdefault("layouts", []).append(layout)
        for rec in recs:
            rec["page"] = slug
            eu_rows.append(rec)
        n = len(recs)
        info["rows"] = info.get("rows", 0) + n

today = "2026-12-21"
def in_force(r, end_field="end"):
    e = r.get(end_field)
    return not e or not re.match(r"^\d{4}-\d{2}-\d{2}$", e) or e > today

eu_leg = collections.Counter(r["legislation"] for r in eu_rows)
eu_all_refs = collections.Counter(c for r in eu_rows for c in r["refs"])
out["eu_lists"] = {
    "hub_legislation_pages": len(pages),
    "pages_with_xlsx": sum(1 for v in eu_pages.values() if v.get("xlsx_links")),
    "pages_without_xlsx": sorted(k for k, v in eu_pages.items() if not v.get("xlsx_links")),
    "rows": len(eu_rows),
    "rows_in_force": sum(1 for r in eu_rows if in_force(r)),
    "rows_with_end_date": sum(1 for r in eu_rows if r["end"]),
    "rows_citing_publication_decision": sum(1 for r in eu_rows if r["pub_decision"]),
    "rows_citing_only_oj_c_communication": sum(1 for r in eu_rows if not r["pub_decision"] and r["pub_oj"].startswith("OJ C")),
    "rows_with_restriction_or_notice": sum(1 for r in eu_rows if r["notes"]),
    "distinct_reference_components": len(eu_all_refs),
    "distinct_base_references": len({r["refs"][0] for r in eu_rows if r["refs"]}),
    "rows_without_parsed_reference": sum(1 for r in eu_rows if not r["refs"]),
    "legislation_values": len(eu_leg),
    "rows_by_legislation_top": dict(eu_leg.most_common(15)),
    "eso": dict(collections.Counter(r["eso"] or "(blank)" for r in eu_rows).most_common()),
    "pages": eu_pages,
}

# ------------------------------------------------------------------ 2. OJ implementing decisions via CELLAR
def get_cellar(name, url, timeout=120):
    path = os.path.join(scoutlib.CACHE, name) if scoutlib.CACHE else None
    if path and os.path.exists(path):
        body = open(path, "rb").read()
        scoutlib.REUSED.append(name)
    else:
        scoutlib.REQUESTS += 1
        req = urllib.request.Request(url, headers={"User-Agent": scoutlib.UA, "Accept": "text/html, application/xhtml+xml", "Accept-Language": "eng"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
        time.sleep(0.5)
        if path:
            open(path, "wb").write(body)
    scoutlib.FETCHED[name] = {"url": url, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}
    return body


def celex(dec):
    m = re.match(r"^(\d{4})/(\d+)$", dec.strip())
    return f"3{m.group(1)}D{int(m.group(2)):04d}" if m else None

OJ_PAGES = ["low-voltage-lvd", "electromagnetic-compatibility-emc", "radio-equipment", "toy-safety", "lifts",
            "gas-appliances", "restriction-use-certain-hazardous-substances-rohs", "measuring-instruments-mid"]
dec_rows = collections.defaultdict(list)
all_decisions = set()
for r in eu_rows:
    for f in ("pub_decision", "wd_decision"):
        if celex(r[f]):
            all_decisions.add(r[f])
            if r["page"] in OJ_PAGES:
                dec_rows[r[f]].append(r)
oj_text, oj_err = {}, {}
for dec in sorted(dec_rows, key=lambda d: (int(d.split("/")[0]), int(d.split("/")[1]))):
    cx = celex(dec)
    try:
        b = get_cellar(f"cellar_{cx}.html", f"https://publications.europa.eu/resource/celex/{cx}")
    except Exception as e:
        oj_err[dec] = getattr(e, "code", None) and f"HTTP {e.code}" or type(e).__name__
        continue
    s = b.decode("utf-8", "replace")
    if not s.lstrip().startswith("<"):
        oj_err[dec] = "not html"
        continue
    oj_text[dec] = text_of(s)


def ntext(t):
    return norm(t)

oj_norm = {d: ntext(t) for d, t in oj_text.items()}
oj_confirmed_versions = set()


def present(c, t):
    """A component appears in normalised text as cited ('BASE/A1:2023') or in the consolidated form ('BASE+A1:2023')."""
    if c in t:
        return True
    m = re.match(r"^(.*?:\d{4})/(A\d+:\d{4})$", c)
    return bool(m) and re.search(re.escape(m.group(1)) + r"(?:\+A\d+:\d{4})*\+" + re.escape(m.group(2)) + r"(?![\d])", t) is not None
pub_checked = pub_all = wd_checked = wd_all = 0
pub_miss, wd_miss = [], []
for r in eu_rows:
    if r["page"] not in OJ_PAGES:
        continue
    for f, kind in (("pub_decision", "pub"), ("wd_decision", "wd")):
        d = r[f]
        if not celex(d) or d not in oj_norm:
            continue
        # a withdrawal decision names the withdrawn standard's base reference; a publication decision lists every part
        refs = [c for c in r["refs"] if "/AC" not in c] if kind == "pub" else r["refs"][:1]
        ok = all(present(c, oj_norm[d]) for c in refs)
        if kind == "pub":
            pub_all += 1; pub_checked += ok
            if not ok: pub_miss.append({"decision": d, "refs": refs, "missing": [c for c in refs if not present(c, oj_norm[d])]})
            elif r["refs"]: oj_confirmed_versions.add(version_key(r["refs"]))
        else:
            wd_all += 1; wd_checked += ok
            if not ok: wd_miss.append({"decision": d, "ref": refs})
# reverse: references in decision annexes absent from the EU summary lists
eu_norm_refs = set(eu_all_refs)
dec_refs = collections.Counter()
for d, t in oj_text.items():
    i = t.find("ANNEX")
    for m in re.finditer(r"\b((?:EN|HD)(?: ISO/IEC| IEC| ISO)? \d{2,5}(?:-\d+)*(?:-\d+)?:\d{4}(?:/A\d+:\d{4}|/AC:\d{4}(?:-\d+)?)?)", t[i if i >= 0 else 0:]):
        dec_refs[norm(m.group(1))] += 1
out["oj_decisions"] = {
    "distinct_decisions_cited_by_all_eu_lists": len(all_decisions),
    "lists_measured": OJ_PAGES,
    "decisions_cited_by_measured_lists": len(dec_rows),
    "fetched_english_xhtml": len(oj_text),
    "errors": oj_err,
    "chars_total": sum(len(t) for t in oj_text.values()),
    "chars_median": sorted(len(t) for t in oj_text.values())[len(oj_text) // 2] if oj_text else None,
    "decisions_with_restriction_wording": sum(1 for t in oj_text.values() if "does not confer a presumption" in t or "Restriction:" in t),
    "eu_rows_publication_decision_all_refs_in_text": f"{pub_checked}/{pub_all}",
    "eu_rows_withdrawal_decision_base_ref_in_text": f"{wd_checked}/{wd_all}",
    "publication_misses_sample": pub_miss[:12],
    "withdrawal_misses_sample": wd_miss[:12],
    "distinct_refs_in_decision_annexes": len(dec_refs),
    "decision_annex_refs_in_eu_lists": sum(1 for r in dec_refs if r in eu_norm_refs),
    "decision_annex_refs_absent_from_eu_lists_sample": sorted(r for r in dec_refs if r not in eu_norm_refs)[:15],
}

# ------------------------------------------------------------------ 3. UK designated standards (GOV.UK)
def ods_rows(body):
    x = zipfile.ZipFile(io.BytesIO(body)).read("content.xml").decode("utf-8")
    rows = []
    t = re.search(r"<table:table [^>]*>(.*?)</table:table>", x, flags=re.S).group(1)
    for r in re.findall(r"<table:table-row[^>]*>(.*?)</table:table-row>", t, flags=re.S):
        cells = []
        for m in re.finditer(r"<table:table-cell([^>]*?)(?:/>|>(.*?)</table:table-cell>)|<table:covered-table-cell[^>]*?(?:/>|>.*?</table:covered-table-cell>)", r, flags=re.S):
            attrs, inner = m.group(1) or "", m.group(2) or ""
            rep = re.search(r'number-columns-repeated="(\d+)"', attrs)
            paras = re.findall(r"<text:p[^>]*>(.*?)</text:p>", inner, flags=re.S)
            val = "\n".join(html.unescape(re.sub(r"<text:s[^>]*/>", " ", re.sub(r"<(?!text:s)[^>]+>", "", p))) for p in paras)
            cells.extend([val] * min(int(rep.group(1)) if rep else 1, 30))
        while cells and not cells[-1]:
            cells.pop()
        if cells:
            rows.append(cells)
    return rows

srch = json.loads(get("govuk_search.json", "https://www.gov.uk/api/search.json?q=%22designated+standards%22&count=200&fields=title,link,format,public_timestamp"))
uk_pubs = sorted({r["link"] for r in srch["results"] if r["link"].startswith("/government/publications/designated-standards")})
uk_rows, uk_meta, notice_pdfs = [], {}, []
for link in uk_pubs:
    slug = link.rsplit("/", 1)[1]
    body, err = try_get(f"govuk_{slug}.json", "https://www.gov.uk/api/content" + link)
    if body is None:
        uk_meta[slug] = {"error": err}
        continue
    d = json.loads(body)
    att = d.get("details", {}).get("attachments", [])
    lists = [a for a in att if "consolidated list" in (a.get("title") or "").lower() and (a.get("url") or "").endswith((".ods", ".xlsx"))]
    notices = [a for a in att if "notice of publication" in (a.get("title") or "").lower() and (a.get("url") or "").endswith(".pdf")]
    m = {"title": d.get("title"), "updated_at": d.get("updated_at"), "attachments": len(att), "consolidated_lists": len(lists), "notice_pdfs": len(notices)}
    uk_meta[slug] = m
    if notices:
        notice_pdfs.append((slug, notices[0]))
    if not lists:
        continue
    a = lists[0]
    m["list_title"] = a.get("title")
    lb, err = try_get(f"govuk_{slug}_list" + os.path.splitext(a["url"])[1], a["url"])
    if lb is None:
        m["list_error"] = err
        continue
    rows = ods_rows(lb) if a["url"].endswith(".ods") else xlsx_rows(lb)
    header, layout, recs = parse_list(rows)
    if header is None:
        m["list_error"] = "no header row"
        continue
    m["header"], m["layout"], m["rows"] = header, layout, len(recs)
    for rec in recs:
        rec.update(publication=slug, notice=rec["pub_oj"] or None, removal_notice=rec["wd_oj"] or None, restriction=rec["notes"] or None)
        uk_rows.append(rec)

uk_leg = collections.Counter(r["legislation"] for r in uk_rows)
out["uk_lists"] = {
    "publications": len(uk_pubs),
    "publications_with_consolidated_list": sum(1 for v in uk_meta.values() if v.get("consolidated_lists")),
    "publications_without_consolidated_list": sorted(k for k, v in uk_meta.items() if not v.get("consolidated_lists")),
    "rows": len(uk_rows),
    "rows_in_force": sum(1 for r in uk_rows if in_force(r)),
    "rows_with_restriction": sum(1 for r in uk_rows if r["restriction"]),
    "rows_citing_superseded_standard": sum(1 for r in uk_rows if r.get("superseded")),
    "layouts": dict(collections.Counter(v.get("layout") for v in uk_meta.values() if v.get("layout"))),
    "distinct_reference_components": len({c for r in uk_rows for c in r["refs"]}),
    "legislation_values": len(uk_leg),
    "rows_by_legislation_top": dict(uk_leg.most_common(12)),
    "publications_detail": uk_meta,
}

# notice-of-publication PDFs (free text): the newest notice of 10 publications
pdf_meta = []
for slug, a in sorted(notice_pdfs)[:: max(1, len(notice_pdfs) // 10)][:10]:
    pb, err = try_get(f"govuk_{slug}_notice.pdf", a["url"])
    if pb is None:
        pdf_meta.append({"publication": slug, "error": err})
        continue
    txt = subprocess.run(["pdftotext", "-layout", "-", "-"], input=pb, capture_output=True, timeout=120).stdout.decode("utf-8", "replace")
    refs = {norm(x) for x in re.findall(r"\b((?:EN|HD)(?: ISO/IEC| IEC| ISO)? \d{2,5}(?:-\d+)*:\d{4}(?:/A\d+:\d{4})?)", txt)}
    uk_all = {c for r in uk_rows for c in r["refs"]}
    nn = (re.search(r"\b(\d{4}/\d{2})\b", txt) or [None])[0]
    ntxt = norm(txt)
    cited = [r for r in uk_rows if r["publication"] == slug and r["notice"] == nn and r["refs"]] if nn else []
    pdf_meta.append({"publication": slug, "title": a.get("title"), "bytes": len(pb), "chars": len(txt),
                     "list_rows_citing_this_notice": len(cited),
                     "list_rows_citing_this_notice_with_base_reference_in_pdf": sum(1 for r in cited if r["refs"][0] in ntxt),
                     "notice_number": (re.search(r"\b(\d{4}/\d{2})\b", txt) or [None])[0],
                     "refs": len(refs), "refs_in_consolidated_lists": sum(1 for x in refs if x in uk_all),
                     "mentions_restriction": "restriction" in txt.lower()})
out["uk_notice_pdfs"] = pdf_meta

# ------------------------------------------------------------------ join EU <-> UK on the cited reference number
eu_by_version = collections.defaultdict(list)
for r in eu_rows:
    if r["refs"]:
        eu_by_version[version_key(r["refs"])].append(r)
eu_bases = {r["refs"][0] for r in eu_rows if r["refs"]}
uk_by_version = collections.defaultdict(list)
for r in uk_rows:
    if r["refs"]:
        uk_by_version[version_key(r["refs"])].append(r)
uk_inforce = [r for r in uk_rows if r["refs"] and in_force(r)]
v_match = [r for r in uk_inforce if version_key(r["refs"]) in eu_by_version]
b_match = [r for r in uk_inforce if r["refs"][0] in eu_bases]
eu_inforce = [r for r in eu_rows if r["refs"] and in_force(r)]
eu_in_uk = [r for r in eu_inforce if version_key(r["refs"]) in uk_by_version]
both_inforce = [r for r in uk_inforce if any(in_force(e) for e in eu_by_version.get(version_key(r["refs"]), []))]
# date agreement where the UK cites a version first published by the EU after 2021-01-01
later = []
for r in v_match:
    eus = eu_by_version[version_key(r["refs"])]
    first_eu = min((e["start"] for e in eus if e["start"] and re.match(r"\d{4}-", e["start"])), default=None)
    if first_eu and first_eu >= "2021-01-01" and r["start"]:
        later.append((r["start"] >= first_eu, (r["start"] and first_eu and r["start"] > first_eu)))
out["join_eu_uk"] = {
    "uk_rows_in_force": len(uk_inforce),
    "uk_in_force_rows_whose_exact_version_is_in_an_eu_list": f"{len(v_match)}/{len(uk_inforce)}",
    "uk_in_force_rows_whose_base_reference_is_in_an_eu_list": f"{len(b_match)}/{len(uk_inforce)}",
    "eu_rows_in_force": len(eu_inforce),
    "eu_in_force_rows_whose_exact_version_is_in_the_uk_lists": f"{len(eu_in_uk)}/{len(eu_inforce)}",
    "uk_in_force_rows_whose_version_is_also_in_force_in_the_eu": f"{len(both_inforce)}/{len(uk_inforce)}",
    "uk_versions_first_designated_after_eu_citation_post_2021": f"{sum(1 for _, gt in later if gt)}/{len(later)}",
    "eu_versions_confirmed_in_oj_decision_text_also_in_uk_lists": f"{sum(1 for v in oj_confirmed_versions if v in uk_by_version)}/{len(oj_confirmed_versions)}",
    "uk_in_force_rows_not_in_eu_sample": [r["refs"][0] + " | " + r["publication"] for r in uk_inforce if version_key(r["refs"]) not in eu_by_version][:15],
}

# target question
def find(rows, base):
    return [{k: r.get(k) for k in ("legislation", "refs", "start", "end", "pub_decision", "wd_decision", "notice", "removal_notice", "notes", "restriction")} for r in rows if r["refs"] and r["refs"][0] == base]
out["target_question"] = {
    "EN IEC 62368-1:2020 in EU lists": find(eu_rows, "EN IEC 62368-1:2020"),
    "EN 62368-1:2014 in EU lists": find(eu_rows, "EN 62368-1:2014"),
    "EN IEC 62368-1:2020 in UK lists": find(uk_rows, "EN IEC 62368-1:2020"),
    "EN 62368-1:2014 in UK lists": find(uk_rows, "EN 62368-1:2014"),
    "EN 60335-1:2012 in EU LVD (latest)": find([r for r in eu_rows if r["page"] == "low-voltage-lvd"], "EN 60335-1:2012")[-1:],
    "EN 60335-1:2012 in UK LV (latest)": find([r for r in uk_rows if r["publication"] == "designated-standards-low-voltage"], "EN 60335-1:2012")[-1:],
}

# ------------------------------------------------------------------ 4. FDA recognised consensus standards
fr = json.loads(get("fr_fda_list.json", "https://www.federalregister.gov/api/v1/documents.json?" + urllib.parse.urlencode([
    ("per_page", "100"), ("order", "newest"), ("conditions[agencies][]", "food-and-drug-administration"),
    ("conditions[term]", '"Modifications to the List of Recognized Standards"'),
    ("fields[]", "title"), ("fields[]", "publication_date"), ("fields[]", "document_number"), ("fields[]", "type")])))
fr_docs = [d for d in fr["results"] if "List of Recognized Standards" in d["title"]]
N_FR = 6
fr_entries, fr_meta = [], []
for d in fr_docs[:N_FR]:
    b, err = try_get(f"govinfo_{d['document_number']}.htm", f"https://www.govinfo.gov/content/pkg/FR-{d['publication_date']}/html/{d['document_number']}.htm")
    if b is None:
        fr_meta.append({"doc": d["document_number"], "error": err})
        continue
    t = html.unescape(re.sub(r"<[^>]+>", "", b.decode("utf-8", "replace")))
    lst = re.search(r"Recognition List Number:?\s*(\d+)", t)
    # table rows: a recognition number (n-nnn) at the start of a row, then a designation
    ents = []
    for m in re.finditer(r"^\s*(?:(\d{1,2}-\d{1,3})\.*\s+)?(\d{1,2}-\d{1,3})\s+((?:ANSI/)?(?:AAMI|ASTM|ISO|IEC|ASME|UL|NEMA|CLSI|IEEE|ANSI|ADA|USP|NFPA|ASA|AIUM|DICOM|ISO/IEEE|IEC/IEEE|ISO/IEC|ISO/TS|IEC/TR|ISO/TR|ANSI/AAMI|NCPDP|ANSI/UL|ICRU|NIST|HL7|ASQ|ASTM/ISO)[^\n]{0,60})", t, flags=re.M):
        ents.append({"old": m.group(1), "rec": m.group(2), "designation": re.sub(r"\s+", " ", m.group(3)).strip()})
    fr_meta.append({"doc": d["document_number"], "date": d["publication_date"], "recognition_list": lst.group(1) if lst else None,
                    "chars": len(t), "entries_parsed": len(ents)})
    for e in ents:
        e.update(doc=d["document_number"], date=d["publication_date"])
        fr_entries.append(e)


def intl_base(ref):
    """'EN ISO 10993-1:2020' / 'ISO 10993-1 Sixth edition 2025-11' -> 'ISO 10993-1' (organisation + number + part)."""
    r = norm(ref)
    r = re.sub(r"^(?:ANSI/AAMI/|ANSI/AAMI |AAMI/|ANSI/)", "", r)
    m = re.match(r"^(?:EN )?((?:ISO/IEC|IEC/IEEE|ISO/IEEE|ISO|IEC)(?:/TS|/TR)? \d{3,5}(?:-\d+)*)", r)
    return m.group(1) if m else None

MED_PAGES = {"medical-devices", "medical-devices-old", "iv-diagnostic-medical-devices", "iv-diagnostic-medical-devices-old", "implantable-medical-devices"}
eu_med = collections.defaultdict(list)
for r in eu_rows:
    if r["page"] in MED_PAGES and r["refs"]:
        b = intl_base(r["refs"][0])
        if b:
            eu_med[b].append(r)
fr_with_base = [e for e in fr_entries if intl_base(e["designation"])]
fr_match = [e for e in fr_with_base if intl_base(e["designation"]) in eu_med]
out["fda_fr_notices"] = {
    "fr_api_notices_listed": len(fr_docs), "first": fr_docs[-1]["publication_date"] if fr_docs else None,
    "last": fr_docs[0]["publication_date"] if fr_docs else None,
    "texts_measured": fr_meta,
    "entries_parsed": len(fr_entries),
    "entries_with_iso_iec_base": len(fr_with_base),
    "eu_medical_device_list_bases": len(eu_med),
    "entries_whose_iso_iec_base_is_in_an_eu_medical_device_list": f"{len(fr_match)}/{len(fr_with_base)}",
    "match_sample": [{"fda": e["designation"], "rec": e["rec"], "doc": e["doc"], "eu": eu_med[intl_base(e["designation"])][-1]["refs"][0],
                      "eu_page": eu_med[intl_base(e["designation"])][-1]["page"]} for e in fr_match[:: max(1, len(fr_match) // 12)][:12]],
}
# FDA Recognized Consensus Standards database: one search per standard number, for 12 numbers picked evenly from the
# ISO/IEC numbers in the EU medical-device lists (an unfiltered search or a page size of 500+ answers HTTP 503, and
# single searches answered 503 intermittently on 2026-12-21; a failed search is recorded, retried only on a later run).
FDA = "https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfStandards/"
nums = sorted({re.sub(r"^\D+", "", b).split("-")[0] for b in eu_med})
picked = nums[:: max(1, len(nums) // 12)][:12]
ROW = re.compile(r'<td[^>]*rowspan="[12]"[^>]*>\s*([^<]*?)\s*</td>\s*<td[^>]*rowspan="[12]"[^>]*>\s*([^<]*?)\s*</td>\s*<td[^>]*rowspan="[12]"[^>]*>\s*([^<]*?)\s*</td>\s*'
                 r'<td[^>]*rowspan="[12]"[^>]*>\s*([^<]*?)\s*</td>\s*<td[^>]*>\s*([^<]*?)\s*</td>\s*<td[^>]*>\s*([^<]*?)\s*</td>\s*<td[^>]*>\s*<a[^>]*standard__identification_no=(\d+)"[^>]*>\s*<span[^>]*>([^<]*)</span>', re.S)
fda_rows, fda_err = [], {}
for n in picked:
    name = f"fda_results_{n}.html"
    if not (scoutlib.CACHE and os.path.exists(os.path.join(scoutlib.CACHE, name))):
        time.sleep(4)
    b, err = try_get(name, FDA + "results.cfm?referencenumber=" + n)
    if b is None:
        fda_err[n] = err
        continue
    for m in ROW.finditer(b.decode("utf-8", "replace")):
        date, stg, rec, extent, org, desig, sid, title = (html.unescape(x).strip() for x in m.groups())
        fda_rows.append({"query": n, "date": date, "stg": stg, "rec": rec, "extent": extent, "designation": f"{org} {desig}".strip(),
                         "id": sid, "title": re.sub(r"\s+", " ", title)})
fda_recs = {r["rec"] for r in fda_rows}
answered = [n for n in picked if n not in fda_err]
fr_in_scope = [e for e in fr_entries if intl_base(e["designation"]) and re.sub(r"^\D+", "", intl_base(e["designation"])).split("-")[0] in answered]
fr_rec_match = [e for e in fr_in_scope if e["rec"] in fda_recs]


def fda_base(r):
    return intl_base(r["designation"].replace("ISO TS", "ISO/TS").replace("ISO TR", "ISO/TR"))


def year_of(s):
    m = re.search(r"(?:edition |:)((?:19|20)\d{2})", s)
    return m.group(1) if m else None

db_base_match, db_same_year = [], []
for r in fda_rows:
    b = fda_base(r)
    if b and b in eu_med:
        eu_years = {year_of(e["refs"][0]) for e in eu_med[b]}
        db_base_match.append(r)
        if year_of(r["designation"]) in eu_years:
            db_same_year.append(r)
db_with_base = [r for r in fda_rows if fda_base(r)]
out["fda_database"] = {
    "numbers_queried": picked, "errors": fda_err,
    "rows": len(fda_rows), "distinct_recognition_numbers": len(fda_recs),
    "extent": dict(collections.Counter(r["extent"] for r in fda_rows)),
    "rows_with_iso_iec_base": len(db_with_base),
    "rows_whose_iso_iec_base_is_in_an_eu_medical_device_list": f"{len(db_base_match)}/{len(db_with_base)}",
    "of_which_same_edition_year_as_an_eu_row": f"{len(db_same_year)}/{len(db_base_match)}",
    "numbers_answered": answered,
    "fr_entries_for_answered_numbers_whose_recognition_number_is_in_the_database": f"{len(fr_rec_match)}/{len(fr_in_scope)}",
    "fr_entries_not_found_sample": [e["rec"] + " " + e["designation"] for e in fr_in_scope if e["rec"] not in fda_recs][:10],
    "unfiltered_search_status": status(FDA + "results.cfm?start_search=1&referencenumber=&pagenum=2000"),
}

# ------------------------------------------------------------------ 5. US probes
out["osha_nrtl_test_standards_status"] = status("https://www.osha.gov/nationally-recognized-testing-laboratory-program/current-list-of-appropriate-test-standards")
cp, err = try_get("cpsc_gcc_rules.html", "https://www.cpsc.gov/Business--Manufacturing/Testing-Certification/Lab-Accreditation/Rules-Requiring-a-General-Certificate-of-Conformity")
if cp is not None:
    ct = text_of(cp.decode("utf-8", "replace"))
    out["cpsc_gcc_rules"] = {"cfr_citations": len(re.findall(r"16 CFR (?:part|§) ?\d+", ct)), "astm_designations": len(re.findall(r"ASTM [A-Z]\d+", ct)),
                             "current_as_of": (re.search(r"This list is current as of ([A-Z][a-z]+ \d+, \d{4})", ct) or [None, None])[1]}
else:
    out["cpsc_gcc_rules"] = {"error": err}

# ------------------------------------------------------------------ 6. terms
out["terms"] = {
    "commission": termslib.check("terms_commission.html", "https://commission.europa.eu/legal-notice_en", [
        "Unless otherwise indicated (e.g. in individual copyright notices), content owned by the EU on this website is licensed under the Creative Commons Attribution 4.0 International (CC BY 4.0) licence",
        "This means that reuse is allowed, provided appropriate credit is given and changes are indicated."], ("reuse", "licence")),
    "publications_office": termslib.check("terms_op.html", "https://op.europa.eu/en/web/about-us/legal-notices/publications-office-of-the-european-union-copyright", [
        "The editorial content of this website, which is owned by the EU, is licensed under the Creative Commons Attribution 4.0 International licence",
        "This means that you can reuse it provided you acknowledge the source and indicate any changes you have made."], ("reuse", "licence")),
    "govuk": termslib.check("terms_govuk.html", "https://www.gov.uk/help/terms-conditions", [
        "Most content on GOV.UK is subject to Crown copyright protection and is published under the Open Government Licence"], ("licence",)),
    "ogl": termslib.check("terms_ogl.html", "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/", [
        "exploit the Information commercially and non-commercially for example, by combining it with other Information, or by including it in your own product or application"], ()),
    "govinfo": termslib.check("terms_govinfo.html", "https://www.govinfo.gov/about/policies", [
        "Copyright protection under this title is not available for any work of the United States Government"], ("copyright",)),
    "fda": termslib.check("terms_fda.html", "https://www.fda.gov/about-fda/about-website/website-policies", [
        "They are in the public domain and may be republished, reprinted and otherwise used freely by anyone without the need to obtain permission from FDA."], ("public domain",)),
}

# ------------------------------------------------------------------ samples for the hand check (deterministic picks)
def pick(lst, n):
    return lst[:: max(1, len(lst) // n)][:n]
out["handcheck_candidates"] = {
    "eu_uk_version_matches": [{"uk": r["refs"], "uk_title": r["title"], "uk_legislation": r["legislation"], "uk_publication": r["publication"], "uk_start": r["start"], "uk_notice": r["notice"],
                               "eu_title": eu_by_version[version_key(r["refs"])][-1]["title"],
                               "eu": eu_by_version[version_key(r["refs"])][-1]["refs"], "eu_legislation": eu_by_version[version_key(r["refs"])][-1]["legislation"],
                               "eu_start": eu_by_version[version_key(r["refs"])][-1]["start"], "eu_decision": eu_by_version[version_key(r["refs"])][-1]["pub_decision"]}
                              for r in pick(v_match, 10)],
    "fda_db_eu_same_year": [{"fda": r["designation"], "fda_rec": r["rec"], "fda_id": r["id"], "fda_title": r["title"], "fda_date": r["date"],
                             "eu": [e["refs"][0] for e in eu_med[fda_base(r)]], "eu_titles": sorted({e["title"] for e in eu_med[fda_base(r)]}),
                             "eu_pages": sorted({e["page"] for e in eu_med[fda_base(r)]})} for r in pick(db_same_year, 8)],
    "fr_db_recognition_matches": [{"fr": e["designation"], "rec": e["rec"], "doc": e["doc"], "db": [ (r["designation"], r["title"], r["date"]) for r in fda_rows if r["rec"] == e["rec"]][:1]} for e in pick(fr_rec_match, 6)],
    "eu_oj_rows": [{"refs": r["refs"], "decision": r["pub_decision"], "legislation": r["legislation"], "start": r["start"], "title": r["title"],
                    "decision_heading": oj_text[r["pub_decision"]][:260],
                    "decision_span": (lambda t, i: t[max(0, i - 20):i + 200] if i >= 0 else None)(oj_text[r["pub_decision"]], oj_text[r["pub_decision"]].find(r["refs"][0].split(":")[0]))}
                   for r in pick([r for r in eu_rows if r["page"] in OJ_PAGES and r["pub_decision"] in oj_text], 8)],
}
write(__file__, out)
