#!/usr/bin/env python3
"""Round 38 (2026-12-03): broadcast stations. The FCC's current AM, FM and TV query lists (call sign, facility id,
service, status, community, country), Innovation, Science and Economic Development Canada's broadcast authorizations
(TAFL broadcast extract, Open Government Licence - Canada), and FCC broadcast documents published in the Federal Register
(free text that cites facility ids and call signs, read from govinfo). Also records the state of the CRTC, Ofcom, ACMA
and ISED baserad sources. Writes bcst_measure.json. Stdlib only.

No personal data is written: licensee names are read only to count them (some licensees are individuals), and the
ISED station comment memos are not read (they carry staff names and are not under the open licence).
"""
import collections, csv, io, json, os, random, re, sys, time, urllib.error, urllib.parse, urllib.request, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as s
from termslib import check

out = {"run_date": "2026-12-03"}


def probe(url):
    """GET without raising: status, bytes, and whether the body is a Cloudflare managed challenge."""
    s.REQUESTS += 1
    req = urllib.request.Request(url, headers={"User-Agent": s.UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            code, body = r.status, r.read()
    except urllib.error.HTTPError as e:
        code, body = e.code, e.read()
    except Exception as e:  # a connect failure is recorded, not hidden
        return {"url": url, "error": type(e).__name__}
    time.sleep(0.5)
    return {"url": url, "http_status": code, "bytes": len(body),
            "cloudflare_challenge": b"Just a moment" in body or b"_cf_chl" in body}


def fcc_get(name, url):
    """s.get() for transition.fcc.gov, whose edge answers HTTP 403 unless the request carries Accept and Accept-Language."""
    import hashlib
    path = os.path.join(s.CACHE, name) if s.CACHE else None
    if path and os.path.exists(path):
        body = open(path, "rb").read()
        s.REUSED.append(name)
    else:
        s.REQUESTS += 1
        req = urllib.request.Request(url, headers={"User-Agent": s.UA, "Accept": "text/html,*/*", "Accept-Language": "en"})
        with urllib.request.urlopen(req, timeout=300) as r:
            body = r.read()
        time.sleep(0.5)
        if path:
            open(path, "wb").write(body)
    s.FETCHED[name] = {"url": url, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}
    return body


# 1. FCC current query lists (pipe-delimited text; one row per facility record)
fcc = {}
for svc in ("fmq", "amq", "tvq"):
    body = fcc_get(f"fcc_{svc}.txt", f"https://transition.fcc.gov/fcc-bin/{svc}?list=4&size=9").decode("latin-1")
    rows = [ln.split("|") for ln in body.splitlines() if ln.startswith("|")]
    fcc[svc] = [{"call": r[1].strip(), "freq": r[2].strip(), "service": r[3].strip(), "status": r[9].strip(), "city": r[10].strip(),
                 "state": r[11].strip(), "country": r[12].strip(), "facility_id": r[18].strip(), "licensee_present": r[27].strip() not in ("", "-")}
                for r in rows]
allfcc = [r for v in fcc.values() for r in v]
us = [r for r in allfcc if r["country"] == "US"]
out["fcc_query_lists"] = {
    svc: {"rows": len(v), "by_country": dict(collections.Counter(r["country"] for r in v).most_common(6)),
          "by_status": dict(collections.Counter(r["status"] for r in v).most_common(8)),
          "us_licensed_rows": sum(1 for r in v if r["country"] == "US" and r["status"] == "LIC"),
          "distinct_facility_ids": len({r["facility_id"] for r in v if r["facility_id"].isdigit()})}
    for svc, v in fcc.items()}
out["fcc_query_lists"]["us_distinct_facility_ids"] = len({r["facility_id"] for r in us if r["facility_id"].isdigit()})
out["fcc_query_lists"]["us_distinct_call_signs"] = len({r["call"] for r in us if r["call"] not in ("NEW", "")})
out["fcc_query_lists"]["us_rows_with_licensee"] = sum(r["licensee_present"] for r in us)
fac = collections.defaultdict(list)
for r in us:
    if r["facility_id"].isdigit():
        fac[r["facility_id"]].append(r)
cdbs = (fcc_get("fcc_cdbs_facility.zip", "https://transition.fcc.gov/Bureaus/MB/Databases/cdbs/facility.zip"), None)
if cdbs[0]:
    zf = zipfile.ZipFile(io.BytesIO(cdbs[0]))
    info = zf.getinfo("facility.dat")
    out["fcc_cdbs_facility_dat"] = {"bytes_zip": len(cdbs[0]), "member_date": "%04d-%02d-%02d" % info.date_time[:3],
                                    "rows": zf.read("facility.dat").count(b"\n")}

# 2. ISED TAFL broadcast extract (open.canada.ca package 508040d7, OGL - Canada)
pkg = json.loads(s.get("ised_sms_package.json", "https://open.canada.ca/data/api/3/action/package_show?id=508040d7-6fa9-46e4-afbc-aa61f3ca317e"))["result"]
tz = zipfile.ZipFile(io.BytesIO(s.get("ised_tafl_broadcast.zip", "https://www.ic.gc.ca/engineering/SMS_TAFL_Files/TAFL_Broadcast-LTAF_RadioDiff.zip")))
tname = [n for n in tz.namelist() if n.lower().endswith(".csv")][0]
trows = list(csv.reader(io.StringIO(tz.read(tname).decode("utf-8-sig"))))
CALL = re.compile(r"^[CV][A-Z0-9]{2,3}(-[A-Z0-9]+)*$")
call_col = collections.Counter(i for r in trows for i, v in enumerate(r) if CALL.match(v)).most_common(1)[0][0]
tafl = [{"call": r[call_col], "freq": r[1], "city": r[31], "prov": r[39], "auth": r[47], "date": r[52], "licensee_present": bool(r[54].strip())}
        for r in trows if len(r) > 54]
out["ised_tafl_broadcast"] = {
    "package": {"license_id": pkg.get("license_id"), "metadata_modified": pkg.get("metadata_modified"),
                "lists_broadcast_extract": any("TAFL_Broadcast" in r["url"] for r in pkg["resources"])},
    "file": tname, "rows": len(trows), "call_sign_column": call_col, "distinct_call_signs": len({t["call"] for t in tafl}),
    "distinct_authorization_numbers": len({t["auth"] for t in tafl}), "rows_with_licensee": sum(t["licensee_present"] for t in tafl),
    "date_column_52_max": max(t["date"] for t in tafl if t["date"]), "date_column_52_after_run_date": sum(1 for t in tafl if t["date"] > out["run_date"]),
    "date_column_52_in_2026_up_to_run_date": sum(1 for t in tafl if t["date"].startswith("2026") and t["date"] <= out["run_date"]),
    "by_province": dict(collections.Counter(t["prov"] for t in tafl).most_common(13)),
    "by_call_suffix": dict(collections.Counter((t["call"].split("-") + [""])[1][:2] or "AM/none" for t in tafl).most_common(8))}

# 3. Join A (declared): ISED call sign (Canadian station) against the FCC list's Canadian rows, frequency compared
def fnum(x):
    """Frequency in MHz: ISED writes AM in MHz (1.34), the FCC in kHz ("1340  kHz")."""
    m = re.match(r"\s*([0-9.]+)\s*(kHz|MHz)?", x or "")
    if not m:
        return None
    v = float(m.group(1)) / (1000 if m.group(2) == "kHz" else 1)
    return round(v, 3)

fcc_ca = collections.defaultdict(list)
for r in allfcc:
    if r["country"] == "CA":
        fcc_ca[r["call"]].append(r)
tcalls = sorted({t["call"] for t in tafl})
hit = [c for c in tcalls if c in fcc_ca]
tafl_by_call = collections.defaultdict(list)
for t in tafl:
    tafl_by_call[t["call"]].append(t)
freq_equal = [c for c in hit if any(fnum(t["freq"]) == fnum(f["freq"]) for t in tafl_by_call[c] for f in fcc_ca[c])]
out["join_call_sign_ised_fcc"] = {"ised_distinct_call_signs": len(tcalls), "found_in_fcc_canadian_rows": len(hit),
                                  "with_equal_frequency": len(freq_equal), "fcc_canadian_distinct_call_signs": len(fcc_ca)}
norm = lambda x: re.sub(r"[^A-Z]", "", (x or "").upper().replace("SAINT", "ST").replace("SAINTE", "STE"))
random.seed(20261203)
hand_a = []
for c in random.sample(hit, 20):
    t, f = tafl_by_call[c][0], fcc_ca[c][0]
    hand_a.append({"call_sign": c, "ised_freq": t["freq"], "fcc_freq": f["freq"], "ised_city": t["city"], "fcc_city": f["city"],
                   "ised_prov": t["prov"], "fcc_prov": f["state"], "fcc_facility_id": f["facility_id"],
                   "same_station": fnum(t["freq"]) == fnum(f["freq"]) and t["prov"] == f["state"] and
                   (norm(t["city"])[:5] == norm(f["city"])[:5])})

# 4. Federal Register documents of the FCC that cite a facility id (free text; full text read from govinfo)
API = "https://www.federalregister.gov/api/v1/documents.json"
docs = []
for page in (1, 2, 3):
    q = urllib.parse.urlencode([("per_page", "100"), ("page", str(page)), ("order", "newest"), ("conditions[agencies][]", "federal-communications-commission"),
                                ("conditions[term]", '"Facility ID"')] + [("fields[]", f) for f in ("document_number", "publication_date", "type", "title")])
    d = json.loads(s.get(f"fr_fcc_facilityid_p{page}.json", f"{API}?{q}"))
    docs += d["results"]
    if page >= (d.get("total_pages") or 1):
        break
out["fr_fcc_documents"] = {"api_count": d["count"], "read": len(docs), "by_type": dict(collections.Counter(x["type"] for x in docs)),
                           "newest": max(x["publication_date"] for x in docs), "oldest": min(x["publication_date"] for x in docs),
                           "by_year": dict(sorted(collections.Counter(x["publication_date"][:4] for x in docs).items()))}
FID = re.compile(r"Facility\s+(?:ID|Identification)\s*(?:No\.|Number|Nos\.|#)?\s*:?\s*(\d{1,7})", re.I)
CS = re.compile(r"\b([KW][A-Z]{2,3}(?:-(?:FM|TV|LP|LD|CD|DT|AM|D))?)\b")
cites, texts, failed = [], {}, []
for x in docs:
    pd = x["publication_date"]
    body, err = s.try_get(f"govinfo_{x['document_number']}.htm", f"https://www.govinfo.gov/content/pkg/FR-{pd}/html/{x['document_number']}.htm")
    if err:
        failed.append([x["document_number"], err])
        continue
    import html as _h
    t = re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", body.decode("utf-8", "replace"))))
    texts[x["document_number"]] = t
    for m in FID.finditer(t):
        cites.append({"doc": x["document_number"], "fid": m.group(1), "ctx": t[max(0, m.start() - 120): m.end() + 120]})
res = [c for c in cites if c["fid"] in fac]
out["fr_fcc_documents"].update({"full_text_read": len(texts), "full_text_failed": failed[:10], "full_text_failed_count": len(failed),
                                "characters": sum(len(t) for t in texts.values()),
                                "documents_citing_a_facility_id": len({c["doc"] for c in cites}), "facility_id_citations": len(cites),
                                "distinct_facility_ids_cited": len({c["fid"] for c in cites}),
                                "documents_citing_a_call_sign": sum(1 for t in texts.values() if CS.search(t))})
out["join_facility_id_fr_fcc"] = {"citations": len(cites), "resolve_to_current_us_fcc_row": len(res),
                                  "distinct_cited": len({c["fid"] for c in cites}), "distinct_resolved": len({c["fid"] for c in res})}
hand_b = []
pool = sorted({(c["doc"], c["fid"]): c for c in res}.values(), key=lambda c: (c["doc"], c["fid"]))
for c in random.sample(pool, min(20, len(pool))):
    rows = fac[c["fid"]]
    calls = {r["call"].split("-")[0] for r in rows if r["call"] != "NEW"}
    cities = {r["city"].upper() for r in rows}
    ctx_u = c["ctx"].upper()
    hand_b.append({"document_number": c["doc"], "facility_id": c["fid"], "fcc_call_signs": sorted({r["call"] for r in rows}),
                   "fcc_community": sorted(cities)[:2], "fcc_state": sorted({r["state"] for r in rows}),
                   "sentence_names_fcc_call_sign": any(cl and cl in ctx_u for cl in calls),
                   "sentence_names_fcc_community": any(ci and ci in ctx_u for ci in cities),
                   "context": c["ctx"]})
READ = {"169030": (False, "the notice puts Facility ID 169030 at Great Falls, MT (channel 21); the window matched Billings, the community of the "
                         "next facility it names (169028); the FCC row for 169030 is KBGS-TV Billings, so the community differs: not confirmed")}
for h in hand_b:
    states = {r["state"] for r in fac[h["facility_id"]]}
    h["sentence_names_fcc_state"] = any(re.search(rf", {st}\b", h["context"]) for st in states)
    # Facility ids are permanent while call signs and communities change (most of these notices move a station's
    # community of licence), so the same station is confirmed by the call sign or the community; a state alone is
    # recorded as consistent, not confirmed.
    h["same_station"] = h["sentence_names_fcc_call_sign"] or h["sentence_names_fcc_community"]
    # Read by hand on 2026-12-03: the rule's window can reach a neighbouring station's community.
    if h["facility_id"] in READ:
        h["same_station"], h["read_note"] = READ[h["facility_id"]]

# 5. Other publishers: state of access
out["other_sources"] = {
    "crtc_decision_page": probe("https://crtc.gc.ca/eng/archive/2025/2025-1.htm"),
    "ofcom_licence_page": probe("https://www.ofcom.org.uk/tv-radio-and-on-demand/broadcast-codes/tv-radio-licences"),
    "acma_register": probe("https://www.acma.gov.au/register-radiocommunications-licences"),
    "fcc_website_policies": probe("https://www.fcc.gov/about-fcc/website-policies-notices"),
    "ised_baserad_page": probe("https://ised-isde.canada.ca/site/spectrum-management-system/en/broadcasting-services/download-broadcasting-data-files"),
}
out["terms"] = {
    "ogl_canada": check("ogl_canada.html", "https://open.canada.ca/en/open-government-licence-canada", [
        "You are free to: Copy, modify, publish, translate, adapt, distribute or otherwise use the Information in any medium, mode or format for any lawful purpose.",
        "Contains information licensed under the Open Government Licence – Canada"]),
    "ised_site_terms": check("ised_terms.html", "https://ised-isde.canada.ca/site/ised/en/terms-and-conditions", [
        "Unless otherwise specified, you may not reproduce materials on this site, in whole or in part, for the purposes of commercial redistribution without prior written permission from Innovation, Science and Economic Development Canada."]),
    "govinfo_policies": check("govinfo_policies.html", "https://www.govinfo.gov/about/policies", [
        "Copyright protection under this title is not available for any work of the United States Government"]),
}
json.dump({"call_sign_ised_fcc": {"checked": len(hand_a), "correct": sum(h["same_station"] for h in hand_a), "pairs": hand_a},
           "facility_id_fr_fcc": {"checked": len(hand_b), "correct": sum(h["same_station"] for h in hand_b),
                                  "state_consistent_only": sum(1 for h in hand_b if not h["same_station"] and h["sentence_names_fcc_state"]),
                                  "rule": "the 120 characters either side of the cited id name the FCC row's call sign (base, without suffix) or community",
                                  "pairs": hand_b}},
          open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "bcst_handcheck.json"), "w"), indent=1, ensure_ascii=False)
out["handcheck"] = {"call_sign_ised_fcc": f"{sum(h['same_station'] for h in hand_a)}/{len(hand_a)}",
                    "facility_id_fr_fcc": f"{sum(h['same_station'] for h in hand_b)}/{len(hand_b)}"}
s.write(__file__, out)
