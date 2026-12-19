"""Round 43 (2026-12-19) scout: vessel-detentions (port state control detentions of ships). Stdlib only.

Run from this directory: SCOUT_CACHE=<dir> python3 vdet_measure.py  -> vdet_measure.json

Members measured live:
  1. Mediterranean MoU (EMSA THETIS-Med public portal): current detentions JSON and the public inspection search
     filtered to result DETAINED (the portal limits a search to 3 years, so three windows back to 2017-12-20),
     plus a seeded sample of inspection details (deficiencies, grounds for detention, detention end date, class).
  2. Caribbean MoU public detention list (all pages) and a seeded sample of its per-inspection deficiency pages.
  3. USCG PSIX web service (cgmix.uscg.mil/xml/PSIXData.asmx, SOAP): per-IMO vessel lookup, cases, operational
     controls ("IMO Related Detention") and deficiency narratives, for every Caribbean IMO and a seeded sample of
     Med MoU detained IMOs.
  4. UK MCA monthly GOV.UK detention notices (prose).
Status checks for the sources that blocked the scout before, and for new MoUs (Abuja, Riyadh, Vina del Mar).
No personal names are copied out: company names are counted only, deficiency narratives are measured by length.
"""
import hashlib, html, json, os, random, re, statistics, sys, time, urllib.error, urllib.parse, urllib.request
from collections import Counter

import scoutlib
from scoutlib import get, post, try_get, write
import termslib

out = {"round": "2026-12-19", "dataset": "vessel-detentions"}


def text(markup):
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", markup, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()


def imo_ok(s):
    """IMO ship number check digit (7 digits, weights 7..2 on the first six)."""
    if not re.fullmatch(r"\d{7}", s or "") or s.startswith("0"):
        return False
    return sum(int(s[i]) * (7 - i) for i in range(6)) % 10 == int(s[6])


def dmy(s):
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", s or "")
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None


def med(n):
    return statistics.median(n) if n else None


# ---------------------------------------------------------------- 1. Med MoU THETIS-Med
MED = "https://portal.emsa.europa.eu/o/portlet-thetismed-public/rest"
cur = json.loads(get("med_current", f"{MED}/detention/getCurrentDetentions.json"))["results"]
out["med_current"] = {
    "ships": len(cur),
    "detention_dates": [min(dmy(x["detentionDate"]) for x in cur), max(dmy(x["detentionDate"]) for x in cur)] if cur else None,
    "by_port_state": Counter(x["detentionPort"]["country"]["description"] for x in cur).most_common(),
    "imo_check_digit_valid": sum(imo_ok(x["imoNumber"]) for x in cur),
}
med_rows = []
windows = [("20/12/2023", "19/12/2026"), ("20/12/2020", "19/12/2023"), ("20/12/2017", "19/12/2020")]
out["med_windows"] = []
for a, b in windows:
    body = post(f"med_det_{a[-4:]}", f"{MED}/inspection/getPublicInspections.json",
                {"periodMin": a, "periodMax": b, "pscInspectionRegime": "1", "inspectionResults": "DETAINED",
                 "page": "1", "start": "0", "limit": "3000"})
    d = json.loads(body)
    rows = d["results"]
    for r in rows:
        r["_window"] = a
    med_rows += rows
    out["med_windows"].append({"from": a, "to": b, "total": d["total"], "returned": len(rows), "resume": d.get("resume")})
seen = set()
med_det = []
for r in med_rows:
    if r["id"] not in seen:
        seen.add(r["id"])
        med_det.append(r)
mdates = sorted(dmy(r["inspectionDate"]) for r in med_det)
out["med_detentions"] = {
    "inspections_with_detention": len(med_det),
    "distinct_imo": len({r["imoNumber"] for r in med_det}),
    "inspection_dates": [mdates[0], mdates[-1]] if mdates else None,
    "by_year": dict(sorted(Counter(d[:4] for d in mdates).items())),
    "by_port_state": Counter(r["memberStateDescription"] for r in med_det).most_common(),
    "by_flag_top": Counter(r["flag"]["description"] for r in med_det).most_common(10),
    "by_ship_type_top": Counter(r["shipTypeDescription"] for r in med_det).most_common(8),
    "imo_check_digit_valid": sum(imo_ok(r["imoNumber"]) for r in med_det),
    "with_deficiencies": sum(1 for r in med_det if r.get("ndeficiencies")),
    "deficiencies_total": sum(r.get("ndeficiencies") or 0 for r in med_det),
    "last_30_days": sum(1 for d in mdates if d >= "2026-11-19"),
}
rng = random.Random(20261219)
latest = sorted([r for r in med_det if r["_window"] == windows[0][0]], key=lambda r: r["id"])
sample = rng.sample(latest, min(25, len(latest)))
det_samples = []
for r in sample:
    body, err = try_get(f"med_detail_{r['id']}", f"{MED}/inspection/getInspectionDetail.json?inspectionId={r['id']}")
    if err:
        det_samples.append({"id": r["id"], "error": err})
        continue
    x = json.loads(body)["results"]
    dt = x.get("detention") or {}
    defs = x.get("deficiencies") or []
    cls = [(c.get("issuingAuthority") or {}).get("name") for c in (x.get("inspectionClassCertificates") or [])]
    ros = {((c.get("issuingAuthority") or {}).get("name")) for c in (x.get("inspectionStatutoryCertificates") or [])} - {None}
    det_samples.append({
        "id": r["id"], "imo": r["imoNumber"], "inspection_date": dmy(r["inspectionDate"]),
        "detention_date": "-".join(f"{v:02d}" if i else str(v) for i, v in enumerate(dt["detentionDate"])) if dt.get("detentionDate") else None,
        "detention_end": "-".join(f"{v:02d}" if i else str(v) for i, v in enumerate(dt["detentionEndDate"])) if dt.get("detentionEndDate") else None,
        "duration_days": dt.get("duration"), "detention_type": dt.get("detentionType"),
        "additional_information_chars": len(dt.get("additionalInformation") or ""),
        "deficiencies": len(defs), "grounds_for_detention": sum(1 for f in defs if f.get("groundForDetention")),
        "ro_related_grounds": sum(1 for f in defs if f.get("groundForDetention") and f.get("recognizedOrganizationRelated")),
        "deficiency_codes_coded": sum(1 for f in defs if (f.get("defectiveItem") or {}).get("code")),
        "class_certificates": len(x.get("inspectionClassCertificates") or []),
        "class_society_named": any(cls), "class_societies": sorted({c for c in cls if c}),
        "statutory_certificate_issuers": len(ros),
        "ism_company_present": bool((x.get("ismCompany") or {}).get("imoNumber")),
        "port": (x.get("port") or {}).get("name"),
    })
ok = [s for s in det_samples if "error" not in s]
out["med_detail_sample"] = {
    "n": len(det_samples), "fetched": len(ok),
    "with_detention_end_date": sum(1 for s in ok if s["detention_end"]),
    "with_ground_for_detention_coded": sum(1 for s in ok if s["grounds_for_detention"]),
    "grounds_for_detention_total": sum(s["grounds_for_detention"] for s in ok),
    "with_ro_related_ground": sum(1 for s in ok if s["ro_related_grounds"]),
    "with_class_certificate": sum(1 for s in ok if s["class_certificates"]),
    "with_class_society_named": sum(1 for s in ok if s["class_society_named"]),
    "with_additional_information_text": sum(1 for s in ok if s["additional_information_chars"]),
    "additional_information_chars": [s["additional_information_chars"] for s in ok if s["additional_information_chars"]],
    "with_ism_company_imo": sum(1 for s in ok if s["ism_company_present"]),
    "median_duration_days": med([s["duration_days"] for s in ok if s["duration_days"] is not None]),
    "records": det_samples,
}

# ---------------------------------------------------------------- 2. Caribbean MoU
CAR = "https://www.caribbeanmou.org/content/inspection-detention-data"
car_cur = get("car_current", CAR).decode("utf-8", "replace")
car_rows = []
page, last = 0, 0
while page <= last:
    s = get(f"car_det_p{page}", f"{CAR}?qt-inspection_detention=1&page={page}").decode("utf-8", "replace")
    last = max([last] + [int(p) for p in re.findall(r"qt-inspection_detention=1&amp;page=(\d+)", s)])
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", s, flags=re.S):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, flags=re.S)
        if len(tds) < 13:
            continue
        c = [text(x) for x in tds]
        link = re.search(r'href="/deficiency-data/(\d+)"', tr)
        car_rows.append({"inspection_id": c[0] or (link.group(1) if link else ""), "imo": c[1], "name": c[2], "flag": c[3],
                         "type": c[4], "gt": c[5], "detained": c[6], "released": c[7], "class": c[8], "place": c[9],
                         "authority": c[10], "deficiencies": c[11], "detainable": c[12],
                         "def_link": link.group(1) if link else None})
    page += 1


def car_date(s):
    m = re.match(r"(\d{2}) (\w{3}) (\d{4})", s or "")
    if not m:
        return None
    mon = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split().index(m.group(2)) + 1
    return f"{m.group(3)}-{mon:02d}-{m.group(1)}"


car_u = {}
for r in car_rows:
    k = (r["imo"], r["detained"], r["place"])
    car_u.setdefault(k, r)
car_det = [r for r in car_u.values() if r["name"] != "TEST"]
cdates = sorted(d for d in (car_date(r["detained"]) for r in car_det) if d)
out["car_current_rows"] = len([1 for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", car_cur, flags=re.S) if re.search(r"\b\d{7}\b", tr)])
out["car_detentions"] = {
    "pages": last + 1, "table_rows": len(car_rows), "distinct_detentions": len(car_det),
    "test_rows_dropped": sum(1 for r in car_u.values() if r["name"] == "TEST"),
    "detained_dates": [cdates[0], cdates[-1]] if cdates else None,
    "by_year": dict(sorted(Counter(d[:4] for d in cdates).items())),
    "with_release_date": sum(1 for r in car_det if car_date(r["released"])),
    "imo_check_digit_valid": sum(imo_ok(r["imo"]) for r in car_det),
    "distinct_valid_imo": len({r["imo"] for r in car_det if imo_ok(r["imo"])}),
    "class_named": sum(1 for r in car_det if r["class"] and r["class"] not in ("Unknown", "No class")),
    "by_authority": Counter(r["authority"] for r in car_det).most_common(),
    "with_deficiency_link": sum(1 for r in car_det if r["def_link"]),
}
links = sorted({r["def_link"] for r in car_det if r["def_link"]}, key=int)
car_def = []
for lid in random.Random(1219).sample(links, min(25, len(links))):
    body, err = try_get(f"car_def_{lid}", f"https://www.caribbeanmou.org/deficiency-data/{lid}")
    if err:
        car_def.append({"id": lid, "error": err})
        continue
    t = text(body.decode("utf-8", "replace"))
    i, j = t.find(lid), t.find("About The Memorandum")
    seg = t[i + len(lid):j] if i >= 0 and j > i else ""
    car_def.append({"id": lid, "codes": len(re.findall(r"\b\d{5}\b", seg)),
                    "grounds_phrase": bool(re.search(r"(?i)grounds? for detention", seg)), "chars": len(seg)})
okc = [c for c in car_def if "error" not in c]
out["car_deficiency_sample"] = {"n": len(car_def), "fetched": len(okc),
                                "with_codes": sum(1 for c in okc if c["codes"]),
                                "with_grounds_for_detention_text": sum(1 for c in okc if c["grounds_phrase"]),
                                "median_chars": med([c["chars"] for c in okc]), "records": car_def}

# ---------------------------------------------------------------- 3. UK MCA GOV.UK notices
res = json.loads(get("mca_search", "https://www.gov.uk/api/search.json?filter_organisations=maritime-and-coastguard-agency"
                     "&filter_format=press_release&count=1000&order=-public_timestamp&fields=title,link,public_timestamp"))["results"]
rel = [r for r in res if re.search(r"(?i)ships detained in the UK", r["title"])]
mca = []
for r in rel:
    d = json.loads(get("mca_" + r["link"].rsplit("/", 1)[-1][:80], "https://www.gov.uk/api/content" + r["link"]))
    t = text(d["details"].get("body", ""))
    for blk in re.split(r"Vessel Name:", t)[1:]:
        m = re.search(r"IMO(?: number)?:?\s*(\d{7})", blk)
        dm = re.search(r"Date and place of detention:\s*(\d{1,2} \w+ \d{4})\s*at\s*([A-Z][\w' -]+?)\s+Summary", blk)
        rl = re.search(r"released (?:on )?(\d{1,2} \w+ \d{4})", blk)
        mca.append({"release": r["link"].rsplit("/", 1)[-1], "imo": m.group(1) if m else None,
                    "name": blk.split(" GT:")[0].strip()[:60],
                    "detained": dm.group(1) if dm else None, "port": dm.group(2) if dm else None,
                    "released": rl.group(1) if rl else None,
                    "grounds_rows": len(re.findall(r"\b\d{5}\s*[–-]", blk)),
                    "class_named": bool(re.search(r"Classification society:\s*\S", blk)),
                    "prose_chars": len(blk)})
out["mca"] = {
    "press_releases_indexed": len(res), "detention_notices": len(rel),
    "newest": max((r["public_timestamp"][:10] for r in rel), default=None),
    "oldest": min((r["public_timestamp"][:10] for r in rel), default=None),
    "detentions_parsed": len(mca), "with_imo": sum(1 for x in mca if x["imo"]),
    "imo_check_digit_valid": sum(1 for x in mca if imo_ok(x["imo"])),
    "with_date_and_port": sum(1 for x in mca if x["detained"]), "with_release_date": sum(1 for x in mca if x["released"]),
    "with_deficiency_code_rows": sum(1 for x in mca if x["grounds_rows"]),
    "with_class_society": sum(1 for x in mca if x["class_named"]),
    "prose_chars_total": sum(x["prose_chars"] for x in mca), "median_prose_chars": med([x["prose_chars"] for x in mca]),
}

# ---------------------------------------------------------------- 4. USCG PSIX web service
PSIX = "https://cgmix.uscg.mil/xml/PSIXData.asmx"


def soap(name, op, **kw):
    path = os.path.join(scoutlib.CACHE, name) if scoutlib.CACHE else None
    if path and os.path.exists(path):
        body = open(path, "rb").read()
        scoutlib.REUSED.append(name)
    else:
        inner = "".join(f"<{k}>{v}</{k}>" for k, v in kw.items())
        env = ('<?xml version="1.0" encoding="utf-8"?><soap:Envelope xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
               'xmlns:xsd="http://www.w3.org/2001/XMLSchema" xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"><soap:Body>'
               f'<{op} xmlns="https://cgmix.uscg.mil">{inner}</{op}></soap:Body></soap:Envelope>')
        body = None
        for attempt in range(3):
            scoutlib.REQUESTS += 1
            try:
                req = urllib.request.Request(PSIX, data=env.encode(), headers={
                    "User-Agent": scoutlib.UA, "Content-Type": "text/xml; charset=utf-8", "SOAPAction": f'"https://cgmix.uscg.mil/{op}"'})
                with urllib.request.urlopen(req, timeout=90) as r:
                    body = r.read()
                break
            except (urllib.error.URLError, ConnectionError, TimeoutError):
                time.sleep(3)
        time.sleep(0.6)
        if body is None:
            return None
        if path:
            open(path, "wb").write(body)
    scoutlib.FETCHED[name] = {"url": PSIX, "soap_op": op, "params": kw, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}
    return html.unescape(body.decode("utf-8", "replace"))


def recs(xml, tag):
    return [dict(re.findall(r"<(\w+)>([^<]*)</\1>", x)) for x in re.findall(rf"<{tag}>(.*?)</{tag}>", xml or "", flags=re.S)]


car_imos = sorted({r["imo"] for r in car_det if imo_ok(r["imo"])})
med_imos_all = sorted({r["imoNumber"] for r in latest if imo_ok(r["imoNumber"])})
med_imos = sorted(random.Random(43).sample(med_imos_all, min(40, len(med_imos_all))))
psix = {}
for imo in sorted(set(car_imos) | set(med_imos)):
    sx = soap(f"psix_sum_{imo}", "getVesselSummaryXMLString", VesselID="", VesselName="", CallSign="", VIN=imo, HIN="",
              Flag="", Service="", BuildYear="")
    if sx is None:
        psix[imo] = {"error": "no response"}
        continue
    vs = [v for v in recs(sx, "VesselSummary") if v.get("Identification") == imo]
    entry = {"vessels": len(vs), "name": vs[0].get("VesselName") if vs else None, "flag": vs[0].get("CountryLookupName") if vs else None,
             "cases_since_2016": 0, "psc_exams": 0, "op_controls_checked": 0, "detentions": []}
    for v in vs[:1]:
        cx = soap(f"psix_cases_{v['VesselId']}", "getVesselCasesXMLString", VesselID=v["VesselId"],
                  MaxSearchDate="12/19/2026", MinSearchDate="01/01/2016")
        cs = recs(cx, "VesselCases")
        entry["cases_since_2016"] = len(cs)
        entry["psc_exams"] = sum(1 for c in cs if c.get("PortStateControlRelatedExamination") == "true")
        cand = [c for c in cs if c.get("StartDtTm", "") >= "2021-01-01" and c.get("TypeLookupName") == "Vessel Inspection"
                and c.get("PortStateControlRelatedExamination") == "true"]
        cand = sorted(cand, key=lambda c: c["StartDtTm"], reverse=True)[:6]
        for c in cand:
            ox = soap(f"psix_op_{c['ActivityId']}", "getOperationControlsXMLString", ActivityID=c["ActivityId"])
            entry["op_controls_checked"] += 1
            for o in recs(ox, "OpControlDocuments"):
                if o.get("TypeLookupName") == "IMO Related Detention":
                    entry["detentions"].append({"activity": c["ActivityId"], "port": c.get("USCGZonePort"),
                                                "imposed": o.get("ImposedDtTm", "")[:10], "removed": o.get("RemovedDtTm", "")[:10],
                                                "reason": o.get("ReasonLookupName"), "unit": o.get("UnitName")})
    psix[imo] = entry
# deficiency narratives for up to 12 USCG detentions
narr = []
for imo, e in sorted(psix.items()):
    for d in e.get("detentions", []):
        if len(narr) >= 12:
            break
        dx = soap(f"psix_def_{d['activity']}", "getVesselDeficienciesXMLString", ActivityNumber=d["activity"])
        ds = recs(dx, "VesselDeficiencies")
        narr.append({"imo": imo, "activity": d["activity"], "deficiencies": len(ds),
                     "description_chars": sum(len(x.get("Description", "")) for x in ds),
                     "resolution_chars": sum(len(x.get("ResolutionDescription", "")) for x in ds),
                     "with_convention_citation": sum(1 for x in ds if re.search(r"SOLAS|MARPOL|STCW|MLC|LOADLINES|ISM|COLREG|46 CFR|33 CFR", x.get("Description", ""))),
                     "systems": Counter(x.get("SystemLookupName") for x in ds).most_common(3)})


def psix_stats(imos):
    es = [psix[i] for i in imos if i in psix]
    return {"imos_queried": len(imos), "errors": sum(1 for e in es if "error" in e),
            "found_in_psix": sum(1 for e in es if e.get("vessels")),
            "with_psc_exam_since_2016": sum(1 for e in es if e.get("psc_exams")),
            "with_uscg_imo_related_detention_since_2021": sum(1 for e in es if e.get("detentions")),
            "uscg_detentions_found": sum(len(e.get("detentions", [])) for e in es),
            "op_controls_checked": sum(e.get("op_controls_checked", 0) for e in es)}


out["psix"] = {"caribbean_imos": psix_stats(car_imos), "med_sample_imos": psix_stats(med_imos),
               "med_sample_from": len(med_imos_all),
               "narrative_sample": {"n": len(narr), "deficiencies": sum(n["deficiencies"] for n in narr),
                                    "description_chars": sum(n["description_chars"] for n in narr),
                                    "median_description_chars_per_detention": med([n["description_chars"] for n in narr]),
                                    "with_convention_citation": sum(1 for n in narr if n["with_convention_citation"]),
                                    "records": narr},
               "detentions": {i: e["detentions"] for i, e in sorted(psix.items()) if e.get("detentions")},
               "name_flag": {i: [e.get("name"), e.get("flag")] for i, e in sorted(psix.items()) if e.get("vessels")}}

# ---------------------------------------------------------------- 5. Joins on IMO number (declared: names the ship)
med_by = {}
for r in med_det:
    med_by.setdefault(r["imoNumber"], []).append({"name": r["shipName"], "flag": r["flag"]["description"],
                                                 "type": r["shipTypeDescription"], "date": dmy(r["inspectionDate"]),
                                                 "port": r["memberStateDescription"] + " - " + r["portName"]})
car_by = {}
for r in car_det:
    if imo_ok(r["imo"]):
        car_by.setdefault(r["imo"], []).append({"name": r["name"], "flag": r["flag"], "type": r["type"],
                                               "date": car_date(r["detained"]), "port": r["place"] + ", " + r["authority"]})
mca_by = {}
for x in mca:
    if imo_ok(x["imo"]):
        mca_by.setdefault(x["imo"], []).append({"name": x["name"], "date": x["detained"], "port": x["port"]})
jo = {}
for a, A, b, B in [("med", med_by, "car", car_by), ("med", med_by, "mca", mca_by), ("car", car_by, "mca", mca_by)]:
    common = sorted(set(A) & set(B))
    jo[f"{a}_x_{b}"] = {"imos_a": len(A), "imos_b": len(B), "matched": len(common),
                        "pairs": {i: {a: A[i][:2], b: B[i][:2]} for i in common[:25]}}
for label, imos in [("car_x_uscg", car_imos), ("medsample_x_uscg", med_imos)]:
    hits = [i for i in imos if psix.get(i, {}).get("detentions")]
    jo[label] = {"imos": len(imos), "found_in_psix": sum(1 for i in imos if psix.get(i, {}).get("vessels")),
                 "with_uscg_detention": len(hits),
                 "pairs": {i: {"source": (car_by if label.startswith("car") else med_by)[i][:2],
                               "uscg": {"name_flag": [psix[i]["name"], psix[i]["flag"]], "detentions": psix[i]["detentions"][:3]}}
                           for i in hits[:25]}}
out["joins_imo"] = jo

# ---------------------------------------------------------------- 6. Terms
out["terms"] = {
    "govuk": termslib.check("terms_govuk", "https://www.gov.uk/help/terms-conditions",
                            ["You can reproduce content published on GOV.UK under the OGL as long as you follow the licence’s conditions."]),
    "emsa": termslib.check("terms_emsa", "https://www.emsa.europa.eu/disclaimer.html",
                           ["Reproduction is authorised, provided the source is acknowledged, save where otherwise stated."]),
    "usagov": termslib.check("terms_usagov", "https://www.usa.gov/government-copyright",
                             ["Government work is something created by a U.S. government officer or employee as part of their official duties.",
                              "You cannot use government materials in a way that implies endorsement by a government agency, official, or employee."]),
    "cmou_bulk": termslib.check("terms_cmou_bulk", "https://www.caribbeanmou.org/content/cmou-bulk-data-availability",
                                ["The CMOU holds no responsibility or liability for any inaccuracies or omissions resulting from errors or omissions in the data provided to or obtained from the system.",
                                 "Once an account is obtained for the Bulk Data Download webpage, the inspection results can be accessed."],
                                keywords=("copyright", "reproduc", "commercial")),
    "medmou_home": termslib.check("terms_medmou", "https://www.medmou.org/", [], keywords=("copyright", "reproduc", "terms", "disclaim")),
}

# ---------------------------------------------------------------- 7. Status of gated / new MoU sources
st = {}
for k, u in [("amsa_detained_ships", "https://www.amsa.gov.au/vessels-operators/port-state-control/detained-ships"),
             ("iomou", "https://www.iomou.org/"), ("bsmou", "https://www.bsmou.org/"),
             ("uscg_dco_psc_page", "https://www.dco.uscg.mil/Our-Organization/Assistant-Commandant-for-Prevention-Policy-CG-5P/Inspections-Compliance-CG-5PC-/Commercial-Vessel-Compliance/Foreign-Offshore-Compliance-Division/PortStateControl/"),
             ("vina_del_mar_ciala", "https://alvm.prefecturanaval.gob.ar/"), ("vina_del_mar_acuerdolatino", "https://www.acuerdolatino.int.ar/"),
             ("equasis", "https://www.equasis.org/EquasisWeb/public/HomePage")]:
    try:
        st[k] = scoutlib.status(u)
    except Exception as e:
        st[k] = type(e).__name__ + ": " + str(e)[:80]
ab = get("abuja_frame", "https://abuja.marinet.ru/public_det/")
abp = post("abuja_getinspections", "https://abuja.marinet.ru/public_det/?action=getinspections",
           {"from": "01.01.2026", "till": "19.12.2026", "auth": "", "held": ""})
st["abuja_detention_frame"] = {"page_bytes": len(ab), "loads_by": "POST ./?action=getinspections",
                               "post_body_bytes": len(abp), "listed_on": "https://abujamou.org/detention-list"}
ry = get("riyadh_detention_list", "https://riyadhmou.org/detention-list/").decode("utf-8", "replace")
st["riyadh_detention_list"] = {"bytes": len(ry), "table_rows": len(re.findall(r"<tr", ry)),
                               "hcaptcha_script": "hcaptcha.com/1/api.js" in ry}
out["status"] = st

write(__file__, out)
