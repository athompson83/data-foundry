"""Round 40 (2026-12-06) scout: protected-areas. Stdlib only; run with python3 -I -B and SCOUT_CACHE set.

Members measured: USGS PAD-US 4.1 Fee layer (structured, ArcGIS MapServer), NPS Land Resources Division unit
boundaries (structured), Natural England SSSI register layer (structured, OGL) and SSSI citation PDFs (free text),
JNCC SAC site pages and SAC/SPA lists (free text), Wikidata WDPA ID / SSSI (England) ID / Natura 2000 site ID
(structured, CC0); Protected Planet WDPA terms read (non-commercial, so RED). Joins: Wikidata P809 to PAD-US
WDPA_Cd, Wikidata P2621 to the Natural England SSSI site code, Wikidata P3425 to JNCC SAC/SPA codes, NPS unit
name to PAD-US NPS unit name (candidate). Only site, place and agency names are kept.
"""
import collections, html, json, os, random, re, sys, urllib.error, urllib.parse, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as S
import termslib as T

out = {"run_date": "2026-12-06"}
random.seed(20261206)


def q(base, **kw):
    kw.setdefault("f", "json")
    return base + "/query?" + urllib.parse.urlencode(kw)


def arcgis_all(prefix, base, where, fields, page=2000):
    rows, off = [], 0
    while True:
        d = json.loads(S.get(f"{prefix}_{off}.json", q(base, where=where, outFields=fields, returnGeometry="false", resultOffset=off, resultRecordCount=page, orderByFields="OBJECTID")))
        feats = [f["attributes"] for f in d.get("features", [])]
        rows += feats
        if not feats or not d.get("exceededTransferLimit"):
            break
        off += len(feats)
    return rows


def stats(prefix, base, field, where="1=1"):
    st = json.dumps([{"statisticType": "count", "onStatisticField": "OBJECTID", "outStatisticFieldName": "n"}])
    d = json.loads(S.get(prefix, q(base, where=where, outStatistics=st, groupByFieldsForStatistics=field)))
    return dict(sorted(((f["attributes"][field], f["attributes"]["n"]) for f in d["features"]), key=lambda x: -x[1]))


def count(prefix, base, where):
    return json.loads(S.get(prefix, q(base, where=where, returnCountOnly="true")))["count"]


def sparql(name, query):
    url = "https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": query, "format": "json"})
    # query.wikidata.org rate-limited this egress to one request a minute on 2026-12-06 (HTTP 429); wait and retry.
    import time
    for attempt in range(8):
        try:
            return json.loads(S.get(name, url, accept="application/sparql-results+json"))["results"]["bindings"]
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 7:
                raise
            time.sleep(70)


def norm(s):
    s = html.unescape(s or "").lower().replace("&", " and ")
    s = re.sub(r"\b(sssi|sac|spa|the|of|and|national|park|site|special|area|conservation|protection|archived)\b", " ", s)
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", s).split())


def visible(b):
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", b.decode("utf-8", "replace"), flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()


# --- 1. USGS PAD-US 4.1 Fee ------------------------------------------------------------------------------
PAD = "https://edits.nationalmap.gov/arcgis/rest/services/PAD-US/PAD_US_4_1/MapServer/0"
meta = json.loads(S.get("pad_layer.json", PAD + "?f=json"))
pad_wdpa = arcgis_all("pad_wdpa", PAD, "WDPA_Cd > 0", "OBJECTID,Unit_Nm,State_Nm,Mang_Name,Des_Tp,WDPA_Cd,GIS_Acres,Date_Est,IUCN_Cat")
pad_nps = arcgis_all("pad_nps", PAD, "Mang_Name = 'NPS'", "OBJECTID,Unit_Nm,State_Nm,Des_Tp,WDPA_Cd,GIS_Acres")
pad_by_wdpa = collections.defaultdict(list)
for r in pad_wdpa:
    pad_by_wdpa[int(r["WDPA_Cd"])].append(r)
out["padus_fee"] = {
    "layer": meta.get("name"), "fields": len(meta.get("fields", [])), "copyright_text": meta.get("copyrightText"),
    "max_record_count": meta.get("maxRecordCount"),
    "rows": count("pad_count_all.json", PAD, "1=1"), "rows_with_wdpa_cd": len(pad_wdpa), "distinct_wdpa_cd": len(pad_by_wdpa),
    "rows_managed_by_nps": len(pad_nps), "distinct_nps_unit_names": len({r["Unit_Nm"] for r in pad_nps}),
    "manager_type": stats("pad_stats_mangtype.json", PAD, "Mang_Type"),
    "gap_status": stats("pad_stats_gap.json", PAD, "GAP_Sts"),
    "iucn_category_top": dict(list(stats("pad_stats_iucn.json", PAD, "IUCN_Cat").items())[:10]),
    "designation_type_top": dict(list(stats("pad_stats_des.json", PAD, "Des_Tp").items())[:15]),
    "wdpa_rows_designation_top": dict(collections.Counter(r["Des_Tp"] for r in pad_wdpa).most_common(10)),
}
out["padus_terms"] = T.check("usgs_copyright.html", "https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits",
                             ["USGS-authored or produced data and information are considered to be in the U.S. Public Domain"],
                             keywords=["public domain"])

# --- 2. NPS unit boundaries ---------------------------------------------------------------------------------
NPS = "https://services1.arcgis.com/fBc8EJBxQRMcHlei/arcgis/rest/services/NPS_Land_Resources_Division_Boundary_and_Tract_Data_Service/FeatureServer/2"
nps = arcgis_all("nps_boundary", NPS, "1=1", "OBJECTID,UNIT_CODE,UNIT_NAME,STATE,REGION,UNIT_TYPE,DATE_EDIT,Status")
edits = sorted(r["DATE_EDIT"] for r in nps if r.get("DATE_EDIT"))
import datetime as dt
ms = lambda x: dt.datetime.fromtimestamp(x / 1000, dt.timezone.utc).date().isoformat()
out["nps_boundaries"] = {"rows": len(nps), "distinct_unit_codes": len({r["UNIT_CODE"] for r in nps}),
                         "unit_type_top": dict(collections.Counter(r["UNIT_TYPE"] for r in nps).most_common(10)),
                         "status": dict(collections.Counter(r["Status"] for r in nps)), "oldest_edit": ms(edits[0]), "newest_edit": ms(edits[-1]),
                         "edited_in_2026": sum(1 for x in edits if ms(x) >= "2026-01-01")}
item = json.loads(S.get("nps_item.json", "https://www.arcgis.com/sharing/rest/content/items/a2848257cf5541338bab9b656440bd0c?f=json"))
out["nps_item"] = {"title": item.get("title"), "modified": ms(item["modified"]),
                   "license_info_first_sentence": re.sub(r"<[^>]+>", " ", item.get("licenseInfo") or "").strip().split(". ")[0]}

out["nps_terms"] = T.check("nps_disclaimer.html", "https://www.nps.gov/aboutus/disclaimer.htm",
                           ["Thus, material created by the National Park Service and presented on this website, unless otherwise indicated, is generally considered in the public domain."])

# --- 3. Natural England SSSI layer --------------------------------------------------------------------------
NE = "https://services.arcgis.com/JJzESW51TqeY9uat/arcgis/rest/services/SSSI_England/FeatureServer/0"
sssi = arcgis_all("ne_sssi", NE, "1=1", "OBJECTID,REF_CODE,NAME,MEASURE,HYPERLINK", page=1000)
ne_item = json.loads(S.get("ne_sssi_item.json", "https://www.arcgis.com/sharing/rest/content/items/f10cbb4425154bfda349ccf493487a80?f=json"))
lic = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", ne_item.get("licenseInfo") or "")).strip()
ne_by_code = collections.defaultdict(list)
for r in sssi:
    ne_by_code[str(r["HYPERLINK"]).strip()].append(r)
out["ne_sssi"] = {"rows": len(sssi), "distinct_site_code_HYPERLINK": len(ne_by_code), "distinct_REF_CODE": len({r["REF_CODE"] for r in sssi}),
                  "rows_where_REF_CODE_equals_HYPERLINK": sum(1 for r in sssi if str(r["REF_CODE"]) == str(r["HYPERLINK"])),
                  "area_ha_total": round(sum(r["MEASURE"] or 0 for r in sssi)), "item_modified": ms(ne_item["modified"]),
                  "licence_info": lic, "licence_is_ogl3": "open-government-licence/version/3" in lic}

NE_SAC = "https://services.arcgis.com/JJzESW51TqeY9uat/arcgis/rest/services/Special_Areas_of_Conservation_England/FeatureServer/1"
NE_SPA = "https://services.arcgis.com/JJzESW51TqeY9uat/arcgis/rest/services/Special_Protection_Areas_England/FeatureServer/0"
ne_sac = arcgis_all("ne_sac", NE_SAC, "1=1", "OBJECTID,SAC_NAME,SAC_CODE,STATUS", page=1000)
ne_spa = arcgis_all("ne_spa", NE_SPA, "1=1", "OBJECTID,SPA_NAME,SPA_CODE,STATUS", page=1000)
ne_sac_item = json.loads(S.get("ne_sac_item.json", "https://www.arcgis.com/sharing/rest/content/items/e4142658906c498fa37f0a20d3fdfcff?f=json"))
out["ne_sac_spa"] = {"sac_rows": len(ne_sac), "sac_distinct_codes": len({r["SAC_CODE"] for r in ne_sac}), "sac_status": dict(collections.Counter(r["STATUS"] for r in ne_sac)),
                     "spa_rows": len(ne_spa), "spa_distinct_codes": len({r["SPA_CODE"] for r in ne_spa}),
                     "sac_licence_is_ogl3": "open-government-licence/version/3" in (ne_sac_item.get("licenseInfo") or "")}

# --- 4. Natural England SSSI citations (free text, PDF; PDF 1.2 LZW or Flate) -------------------------------
def lzw(data):
    bits = nb = pos = 0
    code_len, table, outb, prev = 9, [bytes([i]) for i in range(256)] + [b"", b""], [], None
    while True:
        while nb < code_len and pos < len(data):
            bits = (bits << 8) | data[pos]; pos += 1; nb += 8
        if nb < code_len:
            break
        nb -= code_len
        c = (bits >> nb) & ((1 << code_len) - 1)
        if c == 256:
            table, code_len, prev = table[:258], 9, None; continue
        if c == 257:
            break
        if prev is None:
            e = table[c]
        else:
            e = table[c] if c < len(table) else prev + prev[:1]
            table.append(prev + e[:1])
        outb.append(e); prev = e
        if len(table) + 1 >= (1 << code_len) and code_len < 12:
            code_len += 1
    return b"".join(outb)


def pdf_text(b):
    parts = []
    for m in re.finditer(rb"<<(.*?)>>\s*stream\r?\n", b, re.S):
        end = b.find(b"endstream", m.end())
        raw, hdr = b[m.end():end], m.group(1)
        try:
            raw = lzw(raw) if b"LZWDecode" in hdr else (zlib.decompress(raw) if b"FlateDecode" in hdr else raw)
        except Exception:
            continue
        if b"Tj" not in raw and b"TJ" not in raw:
            continue
        for a, s1, br in re.findall(rb"\[(.*?)\]\s*TJ|\(((?:\\.|[^\\)])*)\)\s*Tj|(T\*|TD|Td|ET|')", raw, re.S):
            if br:
                parts.append(" "); continue
            s = b"".join(re.findall(rb"\(((?:\\.|[^\\)])*)\)", a)) if a else s1
            parts.append(re.sub(rb"\\([()\\])", rb"\1", s).decode("latin-1"))
    return re.sub(r"\s+", " ", "".join(parts)).strip()


codes = sorted(ne_by_code)
cit_sample = random.sample(codes, 60)
CIT_RX = {"notification_date": r"Date (?:of )?[Nn]otification|[Nn]otified", "grid_reference": r"National Grid Reference|Grid Ref", "area_ha": r"Area:?\s*[\d.,]+\s*\(?(?:ha|hectares)",
          "reasons_for_notification": r"Reasons? for [Nn]otification", "description": r"\bDescription\b", "county": r"\bCounty:", "district": r"\bDistrict:",
          "other_designation_spa_sac_ramsar_nnr": r"Special Protection Area|Special Area of Conservation|Ramsar|National Nature Reserve|\bSPA\b|\bSAC\b",
          "nvc_or_habitat_word": r"\bNVC\b|grassland|woodland|heath|fen|mire|saltmarsh", "geology_word": r"geolog|Jurassic|Carboniferous|Cretaceous|fossil|stratigraph"}
cit = []
for c in cit_sample:
    b, err = S.try_get(f"ne_cit_{c}.pdf", f"https://designatedsites.naturalengland.org.uk/PDFsForWeb/Citation/{c}.pdf")
    if b is None:
        cit.append({"code": c, "error": err}); continue
    t = pdf_text(b)
    nm = re.search(r"Site Name:\s*(.+?)\s+(?:District|Status|County):", t)
    cit.append({"code": c, "bytes": len(b), "lzw": b"LZWDecode" in b, "chars": len(t), "site_name": nm.group(1) if nm else None,
                "hits": {k: bool(re.search(p, t)) for k, p in CIT_RX.items()}})
okc = [x for x in cit if "chars" in x]
txt = [x for x in okc if x["chars"] > 200]
chs = sorted(x["chars"] for x in txt)
name_eq = sum(1 for x in txt if x["site_name"] and norm(x["site_name"]) == norm(ne_by_code[x["code"]][0]["NAME"]))
out["ne_citations"] = {"sampled_site_codes": len(cit_sample), "pdfs_read": len(okc), "errors": dict(collections.Counter(x["error"] for x in cit if "error" in x)),
                       "lzw_pdf_1_2": sum(1 for x in okc if x["lzw"]), "with_extractable_text_over_200_chars": len(txt),
                       "text_chars_total": sum(chs), "text_chars_median": chs[len(chs) // 2] if chs else 0,
                       "regex_hits": {k: sum(1 for x in txt if x["hits"][k]) for k in CIT_RX},
                       "citation_site_name_equals_layer_name_for_same_code": f"{name_eq}/{sum(1 for x in txt if x['site_name'])}"}

# --- 5. JNCC SAC and SPA lists and SAC site pages ------------------------------------------------------------
sac_list = S.get("jncc_sac_list.html", "https://sac.jncc.gov.uk/site/").decode("utf-8", "replace")
sac_tab = re.findall(r'<a href="/site/(UK\d{7})">UK\d{7}</a></td>\s*<td>([^<]*)</td>\s*<td[^>]*>([^<]*)</td>\s*<td>[^<]*</td>\s*<td[^>]*>([^<]*)</td>\s*<td[^>]*>([^<]*)</td>', sac_list)
sac_rows = {c: html.unescape(n).strip() for c, n, _, _, _ in sac_tab}
sac_country = collections.Counter(k for _, _, k, _, _ in {r[0]: r for r in sac_tab}.values())
sac_status = collections.Counter(st.strip() for _, _, _, _, st in {r[0]: r for r in sac_tab}.values())
spa_list = S.get("jncc_spa_list.html", "https://jncc.gov.uk/our-work/list-of-spas/").decode("utf-8", "replace")
spa_codes = set(re.findall(r"UK9\d{6}", spa_list))
SAC_RX = {"annex_i_habitat_code": r"\b[1-9]\d{3} [A-Z][a-z]", "annex_ii_species_section": r"Annex II species that are a primary reason", "country": r"\bCountry (England|Scotland|Wales|Northern Ireland|UK offshore)",
          "area_ha": r"Area \(ha\) [\d.,]+", "status": r"\bStatus (Designated Special Area of Conservation|Site of Community Importance|candidate)", "lat_lon": r"Latitude -?[\d.]+ Longitude -?[\d.]+",
          "standard_data_form_link": r"Standard Data Form"}
sac_sample = random.sample(sorted(sac_rows), 40)
sacp = []
for c in sac_sample:
    b, err = S.try_get(f"jncc_sac_{c}.html", f"https://sac.jncc.gov.uk/site/{c}")
    if b is None:
        sacp.append({"code": c, "error": err}); continue
    t = visible(b)
    a = t.find("General site character"); z = t.find("Many designated sites are on private land")
    body = t[a:z] if a >= 0 else t
    cm = re.search(r"\bCountry (England|Scotland|Wales|Northern Ireland|UK offshore)", t)
    sacp.append({"code": c, "chars": len(body), "country": cm.group(1) if cm else None, "hits": {k: bool(re.search(p, t)) for k, p in SAC_RX.items()}})
oks = [x for x in sacp if "chars" in x]
sch = sorted(x["chars"] for x in oks)
out["jncc"] = {"sac_list_codes": len(sac_rows), "sac_list_table_rows": len(sac_tab), "sac_list_country": dict(sac_country), "sac_list_status": dict(sac_status), "spa_list_codes": len(spa_codes), "sac_pages_sampled": len(sac_sample), "sac_pages_read": len(oks),
               "sac_text_chars_total": sum(sch), "sac_text_chars_median": sch[len(sch) // 2],
               "sac_regex_hits": {k: sum(1 for x in oks if x["hits"][k]) for k in SAC_RX},
               "sac_sample_country": dict(collections.Counter(x["country"] for x in oks))}
out["jncc_terms"] = T.check("jncc_open_data_policy.htm", "https://data.jncc.gov.uk/data/d6381e39-baa4-4f12-93d7-fa16dd3600b8/JNCC-OpenData-Policy-v1.0.htm",
                            ["By default JNCC open data should be provided under the latest version of the Open Government Licence (OGL)."], keywords=["Open Government Licence"])

# --- 6. Wikidata ----------------------------------------------------------------------------------------------
lab = 'OPTIONAL { ?i rdfs:label ?l FILTER(LANG(?l)="en") }'
wd_p809_total = int(sparql("wd_p809_count.json", "SELECT (COUNT(*) AS ?n) WHERE { ?i wdt:P809 ?v }")[0]["n"]["value"])
wd_us = sparql("wd_p809_us.json", f'SELECT ?i ?v ?l WHERE {{ ?i wdt:P809 ?v; wdt:P17 wd:Q30. {lab} }}')
wd_sssi = sparql("wd_p2621.json", f"SELECT ?i ?v ?l WHERE {{ ?i wdt:P2621 ?v. {lab} }}")
wd_n2k = sparql("wd_p3425_uk.json", f'SELECT ?i ?v ?l WHERE {{ ?i wdt:P3425 ?v. FILTER(STRSTARTS(?v,"UK")) {lab} }}')
wd_sssi_with_wdpa = int(sparql("wd_p2621_p809.json", "SELECT (COUNT(DISTINCT ?i) AS ?n) WHERE { ?i wdt:P2621 ?a; wdt:P809 ?b }")[0]["n"]["value"])
val = lambda b, k: b[k]["value"] if k in b else None
out["wikidata"] = {"items_with_P809_WDPA_ID": wd_p809_total, "us_items_with_P809": len(wd_us), "items_with_P2621_SSSI_England_ID": len(wd_sssi),
                   "items_with_P3425_UK_Natura_2000_code": len(wd_n2k), "items_with_both_P2621_and_P809": wd_sssi_with_wdpa}
out["wikidata_terms"] = T.check("wd_copyright.html", "https://www.wikidata.org/wiki/Wikidata:Copyright",
                                ["All structured data from the main, Property, Lexeme, and EntitySchema namespaces is available under the Creative Commons CC0 License"])

# --- 7. Protected Planet (WDPA) terms ---------------------------------------------------------------------------
out["protected_planet_terms"] = T.check("pp_terms.html", "https://www.protectedplanet.net/en/legal", [], keywords=["commercial", "licen", "redistribut", "permission"])

# --- 8. Joins ----------------------------------------------------------------------------------------------------
def pairs_report(name, wd_rows, lookup, other_name, key_fn=lambda v: v):
    res, pairs = {"wikidata_values": len(wd_rows)}, []
    hit = 0
    for b in wd_rows:
        v = val(b, "v"); k = key_fn(v)
        rows = lookup.get(k) if k is not None else None
        if rows:
            hit += 1
            pairs.append((b, rows[0]))
    res["resolve"] = f"{hit}/{len(wd_rows)}"
    res["resolved_name_normalised_equal"] = sum(1 for b, r in pairs if norm(val(b, "l")) == norm(other_name(r)))
    res["resolved_name_one_contains_other"] = sum(1 for b, r in pairs if norm(val(b, "l")) and norm(other_name(r)) and (norm(val(b, "l")) in norm(other_name(r)) or norm(other_name(r)) in norm(val(b, "l"))))
    out[name] = res
    return pairs


def as_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


p_wdpa = pairs_report("join_wdpa_wikidata_to_padus", wd_us, pad_by_wdpa, lambda r: r["Unit_Nm"], as_int)
p_sssi = pairs_report("join_sssi_wikidata_to_natural_england", wd_sssi, ne_by_code, lambda r: r["NAME"])
# How many Wikidata SSSI IDs would resolve on the wrong field (REF_CODE) - the trap in the layer.
ref = collections.defaultdict(list)
for r in sssi:
    ref[str(r["REF_CODE"])].append(r)
wrong = [(b, ref[val(b, "v")][0]) for b in wd_sssi if val(b, "v") in ref]
out["join_sssi_wikidata_to_natural_england"]["resolve_on_REF_CODE_instead"] = f"{len(wrong)}/{len(wd_sssi)}"
out["join_sssi_wikidata_to_natural_england"]["REF_CODE_resolved_name_normalised_equal"] = sum(1 for b, r in wrong if norm(val(b, "l")) == norm(r["NAME"]))
jn = {c: [{"name": n}] for c, n in sac_rows.items()}
for c in spa_codes:
    jn.setdefault(c, [{"name": None}])
p_n2k = pairs_report("join_natura2000_wikidata_to_jncc", wd_n2k, jn, lambda r: r["name"] or "")
out["join_natura2000_wikidata_to_jncc"]["resolve_sac_only"] = f"{sum(1 for b in wd_n2k if val(b, 'v') in sac_rows)}/{sum(1 for b in wd_n2k if val(b, 'v').startswith('UK0'))}"
out["join_natura2000_wikidata_to_jncc"]["resolve_spa_only"] = f"{sum(1 for b in wd_n2k if val(b, 'v') in spa_codes)}/{sum(1 for b in wd_n2k if val(b, 'v').startswith('UK9'))}"
# NPS unit to PAD-US (candidate on name): NPS UNIT_NAME normalised equal to a PAD-US NPS-managed Unit_Nm.
pad_nps_by_name = collections.defaultdict(list)
for r in pad_nps:
    pad_nps_by_name[norm(r["Unit_Nm"])].append(r)
nps_pairs = []
for r in nps:
    m = pad_nps_by_name.get(norm(r["UNIT_NAME"]))
    if m:
        nps_pairs.append((r, m))
out["join_nps_to_padus_name"] = {"nps_units": len(nps), "with_exactly_one_padus_name": sum(1 for _, m in nps_pairs if len({x["Unit_Nm"] for x in m}) == 1),
                                 "with_a_padus_name": f"{len(nps_pairs)}/{len(nps)}",
                                 "same_state_when_matched": sum(1 for r, m in nps_pairs if any((x["State_Nm"] or "") in (r["STATE"] or "") for x in m)),
                                 "matched_padus_rows_with_wdpa_cd": sum(1 for _, m in nps_pairs if any(x["WDPA_Cd"] for x in m))}

# --- 9. Hand-check samples (seeded) ------------------------------------------------------------------------------
hs = []
for b, r in random.sample(p_wdpa, 7):
    hs.append({"join": "wdpa", "wikidata": val(b, "i").rsplit("/", 1)[1], "wd_label": val(b, "l"), "wdpa_id": val(b, "v"), "padus_unit": r["Unit_Nm"], "padus_state": r["State_Nm"], "padus_manager": r["Mang_Name"], "padus_designation": r["Des_Tp"]})
for b, r in random.sample(p_sssi, 7):
    hs.append({"join": "sssi", "wikidata": val(b, "i").rsplit("/", 1)[1], "wd_label": val(b, "l"), "sssi_code": val(b, "v"), "ne_name": r["NAME"], "ne_area_ha": r["MEASURE"]})
# JNCC SAC list code = Natural England SAC layer SAC_CODE (both the Natura 2000 site code); and SPA list code = SPA_CODE.
ne_sac_by = {r["SAC_CODE"]: r for r in ne_sac}
ne_spa_codes = {r["SPA_CODE"] for r in ne_spa}
jncc_eng = [c for c, n, k, _, _ in sac_tab if k.strip() in ("E", "E/W", "E/S", "W/E", "S/E")]
sac_pairs = [(c, sac_rows[c], ne_sac_by[c]) for c in sorted(sac_rows) if c in ne_sac_by]
out["join_natura2000_jncc_to_natural_england"] = {
    "ne_sac_codes_resolving_to_jncc_sac_list": f"{sum(1 for c in ne_sac_by if c in sac_rows)}/{len(ne_sac_by)}",
    "jncc_sac_codes_with_england_country_flag": len(set(jncc_eng)), "of_which_in_ne_sac_layer": sum(1 for c in set(jncc_eng) if c in ne_sac_by),
    "resolved_name_normalised_equal": sum(1 for c, n, r in sac_pairs if norm(n) == norm(r["SAC_NAME"])),
    "ne_spa_codes_in_jncc_spa_list": f"{sum(1 for c in ne_spa_codes if c in spa_codes)}/{len(ne_spa_codes)}",
}
for c, n, r in random.sample(sac_pairs, 6):
    hs.append({"join": "natura2000_jncc_ne", "n2k_code": c, "jncc_name": n, "ne_sac_name": r["SAC_NAME"], "ne_status": r["STATUS"]})
out["handcheck_sample"] = hs
out["nps_handcheck_sample"] = [{"nps_code": r["UNIT_CODE"], "nps_name": r["UNIT_NAME"], "nps_state": r["STATE"], "padus_unit": m[0]["Unit_Nm"], "padus_state": m[0]["State_Nm"], "padus_designation": m[0]["Des_Tp"], "padus_wdpa": m[0]["WDPA_Cd"]}
                               for r, m in random.sample(nps_pairs, min(10, len(nps_pairs)))]
def strkeys(o):
    if isinstance(o, dict):
        return {("(null)" if k is None else str(k)): strkeys(v) for k, v in o.items()}
    if isinstance(o, list):
        return [strkeys(v) for v in o]
    return o


S.write(__file__, strkeys(out))
