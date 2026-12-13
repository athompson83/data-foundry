#!/usr/bin/env python3
"""Round 39 (2026-12-05): space-objects (one catalogued artificial space object). Writes satcat_measure.json. Stdlib only.

Sources measured live:
  CelesTrak SATCAT CSV (structured; NORAD catalog number and international designator per object) and its usage policy.
  GCAT satcat.tsv (Jonathan McDowell; CC-BY; structured) and its licence page.
  NASA NSSDCA Master Catalog spacecraft pages (free-text descriptions keyed by the NSSDCA/COSPAR ID, with the NORAD
    number among the alternate names): a seeded sample of CelesTrak payloads, 40 launched before 2000 and 40 from 2000.
  UNOOSA Online Index of Objects Launched into Outer Space (JSON search behind the index page; three pages) and one
    registration document; the UNOOSA terms of use.
  Space-Track and ESA DISCOSweb: reachability only (both need an account).
Joins: COSPAR international designator (CelesTrak OBJECT_ID = NSSDCA id = GCAT Piece = UNOOSA designator) and the
  NORAD catalog number (CelesTrak NORAD_CAT_ID = GCAT Satcat = an alternate name on the NSSDCA page).
"""
import collections, csv, html, io, json, os, random, re, sys, urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as s
from termslib import check, visible

out = {"run_date": "2026-12-05"}
RETRIED = []


def getr(name, url, tries=4):
    """s.get with retries: celestrak.org reset the connection on some requests on 2026-12-05."""
    import time
    for i in range(tries):
        try:
            return s.get(name, url)
        except Exception as e:
            if i == tries - 1:
                raise
            RETRIED.append({"name": name, "error": type(e).__name__})
            time.sleep(15 * (i + 1))



out["terms"] = {
    "celestrak_usage_policy": check("celestrak_usage.html", "https://celestrak.org/usage-policy.php",
                                    ["M2M (machine-to-machine) software should immediately stop querying when it receives any non-HTTP 200 responses and report the results to a human for investigation."],
                                    ["licen", "redistribut", "copyright", "commercial"]),
    "gcat_licence": check("gcat_home.html", "https://planet4589.org/space/gcat/", ["GCAT is released under the Creative Commons CC-BY licence."]),
    "us_government_works": check("usa_gov_copyright.html", "https://www.usa.gov/government-copyright",
                                 ["Government work is something created by a U.S. government officer or employee as part of their official duties."]),
    "unoosa_terms": check("unoosa_terms.html", "https://www.unoosa.org/oosa/en/aboutus/terms-of-use.html",
                          ["The United Nations grants permission to Users to visit the Site and to download and copy the information, documents and materials (collectively, \"Materials\") from the Site for the User's personal, non-commercial use, without any right to resell or redistribute them or to compile or create derivative works therefrom"]),
}

# ---------------- CelesTrak SATCAT ----------------
# On 2026-12-05 every request to https://celestrak.org/pub/satcat.csv (two script runs, four attempts each, and one
# curl) and to /satcat/records.php ended in "Connection reset by peer" during the TLS handshake from this egress, while
# /usage-policy.php answered 200. The usage policy asks M2M clients to stop on any non-200 answer, so this script does not
# request the SATCAT again; the GCAT-CelesTrak join measured on 2026-10-19 stands.
out["celestrak_satcat"] = {"status_2026_12_05": "connection reset by peer on /pub/satcat.csv and /satcat/records.php; /usage-policy.php 200",
                           "not_requested_this_run": True}

# ---------------- GCAT satcat (hub of this measurement) ----------------
gtxt = s.get("gcat_satcat.tsv", "https://planet4589.org/space/gcat/tsv/cat/satcat.tsv").decode("utf-8", "replace").splitlines()
head = gtxt[0].lstrip("#").split("\t")
grows = [dict(zip([h.strip() for h in head], l.split("\t"))) for l in gtxt[1:] if l and not l.startswith("#")]
for r in grows:
    for k in r:
        r[k] = r[k].strip()
MON = {m: i + 1 for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())}


def gdate(v):
    m = re.match(r"(\d{4})\s+(\w{3})\s+(\d{1,2})", v or "")
    return f"{m.group(1)}-{MON.get(m.group(2), 0):02d}-{int(m.group(3)):02d}" if m and m.group(2) in MON else None


gnorad = {r["Satcat"]: r for r in grows if r.get("Satcat", "").isdigit()}
gpiece = {r["Piece"]: r for r in grows if re.fullmatch(r"\d{4}-\d{3}[A-Z]+", r.get("Piece", ""))}
ldates = sorted(d for d in (gdate(r.get("LDate")) for r in grows) if d)
out["gcat_satcat"] = {"rows": len(grows), "with_norad": len(gnorad), "with_cospar_piece": len(gpiece), "columns": [h.strip() for h in head],
                      "type_first_letter": collections.Counter((r.get("Type") or "?")[:1] for r in grows).most_common(),
                      "launch_date_range": [ldates[0], ldates[-1]] if ldates else None,
                      "status_codes": collections.Counter(r.get("Status", "") for r in grows).most_common(8)}

# ---------------- NSSDCA Master Catalog (seeded sample of payloads) ----------------
pay = [{"OBJECT_ID": r["Piece"], "NORAD_CAT_ID": r["Satcat"], "OBJECT_NAME": r.get("Name", ""), "LAUNCH_DATE": gdate(r.get("LDate")) or ""}
       for r in gpiece.values() if (r.get("Type") or "").startswith("P") and r.get("Satcat", "").isdigit()]
random.seed(20261205)
old = random.sample([r for r in pay if r["LAUNCH_DATE"] < "2000"], 40)
new = random.sample([r for r in pay if r["LAUNCH_DATE"] >= "2000"], 40)
FACTS = {"mass_kg": r"\b\d[\d,.]*\s*kg\b", "altitude_km": r"\b\d[\d,.]*\s*km\b", "inclination": r"inclination",
         "perigee_apogee": r"perigee|apogee", "instrument_or_experiment": r"instrument|experiment|spectrometer|camera|transponder"}
# NSSDCA's own listing: query.action?discipline=Astronomy returned 901 spacecraft on 2026-12-05 (Earth Science returned
# the same 901, so the filter appears not to apply); every listed NSSDCA id is checked against GCAT's COSPAR pieces, and a
# seeded 30 of the listed ids that GCAT carries are fetched as a second stratum.
lst = s.get("nssdca_list.html", "https://nssdc.gsfc.nasa.gov/nmc/spacecraft/query.action?discipline=Astronomy").decode("utf-8", "replace")
listed = list(dict.fromkeys(re.findall(r"display\.action\?id=([^\"&]+)", lst)))
cospar_form = [x for x in listed if re.fullmatch(r"\d{4}-\d{3}[A-Z]+", x)]
in_gcat = [x for x in cospar_form if x in gpiece]
out["nssdca_listing"] = {"listed": len(listed), "cospar_form_ids": len(cospar_form), "in_gcat_piece": len(in_gcat),
                         "in_gcat_payload": sum(1 for x in in_gcat if (gpiece[x].get("Type") or "").startswith("P"))}
listed_sample = [{"OBJECT_ID": x, "NORAD_CAT_ID": gpiece[x]["Satcat"], "OBJECT_NAME": gpiece[x].get("Name", ""), "LAUNCH_DATE": gdate(gpiece[x].get("LDate")) or ""}
                 for x in random.Random(20261205).sample(in_gcat, 30) if gpiece[x].get("Satcat", "").isdigit()]
nss = []
for stratum, sample in (("pre_2000", old), ("2000_on", new), ("nssdca_listed", listed_sample)):
    for r in sample:
        cid = r["OBJECT_ID"]
        body, err = s.try_get(f"nssdca_{cid}.html", "https://nssdc.gsfc.nasa.gov/nmc/spacecraft/display.action?id=" + cid)
        rec = {"stratum": stratum, "cospar": cid, "norad": r["NORAD_CAT_ID"], "gcat_name": r["OBJECT_NAME"], "gcat_launch": r["LAUNCH_DATE"]}
        if body is None or b"Spacecraft - Details" not in body:
            rec["found"] = False
            rec["error"] = err
            nss.append(rec)
            continue
        t = visible(body.decode("utf-8", "replace"))
        name = re.search(r"Spacecraft - Details (?:\w+, \d+ \w+ \d{4} )?(.+?) NSSDCA/COSPAR ID: (\S+)", t)
        d = re.search(r"Description (.*?) (?:Alternate Names|Facts in Brief)", t)
        alt = re.search(r"Alternate Names (.*?) Facts in Brief", t)
        ld = re.search(r"Launch Date: (\d{4}-\d{2}-\d{2})", t)
        desc = d.group(1) if d else ""
        alts = alt.group(1).split() if alt else []
        rec.update({"found": True, "nssdca_name": name.group(1).strip() if name else None, "nssdca_id": name.group(2) if name else None,
                    "nssdca_launch": ld.group(1) if ld else None, "description_chars": len(desc),
                    "norad_in_alternate_names": str(int(r["NORAD_CAT_ID"])) in alts or r["NORAD_CAT_ID"] in alts or r["NORAD_CAT_ID"].zfill(5) in alts,
                    "facts": [k for k, p in FACTS.items() if re.search(p, desc, re.I)]})
        nss.append(rec)
found = [x for x in nss if x["found"]]
out["nssdca_sample"] = {
    "requested": len(nss), "found": len(found),
    "found_by_stratum": dict(collections.Counter(x["stratum"] for x in found)),
    "with_description": sum(1 for x in found if x["description_chars"] > 0),
    "description_chars_total": sum(x["description_chars"] for x in found),
    "description_chars_median": sorted(x["description_chars"] for x in found)[len(found) // 2] if found else 0,
    "fact_hits": dict(collections.Counter(f for x in found for f in x["facts"])),
    "id_echoes_cospar": sum(1 for x in found if x["nssdca_id"] == x["cospar"]),
    "norad_in_alternate_names": sum(1 for x in found if x["norad_in_alternate_names"]),
    "launch_date_agrees": sum(1 for x in found if x["nssdca_launch"] == x["gcat_launch"]),
    "requested_by_stratum": dict(collections.Counter(x["stratum"] for x in nss)),
}
out["nssdca_records"] = nss
out["handcheck_pairs"] = [{k: x.get(k) for k in ("cospar", "norad", "gcat_name", "nssdca_name", "gcat_launch", "nssdca_launch", "norad_in_alternate_names", "description_chars")}
                          for x in [y for y in found if y["stratum"] == "nssdca_listed"][:16] + [y for y in found if y["stratum"] != "nssdca_listed"][:4]]

# ---------------- UNOOSA Online Index (RED terms; three pages to record shape and linkage only) ----------------
uno = []
for page in range(3):
    crit = json.dumps({"filters": [], "startAt": page * 40, "sortings": [{"fieldName": "object.launch.dateOfLaunch_s1", "dir": "desc"}]})
    d = json.loads(s.get(f"unoosa_page{page}.json", "https://www.unoosa.org/oosa/osoindex/waxs-search.json?criteria=" + urllib.parse.quote(crit)))
    out.setdefault("unoosa_index", {"found": d["found"]})
    uno += [x["values"] for x in d["results"]]
desig = [v.get("object.internationalDesignator_s1", "") for v in uno]
out["unoosa_index"].update({
    "sampled": len(uno), "launch_date_range": [min(v.get("object.launch.dateOfLaunch_s1", "") for v in uno), max(v.get("object.launch.dateOfLaunch_s1", "") for v in uno)],
    "designator_assigned": sum(1 for x in desig if re.fullmatch(r"\d{4}-\d{3}[A-Z]+", x)),
    "designator_pending": sum(1 for x in desig if "*" in x),
    "designator_in_gcat": sum(1 for x in desig if x in gpiece),
    "with_registration_document": sum(1 for v in uno if v.get("object.unRegistration.registrationDocuments.document..document.symbol_s")),
    "with_remark": sum(1 for v in uno if v.get("object.remark_s1")),
    "remark_chars": sum(len(v.get("object.remark_s1", "")) for v in uno),
})
doc, err = s.try_get("unoosa_doc_1326.html", "https://www.unoosa.org/oosa/osoindex/data/documents/ru/st/stsgser.e1326.html")
out["unoosa_registration_document"] = {"error": err} if doc is None else {"bytes": len(doc), "visible_chars": len(visible(doc.decode("utf-8", "replace")))}

# ---------------- account-gated catalogues ----------------
out["gated"] = {"space_track_query_without_login": s.status("https://www.space-track.org/basicspacedata/query/class/satcat/NORAD_CAT_ID/25544/format/json"),
                "esa_discosweb_api_without_token": s.status("https://discosweb.esoc.esa.int/api/objects")}

out["retried"] = RETRIED
s.write(__file__, out)
