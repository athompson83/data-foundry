"""Round 40 (2026-12-06) scout: court-opinions-us. Stdlib only; run with python3 -I and SCOUT_CACHE set.

Members measured: Caselaw Access Project static bulk (structured case metadata, Harvard LIL), Supreme Court of the
United States slip-opinion tables (free text holding summaries and slip PDFs, docket number, U.S. Reports
citation), CourtListener quarterly citations bulk file (structured, Free Law Project), Wikidata items carrying a
U.S. Supreme Court docket number (P7063), United States Reports ID (P3147) or Caselaw Access Project case ID
(P6090), and GovInfo USCOURTS (lower federal court opinions, free text). Only case captions, citations, docket
numbers and court names are kept; no party is profiled.
"""
import bz2, collections, csv, html, io, json, os, re, sys, urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as S
import termslib as T

out = {"run_date": "2026-12-06"}


def cite_key(vol, rep, page):
    return f"{int(vol)} {rep} {int(page)}"


CAPTION_STOP = {"v", "vs", "the", "of", "inc", "llc", "co", "corp", "et", "al", "in", "re", "ex", "rel", "and", "for", "a", "an", "on"}


def overlap(a, b):
    """Share of the shorter caption's words found in the other (captions are compared, never stored)."""
    wa = {w for w in re.sub(r"[^a-z0-9 ]", " ", (a or "").lower()).split() if w not in CAPTION_STOP and len(w) > 1}
    wb = {w for w in re.sub(r"[^a-z0-9 ]", " ", (b or "").lower()).split() if w not in CAPTION_STOP and len(w) > 1}
    return round(len(wa & wb) / min(len(wa), len(wb)), 2) if wa and wb else None


def docket_norm(d):
    """'No. 05-1342' / '05-1342' / '22-01205' -> '05-1342' (two-digit year, number without leading zeros)."""
    d = (d or "").replace("No.", "").replace("Nos.", "").strip()
    m = re.match(r"(\d{1,2})[-‑–](\d+)", d)
    if m:
        return f"{int(m.group(1)):02d}-{int(m.group(2))}"
    m = re.match(r"(\d+),?\s*Orig", d)
    return f"{int(m.group(1))} orig" if m else d.lower()


# 1. Caselaw Access Project ---------------------------------------------------------------------
reps = json.loads(S.get("cap_reporters.json", "https://static.case.law/ReportersMetadata.json"))
vols = json.loads(S.get("cap_volumes.json", "https://static.case.law/VolumesMetadata.json"))
jur = json.loads(S.get("cap_jurisdictions.json", "https://static.case.law/JurisdictionsMetadata.json"))
usv = json.loads(S.get("cap_us_volumes.json", "https://static.case.law/us/VolumesMetadata.json"))
usnums = sorted(int(v["volume_number"]) for v in usv if v["volume_number"].isdigit())
out["cap"] = {"reporters": len(reps), "volumes": len(vols), "jurisdictions": len(jur),
              "us_volumes": len(usv), "us_volume_max": usnums[-1],
              "volumes_by_publication_decade": sorted(collections.Counter((v.get("publication_year") or 0) // 10 * 10 for v in vols).items())}
cap_us = {}  # official cite -> case
cap_by_docket = collections.defaultdict(list)
for n in range(556, usnums[-1] + 1):
    cases = json.loads(S.get(f"cap_us_{n}.json", f"https://static.case.law/us/{n}/CasesMetadata.json"))
    for c in cases:
        off = [x["cite"] for x in c["citations"] if x["type"] == "official"]
        rec = {"cap_id": c["id"], "cite": off[0] if off else None, "docket": c.get("docket_number"), "date": c["decision_date"],
               "case": c.get("name_abbreviation"), "parallel": [x["cite"] for x in c["citations"] if x["type"] == "parallel"]}
        if off:
            cap_us[re.sub(r"\s+", " ", off[0])] = rec
        for d in re.split(r",|;| and ", rec["docket"] or ""):
            if docket_norm(d):
                cap_by_docket[docket_norm(d)].append(rec)
cap_rows = list(cap_us.values())
out["cap_us_556_up"] = {"volumes_read": usnums[-1] - 555, "cases_with_official_cite": len(cap_rows),
                       "with_docket": sum(1 for r in cap_rows if r["docket"]),
                       "with_parallel_s_ct": sum(1 for r in cap_rows if any("S. Ct." in p for p in r["parallel"])),
                       "with_parallel_l_ed": sum(1 for r in cap_rows if any("L. Ed." in p for p in r["parallel"])),
                       "decision_date_min": min(r["date"] for r in cap_rows), "decision_date_max": max(r["date"] for r in cap_rows)}

# 2. Supreme Court slip opinions (terms 2008 to 2026) -------------------------------------------
slip = []
older = {}
for term in range(8, 17):
    # Terms before October Term 2017 are no longer listed as slip opinions: the URL serves the U.S. Reports page.
    b, err = S.try_get(f"scotus_slip_{term:02d}.html", f"https://www.supremecourt.gov/opinions/slipopinion/{term:02d}")
    older[2000 + term] = (re.search(r"<title>\s*(.*?)\s*</title>", b.decode("utf-8", "replace"), re.S).group(1) if b else err)
out["scotus_terms_2008_2016_page_title"] = older
for term in range(17, 27):
    b, err = S.try_get(f"scotus_slip_{term:02d}.html", f"https://www.supremecourt.gov/opinions/slipopinion/{term:02d}")
    if not b:
        out.setdefault("scotus_errors", {})[term] = err
        continue
    t = b.decode("utf-8", "replace")
    for row in re.findall(r"<tr>(.*?)</tr>", t, re.S):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
        if len(cells) < 5 or not re.search(r"\d+/\d+/\d{2}", cells[1] if len(cells) > 1 else ""):
            continue
        link = re.search(r"<a href='([^']+\.pdf(?:#[^']*)?)'([^>]*)>(.*?)</a>", row, re.S)
        ttl = re.search(r'title="([^"]*)"', link.group(2)) if link else None
        cite = re.search(r"(\d+) U\.\s?S\. (\d+)", re.sub(r"<[^>]+>", "", cells[-1]))
        slip.append({"term": 2000 + term, "date": re.sub(r"<[^>]+>", "", cells[1]).strip(),
                     "docket": re.sub(r"<[^>]+>", "", cells[2]).strip(),
                     "case": html.unescape(re.sub(r"<[^>]+>", "", link.group(3))).strip() if link else None,
                     "pdf": link.group(1) if link else None, "summary": html.unescape(ttl.group(1)) if ttl else "",
                     "cite": f"{cite.group(1)} U.S. {cite.group(2)}" if cite else None})
out["scotus_slip"] = {"terms_read": sorted({s["term"] for s in slip}), "opinions": len(slip),
                      "by_term": sorted(collections.Counter(s["term"] for s in slip).items()),
                      "with_pdf": sum(1 for s in slip if s["pdf"]), "distinct_dockets": len({s["docket"] for s in slip}), "with_us_cite": sum(1 for s in slip if s["cite"]),
                      "with_summary": sum(1 for s in slip if s["summary"]), "summary_chars": sum(len(s["summary"]) for s in slip),
                      "summary_mentions_usc": sum(1 for s in slip if re.search(r"U\. ?S\. ?C\.", s["summary"])),
                      "summary_states_disposition": sum(1 for s in slip if re.search(r"\b(affirmed|reversed|vacated|remanded|dismissed)\b", s["summary"]))}

# SCOTUS slip opinions start with October Term 2017 and CAP's U.S. Reports end with volume 572 (decided by
# 2014-06-02), so the two share no docket: record the gap instead of a join.
out["scotus_slip_vs_cap_overlap"] = {"slip_dockets_in_cap_us": sum(1 for s_ in slip if docket_norm(s_["docket"].split(",")[0]) in cap_by_docket)}

# 3. CourtListener citations bulk (quarterly, public domain mark) -------------------------------
raw = S.get("cl_citations_2026-09-30.csv.bz2", "https://com-courtlistener-storage.s3-us-west-2.amazonaws.com/bulk-data/citations-2026-09-30.csv.bz2", timeout=1800)
rd = csv.reader(io.TextIOWrapper(bz2.BZ2File(io.BytesIO(raw)), encoding="utf-8", newline=""))
hdr = next(rd)
cl_total = 0
cl_rep = collections.Counter()
cl_us = {}
for r in rd:
    cl_total += 1
    _, vol, rep, page, typ, cluster = r[:6]
    cl_rep[rep] += 1
    if rep == "U.S." and vol.isdigit() and page.isdigit():
        cl_us.setdefault(cite_key(vol, rep, page), []).append(int(cluster))
del raw
out["courtlistener_citations"] = {"header": hdr, "rows": cl_total, "distinct_reporters": len(cl_rep), "top_reporters": cl_rep.most_common(15),
                                  "us_reports_cites": len(cl_us), "us_cites_on_more_than_one_cluster": sum(1 for v in cl_us.values() if len(set(v)) > 1)}
cl_ok_a = sum(1 for r in cap_rows if r["cite"] and r["cite"] in cl_us)
out["join_cap_cite_to_courtlistener"] = {"cap_us_556_up_cites": len(cap_rows), "found_in_courtlistener": cl_ok_a}
slip_c = [s for s in slip if s["cite"]]
pairs_b = [{"cite": s["cite"], "docket": s["docket"], "term": s["term"], "cl_cluster_ids": sorted(set(cl_us[s["cite"]]))} for s in slip_c if s["cite"] in cl_us]
out["join_scotus_cite_to_courtlistener"] = {"slip_opinions_with_us_cite": len(slip_c), "found_in_courtlistener": len(pairs_b),
                                            "one_cluster": sum(1 for p in pairs_b if len(p["cl_cluster_ids"]) == 1),
                                            "by_term_missing": sorted(collections.Counter(s["term"] for s in slip_c if s["cite"] not in cl_us).items())}
out["join_scotus_cite_to_courtlistener_pairs"] = pairs_b[-40:]
# CourtListener courts file (identifiers and names only)
courts = bz2.decompress(S.get("cl_courts_2026-09-30.csv.bz2", "https://com-courtlistener-storage.s3-us-west-2.amazonaws.com/bulk-data/courts-2026-09-30.csv.bz2")).decode("utf-8")
crows = list(csv.DictReader(io.StringIO(courts)))
out["courtlistener_courts"] = {"rows": len(crows), "jurisdiction": collections.Counter(c.get("jurisdiction") for c in crows).most_common()}

# 4. Wikidata: docket number, U.S. Reports ID, CAP case ID -----------------------------------------
q = """SELECT ?item ?label ?docket ?usr ?cap WHERE { { ?item wdt:P7063 ?docket } UNION { ?item wdt:P3147 ?usr } UNION { ?item wdt:P6090 ?cap }
 OPTIONAL { ?item rdfs:label ?label FILTER(lang(?label)="en") } }"""
def wdq(name, url):
    """WDQS answered 429 ('1 req / min' during an outage) on 2026-12-06: wait and retry up to five times."""
    import time, urllib.error
    for attempt in range(5):
        try:
            return S.get(name, url, accept="application/sparql-results+json")
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 4:
                raise
            time.sleep(75)


wd = json.loads(wdq("wd_court_ids.json", "https://query.wikidata.org/sparql?format=json&query=" + urllib.parse.quote(q)))
items = collections.defaultdict(lambda: {"label": "", "docket": set(), "usr": set(), "cap": set()})
for b in wd["results"]["bindings"]:
    it = items[b["item"]["value"].rsplit("/", 1)[1]]
    it["label"] = b.get("label", {}).get("value", it["label"])
    for k in ("docket", "usr", "cap"):
        if k in b:
            it[k].add(b[k]["value"])
out["wikidata"] = {"items": len(items), "with_P7063_docket": sum(1 for i in items.values() if i["docket"]),
                   "with_P3147_us_reports_id": sum(1 for i in items.values() if i["usr"]), "with_P6090_cap_id": sum(1 for i in items.values() if i["cap"]),
                   "P3147_samples": sorted({v for i in items.values() for v in i["usr"]})[:8], "P7063_samples": sorted({v for i in items.values() for v in i["docket"]})[:8]}
cap_ids = {r["cap_id"]: r for r in cap_rows}
def usr_to_cite(v):
    m = re.match(r"(\d+)/us/(\d+)", v)
    return f"{int(m.group(1))} U.S. {int(m.group(2))}" if m else None
wd_pairs_usr, wd_pairs_cap, wd_pairs_dk = [], [], []
REAL_DOCKET = re.compile(r"^\d{2}-\d+$|^\d{2}A\d+$")  # original-jurisdiction numbers ("142") are reused across eras
slip_by_docket = {docket_norm(s["docket"].split(",")[0]): s for s in slip if REAL_DOCKET.match(docket_norm(s["docket"].split(",")[0]))}
for qid, i in items.items():
    for v in i["usr"]:
        c = usr_to_cite(v)
        if c and c in cl_us:
            wd_pairs_usr.append({"qid": qid, "P3147": v, "cite": c, "cl_cluster_ids": sorted(set(cl_us[c]))[:3],
                                 "cap_case": cap_us.get(c, {}).get("case"), "caption_overlap_with_cap": overlap(i["label"], cap_us.get(c, {}).get("case"))})
    for v in i["cap"]:
        if v.isdigit() and int(v) in cap_ids:
            wd_pairs_cap.append({"qid": qid, "P6090": v, "cap_cite": cap_ids[int(v)]["cite"], "caption_overlap": overlap(i["label"], cap_ids[int(v)]["case"])})
    for v in i["docket"]:
        s = slip_by_docket.get(docket_norm(v)) if REAL_DOCKET.match(docket_norm(v)) else None
        if s:
            wd_pairs_dk.append({"qid": qid, "P7063": v, "slip_docket": s["docket"], "slip_cite": s["cite"], "slip_date": s["date"], "term": s["term"],
                                "caption_overlap": overlap(i["label"], s["case"])})
usr_vals = [v for i in items.values() for v in i["usr"]]
out["join_wikidata_P3147_to_courtlistener"] = {"P3147_values": len(usr_vals), "parse_as_volume_page": sum(1 for v in usr_vals if usr_to_cite(v)), "non_us_reporter_values": sum(1 for v in usr_vals if not usr_to_cite(v)),
                                               "resolve_to_courtlistener_us_cite": len(wd_pairs_usr),
                                               "also_in_cap_556_up": sum(1 for p in wd_pairs_usr if p["cap_case"])}
out["join_wikidata_P6090_to_cap_us_556_up"] = {"P6090_values": sum(len(i["cap"]) for i in items.values()), "resolve_in_cap_us_556_up": len(wd_pairs_cap)}
out["join_wikidata_P7063_to_scotus_slip"] = {"P7063_values": sum(len(i["docket"]) for i in items.values()),
                                             "P7063_values_of_docket_form": sum(1 for i in items.values() for v in i["docket"] if REAL_DOCKET.match(docket_norm(v))),
                                             "slip_opinions_with_docket_form": len(slip_by_docket),
                                             "resolve_to_slip_opinion_docket": len(wd_pairs_dk),
                                             "caption_overlap_ge_0_5": sum(1 for p in wd_pairs_dk if (p["caption_overlap"] or 0) >= 0.5),
                                             "caption_overlap_lt_0_5": sum(1 for p in wd_pairs_dk if p["caption_overlap"] is not None and p["caption_overlap"] < 0.5),
                                             "slip_cite_equals_wikidata_P3147": sum(1 for p in wd_pairs_dk if p["slip_cite"] and p["slip_cite"] in {usr_to_cite(v) for v in items[p["qid"]]["usr"]})}
out["join_wikidata_P3147_to_cap_us_556_up"] = {"resolve": sum(1 for v in usr_vals if usr_to_cite(v) in cap_us)}
for p in wd_pairs_usr:
    p.pop("cap_case")
out["wikidata_pairs"] = {"P3147": [p for p in wd_pairs_usr if p["caption_overlap_with_cap"] is not None][:25], "P6090": wd_pairs_cap[:25], "P7063": wd_pairs_dk}
out["join_wikidata_P3147_to_courtlistener"]["caption_overlap_with_cap_ge_0_5"] = sum(1 for p in wd_pairs_usr if (p["caption_overlap_with_cap"] or 0) >= 0.5)

# 5. GovInfo USCOURTS (lower federal courts) and the CAP F.3d D.C. Circuit docket join -------------
idx = S.get("govinfo_uscourts_index.xml", "https://www.govinfo.gov/sitemap/USCOURTS_sitemap_index.xml").decode()
maps = re.findall(r"<loc>([^<]+)</loc>", idx)
courts_years = [re.search(r"USCOURTS_([A-Za-z]+)_(\d{4})", m).groups() for m in maps if re.search(r"USCOURTS_([A-Za-z]+)_(\d{4})", m)]
out["govinfo_uscourts"] = {"court_year_sitemaps": len(maps), "courts": len({c for c, _ in courts_years}),
                           "years": [min(y for _, y in courts_years), max(y for _, y in courts_years)],
                           "court_types": collections.Counter(c[:2] if c[:2] in ("ca",) else ("bankruptcy" if c.endswith("b") else "district or other") for c, _ in {(c, 0) for c, _ in courts_years}).most_common()}
gi_dockets = {}
for y in range(2015, 2021):
    sm = S.get(f"govinfo_uscourts_caDC_{y}.xml", f"https://www.govinfo.gov/sitemap/USCOURTS/USCOURTS_caDC_{y}_sitemap.xml").decode()
    for pkg in re.findall(r"details/(USCOURTS-caDC-[\w-]+)</loc>", sm):
        m = re.match(r"USCOURTS-caDC-(\d{2})-(\d+)", pkg)
        if m:
            gi_dockets.setdefault(f"{m.group(1)}-{int(m.group(2))}", pkg)
out["govinfo_uscourts"]["caDC_packages_2015_2020_sitemaps"] = len(gi_dockets)
dc = []
f3 = json.loads(S.get("cap_f3d_volumes.json", "https://static.case.law/f3d/VolumesMetadata.json"))
f3max = max(int(v["volume_number"]) for v in f3)
for n in range(f3max - 29, f3max + 1):
    for c in json.loads(S.get(f"cap_f3d_{n}.json", f"https://static.case.law/f3d/{n}/CasesMetadata.json")):
        if "Columbia" in c["court"]["name"]:  # CAP labels D.C. Circuit F.3d cases "Court of Appeals of the District of Columbia"
            off = [x["cite"] for x in c["citations"] if x["type"] == "official"]
            dc.append({"cap_id": c["id"], "cite": off[0] if off else None, "docket": c.get("docket_number"), "date": c["decision_date"], "case": c.get("name_abbreviation")})
pairs_c = []
for c in dc:
    ds = [docket_norm(d) for d in re.split(r",|;|&| and ", (c["docket"] or "").replace("Nos.", "No."))]
    hit = next((d for d in ds if d in gi_dockets), None)
    if hit:
        pairs_c.append({"cap_cite": c["cite"], "cap_id": c["cap_id"], "cap_docket": c["docket"], "cap_date": c["date"], "govinfo_package": gi_dockets[hit], "_case": c["case"]})
# For an evenly spread sample of 20 pairs, read the GovInfo package MODS title (case caption) and compare.
for p in pairs_c[:: max(1, len(pairs_c) // 20)][:20]:
    m = S.get(f"govinfo_mods_{p['govinfo_package']}.xml", f"https://www.govinfo.gov/metadata/pkg/{p['govinfo_package']}/mods.xml").decode("utf-8", "replace")
    t = re.search(r"<title>(.*?)</title>", m, re.S)
    dates = re.findall(r'<dateIssued[^>]*>([^<]+)</dateIssued>', m) + re.findall(r"<dateCreated[^>]*>([^<]+)</dateCreated>", m)
    p["govinfo_caption_overlap"] = overlap(html.unescape(t.group(1)) if t else "", p["_case"])
    p["govinfo_opinion_dates"] = sorted(set(d[:10] for d in dates))[:6]
    p["cap_date_in_govinfo_package"] = p["cap_date"] in "".join(m.split())
for p in pairs_c:
    p.pop("_case")
out["join_cap_dc_circuit_docket_to_govinfo"] = {"cap_f3d_volumes_read": [f3max - 29, f3max], "dc_circuit_cases": len(dc),
                                                "decision_years": sorted(collections.Counter(c["date"][:4] for c in dc).items()),
                                                "docket_in_govinfo_caDC_2015_2020": len(pairs_c),
                                                "sampled_with_mods": sum(1 for p in pairs_c if "govinfo_caption_overlap" in p),
                                                "sampled_caption_overlap_ge_0_5": sum(1 for p in pairs_c if (p.get("govinfo_caption_overlap") or 0) >= 0.5),
                                                "sampled_cap_decision_date_in_package": sum(1 for p in pairs_c if p.get("cap_date_in_govinfo_package"))}
out["join_cap_dc_circuit_docket_to_govinfo_pairs"] = [p for p in pairs_c if "govinfo_caption_overlap" in p] + [p for p in pairs_c if "govinfo_caption_overlap" not in p][:20]
# GovInfo API (DEMO_KEY) reachability for the record
out["govinfo_api_demo_key_status"] = S.status("https://api.govinfo.gov/collections/USCOURTS/2026-11-01T00:00:00Z?pageSize=10&offsetMark=*&api_key=DEMO_KEY")
out["courtlistener_api_unauthenticated_status"] = S.status("https://www.courtlistener.com/api/rest/v4/clusters/?citation=598%20U.S.%20471")

# 6. Terms -------------------------------------------------------------------------------------
out["terms"] = {
    "cap": T.check("terms_cap_about.js", "https://case.law/templates/cap-about-page.js", ["The CAP data is free for the public to use and access."], ["free", "public"]),
    "courtlistener": T.check("terms_cl_bulk.html", "https://www.courtlistener.com/help/api/bulk-data/", ["Our bulk data files are free of known copyright restrictions."], ["copyright"]),
    "scotus_site_policies": T.check("terms_scotus_policies.html", "https://www.supremecourt.gov/policies/web_policies_and_notices.aspx", [], ["copyright", "public domain"]),
    "us_government_work": T.check("terms_usagov_copyright.html", "https://www.usa.gov/government-copyright",
                                  ["Government work is something created by a U.S. government officer or employee as part of their official duties."], ["copyright"]),
    "govinfo": T.check("terms_govinfo_policies.html", "https://www.govinfo.gov/about/policies",
                       ["The intent of the section is to place in the public domain all work of the United States Government, which is defined in 17 U.S.C. § 101 as work prepared by an officer or employee of the United States Government as part of the person's official duties."], []),
}
S.write(__file__, out)
