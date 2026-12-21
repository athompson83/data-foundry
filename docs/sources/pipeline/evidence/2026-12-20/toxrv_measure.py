"""Round 44 (2026-12-20) scout: chemical-toxicity-reference-values.

One health-based toxicity reference value for a chemical (oral RfD, inhalation RfC, cancer slope factor,
inhalation unit risk, ATSDR minimal risk level, ADI/TDI): value and units, critical effect, uncertainty
factors, assessing body, assessment date and the source document. Target use: an agent doing a screening
risk assessment asks "what is the chronic oral RfD for CAS 7440-38-2 from EPA IRIS and ATSDR, and how do
they differ?".

Members measured live:
  1. EPA IRIS (existing candidate carc-epa-iris-assessments): the A-to-Z assessment list and, newly found,
     the IRIS Advanced Search value tables (/AdvancedSearch/rfd_toxicity_values, rfc_toxicity_values,
     woe_toxicity_values, chemical_details) which carry point of departure, uncertainty and modifying
     factors, confidence and the principal study - the bulk export the brief asked for.
  2. ATSDR Minimal Risk Levels table (wwwn.cdc.gov/TSP/MRLS/mrlsListing.aspx) plus the October 2026 MRL PDF.
  3. EPA Regional Screening Level summary table (the toxicity values with their source code I/P/A/C/X/H/O),
     located through the Superfund document collection JSON that the generic-tables page loads.
  4. WHO/FAO JECFA evaluations (apps.who.int food additives and contaminants database): a per-CAS lookup
     against its open search API plus the server-rendered per-chemical pages (prose ADI/TDI/HBGV).
  5. Health Canada TRVs (publications.gc.ca H129-108-2025): status only.

Joins: CAS number between the four reachable members, with value agreement measured where the RSL table
names IRIS (key I) or ATSDR (key A) as the source of the value it used.

Stdlib only. Run: cd docs/sources/pipeline/evidence/2026-12-20 && SCOUT_CACHE=<dir> python3 toxrv_measure.py
"""
import html, json, os, random, re, statistics, sys, zlib
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as S
import termslib as T
from scoutlib import get, try_get, xlsx_rows, write

out = {"run": "2026-12-20", "dataset": "chemical-toxicity-reference-values"}
RNG = random.Random(20261220)
# The chemicals read by hand across every member (arsenic is the brief's target question).
PROBE_CAS = ["7440-38-2", "79-01-6", "71-43-2", "7439-97-6", "107-02-8", "75-01-4"]


def vis(markup):
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", markup, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()


def cells(tr):
    return [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip()
            for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, flags=re.S)]


def table(markup):
    rows = [cells(tr) for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", markup, flags=re.S)]
    return [r for r in rows if r]


def cas_ok(s):
    """CAS registry number with a valid check digit (n-nn-c, the last digit is the checksum)."""
    m = re.fullmatch(r"(\d{2,7})-(\d{2})-(\d)", (s or "").strip())
    if not m:
        return False
    digits = (m.group(1) + m.group(2))[::-1]
    return sum((i + 1) * int(d) for i, d in enumerate(digits)) % 10 == int(m.group(3))


def num(s):
    """A toxicity value written as '6 x 10 -2 mg/kg-day', '2e-05 mg/m 3' or '0.0003 mg/kg/day' -> float."""
    if not s:
        return None
    t = re.sub(r"\s+", " ", s.replace("\u2013", "-").replace("\u2212", "-")).strip()
    m = re.match(r"^([\d.]+)\s*[x\u00d7]\s*10\s*(-?\d+)", t)
    if m:
        return float(m.group(1)) * 10 ** int(m.group(2))
    m = re.match(r"^([\d.]+[eE][-+]?\d+)", t)
    if m:
        return float(m.group(1))
    m = re.match(r"^([\d.]+)", t)
    return float(m.group(1)) if m else None


def units(s):
    t = re.sub(r"\s+", "", (s or "").replace("\u00b5", "u"))
    for u in ("mg/kg-day", "mg/kg/day", "ug/kg/day", "mg/m3", "ug/m3", "ppm", "ppb"):
        if u.replace("/", "").lower() in t.replace("/", "").lower():
            return u
    return None


def close(a, b, tol=0.02):
    """Two toxicity values agree when they round to the same one or two significant figures."""
    if a is None or b is None or a == 0 or b == 0:
        return None
    return abs(a - b) / max(abs(a), abs(b)) <= tol


def pdf_text(b):
    """Text of a simple PDF: WinAnsi fonts and Identity-H fonts with ToUnicode (round 42 extractor)."""
    objs = {}
    for m in re.finditer(rb"(\d+) 0 obj(.*?)endobj", b, flags=re.S):
        objs[int(m.group(1))] = m.group(2)
    for k, v in list(objs.items()):
        if b"/ObjStm" in v:
            st = re.search(rb"stream\r?\n(.*)\r?\nendstream", v, flags=re.S)
            first = re.search(rb"/First (\d+)", v)
            if not st or not first:
                continue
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


# ------------------------------------------------------------------ 1. EPA IRIS
IRIS = "https://iris.epa.gov"
atoz = get("iris_atoz", f"{IRIS}/AtoZ/?list_type=alpha").decode("utf-8", "replace")
trs = re.findall(r"<tr[^>]*>(.*?)</tr>", atoz, flags=re.S)
rows = table(atoz)
head = rows[0]
iris_list = []
for tr in trs:
    r = cells(tr)
    if len(r) < 11 or r[0] == "Row":
        continue
    nm = re.search(r"substance_nmbr=(\d+)", tr)
    iris_list.append({"chemical": r[1], "cas": r[2], "revision": (re.match(r"(\d{8})", r[3]) or [None, None])[1],
                      "substance_nmbr": int(nm.group(1)) if nm else None,
                      "effects": r[5], "rfd": r[6], "rfd_sub": r[7], "rfc": r[8], "rfc_sub": r[9],
                      "tumor_site": r[10], "archive": (r[12] if len(r) > 12 else "")})
revs = sorted(x["revision"] for x in iris_list if x["revision"])
out["iris_atoz"] = {
    "url": f"{IRIS}/AtoZ/?list_type=alpha", "columns": head, "rows": len(iris_list),
    "with_cas": sum(1 for x in iris_list if x["cas"]), "cas_check_digit_valid": sum(1 for x in iris_list if cas_ok(x["cas"])),
    "distinct_valid_cas": len({x["cas"] for x in iris_list if cas_ok(x["cas"])}),
    "with_chronic_rfd": sum(1 for x in iris_list if x["rfd"]), "with_chronic_rfc": sum(1 for x in iris_list if x["rfc"]),
    "with_subchronic_rfd": sum(1 for x in iris_list if x["rfd_sub"]), "with_subchronic_rfc": sum(1 for x in iris_list if x["rfc_sub"]),
    "with_tumor_site": sum(1 for x in iris_list if x["tumor_site"] and x["tumor_site"] != "None"),
    "archived": sum(1 for x in iris_list if x["archive"]),
    "revision_dates": [revs[0], revs[-1]] if revs else None,
    "revisions_by_decade": dict(sorted(Counter(d[:3] + "0s" for d in revs).items())),
    "revised_since_2020": sum(1 for d in revs if d >= "20200101"),
}

adv = {}
for name in ("rfd_toxicity_values", "rfc_toxicity_values", "woe_toxicity_values", "chemical_details", "chemical_revision_history_details"):
    body = get(f"iris_adv_{name}", f"{IRIS}/AdvancedSearch/{name}").decode("utf-8", "replace")
    adv[name] = table(body)

rfd_rows, rfc_rows = [], []
for key, store, vcol in (("rfd_toxicity_values", rfd_rows, "RFD"), ("rfc_toxicity_values", rfc_rows, "RFC")):
    cols = adv[key][0]
    for r in adv[key][1:]:
        if len(r) < 17:
            continue
        store.append({"chemical": r[1], "cas": r[2], "system": r[3], "effect": r[4], "study": r[5], "citation": r[6],
                      "pod_type": r[7], "pod": r[8], "value": r[9], "uf": r[10], "mf": r[11],
                      "study_confidence": r[12], "data_confidence": r[13], "overall_confidence": r[14],
                      "dose_type": r[15], "duration": r[16]})
    out[f"iris_{vcol.lower()}_table"] = {
        "url": f"{IRIS}/AdvancedSearch/{key}", "columns": cols, "rows": len(store),
        "distinct_valid_cas": len({x["cas"] for x in store if cas_ok(x["cas"])}),
        "with_value": sum(1 for x in store if num(x["value"]) is not None),
        "with_pod": sum(1 for x in store if num(x["pod"]) is not None),
        "with_uncertainty_factor": sum(1 for x in store if x["uf"] and x["uf"] != "None"),
        "uncertainty_factors": Counter(x["uf"] for x in store).most_common(8),
        "with_modifying_factor_above_1": sum(1 for x in store if num(x["mf"]) not in (None, 1.0)),
        "overall_confidence": Counter(x["overall_confidence"] for x in store).most_common(),
        "duration": Counter(x["duration"] for x in store).most_common(),
        "critical_effect_text_chars": sum(len(x["effect"]) for x in store),
        "with_principal_study_citation": sum(1 for x in store if x["citation"] and x["citation"] != "None"),
        "top_systems": Counter(x["system"] for x in store).most_common(8),
    }

woe = []
for r in adv["woe_toxicity_values"][1:]:
    if len(r) < 16:
        continue
    woe.append({"chemical": r[1], "cas": r[2], "route": r[3], "tumor_site": r[4], "tumor_desc": r[5],
                "subject": r[7], "citation": r[10], "slope_factor": r[11], "unit_risk": r[13],
                "extrapolation": r[15], "footnote": r[16] if len(r) > 16 else ""})
out["iris_woe_table"] = {
    "url": f"{IRIS}/AdvancedSearch/woe_toxicity_values", "columns": adv["woe_toxicity_values"][0], "rows": len(woe),
    "distinct_valid_cas": len({x["cas"] for x in woe if cas_ok(x["cas"])}),
    "with_slope_factor": sum(1 for x in woe if num(x["slope_factor"]) is not None),
    "with_unit_risk": sum(1 for x in woe if num(x["unit_risk"]) is not None),
    "by_route": Counter(x["route"] for x in woe).most_common(),
    "with_extrapolation_method": sum(1 for x in woe if x["extrapolation"] and x["extrapolation"] != "None"),
    "with_footnote_text": sum(1 for x in woe if x["footnote"] and x["footnote"] != "None"),
    "footnote_chars": sum(len(x["footnote"]) for x in woe if x["footnote"] != "None"),
}
hist = [r for r in adv["chemical_revision_history_details"][1:] if len(r) >= 7]
hdates = sorted((re.match(r"(\d{8})", r[4]) or [None, ""])[1] for r in hist)
hdates = [d for d in hdates if d]
out["iris_revision_history"] = {"rows": len(hist), "distinct_valid_cas": len({r[2] for r in hist if cas_ok(r[2])}),
                                "revision_dates": [hdates[0], hdates[-1]] if hdates else None,
                                "revisions_since_2024": sum(1 for d in hdates if d >= "20240101")}

# IRIS chronic oral RfD and chronic inhalation RfC per CAS, from the value tables.
iris_rfd = {x["cas"]: x for x in rfd_rows if cas_ok(x["cas"]) and x["duration"] == "Chronic"}
iris_rfc = {x["cas"]: x for x in rfc_rows if cas_ok(x["cas"]) and x["duration"] == "Chronic"}
iris_sf = {x["cas"]: x for x in woe if cas_ok(x["cas"]) and num(x["slope_factor"]) is not None}
iris_ur = {x["cas"]: x for x in woe if cas_ok(x["cas"]) and num(x["unit_risk"]) is not None}
out["iris_values_by_cas"] = {"chronic_rfd": len(iris_rfd), "chronic_rfc": len(iris_rfc),
                             "oral_slope_factor": len(iris_sf), "inhalation_unit_risk": len(iris_ur),
                             "union": len(set(iris_rfd) | set(iris_rfc) | set(iris_sf) | set(iris_ur))}

# One per-chemical landing page (free-text basis and notes) for the hand check.
land = get("iris_land_278", f"{IRIS}/ChemicalLanding/&substance_nmbr=278").decode("utf-8", "replace")
ltext = vis(land)
out["iris_chemical_landing_sample"] = {
    "url": f"{IRIS}/ChemicalLanding/&substance_nmbr=278", "bytes": len(land), "text_chars": len(ltext),
    "cas_in_heading": "7440-38-2" in ltext, "has_toxicological_review_pdf": "/static/pdfs/0278tr.pdf" in land,
    "has_summary_pdf": "/static/pdfs/0278_summary.pdf" in land,
    "rfd_last_updated": (re.search(r"Last Updated: (\d{2}/\d{2}/\d{4})", ltext) or [None, None])[1],
    "note_chars": len((re.search(r"Note: (.{0,2000}?)(?:Chemical Documents|Other EPA Information)", ltext) or ["", ""])[1]),
}

# IRIS Summary documents: the free-text assessment summaries behind the table values
# (iris.epa.gov/static/pdfs/<4-digit substance number>_summary.pdf), on a seeded sample of assessments
# that carry a chronic oral RfD.
with_rfd = sorted([x for x in iris_list if x["rfd"] and x["substance_nmbr"]], key=lambda x: x["substance_nmbr"])
sum_sample = sorted(RNG.sample(with_rfd, 12), key=lambda x: x["substance_nmbr"])
iris_pdfs = []
for x in sum_sample:
    url = f"{IRIS}/static/pdfs/{x['substance_nmbr']:04d}_summary.pdf"
    body, err = try_get(f"iris_summary_{x['substance_nmbr']:04d}", url, timeout=180)
    if err or not body or body[:5] != b"%PDF-":
        iris_pdfs.append({"chemical": x["chemical"], "cas": x["cas"], "url": url,
                          "error": err or "not a PDF", "bytes": len(body) if body else 0})
        continue
    t = pdf_text(body)
    flat = re.sub(r"\s+", " ", t)
    rfd_num = num(x["rfd"])
    iris_pdfs.append({
        "chemical": x["chemical"], "cas": x["cas"], "url": url, "bytes": len(body), "text_chars": len(t),
        "cas_printed": x["cas"] in flat,
        "has_rfd_section": bool(re.search(r"Reference Dose", flat, re.I)),
        "rfd_value_printed": bool(rfd_num is not None and re.search(re.escape(f"{rfd_num:.0E}".replace("E-0", "E-").replace("E+0", "E+")), flat, re.I)),
        "uncertainty_factor_mentioned": len(re.findall(r"UF\b|[Uu]ncertainty [Ff]actor", flat)),
        "critical_effect_phrase": bool(re.search(r"[Cc]ritical [Ee]ffect", flat)),
        "principal_study_phrase": bool(re.search(r"[Pp]rincipal [Ss]tudy", flat)),
        "confidence_phrase": bool(re.search(r"[Cc]onfidence in the (?:study|data|RfD|RfC)", flat)),
        "revision_dates_in_text": sorted(set(re.findall(r"\b(?:19|20)\d{2}/\d{2}/\d{2}\b|\b\d{2}/\d{2}/(?:19|20)\d{2}\b", flat)))[:4],
    })
ok_pdfs = [p for p in iris_pdfs if "error" not in p]
out["iris_summary_documents"] = {
    "pattern": f"{IRIS}/static/pdfs/<substance number>_summary.pdf",
    "sampled": len(iris_pdfs), "fetched": len(ok_pdfs),
    "bytes_total": sum(p["bytes"] for p in ok_pdfs),
    "text_chars_median": statistics.median([p["text_chars"] for p in ok_pdfs]) if ok_pdfs else None,
    "with_cas_printed": sum(1 for p in ok_pdfs if p["cas_printed"]),
    "with_rfd_section": sum(1 for p in ok_pdfs if p["has_rfd_section"]),
    "with_table_rfd_value_printed": sum(1 for p in ok_pdfs if p["rfd_value_printed"]),
    "with_uncertainty_factor_text": sum(1 for p in ok_pdfs if p["uncertainty_factor_mentioned"]),
    "with_critical_effect_phrase": sum(1 for p in ok_pdfs if p["critical_effect_phrase"]),
    "with_principal_study_phrase": sum(1 for p in ok_pdfs if p["principal_study_phrase"]),
    "with_confidence_phrase": sum(1 for p in ok_pdfs if p["confidence_phrase"]),
    "documents": iris_pdfs,
}

# ------------------------------------------------------------------ 2. ATSDR minimal risk levels
MRL = "https://wwwn.cdc.gov/TSP/MRLS/mrlsListing.aspx"
mrl_html = get("atsdr_mrl", MRL).decode("utf-8", "replace")
mrl_rows = table(mrl_html)
mrl = []
chem = None
for r in mrl_rows:
    # The chemical name is its own one-cell row above the value rows of that chemical.
    if len(r) == 1:
        if r[0] and not r[0].startswith("ATSDR Minimal Risk Level"):
            chem = r[0]
        continue
    if len(r) >= 8 and cas_ok(r[-1]):
        # A row of 9 cells opens a new chemical; a row of 8 continues the chemical of the row above it.
        if len(r) >= 9:
            chem = r[0]
            r = r[1:]
        mrl.append({"chemical": chem, "route": r[0], "duration": r[1], "value": r[2], "uf": r[3],
                    "endpoint": r[4], "status": r[5], "cover_date": r[6], "cas": r[7]})
covers = sorted(x["cover_date"] for x in mrl if re.fullmatch(r"\d{2}/\d{4}", x["cover_date"] or ""))
out["atsdr_mrl_table"] = {
    "url": MRL, "bytes": len(mrl_html), "table_rows": len(mrl_rows), "mrl_rows": len(mrl),
    "edition": (re.search(r"ATSDR Minimal Risk Level \(MRLs\) - (\w+ \d{4})", vis(mrl_html)) or [None, None])[1],
    "distinct_valid_cas": len({x["cas"] for x in mrl}),
    "by_route": Counter(x["route"].replace(".", "").strip() for x in mrl).most_common(),
    "by_duration": Counter(x["duration"] for x in mrl).most_common(),
    "by_status": Counter(x["status"] for x in mrl).most_common(),
    "with_uncertainty_factor": sum(1 for x in mrl if num(x["uf"]) is not None),
    "uncertainty_factors": Counter(x["uf"] for x in mrl).most_common(8),
    "with_endpoint": sum(1 for x in mrl if x["endpoint"]),
    "top_endpoints": Counter(x["endpoint"] for x in mrl).most_common(8),
    "units": Counter(units(x["value"]) for x in mrl).most_common(),
    "cover_dates": [min(covers, key=lambda d: d[3:] + d[:2]), max(covers, key=lambda d: d[3:] + d[:2])] if covers else None,
    "cover_years": dict(sorted(Counter(c[3:] for c in covers).items())),
    "since_2020": sum(1 for c in covers if c[3:] >= "2020"),
}
mrl_pdf, mrl_pdf_err = try_get("atsdr_mrl_pdf", "https://www.atsdr.cdc.gov/mrls/pdfs/ATSDR-MRLs-October-2026-H.pdf", timeout=180)
if mrl_pdf:
    ptext = pdf_text(mrl_pdf)
    out["atsdr_mrl_pdf"] = {"url": "https://www.atsdr.cdc.gov/mrls/pdfs/ATSDR-MRLs-October-2026-H.pdf",
                            "bytes": len(mrl_pdf), "text_chars": len(ptext),
                            "cas_numbers_in_text": len({c for c in re.findall(r"\b\d{2,7}-\d{2}-\d\b", ptext) if cas_ok(c)}),
                            "arsenic_line": next((l.strip() for l in ptext.split("\n") if "7440-38-2" in l), None)}
else:
    out["atsdr_mrl_pdf"] = {"error": mrl_pdf_err}

# chronic/intermediate/acute oral MRL per CAS (mg/kg/day), for the join with the RSL and IRIS values.
def mrl_value(x):
    v = num(x["value"])
    u = units(x["value"])
    if v is None:
        return None, None
    if u == "ug/kg/day":
        return v / 1000.0, "mg/kg/day"
    return v, u


atsdr_oral = {}
for x in mrl:
    if x["route"].lower().startswith("oral"):
        v, u = mrl_value(x)
        if v is not None and u == "mg/kg/day":
            atsdr_oral.setdefault(x["cas"], {})[x["duration"].rstrip(".")] = {**x, "num": v}
out["atsdr_oral_by_cas"] = {"chemicals": len(atsdr_oral),
                            "with_chronic": sum(1 for v in atsdr_oral.values() if "Chr" in v),
                            "with_intermediate": sum(1 for v in atsdr_oral.values() if "Int" in v),
                            "with_acute": sum(1 for v in atsdr_oral.values() if "Acute" in v)}

# ------------------------------------------------------------------ 3. EPA Regional Screening Levels
RSLP = "https://www.epa.gov/risk/regional-screening-levels-rsls-generic-tables"
rslp = get("rsl_page", RSLP).decode("utf-8", "replace")
coll = re.search(r"(https://www3\.epa\.gov/semsjson/[A-Za-z_0-9]+\.json)", rslp)
out["rsl_page"] = {"url": RSLP, "bytes": len(rslp), "collection_json": coll.group(1) if coll else None,
                   "note": "the generic-tables page lists the tables through a Superfund document collection JSON"}
docs = json.loads(get("rsl_collection", coll.group(1)))["data"]
rsl_docs = [d for d in docs if "36504" in d["collections"]]
titles = {re.sub(r"<[^>]+>", " ", d["title"]).strip(): d for d in rsl_docs}
summary_doc = next((d for t, d in titles.items() if t.startswith("Summary RSL") and "HQ10 XLS" in t), None)
subchronic_doc = next((d for t, d in titles.items() if t.startswith("Subchronic Toxicity Values") and "XLS" in t), None)
out["rsl_collection"] = {"url": coll.group(1), "documents_total": len(docs), "rsl_table_documents": len(rsl_docs),
                         "dates": sorted({d["date"] for d in rsl_docs}),
                         "summary_xls": re.sub(r"<[^>]+>", " ", summary_doc["title"]).strip() if summary_doc else None,
                         "subchronic_xls": re.sub(r"<[^>]+>", " ", subchronic_doc["title"]).strip() if subchronic_doc else None}
sum_url = f"https://semspub.epa.gov/src/document/HQ/{summary_doc['documentId']}"
srows = xlsx_rows(get("rsl_summary_xls", sum_url, timeout=300))
hdr = next(i for i, r in enumerate(srows) if r and r[0].startswith("SFO"))
rsl = []
for r in srows[hdr + 1:]:
    r = r + [""] * (20 - len(r))
    cas = r[14].strip()
    if not cas_ok(cas):
        continue
    rsl.append({"analyte": r[13], "cas": cas,
                "sfo": num(r[0]), "sfo_key": r[1], "iur": num(r[2]), "iur_key": r[3],
                "rfdo": num(r[4]), "rfdo_key": r[5], "rfci": num(r[6]), "rfci_key": r[7],
                "volatile": bool(r[8]), "mutagen": bool(r[9])})
rsl_by_cas = {}
for x in rsl:
    rsl_by_cas.setdefault(x["cas"], x)
out["rsl_summary_table"] = {
    "url": sum_url, "document_date": summary_doc["date"], "rows_in_sheet": len(srows),
    "rows_with_valid_cas": len(rsl), "distinct_valid_cas": len(rsl_by_cas),
    "rows_without_valid_cas": sum(1 for r in srows[hdr + 1:] if len(r) > 14 and r[14].strip() and not cas_ok(r[14].strip())),
    "with_rfdo": sum(1 for x in rsl if x["rfdo"] is not None), "with_rfci": sum(1 for x in rsl if x["rfci"] is not None),
    "with_sfo": sum(1 for x in rsl if x["sfo"] is not None), "with_iur": sum(1 for x in rsl if x["iur"] is not None),
    "rfdo_source_keys": Counter(x["rfdo_key"] for x in rsl if x["rfdo"] is not None).most_common(),
    "rfci_source_keys": Counter(x["rfci_key"] for x in rsl if x["rfci"] is not None).most_common(),
    "sfo_source_keys": Counter(x["sfo_key"] for x in rsl if x["sfo"] is not None).most_common(),
    "iur_source_keys": Counter(x["iur_key"] for x in rsl if x["iur"] is not None).most_common(),
}
if subchronic_doc:
    sub_url = f"https://semspub.epa.gov/src/document/HQ/{subchronic_doc['documentId']}"
    subbody, suberr = try_get("rsl_subchronic_xls", sub_url, timeout=300)
    if subbody:
        subrows = xlsx_rows(subbody)
        subcas = [r for r in subrows if any(cas_ok(c.strip()) for c in r)]
        out["rsl_subchronic_table"] = {"url": sub_url, "document_date": subchronic_doc["date"], "rows": len(subrows),
                                      "rows_with_a_valid_cas": len(subcas),
                                      "header": next((r for r in subrows if any("RfD" in c for c in r)), None)}
    else:
        out["rsl_subchronic_table"] = {"url": sub_url, "document_date": subchronic_doc["date"], "error": suberr}

# ------------------------------------------------------------------ 4. WHO/FAO JECFA
JB = "https://apps.who.int/food-additives-contaminants-jecfa-database"
API = f"{JB}/api"
fc = json.loads(get("jecfa_functional_classes", f"{API}/FilterData/Get/FunctionalClass"))
latest = json.loads(get("jecfa_latest", f"{API}/ChemicalData/GetLatest"))
out["jecfa_api"] = {"home": f"{JB}/Search.aspx", "functional_classes": len(fc),
                    "class_groups": sorted({x["GroupName"] for x in fc if x["GroupName"]}),
                    "latest_endpoint_rows": len(latest),
                    "latest_with_adi": sum(1 for x in latest if x.get("ADI")),
                    "note": "the list endpoints return only a short head of the list (10-11 rows), so JECFA is used as a per-CAS lookup, not an enumerable list"}

# Seeded sample of CAS numbers that ATSDR and IRIS both carry, looked up in JECFA.
shared_cas = sorted(set(atsdr_oral) & (set(iris_rfd) | set(iris_rfc) | set(iris_sf)))
sample_cas = sorted(set(RNG.sample(shared_cas, min(40, len(shared_cas)))) | set(PROBE_CAS))
jecfa_hits, jecfa_pages = {}, []
for cas in sample_cas:
    body, err = try_get(f"jecfa_cas_{cas}", f"{API}/SearchChemical/ByPartialName/{cas}", timeout=90)
    if err:
        jecfa_hits[cas] = {"error": err}
        continue
    hits = json.loads(body)
    jecfa_hits[cas] = {"hits": len(hits), "ids": [h["Id"] for h in hits]}
for cas, h in jecfa_hits.items():
    if h.get("hits"):
        cid = h["ids"][0]
        body, err = try_get(f"jecfa_chem_{cid}", f"{JB}/Home/Chemical/{cid}", timeout=90)
        if err:
            jecfa_pages.append({"cas": cas, "id": cid, "error": err})
            continue
        t = vis(body.decode("utf-8", "replace"))
        years = sorted(set(re.findall(r"Evaluation year: (\d{4})", t)))
        jecfa_pages.append({
            "cas": cas, "id": cid, "url": f"{JB}/Home/Chemical/{cid}", "text_chars": len(t),
            "cas_printed": bool(re.search(r"CAS number\s*" + re.escape(cas), t)),
            "evaluation_years": years,
            "has_adi_or_tdi": bool(re.search(r"\b(ADI|TDI|PTWI|PTMI|BMDL|health-based guidance value|HBGV)\b", t)),
            "uncertainty_factor_mentioned": bool(re.search(r"uncertainty factor", t, re.I)),
            "comment_chars": len("".join(re.findall(r"Comments: (.{0,4000}?)(?:Evaluation year|Related documents|Privacy|Legal Notice)", t, flags=re.S))),
        })
out["jecfa_lookup"] = {
    "sampled_cas": len(sample_cas), "with_a_jecfa_record": sum(1 for h in jecfa_hits.values() if h.get("hits")),
    "lookup_errors": sum(1 for h in jecfa_hits.values() if "error" in h),
    "detail_pages_fetched": sum(1 for p in jecfa_pages if "error" not in p),
    "detail_cas_printed": sum(1 for p in jecfa_pages if p.get("cas_printed")),
    "with_adi_tdi_or_hbgv": sum(1 for p in jecfa_pages if p.get("has_adi_or_tdi")),
    "with_uncertainty_factor_text": sum(1 for p in jecfa_pages if p.get("uncertainty_factor_mentioned")),
    "evaluation_years_seen": dict(sorted(Counter(y for p in jecfa_pages for y in p.get("evaluation_years", [])).items())),
    "comment_chars_median": statistics.median([p["comment_chars"] for p in jecfa_pages if p.get("comment_chars")]) if any(p.get("comment_chars") for p in jecfa_pages) else None,
    "pages": jecfa_pages,
}

# ------------------------------------------------------------------ 5. Health Canada TRVs (status only)
hc, hc_err = try_get("hc_trv_2025", "https://publications.gc.ca/collections/collection_2025/sc-hc/H129-108-2025-eng.pdf", timeout=180)
out["health_canada_trv"] = {
    "url": "https://publications.gc.ca/collections/collection_2025/sc-hc/H129-108-2025-eng.pdf",
    "error": hc_err, "bytes": len(hc) if hc else 0,
    "served": "pdf" if hc and hc[:5] == b"%PDF-" else "html interstitial" if hc else None,
    "interstitial_text": vis(hc.decode("utf-8", "replace"))[:200] if hc and hc[:5] != b"%PDF-" else None,
}

# ------------------------------------------------------------------ 6. Joins on CAS number
def agreement(pairs, tol=0.02):
    ok = [p for p in pairs if p["agree"] is True]
    bad = [p for p in pairs if p["agree"] is False]
    return {"compared": len(pairs), "agree": len(ok), "differ": len(bad),
            "examples_differing": sorted(bad, key=lambda p: -abs(p["ratio"] - 1))[:8]}


# IRIS chronic RfD vs the RSL RfDo the EPA screening tables used, where the RSL names IRIS (key I).
pairs_i = []
for cas, x in rsl_by_cas.items():
    if x["rfdo"] is None or x["rfdo_key"] != "I" or cas not in iris_rfd:
        continue
    a, b = num(iris_rfd[cas]["value"]), x["rfdo"]
    pairs_i.append({"cas": cas, "analyte": x["analyte"], "iris_rfd": a, "rsl_rfdo": b,
                    "agree": close(a, b), "ratio": (a / b) if a and b else None})
pairs_ic = []
for cas, x in rsl_by_cas.items():
    if x["rfci"] is None or x["rfci_key"] != "I" or cas not in iris_rfc:
        continue
    a, b = num(iris_rfc[cas]["value"]), x["rfci"]
    pairs_ic.append({"cas": cas, "analyte": x["analyte"], "iris_rfc": a, "rsl_rfci": b,
                     "agree": close(a, b), "ratio": (a / b) if a and b else None})
# ATSDR chronic oral MRL vs the RSL RfDo where the RSL names ATSDR (key A) or ATSDR draft (key T).
pairs_a = []
for cas, x in rsl_by_cas.items():
    if x["rfdo"] is None or x["rfdo_key"] not in ("A", "T") or cas not in atsdr_oral:
        continue
    best = atsdr_oral[cas].get("Chr") or atsdr_oral[cas].get("Int") or atsdr_oral[cas].get("Acute")
    a, b = best["num"], x["rfdo"]
    pairs_a.append({"cas": cas, "analyte": x["analyte"], "atsdr_mrl": a, "atsdr_duration": best["duration"],
                    "rsl_rfdo": b, "rsl_key": x["rfdo_key"], "agree": close(a, b), "ratio": (a / b) if a and b else None})
# IRIS chronic oral RfD vs ATSDR chronic oral MRL: the two bodies' own values for the same chemical.
pairs_ia = []
for cas in sorted(set(iris_rfd) & set(atsdr_oral)):
    chronic = atsdr_oral[cas].get("Chr")
    if not chronic:
        continue
    a, b = num(iris_rfd[cas]["value"]), chronic["num"]
    pairs_ia.append({"cas": cas, "chemical": iris_rfd[cas]["chemical"], "iris_rfd": a, "atsdr_chronic_oral_mrl": b,
                     "agree": close(a, b), "ratio": (a / b) if a and b else None,
                     "iris_effect_system": iris_rfd[cas]["system"], "atsdr_endpoint": chronic["endpoint"]})

iris_union = set(iris_rfd) | set(iris_rfc) | set(iris_sf) | set(iris_ur)
out["joins"] = {
    "iris_to_rsl": {"key": "CAS number", "matched": len(iris_union & set(rsl_by_cas)), "total_iris": len(iris_union),
                    "total_rsl": len(rsl_by_cas),
                    "rsl_rfdo_rows_sourced_to_iris": sum(1 for x in rsl_by_cas.values() if x["rfdo"] is not None and x["rfdo_key"] == "I"),
                    "rfd_value_agreement": agreement(pairs_i), "rfc_value_agreement": agreement(pairs_ic)},
    "atsdr_to_rsl": {"key": "CAS number", "matched": len(set(atsdr_oral) & set(rsl_by_cas)), "total_atsdr_oral": len(atsdr_oral),
                     "rsl_rfdo_rows_sourced_to_atsdr": sum(1 for x in rsl_by_cas.values() if x["rfdo"] is not None and x["rfdo_key"] in ("A", "T")),
                     "mrl_value_agreement": agreement(pairs_a)},
    "iris_to_atsdr": {"key": "CAS number", "matched": len(iris_union & {x["cas"] for x in mrl}),
                      "total_atsdr_cas": len({x["cas"] for x in mrl}),
                      "chronic_oral_pairs": len(pairs_ia),
                      "chronic_oral_same_value": sum(1 for p in pairs_ia if p["agree"] is True),
                      "iris_stricter": sum(1 for p in pairs_ia if p["ratio"] and p["ratio"] < 0.98),
                      "atsdr_stricter": sum(1 for p in pairs_ia if p["ratio"] and p["ratio"] > 1.02),
                      "ratio_median": statistics.median([p["ratio"] for p in pairs_ia if p["ratio"]]) if pairs_ia else None,
                      "examples": sorted(pairs_ia, key=lambda p: -abs((p["ratio"] or 1) - 1))[:10]},
    "atsdr_iris_to_jecfa": {"key": "CAS number", "matched": sum(1 for h in jecfa_hits.values() if h.get("hits")),
                            "total_sampled": len(sample_cas),
                            "cas_confirmed_on_jecfa_page": sum(1 for p in jecfa_pages if p.get("cas_printed"))},
}

# Seeded samples of matched pairs, with both sides' chemical names, for the hand check.
atsdr_name = {}
for x in mrl:
    atsdr_name.setdefault(x["cas"], x["chemical"])
ia = sorted(set(iris_rfd) & set(atsdr_name))
ir = sorted(set(iris_rfd) & set(rsl_by_cas))
out["handcheck_pairs"] = {
    "iris_x_atsdr": [{"cas": c, "iris": iris_rfd[c]["chemical"], "atsdr": atsdr_name[c],
                      "iris_rfd": num(iris_rfd[c]["value"]),
                      "atsdr_chronic_oral_mrl": (atsdr_oral.get(c, {}).get("Chr") or {}).get("num")}
                     for c in sorted(RNG.sample(ia, min(20, len(ia))))],
    "iris_x_rsl": [{"cas": c, "iris": iris_rfd[c]["chemical"], "rsl": rsl_by_cas[c]["analyte"],
                    "iris_rfd": num(iris_rfd[c]["value"]), "rsl_rfdo": rsl_by_cas[c]["rfdo"],
                    "rsl_rfdo_key": rsl_by_cas[c]["rfdo_key"]}
                   for c in sorted(RNG.sample(ir, min(20, len(ir))))],
    "jecfa_hits": [{"cas": p["cas"], "jecfa_id": p["id"], "cas_printed": p.get("cas_printed"),
                    "iris": iris_rfd[p["cas"]]["chemical"] if p["cas"] in iris_rfd else None,
                    "atsdr": atsdr_name.get(p["cas"])} for p in jecfa_pages if "error" not in p],
}

# The target question, answered from the four members, for the hand check.
def value_of(d, cas, field="value"):
    return num(d[cas][field]) if cas in d else None



out["target_question"] = []
for cas in PROBE_CAS:
    j = next((p for p in jecfa_pages if p["cas"] == cas), None)
    out["target_question"].append({
        "cas": cas,
        "iris_chronic_rfd": value_of(iris_rfd, cas), "iris_rfd_effect": iris_rfd[cas]["effect"][:120] if cas in iris_rfd else None,
        "iris_rfd_uf": iris_rfd[cas]["uf"] if cas in iris_rfd else None,
        "iris_chronic_rfc": value_of(iris_rfc, cas),
        "iris_oral_slope_factor": iris_sf[cas]["slope_factor"] if cas in iris_sf else None,
        "atsdr_oral_mrls": {k: {"value": v["num"], "uf": v["uf"], "endpoint": v["endpoint"], "cover": v["cover_date"], "status": v["status"]}
                            for k, v in atsdr_oral.get(cas, {}).items()},
        "rsl_rfdo": rsl_by_cas[cas]["rfdo"] if cas in rsl_by_cas else None,
        "rsl_rfdo_key": rsl_by_cas[cas]["rfdo_key"] if cas in rsl_by_cas else None,
        "rsl_sfo": rsl_by_cas[cas]["sfo"] if cas in rsl_by_cas else None,
        "rsl_sfo_key": rsl_by_cas[cas]["sfo_key"] if cas in rsl_by_cas else None,
        "jecfa": {"id": j["id"], "years": j["evaluation_years"]} if j else None,
    })

# ------------------------------------------------------------------ 7. Terms
out["terms"] = {
    "epa": T.check("terms_epa", "https://www.epa.gov/web-policies-and-procedures/epa-disclaimers",
                   ["Commercial use of the documents available from the EPA websites may be protected under the U.S. and Foreign Copyright Laws."],
                   ["commercial use", "copyright", "reproduc"]),
    "cdc_atsdr": T.check("terms_cdc", "https://www.cdc.gov/other/agencymaterials.html",
                         ["Most of the information on the CDC and ATSDR websites is not subject to copyright, is in the public domain, and may be freely used or reproduced without obtaining copyright permission."],
                         ["public domain", "copyright", "endorsement"]),
    "who": T.check("terms_who", "https://www.who.int/about/policies/publishing/copyright",
                   ["The CC BY-NC-SA 3.0 IGO licence allows users to freely copy, reproduce, reprint, distribute, translate and adapt the work for non-commercial purposes",
                    "The use of WHO materials that are not available under the CC BY-NC-SA 3.0 IGO licence is subject to permission being granted by WHO."],
                   ["copyright", "reproduce", "commercial", "licence", "license"]),
    "jecfa_legal_notice": T.check("terms_jecfa", "https://apps.who.int/food-additives-contaminants-jecfa-database/Home/About",
                                  [], ["copyright", "reproduc", "re-use", "reuse", "commercial"]),
}

write(__file__, out)
