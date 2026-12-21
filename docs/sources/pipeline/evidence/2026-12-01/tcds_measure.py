#!/usr/bin/env python3
"""Round 37 (2026-12-01): aircraft, engine and propeller type certificates.

1. Probes the FAA sources (DRS API, faa.gov TCDS page, the releasable aircraft registry with ACFTREF) for reachability.
2. Reads the EASA TCDS list (every page) and counts certificates by product type and by imported (IM) or EASA-issued.
3. Downloads the TCDS PDF of every imported (IM) aeroplane and rotorcraft certificate, extracts its text with the
   poppler `pdftotext` tool, and counts the foreign type certificates it cites (FAA, TCCA and others).
4. Reads the Transport Canada (TCCA) Standard 421.40 table of type designators, which gives the TCCA TCDS number of
   each aircraft type, and resolves the TCCA TCDS numbers that EASA TCDS cite against it.
Writes tcds_measure.json. Stdlib plus the pdftotext binary; downloaded PDFs stay in SCOUT_CACHE (or a temp dir).
"""
import collections, html, json, os, random, re, subprocess, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as s
from termslib import check

out = {"run_date": "2026-12-01"}
EASA = "https://www.easa.europa.eu"

# 1. FAA reachability (no bypass is attempted: a 403 is recorded as it is).
faa = {
    "registry_releasable_aircraft_zip": "https://registry.faa.gov/database/ReleasableAircraft.zip",
    "faa_gov_tcds_page": "https://www.faa.gov/aircraft/air_cert/design_approvals/tcds",
    "drs_api_root": "https://drs.faa.gov/api/drs",
    "drs_api_data_pull_tcds": "https://drs.faa.gov/api/drs/data-pull/TCDS",
    "drs_web_app_shell": "https://drs.faa.gov/browse/TCDS/doctypeDetails",
}
out["faa_probes"] = {k: {"url": u, "http_status": s.status(u)} for k, u in faa.items()}
# The DRS web app is a script shell; its API-key module asks for an email, organisation and justification, and an
# FAA approver approves the key (strings read from the app's published JavaScript bundle).
bundle = s.get("tcds_drs_chunk_apikey.js", "https://drs.faa.gov/chunk-UYYWBZ3H.js").decode("utf-8", "replace")
appr = s.get("tcds_drs_chunk_approval.js", "https://drs.faa.gov/chunk-F34WLPAL.js").decode("utf-8", "replace")
out["faa_drs_api_key_flow"] = {k: (k in bundle or k in appr) for k in (
    "Request / Renew API Key", "Justification for API Key Request", "Approve Revoked DRS API Key Renewal Request", "A verification email has been sent")}

# 2. The EASA TCDS list.
rows, page, last = [], 0, 0
while page <= last:
    t = s.get(f"tcds_easa_list_p{page}.html", f"{EASA}/en/document-library/type-certificates?page={page}").decode("utf-8", "replace")
    if page == 0:
        last = max(int(x) for x in re.findall(r'href="\?page=(\d+)" title="Go to last page"', t))
    body = t[t.find("<tbody>"):t.find("</tbody>")]
    for r in re.findall(r"<tr>(.*?)</tr>", body, flags=re.S):
        m = re.search(r'type-certificates/([a-z0-9-]+)/[^"]+" hreflang="en">([^<]+)</a>', r)
        if not m:
            continue
        title = html.unescape(m.group(2)).strip()
        code, _, product = title.partition(" — ")
        issue = re.search(r'field-ira-number">\s*([^<]*?)\s*</td>', r)
        pdf = re.search(r'href="(/en/downloads/\d+/en)"[^>]*type="application/pdf; length=(\d+)"', r)
        noise = re.search(r'tcdsn-date">([^<]+)<', r)
        rows.append({"code": code.strip(), "product": product.strip(), "category": m.group(1), "issue": issue.group(1) if issue else "",
                     "pdf": pdf.group(1) if pdf else None, "pdf_bytes": int(pdf.group(2)) if pdf else 0, "noise_date": noise.group(1) if noise else None})
    page += 1
codes = collections.Counter(r["code"] for r in rows)
im = [r for r in rows if ".IM." in r["code"]]
out["easa_list"] = {"pages": last + 1, "rows": len(rows), "distinct_codes": len(codes), "duplicated_codes": [c for c, n in codes.items() if n > 1][:10],
    "by_category": dict(collections.Counter(r["category"] for r in rows).most_common()),
    "imported_im_certificates": len(im), "easa_issued_certificates": len(rows) - len(im),
    "with_tcds_pdf": sum(1 for r in rows if r["pdf"]), "tcds_pdf_bytes_total": sum(r["pdf_bytes"] for r in rows),
    "with_noise_tcds_date": sum(1 for r in rows if r["noise_date"]),
    "newest_noise_tcds_date": max(("-".join(reversed(r["noise_date"].split("/"))) for r in rows if r["noise_date"] and r["noise_date"].count("/") == 2), default=None),
    "code_well_formed": sum(1 for r in rows if re.match(r"^EASA\.(IM\.)?[A-Z]{1,2}\.\d+$", r["code"]))}

# 3. Imported aeroplane and rotorcraft TCDS: text and foreign certificates cited.
target = [r for r in im if r["category"].startswith(("aircraft-", "rotorcraft-")) and r["pdf"]]
tmp = s.CACHE or tempfile.mkdtemp()
FAA_TC = re.compile(r"FAA\s+(?:Type\s+Certificate(?:\s+Data\s+Sheet)?|TCDS|TC)\s*(?:No\.?|Number|#)?\s*:?\s*([A-Z0-9]{2,8}[A-Z]{1,3}\b|[A-Z]\d{1,3}[A-Z]{1,3}\b)")
TCCA_TC = re.compile(r"(?:TCCA|Transport\s+Canada)[^\n]{0,60}?\b((?:A|H)-\d{1,3}[A-Z]?)\b")
chars, read, failed = 0, 0, []
faa_cites, tcca_cites = {}, {}
for r in target:
    name = "tcds_easa_pdf_" + r["pdf"].split("/")[3] + ".pdf"
    body, err = s.try_get(name, EASA + r["pdf"], timeout=180)
    if err:
        failed.append([r["code"], err])
        continue
    path = os.path.join(tmp, name)
    if not os.path.exists(path):
        open(path, "wb").write(body)
    try:
        text = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, timeout=120).stdout.decode("utf-8", "replace")
    except Exception as e:
        failed.append([r["code"], type(e).__name__])
        continue
    read += 1
    chars += len(text)
    r["faa"] = sorted({m.group(1) for m in FAA_TC.finditer(text)} - {"DATA", "SHEET", "TCDS"})
    r["tcca"] = sorted({m.group(1) for m in TCCA_TC.finditer(text)})
    if r["faa"]:
        faa_cites[r["code"]] = r["faa"]
    if r["tcca"]:
        tcca_cites[r["code"]] = r["tcca"]
out["easa_im_aircraft_rotorcraft_tcds"] = {"certificates": len(target), "pdfs_read": read, "failed": failed, "text_characters": chars,
    "citing_an_faa_type_certificate": len(faa_cites), "citing_a_tcca_type_certificate": len(tcca_cites),
    "faa_numbers_cited_distinct": len({x for v in faa_cites.values() for x in v}), "faa_examples": dict(list(faa_cites.items())[:10]),
    "citing_neither": sum(1 for r in target if "faa" in r and not r["faa"] and not r["tcca"])}

# 4. TCCA Standard 421.40 table: one row per type designator with its TCCA TCDS number.
tc = s.get("tcds_tcca_std_42140.html", "https://tc.canada.ca/en/aviation/licensing-pilots-personnel/flight-crew-licences-permits-ratings/aircraft-type-designation/standard-42140-aircraft-type-designators-individual-type-ratings-transport-canada-tcca").decode("utf-8", "replace")
cell = lambda c: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip()
trows = []
for tr in re.findall(r"<tr.*?</tr>", tc, flags=re.S):
    cells = [cell(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, flags=re.S)]
    if len(cells) == 9:
        trows.append(dict(zip(["manufacturer", "category", "designator", "models", "military", "engine", "engines", "crew", "tcds"], cells)))
tcds_re = re.compile(r"\b(?:A|H)-\d{1,3}[A-Z]?\b")
by_tcds = collections.defaultdict(list)
for t in trows:
    for n in tcds_re.findall(t["tcds"]):
        by_tcds[n].append(t)
upd = re.search(r'dateModified[^0-9]*(\d{4}-\d{2}-\d{2})', tc) or re.search(r"Date modified:\s*</?[^>]*>?\s*(\d{4}-\d{2}-\d{2})", tc)
out["tcca_std_42140"] = {"rows": len(trows), "with_a_tcca_tcds_number": sum(1 for t in trows if tcds_re.search(t["tcds"])),
    "tcds_column_na": sum(1 for t in trows if t["tcds"].lower() in ("n/a", "")), "distinct_tcds_numbers": len(by_tcds),
    "by_category": dict(collections.Counter(t["category"] for t in trows).most_common()), "date_modified": upd.group(1) if upd else None}

# Join: a TCCA TCDS number cited in an EASA IM TCDS -> TCCA Standard 421.40 rows with that number.
pairs = [(code, n) for code, ns in tcca_cites.items() for n in ns]
hit = [(c, n) for c, n in pairs if n in by_tcds]
out["join_easa_cited_tcca_tcds_to_tcca_table"] = {"easa_certificates_citing": len(tcca_cites), "citations": len(pairs),
    "citations_resolving": len(hit), "certificates_with_a_resolving_citation": len({c for c, _ in hit}),
    "not_found": [[c, n] for c, n in pairs if n not in by_tcds]}
byc = {r["code"]: r for r in rows}
random.seed(20261201)
out["tcca_table_citation_check"] = [{"easa_code": c, "easa_product": byc[c]["product"], "tcca_tcds_cited": n,
    "tcca_rows": [{k: t[k] for k in ("manufacturer", "designator", "models", "tcds")} for t in by_tcds[n]][:4]} for c, n in random.sample(hit, min(20, len(hit)))]

# 5. Canadian Civil Aircraft Register (Transport Canada open data): each aircraft names its type certificate number
# (TCCA numbers such as A142 and FAA numbers such as 3A12 share the column, without the hyphen and without the authority).
import csv, io, zipfile
z = zipfile.ZipFile(io.BytesIO(s.get("tcds_ccar_ccarcsdb.zip", "https://wwwapps.tc.gc.ca/Saf-Sec-Sur/2/CCARCS-RIACC/download/ccarcsdb.zip")))
crows = [r for r in csv.reader(io.TextIOWrapper(z.open("carscurr.txt"), encoding="latin1")) if len(r) >= 47]
norm = lambda x: re.sub(r"[^A-Z0-9]", "", x.upper())
by_tc = collections.defaultdict(list)
for r in crows:
    if r[37].strip():
        by_tc[norm(r[37])].append(r)
out["ccar"] = {"aircraft": len(crows), "with_type_certificate": sum(1 for r in crows if r[37].strip()), "distinct_type_certificates": len(by_tc),
    "newest_modified_date": max(r[41].strip() for r in crows)}
cites = [(r["code"], auth, n) for r in target for auth in ("faa", "tcca") for n in r.get(auth, [])]
chit = [(c, a, n) for c, a, n in cites if norm(n) in by_tc]
out["join_easa_cited_tc_number_to_ccar"] = {"citations": len(cites), "citations_resolving": len(chit),
    "faa_citations": sum(1 for x in cites if x[1] == "faa"), "faa_resolving": sum(1 for x in chit if x[1] == "faa"),
    "tcca_citations": sum(1 for x in cites if x[1] == "tcca"), "tcca_resolving": sum(1 for x in chit if x[1] == "tcca"),
    "easa_certificates_with_a_resolving_citation": len({c for c, _, _ in chit}),
    "ccar_aircraft_reached": len({r[0] for _, _, n in chit for r in by_tc[norm(n)]}),
    "number_shapes_shared_by_faa_and_tcca": "A plus digits occurs in both schemes (FAA A759 Aeronca 7AC, TCCA A142 DHC-8), so a bare number is a candidate, never declared"}
pick = random.sample(chit, min(20, len(chit)))
out["handcheck_sample"] = [{"easa_code": c, "easa_product": byc[c]["product"], "cited_authority": a, "cited_number": n,
    "ccar_aircraft_with_this_number": len(by_tc[norm(n)]),
    "ccar_make_model_top": [list(x) for x in collections.Counter((r[3].strip(), r[4].strip()) for r in by_tc[norm(n)]).most_common(4)]} for c, a, n in pick]
out["terms"] = {
    "easa": check("tcds_terms_easa.html", f"{EASA}/en/copyright-disclaimer", ["Reproduction is authorised, provided the source is acknowledged, save where otherwise stated."], ("reproduc", "copyright", "commercial", "source is acknowledged", "re-use")),
    "tcca": check("tcds_terms_tc_canada.html", "https://www.canada.ca/en/transparency/terms.html", ["To obtain permission to reproduce any content owned by the Government of Canada available on this site for commercial purposes, please contact the institution responsible for that content"], ("reproduc", "commercial", "non-commercial", "copyright", "Open Government")),
}
s.write(__file__, out)
