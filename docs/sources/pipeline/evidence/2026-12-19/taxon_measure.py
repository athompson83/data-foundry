"""Round 43 (2026-12-19) scout: taxonomic-names (taxon name usages with accepted name and authority identifiers).

Members screened: GBIF Backbone (species match), Catalogue of Life 2026 Base release via ChecklistBank (dataset 3LR),
WoRMS REST (AphiaRecordsByMatchNames, AphiaExternalIDByAphiaID), ITIS (services.itis.gov Solr), NCBI Taxonomy
(E-utilities, tool/email declared, under 3 requests a second) and Plazi TreatmentBank (free-text treatments).

Seeded sample of 200 names, two strata:
  G: 100 species-rank GBIF Backbone usages (any status) drawn by seeded random usage keys in 1..12,000,000
     (random.Random(20261219)); deleted and non-species keys are skipped (GBIF occurrence search pages at random
     offsets all returned one eBird dataset, so they were not used);
  W: 100 species-rank names from WoRMS AphiaRecordsByDate (records modified since 2026-11-01), which include synonyms.
Every name is then looked up in each member, and the declared identifiers are checked against the counterpart.
Stdlib only. Run: cd docs/sources/pipeline/evidence/2026-12-19 && SCOUT_CACHE=... python3 taxon_measure.py
"""
import json, random, re, urllib.parse, html, collections
from scoutlib import get, try_get, post, write
from termslib import check, visible

Q = urllib.parse.quote
NCBI = "tool=data-foundry-scout&email=data@mail.proviciency.com"
CLB = "https://api.checklistbank.org/dataset/3LR"
BINOM = re.compile(r"^([A-Z][a-z]+)\s+(?:\([A-Z][a-z]+\)\s+)?([a-z][a-z-]+)\b")
out = {"date": "2026-12-19", "sample": {}, "members": {}, "joins": {}, "terms": {}}


def binomial(s):
    m = BINOM.match((s or "").strip())
    if not m or m.group(2) in ("sp", "spp", "cf", "aff", "x"):
        return None
    return f"{m.group(1)} {m.group(2)}"


def js(name, url, **kw):
    b, err = try_get(name, url, **kw)
    if b is None:
        return None, err
    try:
        return json.loads(b.decode("utf-8")), None
    except Exception as e:
        return None, "not JSON: " + b[:80].decode("utf-8", "replace")


# ---------------------------------------------------------------- terms
out["terms"]["worms"] = check("t_worms_about", "https://www.marinespecies.org/about.php", [
    "The text on the WoRMS pages is open-access under the terms of the Creative Commons Attribution License (CC-BY)",
    "This License permits unrestricted use, provided it is cited as requested on the WoRMS webpages, unless stated otherwise on the individual pages.",
    "Images are by default open-access under the terms of the CC BY-NC-SA license"])
out["terms"]["ncbi"] = check("t_ncbi_policies", "https://www.ncbi.nlm.nih.gov/home/about/policies/", [
    "Therefore, NCBI itself places no restrictions on the use or distribution of the data contained therein.",
    "Information that is created by or for the US government on this site is within the public domain."])
out["terms"]["ncbi_eutils_guidelines"] = check("t_ncbi_eutils", "https://www.ncbi.nlm.nih.gov/books/NBK25497/", [], ["per second"])
out["terms"]["plazi"] = check("t_plazi_tb", "https://plazi.org/treatmentbank/", [
    "All data are openly accessible in various formats and are searchable.",
    "Published under CC0 Public Domain Dedication",
    "Currently, TreatmentBank contains 254 Million annotations , 1.2 Million treatments and 2.1M material citations extracted from 90,600 articles"])
out["terms"]["itis"] = check("t_itis_privacy", "https://www.itis.gov/privacy.html", [
    "Information presented on the ITIS website is considered public information and may be distributed or copied. Use of the appropriate citation is requested."])
out["terms"]["col_web"] = check("t_col_licensing", "https://www.catalogueoflife.org/about/licensing", [])
out["terms"]["gbif_web"] = check("t_gbif_terms", "https://www.gbif.org/terms", [])

# ---------------------------------------------------------------- member metadata
d, err = js("m_gbif_backbone", "https://api.gbif.org/v1/dataset/d7dddbf4-2cf0-4f39-9b2a-bb099caae36c")
out["members"]["gbif"] = {"error": err} if d is None else {"license": d.get("license"), "modified": d.get("modified"), "pubDate": d.get("pubDate"), "doi": d.get("doi")}
d, err = js("m_gbif_count", "https://api.gbif.org/v1/species/search?datasetKey=d7dddbf4-2cf0-4f39-9b2a-bb099caae36c&limit=0")
out["members"]["gbif"]["usages_total"] = d and d.get("count")
d, err = js("m_gbif_count_sp", "https://api.gbif.org/v1/species/search?datasetKey=d7dddbf4-2cf0-4f39-9b2a-bb099caae36c&rank=SPECIES&limit=0")
out["members"]["gbif"]["species_rank_usages"] = d and d.get("count")
d, err = js("m_col_3lr", CLB)
out["members"]["col"] = {"error": err} if d is None else {k: d.get(k) for k in ("key", "title", "alias", "version", "issued", "license", "size", "doi", "url")}
d, err = js("m_col_3lr_sp", CLB + "/nameusage/search?rank=species&status=accepted&limit=0")
out["members"]["col"]["accepted_species"] = d and d.get("total")
d, err = js("m_col_3lr_syn", CLB + "/nameusage/search?status=synonym&limit=0")
out["members"]["col"]["synonyms"] = d and d.get("total")
b, err = try_get("m_ncbi_einfo", f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/einfo.fcgi?db=taxonomy&retmode=json&{NCBI}")
if b:
    ei = json.loads(b)["einforesult"]["dbinfo"][0]
    out["members"]["ncbi"] = {"count": ei.get("count"), "lastupdate": ei.get("lastupdate")}
b, err = try_get("m_itis_downloads", "https://www.itis.gov/downloads/index.html")
if b:
    t = visible(b.decode("utf-8", "replace"))
    out["members"]["itis"] = {"downloads_sentences": [s for s in re.split(r"(?<=[.!?])\s+", t) if re.search(r"20\d\d", s) and ("names" in s.lower() or "updated" in s.lower())][:4]}
d, err = js("m_itis_total", "https://services.itis.gov/?q=tsn:*&rows=0&wt=json")
out["members"].setdefault("itis", {})["solr_documents"] = d and d["response"]["numFound"]
d, err = js("m_itis_valid", "https://services.itis.gov/?q=usage:valid&rows=0&wt=json")
out["members"]["itis"]["solr_valid_or_accepted"] = d and d["response"]["numFound"]

# ---------------------------------------------------------------- seed the sample
rng = random.Random(20261219)
g_names, g_verbatim = [], {}
g_tries = collections.Counter()
for key in rng.sample(range(1, 12000000), 400):
    if len(g_names) >= 100:
        break
    d, err = js(f"seed_gbif_{key}", f"https://api.gbif.org/v1/species/{key}")
    g_tries["fetched"] += 1
    if d is None:
        g_tries[err or "none"] += 1
        continue
    if d.get("deleted"):
        g_tries["deleted"] += 1
        continue
    if d.get("datasetKey") != "d7dddbf4-2cf0-4f39-9b2a-bb099caae36c" or d.get("rank") != "SPECIES":
        g_tries["not_backbone_species"] += 1
        continue
    bn = binomial(d.get("canonicalName"))
    if bn and bn not in g_verbatim:
        g_verbatim[bn] = {"key": key, "status": d.get("taxonomicStatus"), "kingdom": d.get("kingdom")}
        g_names.append(bn)
w_names, w_seed = [], {}
off = 1
while len(w_names) < 100 and off < 2000:
    d, err = js(f"seed_worms_{off}", f"https://www.marinespecies.org/rest/AphiaRecordsByDate?startdate=2026-11-01T00:00:00&marine_only=false&offset={off}")
    if not d:
        break
    for r in d:
        bn = binomial(r.get("scientificname"))
        if r.get("rank") == "Species" and bn and bn not in w_seed and bn not in g_verbatim and len(w_names) < 100:
            w_seed[bn] = {"AphiaID": r["AphiaID"], "status": r.get("status")}
            w_names.append(bn)
    off += 50
names = g_names + w_names
stratum = {n: "G" for n in g_names} | {n: "W" for n in w_names}
out["sample"] = {"G_random_backbone_species": len(g_names), "W_worms_recent_species": len(w_names),
                 "G_seed_tries": dict(g_tries), "G_seed_status": dict(collections.Counter(v["status"] for v in g_verbatim.values())),
                 "G_seed_kingdom": dict(collections.Counter(v["kingdom"] for v in g_verbatim.values())),
                 "W_seed_status": dict(collections.Counter(v["status"] for v in w_seed.values())), "names": names}
rec = {n: {"stratum": stratum[n]} for n in names}

# ---------------------------------------------------------------- GBIF backbone match (v1)
for n in names:
    d, err = js("gbif_" + n, "https://api.gbif.org/v1/species/match?verbose=false&name=" + Q(n))
    if d is None:
        rec[n]["gbif"] = {"error": err}
        continue
    ok = d.get("matchType") == "EXACT" and d.get("canonicalName") == n
    rec[n]["gbif"] = {"matched": ok, "matchType": d.get("matchType"), "usageKey": d.get("usageKey"), "status": d.get("status"),
                      "acceptedUsageKey": d.get("acceptedUsageKey"), "rank": d.get("rank"), "scientificName": d.get("scientificName"),
                      "family": d.get("family"), "accepted_species": d.get("species")}

# ---------------------------------------------------------------- Catalogue of Life 2026 Base (ChecklistBank 3LR)
for n in names:
    d, err = js("col_" + n, CLB + "/nameusage/search?type=EXACT&content=SCIENTIFIC_NAME&limit=10&q=" + Q(n))
    if d is None:
        rec[n]["col"] = {"error": err}
        continue
    hits = [r for r in d.get("result", []) if r["usage"]["name"].get("scientificName") == n]
    if not hits:
        rec[n]["col"] = {"matched": False}
        continue
    hits.sort(key=lambda r: (r["usage"].get("status") != "accepted",))
    u = hits[0]["usage"]
    acc = u.get("accepted") or {}
    fam = next((c["name"] for c in hits[0].get("classification", []) if c.get("rank") == "family"), None)
    link = u.get("link") or acc.get("link") or ""
    # WoRMS and its sub-registers, and MolluscaBase, run on the Aphia platform and share AphiaIDs.
    m = re.search(r"(?:marinespecies|molluscabase)\.org/(?:[a-z]+/)?aphia\.php\?p=taxdetails&id=(\d+)", link)
    rec[n]["col"] = {"matched": True, "usages_with_name": len(hits), "id": u["id"], "status": u.get("status"),
                     "authorship": u["name"].get("authorship"), "accepted_id": acc.get("id"),
                     "accepted_name": (acc.get("name") or {}).get("scientificName") if acc else n,
                     "family": fam, "link_host": urllib.parse.urlparse(link).hostname if link else None,
                     "link_aphia": int(m.group(1)) if m else None, "link_is_accepted": bool(u.get("link"))}

# ---------------------------------------------------------------- WoRMS
for i in range(0, len(names), 50):
    chunk = names[i:i + 50]
    qs = "&".join("scientificnames[]=" + Q(n) for n in chunk)
    d, err = js(f"worms_match_{i}", "https://www.marinespecies.org/rest/AphiaRecordsByMatchNames?marine_only=false&" + qs)
    for n, lst in zip(chunk, d or [[] for _ in chunk]):
        lst = lst or []
        ex = [r for r in lst if r.get("match_type") in ("exact", "exact_subgenus") and binomial(r.get("scientificname")) == n]
        if ex:
            r = sorted(ex, key=lambda r: r.get("status") != "accepted")[0]
            rec[n]["worms"] = {"matched": True, "AphiaID": r["AphiaID"], "status": r.get("status"), "valid_AphiaID": r.get("valid_AphiaID"),
                               "valid_name": r.get("valid_name"), "authority": r.get("authority"), "family": r.get("family"),
                               "isMarine": r.get("isMarine"), "exact_records": len(ex)}
        else:
            rec[n]["worms"] = {"matched": False, "other_match_types": sorted({r.get("match_type") for r in lst})}
for n in names:
    w = rec[n].get("worms", {})
    if not w.get("matched"):
        continue
    for typ in ("tsn", "ncbi"):
        b, err = try_get(f"worms_ext_{typ}_{w['AphiaID']}", f"https://www.marinespecies.org/rest/AphiaExternalIDByAphiaID/{w['AphiaID']}?type={typ}")
        if b is None:
            w[typ] = [] if err == "HTTP 204" else {"error": err}
        else:
            w[typ] = json.loads(b) if b.strip() else []

# ---------------------------------------------------------------- ITIS: names and the WoRMS-declared TSNs
def itis_q(name, q):
    d, err = js(name, "https://services.itis.gov/?wt=json&rows=1000&fl=tsn,nameWOInd,usage,acceptedTSN,rank&q=" + Q(q))
    return (d or {}).get("response", {}).get("docs", []), err

itis_by_name = collections.defaultdict(list)
for i in range(0, len(names), 25):
    chunk = names[i:i + 25]
    docs, err = itis_q(f"itis_names_{i}", "nameWOInd:(" + " OR ".join('"' + n + '"' for n in chunk) + ")")
    if err:
        out["members"]["itis"].setdefault("errors", []).append(err)
    for doc in docs:
        itis_by_name[doc["nameWOInd"]].append(doc)
for n in names:
    docs = itis_by_name.get(n, [])
    rec[n]["itis"] = {"matched": bool(docs), "tsns": [x["tsn"] for x in docs], "usage": [x.get("usage") for x in docs]}
worms_tsns = sorted({t for n in names for t in (rec[n].get("worms", {}).get("tsn") or []) if isinstance(t, str)})
itis_by_tsn = {}
for i in range(0, len(worms_tsns), 50):
    docs, err = itis_q(f"itis_tsn_{i}", "tsn:(" + " OR ".join(worms_tsns[i:i + 50]) + ")")
    for doc in docs:
        itis_by_tsn[doc["tsn"]] = doc

# ---------------------------------------------------------------- Plazi TreatmentBank (free-text treatments)
TN = re.compile(r"<taxonomicName\b([^>]*)>")
ATTR = re.compile(r'([A-Za-z][\w.-]*)="([^"]*)"')
plazi_docs_total = 0
licences = collections.Counter()
text_chars = []
for n in names:
    url = ("https://tb.plazi.org/GgServer/search?taxonomicName.isNomenclature=true&taxonomicName.exactMatch=true&resultFormat=xml"
           "&taxonomicName.taxonomicName=" + Q(n))
    b, err = try_get("plazi_" + n, url, timeout=120)
    if b is None:
        rec[n]["plazi"] = {"error": err}
        continue
    x = b.decode("utf-8", "replace")
    tot = re.search(r'totalResults"?=?"?(\d+)', x)
    docs = re.findall(r"<document\b(.*?)</document>", x, flags=re.S)
    ids = {"ID-CoL": set(), "ID-ENA": set(), "ID-GBIF-Taxon": set()}
    with_text = 0
    for doc in docs:
        head = dict(ATTR.findall(doc[:doc.find(">")]))
        licences[head.get("zenodo-license-document", "(none)")] += 1
        txt = visible(doc[doc.find(">") + 1:])
        text_chars.append(len(txt))
        with_text += len(txt) > 200
        for attrs in TN.findall(doc):
            a = dict(ATTR.findall(attrs))
            if f"{a.get('genus', '')} {a.get('species', '')}" == n and not a.get("subSpecies") and not a.get("variety"):
                for k in ids:
                    if a.get(k):
                        ids[k].add(a[k])
    plazi_docs_total += len(docs)
    rec[n]["plazi"] = {"matched": bool(docs), "treatments": int(tot.group(1)) if tot else len(docs), "documents_returned": len(docs),
                       "with_text_over_200_chars": with_text, **{k: sorted(v) for k, v in ids.items()}}

# ---------------------------------------------------------------- NCBI Taxonomy: name lookup and declared taxid checks
ncbi_ids = set()
for i in range(0, len(names), 50):
    term = " OR ".join(f'"{n}"[Scientific Name]' for n in names[i:i + 50])
    b = post(f"ncbi_esearch_{i}", "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
             {"db": "taxonomy", "term": term, "retmax": "500", "retmode": "json", "tool": "data-foundry-scout", "email": "data@mail.proviciency.com"})
    ncbi_ids |= set(json.loads(b)["esearchresult"]["idlist"])
declared_ncbi = {t for n in names for t in (rec[n].get("worms", {}).get("ncbi") or []) if isinstance(t, str)}
declared_ncbi |= {t for n in names for t in rec[n].get("plazi", {}).get("ID-ENA", [])}
ncbi = {}
out["members"]["ncbi_non_numeric_declared_ids"] = sorted(t for t in declared_ncbi if not t.isdigit())
allids = sorted((t for t in ncbi_ids | declared_ncbi if t.isdigit()), key=int)
for i in range(0, len(allids), 150):
    b = post(f"ncbi_esummary_{i}", "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi",
             {"db": "taxonomy", "id": ",".join(allids[i:i + 150]), "retmode": "json", "tool": "data-foundry-scout", "email": "data@mail.proviciency.com"})
    res = json.loads(b)["result"]
    for uid in res.get("uids", []):
        ncbi[uid] = {"name": res[uid].get("scientificname"), "rank": res[uid].get("rank"), "status": res[uid].get("status")}
ncbi_by_name = collections.defaultdict(list)
for uid, v in ncbi.items():
    if uid in ncbi_ids:
        ncbi_by_name[v["name"]].append(uid)
for n in names:
    rec[n]["ncbi"] = {"matched": bool(ncbi_by_name.get(n)), "taxids": ncbi_by_name.get(n, [])}

# ---------------------------------------------------------------- Plazi-declared GBIF checklist taxa -> backbone nubKey (capped)
gbif_taxon_checks = []
for n in names:
    for k in rec[n].get("plazi", {}).get("ID-GBIF-Taxon", [])[:2]:
        if len(gbif_taxon_checks) >= 40:
            break
        d, err = js(f"gbif_species_{k}", f"https://api.gbif.org/v1/species/{k}")
        g = rec[n].get("gbif", {})
        nub = (d or {}).get("nubKey")
        gbif_taxon_checks.append({"name": n, "plazi_gbif_taxon": k, "resolves": d is not None, "error": err, "nubKey": nub,
                                  "backbone_usageKey": g.get("usageKey"),
                                  "same": nub is not None and nub in (g.get("usageKey"), g.get("acceptedUsageKey"))})


# ---------------------------------------------------------------- Plazi stratum P: treatments seeded from Plazi's GBIF checklist datasets
# Plazi publishes one GBIF checklist dataset per processed article (publishingOrg 7ce8aef0-...); 12 datasets at seeded offsets,
# up to 4 species-rank treatments each, then the treatment XML from TreatmentBank and the identifiers it declares.
PLAZI_ORG = "7ce8aef0-9e92-11dc-8738-b8a03c50a862"
d, err = js("p_plazi_datasets_count", f"https://api.gbif.org/v1/dataset/search?publishingOrg={PLAZI_ORG}&type=CHECKLIST&limit=0")
p_total = (d or {}).get("count")
prng = random.Random(1219)
p_taxa = []
for off in sorted(prng.sample(range(0, min(p_total or 50000, 99000)), 12)):
    d, err = js(f"p_plazi_ds_{off}", f"https://api.gbif.org/v1/dataset/search?publishingOrg={PLAZI_ORG}&type=CHECKLIST&limit=1&offset={off}")
    for ds in (d or {}).get("results", []):
        sp, err = js(f"p_plazi_sp_{ds['key']}", f"https://api.gbif.org/v1/species/search?datasetKey={ds['key']}&rank=SPECIES&limit=4")
        for t in (sp or {}).get("results", []):
            if (t.get("taxonID") or "").endswith(".taxon"):
                p_taxa.append({"dataset": ds["key"], "doc": t["taxonID"][:-6], "name": t.get("canonicalName"), "gbif_checklist_key": t["key"], "nubKey": t.get("nubKey")})
p_rows = []
for t in p_taxa[:40]:
    b, err = try_get("p_plazi_xml_" + t["doc"], "https://tb.plazi.org/GgServer/xml/" + t["doc"], timeout=120)
    row = dict(t, fetched=b is not None, error=err)
    if b:
        x = b.decode("utf-8", "replace")
        head = dict(ATTR.findall(re.search(r"<document\b[^>]*>", x).group(0))) if re.search(r"<document\b[^>]*>", x) else {}
        nom = re.search(r'<subSubSection[^>]*type="nomenclature".*?</subSubSection>', x, flags=re.S)
        tns = [dict(ATTR.findall(a)) for a in TN.findall(nom.group(0) if nom else x)]
        tn = next((a for a in tns if a.get("rank") in ("species", "subSpecies", "variety")), tns[0] if tns else {})
        row.update({"text_chars": len(visible(x)), "licence": head.get("zenodo-license-document", "(none)"),
                    "tn_name": f"{tn.get('genus', '')} {tn.get('species', '')}".strip(), "tn_rank": tn.get("rank"), "tn_status": tn.get("status"),
                    "ID-CoL": tn.get("ID-CoL"), "ID-ENA": tn.get("ID-ENA"), "ID-GBIF-Taxon": tn.get("ID-GBIF-Taxon"),
                    "LSID": bool(tn.get("LSID")), "authority": bool(tn.get("authorityName") or tn.get("authority"))})
    p_rows.append(row)
for row in p_rows:
    if row.get("ID-CoL"):
        d, err = js("p_col_usage_" + row["ID-CoL"], CLB + "/nameusage/" + row["ID-CoL"])
        row["col_resolves"] = d is not None
        if d:
            row["col_name"] = (d.get("name") or {}).get("scientificName")
            row["col_status"] = d.get("status")
            row["col_accepted"] = ((d.get("accepted") or {}).get("name") or {}).get("scientificName")
    if row.get("name"):
        g, err = js("p_gbif_match_" + row["name"], "https://api.gbif.org/v1/species/match?verbose=false&name=" + Q(row["name"]))
        row["backbone_match"] = (g or {}).get("usageKey") if (g or {}).get("matchType") == "EXACT" else None
p_ena = sorted({r["ID-ENA"] for r in p_rows if (r.get("ID-ENA") or "").isdigit()}, key=int)
if p_ena:
    b = post("p_ncbi_esummary", "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi",
             {"db": "taxonomy", "id": ",".join(p_ena), "retmode": "json", "tool": "data-foundry-scout", "email": "data@mail.proviciency.com"})
    res = json.loads(b)["result"]
    for r in p_rows:
        if r.get("ID-ENA") in res:
            r["ncbi_name"] = res[r["ID-ENA"]].get("scientificname")
fx = [r for r in p_rows if r.get("fetched")]
out["joins"]["plazi_stratum"] = {
    "plazi_gbif_checklist_datasets": p_total, "treatments_seeded": len(p_taxa), "treatments_fetched": len(fx),
    "fetch_errors": dict(collections.Counter(r["error"] for r in p_rows if not r.get("fetched"))),
    "text_chars_total": sum(r["text_chars"] for r in fx), "text_chars_median": sorted(r["text_chars"] for r in fx)[len(fx) // 2] if fx else 0,
    "licences": dict(collections.Counter(r["licence"] for r in fx)),
    "nomenclature_name_equals_gbif_checklist_name": sum(1 for r in fx if r.get("tn_name") == r["name"]),
    "with_ID_CoL": sum(1 for r in fx if r.get("ID-CoL")),
    "ID_CoL_resolves": sum(1 for r in fx if r.get("col_resolves")),
    "ID_CoL_name_equals_treatment_name": sum(1 for r in fx if r.get("col_resolves") and r.get("col_name") == r.get("tn_name")),
    "ID_CoL_is_synonym_with_accepted": sum(1 for r in fx if r.get("col_resolves") and r.get("col_status") != "accepted"),
    "with_ID_ENA": sum(1 for r in fx if r.get("ID-ENA")),
    "ID_ENA_name_equals_treatment_name": sum(1 for r in fx if r.get("ncbi_name") and r.get("ncbi_name") == r.get("tn_name")),
    "with_ID_GBIF_Taxon": sum(1 for r in fx if r.get("ID-GBIF-Taxon")),
    "ID_GBIF_Taxon_equals_gbif_checklist_key": sum(1 for r in fx if r.get("ID-GBIF-Taxon") and r["ID-GBIF-Taxon"] == str(r["gbif_checklist_key"])),
    "gbif_nubKey_present": sum(1 for r in fx if r.get("nubKey")),
    "gbif_nubKey_equals_backbone_exact_match": sum(1 for r in fx if r.get("nubKey") and r.get("nubKey") == r.get("backbone_match")),
    "rows": p_rows,
}

# ---------------------------------------------------------------- summaries
def cnt(f, pool=names):
    return sum(1 for n in pool if f(rec[n]))

for s, pool in (("all", names), ("G", g_names), ("W", w_names)):
    out["members"].setdefault("coverage", {})[s] = {
        "names": len(pool),
        "gbif_exact": cnt(lambda r: r.get("gbif", {}).get("matched"), pool),
        "gbif_synonym": cnt(lambda r: r.get("gbif", {}).get("matched") and r["gbif"]["status"] in ("SYNONYM", "HETEROTYPIC_SYNONYM", "HOMOTYPIC_SYNONYM", "PROPARTE_SYNONYM"), pool),
        "col_exact": cnt(lambda r: r.get("col", {}).get("matched"), pool),
        "col_synonym": cnt(lambda r: r.get("col", {}).get("matched") and r["col"]["status"] != "accepted", pool),
        "worms_exact": cnt(lambda r: r.get("worms", {}).get("matched"), pool),
        "worms_unaccepted": cnt(lambda r: r.get("worms", {}).get("matched") and r["worms"]["status"] != "accepted", pool),
        "itis_name": cnt(lambda r: r.get("itis", {}).get("matched"), pool),
        "ncbi_name": cnt(lambda r: r.get("ncbi", {}).get("matched"), pool),
        "plazi_treatment": cnt(lambda r: r.get("plazi", {}).get("matched"), pool),
        "in_all_of_gbif_col": cnt(lambda r: r.get("gbif", {}).get("matched") and r.get("col", {}).get("matched"), pool),
    }
out["members"]["plazi"] = {"documents_returned": plazi_docs_total, "document_licences": dict(licences.most_common()),
                           "treatment_text_chars_total": sum(text_chars),
                           "treatment_text_chars_median": sorted(text_chars)[len(text_chars) // 2] if text_chars else 0}

# Join 1 (declared): WoRMS AphiaExternalID tsn -> ITIS TSN, checked by name and usage in ITIS.
wm = [n for n in names if rec[n].get("worms", {}).get("matched")]
j1 = [(n, t) for n in wm for t in (rec[n]["worms"].get("tsn") or []) if isinstance(t, str)]
out["joins"]["worms_tsn_to_itis"] = {
    "worms_matched": len(wm), "names_with_declared_tsn": len({n for n, _ in j1}), "declared_tsns": len(j1),
    "tsn_resolves_in_itis": sum(1 for _, t in j1 if t in itis_by_tsn),
    "itis_name_equals_worms_name": sum(1 for n, t in j1 if itis_by_tsn.get(t, {}).get("nameWOInd") == n),
    "itis_name_equals_worms_valid_name": sum(1 for n, t in j1 if itis_by_tsn.get(t, {}).get("nameWOInd") in (n, rec[n]["worms"].get("valid_name"))),
    "mismatches": [{"name": n, "tsn": t, "itis": itis_by_tsn.get(t, {}).get("nameWOInd"), "itis_usage": itis_by_tsn.get(t, {}).get("usage")}
                   for n, t in j1 if itis_by_tsn.get(t, {}).get("nameWOInd") != n][:15],
    "itis_found_by_name_but_no_worms_tsn": sum(1 for n in wm if rec[n]["itis"]["matched"] and not rec[n]["worms"].get("tsn")),
}
# Join 2 (declared): WoRMS AphiaExternalID ncbi -> NCBI taxid, checked by esummary scientific name.
j2 = [(n, t) for n in wm for t in (rec[n]["worms"].get("ncbi") or []) if isinstance(t, str)]
out["joins"]["worms_ncbi_to_ncbi"] = {
    "names_with_declared_ncbi": len({n for n, _ in j2}), "declared_taxids": len(j2),
    "taxid_resolves": sum(1 for _, t in j2 if t in ncbi),
    "ncbi_name_equals_worms_name": sum(1 for n, t in j2 if ncbi.get(t, {}).get("name") == n),
    "ncbi_name_equals_worms_valid_name": sum(1 for n, t in j2 if ncbi.get(t, {}).get("name") in (n, rec[n]["worms"].get("valid_name"))),
    "mismatches": [{"name": n, "taxid": t, "ncbi": ncbi.get(t, {}).get("name")} for n, t in j2 if ncbi.get(t, {}).get("name") != n][:15],
}
# Join 3 (declared): CoL usage link to a WoRMS taxdetails page -> WoRMS AphiaID of the same name.
cw = [n for n in names if rec[n].get("col", {}).get("link_aphia")]
out["joins"]["col_link_to_worms"] = {
    "col_matched": cnt(lambda r: r.get("col", {}).get("matched")),
    "col_usage_links_by_host": dict(collections.Counter(str(rec[n]["col"].get("link_host")) for n in names if rec[n].get("col", {}).get("matched"))),
    "col_with_worms_link": len(cw),
    "worms_also_matched": sum(1 for n in cw if rec[n].get("worms", {}).get("matched")),
    "link_aphia_equals_worms_aphia_or_valid": sum(1 for n in cw if rec[n].get("worms", {}).get("matched") and rec[n]["col"]["link_aphia"] in (rec[n]["worms"]["AphiaID"], rec[n]["worms"]["valid_AphiaID"])),
    "mismatches": [{"name": n, "col_link_aphia": rec[n]["col"]["link_aphia"], "worms": rec[n].get("worms", {}).get("AphiaID"), "worms_valid": rec[n].get("worms", {}).get("valid_AphiaID")}
                   for n in cw if rec[n].get("worms", {}).get("matched") and rec[n]["col"]["link_aphia"] not in (rec[n]["worms"]["AphiaID"], rec[n]["worms"]["valid_AphiaID"])][:15],
}
# Join 4 (candidate): GBIF backbone usage <-> CoL usage on identical canonical name; agreement on authorship, status and accepted name.
both = [n for n in names if rec[n].get("gbif", {}).get("matched") and rec[n].get("col", {}).get("matched")]
norm = lambda s: re.sub(r"[^a-z0-9]", "", (s or "").lower().replace("&", "et"))
def gb_auth(n):
    s = rec[n]["gbif"]["scientificName"] or ""
    return s[len(n):].strip()
def gb_syn(n):
    return rec[n]["gbif"]["status"] != "ACCEPTED"
out["joins"]["gbif_col_name"] = {
    "both_matched": len(both),
    "authorship_equal_normalised": sum(1 for n in both if norm(gb_auth(n)) == norm(rec[n]["col"]["authorship"])),
    "status_agree_accepted_vs_synonym": sum(1 for n in both if gb_syn(n) == (rec[n]["col"]["status"] != "accepted")),
    "accepted_name_agree": sum(1 for n in both if (rec[n]["gbif"]["accepted_species"] or n) == (rec[n]["col"]["accepted_name"] or n)),
    "family_agree": sum(1 for n in both if rec[n]["gbif"]["family"] and rec[n]["gbif"]["family"] == rec[n]["col"]["family"]),
    "col_names_with_more_than_one_usage": sum(1 for n in both if rec[n]["col"]["usages_with_name"] > 1),
}
# Join 5 (declared): Plazi treatment taxonomicName ID-CoL -> CoL usage id; ID-ENA -> NCBI taxid; ID-GBIF-Taxon -> backbone.
pz = [n for n in names if rec[n].get("plazi", {}).get("matched")]
pcol = [n for n in pz if rec[n]["plazi"]["ID-CoL"]]
pena = [n for n in pz if rec[n]["plazi"]["ID-ENA"]]
out["joins"]["plazi_ids"] = {
    "names_with_treatments": len(pz),
    "names_with_ID_CoL": len(pcol),
    "ID_CoL_includes_current_col_usage_or_accepted": sum(1 for n in pcol if rec[n].get("col", {}).get("matched") and ({rec[n]["col"]["id"], rec[n]["col"]["accepted_id"]} & set(rec[n]["plazi"]["ID-CoL"]))),
    "ID_CoL_col_not_matched_by_name": sum(1 for n in pcol if not rec[n].get("col", {}).get("matched")),
    "names_with_ID_ENA": len(pena),
    "ID_ENA_includes_ncbi_taxid_for_name": sum(1 for n in pena if set(rec[n]["plazi"]["ID-ENA"]) & set(rec[n]["ncbi"]["taxids"])),
    "ID_ENA_resolves_with_same_name": sum(1 for n in pena if any(ncbi.get(t, {}).get("name") == n for t in rec[n]["plazi"]["ID-ENA"])),
    "names_with_ID_GBIF_Taxon": sum(1 for n in pz if rec[n]["plazi"]["ID-GBIF-Taxon"]),
    "gbif_taxon_checks": len(gbif_taxon_checks),
    "gbif_taxon_nubKey_equals_backbone_match": sum(1 for c in gbif_taxon_checks if c["same"]),
    "gbif_taxon_examples": gbif_taxon_checks[:10],
    "col_mismatch_examples": [{"name": n, "plazi_ID_CoL": rec[n]["plazi"]["ID-CoL"], "col": rec[n].get("col", {}).get("id"), "col_accepted": rec[n].get("col", {}).get("accepted_id")}
                              for n in pcol if rec[n].get("col", {}).get("matched") and not ({rec[n]["col"]["id"], rec[n]["col"]["accepted_id"]} & set(rec[n]["plazi"]["ID-CoL"]))][:10],
}
# Synonym resolution agreement where at least one source calls the name a synonym.
syn = [n for n in names if (rec[n].get("gbif", {}).get("matched") and gb_syn(n)) or (rec[n].get("col", {}).get("matched") and rec[n]["col"]["status"] != "accepted")
       or (rec[n].get("worms", {}).get("matched") and rec[n]["worms"]["status"] != "accepted")]
syn_rows = [{
    "name": n, "gbif": rec[n].get("gbif", {}).get("matched") and [rec[n]["gbif"]["status"], rec[n]["gbif"]["accepted_species"]],
    "col": rec[n].get("col", {}).get("matched") and [rec[n]["col"]["status"], rec[n]["col"]["accepted_name"]],
    "worms": rec[n].get("worms", {}).get("matched") and [rec[n]["worms"]["status"], rec[n]["worms"]["valid_name"]]} for n in syn]
def acc_names(r):
    return {r[k][1] or r["name"] for k in ("gbif", "col", "worms") if r[k]}
multi = [r for r in syn_rows if sum(1 for k in ("gbif", "col", "worms") if r[k]) >= 2]
out["joins"]["synonym_resolution"] = {"names_unaccepted_somewhere": len(syn), "found_in_one_source_only": len(syn_rows) - len(multi),
                                      "found_in_two_or_more": len(multi), "same_accepted_name": sum(1 for r in multi if len(acc_names(r)) == 1),
                                      "different_accepted_name": [r for r in multi if len(acc_names(r)) > 1]}
# Pairs for hand check of the candidate GBIF <-> CoL join (seeded pick of 20 among both-matched names).
hc = random.Random(1219).sample(both, min(20, len(both)))
out["joins"]["gbif_col_handcheck_pairs"] = [{"name": n, "gbif": [rec[n]["gbif"]["usageKey"], rec[n]["gbif"]["scientificName"], rec[n]["gbif"]["status"], rec[n]["gbif"]["family"], rec[n]["gbif"]["accepted_species"]],
                                              "col": [rec[n]["col"]["id"], rec[n]["col"]["authorship"], rec[n]["col"]["status"], rec[n]["col"]["family"], rec[n]["col"]["accepted_name"], rec[n]["col"]["usages_with_name"]]} for n in hc]
out["members"]["plazi"]["errors"] = dict(collections.Counter(rec[n]["plazi"]["error"] for n in names if "error" in rec[n].get("plazi", {})))
KEEP = {"gbif": ("usageKey", "status", "acceptedUsageKey", "family"), "col": ("id", "status", "accepted_id", "link_aphia"),
        "worms": ("AphiaID", "status", "valid_AphiaID", "tsn", "ncbi"), "itis": ("tsns",), "ncbi": ("taxids",), "plazi": ("treatments", "ID-CoL", "ID-ENA")}
out["records"] = {n: [r["stratum"]] + [({k: r[m][k] for k in KEEP[m] if r[m].get(k) not in (None, [], "")} if r.get(m, {}).get("matched") else None) for m in KEEP]
                  for n, r in rec.items()}
out["records_columns"] = ["stratum"] + list(KEEP)
write(__file__, out)
