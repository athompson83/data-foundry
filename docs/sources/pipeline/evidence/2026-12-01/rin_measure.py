#!/usr/bin/env python3
"""Round 37 (2026-12-01): federal rulemaking agenda entries, keyed by Regulation Identifier Number (RIN).

Counts the latest Unified Agenda XML edition (OMB/OIRA, reginfo.gov) and the EO 12866 review records of the year to
date, then resolves the RINs that Federal Register API documents (Office of the Federal Register) cite in a recent
window to the agenda. Agency contact names, phones and emails in the agenda are counted only, never written.
Writes rin_measure.json. Stdlib only.
"""
import collections, html, json, os, random, re, sys, urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as s
from termslib import check

out = {"run_date": "2026-12-01"}
RIN = re.compile(r"^\d{4}-[A-Z]{2}\d{2}$")


def tag(block, name):
    m = re.search(rf"<{name}>(.*?)</{name}>", block, flags=re.S)
    return html.unescape(m.group(1)).strip() if m else ""


def visible(markup):
    markup = re.sub(r"<!\[CDATA\[|\]\]>", "", markup)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<!DOCTYPE[^>]*>", " ", markup)))).strip()


# 1. The edition list and the latest Unified Agenda edition.
listing = s.get("rin_eagenda_xml_report.html", "https://www.reginfo.gov/public/do/eAgendaXmlReport").decode("utf-8", "replace")
editions = sorted(set(re.findall(r"REGINFO_RIN_DATA_(\d{6})\.xml", listing)))
out["agenda_editions_listed"] = {"count": len(editions), "oldest": editions[0], "newest": editions[-1]}
latest = editions[-1]
ua = s.get(f"rin_ua_{latest}.xml", f"https://www.reginfo.gov/public/do/XMLViewFileAction?f=REGINFO_RIN_DATA_{latest}.xml", timeout=600).decode("utf-8")
run_date = re.search(r'RUN_DATE="([^"]+)"', ua).group(1)
entries = {}
stage, priority, agency, status = collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
n = collections.Counter()
abstract_chars, extra_text_chars = 0, 0
timetable_dates = []
for block in re.findall(r"<RIN_INFO>(.*?)</RIN_INFO>", ua, flags=re.S):
    rin = tag(block, "RIN")
    title = re.sub(r"\s+", " ", tag(block, "RULE_TITLE"))
    par = re.search(r"<PARENT_AGENCY>.*?<ACRONYM>(.*?)</ACRONYM>", block, flags=re.S)
    ag = re.search(r"<AGENCY>.*?<NAME>(.*?)</NAME>", block, flags=re.S)
    acr = par.group(1) if par else (re.search(r"<AGENCY>.*?<ACRONYM>(.*?)</ACRONYM>", block, flags=re.S) or [None, ""])[1]
    entries[rin] = {"title": title, "agency": html.unescape(ag.group(1)) if ag else "", "department": acr, "stage": tag(block, "RULE_STAGE"),
                    "cfr": re.findall(r"<CFR>(.*?)</CFR>", block)}
    stage[tag(block, "RULE_STAGE")] += 1
    priority[tag(block, "PRIORITY_CATEGORY")] += 1
    status[tag(block, "RIN_STATUS")] += 1
    agency[acr] += 1
    ab = visible(tag(block, "ABSTRACT"))
    if ab:
        n["with_abstract"] += 1
        abstract_chars += len(ab)
    for f in ("STMT_OF_NEED", "COSTS_AND_BENEFITS", "LEGAL_BASIS", "ALTERNATIVES", "RISKS", "ADDITIONAL_INFO", "DLINE_DESC"):
        for m in re.findall(rf"<{f}>(.*?)</{f}>", block, flags=re.S):
            extra_text_chars += len(visible(html.unescape(m)))
    if RIN.match(rin):
        n["rin_well_formed"] += 1
    if "<CFR>" in block:
        n["with_cfr_citation"] += 1
    if "<LEGAL_AUTHORITY>" in block:
        n["with_legal_authority"] += 1
    if "<TIMETABLE>" in block:
        n["with_timetable"] += 1
    if "<FR_CITATION>" in block and re.search(r"<FR_CITATION>\s*\d", block):
        n["with_fr_citation"] += 1
    if "<LEGAL_DLINE_INFO>" in block:
        n["with_legal_deadline"] += 1
    if "<RELATED_RIN>" in block:
        n["with_related_rin"] += 1
    if "<NAICS_CD>" in block:
        n["with_naics"] += 1
    n["contacts_counted_not_written"] += block.count("<CONTACT>")
    for d in re.findall(r"<TTBL_DATE>(\d\d)/(\d\d)/(\d{4})</TTBL_DATE>", block):
        timetable_dates.append(f"{d[2]}-{d[0]}")
out["unified_agenda"] = {"edition": latest, "file_run_date": run_date, "entries": len(entries), "distinct_rins": len(set(entries)),
    "rin_well_formed": n["rin_well_formed"], "by_stage": dict(stage.most_common()), "by_priority": dict(priority.most_common()),
    "by_rin_status": dict(status.most_common()), "departments_top": agency.most_common(12), "departments": len(agency),
    "with_abstract": n["with_abstract"], "abstract_characters": abstract_chars,
    "other_free_text_characters (need, costs and benefits, legal basis, alternatives, risks, additional info, deadline text)": extra_text_chars,
    "with_cfr_citation": n["with_cfr_citation"], "with_legal_authority": n["with_legal_authority"], "with_timetable": n["with_timetable"],
    "timetable_rows": len(timetable_dates), "latest_timetable_month": max(timetable_dates) if timetable_dates else None,
    "with_fr_citation_in_timetable": n["with_fr_citation"], "with_legal_deadline": n["with_legal_deadline"], "with_related_rin": n["with_related_rin"], "with_naics": n["with_naics"],
    "agency_contacts_counted_not_written": n["contacts_counted_not_written"]}

# 2. EO 12866 reviews completed in the year to date, and those under review now (same publisher: OIRA).
eo, eo_rins = {}, set()
for name, f in (("completed_ytd", "EO_RULE_COMPLETED_YTD.xml"), ("under_review", "EO_RULES_UNDER_REVIEW.xml")):
    x = s.get(f"rin_{f}", f"https://www.reginfo.gov/public/do/XMLViewFileAction?f={f}").decode("utf-8")
    acts = re.findall(r"<REGACT>(.*?)</REGACT>", x, flags=re.S)
    rins = [tag(a, "RIN") for a in acts]
    eo_rins |= set(rins)
    recv = sorted(tag(a, "DATE_RECEIVED") for a in acts if tag(a, "DATE_RECEIVED"))
    done = sorted(tag(a, "DATE_COMPLETED") for a in acts if tag(a, "DATE_COMPLETED"))
    eo[name] = {"file_run_date": (re.search(r'RUNDATE="([^"]+)"', x) or [None, None])[1], "reviews": len(acts), "distinct_rins": len(set(rins)),
        "rin_well_formed": sum(1 for r in rins if RIN.match(r)), "by_stage": dict(collections.Counter(tag(a, "STAGE") for a in acts).most_common()),
        "by_decision": dict(collections.Counter(tag(a, "DECISION") for a in acts).most_common()),
        "economically_significant": sum(1 for a in acts if tag(a, "ECONOMICALLY_SIGNIFICANT") == "Yes"),
        "newest_received": recv[-1] if recv else None, "newest_completed": done[-1] if done else None,
        "rins_in_latest_agenda": sum(1 for r in set(rins) if r in entries)}
out["eo12866_reviews"] = eo

# 3. Federal Register documents published 2026-09-01..2026-11-30 and the RINs they cite (Office of the Federal Register).
base = "https://www.federalregister.gov/api/v1/documents.json?" + urllib.parse.urlencode([
    ("per_page", "1000"), ("order", "oldest"), ("conditions[publication_date][gte]", "2026-09-01"), ("conditions[publication_date][lte]", "2026-11-30"),
    ("fields[]", "document_number"), ("fields[]", "regulation_id_numbers"), ("fields[]", "type"), ("fields[]", "title"),
    ("fields[]", "publication_date"), ("fields[]", "agencies")])
docs, url, page = [], base, 0
while url:
    page += 1
    j = json.loads(s.get(f"rin_fr_docs_2026-09_11_p{page}.json", url, timeout=180))
    if page == 1:
        reported = j["count"]
    docs += j.get("results", [])
    url = j.get("next_page_url")
citing = [d for d in docs if d.get("regulation_id_numbers")]
cites = [(d, r) for d in citing for r in d["regulation_id_numbers"]]
by_type = collections.Counter(d["type"] for d in docs)
by_type_citing = collections.Counter(d["type"] for d in citing)
distinct = sorted({r for _, r in cites})
hit = [x for x in cites if x[1] in entries]
out["federal_register"] = {"window": "2026-09-01..2026-11-30", "documents_reported": reported, "documents_read": len(docs), "pages": page,
    "by_type": dict(by_type.most_common()), "documents_citing_a_rin": len(citing), "citing_by_type": dict(by_type_citing.most_common()),
    "rin_citations": len(cites), "distinct_rins_cited": len(distinct), "rin_well_formed": sum(1 for r in distinct if RIN.match(r)),
    "newest_publication_date": max(d["publication_date"] for d in docs)}

# 4. A second edition, read only to explain RINs that miss the latest one.
prev = editions[-2]
pua = s.get(f"rin_ua_{prev}.xml", f"https://www.reginfo.gov/public/do/XMLViewFileAction?f=REGINFO_RIN_DATA_{prev}.xml", timeout=600).decode("utf-8")
prev_rins = set(re.findall(r"<RIN_INFO>\s*<RIN>(.*?)</RIN>", pua))
miss = sorted({r for _, r in cites if r not in entries})
out["join_fr_rin_to_latest_agenda"] = {
    "rin_citations": len(cites), "citations_resolving": len(hit),
    "distinct_rins_cited": len(distinct), "distinct_rins_resolving": sum(1 for r in distinct if r in entries),
    "documents_citing_a_rin": len(citing), "documents_with_every_rin_resolving": sum(1 for d in citing if all(r in entries for r in d["regulation_id_numbers"])),
    "resolving_by_document_type": dict(collections.Counter(d["type"] for d, r in hit).most_common()),
    "distinct_missing": len(miss), "missing_but_in_previous_edition_" + prev: sum(1 for r in miss if r in prev_rins),
    "missing_but_in_an_eo12866_review_file": sum(1 for r in miss if r in eo_rins),
    "missing_in_neither": sum(1 for r in miss if r not in prev_rins and r not in eo_rins), "missing_examples": miss[:15],
    "fr_agency_slug_vs_agenda_department_note": "not compared automatically; the hand check reads agency and title"}
norm = lambda x: re.sub(r"[^a-z0-9 ]", "", x.lower())
out["join_fr_rin_to_latest_agenda"]["fr_title_equals_agenda_title_after_normalising"] = sum(1 for d, r in hit if norm(d["title"]) == norm(entries[r]["title"]))
# Umbrella RINs (one RIN for a whole programme of routine actions, such as airworthiness directives or safety zones)
# link a document to the programme, not to one rulemaking.
per_rin = collections.Counter(r for _, r in hit)
out["join_fr_rin_to_latest_agenda"]["resolving_rins_cited_by_5_or_more_documents"] = sum(1 for c in per_rin.values() if c >= 5)
out["join_fr_rin_to_latest_agenda"]["citations_to_rins_cited_by_5_or_more_documents"] = sum(c for c in per_rin.values() if c >= 5)
out["join_fr_rin_to_latest_agenda"]["most_cited_resolving_rins"] = [[r, c, entries[r]["title"]] for r, c in per_rin.most_common(8)]
# Hand-check sample: 20 distinct resolving RINs (seeded), one citing document each, so umbrella RINs do not dominate.
random.seed(20261201)
first = {}
for d, r in hit:
    first.setdefault(r, d)
pick = random.sample(sorted(first), 20)
out["handcheck_sample"] = [{"fr_document_number": first[r]["document_number"], "fr_type": first[r]["type"], "fr_publication_date": first[r]["publication_date"],
    "fr_title": first[r]["title"], "fr_agencies": [a.get("name") or a.get("raw_name") for a in first[r].get("agencies", [])], "rin": r,
    "documents_in_window_citing_this_rin": per_rin[r], "agenda_title": entries[r]["title"], "agenda_agency": entries[r]["agency"],
    "agenda_department": entries[r]["department"], "agenda_stage": entries[r]["stage"], "agenda_cfr": entries[r]["cfr"][:4]} for r in pick]
out["terms"] = {
    "reginfo_disclaimer": check("rin_terms_reginfo_disclaimer.html", "https://www.reginfo.gov/public/jsp/Utilities/disclaimer.myjsp", [],
                                ("copyright", "public domain", "reproduc", "redistribut", "restrict")),
    "federal_register_api_page": check("rin_terms_fr_reader_aids.html", "https://www.federalregister.gov/reader-aids/developer-resources/rest-api",
                                       ["Your request has been flagged as potentially automated."], ("copyright", "public domain", "restrict", "license")),
}
out["terms"]["federal_register_api_page"]["note"] = "a quote found here means the HTML page answered with its CAPTCHA wall; the API itself answered without one (section 3)"
s.write(__file__, out)
