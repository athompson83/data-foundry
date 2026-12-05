#!/usr/bin/env python3
"""Round 39 (2026-12-05): hospitals. CMS Hospital General Information (Provider Data Catalog, CCN), the CMS QCOR
hospital Statement of Deficiencies (CMS-2567) extract (one row per cited deficiency tag, with the full deficiency
text), and the California Department of Public Health licensed and certified healthcare facility listing (which
cites each certified facility's CCN). Writes hosp_measure.json and hosp_handcheck_pairs.json. Stdlib only.

No personal data is written. The CDPH listing's FACADMIN (administrator name), CONTACT_EMAIL, CONTACT_FAX and
CONTACT_PHONE_NUMBER columns are never counted or copied. The 2567 text refers to patients and staff by number or
role; only character counts and regex row counts are written, never text.
"""
import collections, csv, html, io, json, os, random, re, sys, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as s
from termslib import check

HERE = os.path.dirname(os.path.abspath(__file__))
out = {"run_date": "2026-12-05"}


def norm(t):
    return re.sub(r"[^a-z0-9 ]", "", (t or "").lower().replace("&", " and ")).split()


# 1. CMS Hospital General Information (metastore names the current CSV)
meta = json.loads(s.get("cms_hgi_meta.json", "https://data.cms.gov/provider-data/api/1/metastore/schemas/dataset/items/xubh-q36u"))
url = meta["distribution"][0]["downloadURL"]
hgi = list(csv.DictReader(io.StringIO(s.get("cms_hgi.csv", url).decode("utf-8-sig"))))
hgi_by = {r["Facility ID"]: r for r in hgi}
out["cms_hgi"] = {
    "metastore": {k: meta.get(k) for k in ("title", "modified", "released", "issued")}, "csv_url": url,
    "rows": len(hgi), "distinct_ccn": len(hgi_by), "columns": list(hgi[0].keys()),
    "ccn_shape_ok": sum(1 for k in hgi_by if re.fullmatch(r"[0-9A-Z]{6}", k)),
    "hospital_type": dict(collections.Counter(r["Hospital Type"] for r in hgi).most_common()),
    "ownership_top": dict(collections.Counter(r["Hospital Ownership"] for r in hgi).most_common(6)),
    "emergency_services_yes": sum(1 for r in hgi if r["Emergency Services"] == "Yes"),
    "with_star_rating": sum(1 for r in hgi if r["Hospital overall rating"].isdigit()),
    "states": len({r["State"] for r in hgi}), "california_rows": sum(1 for r in hgi if r["State"] == "CA"),
}

# 2. CMS QCOR hospital 2567 extract (XLSX, inline strings, about 1.2 GB of sheet XML: streamed row by row)
X = "https://qcor.cms.gov/downloadHospital2567"
body = s.get("hosp2567.xlsx", X, timeout=900)
zf = zipfile.ZipFile(io.BytesIO(body))
TXT = re.compile(r'<c r="([A-Z]+)\d+"[^>]*?(?:/>|>(?:<is><t[^>]*>(.*?)</t></is>|<v>(.*?)</v>)?</c>)', re.S)


def rows_of(member):
    buf = ""
    with zf.open(member) as fh:
        while True:
            chunk = fh.read(1 << 22)
            if not chunk:
                break
            buf += chunk.decode("utf-8", "replace")
            while True:
                a = buf.find("<row ")
                b = buf.find("</row>", a)
                if a < 0 or b < 0:
                    break
                cells = {}
                for col, t, v in TXT.findall(buf[a:b]):
                    cells[col] = html.unescape(t or v or "")
                yield cells
                buf = buf[b + 6:]


it = rows_of("xl/worksheets/sheet1.xml")
hdr = next(it)
cols = sorted(hdr, key=lambda c: (len(c), c))
names = [hdr[c] for c in cols]
REGEX = {
    "record_review_or_interview": re.compile(r"\b(?:record review|interview|observation)s?\b", re.I),
    "patient_numbered": re.compile(r"\b(?:Patient|Pt\.?)\s*#?\s*\d+\b", re.I),
    "immediate_jeopardy": re.compile(r"\bimmediate jeopardy\b", re.I),
    "restraint_or_seclusion": re.compile(r"\b(?:restraint|seclusion)s?\b", re.I),
    "fall": re.compile(r"\bfall(?:s|en)?\b", re.I),
    "suicide_or_ligature": re.compile(r"\b(?:suicid\w*|ligature)\b", re.I),
    "infection_control": re.compile(r"\binfection (?:control|prevention)\b", re.I),
    "emergency_department": re.compile(r"\b(?:emergency department|\bED\b)", re.I),
    "transfer": re.compile(r"\btransfer(?:red|s)?\b", re.I),
    "medication": re.compile(r"\bmedication\b", re.I),
}
q_rows = 0
ccns = collections.Counter()
events = set()
dates = []
stype = collections.Counter()
ttype = collections.Counter()
tagp = collections.Counter()
state = collections.Counter()
sub = collections.Counter()
txt_rows = txt_chars = 0
hits = collections.Counter()
q_info = {}
for c in it:
    r = {names[i]: c.get(col, "") for i, col in enumerate(cols)}
    q_rows += 1
    ccn = r["CCN"].strip()
    ccns[ccn] += 1
    events.add(r["Survey Event ID"])
    d = re.match(r"(\d{2})/(\d{2})/(\d{4})", r["Survey Date"]) or re.match(r"(\d{4})-(\d{2})-(\d{2})", r["Survey Date"])
    if d:
        dates.append(f"{d.group(3)}-{d.group(1)}-{d.group(2)}" if "/" in r["Survey Date"] else d.group(0))
    stype[r["Survey Type"]] += 1
    ttype[r["Deficiency Tag Type"]] += 1
    tagp[r["Deficiency Tag"][:1]] += 1
    state[r["State/Territory"]] += 1
    sub[r["Hospital Subtype"]] += 1
    text = " ".join(r[f"Statement of Deficiency Text (Part {i})"] for i in range(1, 5)).strip()
    if text:
        txt_rows += 1
        txt_chars += len(text)
        for k, rx in REGEX.items():
            if rx.search(text):
                hits[k] += 1
    if ccn not in q_info:
        q_info[ccn] = {"name": r["Facility Name"], "address": r["Street Address"], "city": r["City"], "state": r["State/Territory"], "subtype": r["Hospital Subtype"]}
dates.sort()
yc = collections.Counter(x[:4] for x in dates)
out["cms_qcor_2567"] = {
    "url": X, "sheet_xml_bytes": zf.getinfo("xl/worksheets/sheet1.xml").file_size, "columns": names,
    "rows": q_rows, "distinct_ccn": len(ccns), "distinct_survey_events": len(events),
    "oldest_survey": dates[0], "newest_survey": dates[-1], "rows_by_year_recent": {y: yc[y] for y in sorted(yc) if y >= "2020"},
    "survey_type_top": dict(stype.most_common(8)), "tag_type": dict(ttype.most_common()), "tag_prefix": dict(tagp.most_common(8)),
    "hospital_subtype": dict(sub.most_common(10)), "states": len(state), "california_rows": state.get("CA", 0),
    "rows_with_text": txt_rows, "text_characters": txt_chars, "regex_rows": dict(hits.most_common()),
    "ccn_in_hgi": sum(1 for k in ccns if k in hgi_by),
}
del body, zf

# 3. CDPH licensed and certified healthcare facility listing (monthly, CHHS Open Data)
pkg = json.loads(s.get("chhs_pkg.json", "https://data.chhs.ca.gov/api/3/action/package_show?id=healthcare-facility-locations"))["result"]
res = next(r for r in pkg["resources"] if r["url"].endswith("health_facility_locations.csv"))
ca = list(csv.DictReader(io.StringIO(s.get("ca_fac_loc.csv", res["url"]).decode("utf-8-sig", "replace"))))
EXCLUDED = ["FACADMIN", "CONTACT_EMAIL", "CONTACT_FAX", "CONTACT_PHONE_NUMBER"]
HOSP = {"GACH", "AH", "APH", "CHSH"}
ca_h = [r for r in ca if r["FAC_TYPE_CODE"] in HOSP]
out["cdph_facilities"] = {
    "package": {"title": pkg["title"], "data_license": pkg.get("data_license"), "license_id": pkg.get("license_id"),
                "metadata_modified": pkg["metadata_modified"], "accrual_periodicity": pkg.get("accrual_periodicity")},
    "csv_url": res["url"], "rows": len(ca), "columns": len(ca[0]), "excluded_person_or_contact_columns": EXCLUDED,
    "data_date": dict(collections.Counter(r["DATA_DATE"] for r in ca).most_common(2)),
    "fac_type_top": dict(collections.Counter(r["FAC_TYPE_CODE"] for r in ca).most_common(12)),
    "rows_with_ccn": sum(1 for r in ca if r["CCN"].strip()), "distinct_ccn": len({r["CCN"].strip() for r in ca if r["CCN"].strip()}),
    "hospital_rows (GACH, AH, APH, CHSH)": len(ca_h), "hospital_rows_with_ccn": sum(1 for r in ca_h if r["CCN"].strip()),
    "critical_access_hospital_flag": dict(collections.Counter(r["CRITICAL_ACCESS_HOSPITAL"] for r in ca_h).most_common()),
    "hospital_rows_with_hcai_id": sum(1 for r in ca_h if r["HCAI_ID"].strip()), "hospital_rows_with_npi": sum(1 for r in ca_h if r["NPI"].strip()),
    "trauma_ctr": dict(collections.Counter(r["TRAUMA_CTR"] for r in ca_h).most_common(6)),
}

# 4. Joins on the CMS Certification Number (CCN) cited by CDPH
ca_ccn = collections.defaultdict(list)
for r in ca_h:
    if r["CCN"].strip():
        ca_ccn[r["CCN"].strip()].append(r)
m_hgi = [k for k in ca_ccn if k in hgi_by]
m_q = [k for k in ca_ccn if k in q_info]
hgi_ca = {k for k, r in hgi_by.items() if r["State"] == "CA"}
out["join_cdph_to_hgi"] = {"cdph_hospital_ccn_distinct": len(ca_ccn), "resolved": len(m_hgi),
                           "hgi_california_ccn": len(hgi_ca), "hgi_california_ccn_cited_by_cdph": len(hgi_ca & set(ca_ccn)),
                           "ccns_on_more_than_one_cdph_row": sum(1 for v in ca_ccn.values() if len(v) > 1)}
q_ca = {k for k, v in q_info.items() if v["state"] == "CA"}
out["join_cdph_to_qcor"] = {"cdph_hospital_ccn_distinct": len(ca_ccn), "resolved": len(m_q),
                            "qcor_california_ccn": len(q_ca), "qcor_california_ccn_cited_by_cdph_hospital": len(q_ca & set(ca_ccn)),
                            "qcor_california_ccn_cited_by_any_cdph_row": len(q_ca & {r["CCN"].strip() for r in ca})}

rnd = random.Random(20261205)


def tokens_overlap(a, b):
    A, B = set(norm(a)) - {"the", "of", "and", "inc", "llc"}, set(norm(b)) - {"the", "of", "and", "inc", "llc"}
    return round(len(A & B) / max(1, len(A | B)), 2)


pairs = {"cdph_to_hgi": [], "cdph_to_qcor": []}
for k in rnd.sample(sorted(m_hgi), 20):
    c, h = ca_ccn[k][0], hgi_by[k]
    pairs["cdph_to_hgi"].append({"ccn": k, "cdph": {"name": c["FACNAME"], "address": c["ADDRESS"], "city": c["CITY"], "type": c["FAC_TYPE_CODE"]},
                                 "cms": {"name": h["Facility Name"], "address": h["Address"], "city": h["City/Town"], "type": h["Hospital Type"]},
                                 "name_token_jaccard": tokens_overlap(c["FACNAME"], h["Facility Name"])})
for k in rnd.sample(sorted(m_q), 20):
    c, q = ca_ccn[k][0], q_info[k]
    pairs["cdph_to_qcor"].append({"ccn": k, "cdph": {"name": c["FACNAME"], "address": c["ADDRESS"], "city": c["CITY"], "type": c["FAC_TYPE_CODE"]},
                                  "qcor": {"name": q["name"], "address": q["address"], "city": q["city"], "subtype": q["subtype"]},
                                  "name_token_jaccard": tokens_overlap(c["FACNAME"], q["name"])})

# 5. Terms and access
out["terms"] = {
    "usa_gov": check("usa_gov_copyright.html", "https://www.usa.gov/government-copyright",
                     ["Government work is something created by a U.S. government officer or employee as part of their official duties.",
                      "The U.S. government work designation does not apply to works of state and local governments."]),
    "qcor_home": check("qcor_home.html", "https://qcor.cms.gov/main.jsp",
                       ["Statement of Deficiency Text reports are now available for certain provider types."]),
    "chhs_terms_status_from_this_egress": s.status("https://data.chhs.ca.gov/pages/terms"),
}
json.dump({"seed": 20261205, **pairs}, open(os.path.join(HERE, "hosp_handcheck_pairs.json"), "w"), indent=1, ensure_ascii=False)
s.write(__file__, out)
