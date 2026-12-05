#!/usr/bin/env python3
"""Round 38 (2026-12-03): conformity assessment bodies. The UK Market Conformity Assessment Bodies register (UKMCAB,
Department for Business and Trade: Atom feed of every body plus each body's profile page), and OSHA's Nationally
Recognized Testing Laboratory notices in the Federal Register (free text: the laboratory, the test standards and the
sites recognised). Also records the state of EU NANDO, OSHA's NRTL pages and ISED's MRA conformity-assessment-body
lists. Writes cab_measure.json and cab_handcheck.json. Stdlib only.

No personal data is written: profile pages and ISED lists carry contact persons, e-mail addresses and telephone
numbers, which are not read into the output.
"""
import collections, html, json, os, random, re, sys, time, urllib.error, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as s
from termslib import check, visible

out = {"run_date": "2026-12-03"}


def probe(url, markers=()):
    """GET without raising: status, bytes, challenge flag, and which marker strings the body contains."""
    s.REQUESTS += 1
    req = urllib.request.Request(url, headers={"User-Agent": s.UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            code, body = r.status, r.read()
    except urllib.error.HTTPError as e:
        code, body = e.code, e.read()
    except Exception as e:
        return {"url": url, "error": type(e).__name__}
    time.sleep(0.5)
    return {"url": url, "http_status": code, "bytes": len(body),
            "cloudflare_challenge": b"Just a moment" in body or b"_cf_chl" in body,
            "markers": {m: (m.encode() in body) for m in markers}}


# 1. UKMCAB: the Atom feed lists every published body; each profile gives the body number and type
BASE = "https://find-a-conformity-assessment-body.service.gov.uk"
feed = s.get("ukmcab_feed.xml", f"{BASE}/search/search-feed").decode("utf-8")
entries = re.findall(r"<entry>(.*?)</entry>", feed, flags=re.S)
home = visible(s.get("ukmcab_home.html", f"{BASE}/").decode("utf-8"))
total = re.search(r"of (\d+) bodies", home)
bodies = []
for e in entries:
    slug = re.search(r"/search/cab-profile/([^<?]+)</id>", e).group(1)
    summ = html.unescape(re.search(r"<summary[^>]*>(.*?)</summary>", e, flags=re.S).group(1))
    areas = re.findall(r"<li>(.*?)</li>", summ)
    bodies.append({"slug": slug, "name": html.unescape(re.search(r"<title[^>]*>(.*?)</title>", e, flags=re.S).group(1)).strip(),
                   "updated": re.search(r"<updated>(.*?)</updated>", e).group(1), "areas": areas})
prof_fields = collections.Counter()
for b in bodies:
    body, err = s.try_get(f"ukmcab_{b['slug']}.html", f"{BASE}/search/cab-profile/{b['slug']}")
    if err:
        b["error"] = err
        continue
    t = visible(body.decode("utf-8", "replace"))
    m = re.search(r"Body number (\d{4})\b", t)
    b["body_number"] = m.group(1) if m else None
    m = re.search(r"Registered office location (.+?) Body details", t)
    b["office_country"] = m.group(1).strip() if m else None
    m = re.search(r"Body type (.+?) Legislative areas", t)
    b["body_type"] = m.group(1).strip() if m else None
    m = re.search(r"Address (.+?) (?:Website|Email|Telephone|Registered office)", t)
    b["address"] = m.group(1).strip() if m else ""
    b["schedule_pdfs"] = len(re.findall(r"\.pdf\b", t))
    for f in ("Body number", "Previous Body number", "Product schedules", "Registered test location", "History"):
        prof_fields[f] += f in t
types = collections.Counter()
for b in bodies:
    for ty in re.findall(r"(Approved body|NI Notified body|Overseas body|UK body designated under MRA|Recognised body|User inspectorate)", b.get("body_type") or ""):
        types[ty] += 1
out["ukmcab"] = {"homepage_total": int(total.group(1)) if total else None, "feed_entries": len(entries),
                 "feed_updated": re.search(r"<updated>(.*?)</updated>", feed).group(1),
                 "profiles_read": sum(1 for b in bodies if "error" not in b), "profile_errors": sum(1 for b in bodies if "error" in b),
                 "with_body_number": sum(1 for b in bodies if b.get("body_number")),
                 "distinct_body_numbers": len({b["body_number"] for b in bodies if b.get("body_number")}),
                 "by_body_type": dict(types), "by_office_country": dict(collections.Counter(b.get("office_country") for b in bodies).most_common(10)),
                 "legislative_areas_top": collections.Counter(a for b in bodies for a in b["areas"]).most_common(12),
                 "profiles_with_field": dict(prof_fields), "product_schedule_pdfs": sum(b.get("schedule_pdfs", 0) for b in bodies),
                 "updated_in_2026": sum(1 for b in bodies if b["updated"].startswith("2026"))}

# 2. Federal Register: OSHA NRTL notices (free text)
API = "https://www.federalregister.gov/api/v1/documents.json"
docs, page = [], 1
while True:
    q = urllib.parse.urlencode([("per_page", "100"), ("page", str(page)), ("order", "newest"),
                                ("conditions[agencies][]", "occupational-safety-and-health-administration"),
                                ("conditions[term]", '"Nationally Recognized Testing Laboratory"')] +
                               [("fields[]", f) for f in ("document_number", "publication_date", "type", "title")])
    d = json.loads(s.get(f"fr_osha_nrtl_p{page}.json", f"{API}?{q}"))
    docs += d["results"]
    if page >= (d.get("total_pages") or 1):
        break
    page += 1
notice = [x for x in docs if x["type"] == "Notice"]
lab = lambda title: title.split(":")[0].strip() if ":" in title else None
action = collections.Counter()
for x in notice:
    t = x["title"].lower()
    action["grant" if "grant" in t else "application" if "application" in t else "renewal" if "renewal" in t else
           "revocation/withdrawal" if ("revoc" in t or "withdraw" in t or "termination" in t) else "other"] += 1
labs = collections.Counter(lab(x["title"]) for x in notice if lab(x["title"]))
out["fr_osha_nrtl"] = {"api_count": d["count"], "read": len(docs), "by_type": dict(collections.Counter(x["type"] for x in docs)),
                       "newest": max(x["publication_date"] for x in docs), "oldest": min(x["publication_date"] for x in docs),
                       "notices_2026": sum(1 for x in notice if x["publication_date"].startswith("2026")),
                       "notice_actions": dict(action), "distinct_laboratory_titles": len(labs), "laboratories_top": labs.most_common(15)}
# Free text on a seeded sample of 20 notices from 2015 on: standards and sites stated in the text
random.seed(20261203)
STD = re.compile(r"\b(?:ANSI/)?(?:UL|CSA|IEC|ISA|ANSI|NFPA|FM|IEEE|ASTM)[ /-]?[A-Z]?\d{1,5}(?:[.-]\d+)*(?:-\d+)?\b")
sample = random.sample([x for x in notice if x["publication_date"] >= "2015"], 20)
ft = {"sampled": 20, "read": 0, "characters": 0, "with_standard_designation": 0, "standard_designations": 0, "names_a_site_or_address": 0,
      "states_effective_date": 0}
texts = {}
for x in sample:
    body, err = s.try_get(f"govinfo_{x['document_number']}.htm", f"https://www.govinfo.gov/content/pkg/FR-{x['publication_date']}/html/{x['document_number']}.htm")
    if err:
        continue
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", body.decode("utf-8", "replace"))))
    texts[x["document_number"]] = t
    ft["read"] += 1
    ft["characters"] += len(t)
    n = len(set(STD.findall(t)))
    ft["standard_designations"] += n
    ft["with_standard_designation"] += n > 0
    ft["names_a_site_or_address"] += bool(re.search(r"\b(?:located at|site(?:s)? (?:located|at)|following (?:site|address)|[A-Z][a-z]+, (?:[A-Z][a-z]+ )?[A-Z][a-z]+ \d{5})", t))
    ft["states_effective_date"] += bool(re.search(r"effective (?:on )?[A-Z][a-z]+ \d{1,2}, \d{4}", t))
out["fr_osha_nrtl_free_text_sample"] = ft

# 3. Join (candidate): NRTL name in a notice title against UKMCAB body names, normalised
SUF = r"\b(inc|llc|ltd|limited|corp|corporation|co|company|gmbh|ag|sa|s a|plc|na|usa|us|the)\b"
nrm = lambda x: re.sub(r"\s+", " ", re.sub(SUF, " ", re.sub(r"[^a-z0-9 ]", " ", (x or "").lower().replace("ü", "u").replace("ö", "o")))).strip()
uk = collections.defaultdict(list)
for b in bodies:
    uk[nrm(b["name"])].append(b)
labn = collections.defaultdict(set)
for name in labs:
    labn[nrm(name)].add(name)
matched = sorted(k for k in labn if k in uk)
out["join_name_nrtl_ukmcab"] = {"distinct_nrtl_names_normalised": len(labn), "ukmcab_names_normalised": len(uk),
                                "equal_after_normalising": len(matched), "matched_keys": matched}
# Hand check: read up to four notices of each matched laboratory (applications first; they state the laboratory's address)
# and look for a term of its UKMCAB address (street name, town, state) in them
hand = []
for k in matched[:20]:
    b = uk[k][0]
    mine = sorted((x for x in notice if nrm(lab(x["title"]) or "") == k), key=lambda x: ("pplication" not in x["title"], x["publication_date"]), reverse=False)
    mine = [x for x in mine if "pplication" in x["title"]][::-1][:3] + [x for x in mine if "pplication" not in x["title"]][-1:]
    addr_terms = [w for w in re.findall(r"[A-Z][a-z]{3,}", b.get("address", "")) if w not in ("United", "States", "Kingdom", "Avenue", "Road", "Street", "Place", "Drive", "Suite", "Building")]
    found, read = [], []
    for x in mine:
        body, err = s.try_get(f"govinfo_{x['document_number']}.htm", f"https://www.govinfo.gov/content/pkg/FR-{x['publication_date']}/html/{x['document_number']}.htm")
        if err:
            continue
        t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", body.decode("utf-8", "replace"))))
        read.append(x["document_number"])
        found = sorted({w for w in addr_terms if w in t})
        if found:
            break
    hand.append({"ukmcab_slug": b["slug"], "ukmcab_name": b["name"], "ukmcab_body_number": b.get("body_number"), "ukmcab_office_country": b.get("office_country"),
                 "nrtl_titles": sorted(labn[k]), "notices_read": read, "ukmcab_address_terms_found_in_notice": found[:6],
                 "same_organisation": len(found) >= 2})
out["handcheck"] = f"{sum(h['same_organisation'] for h in hand)}/{len(hand)}"

# 4. Other publishers: state of access
out["other_sources"] = {
    "eu_nando_app": probe("https://webgate.ec.europa.eu/single-market-compliance-space/notified-bodies", markers=("main-",)),
    "eu_nando_old_page": probe("https://single-market-economy.ec.europa.eu/single-market/goods/building-blocks/notified-bodies/nando_en"),
    "osha_nrtl_list": probe("https://www.osha.gov/nationally-recognized-testing-laboratory-program/current-list-of-nrtls"),
    "ised_mra_certification_bodies": probe("https://ised-isde.canada.ca/site/mutual-recognition-agreements/en/conformity-assessment-bodies/certification-bodies",
                                           markers=("CAB identifier", "Contact:")),
    "ukas_directory": probe("https://www.ukas.com/find-an-organisation/"),
}
out["terms"] = {
    "ukmcab_footer": check("ukmcab_home_terms.html", f"{BASE}/", ["All content is available under the Open Government Licence v3.0"],
                           keywords=("Open Government Licence", "Crown copyright")),
    "ogl_v3": check("ogl_v3.html", "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/", [
        "exploit the Information commercially and non-commercially for example, by combining it with other Information, or by including it in your own product or application"]),
    "govinfo_policies": check("govinfo_policies.html", "https://www.govinfo.gov/about/policies", [
        "Copyright protection under this title is not available for any work of the United States Government"]),
    "ised_site_terms": check("ised_terms.html", "https://ised-isde.canada.ca/site/ised/en/terms-and-conditions", [
        "Unless otherwise specified, you may not reproduce materials on this site, in whole or in part, for the purposes of commercial redistribution without prior written permission from Innovation, Science and Economic Development Canada."]),
}
json.dump({"join": "NRTL name in a Federal Register notice title vs UKMCAB body name (normalised); same organisation when at least two "
                   "terms of its UKMCAB address (street name, town, state) appear in one of up to four of the laboratory's notices",
           "checked": len(hand), "correct": sum(h["same_organisation"] for h in hand), "pairs": hand},
          open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "cab_handcheck.json"), "w"), indent=1, ensure_ascii=False)
s.write(__file__, out)
