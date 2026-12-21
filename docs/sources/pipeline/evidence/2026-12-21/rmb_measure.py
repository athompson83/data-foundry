"""Round 45 (2026-12-21) scout: drug-reimbursement-listings (prefix rmb).

One listing of a medicine on a public reimbursement list or formulary. Measures, with live requests:
  - Ontario Drug Benefit Formulary/CDI XML data extract (DIN, prices, Limited Use criteria text)
  - Ontario monthly Summary of Changes PDF (free text)
  - Health Canada Drug Product Database API (DIN join target)
  - NHSBSA Drug Tariff Part VIIIA (England and Wales) CSV (dm+d VMP/VMPP codes, basic price)
  - France BDPM (CIS, CIS_CIP with CIP13, reimbursement rate and price; HAS SMR opinions as free text)
  - CMS Drug Products in the Medicaid Drug Rebate Program (NDC), joined to openFDA NDC directory
  - status checks for parked members (PBS API, pbs.gov.au, RAMQ)
Stdlib only; run with SCOUT_CACHE=<dir> to reuse bodies on a same-day re-run.
"""
import csv, io, json, random, re, subprocess, sys, tempfile, os, urllib.parse, urllib.error, collections
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib
from scoutlib import get, try_get, status, write
import termslib

SEED = 20261221
out = {"round": "2026-12-21", "dataset": "drug-reimbursement-listings", "seed": SEED}

# ---------------------------------------------------------------- Ontario XML
ODB_XML = "https://ontario.ca/files/2026-11/moh-ontario-drug-benefit-odb-formulary-edition-43-data-extract-en-2026-11-26.xml"
ODB_PAGE = "https://www.ontario.ca/document/ontario-drug-benefit-odb-formulary-comparative-drug-index-cdi-and-monthly-formulary-0"
page = get("odb_page.html", ODB_PAGE).decode("utf-8", "replace")
xml_links = sorted(set(re.findall(r'href="([^"]+data-extract[^"]+\.xml)"', page)))
root = ET.fromstring(get("odb_extract.xml", ODB_XML))
form = root.find("formulary")
drugs, groups = [], []
for gn in form.iter("genericName"):
    gname = gn.findtext("name") or ""
    for grp in gn.findall("pcgGroup"):
        notes = [(n.attrib, (n.text or "").strip()) for n in grp.findall("lccNote")]
        groups.append({"generic": gname, "lu": bool(grp.get("lccId")), "notes": notes})
        for p9 in grp.findall("pcg9"):
            for d in p9.findall("drug"):
                drugs.append({
                    "din": d.get("id"), "name": d.findtext("name"), "generic": gname,
                    "strength": p9.findtext("strength"), "form": p9.findtext("dosageForm"),
                    "price": d.findtext("individualPrice"), "pays": d.findtext("amountMOHLTCPays"),
                    "listed": d.findtext("listingDate"), "benefit": d.get("notABenefit") != "Y",
                    "lu": bool(grp.get("lccId")), "lu_codes": [a.get("reasonForUseId") for a, _ in notes if a.get("reasonForUseId")],
                    "attrs": dict(d.attrib)})
dins = [d["din"] for d in drugs]
lu_notes = [t for g in groups for a, t in g["notes"] if a.get("reasonForUseId")]
out["ontario_xml"] = {
    "url": ODB_XML, "extract_links_on_page": xml_links, "formulary_attrs": form.attrib,
    "manufacturers": len(root.find("manufacturerList")), "drug_rows": len(drugs), "distinct_dins": len(set(dins)),
    "din_8_digits": sum(1 for x in dins if re.fullmatch(r"\d{8}", x or "")),
    "generic_names": len({d["generic"] for d in drugs}),
    "benefit_rows": sum(d["benefit"] for d in drugs), "not_a_benefit_rows": sum(not d["benefit"] for d in drugs),
    "rows_with_individual_price": sum(1 for d in drugs if d["price"]), "rows_with_amount_ministry_pays": sum(1 for d in drugs if d["pays"]),
    "limited_use_groups": sum(g["lu"] for g in groups), "limited_use_drug_rows": sum(d["lu"] for d in drugs),
    "lu_criteria_notes_with_reason_code": len(lu_notes), "distinct_lu_codes": len({c for d in drugs for c in d["lu_codes"]}),
    "lu_note_chars_median": sorted(map(len, lu_notes))[len(lu_notes) // 2] if lu_notes else 0,
    "lu_note_chars_max": max(map(len, lu_notes)) if lu_notes else 0,
    "lu_notes_with_numbered_criteria": sum(1 for t in lu_notes if re.search(r"\n\s*1[.)]", t)),
    "listing_date_min": min(d["listed"] for d in drugs if d["listed"]), "listing_date_max": max(d["listed"] for d in drugs if d["listed"]),
    "drug_attribute_counts": dict(collections.Counter(k for d in drugs for k in d["attrs"] if k != "id")),
}
odb_by_din = {}
for d in drugs:
    odb_by_din.setdefault(d["din"], d)

# ---------------------------------------------------------------- Ontario Summary of Changes PDF (free text)
SOC = "https://www.ontario.ca/files/2026-11/moh-ontario-drug-benefit-odb-formulary-edition-43-summary-en-2026-11-24.pdf"
pdf = get("odb_soc_2026-11.pdf", SOC)
with tempfile.TemporaryDirectory() as tmp:
    p = os.path.join(tmp, "a.pdf"); open(p, "wb").write(pdf)
    text = subprocess.run(["pdftotext", "-layout", p, "-"], capture_output=True).stdout.decode("utf-8", "replace")
    pages = subprocess.run(["pdfinfo", p], capture_output=True).stdout.decode()
soc_dins = sorted(set(re.findall(r"\b(0\d{7})\b", text)))
out["ontario_summary_of_changes"] = {
    "url": SOC, "pages": int(re.search(r"Pages:\s+(\d+)", pages).group(1)), "chars": len(text),
    "dins_cited": len(soc_dins), "dins_cited_in_xml_extract": sum(1 for x in soc_dins if x in odb_by_din),
    "mentions_limited_use": len(re.findall(r"Limited Use|LU Code|Reason for Use", text, flags=re.I)),
    "mentions_new_single_source": len(re.findall(r"New Single Source", text, flags=re.I)),
    "mentions_delist": len(re.findall(r"delist|discontinu", text, flags=re.I)),
    "headings": sorted(set(h.strip() for h in re.findall(r"^\s*([A-Z][A-Za-z ,/&-]{8,60}(?:Products?|Changes|Listings?|Benefits?|Criteria))\s*$", text, flags=re.M)))[:25],
}

# ---------------------------------------------------------------- Health Canada DPD (DIN join)
rng = random.Random(SEED)
benefit_dins = sorted({d["din"] for d in drugs if d["benefit"] and re.fullmatch(r"\d{8}", d["din"])})
din_sample = sorted(rng.sample(benefit_dins, 40))
din_rows = []
for din in din_sample:
    body, err = try_get(f"dpd_{din}.json", f"https://health-products.canada.ca/api/drug/drugproduct/?din={din}&lang=en&type=json")
    recs = json.loads(body) if body else []
    o = odb_by_din[din]
    row = {"din": din, "odb_name": o["name"], "odb_generic": o["generic"], "odb_strength": o["strength"], "odb_form": o["form"],
           "odb_price": o["price"], "odb_lu": o["lu"], "error": err, "dpd_hits": len(recs)}
    if recs:
        r0 = recs[0]
        row.update({"dpd_brand": r0.get("brand_name"), "dpd_company": r0.get("company_name"), "dpd_drug_code": r0.get("drug_code"),
                    "dpd_class": r0.get("class_name"), "dpd_last_update": r0.get("last_update_date")})
        a = re.sub(r"[^A-Z0-9]", "", (o["name"] or "").upper()); b = re.sub(r"[^A-Z0-9]", "", (r0.get("brand_name") or "").upper())
        row["brand_equal_normalised"] = a == b
        row["brand_prefix_equal"] = bool(a and b) and (a.startswith(b[:6]) or b.startswith(a[:6]))
    din_rows.append(row)
out["din_join"] = {
    "population": f"{len(benefit_dins)} 8-digit DINs listed as benefits in the Ontario extract",
    "sample": f"40 DINs, random.Random({SEED}).sample, sorted", "matched": sum(1 for r in din_rows if r["dpd_hits"]),
    "total": len(din_rows), "brand_equal_normalised": sum(1 for r in din_rows if r.get("brand_equal_normalised")),
    "brand_prefix_equal": sum(1 for r in din_rows if r.get("brand_prefix_equal")), "rows": din_rows}

# ---------------------------------------------------------------- NHSBSA Drug Tariff Part VIIIA
DT_PAGE = "https://www.nhsbsa.nhs.uk/pharmacies-gp-practices-and-appliance-contractors/drug-tariff/drug-tariff-part-viii"
DT_CSV = "https://www.nhsbsa.nhs.uk/sites/default/files/2026-11/Part%20VIIIA%20Dec%202026.csv"
dtpage = get("dt_part_viii.html", DT_PAGE).decode("utf-8", "replace")
dt_files = sorted(set(re.findall(r'href="([^"]*Part%20VIIIA[^"]*\.csv)"', dtpage)))
raw = get("dt_viiia_dec2026.csv", DT_CSV).decode("utf-8-sig", "replace")
lines = list(csv.reader(io.StringIO(raw)))
hdr_i = next(i for i, r in enumerate(lines) if r and r[0] == "Medicine")
dt = [dict(zip(["medicine", "pack", "unit", "vmp", "vmpp", "category", "price"], r[:7])) for r in lines[hdr_i + 1:] if r and r[0].strip()]
out["drug_tariff_viiia"] = {
    "url": DT_CSV, "title_line": lines[0][0], "header": lines[hdr_i], "rows": len(dt), "viiia_csv_links_on_page": len(dt_files),
    "oldest_viiia_csv_link": dt_files[0] if dt_files else None,
    "categories": dict(collections.Counter(r["category"] for r in dt)),
    "rows_with_vmpp_snomed": sum(1 for r in dt if re.fullmatch(r"\d{6,18}", r["vmpp"])),
    "distinct_vmpp": len({r["vmpp"] for r in dt}), "distinct_vmp": len({r["vmp"] for r in dt}),
    "rows_with_integer_price_pence": sum(1 for r in dt if re.fullmatch(r"\d+", r["price"])),
}

# ---------------------------------------------------------------- France BDPM
B = "https://base-donnees-publique.medicaments.gouv.fr"
tel = get("bdpm_telechargement.html", B + "/telechargement").decode("utf-8", "replace")
upd = re.search(r"Derni[eè]re mise [àa] jour le\s*([0-9/]+)", re.sub(r"<[^>]+>", " ", tel))
def bdpm(name):
    body = get(f"bdpm_{name}", f"{B}/download/file/{name}")
    try:
        return body.decode("utf-8")
    except UnicodeDecodeError:
        return body.decode("cp1252", "replace")
cis = {r[0]: r for r in (l.split("\t") for l in bdpm("CIS_bdpm.txt").splitlines()) if r and r[0]}
cip = [l.split("\t") for l in bdpm("CIS_CIP_bdpm.txt").splitlines() if l.strip()]
smr = [l.split("\t") for l in bdpm("CIS_HAS_SMR_bdpm.txt").splitlines() if l.strip()]
rate = collections.Counter((r[8].strip() if len(r) > 8 else "") for r in cip)
out["bdpm"] = {
    "page_last_update": upd.group(1) if upd else None, "cis_rows": len(cis), "cis_cip_rows": len(cip),
    "cip13_valid": sum(1 for r in cip if len(r) > 6 and re.fullmatch(r"34009\d{8}", r[6])),
    "cip_columns": max(map(len, cip)),
    "rows_with_reimbursement_rate": sum(1 for r in cip if len(r) > 8 and r[8].strip()),
    "reimbursement_rates": dict(rate.most_common(8)),
    "rows_with_price": sum(1 for r in cip if len(r) > 9 and r[9].strip()),
    "rows_with_reimbursement_indications_text": sum(1 for r in cip if len(r) > 12 and r[12].strip()),
    "agrement_collectivites": dict(collections.Counter(r[7] for r in cip if len(r) > 7)),
    "cis_in_cis_file": sum(1 for r in cip if r[0] in cis),
}
smr_text = [r[5] for r in smr if len(r) > 5 and r[5].strip()]
out["has_smr"] = {
    "rows": len(smr), "distinct_cis": len({r[0] for r in smr}), "cis_in_cis_file": sum(1 for r in smr if r[0] in cis),
    "levels": dict(collections.Counter(r[4] for r in smr if len(r) > 4).most_common(8)),
    "text_rows": len(smr_text), "text_chars_median": sorted(map(len, smr_text))[len(smr_text) // 2] if smr_text else 0,
    "text_chars_max": max(map(len, smr_text)) if smr_text else 0,
    "date_max": max((r[3] for r in smr if len(r) > 3 and re.fullmatch(r"\d{8}", r[3])), default=None),
    "example": smr_text[0][:300] if smr_text else None,
}

# ---------------------------------------------------------------- CMS Medicaid Drug Rebate Program products + openFDA NDC
MDRP = "0ad65fe5-3ad3-5d79-a3f9-7893ded7963a"
meta = json.loads(get("mdrp_meta.json", f"https://data.medicaid.gov/api/1/metastore/schemas/dataset/items/{MDRP}"))
def mq(name, offset, limit):
    q = {"limit": limit, "offset": offset, "count": "true", "conditions[0][property]": "year", "conditions[0][value]": "2026",
         "conditions[1][property]": "quarter", "conditions[1][value]": "3"}
    return json.loads(get(name, f"https://data.medicaid.gov/api/1/datastore/query/{MDRP}/0?" + urllib.parse.urlencode(q)))
first = mq("mdrp_q3_2026_first.json", 0, 1)
total = first["count"]
offsets = sorted(rng.sample(range(total - 5), 8))
mrows = []
for o in offsets:
    mrows += mq(f"mdrp_q3_2026_{o}.json", o, 5)["results"]
def variants(n11):
    lab, prod, pkg = n11[:5], n11[5:9], n11[9:]
    v = {f"{lab}-{prod}-{pkg}"}
    if lab[0] == "0": v.add(f"{lab[1:]}-{prod}-{pkg}")
    if prod[0] == "0": v.add(f"{lab}-{prod[1:]}-{pkg}")
    if pkg[0] == "0": v.add(f"{lab}-{prod}-{pkg[1:]}")
    return v
def to11(ndc):
    a, b, c = ndc.split("-")
    return a.zfill(5) + b.zfill(4) + c.zfill(2)
found = {}
ndcs = [r["ndc"] for r in mrows]
for i in range(0, len(ndcs), 10):
    chunk = ndcs[i:i + 10]
    terms = "+".join(f'"{v}"' for n in chunk for v in sorted(variants(n)))
    body, err = try_get(f"openfda_ndc_{i}.json", "https://api.fda.gov/drug/ndc.json?search=" + urllib.parse.quote(f"packaging.package_ndc:({terms})", safe='+:()"') + "&limit=100")
    for res in (json.loads(body)["results"] if body else []):
        for pk in res.get("packaging", []):
            n11 = to11(pk["package_ndc"])
            if n11 in chunk:
                found[n11] = {"brand": res.get("brand_name"), "generic": res.get("generic_name"), "package_ndc": pk["package_ndc"], "marketing_end": pk.get("marketing_end_date")}
mrow_out = [{"ndc": r["ndc"], "fda_product_name": r["fda_product_name"], "labeler": r["labeler_name"], "drug_category": r["drug_category"],
             "cod_status": r["cod_status"], "termination_date": r["termination_date"], "openfda": found.get(r["ndc"])} for r in mrows]
out["medicaid_mdrp"] = {
    "title": meta.get("title"), "modified": meta.get("modified"), "license": meta.get("license"),
    "download": [d["data"]["downloadURL"] if isinstance(d.get("data"), dict) else d.get("downloadURL") for d in meta.get("distribution", [])],
    "q3_2026_rows": total, "sample": f"8 offsets x 5 rows, random.Random({SEED}) after the DIN sample", "offsets": offsets,
    "drug_category": dict(collections.Counter(r["drug_category"] for r in mrows)),
    "rows_with_termination_date": sum(1 for r in mrows if r["termination_date"]),
}
out["ndc_join"] = {"matched": len([r for r in mrow_out if r["openfda"]]), "total": len(mrow_out),
                   "name_agrees": sum(1 for r in mrow_out if r["openfda"] and (r["openfda"]["brand"] or "").upper()[:5] == (r["fda_product_name"] or "").upper()[:5]),
                   "rows": mrow_out}

# ---------------------------------------------------------------- cross-jurisdiction candidate join (ingredient + strength + form)
# Fixed list of 20 target molecules and strengths (English INN for Ontario and England, French INN for BDPM). Ontario:
# single-ingredient generic name + strength, oral tablet/capsule, listed as a benefit. England: Part VIIIA medicine name
# starting with the INN + strength + tablets/capsules. France: CIS whose every CIS_COMPO substance row contains the French
# INN as a whole word (so ESOMEPRAZOLE is not OMEPRAZOLE), with that dosage, in a comprimé/gélule form, and a CIP13 presentation with a reimbursement rate. A string test on
# published names: every hit is a review candidate, never a merge.
TARGETS = [("ATORVASTATIN", "atorvastatine", "20mg"), ("METFORMIN", "metformine", "500mg"), ("RAMIPRIL", "ramipril", "5mg"),
           ("AMLODIPINE", "amlodipine", "5mg"), ("APIXABAN", "apixaban", "5mg"), ("SITAGLIPTIN", "sitagliptine", "100mg"),
           ("ROSUVASTATIN", "rosuvastatine", "10mg"), ("LEVOTHYROXINE", "levothyroxine", "100microgram"), ("OMEPRAZOLE", "omeprazole", "20mg"),
           ("SERTRALINE", "sertraline", "50mg"), ("EMPAGLIFLOZIN", "empagliflozine", "10mg"), ("RIVAROXABAN", "rivaroxaban", "20mg"),
           ("BISOPROLOL", "bisoprolol", "5mg"), ("LOSARTAN", "losartan", "50mg"), ("CLOPIDOGREL", "clopidogrel", "75mg"),
           ("ESCITALOPRAM", "escitalopram", "10mg"), ("SIMVASTATIN", "simvastatine", "40mg"), ("PREGABALIN", "pregabaline", "75mg"),
           ("DAPAGLIFLOZIN", "dapagliflozine", "10mg"), ("TICAGRELOR", "ticagrelor", "90mg")]
import unicodedata
def fold(t):
    return "".join(c for c in unicodedata.normalize("NFD", t or "") if unicodedata.category(c) != "Mn").upper()
def mcg(t):
    """Strength in micrograms from the start of a string ('20mg', '0.1mg', '100mcg', '20,00 mg', '100 microgrammes')."""
    m = re.match(r"\s*([\d]+(?:[.,]\d+)?)\s*(mg|microgram|mcg|µg)", (t or "").lower())
    return round(float(m.group(1).replace(",", ".")) * (1 if m.group(2) != "mg" else 1000), 3) if m else None
compo = collections.defaultdict(list)
for r in (l.split("\t") for l in bdpm("CIS_COMPO_bdpm.txt").splitlines() if l.strip()):
    if len(r) > 6:
        compo[r[0]].append((fold(r[3]), r[4], r[6]))
cip_by_cis = collections.defaultdict(list)
for r in cip:
    cip_by_cis[r[0]].append(r)
SOLID = re.compile(r"TAB|CAP", re.I)
cmp = []
for en, fr, strength in TARGETS:
    s = mcg(strength)
    on = [d for d in drugs if d["generic"].upper().startswith(en) and "&" not in d["generic"] and mcg(d["strength"]) == s
          and d["benefit"] and (d["form"] is None or SOLID.search(d["form"]))]
    on_rows = sorted({(d["generic"], d["strength"], d["form"] or "", d["lu"]) for d in on})
    on_prices = sorted({float(d["price"]) for d in on if d["price"]})
    en_rows = [r for r in dt if fold(r["medicine"]).startswith(en) and "/" not in r["medicine"] and " and " not in r["medicine"]
               and re.search(rf"\s{re.escape(strength)}\s", r["medicine"]) and re.search(r"tablets|capsules", r["medicine"])]
    fr_cis = sorted(c for c, comps in compo.items() if c in cis and comps and all(re.search(rf"(^|[ '’]){fold(fr)}\b", n) for n, _, _ in comps)
                    and any(mcg(dose) == s for _, dose, _ in comps) and re.search(r"comprim|g.lule", cis[c][2]))
    fr_cip = [r for c in fr_cis for r in cip_by_cis[c] if len(r) > 8 and r[8].strip()]
    cmp.append({"molecule": en, "strength": strength,
                "ontario": {"groups": [list(x) for x in on_rows][:4], "dins": len({d["din"] for d in on}), "lu": any(d["lu"] for d in on),
                            "unit_prices_cad": on_prices[:2] + ([on_prices[-1]] if len(on_prices) > 2 else [])},
                "england": [{"medicine": r["medicine"], "pack": r["pack"], "vmpp": r["vmpp"], "category": r["category"], "price_pence": r["price"]} for r in en_rows][:3],
                "france": {"cis": len(fr_cis), "reimbursed_presentations": len(fr_cip), "rates": dict(collections.Counter(r[8].replace(" ", "") for r in fr_cip)),
                           "example": ([cis[fr_cip[0][0]][1], fr_cip[0][2], fr_cip[0][6], fr_cip[0][8], fr_cip[0][9]] if fr_cip else None)}})
out["cross_jurisdiction"] = {
    "targets": len(TARGETS),
    "ontario_benefit_found": sum(1 for c in cmp if c["ontario"]["dins"]),
    "england_found": sum(1 for c in cmp if c["england"]),
    "france_reimbursed_found": sum(1 for c in cmp if c["france"]["reimbursed_presentations"]),
    "ontario_and_england": sum(1 for c in cmp if c["ontario"]["dins"] and c["england"]),
    "england_and_france": sum(1 for c in cmp if c["england"] and c["france"]["reimbursed_presentations"]),
    "all_three": sum(1 for c in cmp if c["ontario"]["dins"] and c["england"] and c["france"]["reimbursed_presentations"]),
    "ontario_limited_use_among_found": sum(1 for c in cmp if c["ontario"]["lu"]),
    "rows": cmp}

# ---------------------------------------------------------------- parked members: status only
out["parked_status"] = {
    "pbs_api_v3": status("https://data-api.health.gov.au/pbs/api/v3/"),
    "pbs_download_page": None, "ramq_liste_medicaments_2026-12-17": status("https://www.ramq.gouv.qc.ca/fr/media/35366"),
}
try:
    out["parked_status"]["pbs_download_page"] = status("https://www.pbs.gov.au/info/browse/download")
except Exception as e:
    out["parked_status"]["pbs_download_page"] = type(e).__name__

# ---------------------------------------------------------------- terms
out["terms"] = {
    "ontario": termslib.check("t_ontario_copyright.html", "https://www.ontario.ca/page/copyright-information", [], ("licence", "reproduce", "Open Government", "commercial")),
    "ontario_ogl": termslib.check("t_ontario_ogl.html", "https://www.ontario.ca/page/open-government-licence-ontario", [], ("commercial", "copy, modify", "attribution")),
    "nhsbsa": termslib.check("t_nhsbsa_terms.html", "https://www.nhsbsa.nhs.uk/our-policies/terms-and-conditions",
                             ["Visitors can download material in accordance with the Open Government Licence ."], ("Open Government", "re-use")),
    "ogl_uk": termslib.check("t_ogl3.html", "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/", [], ("commercially",)),
    "bdpm": termslib.check("t_bdpm_mentions.html", B + "/mentions-legales", ["Sauf mention contraire, tous les contenus de ce site sont sous licence etalab-2.0"], ()),
    "hc_ogl": termslib.check("t_ogl_canada.html", "https://open.canada.ca/en/open-government-licence-canada", [], ("commercial purposes",)),
}
# Ontario's catalogue entry for the extract carries the licence; the ontario.ca file page itself is not labelled.
ckan = json.loads(get("ontario_ckan.json", "https://data.ontario.ca/api/3/action/package_show?id=ontario-drug-benefit-formulary-comparative-drug-index-formularycdi"))["result"]
out["terms"]["ontario_catalogue"] = {"license_id": ckan.get("license_id"), "license_title": ckan.get("license_title"),
                                     "metadata_modified": ckan.get("metadata_modified"), "resources": [[r.get("format"), r.get("url")] for r in ckan["resources"]]}
# The BDPM download page links its licence PDF (Licence Ouverte / Etalab).
lic = get("bdpm_licence.pdf", B + "/docs/telechargement/licence_bdpm.pdf")
with tempfile.TemporaryDirectory() as tmp:
    p = os.path.join(tmp, "l.pdf"); open(p, "wb").write(lic)
    lt = re.sub(r"\s+", " ", subprocess.run(["pdftotext", p, "-"], capture_output=True).stdout.decode("utf-8", "replace"))
out["terms"]["bdpm_licence_pdf"] = {q: q in lt for q in [
    "Exploiter « l’Information » à titre commercial, par exemple en la combinant avec d’autres « Informations », ou en l’incluant dans votre propre produit ou application.",
    "Mentionner la paternité de « l’Information » : sa source (a minima le nom du « Producteur ») et la date de sa dernière mise à jour."]}
write(__file__, out)
