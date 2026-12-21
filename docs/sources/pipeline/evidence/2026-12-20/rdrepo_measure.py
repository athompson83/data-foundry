"""Round 44 (2026-12-20) scout: research-data-repositories (registries of research data repositories). Stdlib only.

Run from this directory: SCOUT_CACHE=<dir> python3 rdrepo_measure.py  -> rdrepo_measure.json

Members measured live:
  1. re3data.org API (KIT and Purdue): the full repository list (id, re3data DOI, name) and a seeded sample of
     per-repository XML records (subjects, content types, licences, access, PID systems, certificates, APIs,
     institution country and ROR, FAIRsharing DOI, free-text description).
  2. DataCite REST API /repositories (all pages) and /providers (all pages): repository accounts with their re3data
     DOI, OpenDOAR id, certificate, URL, and the provider's ROR id.
  3. CoreTrustSeal certified repositories: the public certificate list that amt.coretrustseal.org/certificates renders
     (the same GraphQL query and fields the public page uses; no login), plus a seeded sample of the assessment
     documents the list links (DataverseNL DOIs, CC-BY-4.0 PDFs) read as free text.
Status checks: FAIRsharing API, Sherpa OpenDOAR (web and API), ROAR, Wikidata API.
No personal names are copied out: assessment texts are measured by length and identifier citations only.
"""
import base64, html, json, os, random, re, statistics, sys, urllib.error, urllib.parse, urllib.request, zlib
from collections import Counter

import scoutlib
from scoutlib import get, try_get, write
import termslib

out = {"round": "2026-12-20", "dataset": "research-data-repositories"}
TODAY = "2026-12-20"


def med(n):
    return statistics.median(n) if n else None


def norm_doi(s):
    s = (s or "").strip().lower()
    s = re.sub(r"^(https?://)?(dx\.)?doi\.org/", "", s)
    return s or None


def host(u):
    if not u:
        return None
    h = urllib.parse.urlparse(u.strip() if "://" in u else "http://" + u.strip()).netloc.lower()
    h = h.split(":")[0]
    return h[4:] if h.startswith("www.") else h or None


def nname(s):
    return re.sub(r"[^a-z0-9]+", " ", html.unescape(s or "").lower()).strip()


def no_redirect_status(url):
    """HTTP status and Location of a GET without following redirects."""
    scoutlib.REQUESTS += 1

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None

    opener = urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(url, headers={"User-Agent": scoutlib.UA})
    try:
        with opener.open(req, timeout=60) as r:
            res = {"status": r.status}
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        res = {"status": e.code, "location": e.headers.get("Location"),
               "cloudflare_challenge": ("challenge" in body.lower() and "cloudflare" in body.lower())}
    except Exception as e:
        res = {"error": type(e).__name__}
    import time
    time.sleep(0.5)
    return res


def pdf_text(b):
    """Text of a ReportLab-style PDF (ASCII85/Flate content streams, Tj strings, WinAnsi). Stdlib only."""
    parts = []
    for m in re.finditer(rb"\d+ \d+ obj\s*<<((?:(?!endobj).)*?)>>\s*stream\r?\n(.*?)endstream", b, flags=re.S):
        d, s = m.group(1), m.group(2)
        if b"/Image" in d:
            continue
        try:
            if b"ASCII85Decode" in d:
                s = base64.a85decode(s.strip().rstrip(b">").rstrip(b"~"), adobe=False)
            if b"FlateDecode" in d:
                s = zlib.decompress(s)
        except Exception:
            continue
        if b"BT" not in s:
            continue
        for t in re.findall(rb"\(((?:\\.|[^\\)])*)\)\s*Tj", s):
            t = re.sub(rb"\\([0-7]{1,3})", lambda x: bytes([int(x.group(1), 8) & 255]), t)
            parts.append(re.sub(rb"\\(.)", rb"\1", t))
    return b" ".join(parts).decode("cp1252", "replace")


# ---------------------------------------------------------------- 1. re3data list
r3list = get("r3d_list.xml", "https://www.re3data.org/api/v1/repositories").decode("utf-8")
r3 = []
for blk in re.findall(r"<repository>(.*?)</repository>", r3list, flags=re.S):
    rid = re.search(r"<id>(.*?)</id>", blk)
    doi = re.search(r"<doi>(.*?)</doi>", blk)
    nm = re.search(r"<name>(.*?)</name>", blk, flags=re.S)
    r3.append({"id": rid.group(1).strip() if rid else None, "doi": norm_doi(doi.group(1)) if doi else None,
               "name": html.unescape(nm.group(1).strip()) if nm else None})
r3_by_id = {x["id"]: x for x in r3}
r3_by_doi = {x["doi"]: x for x in r3 if x["doi"]}
out["re3data_list"] = {
    "repositories": len(r3),
    "with_doi": sum(1 for x in r3 if x["doi"]),
    "doi_prefix": Counter(x["doi"].split("/")[0] for x in r3 if x["doi"]).most_common(3),
    "distinct_ids": len(r3_by_id),
}

# ---------------------------------------------------------------- 2. DataCite repositories and providers
dc = []
page = 1
while True:
    body = json.loads(get(f"dc_repos_{page}.json", f"https://api.datacite.org/repositories?page%5Bsize%5D=1000&page%5Bnumber%5D={page}"))
    dc += body["data"]
    if page >= body["meta"].get("totalPages", 1) or not body["data"]:
        break
    page += 1
prov = []
page = 1
while True:
    body = json.loads(get(f"dc_providers_{page}.json", f"https://api.datacite.org/providers?page%5Bsize%5D=1000&page%5Bnumber%5D={page}"))
    prov += body["data"]
    if page >= body["meta"].get("totalPages", 1) or not body["data"]:
        break
    page += 1
prov_ror = {p["id"]: (p["attributes"].get("rorId") or "").lower().replace("https://ror.org/", "") or None for p in prov}
A = lambda x: x["attributes"]
dc_r3 = [x for x in dc if A(x).get("re3data")]
out["datacite"] = {
    "repositories": len(dc),
    "client_type": Counter(A(x).get("clientType") for x in dc).most_common(),
    "active": sum(1 for x in dc if A(x).get("isActive")),
    "with_re3data": len(dc_r3),
    "with_opendoar": sum(1 for x in dc if A(x).get("opendoar")),
    "with_certificate": Counter(c for x in dc for c in (A(x).get("certificate") or [])).most_common(),
    "with_url": sum(1 for x in dc if A(x).get("url")),
    "with_subjects": sum(1 for x in dc if A(x).get("subjects")),
    "with_description": sum(1 for x in dc if A(x).get("description")),
    "repository_type": Counter(t for x in dc for t in (A(x).get("repositoryType") or [])).most_common(),
    "created_years": [min(A(x)["created"][:10] for x in dc), max(A(x)["created"][:10] for x in dc)],
    "updated_latest": max(A(x)["updated"][:10] for x in dc),
    "providers": len(prov),
    "providers_with_ror": sum(1 for v in prov_ror.values() if v),
}

# Join J1: DataCite repository re3data DOI = re3data list DOI (full population).
dc_r3_doi = {}
for x in dc_r3:
    d = norm_doi(A(x)["re3data"])
    dc_r3_doi.setdefault(d, []).append(x)
matched = [d for d in dc_r3_doi if d in r3_by_doi]
name_agree = sum(1 for d in matched if any(nname(A(x)["name"]) == nname(r3_by_doi[d]["name"]) for x in dc_r3_doi[d]))
out["join_datacite_re3data_doi"] = {
    "datacite_repositories_with_re3data": len(dc_r3),
    "distinct_re3data_dois_cited": len(dc_r3_doi),
    "resolve_to_re3data_list": len(matched),
    "unresolved_examples": sorted(d for d in dc_r3_doi if d not in r3_by_doi)[:10],
    "exact_normalised_name_agrees": name_agree,
    "re3data_entries_with_a_datacite_account": len(matched),
    "share_of_re3data_list": f"{len(matched)}/{len(r3)}",
}

# ---------------------------------------------------------------- 3. CoreTrustSeal certificate list
Q = '{ certificates { id certificateFileKey certificationRequest { validUntil pidUrl repository { name website institution { name city country } } } } }'
# The public page posts JSON; scoutlib.post sends a form, so a JSON POST is made here with the same headers and cache.
path = os.path.join(scoutlib.CACHE, "cts_certificates.json") if scoutlib.CACHE else None
if path and os.path.exists(path):
    cbody = open(path, "rb").read()
    scoutlib.REUSED.append("cts_certificates.json")
else:
    scoutlib.REQUESTS += 1
    req = urllib.request.Request("https://backend.amt.coretrustseal.org/graphql", data=json.dumps({"query": Q}).encode(),
                                 headers={"User-Agent": scoutlib.UA, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        cbody = r.read()
    import time
    time.sleep(0.5)
    if path:
        open(path, "wb").write(cbody)
import hashlib
scoutlib.FETCHED["cts_certificates.json"] = {"url": "https://backend.amt.coretrustseal.org/graphql", "graphql_query": Q,
                                            "bytes": len(cbody), "sha256": hashlib.sha256(cbody).hexdigest()}
certs = json.loads(cbody)["data"]["certificates"]
rows = []
for c in certs:
    cr = c["certificationRequest"]
    rp = cr["repository"]
    rows.append({"id": c["id"], "repository": rp["name"], "website": rp["website"], "country": rp["institution"]["country"],
                 "valid_until": cr["validUntil"], "pid": norm_doi(cr["pidUrl"])})
six_months_ago = "2026-06-20"
current = [r for r in rows if r["valid_until"] and r["valid_until"] >= TODAY]
listed_valid = [r for r in rows if r["valid_until"] and r["valid_until"] >= six_months_ago]
out["coretrustseal_list"] = {
    "certificates": len(rows),
    "distinct_repositories": len({nname(r["repository"]) for r in rows}),
    "valid_until_today_or_later": len(current),
    "shown_as_current_by_page_rule_(expired_less_than_6_months)": len(listed_valid),
    "valid_until_range": [min(r["valid_until"] for r in rows if r["valid_until"]), max(r["valid_until"] for r in rows if r["valid_until"])],
    "with_assessment_doi": sum(1 for r in rows if r["pid"]),
    "assessment_doi_prefix": Counter(r["pid"].split("/")[0] for r in rows if r["pid"]).most_common(3),
    "country_top": Counter(r["country"] for r in listed_valid).most_common(12),
    "with_website": sum(1 for r in rows if r["website"]),
}

# Join J3 (full population, candidate): CoreTrustSeal website host = DataCite repository URL host.
dc_by_host = {}
for x in dc:
    h = host(A(x).get("url"))
    if h:
        dc_by_host.setdefault(h, []).append(x)
cts_host = [(r, host(r["website"])) for r in listed_valid if r["website"]]
host_hits = [(r, dc_by_host[h]) for r, h in cts_host if h in dc_by_host]
out["join_cts_datacite_url_host"] = {
    "cts_current_with_website": len(cts_host),
    "host_matches_a_datacite_repository_url": len(host_hits),
    "examples": [{"cts": r["repository"], "datacite": [A(x)["name"] for x in xs][:2], "host": host(r["website"])} for r, xs in host_hits[:8]],
    "datacite_certificate_CoreTrustSeal_among_hits": sum(1 for _, xs in host_hits if any("CoreTrustSeal" in (A(x).get("certificate") or []) for x in xs)),
}

# ---------------------------------------------------------------- 3b. CoreTrustSeal assessment documents (free text)
random.seed(20261220)
dvn = [r for r in listed_valid if r["pid"] and r["pid"].startswith("10.34894/")]
sample = random.sample(dvn, min(25, len(dvn)))
docs = []
for r in sample:
    meta, err = try_get(f"dvn_{r['id']}.json", "https://dataverse.nl/api/datasets/:persistentId/?persistentId=doi:" + r["pid"])
    rec = {"cts_id": r["id"], "repository": r["repository"], "website": r["website"], "doi": r["pid"]}
    if err:
        rec["error"] = err
        docs.append(rec)
        continue
    try:
        v = json.loads(meta)["data"]["latestVersion"]
    except ValueError:
        # DataverseNL sometimes answers with an Anubis proof-of-work page ("Oh noes!"); it is recorded, not solved.
        rec["error"] = "bot challenge page (Anubis), not JSON" if b"within.website" in meta else "not JSON"
        docs.append(rec)
        continue
    rec["licence"] = (v.get("license") or {}).get("name")
    pdfs = [f["dataFile"] for f in v.get("files", []) if f["dataFile"].get("contentType") == "application/pdf"]
    rec["pdf_files"] = len(pdfs)
    if pdfs:
        body, err = try_get(f"dvn_{r['id']}.pdf", f"https://dataverse.nl/api/access/datafile/{pdfs[0]['id']}")
        if err:
            rec["pdf_error"] = err
        elif not body.startswith(b"%PDF"):
            rec["pdf_error"] = "bot challenge page (Anubis), not PDF" if b"within.website" in body else "not PDF"
        else:
            t = pdf_text(body)
            rec["pdf_bytes"] = len(body)
            rec["text_chars"] = len(t)
            rec["requirement_headings_R1_to_R16"] = len(set(re.findall(r"\bR(1[0-6]|[1-9])\.? ", t)))
            rec["reviewer_comment_blocks"] = t.count("Reviewer 1")
            rec["cited_r3d_ids"] = sorted(set(re.findall(r"r3d1\d{8}", t)))
            rec["cited_re3data_dois"] = sorted(set(d.lower() for d in re.findall(r"10\.17616/R3[A-Z0-9]+", t, flags=re.I)))
            rec["mentions_re3data"] = "re3data" in t.lower()
            rec["cites_fairsharing"] = bool(re.search(r"fairsharing", t, flags=re.I))
            rec["mentions_cc_licence"] = bool(re.search(r"CC[- ]?BY|CC0|Creative Commons", t))
    docs.append(rec)
read = [d for d in docs if d.get("text_chars")]
out["coretrustseal_assessments"] = {
    "sampled": len(sample),
    "of_current_with_dataversenl_doi": len(dvn),
    "dataset_licence": Counter(d.get("licence") for d in docs).most_common(),
    "pdf_text_extracted": len(read),
    "pdf_text_chars_median": med([d["text_chars"] for d in read]),
    "pdf_text_chars_total": sum(d["text_chars"] for d in read),
    "with_requirement_headings_ge_10": sum(1 for d in read if d["requirement_headings_R1_to_R16"] >= 10),
    "mention_re3data": sum(1 for d in read if d["mentions_re3data"]),
    "cite_an_r3d_id_or_re3data_doi": sum(1 for d in read if d["cited_r3d_ids"] or d["cited_re3data_dois"]),
    "cite_fairsharing": sum(1 for d in read if d["cites_fairsharing"]),
    "mention_cc_licence": sum(1 for d in read if d["mentions_cc_licence"]),
    "errors": [{k: d[k] for k in ("cts_id", "error", "pdf_error") if k in d} for d in docs if d.get("error") or d.get("pdf_error")],
}

# ---------------------------------------------------------------- 1b. re3data per-repository XML (seeded sample)
cited = sorted({i for d in read for i in d["cited_r3d_ids"]} |
               {r3_by_doi[x]["id"] for d in read for x in d["cited_re3data_dois"] if x in r3_by_doi})
random.seed(20261221)
rand_ids = random.sample(sorted(r3_by_id), 80)
random.seed(20261222)
dc_ids = random.sample(sorted(r3_by_doi[d]["id"] for d in matched), 40)
fetch_ids = sorted(set(rand_ids) | set(dc_ids) | set(cited))
recs = {}
for rid in fetch_ids:
    body, err = try_get(f"r3d_{rid}.xml", f"https://www.re3data.org/api/v1/repository/{rid}")
    if err:
        recs[rid] = {"error": err}
        continue
    x = body.decode("utf-8")
    g = lambda tag: [html.unescape(v.strip()) for v in re.findall(rf"<r3d:{tag}[^>]*>(.*?)</r3d:{tag}>", x, flags=re.S)]
    desc = g("description")
    recs[rid] = {
        "name": (g("repositoryName") or [None])[0],
        "url": (g("repositoryURL") or [None])[0],
        "identifiers": g("repositoryIdentifier"),
        "subjects": g("subject"),
        "content_types": g("contentType"),
        "data_access": g("dataAccessType"),
        "data_licence": g("dataLicenseName"),
        "pid_systems": g("pidSystem"),
        "certificates": g("certificate"),
        "apis": re.findall(r'<r3d:api apiType="([^"]*)"', x),
        "countries": g("institutionCountry"),
        "ror": sorted({v.split(":", 1)[1].lower() for v in g("institutionIdentifier") if v.upper().startswith("ROR:")}),
        "description_chars": len(desc[0]) if desc else 0,
        "last_update": (g("lastUpdate") or [None])[0],
        "upload_types": g("dataUploadType"),
    }
ok = {k: v for k, v in recs.items() if "error" not in v}
rnd = [ok[i] for i in rand_ids if i in ok]
EU = {"AUT", "BEL", "BGR", "HRV", "CYP", "CZE", "DNK", "EST", "FIN", "FRA", "DEU", "GRC", "HUN", "IRL", "ITA", "LVA", "LTU", "LUX",
      "MLT", "NLD", "POL", "PRT", "ROU", "SVK", "SVN", "ESP", "SWE", "GBR", "NOR", "CHE", "ISL", "EEC", "AAA"}


def cov(sel, f):
    return sum(1 for r in sel if f(r))


out["re3data_records"] = {
    "fetched": len(fetch_ids), "parsed": len(ok), "errors": sorted({v["error"] for v in recs.values() if "error" in v}),
    "random_sample": len(rnd),
    "random_sample_coverage": {
        "url": cov(rnd, lambda r: r["url"]),
        "fairsharing_doi_identifier": cov(rnd, lambda r: any(i.startswith("10.25504/FAIRsharing") for i in r["identifiers"])),
        "any_repository_identifier": cov(rnd, lambda r: r["identifiers"]),
        "subjects": cov(rnd, lambda r: r["subjects"]),
        "content_types": cov(rnd, lambda r: r["content_types"]),
        "data_access_type": cov(rnd, lambda r: r["data_access"]),
        "data_licence": cov(rnd, lambda r: r["data_licence"]),
        "pid_system_not_none": cov(rnd, lambda r: [p for p in r["pid_systems"] if p != "none"]),
        "certificate": cov(rnd, lambda r: r["certificates"]),
        "api": cov(rnd, lambda r: r["apis"]),
        "institution_country": cov(rnd, lambda r: r["countries"]),
        "institution_ror": cov(rnd, lambda r: r["ror"]),
        "description": cov(rnd, lambda r: r["description_chars"]),
    },
    "random_sample_description_chars_median": med([r["description_chars"] for r in rnd if r["description_chars"]]),
    "random_sample_last_update_range": [min(r["last_update"] for r in rnd if r["last_update"]), max(r["last_update"] for r in rnd if r["last_update"])],
    "certificates_all_parsed": Counter(c for r in ok.values() for c in r["certificates"]).most_common(),
    "pid_systems_all_parsed": Counter(p for r in ok.values() for p in r["pid_systems"]).most_common(),
    "data_access_all_parsed": Counter(a for r in ok.values() for a in r["data_access"]).most_common(),
    "data_licence_all_parsed": Counter(l for r in ok.values() for l in r["data_licence"]).most_common(10),
    "api_types_all_parsed": Counter(a for r in ok.values() for a in r["apis"]).most_common(10),
    "subject_schemes_top_all_parsed": Counter(s for r in ok.values() for s in r["subjects"]).most_common(8),
    # Target question proxy: open access + a CC licence + DOI PID + a European institution + a life-science subject.
    "agent_question_proxy_all_parsed": sum(1 for r in ok.values() if "open" in r["data_access"] and any(l.startswith("CC") for l in r["data_licence"])
                                           and "DOI" in r["pid_systems"] and set(r["countries"]) & EU
                                           and any(s.startswith("2") or "Life" in s or "Biology" in s for s in r["subjects"])),
}

# Join J2 (declared): CoreTrustSeal assessment cites an r3d id = re3data repository id.
j2 = []
for d in read:
    for i in sorted(set(d["cited_r3d_ids"]) | {r3_by_doi[x]["id"] for x in d["cited_re3data_dois"] if x in r3_by_doi}):
        r = ok.get(i)
        j2.append({"cts_id": d["cts_id"], "cts_repository": d["repository"], "cts_host": host(d["website"]), "r3d_id": i,
                   "in_re3data_list": i in r3_by_id, "r3d_name": (r or {}).get("name") or r3_by_id.get(i, {}).get("name"),
                   "r3d_host": host((r or {}).get("url")), "host_equal": bool(r and host(r.get("url")) == host(d["website"])),
                   "r3d_certificates": (r or {}).get("certificates")})
out["join_cts_assessment_r3d_id"] = {
    "assessments_read": len(read),
    "assessments_citing_an_r3d_id": len({x["cts_id"] for x in j2}),
    "distinct_assessment_r3d_pairs": len(j2),
    "resolve_to_re3data_list": sum(1 for x in j2 if x["in_re3data_list"]),
    "host_equal_after_resolution": sum(1 for x in j2 if x["host_equal"]),
    "re3data_record_lists_CoreTrustSeal": sum(1 for x in j2 if any("CoreTrustSeal" in c for c in (x["r3d_certificates"] or []))),
    "pairs": j2,
}

# Join J4 (declared): DataCite provider ROR id = a re3data institution ROR id, for DOI-matched repositories.
j4 = []
for d in matched:
    rid = r3_by_doi[d]["id"]
    if rid not in ok:
        continue
    for x in dc_r3_doi[d]:
        pr = prov_ror.get(x["relationships"]["provider"]["data"]["id"])
        j4.append({"r3d_id": rid, "datacite": x["id"], "provider_ror": pr, "r3d_rors": ok[rid]["ror"],
                   "ror_equal": bool(pr and pr in ok[rid]["ror"])})
out["join_datacite_provider_ror_re3data_ror"] = {
    "doi_matched_pairs_with_parsed_re3data_xml": len(j4),
    "both_sides_have_ror": sum(1 for x in j4 if x["provider_ror"] and x["r3d_rors"]),
    "provider_ror_in_re3data_institution_rors": sum(1 for x in j4 if x["ror_equal"]),
}
# J5 (candidate): CoreTrustSeal website host = re3data repositoryURL host, over the parsed re3data records.
r3_hosts = {}
for rid, r in ok.items():
    if host(r["url"]):
        r3_hosts.setdefault(host(r["url"]), []).append(rid)
j5 = [{"cts": r["repository"], "host": h, "r3d": r3_hosts[h]} for r, h in cts_host if h in r3_hosts]
out["join_cts_website_re3data_url_host"] = {"parsed_re3data_records": len(ok), "cts_current_hosts_found": len(j5), "pairs": j5[:20]}

# ---------------------------------------------------------------- 4. status of the gated / other members
out["status"] = {
    "fairsharing_api_records": no_redirect_status("https://api.fairsharing.org/fairsharing_records/"),
    "sherpa_opendoar_web": no_redirect_status("https://v2.sherpa.ac.uk/opendoar/"),
    "sherpa_api_retrieve_no_key": no_redirect_status("https://v2.sherpa.ac.uk/cgi/retrieve?item-type=repository&format=Json&limit=1"),
    "roar_home": no_redirect_status("https://roar.eprints.org/"),
    "wikidata_api_property_search": no_redirect_status("https://www.wikidata.org/w/api.php?action=wbsearchentities&search=re3data&type=property&language=en&format=json"),
}
roar, err = try_get("roar_home.html", "http://roar.eprints.org/")
out["roar_notice"] = ("storage controller failure" in roar.decode("utf-8", "replace")) if roar else err

# ---------------------------------------------------------------- 5. terms
out["terms"] = {
    "re3data_about": termslib.check("t_r3d_about", "https://www.re3data.org/about", [
        "re3data shares all of its metadata as open data without restriction using Creative Commons Zero",
        "The registry is managed and operated by the Karlsruhe Institute of Technology and Purdue University Libraries"]),
    "datacite_data_file_use_policy": termslib.check("t_dc_policy", "https://support.datacite.org/docs/datacite-data-file-use-policy", [
        "To the extent possible under law, DataCite e.V. has waived all copyright and related or neighboring rights to DataCite Data File.",
        "The DataCite Data File includes all DOIs and deposited metadata in our database."]),
    "datacite_website_terms": termslib.check("t_dc_web", "https://datacite.org/terms-and-conditions/", [
        "reproduce, duplicate, copy or otherwise exploit material on this website for a commercial purpose"]),
    "coretrustseal_home": termslib.check("t_cts_home", "https://www.coretrustseal.org/", [], keywords=("licen", "Creative Commons", "copyright")),
}
write(__file__, out)
