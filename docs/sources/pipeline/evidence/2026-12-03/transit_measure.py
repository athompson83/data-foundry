#!/usr/bin/env python3
"""Round 38 (2026-12-03): public transit agencies and their GTFS feeds.

Members: the FTA National Transit Database (NTD) GTFS Weblinks table and 2025 Reporter Agency Information on
data.transportation.gov; the MobilityData Mobility Database feed catalog (feeds_v2.csv); and, as the free-text member,
the GTFS-realtime Service Alerts feeds that US agencies publish without a key (alert header and description text),
catalogued by the Mobility Database. transit.land and the FTA agency-profile pages are probed for reachability only.
Writes transit_measure.json. Stdlib only.

No personal data is written: the catalog's feed_contact_email column is read only to count how many rows carry one.
"""
import collections, csv, io, json, os, random, re, sys, time, urllib.error, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as s
from termslib import check

out = {"run_date": "2026-12-03"}


def probe(url):
    s.REQUESTS += 1
    req = urllib.request.Request(url, headers={"User-Agent": s.UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            code, body = r.status, r.read()
    except urllib.error.HTTPError as e:
        code, body = e.code, e.read()
    except Exception as e:  # recorded, not hidden
        return {"url": url, "error": type(e).__name__}
    time.sleep(0.5)
    return {"url": url, "http_status": code, "bytes": len(body)}


def socrata(view):
    meta = json.loads(s.get(f"ntd_{view}_meta.json", f"https://data.transportation.gov/api/views/{view}.json"))
    rows = list(csv.DictReader(io.StringIO(s.get(f"ntd_{view}.csv", f"https://data.transportation.gov/resource/{view}.csv?$limit=100000&$order=:id").decode("utf-8-sig"))))
    names = {c["fieldName"]: c["name"] for c in meta["columns"]}  # SODA CSV uses field names; use the display names
    return meta, [{names.get(k, k): v for k, v in r.items()} for r in rows]


def meta_summary(meta, rows):
    return {"name": meta.get("name"), "license": meta.get("license"), "rows": len(rows), "columns": list(rows[0].keys()) if rows else [],
            "rowsUpdatedAt_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(meta["rowsUpdatedAt"])) if meta.get("rowsUpdatedAt") else None}


# 1. NTD GTFS Weblinks
wl_meta, wl = socrata("2u7n-ub22")
out["ntd_gtfs_weblinks"] = meta_summary(wl_meta, wl)
out["ntd_gtfs_weblinks"].update({
    "distinct_ntd_ids": len({r["NTD ID"] for r in wl}),
    "with_weblink": sum(1 for r in wl if r["Weblink"].strip().lower().startswith("http")),
    "waived": dict(collections.Counter(r["Waived"] for r in wl)),
    "with_justification_text": sum(1 for r in wl if r["Weblink Justification"].strip()),
    "by_reporter_type": dict(collections.Counter(r["Reporter Type"] for r in wl).most_common(8)),
    "newest_modified_date": max((r["Modified Date"] for r in wl if r["Modified Date"]), default=None),
})

# 2. NTD 2025 Reporter Agency Information
ag_meta, ag = socrata("jm7a-9hsy")
out["ntd_agency_information_2025"] = meta_summary(ag_meta, ag)
idcol = next(c for c in ag[0] if c.strip().lower() in ("ntd id", "ntdid", "ntd_id"))
out["ntd_agency_information_2025"].update({"ntd_id_column": idcol, "distinct_ntd_ids": len({r[idcol] for r in ag})})
ag_ids = {r[idcol] for r in ag}
out["weblinks_ntd_ids_in_agency_information"] = sum(1 for i in {r["NTD ID"] for r in wl} if i in ag_ids)

# 3. Mobility Database catalog
mdb = list(csv.DictReader(io.StringIO(s.get("mobilitydatabase_feeds_v2.csv", "https://files.mobilitydatabase.org/feeds_v2.csv").decode("utf-8-sig"))))
byid = {r["id"]: r for r in mdb}
gtfs = [r for r in mdb if r["data_type"] == "gtfs"]
rt = [r for r in mdb if r["data_type"] == "gtfs_rt"]
out["mobility_database"] = {
    "rows": len(mdb), "distinct_ids": len(byid), "by_data_type": dict(collections.Counter(r["data_type"] for r in mdb)),
    "gtfs_by_country_top": collections.Counter(r["location.country_code"] for r in gtfs).most_common(10),
    "gtfs_us": sum(1 for r in gtfs if r["location.country_code"] == "US"),
    "by_status": dict(collections.Counter(r["status"] for r in mdb)),
    "gtfs_rt_by_entity_type": dict(collections.Counter(r["entity_type"] for r in rt)),
    "rows_with_license_url": sum(1 for r in mdb if r["urls.license"].strip()),
    "rows_with_contact_email": sum(1 for r in mdb if r["feed_contact_email"].strip()),
    "newest_bounding_box_extracted_on": max((r["location.bounding_box.extracted_on"] for r in mdb if r["location.bounding_box.extracted_on"]), default=None),
}


# 4. Join A: the NTD GTFS weblink against the catalogued GTFS download URL
def norm_url(u):
    u = (u or "").strip().lower()
    u = re.sub(r"^https?://", "", u)
    u = re.sub(r"^www\.", "", u)
    return u.rstrip("/")


url_to_feed = collections.defaultdict(set)
for r in gtfs:
    for col in ("urls.direct_download", "urls.latest"):
        if r[col].strip():
            url_to_feed[norm_url(r[col])].add(r["id"])
wl_with_link = [r for r in wl if r["Weblink"].strip().lower().startswith("http")]
pairs = []
for r in wl_with_link:
    feeds = url_to_feed.get(norm_url(r["Weblink"]))
    if feeds:
        pairs.append((r, sorted(feeds)))
out["join_ntd_weblink_to_mobilitydb_url"] = {
    "ntd_rows_with_weblink": len(wl_with_link),
    "ntd_rows_matched": len(pairs), "distinct_ntd_ids_matched": len({r["NTD ID"] for r, _ in pairs}),
    "distinct_mdb_feeds_matched": len({f for _, fs in pairs for f in fs}),
    "matched_to_more_than_one_feed": sum(1 for _, fs in pairs if len(fs) > 1),
}
# Join B: Mobility Database feed ids that embed an NTD ID ("ntd-41136"), against the NTD tables
ntd_ids_all = {r["NTD ID"] for r in wl} | ag_ids
cited = [(r, m.group(1)) for r in mdb for m in [re.match(r"^ntd-(\d{5})$", r["id"])] if m]
out["join_mdb_feed_id_cites_ntd_id"] = {"mdb_ids_with_ntd_prefix": sum(1 for r in mdb if r["id"].startswith("ntd-")),
                                        "of_form_ntd_5digits": len(cited),
                                        "resolve_to_ntd_weblinks_or_agency_info": sum(1 for _, i in cited if i in ntd_ids_all),
                                        "resolve_to_agency_info_2025": sum(1 for _, i in cited if i in ag_ids),
                                        "agree_with_weblink_url_join": sum(1 for r, i in cited if any(r["id"] in fs and w["NTD ID"] == i for w, fs in pairs))}
agname = {r[idcol]: r["Agency Name"] for r in ag}
random.seed(20261203)
out["join_mdb_feed_id_cites_ntd_id"]["handcheck_sample"] = [
    {"mdb_feed": r["id"], "mdb_provider": r["provider"], "mdb_subdivision": r["location.subdivision_name"], "ntd_id": i,
     "ntd_agency_2025": agname.get(i)} for r, i in random.sample(cited, min(20, len(cited)))]
random.seed(20261203)
sample = random.sample(pairs, min(20, len(pairs)))
out["join_ntd_weblink_to_mobilitydb_url"]["handcheck_sample"] = [
    {"ntd_id": r["NTD ID"], "ntd_agency": r["Agency Name"], "ntd_city_state": f'{r["City"]}, {r["State"]}', "mode": r["Mode"],
     "mdb_feed": fs[0], "mdb_provider": byid[fs[0]]["provider"], "mdb_municipality": byid[fs[0]]["location.municipality"],
     "mdb_subdivision": byid[fs[0]]["location.subdivision_name"]} for r, fs in sample]

# 5. Free-text member: GTFS-realtime Service Alerts, US, no authentication. Minimal protobuf wire-format reader.


def varint(b, i):
    x = shift = 0
    while True:
        c = b[i]; i += 1
        x |= (c & 0x7F) << shift; shift += 7
        if not c & 0x80:
            return x, i


def fields(b):
    i, n = 0, len(b)
    while i < n:
        key, i = varint(b, i)
        f, wt = key >> 3, key & 7
        if wt == 0:
            v, i = varint(b, i)
        elif wt == 2:
            ln, i = varint(b, i); v = b[i:i + ln]; i += ln
        elif wt == 1:
            v = b[i:i + 8]; i += 8
        elif wt == 5:
            v = b[i:i + 4]; i += 4
        else:
            raise ValueError("wire type")
        yield f, wt, v


def translated(b):
    texts = []
    for f, wt, v in fields(b):
        if f == 1 and wt == 2:  # Translation
            t = lang = ""
            for g, wt2, w in fields(v):
                if g == 1: t = w.decode("utf-8", "replace")
                if g == 2: lang = w.decode("utf-8", "replace")
            texts.append((lang, t))
    return texts


def alerts(pb):
    res = []
    for f, wt, v in fields(pb):
        if f == 2 and wt == 2:  # FeedEntity
            for g, wt2, w in fields(v):
                if g == 5 and wt2 == 2:  # Alert
                    a = {"header": [], "description": [], "informed": collections.Counter(), "cause": None, "effect": None}
                    for h, wt3, x in fields(w):
                        if h == 10: a["header"] += translated(x)
                        elif h == 11: a["description"] += translated(x)
                        elif h == 6: a["cause"] = x
                        elif h == 7: a["effect"] = x
                        elif h == 5:
                            for k, _, _ in fields(x):
                                a["informed"][{1: "agency_id", 2: "route_id", 3: "route_type", 4: "trip", 5: "stop_id", 6: "direction_id"}.get(k, str(k))] += 1
                    res.append(a)
    return res


sa = [r for r in rt if "sa" in r["entity_type"].split("|") and r["urls.authentication_type"] in ("0", "") and r["status"] == "active" and r["location.country_code"] == "US"]
out["service_alerts_population"] = {"us_active_sa_feeds_without_auth": len(sa),
                                    "with_static_reference": sum(1 for r in sa if r["static_reference"].strip()),
                                    "static_reference_resolves_to_gtfs_feed": sum(1 for r in sa if all(x in byid for x in r["static_reference"].split("|") if x) and r["static_reference"].strip())}
random.seed(20261203)
out["service_alerts_population"]["static_reference_handcheck_sample"] = [
    {"sa_feed": r["id"], "sa_provider": r["provider"], "sa_url_host": re.sub(r"^https?://([^/]+).*", r"\1", r["urls.direct_download"]),
     "static_reference": r["static_reference"], "static_provider": byid[r["static_reference"].split("|")[0]]["provider"]}
    for r in random.sample([r for r in sa if r["static_reference"].split("|")[0] in byid], 20)]
random.seed(20261203)
sa_sample = random.sample(sa, min(40, len(sa)))
st = {"sampled_feeds": len(sa_sample), "answered": 0, "parsed": 0, "errors": collections.Counter(), "feeds_with_alerts": 0, "alerts": 0,
      "alerts_with_header": 0, "alerts_with_description": 0, "header_chars": 0, "description_chars": 0,
      "informed_entity_kinds": collections.Counter(), "alerts_naming_route_in_text": 0, "alerts_with_route_id": 0, "languages": collections.Counter()}
per_feed = []
for r in sa_sample:
    body, err = s.try_get(f"sa_{r['id']}.pb", r["urls.direct_download"])
    if err or body is None:
        st["errors"][str(err)[:60]] += 1
        per_feed.append({"feed": r["id"], "result": str(err)[:60]})
        continue
    st["answered"] += 1
    try:
        al = alerts(body)
    except Exception as e:
        st["errors"]["parse:" + type(e).__name__] += 1
        per_feed.append({"feed": r["id"], "result": "not protobuf"})
        continue
    st["parsed"] += 1
    st.setdefault("parsed_feeds_with_license_url", 0)
    st["parsed_feeds_with_license_url"] += bool(r["urls.license"].strip())
    st["feeds_with_alerts"] += bool(al)
    per_feed.append({"feed": r["id"], "provider": r["provider"], "alerts": len(al)})
    for a in al:
        st["alerts"] += 1
        h = " ".join(t for _, t in a["header"]); d = " ".join(t for _, t in a["description"])
        st["alerts_with_header"] += bool(h.strip()); st["alerts_with_description"] += bool(d.strip())
        st["header_chars"] += len(h); st["description_chars"] += len(d)
        for lang, _ in a["header"] + a["description"]:
            st["languages"][lang or "(none)"] += 1
        st["informed_entity_kinds"].update(a["informed"])
        st["alerts_with_route_id"] += a["informed"]["route_id"] > 0
        st["alerts_naming_route_in_text"] += bool(re.search(r"\b(route|rt\.?|line|bus)\s*#?\s*\d+[A-Z]?\b", h + " " + d, re.I))
for k in ("errors", "informed_entity_kinds", "languages"):
    st[k] = dict(st[k])
out["service_alerts_sample"] = st
out["service_alerts_per_feed"] = per_feed

# 6. Reachability of other candidate members
out["probes"] = [probe(u) for u in ("https://transit.land/api/v2/rest/agencies", "https://www.transit.dot.gov/ntd",
                                     "https://www.transit.dot.gov/ntd/transit-agency-profiles")]

# 7. Terms
out["terms"] = {
    "mobilitydatabase": check("mdb_terms.html", "https://mobilitydatabase.org/terms-and-conditions",
                              ["Metadata License: All metadata generated by MobilityData is licensed under CC0 1.0 Universal (CC0 1.0) Public Domain Dedication.",
                               "Licenses for the contents of individual feeds: Content within the feeds is licensed by their respective data owners."]),
    "usa_gov_copyright": check("usagov_copyright.html", "https://www.usa.gov/government-copyright",
                               ["Government work is something created by a U.S. government officer or employee as part of their official duties.",
                                "You cannot use government materials in a way that implies endorsement by a government agency, official, or employee.",
                                "The U.S. government work designation does not apply to works of state and local governments."]),
}
s.write(__file__, out)
