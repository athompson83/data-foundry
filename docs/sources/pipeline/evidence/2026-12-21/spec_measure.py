"""Round 45 (2026-12-21) scout: spectrum-frequency-allocations (one radio frequency band allocation in a national or
regional table of frequency allocations). Stdlib only, plus the system `pdftotext` for the two PDFs when present.

Run from this directory: SCOUT_CACHE=<dir> python3 spec_measure.py  -> spec_measure.json

Members measured live:
  1. eCFR 47 CFR 2.106 (Office of the Federal Register): the section XML at the latest eCFR date. The allocation table
     itself is printed as GIF images; the 957 footnotes (5.xxx international, US, NG, G) are text paragraphs.
  2. FCC Online Table of Frequency Allocations (transition.fcc.gov PDF, FCC Office of Engineering and Technology):
     International Region 1/2/3 columns, Federal and Non-Federal columns, FCC rule parts, and the footnote texts.
  3. ISED Canadian Table of Frequency Allocations 2026: the JSON files behind the ISED page (table, footnotes).
  4. CEPT ECC ECA Table (ERC Report 25) as the EFIS CSV export, and the EFIS national-table search for the United
     Kingdom (the Ofcom UK FAT itself answers HTTP 403 behind a Cloudflare challenge).
  5. ACMA Australian Radiofrequency Spectrum Plan (2025 Update) 2021, compilation F2025C01105, as the Word file from
     the Federal Register of Legislation API (acma.gov.au answers HTTP 403).
  6. New Zealand RSM PIB 21 Table of Radio Spectrum Usage (PDF) and the RSM copyright page.
Terms read: ISED terms and conditions, ITU terms of use and the ITU-R Radio Regulations publication page, RSM copyright,
govinfo policies. Status checks: Ofcom UK FAT, acma.gov.au, NTIA Redbook page.
"""
import csv, difflib, html, io, json, re, shutil, subprocess, unicodedata, urllib.parse, zipfile
from collections import Counter

import scoutlib
from scoutlib import get, getz, post, status, write
import termslib

out = {"round": "2026-12-21", "dataset": "spectrum-frequency-allocations"}
UNIT = {"Hz": 1, "kHz": 10**3, "MHz": 10**6, "GHz": 10**9}


def text(markup):
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", markup, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()


def pdftext(body):
    if not shutil.which("pdftotext"):
        return None
    return subprocess.run(["pdftotext", "-layout", "-", "-"], input=body, capture_output=True, timeout=300).stdout.decode("utf-8", "replace")


def hz(value, unit):
    """'3 400' or '8.3' in unit -> integer Hz (band edges are exact decimals)."""
    v = value.replace("\xa0", "").replace(" ", "").replace(",", ".")
    whole, _, frac = v.partition(".")
    scale = UNIT[unit]
    return int(whole or 0) * scale + (int(frac.ljust(len(str(scale)) - 1, "0")[: len(str(scale)) - 1] or 0) if frac else 0)


def dash(s):
    return re.sub(r"[\u2010-\u2015\u2212]", "-", s.replace("\xa0", " "))


def norm_service(name):
    """Service name without footnotes, upper case, single spaces, normalised dashes."""
    s = dash(name)
    s = re.sub(r"\(\s*(?:5\.\d+[A-Z]*|[A-Z]{1,3}\d+[A-Z]*)(?:\s*,\s*(?:5\.\d+[A-Z]*|[A-Z]{1,3}\d+[A-Z]*))*\s*\)", " ", s)
    s = re.sub(r"\b(?:5\.)?\d{2,3}[A-Z]{0,2}\b|\bAUS\d+[A-Z]*\b", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" ,;")
    return s.upper()


def expand(services):
    """'RADIONAVIGATION-SATELLITE (SPACE-TO-EARTH) (SPACE-TO-SPACE)' is two entries in tables that list each direction."""
    out_ = []
    for name, prim in services:
        dirs = re.findall(r"\((?:SPACE|EARTH)-TO-(?:SPACE|EARTH)\)", name)
        if len(dirs) > 1:
            base = name[: name.find(dirs[0])].strip()
            out_ += [(f"{base} {d}", prim) for d in dirs]
        else:
            out_.append((name, prim))
    return sorted(set(out_))


def is_primary(name):
    first = re.sub(r"[^A-Za-z]", "", dash(name).split(" ")[0].split("-")[0])
    return bool(first) and first.isupper() and len(first) > 1


def ftext(s):
    return re.sub(r"\s+", " ", re.sub(r"\((?:WRC|FCC)[^)]*\)", " ", dash(s))).strip().lower()


# ---------------------------------------------------------------- 1. eCFR 47 CFR 2.106 (footnote texts)
titles = json.loads(getz("ecfr_titles.json", "https://www.ecfr.gov/api/versioner/v1/titles.json"))
t47 = [t for t in titles["titles"] if t["number"] == 47][0]
date = t47["up_to_date_as_of"]
x = getz("ecfr_2106.xml", f"https://www.ecfr.gov/api/versioner/v1/full/{date}/title-47.xml?part=2&section=2.106").decode("utf-8")
paras = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", p))).strip() for p in re.findall(r"<P>(.*?)</P>", x, re.S)]
ecfr_fn = {}
for p in paras:
    m = re.match(r"\((?:\d+|[ivxlc]+)\)\s+((?:5\.\d+[A-Z]*)|(?:US\d+[A-Z]*)|(?:NG\d+[A-Z]*)|(?:G\d+[A-Z]*))\s+(.*)", p)
    if m and m.group(1) not in ecfr_fn:
        ecfr_fn[m.group(1)] = m.group(2)
kind = lambda f: "5." if f.startswith("5.") else re.match(r"[A-Z]+", f).group(0)
out["ecfr_2106"] = {
    "up_to_date_as_of": date, "latest_amended_on": t47["latest_amended_on"],
    "table_images": x.count("<img"), "text_tables": x.count("<TABLE"), "paragraphs": len(paras),
    "footnotes": len(ecfr_fn), "footnotes_by_kind": dict(Counter(kind(f) for f in ecfr_fn)),
    "footnote_chars_median": sorted(len(v) for v in ecfr_fn.values())[len(ecfr_fn) // 2],
    "sample_5_434": ecfr_fn.get("5.434", "")[:300], "sample_US433": ecfr_fn.get("US433", "")[:300],
}

# ---------------------------------------------------------------- 2. FCC Online Table PDF
# transition.fcc.gov answered HTTP 200 to a manual curl probe with the declared User-Agent on 2026-12-21 (2,125,394 bytes,
# sha256 c173b536...), but HTTP 403 to this Python client with the same User-Agent. The 403 is not worked around: the
# script reuses the body from the same-day cache (SCOUT_CACHE/fcctable.pdf, the curl probe's body) and records the
# Python client's status separately. Without that cache file the FCC member is reported as unavailable.
fcc_python_status = status("https://transition.fcc.gov/oet/spectrum/table/fcctable.pdf")
fccpdf, fcc_err = scoutlib.try_get("fcctable.pdf", "https://transition.fcc.gov/oet/spectrum/table/fcctable.pdf")
ft = pdftext(fccpdf) if fccpdf else None
fcc = {"python_client_status": fcc_python_status, "fetch_error": fcc_err, "bytes": len(fccpdf) if fccpdf else None,
       "body_source": "same-day cache (manual curl probe, HTTP 200)" if fccpdf and "fcctable.pdf" in scoutlib.REUSED else "live"}
if ft:
    pages = ft.split("\f")
    rev = re.search(r"Revised on ([A-Z][a-z]+ \d{1,2}, \d{4})", ft)
    table_pages = [p for p in pages if p.lstrip().startswith("Table of Frequency Allocations") or "\nTable of Frequency Allocations" in p[:400]]
    ranges = [re.search(r"Table of Frequency Allocations\s+(\S+ \S+)", p).group(1) for p in table_pages if re.search(r"Table of Frequency Allocations\s+(\S+ \S+)", p)]
    cited = Counter()
    for p in table_pages:
        for tok in re.findall(r"(?<![\w.])(5\.\d{2,3}[A-Z]{0,2}|US\d{1,3}[A-Z]{0,2}|NG\d{1,3}[A-Z]{0,2}|G\d{1,3}[A-Z]?)(?![\w.])", p):
            cited[tok] += 1
    # footnote definitions after the table: a line that starts with the footnote number followed by text
    defs = set(re.findall(r"(?m)^\s{0,6}(5\.\d{2,3}[A-Z]{0,2}|US\d{1,3}[A-Z]{0,2}|NG\d{1,3}[A-Z]{0,2}|G\d{1,3}[A-Z]?)\s+[A-Z(]", "\n".join(pages[len(table_pages):])))
    in_ecfr = [c for c in cited if c in ecfr_fn]
    snippet = ""
    for p in table_pages:
        if "3600-5460 MHz" in p[:300]:
            snippet = "\n".join(l.rstrip() for l in p.splitlines()[:32])
    fcc.update({
        "pages": ft.count("\f"), "revised_on": rev.group(1) if rev else None, "table_pages": len(table_pages),
        "table_page_ranges_first_last": [ranges[0], ranges[-1]] if ranges else [],
        "distinct_footnotes_cited_in_table": len(cited), "citations_in_table": sum(cited.values()),
        "cited_by_kind": dict(Counter(kind(c) for c in cited)),
        "footnote_definitions_after_table": len(defs),
        "cited_with_ecfr_text": len(in_ecfr), "cited_without_ecfr_text": sorted(set(cited) - set(ecfr_fn))[:40],
        "ecfr_footnotes_not_cited_in_2022_table": len(set(ecfr_fn) - set(cited)),
        "ecfr_footnotes_not_cited_sample": sorted(set(ecfr_fn) - set(cited))[:25],
        "page_3600_5460_MHz_head": snippet,
    })
out["fcc_online_table"] = fcc

# ---------------------------------------------------------------- 3. ISED CTFA (JSON behind the page)
CTFA = "https://ised-isde.canada.ca/site/spectrum-management-telecommunications/sites/default/files/documents/"
page = get("ctfa_page.html", "https://ised-isde.canada.ca/site/spectrum-management-telecommunications/en/spectrum-allocation/canadian-table-frequency-allocations-sf10759").decode("utf-8", "replace")
ctab = json.loads(get("ctfa_table_2026.json", CTFA + "ctfa_table_2026.json?open"))["data"]
cfn = json.loads(get("ctfa_footnotes_2026.json", CTFA + "ctfa_footnotes_2026.json?open"))["data"]
crows = []
for r in ctab:
    try:
        lo, hi = hz(r["low(kHz)"], "kHz"), hz(r["high(kHz)"], "kHz")
    except (ValueError, KeyError):
        continue
    parts = [s.strip() for s in r["services(EN)"].split(";") if s.strip()]
    services = [(norm_service(re.sub(r"\[.*?\]", "", s)), is_primary(s)) for s in parts if not s.startswith("[") and "Not allocated" not in s]
    refs = re.findall(r"5\.\d+[A-Z]*|C\d+[A-Z]*", r["services(EN)"])
    crows.append({"lo": lo, "hi": hi, "services": services, "refs": refs, "range": r["frequencyRange"]})
cfn_ids = {f["reference"]: f["footnote"] for f in cfn}
out["ised_ctfa"] = {
    "page_title": re.search(r"<title>(.*?)</title>", page, re.S).group(1).strip(),
    "page_date_modified": (re.search(r"Date modified:\s*<time[^>]*>([\d-]+)", page) or re.search(r"(\d{4}-\d{2}-\d{2})</time>", page) or [None, None])[1],
    "bands": len(crows), "bands_raw": len(ctab), "first_band": crows[0]["range"], "last_band": crows[-1]["range"],
    "service_entries": sum(len(r["services"]) for r in crows), "primary_entries": sum(sum(1 for s in r["services"] if s[1]) for r in crows),
    "footnote_citations": sum(len(r["refs"]) for r in crows),
    "footnotes": len(cfn), "footnotes_by_kind": dict(Counter("5." if f["reference"].startswith("5.") else f["reference"][:1] for f in cfn)),
    "bands_3500_3700_MHz": [{"range": r["range"], "services": r["services"], "refs": r["refs"]} for r in crows if 3.45e9 <= r["lo"] < 3.7e9],
}

# ---------------------------------------------------------------- 4. CEPT ECA table CSV and EFIS UK national table
eca_raw = get("eca_table.csv", "https://efis.cept.org/reports/ReportDownloader?reportid=3").decode("utf-8-sig")
eca_rows = [r for r in csv.reader(io.StringIO(eca_raw), delimiter=";") if r and any(c.strip() for c in r)]
header, eca_rows = eca_rows[0], eca_rows[1:]


def eca_hz(s):
    m = re.match(r"([\d.]+)\s*(Hz|kHz|MHz|GHz)", s.strip())
    return hz(m.group(1), m.group(2)) if m else None


def eca_services(cell):
    # "FIXED, FIXED-SATELLITE (space-to-Earth), MOBILE except aeronautical mobile(5.430A), Radiolocation"
    parts = re.split(r",\s*(?![^()]*\))", cell)
    return [(norm_service(p), is_primary(p)) for p in parts if p.strip() and "Not allocated" not in p]


eca_bands = {}
for r in eca_rows:
    lo, hi = eca_hz(r[0]), eca_hz(r[1])
    if lo is None or hi is None:
        continue
    b = eca_bands.setdefault((lo, hi), {"r1": r[2], "r1_fn": r[3], "eca": r[4], "eca_fn": r[5], "apps": set()})
    if r[7]:
        b["apps"].add(r[7])
eca_cited = Counter()
for b in eca_bands.values():
    for tok in re.findall(r"5\.\d{2,3}[A-Z]{0,2}", b["r1"] + " " + b["r1_fn"] + " " + b["eca"] + " " + b["eca_fn"]):
        eca_cited[tok] += 1
eca_eca_fn = set(re.findall(r"ECA\d+[A-Z]?", " ".join(b["eca_fn"] + " " + b["eca"] for b in eca_bands.values())))
docdb = text(get("erc_report25_docdb.html", "https://docdb.cept.org/document/593").decode("utf-8", "replace"))
out["cept_eca"] = {
    "csv_header": header, "csv_rows": len(eca_rows), "bands": len(eca_bands),
    "first_band_hz": min(eca_bands)[0], "last_band_upper_hz": max(k[1] for k in eca_bands),
    "bands_with_applications": sum(1 for b in eca_bands.values() if b["apps"]),
    "distinct_rr_footnotes_cited": len(eca_cited), "distinct_eca_footnotes_cited": len(eca_eca_fn),
    "erc_report25_published": (re.search(r"Published Date (\d{2}-\d{2}-\d{4})", docdb) or [None, None])[1],
    "erc_report25_versions_listed": len(re.findall(r"\[ \d{2}-\d{2}-\d{4} \]", docdb)),
    "bands_3400_3800_MHz": [{"lo_hz": k[0], "hi_hz": k[1], "rr_region1": v["r1"], "rr_band_fn": v["r1_fn"], "eca": v["eca"], "eca_fn": v["eca_fn"], "applications": sorted(v["apps"])}
                             for k, v in sorted(eca_bands.items()) if 3.4e9 <= k[0] < 3.8e9],
}

uk = post("efis_uk_3400_3800.html", "https://efis.cept.org/view/search-general.do",
          {"command": "search", "low": "3400", "high": "3800", "unit": "MHz", "user": "42"}).decode("utf-8", "replace")
segs = [re.sub(r"\s+", " ", html.unescape(s)).strip() for s in re.findall(r'<th class="white-space:nowrap">(.*?)</th>', uk, re.S)]
entries = []
tb = uk[uk.find("<tbody>"):uk.find("</tbody>")]
for tr in re.findall(r"<tr>(.*?)</tr>", tb, re.S):
    tds = re.findall(r"<td([^>]*)>(.*?)</td>", tr, re.S)[1:]
    for i, (attrs, inner) in enumerate(tds):
        t = text(inner)
        if not t:
            continue
        rc = re.search(r'rowcount="(\d+)"', attrs)
        span = int(rc.group(1)) if rc else 1
        lo_s, hi_s = segs[i].split(" - ")[0], segs[min(i + span - 1, len(segs) - 1)].split(" - ")[1]
        entries.append({"band": f"{lo_s} - {hi_s}", "entry": t})
out["efis_uk"] = {
    "query": "United Kingdom, 3400-3800 MHz", "total_results_stated": (re.search(r"in total (\d+) results", uk) or [None, None])[1],
    "segments": len(segs), "entries": entries,
    "allocation_entries": [e for e in entries if e["entry"].startswith("Allocations")],
    "footnotes_shown": len(re.findall(r"5\.\d{3}[A-Z]?|UK\d+", text(tb))),
}

# ---------------------------------------------------------------- 5. ACMA Spectrum Plan (Federal Register of Legislation)
L = "https://api.prod.legislation.gov.au/v1/"
vers = json.loads(get("arsp_versions.json", L + "versions?$filter=titleId%20eq%20'F2021L00617'&$orderby=start%20desc&$top=3"))["value"]
cur = [v for v in vers if v.get("isCurrent")][0]
docx = get("arsp.docx", L + "documents/find(titleid='F2021L00617',asatspecification='Latest',type='Primary',format='Word',uniqueTypeNumber=0,volumeNumber=0,rectificationVersionNumber=0)")
dx = zipfile.ZipFile(io.BytesIO(docx)).read("word/document.xml").decode("utf-8")
body = dx[dx.find("<w:body>"):]


def ptext(p):
    return html.unescape("".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", p))).replace("\xa0", " ")


BAND = re.compile(r"^\s*([\d ]+(?:\.\d+)?)\s*[\u2013-]\s*([\d ]+(?:\.\d+)?)\s*(.*)$")
au_rows, unit, prev = [], None, ""
au_paras = []
for m in re.finditer(r"<w:tbl>.*?</w:tbl>|<w:p[ >].*?</w:p>", body, re.S):
    s = m.group(0)
    if not s.startswith("<w:tbl>"):
        t = ptext(s).strip()
        if t:
            prev = t
            au_paras.append(t)
        continue
    um = re.match(r"(kHz|MHz|GHz)", prev)
    if not um:
        continue
    unit = um.group(1)
    for tr in re.findall(r"<w:tr[ >].*?</w:tr>", s, re.S):
        cells = []
        for tc in re.findall(r"<w:tc>.*?</w:tc>", tr, re.S):
            cells.append([ptext(p).strip() for p in re.findall(r"<w:p[ >].*?</w:p>", tc, re.S) if ptext(p).strip()])
        if not cells or not cells[0] or not BAND.match(cells[0][0]):
            continue
        cols = {4: ["R1", "R2", "R3", "AU"], 2: ["ALL", "AU"], 3: ["R1R2?", "R3?", "AU"]}.get(len(cells))
        if not cols:
            continue
        for col, lines in zip(cols, cells):
            # a cell may hold several bands; each band line starts a new band
            cur_band = None
            for ln in lines:
                bm = BAND.match(ln)
                if bm and re.match(r"^[\d ]+(?:\.\d+)?$", bm.group(1).strip()) and re.match(r"^[\d ]+(?:\.\d+)?$", bm.group(2).strip()):
                    try:
                        cur_band = {"col": col, "unit": unit, "lo": hz(bm.group(1), unit), "hi": hz(bm.group(2), unit), "lines": [],
                                    "label": f"{bm.group(1).strip()} - {bm.group(2).strip()} {unit}"}
                    except (ValueError, KeyError):
                        cur_band = None
                        continue
                    au_rows.append(cur_band)
                    rest = bm.group(3).strip()
                    if rest:
                        cur_band["lines"].append(rest)
                elif cur_band is not None:
                    cur_band["lines"].append(ln)


def au_join(lines):
    """Rejoin service names that the Word table wraps over two paragraphs: a continuation starts in lower case or with
    '(' (MOBILE except aeronautical / mobile (R); FIXED-SATELLITE / (space-to-Earth)), or follows a bare qualifier
    word (AERONAUTICAL / RADIONAVIGATION)."""
    outl = []
    for ln in lines:
        bare_prev = outl and re.fullmatch(r"(?i)(aeronautical|maritime|land|earth|space|standard frequency and time)", outl[-1].strip())
        if outl and (re.match(r"^[a-z(]", ln) or bare_prev):
            outl[-1] = outl[-1].rstrip() + " " + ln.strip()
        else:
            outl.append(ln)
    return outl


def au_services(lines):
    svc, fns = [], []
    for ln in au_join(lines):
        toks = re.findall(r"\b(?:AUS\d+[A-Z]*|\d{2,3}[A-Z]{0,2})\b", ln)
        name = re.sub(r"\b(?:AUS\d+[A-Z]*|\d{2,3}[A-Z]{0,2})\b", " ", ln).strip()
        fns += toks
        if re.search(r"[A-Za-z]{3}", name) and not re.match(r"^(?:\(|Column|Region)", name) and "(Not allocated)" not in name:
            svc.append((norm_service(name), is_primary(name)))
    return svc, fns


for r in au_rows:
    r["services"], r["fns"] = au_services(r["lines"])
au_fn_text = {}
for t in au_paras:
    m = re.match(r"^(\d{2,3}[A-Z]{0,2}|AUS\d+[A-Z]*)\s*([A-Z][^\n]{30,})", t)
    if m and m.group(1) not in au_fn_text:
        au_fn_text[m.group(1)] = m.group(2)
out["acma_arsp"] = {
    "title": cur["name"], "register_id": cur["registerId"], "compilation": cur["compilationNumber"], "start": cur["start"],
    "end": cur["end"], "registered_at": cur["registeredAt"], "docx_bytes": len(docx),
    "band_cells": len(au_rows), "band_cells_by_column": dict(Counter(r["col"] for r in au_rows)),
    "australian_bands": sum(1 for r in au_rows if r["col"] == "AU"),
    "australian_service_entries": sum(len(r["services"]) for r in au_rows if r["col"] == "AU"),
    "australian_primary_entries": sum(sum(1 for s in r["services"] if s[1]) for r in au_rows if r["col"] == "AU"),
    "footnote_texts": len(au_fn_text), "footnote_texts_by_kind": dict(Counter("AUS" if k.startswith("AUS") else "ITU" for k in au_fn_text)),
    "australian_bands_3400_3800_MHz": [{"band": r["label"], "services": r["services"], "footnotes": r["fns"]} for r in au_rows if r["col"] == "AU" and 3.4e9 <= r["lo"] < 3.8e9],
}

# ---------------------------------------------------------------- 6. NZ RSM PIB 21
nzpdf = get("nz_pib21.pdf", "https://www.rsm.govt.nz/assets/Uploads/documents/pibs/table-of-radio-spectrum-usage-in-new-zealand-pib-21.pdf")
nzt = pdftext(nzpdf) or ""
out["nz_pib21"] = {
    "bytes": len(nzpdf), "pages": nzt.count("\f") if nzt else None,
    "issue": (re.search(r"\(PIB 21\)\s*[\u2013-]\s*(Issue \d+)", nzt) or [None, None])[1],
    "band_rows": len(re.findall(r"(?m)^\s{0,8}[\d ]+(?:\.\d+)?\s*[\u2013-]\s*[\d ]+(?:\.\d+)? (?:kHz|MHz|GHz)\s{2,}", nzt)),
    "itu_footnote_citations": len(re.findall(r"\b5\.\d{2,3}[A-Z]{0,2}\b", nzt)),
}

# ---------------------------------------------------------------- joins
fn_like = lambda a, b: round(difflib.SequenceMatcher(None, ftext(a)[:1500], ftext(b)[:1500]).ratio(), 3)

# J1 declared: RR footnote numbers cited in the ECA table -> eCFR 2.106(b) footnote record
eca_ids = sorted(eca_cited)
j1_hit = [f for f in eca_ids if f in ecfr_fn]
# a hand-check proxy: the eCFR footnote names a frequency that lies within or touches an ECA band citing it
def mentions_band(ftxt, bands):
    nums = []
    for a, b, u in re.findall(r"([\d.,]+)\s*-\s*([\d.,]+)\s*(kHz|MHz|GHz)", ftxt.replace("\u2013", "-")):
        try:
            nums.append((hz(a.replace(",", ""), u), hz(b.replace(",", ""), u)))
        except (ValueError, KeyError):
            pass
    return any(a < hi and b > lo for a, b in nums for lo, hi in bands) if nums else None


eca_fn_bands = {}
for k, v in eca_bands.items():
    for tok in set(re.findall(r"5\.\d{2,3}[A-Z]{0,2}", v["r1"] + " " + v["r1_fn"])):
        eca_fn_bands.setdefault(tok, []).append(k)
proxy = Counter(mentions_band(ecfr_fn[f], eca_fn_bands.get(f, [])) for f in j1_hit if f in eca_fn_bands)
out["join_eca_rr_footnote_to_ecfr"] = {
    "distinct_cited": len(eca_ids), "with_ecfr_text": len(j1_hit), "without": sorted(set(eca_ids) - set(ecfr_fn))[:40],
    "ecfr_text_names_overlapping_band": {str(k): v for k, v in proxy.items()},
    "handcheck_items": [{"footnote": f, "eca_bands_hz": eca_fn_bands[f][:4], "ecfr_text": ecfr_fn[f][:400]}
                        for f in [w for w in sorted(j1_hit, key=lambda k: (float(re.sub(r"[A-Z]+$", "", k[2:])), k)) if w in eca_fn_bands][::60][:7]],
    "proxy_false_items": [{"footnote": f, "eca_bands_hz": eca_fn_bands[f][:4], "ecfr_text": ecfr_fn[f][:400]}
                          for f in j1_hit if f in eca_fn_bands and mentions_band(ecfr_fn[f], eca_fn_bands[f]) is False],
}

# J2 declared: ACMA international footnote numbers (printed without "5.") -> eCFR 5.xxx text; also -> CTFA
au_itu = {"5." + k: v for k, v in au_fn_text.items() if not k.startswith("AUS")}
j2_hit = [k for k in au_itu if k in ecfr_fn]
sims = {k: fn_like(au_itu[k], ecfr_fn[k]) for k in j2_hit}
sim_bins = Counter("ge0.9" if s >= 0.9 else "0.6-0.9" if s >= 0.6 else "lt0.6" for s in sims.values())
pick = sorted(j2_hit, key=lambda k: (sims[k], k))
hand2 = [pick[i * (len(pick) - 1) // 5] for i in range(6)] if len(pick) >= 6 else pick
out["join_acma_footnote_to_ecfr"] = {
    "acma_itu_footnote_texts": len(au_itu), "with_ecfr_text": len(j2_hit), "text_similarity_bins": dict(sim_bins),
    "handcheck_items": [{"footnote": k, "similarity": sims[k], "acma": au_itu[k][:300], "ecfr": ecfr_fn[k][:300]} for k in hand2],
    "lowest_similarity_items": [{"footnote": k, "similarity": sims[k], "acma": au_itu[k][:300], "ecfr": ecfr_fn[k][:300]} for k in pick[1:30:7]],
    "acma_without_ecfr_text": sorted(set(au_itu) - set(ecfr_fn))[:30],
}
j2c = [k for k in au_itu if k in cfn_ids]
out["join_acma_footnote_to_ctfa_RED_member_evidence_only"] = {"with_ctfa_text": len(j2c), "of": len(au_itu)}
j_c_e = [k for k in cfn_ids if k.startswith("5.") and k in ecfr_fn]
out["join_ctfa_footnote_to_ecfr_RED_member_evidence_only"] = {"ctfa_itu_footnotes": sum(1 for k in cfn_ids if k.startswith("5.")), "with_ecfr_text": len(j_c_e)}

# J3 candidate: ITU Region 1 allocation rows, ACMA Region 1 column vs ECA "RR Region 1 Allocation"
by_lo = {}
for (lo, hi), v in eca_bands.items():
    by_lo.setdefault(lo, []).append((hi, v))
r1 = [r for r in au_rows if r["col"] in ("R1", "ALL")]
res = Counter()
items = []
for r in r1:
    cands = [(hi, v) for hi, v in by_lo.get(r["lo"], []) if hi <= r["hi"]]
    if not cands:
        res["no_eca_band_at_lower_edge"] += 1
        continue
    hi, v = min(cands, key=lambda c: c[0])
    a = expand(r["services"])
    b = expand(eca_services(v["r1"]))
    same_edge = hi == r["hi"]
    names_equal = sorted({n for n, _ in a}) == sorted({n for n, _ in b})
    key = ("edges_equal" if same_edge else "eca_subband") + ("+services_equal" if a == b else "+status_differs" if names_equal else "+services_differ")
    res[key] += 1
    res["column_" + r["col"]] += 1
    if not a and not b:
        res["both_unallocated"] += 1
    items.append({"acma_band": r["label"], "acma_column": r["col"], "acma_services": a, "eca_band_hz": [r["lo"], hi], "eca_rr_region1": v["r1"], "eca_services": b, "verdict_auto": key})
out["join_acma_region1_to_eca_region1"] = {
    "acma_region1_band_cells": len(r1), "results": dict(res),
    "matched_lower_edge": sum(v for k, v in res.items() if k.startswith(("edges_", "eca_subband"))),
    "services_equal": sum(v for k, v in res.items() if k.endswith("services_equal")),
    "region1_only_rows_services_equal": sum(1 for i in items if i["acma_column"] == "R1" and i["verdict_auto"].endswith("services_equal")),
    "region1_only_rows_matched": sum(1 for i in items if i["acma_column"] == "R1"),
    "handcheck_items": ([i for i in items if i["acma_column"] == "R1" and i["verdict_auto"].endswith("services_equal")][::14][:5]
                        + [i for i in items if i["acma_column"] == "ALL" and i["acma_services"] and i["verdict_auto"].endswith("services_equal")][::60][:3]),
    "not_equal_items": [i for i in items if not i["verdict_auto"].endswith("services_equal")],
}

# FCC table -> eCFR declared (same rule, two publishers): recorded above as cited_with_ecfr_text

# ---------------------------------------------------------------- target question: 3.55-3.7 GHz in US, UK, Canada (and AU, ECA)
out["target_question_3550_3700_MHz"] = {
    "US_fcc_online_table_2022_page": "see fcc_online_table.page_3600_5460_MHz_head (Federal and Non-Federal columns)",
    "US_ecfr_footnotes": {f: ecfr_fn.get(f, "")[:200] for f in ["US105", "US107", "US245", "US433", "NG169", "NG185", "5.433", "5.434"]},
    "CA_ctfa_2026": out["ised_ctfa"]["bands_3500_3700_MHz"],
    "UK_efis": out["efis_uk"]["allocation_entries"],
    "AU_arsp": out["acma_arsp"]["australian_bands_3400_3800_MHz"],
}

# ---------------------------------------------------------------- terms and status checks
out["terms"] = {
    "ised": termslib.check("ised_terms.html", "https://ised-isde.canada.ca/site/ised/en/terms-and-conditions",
                           ["Unless otherwise specified, you may not reproduce materials on this site, in whole or in part, for the purposes of commercial redistribution without prior written permission from Innovation, Science and Economic Development Canada."]),
    "itu": termslib.check("itu_terms.html", "https://www.itu.int/en/about/Pages/terms-of-use.aspx",
                          ["You may not modify, reproduce, distribute, sell, transmit, create derivative works or use the content for any commercial purpose without obtaining prior written permission from ITU."]),
    "itu_rr": termslib.check("itu_rr.html", "https://www.itu.int/pub/R-REG-RR",
                             ["As per a 2013 Council decision, the pdf versions, not qualifying as carriage requirements, are now posted free of charge for personal use"]),
    "rsm_nz": termslib.check("rsm_copyright.html", "https://www.rsm.govt.nz/copyright",
                             ["The information provided on this website may be reproduced for personal or in-house use free of charge without further permission"]),
    "govinfo": termslib.check("govinfo_policies.html", "https://www.govinfo.gov/about/policies",
                              ["Copyright protection under this title is not available for any work of the United States Government"]),
    "efis_footer": termslib.check("efis_home.html", "https://efis.cept.org/",
                                  ["ECO cannot be held responsible for any incorrect information in the EFIS system"], keywords=("copyright", "licen", "reproduc")),
}
def safe_status(url):
    try:
        return status(url)
    except Exception as e:  # a timeout or reset is recorded, not hidden
        return type(e).__name__


out["status_checks"] = {
    "ofcom_uk_fat": safe_status("https://www.ofcom.org.uk/spectrum/frequencies/uk-fat"),
    "acma_spectrum_plan_page": safe_status("https://www.acma.gov.au/australian-radiofrequency-spectrum-plan"),
    "ntia_redbook_page": safe_status("https://www.ntia.gov/page/manual-regulations-and-procedures-federal-radio-frequency-management-redbook"),
    "fcc_www_allocation_page": safe_status("https://www.fcc.gov/engineering-technology/policy-and-rules-division/general/radio-spectrum-allocation"),
}

write(__file__, out)
