#!/usr/bin/env python3
"""Round 39 (2026-12-05): oil and gas wells. Colorado ECMC well spots (shapefile DBF) and spill/release reports
(Form 19, XLSX with free-text descriptions), the FracFocus chemical disclosure registry (only the DisclosureList_1.csv
member of FracFocusCSV.zip is read, by HTTP range request, so the 445 MB archive is not downloaded) and the BOEM/BSEE
Gulf of America borehole file. Writes wells_measure.json and wells_handcheck_pairs.json. Stdlib only.

No personal data is written: ECMC spill reports carry no person-name column we read (operator names are companies);
FracFocus rows are reduced to API number, state, county, operator company, well name, coordinates and dates; hand-check
pairs carry identifiers, company/well/place names and distances only.
"""
import collections, csv, hashlib, io, json, math, os, random, re, struct, sys, time, urllib.request, zipfile, zlib, html

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as s
from termslib import check

HERE = os.path.dirname(os.path.abspath(__file__))
out = {"run_date": "2026-12-05"}


def get_range(name, url, start, end):
    """GET bytes start..end (inclusive) with the declared User-Agent; recorded like scoutlib.get."""
    path = os.path.join(s.CACHE, name) if s.CACHE else None
    if path and os.path.exists(path):
        body = open(path, "rb").read()
        s.REUSED.append(name)
    else:
        s.REQUESTS += 1
        req = urllib.request.Request(url, headers={"User-Agent": s.UA, "Range": f"bytes={start}-{end}"})
        with urllib.request.urlopen(req, timeout=300) as r:
            body = r.read()
        time.sleep(0.5)
        if path:
            open(path, "wb").write(body)
    s.FETCHED[name] = {"url": url, "range": f"bytes={start}-{end}", "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}
    return body


def dist_m(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def pct(v, p):
    v = sorted(v)
    return round(v[min(len(v) - 1, int(p / 100 * len(v)))], 1) if v else None


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


# 1. ECMC well spots (daily shapefile; only the DBF attribute table is read)
z = zipfile.ZipFile(io.BytesIO(s.get("co_wells.zip", "https://ecmc.state.co.us/documents/data/downloads/gis/WELLS_SHP.ZIP")))
dbf = z.read("Wells.dbf")
n, hl, rl = struct.unpack("<IHH", dbf[4:12])
fields, p = [], 32
while dbf[p] != 0x0D:
    fields.append((dbf[p:p + 11].split(b"\0")[0].decode(), dbf[p + 16]))
    p += 32
wells = []
for i in range(n):
    r = dbf[hl + i * rl: hl + (i + 1) * rl]
    if r[:1] == b"*":
        continue
    q, rec = 1, {}
    for nm, ln in fields:
        rec[nm] = r[q:q + ln].decode("latin1").strip()
        q += ln
    wells.append(rec)
co_by_api = collections.defaultdict(list)
for w in wells:
    co_by_api[w["API_Label"]].append(w)
stat = collections.Counter(w["Facil_Stat"] for w in wells)
spud = sorted(w["Spud_Date"] for w in wells if w["Spud_Date"])
out["ecmc_wells"] = {
    "zip_members": z.namelist(), "dbf_rows": n, "rows": len(wells), "fields": [f for f, _ in fields],
    "distinct_api_label": len(co_by_api), "api_label_shape_ok": sum(1 for k in co_by_api if re.fullmatch(r"05-\d{3}-\d{5}", k)),
    "facility_status": dict(stat.most_common(12)), "well_class": dict(collections.Counter(w["Well_Class"] for w in wells).most_common(10)),
    "with_coordinates": sum(1 for w in wells if num(w["Latitude"]) and num(w["Longitude"])),
    "distinct_operators": len({w["Operat_Num"] for w in wells}),
    "oldest_spud": spud[0] if spud else None, "newest_spud": spud[-1] if spud else None,
    "spud_2025": sum(1 for d in spud if d.startswith("2025")), "spud_2026": sum(1 for d in spud if d.startswith("2026")),
    "newest_status_date": max(w["Stat_Date"] for w in wells if w["Stat_Date"]),
}

# 2. ECMC spill/release reports (Form 19): the workbook uses the x: namespace prefix, so it is parsed here.
z = zipfile.ZipFile(io.BytesIO(s.get("co_spills.zip", "https://ecmc.state.co.us/documents/data/downloads/environmental/SPILLS.zip")))
xb = zipfile.ZipFile(io.BytesIO(z.read("Spills.xlsx")))
ss = xb.read("xl/sharedStrings.xml").decode("utf-8")
shared = [html.unescape("".join(re.findall(r"<(?:x:)?t[^>]*>(.*?)</(?:x:)?t>", si, flags=re.S)))
          for si in re.findall(r"<(?:x:)?si>(.*?)</(?:x:)?si>", ss, flags=re.S)]
del ss
sheet = xb.read("xl/worksheets/sheet1.xml").decode("utf-8")
rows = []
for row in re.finditer(r"<x:row[^>]*>(.*?)</x:row>", sheet, flags=re.S):
    cells = {}
    for ref, attrs, inner in re.findall(r'<x:c r="([A-Z]+)\d+"([^>]*?)(?:/>|>(.*?)</x:c>)', row.group(1), flags=re.S):
        v = re.search(r"<x:v>(.*?)</x:v>", inner or "", flags=re.S)
        val = shared[int(v.group(1))] if (v and 't="s"' in attrs) else (html.unescape(v.group(1)) if v else "")
        col = 0
        for ch in ref:
            col = col * 26 + ord(ch) - 64
        cells[col] = val
    rows.append([cells.get(i, "") for i in range(1, max(cells) + 1)] if cells else [])
del sheet
head = rows[0]
spills = [dict(zip(head, r)) for r in rows[1:] if r]
TEXT = ["Spill Description", "Additional Spill Details", "Root Cause", "Preventative Measures", "Other Description",
        "Area Depth Determined", "Geology Description", "Other Disposition Description"]


def mdy(d):
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", d or "")
    return f"{m.group(3)}-{m.group(1)}-{m.group(2)}" if m else None


disc = sorted(x for x in (mdy(r.get("Date of Discovery")) for r in spills) if x)
rep = sorted(x for x in (mdy(r.get("Initial Report Date")) for r in spills) if x)
text_stats = {}
for f in TEXT:
    vals = [r.get(f, "").strip() for r in spills if r.get(f, "").strip()]
    text_stats[f] = {"rows": len(vals), "characters": sum(len(v) for v in vals)}
alltext = [" ".join(r.get(f, "") for f in TEXT) for r in spills]
API_TXT = re.compile(r"\b05-?(\d{3})-?(\d{5})\b")
REGEX = {
    "api_number_in_text": API_TXT,
    "volume_bbl": re.compile(r"\b\d[\d,.]*\s*(?:bbls?|barrels?)\b", re.I),
    "groundwater": re.compile(r"\bground\s?water\b", re.I),
    "flowline_or_pipeline": re.compile(r"\b(?:flow\s?line|pipe\s?line)s?\b", re.I),
    "tank_or_separator": re.compile(r"\b(?:tank|separator|heater treater)s?\b", re.I),
    "corrosion_or_failure": re.compile(r"\b(?:corrosion|corroded|failure|failed|leak(?:ed|ing)?)\b", re.I),
    "produced_water": re.compile(r"\bproduced water\b", re.I),
    "wildlife_or_surface_water": re.compile(r"\b(?:creek|river|stream|ditch|pond|wildlife)\b", re.I),
}
regex_hits = {k: sum(1 for t in alltext if rx.search(t)) for k, rx in REGEX.items()}
fac_types = collections.Counter(r.get("Facility Type", "").strip() for r in spills)
with_api = [r for r in spills if r.get("API County Code", "").strip() and r.get("API Sequence Number", "").strip()]
out["ecmc_spills"] = {
    "zip_members": z.namelist(), "rows": len(spills), "columns": len(head),
    "distinct_document_numbers": len({r.get("Document #") for r in spills}),
    "distinct_tracking_numbers": len({r.get("Tracking #") for r in spills}),
    "report_kind": dict(collections.Counter(r.get("Report") for r in spills).most_common()),
    "oldest_discovery": disc[0], "newest_discovery": disc[-1], "newest_initial_report": rep[-1],
    "initial_reports_2025": sum(1 for d in rep if d.startswith("2025")), "initial_reports_2026": sum(1 for d in rep if d.startswith("2026")),
    "facility_type_top": dict(fac_types.most_common(10)),
    "rows_with_structured_api": len(with_api),
    "free_text": text_stats, "rows_with_any_text": sum(1 for t in alltext if t.strip()),
    "regex_rows": regex_hits,
    "person_columns_note": "No person-name column is read; Surface Owner is a category (FEE, STATE, FEDERAL). Operator is a company.",
}

# 2b. Spill -> well joins (same publisher): structured API county+sequence, and API numbers written in the text.
sp_keys = {f"05-{r['API County Code'].strip()}-{r['API Sequence Number'].strip()}" for r in with_api}
txt_keys = set()
for t in alltext:
    for m in API_TXT.finditer(t):
        txt_keys.add(f"05-{m.group(1)}-{m.group(2)}")
out["join_spills_to_wells"] = {
    "structured_api_distinct": len(sp_keys), "structured_api_resolved": sum(1 for k in sp_keys if k in co_by_api),
    "text_api_distinct": len(txt_keys), "text_api_resolved": sum(1 for k in txt_keys if k in co_by_api),
    "text_api_not_in_structured": len(txt_keys - sp_keys),
}

# 3. FracFocus: read the zip central directory, then range-fetch only DisclosureList_1.csv.
FF = "https://www.fracfocusdata.org/digitaldownload/FracFocusCSV.zip"
req = urllib.request.Request(FF, method="HEAD", headers={"User-Agent": s.UA})
with urllib.request.urlopen(req, timeout=60) as r:
    total = int(r.headers["Content-Length"])
    ff_modified = r.headers.get("Last-Modified")
s.REQUESTS += 1
time.sleep(0.5)
tail = get_range("ff_tail.bin", FF, total - 200000, total - 1)
e = tail.rfind(b"PK\x05\x06")
cd_n, cd_size, cd_off = struct.unpack("<HII", tail[e + 10:e + 20])
members, p = [], 0
while True:
    k = tail.find(b"PK\x01\x02", p)
    if k < 0:
        break
    csize, usize = struct.unpack("<II", tail[k + 20:k + 28])
    nl, el, cl = struct.unpack("<HHH", tail[k + 28:k + 34])
    off = struct.unpack("<I", tail[k + 42:k + 46])[0]
    members.append({"name": tail[k + 46:k + 46 + nl].decode(), "compressed": csize, "uncompressed": usize, "offset": off})
    p = k + 46 + nl + el + cl
dl = next(m for m in members if m["name"] == "DisclosureList_1.csv")
part = get_range("ff_disclosurelist.part", FF, dl["offset"], dl["offset"] + 30 + len(dl["name"]) + 64 + dl["compressed"] - 1)
nl, el = struct.unpack("<HH", part[26:30])
raw = zlib.decompressobj(-15).decompress(part[30 + nl + el: 30 + nl + el + dl["compressed"]])
assert len(raw) == dl["uncompressed"], (len(raw), dl["uncompressed"])
ff = list(csv.DictReader(io.StringIO(raw.decode("utf-8", "replace"))))
jobs = [x for x in (re.match(r"(\d+)/(\d+)/(\d{4})", r["JobStartDate"]) for r in ff) if x]
jy = collections.Counter(int(m.group(3)) for m in jobs)
out["fracfocus"] = {
    "archive_bytes": total, "archive_last_modified": ff_modified, "archive_members": [m["name"] for m in members],
    "disclosure_rows": len(ff), "distinct_disclosure_ids": len({r["DisclosureId"] for r in ff}),
    "distinct_api14": len({r["APINumber"] for r in ff}), "distinct_api10": len({r["APINumber"][:10] for r in ff}),
    "api14_shape_ok": sum(1 for r in ff if re.fullmatch(r"\d{14}", r["APINumber"])),
    "states_top": dict(collections.Counter(r["StateName"] for r in ff).most_common(12)),
    "federal_well_true": sum(1 for r in ff if r["FederalWell"] == "True"), "indian_well_true": sum(1 for r in ff if r["IndianWell"] == "True"),
    "job_start_years": {y: jy[y] for y in sorted(jy) if y >= 2020}, "newest_job_start_year": max(y for y in jy if y <= 2026),
    "columns": list(ff[0].keys()),
}

# 4. FracFocus -> ECMC (declared: the API well number cited by the disclosure). 10-digit API (state-county-sequence).
ffco = [r for r in ff if r["APINumber"].startswith("05")]
ff_api10 = collections.defaultdict(list)
for r in ffco:
    a = r["APINumber"]
    ff_api10[f"{a[0:2]}-{a[2:5]}-{a[5:10]}"].append(r)
matched = [k for k in ff_api10 if k in co_by_api]
dists = []
for k in matched:
    f0, w0 = ff_api10[k][0], co_by_api[k][0]
    a, b = (num(f0["Latitude"]), num(f0["Longitude"])), (num(w0["Latitude"]), num(w0["Longitude"]))
    if None not in a + b:
        dists.append(dist_m(a, b))
out["join_fracfocus_to_ecmc"] = {
    "fracfocus_colorado_rows": len(ffco), "fracfocus_colorado_distinct_api10": len(ff_api10),
    "resolved_api10": len(matched), "unresolved_api10": len(ff_api10) - len(matched),
    "ecmc_wells_with_a_disclosure": len(matched),
    "distance_m": {"pairs": len(dists), "p50": pct(dists, 50), "p90": pct(dists, 90), "p99": pct(dists, 99),
                   "within_250m": sum(1 for d in dists if d <= 250), "over_1km": sum(1 for d in dists if d > 1000)},
}
rnd = random.Random(20261205)
pairs = []
for k in rnd.sample(sorted(matched), 20):
    f0, w0 = ff_api10[k][0], co_by_api[k][0]
    a, b = (num(f0["Latitude"]), num(f0["Longitude"])), (num(w0["Latitude"]), num(w0["Longitude"]))
    pairs.append({"api10": k, "fracfocus": {"api14": f0["APINumber"], "county": f0["CountyName"], "operator": f0["OperatorName"],
                                             "well_name": f0["WellName"], "job_start": f0["JobStartDate"].split(" ")[0]},
                  "ecmc": {"county_code": w0["API_County"], "operator": w0["Operator"], "well_title": w0["Well_Title"],
                           "spud": w0["Spud_Date"], "status": w0["Facil_Stat"]},
                  "distance_m": round(dist_m(a, b), 1) if None not in a + b else None})

# 5. BOEM borehole file (Gulf of America OCS; 12-digit API well numbers)
z = zipfile.ZipFile(io.BytesIO(s.get("boem_borehole.zip", "https://www.data.boem.gov/Well/Files/BoreholeRawData.zip")))
bh = list(csv.DictReader(io.StringIO(z.read("BoreholeRawData/mv_boreholes_all.txt").decode("latin1"))))
sp = [x for x in (re.match(r"(\d+)/(\d+)/(\d{4})", r["WELL_SPUD_DATE"]) for r in bh) if x]
sy = collections.Counter(int(m.group(3)) for m in sp)
spud_iso = sorted(f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}" for m in sp)
bh_api = {r["API_WELL_NUMBER"] for r in bh}
ff_api12 = {r["APINumber"][:12] for r in ff}
out["boem_borehole"] = {
    "zip_members": z.namelist(), "rows": len(bh), "distinct_api12": len(bh_api),
    "api12_shape_ok": sum(1 for a in bh_api if re.fullmatch(r"\d{12}", a)),
    "state_code_prefix": dict(collections.Counter(a[:2] for a in bh_api).most_common(5)),
    "status_code_top": dict(collections.Counter(r["BOREHOLE_STAT_CD"] for r in bh).most_common(8)),
    "newest_spud": spud_iso[-1], "oldest_spud": spud_iso[0], "spud_2025": sy.get(2025, 0), "spud_2026": sy.get(2026, 0),
    "fracfocus_api12_also_in_boem": len(bh_api & ff_api12),
}

# 6. Terms and access
out["terms"] = {
    "usa_gov": check("usa_gov_copyright.html", "https://www.usa.gov/government-copyright",
                     ["Government work is something created by a U.S. government officer or employee as part of their official duties."]),
    "boem_disclaimer": check("boem_disclaimer.html", "https://www.data.boem.gov/Main/HtmlPage.aspx?page=Disclaimer",
                             ["This accessible computer data is from a working database which is derived by entering data from documents submitted to the Federal Government from oil companies, other Government Agencies, and/or the public."]),
    "fracfocus_data_download_status_from_this_egress": s.status("https://fracfocus.org/data-download"),
    "ecmc_downloads_page_status_from_this_egress": s.status("https://ecmc.colorado.gov/data-maps-reports/downloadable-data-documents"),
}
json.dump({"seed": 20261205, "pairs": pairs}, open(os.path.join(HERE, "wells_handcheck_pairs.json"), "w"), indent=1, ensure_ascii=False)
s.write(__file__, out)
