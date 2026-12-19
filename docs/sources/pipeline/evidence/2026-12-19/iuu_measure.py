"""Round 43 (2026-12-19) scout: iuu-fishing-vessel-listings.

One listing of a vessel on an illegal, unreported and unregulated (IUU) fishing vessel list. Measures the RFMO lists
that answer the scout (CCAMLR, ICCAT, NAFO, IOTC, NPFC, SIOFA), the EU Union list (Implementing Regulation (EU)
2026/2045 from the Publications Office Cellar; EUR-Lex itself answers an empty HTTP 202 challenge), the NOAA 2026
Report to Congress (free text), and records the gated or RED lists (CCSBT, NEAFC, GFCM, SPRFMO, WCPFC, IATTC, SEAFO,
TMT Combined IUU list). Joins: check-digit-valid IMO numbers between listing bodies (declared), EU-cited ICCAT serial
numbers (declared), NOAA report vessel names against list names (candidate), and a cross-dataset note on IMO overlap
with the Paris MoU and Med MoU current detention lists (EMSA THETIS JSON; measured only, Paris MoU is RED).
Owner and operator names are counted, never copied out (some may be private individuals).
Stdlib only. Run: cd docs/sources/pipeline/evidence/2026-12-19 && SCOUT_CACHE=... python3 iuu_measure.py
"""
import collections, html, io, json, os, re, sys, urllib.error, urllib.request, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as S
import termslib as T

out = {"run": "2026-12-19", "dataset": "iuu-fishing-vessel-listings"}


def visible(b):
    t = b.decode("utf-8", "replace") if isinstance(b, bytes) else b
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", t, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()


def cell(x):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip()


def imo_ok(s):
    """A 7-digit IMO ship number in the ship range with a valid check digit."""
    s = str(s).strip()
    if not re.fullmatch(r"[5-9]\d{6}", s):
        return False
    d = [int(c) for c in s]
    return sum(d[i] * (7 - i) for i in range(6)) % 10 == d[6]


def imos_in(text):
    return {m for m in re.findall(r"(?<!\d)(\d{7})(?!\d)", text) if imo_ok(m)}


def norm_name(s):
    s = re.sub(r"[^A-Z0-9 ]", " ", s.upper())
    s = re.sub(r"\bNO\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def pdf_text(b):
    """Text of a simple PDF: WinAnsi fonts and Identity-H fonts with ToUnicode (round 42 extractor, fincomp_measure.py)."""
    objs = {}
    for m in re.finditer(rb"(\d+) 0 obj(.*?)endobj", b, flags=re.S):
        objs[int(m.group(1))] = m.group(2)
    for k, v in list(objs.items()):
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


def get_nocache(name, url, accept="*/*"):
    """GET that records the HTTP status and body length without raising (for challenge pages answering 202 with no body)."""
    S.REQUESTS += 1
    req = urllib.request.Request(url, headers={"User-Agent": S.UA, "Accept": accept})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            body = r.read()
            res = {"url": url, "http_status": r.status, "bytes": len(body)}
    except urllib.error.HTTPError as e:
        res = {"url": url, "http_status": e.code}
    except Exception as e:
        res = {"url": url, "error": type(e).__name__}
    import time
    time.sleep(0.5)
    return res


LISTS = {}  # body -> list of records {names:set, imos:set, ircs, listed, origin}

# ---------------- CCAMLR (HTML tables, NCP and CP lists) ----------------
cc = {"lists": {}}
for part, url in [("non_contracting_party", "https://www.ccamlr.org/en/compliance/iuu-vessel-lists"),
                  ("contracting_party", "https://www.ccamlr.org/en/compliance/contracting-party-iuu-vessel-list")]:
    t = S.get(f"ccamlr_{part}", url).decode("utf-8", "replace")
    recs = []
    for tb in re.findall(r"<table.*?</table>", t, flags=re.S):
        for r in re.findall(r"<tr.*?</tr>", tb, flags=re.S):
            tds = re.findall(r'<td\s+class="views-field ([^"]+)">(.*?)</td>', r, flags=re.S)
            if not tds:
                continue
            f = {k.split()[-1]: v for k, v in tds}
            title = f.get("views-field-title", "")
            name = cell(re.split(r'<div class="previous-names-wrapper">', title)[0])
            prev = [cell(x) for x in re.findall(r"<li[^>]*>(.*?)</li>", title, flags=re.S)]
            acts = [cell(x) for x in re.findall(r"<li[^>]*>(.*?)</li>", f.get("views-field-nothing", ""), flags=re.S)]
            imo = cell(f.get("views-field-field-imo-number", ""))
            owner_cell = f.get("views-field-nothing-1", "")
            recs.append({"name": name, "prev": prev, "imo": imo, "ircs": cell(f.get("views-field-field-callsign", "")),
                         "flag": cell(f.get("views-field-field-flag", "")), "listed": cell(f.get("views-field-field-date-listed", "")),
                         "activities": acts, "has_owner": bool(cell(owner_cell))})
    years = collections.Counter(r["listed"][:4] for r in recs)
    cc["lists"][part] = {"url": url, "records": len(recs), "with_valid_imo": sum(1 for r in recs if imo_ok(r["imo"])),
                         "with_imo_field_filled": sum(1 for r in recs if r["imo"]), "with_previous_names": sum(1 for r in recs if r["prev"]),
                         "previous_names_total": sum(len(r["prev"]) for r in recs), "with_call_sign": sum(1 for r in recs if r["ircs"]),
                         "with_owner_text": sum(1 for r in recs if r["has_owner"]), "activity_entries": sum(len(r["activities"]) for r in recs),
                         "activity_chars": sum(len(a) for r in recs for a in r["activities"]), "year_listed": dict(sorted(years.items())),
                         "sample_vessel_names": [r["name"] for r in recs[:5]]}
    for r in recs:
        LISTS.setdefault("CCAMLR", []).append({"names": {norm_name(r["name"])} | {norm_name(p) for p in r["prev"]},
                                               "imos": {r["imo"]} if imo_ok(r["imo"]) else set(), "ircs": r["ircs"], "listed": r["listed"], "origin": "CCAMLR", "label": r["name"]})
out["ccamlr"] = cc

# ---------------- ICCAT (xlsx) ----------------
ic = {}
b = S.get("iccat_xlsx", "https://www.iccat.int/Data/IUU/IUU.xlsx")
rows = S.xlsx_rows(b)
hdr, data = rows[0], [dict(zip(rows[0], r + [""] * (len(rows[0]) - len(r)))) for r in rows[1:]]
ICCAT_IDS = {}
rep = collections.Counter()
yrs = collections.Counter()
for r in data:
    m = re.search(r"(\d{4})$", r["DateFrom"])
    yrs[m.group(1) if m else "?"] += 1
    rfmo = r["RepRFMO"]
    abbr = re.sub(r"[^A-Z]", "", "".join(w[0] for w in rfmo.split() if w[:1].isupper())) if rfmo else ""
    rep[rfmo[:80]] += 1
    ICCAT_IDS[r["ICCATID"]] = r
    LISTS.setdefault("ICCAT", []).append({"names": {norm_name(r["VesselName"])}, "imos": {r["IMONo"]} if imo_ok(r["IMONo"]) else set(),
                                          "ircs": r["IRCS"], "listed": r["DateFrom"], "origin": rfmo, "label": r["VesselName"], "id": r["ICCATID"]})
ic = {"url": "https://www.iccat.int/Data/IUU/IUU.xlsx", "columns": hdr, "records": len(data),
      "active_true": sum(1 for r in data if r["Active"] == "True"),
      "with_valid_imo": sum(1 for r in data if imo_ok(r["IMONo"])), "imo_unknown": sum(1 for r in data if r["IMONo"] in ("", "Unknown")),
      "with_call_sign": sum(1 for r in data if r["IRCS"] not in ("", "Unknown")),
      "with_owner_named": sum(1 for r in data if r["OwnerName"] not in ("", "Unknown")),
      "reporting_rfmo": dict(rep.most_common(15)), "year_included": dict(sorted(yrs.items())),
      "addinfo_filled": sum(1 for r in data if r["AddInfo"].strip()), "addinfo_chars": sum(len(r["AddInfo"]) for r in data),
      "addinfo_median_chars": sorted(len(r["AddInfo"]) for r in data)[len(data) // 2],
      "listing_page": "https://www.iccat.int/en/IUU.asp"}
page = visible(S.get("iccat_page", "https://www.iccat.int/en/IUU.asp"))
m = re.search(r"Records 1 to 10 of (\d+)", page)
ic["listing_page_total"] = int(m.group(1)) if m else None
out["iccat"] = ic

# ---------------- NAFO (xlsx) ----------------
nb = S.get("nafo_xlsx", "https://www.nafo.int/Portals/0/PDFs/Fisheries/IUU/IUUList-NAFO-01-June-2026.xlsx?ver=vww-RBAHn_h13i4UqDhHTA%3d%3d")
rows = S.xlsx_rows(nb)
data = [dict(zip(rows[0], r + [""] * (len(rows[0]) - len(r)))) for r in rows[1:] if any(x.strip() for x in r)]
orig = collections.Counter(r["Originating RFMO"].strip() for r in data)
for r in data:
    LISTS.setdefault("NAFO", []).append({"names": {norm_name(r["Name"])} | {norm_name(x) for x in re.split(r"[;,/]", r["Previous Name(s)"]) if x.strip()},
                                         "imos": {r["IMO Number"].strip()} if imo_ok(r["IMO Number"]) else set(), "ircs": r["IRCS"],
                                         "listed": r["Original Date listed"], "origin": r["Originating RFMO"].strip(), "label": r["Name"]})
out["nafo"] = {"url": "https://www.nafo.int/Fisheries/IUU", "file": "IUUList-NAFO-01-June-2026.xlsx", "columns": rows[0], "records": len(data),
               "with_valid_imo": sum(1 for r in data if imo_ok(r["IMO Number"])), "originating_rfmo": dict(orig.most_common()),
               "with_previous_names": sum(1 for r in data if r["Previous Name(s)"].strip()),
               "with_call_sign": sum(1 for r in data if r["IRCS"].strip() not in ("", "Unknown"))}

# ---------------- IOTC (PDF) ----------------
iotc_b = S.get("iotc_pdf", "https://www.iotc.org/sites/default/files/documents/compliance/vessel_lists/IUU%20lists/IOTC_IUU_Vessels_List_20260515%28E%2BF%29.pdf")
t = pdf_text(iotc_b)
starts = list(re.finditer(r"(?m)^(20[0-2]\d{4})\n?([A-Z][^\n]*)", t))
recs = []
for i, m in enumerate(starts):
    seg = t[m.start(): starts[i + 1].start() if i + 1 < len(starts) else len(t)]
    name = re.split(r"UNK/INC|\(|Unknown", m.group(2))[0].strip()
    imos = imos_in(seg) - {m.group(1)}
    recs.append({"ref": m.group(1), "name": name, "imos": imos, "chars": len(seg),
                 "contravention": bool(re.search(r"Contravention of IOTC Resolution", seg))})
    LISTS.setdefault("IOTC", []).append({"names": {norm_name(name)}, "imos": imos, "listed": m.group(1)[:4], "origin": "IOTC", "label": name, "id": m.group(1)})
IOTC_REFS = {r["ref"] for r in recs}
out["iotc"] = {"url": "https://www.iotc.org/iotc-iuu-list", "pdf_bytes": len(iotc_b), "text_chars": len(t), "records": len(recs),
               "with_valid_imo": sum(1 for r in recs if r["imos"]), "with_contravention_text": sum(1 for r in recs if r["contravention"]),
               "segments_with_mr_mrs_ms": sum(1 for i, m in enumerate(starts) if re.search(r"\b(?:Mr|Mrs|Ms)\.? [A-Z]", t[m.start(): starts[i + 1].start() if i + 1 < len(starts) else len(t)])),
               "ref_years": dict(sorted(collections.Counter(r["ref"][:4] for r in recs).items())),
               "title": re.search(r"IOTC IUU Vessels List_[0-9-]+", t).group(0) if re.search(r"IOTC IUU Vessels List_[0-9-]+", t) else None}

# ---------------- NPFC (PDF) ----------------
npfc_b = S.get("npfc_pdf", "https://www.npfc.int/system/files/2026-07/2026%20NPFC%20IUU%20VesselList_20260417.pdf")
t = pdf_text(npfc_b)
dates = re.findall(r"\b\d{1,2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? (20\d\d)\b", t)
out["npfc"] = {"url": "https://www.npfc.int/2026-iuu-vessel-list", "pdf_bytes": len(npfc_b), "text_chars": len(t),
               "valid_imos": sorted(imos_in(t)), "summary_of_activities_headers": len(re.findall(r"j\. Summary of activities", t)), "patrol_or_sighting_phrases": len(re.findall(r"(?i)\b(?:was seen|sighted|patrol vessel|transship)", t)),
               "listing_years_in_dates": dict(sorted(collections.Counter(dates).items())),
               "updated": (re.search(r"Updated (\d+ \w+ \d{4})", t) or [None, None])[1]}
# Vessel names are not separable reliably from this PDF's text layout, so only IMO numbers enter the joins.
LISTS["NPFC"] = [{"names": set(), "imos": {i}, "origin": "NPFC", "label": i} for i in sorted(imos_in(t))]

# ---------------- SIOFA (PDF) ----------------
siofa_b = S.get("siofa_pdf", "https://siofa.org/sites/default/files/SIOFA-IUU-Vessels-List-2026-07-17.pdf")
t = pdf_text(siofa_b)
siofa_imos = imos_in(t)
LISTS["SIOFA"] = [{"names": set(), "imos": {i}, "origin": "SIOFA", "label": i} for i in sorted(siofa_imos)]
out["siofa"] = {"url": "https://siofa.org/mcs/iuu-vessels", "pdf_bytes": len(siofa_b), "text_chars": len(t), "valid_imos": len(siofa_imos),
                "first_update_line": (re.search(r"\d{2}-\d{2}-\d{4} Updates[^\n]*", t) or [None])[0]}

# ---------------- EU Union list (Implementing Regulation (EU) 2026/2045, Cellar XHTML) ----------------
eu_url = "https://publications.europa.eu/resource/celex/32026R2045"
# The CELEX URI content-negotiates (it needs Accept and Accept-Language and redirects to the Cellar manifestation);
# the manifestation it resolved to on 2026-12-19 is fetched directly.
eu_doc = "https://publications.europa.eu/resource/cellar/dd55fd4a-b09d-11f1-b9e5-01aa75ed71a1.0006.03/DOC_1"
eu_b = S.get("eu_2026_2045_xhtml", eu_doc)
t = eu_b.decode("utf-8", "replace")
big = max(re.findall(r"<table.*?</table>", t, flags=re.S), key=len)
eurows = []
for r in re.findall(r"<tr.*?</tr>", big, flags=re.S):
    c = [cell(x) for x in re.findall(r"<td.*?</td>", r, flags=re.S)]
    if len(c) == 4 and not c[0].startswith("IMO"):
        eurows.append(c)
listed_in = collections.Counter()
eu_refs = collections.Counter()
eu_iccat_ids, eu_iotc_ids = [], []
for c in eurows:
    for body in re.split(r",\s*", c[3]):
        listed_in[re.sub(r"\s*\(.*", "", body).strip()] += 1
    for num, body in re.findall(r"(\d+)\s*\[([A-Z]+)\]", c[0]):
        eu_refs[body] += 1
        if body == "ICCAT":
            eu_iccat_ids.append(num)
        if body == "IOTC":
            eu_iotc_ids.append(num)
    names = {norm_name(re.sub(r"\(.*", "", c[1]))} | {norm_name(x) for x in re.findall(r":\s*([^;)]+)", c[1])}
    first = re.match(r"\s*(\d{7})\b", c[0])
    LISTS.setdefault("EU", []).append({"names": names, "imos": {first.group(1)} if first and imo_ok(first.group(1)) else set(),
                                       "origin": c[3], "label": re.sub(r"\(.*", "", c[1]).strip()})
evis = visible(eu_b)
out["eu"] = {"url": eu_url, "manifestation": eu_doc, "eur_lex_eli": "https://eur-lex.europa.eu/eli/reg_impl/2026/2045/oj/eng", "bytes": len(eu_b), "text_chars": len(evis),
             "annex_rows": len(eurows), "rows_with_valid_imo_first": sum(1 for x in LISTS["EU"] if x["imos"]),
             "rows_with_previous_name_note": sum(1 for c in eurows if "previous name" in c[1]),
             "rows_with_rfmo_reference": sum(1 for c in eurows if re.search(r"\[[A-Z]+\]", c[0])),
             "rfmo_reference_counts": dict(eu_refs.most_common()), "listed_in_rfmo_counts": dict(listed_in.most_common()),
             "amending_acts_cited": len(re.findall(r"Implementing Regulations? \(EU\)", evis[:6000])),
             "recital_delisting_mentions": len(re.findall(r"has been removed from the list", evis)),
             "eur_lex_direct": get_nocache("eurlex_eli", "https://eur-lex.europa.eu/eli/reg_impl/2026/2045/oj/eng")}

# ---------------- NOAA 2026 Report to Congress (free text) ----------------
noaa_url = "https://www.fisheries.noaa.gov/s3/2026-07/report-to-congress-intl-fish-mgmt-june2026-508.pdf"
noaa_b = S.get("noaa_rtc_2026", noaa_url)
nt = pdf_text(noaa_b)
flat = re.sub(r"\s+", " ", nt)
noaa_vessels = set()
for m in re.finditer(r"\bF/Vs? ((?:[A-Z][\w'-]+)(?: (?:No\. )?[A-Z0-9][\w'-]*){0,3})(?: and ((?:[A-Z][\w'-]+)(?: [A-Z0-9][\w'-]*){0,3}))?", flat):
    for g in m.groups():
        if g:
            noaa_vessels.add(g.strip())
for m in re.finditer(r"\bvessel ((?:[A-Z][a-z]+ ){0,2}[A-Z][a-z]+)\b(?= \(| was| engaged| observed)", flat):
    noaa_vessels.add(m.group(1))
body_mentions = {b_: len(re.findall(rf"\b{b_}\b", flat)) for b_ in ["CCAMLR", "ICCAT", "IOTC", "WCPFC", "IATTC", "NAFO", "NPFC", "SPRFMO", "SIOFA", "GFCM", "CCSBT", "NEAFC", "SEAFO"]}
out["noaa_rtc"] = {"url": noaa_url, "landing": "https://www.fisheries.noaa.gov/international/international-affairs/report-iuu-fishing-bycatch-and-shark-catch",
                   "pdf_bytes": len(noaa_b), "text_chars": len(flat), "pages_text_marker": "Improving International Fisheries Management 2026 Report to Congress" in flat,
                   "iuu_vessel_list_phrases": len(re.findall(r"IUU vessel list", flat, flags=re.I)), "vessel_word": len(re.findall(r"\bvessels?\b", flat, flags=re.I)),
                   "valid_imos_in_text": sorted(imos_in(flat)), "vessel_names_extracted": sorted(noaa_vessels), "rfmo_mentions": body_mentions}

# ---------------- Joins ----------------
def imo_set(body):
    return set().union(*[r["imos"] for r in LISTS.get(body, [])]) if LISTS.get(body) else set()

bodies = ["CCAMLR", "ICCAT", "NAFO", "IOTC", "NPFC", "SIOFA", "EU"]
imo_sets = {b_: imo_set(b_) for b_ in bodies}
matrix = {}
for i, a in enumerate(bodies):
    for bb in bodies[i + 1:]:
        matrix[f"{a}~{bb}"] = {"shared": len(imo_sets[a] & imo_sets[bb]), "a_imos": len(imo_sets[a]), "b_imos": len(imo_sets[bb])}
allimo = set().union(*imo_sets.values())
# ICCAT matches of CCAMLR IMOs split by the reporting RFMO of the ICCAT row (cross-listed vs ICCAT's own listing).
cc_ic = []
for r in LISTS["ICCAT"]:
    if r["imos"] & imo_sets["CCAMLR"]:
        ccrec = next(x for x in LISTS["CCAMLR"] if x["imos"] & r["imos"])
        cc_ic.append({"imo": sorted(r["imos"])[0], "iccat_name": r["label"], "ccamlr_name": ccrec["label"], "iccat_reporting_rfmo": r["origin"][:90],
                      "name_equal_or_previous": bool(ccrec["names"] & r["names"]), "iccat_listed": r["listed"], "ccamlr_listed": ccrec["listed"]})
# Names: for IMO matches, do the vessel names agree (current or previous)?
def name_agree(a, bb):
    ok = tot = 0
    for r in LISTS[a]:
        for s in LISTS[bb]:
            if r["imos"] & s["imos"]:
                tot += 1
                ok += bool(r["names"] & s["names"])
    return {"pairs": tot, "name_or_previous_name_equal": ok}
out["joins"] = {
    "imo_valid_by_body": {b_: len(v) for b_, v in imo_sets.items()},
    "imo_union_all_bodies": len(allimo),
    "imo_pairwise": matrix,
    "imo_in_2plus_bodies": sum(1 for i in allimo if sum(i in v for v in imo_sets.values()) >= 2),
    "ccamlr_to_iccat_imo_matches": cc_ic,
    "name_agreement_on_imo_match": {f"{a}~{bb}": name_agree(a, bb) for a, bb in [("CCAMLR", "ICCAT"), ("CCAMLR", "NAFO"), ("ICCAT", "NAFO"), ("NAFO", "EU"), ("ICCAT", "EU"), ("IOTC", "EU")]},
    "eu_cited_iccat_serials": {"cited": len(eu_iccat_ids), "resolve_to_iccat_xlsx_ICCATID": sum(1 for x in eu_iccat_ids if x in ICCAT_IDS),
                               "unresolved": [x for x in eu_iccat_ids if x not in ICCAT_IDS][:20]},
    "eu_cited_iotc_refs": {"cited": len(eu_iotc_ids), "resolve_to_iotc_pdf_ref": sum(1 for x in eu_iotc_ids if x in IOTC_REFS),
                           "unresolved": [x for x in eu_iotc_ids if x not in IOTC_REFS][:20]},
}
# NOAA vessel names against list names (candidate)
name_index = collections.defaultdict(set)
for b_, recs_ in LISTS.items():
    for r in recs_:
        for n in r["names"]:
            if n:
                name_index[n].add(b_)
noaa_hits = {v: sorted(name_index.get(norm_name(v), [])) for v in sorted(noaa_vessels)}
out["joins"]["noaa_names_to_lists"] = {"names_extracted": len(noaa_vessels), "names_on_a_list": sum(1 for v in noaa_hits.values() if v), "hits": noaa_hits}

# ---------------- PSC cross-dataset note (measurement only) ----------------
psc = {}
for nm, url in [("paris_mou_current", "https://portal.emsa.europa.eu/o/portlet-public/rest/detention/getCurrentDetentions.json"),
                ("med_mou_current", "https://portal.emsa.europa.eu/o/portlet-thetismed-public/rest/detention/getCurrentDetentions.json")]:
    b, err = S.try_get(f"psc_{nm}", url)
    if not b:
        psc[nm] = {"url": url, "error": err}
        continue
    js = json.loads(b)
    rows_ = js.get("results", js if isinstance(js, list) else [])
    im = {str(r.get("imoNumber", "")).strip() for r in rows_}
    psc[nm] = {"url": url, "detentions": len(rows_), "valid_imos": sum(1 for i in im if imo_ok(i)), "overlap_with_iuu_imos": sorted(im & allimo)}
out["psc_cross_dataset"] = psc

# ---------------- Gated / RED members ----------------
gated = {}
for nm, url in [("wcpfc", "https://www.wcpfc.int/vessels/iuu-vessel-list"), ("sprfmo", "https://www.sprfmo.int/fisheries/conservation-and-management-measures/cmm-04-iuu-fishing/iuu-lists/"),
                ("gfcm", "https://www.fao.org/gfcm/data/public/fishing-fleet-and-ports/iuu-vessel-list/en"), ("iattc", "https://www.iattc.org/en-US/Management/Vessel-register?shortcut=IUU"),
                ("tmt_download", "https://iuu-vessels.org/Home/Download"), ("neafc_blist", "https://www.neafc.org/mcs/iuu/blist"),
                ("ccsbt", "https://www.ccsbt.org/en/content/iuu-vessel-lists")]:
    b, err = S.try_get(f"gated_{nm}", url)
    if not b:
        gated[nm] = {"url": url, "error": err}
        continue
    v = visible(b)
    gated[nm] = {"url": url, "bytes": len(b), "valid_imos_in_page": len(imos_in(v)),
                 "challenge": "Please wait while your request is being verified" in v, "powerbi_iframe": "app.powerbi.com" in b.decode("utf-8", "replace"),
                 "email_reason_form": "tell us the reason you are downloading" in v}
gated["iattc_ajax"] = get_nocache("iattc_ajax", "https://www.iattc.org/en-US/Vessel/FilterIUUBy?type=IUU")
gated["seafo"] = get_nocache("seafo", "http://www.seafo.org/media/8508683f-678c-479a-aae4-5d38be52ab98/SEAFOweb/pdf/IUU/SEAFO%20IUU%20vessel%20list%202025_pdf")
b, err = S.try_get("neafc_crosslist_pdf", "https://www.neafc.org/system/files/Confirmed%20IUU%20List%20B%20vessels%20listed%20by%20other%20RFMOs%20Article%2044.6%2027%20May%202026.pdf")
gated["neafc_crosslist_pdf"] = {"bytes": len(b) if b else None, "valid_imos": len(imos_in(pdf_text(b))) if b else None}
b, err = S.try_get("ccsbt_pdf", "https://www.ccsbt.org/sites/default/files/userfiles/file/docs_english/CCSBT%20IUU%20List.pdf")
gated["ccsbt_pdf"] = {"bytes": len(b) if b else None, "valid_imos": len(imos_in(pdf_text(b))) if b else None}
out["gated_or_red"] = gated

# ---------------- Terms ----------------
terms = {}
terms["noaa"] = T.check("t_noaa", "https://www.fisheries.noaa.gov/website-policies-and-disclaimers",
                        ["Information presented on this website is considered public information and may be distributed or copied, unless specifically noted otherwise."], ["copyright", "public information"])
terms["eu_commission"] = T.check("t_ec", "https://commission.europa.eu/legal-notice_en",
                                 ["This means that reuse is allowed, provided appropriate credit is given and changes are indicated."], ["reuse"])
terms["nafo"] = T.check("t_nafo", "https://www.nafo.int/Terms",
                        ["You may not obtain or attempt to obtain any materials or information through any means not intentionally made available or provided for through the Northwest Atlantic Fisheries Organization Web Sites."], ["copyright", "reproduc", "commercial"])
terms["neafc"] = T.check("t_neafc", "https://www.neafc.org/policies/terms",
                         ["Reproduction is prohibited other than in accordance with the copyright notice, which forms part of these terms and conditions."], ["reproduc", "copyright"])
terms["ccsbt"] = T.check("t_ccsbt", "https://www.ccsbt.org/en/content/disclaimer-and-copyright",
                         ["No part may be reproduced by any process without prior written permission from the CCSBT."], ["reproduc"])
dis = pdf_text(S.get("t_tmt_disclaimer", "https://iuu-vessels.org/Content/Disclaimer.pdf"))
q = "It is emphasized that all content obtained from this website must be sourced appropriately."
terms["tmt_disclaimer"] = {"url": "https://iuu-vessels.org/Content/Disclaimer.pdf", "quotes": {q: re.sub(r"\s+", " ", q) in re.sub(r"\s+", " ", dis)}}
# Pages with no terms, copyright or legal link on the list page or site footer (silent terms -> AMBER under ADR-0018).
terms["ccamlr_footer"] = T.check("ccamlr_non_contracting_party", "https://www.ccamlr.org/en/compliance/iuu-vessel-lists",
                                 ["Copyright - the Commission for the Conservation of Antarctic Marine Living Resources 2026, All rights reserved."], ["copyright", "reproduc"])
terms["silent"] = {"ccamlr": [S.status(u) for u in ["https://www.ccamlr.org/en/terms-use", "https://www.ccamlr.org/en/copyright"]],
                   "note": "No terms, copyright or legal-notice link on the CCAMLR, ICCAT, IOTC, NPFC or SIOFA list pages; the two CCAMLR guesses are recorded with their status."}
out["terms"] = terms

S.write(__file__, out)
