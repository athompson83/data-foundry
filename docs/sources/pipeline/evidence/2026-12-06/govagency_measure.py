"""Round 40 (2026-12-06) scout: government-agencies. Stdlib only; run with python3 -I and SCOUT_CACHE set.

Members measured: Federal Register agencies API (structured, with free-text descriptions), USAspending agency
codes file and toptier list (structured: CGAC toptier code, FPDS subtier code, mission text), USA.gov A-Z agency
index (free text descriptions with website), the United States Government Manual 2025 XML on GovInfo (free text:
mission statement, legal authority, organisation), and Wikidata US government agency items (structured, CC0).
Officials named in the Government Manual leadership tables are not counted or copied.
"""
import collections, csv, html, io, json, os, re, sys, urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as S
import termslib as T

out = {"run_date": "2026-12-06"}
STOP = {"the", "of", "and", "for", "on", "us", "u", "s", "united", "states", "office", "a", "an", "in", "to"}


def norm(s):
    s = html.unescape(s or "").lower().replace("&", " and ").replace("u.s.", "us ")
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    s = " ".join(s.split())
    # The Federal Register inverts department names ("Agriculture Department"); others write "Department of Agriculture".
    m = re.match(r"^(.*) department$", s)
    if m and not m.group(1).startswith("department"):
        s = "department of " + m.group(1)
    return s


def host(u):
    u = (u or "").strip()
    if not u:
        return ""
    if "://" not in u:
        u = "http://" + u
    h = urllib.parse.urlparse(u).netloc.lower().split(":")[0]
    return h[4:] if h.startswith("www.") else h


def page_key(u):
    """host + first path segment, so www.usda.gov/oce and www.usda.gov/oig differ."""
    u = (u or "").strip()
    if not u:
        return ""
    if "://" not in u:
        u = "http://" + u
    p = urllib.parse.urlparse(u)
    seg = [x for x in p.path.lower().split("/") if x and not re.search(r"\.(htm|html|aspx|php|shtml)$", x) and x not in ("index", "home", "about", "en")]
    return host(u) + ("/" + seg[0] if seg else "")


# 1. Federal Register agencies API --------------------------------------------------------------
fr = json.loads(S.get("fr_agencies.json", "https://www.federalregister.gov/api/v1/agencies"))
fr_by_id = {a["id"]: a for a in fr}
out["federal_register"] = {"agencies": len(fr), "with_parent": sum(1 for a in fr if a["parent_id"]),
                           "top_level": sum(1 for a in fr if not a["parent_id"]),
                           "with_children": sum(1 for a in fr if a["child_ids"]),
                           "with_description": sum(1 for a in fr if (a.get("description") or "").strip()),
                           "description_chars": sum(len(a.get("description") or "") for a in fr),
                           "description_names_establishing_act": sum(1 for a in fr if re.search(r"\b(established|created) (by|under|pursuant)", a.get("description") or "")),
                           "with_agency_url": sum(1 for a in fr if (a.get("agency_url") or "").strip()),
                           "with_short_name": sum(1 for a in fr if a.get("short_name")),
                           "distinct_slugs": len({a["slug"] for a in fr})}

# 2. USAspending agency codes and toptier list --------------------------------------------------
ac = list(csv.DictReader(io.StringIO(S.get("usas_agency_codes.csv", "https://files.usaspending.gov/reference_data/agency_codes.csv").decode("utf-8-sig"))))
tt = json.loads(S.get("usas_toptier.json", "https://api.usaspending.gov/api/v2/references/toptier_agencies/"))["results"]
out["usaspending"] = {"agency_code_rows": len(ac), "distinct_cgac": len({r["CGAC AGENCY CODE"] for r in ac}),
                      "distinct_subtier_codes": len({r["SUBTIER CODE"] for r in ac}), "toptier_flag_rows": sum(1 for r in ac if r["TOPTIER_FLAG"] == "TRUE"),
                      "with_mission": sum(1 for r in ac if r["MISSION"].strip()), "mission_chars": sum(len(r["MISSION"]) for r in ac),
                      "with_website": sum(1 for r in ac if r["WEBSITE"].strip()),
                      "toptier_api_agencies": len(tt), "toptier_api_with_budget_authority": sum(1 for r in tt if r.get("budget_authority_amount")),
                      "toptier_api_active_fy": collections.Counter(r["active_fy"] for r in tt).most_common()}

# 3. USA.gov A-Z agency index (22 letter pages) -------------------------------------------------
usa = []
for letter in "abcdefghijklmnoprstuvw":
    url = "https://www.usa.gov/agency-index" if letter == "a" else f"https://www.usa.gov/agency-index/{letter}"
    t = S.get(f"usagov_index_{letter}.html", url).decode("utf-8", "replace")
    for chunk in t.split('<h2 class="usa-accordion__heading">')[1:]:
        btn = re.search(r'<button[^>]*>(.*?)</button>', chunk, re.S)
        if not btn:
            continue
        name = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", btn.group(1)))).strip()
        desc = re.search(r"<p>(.*?)</p>", chunk, re.S)
        web = re.search(r'field--name-field-website"><a href="([^"]+)"', chunk)
        more = re.search(r'href="(/agencies/[^"]+)"', chunk)
        usa.append({"name": name, "description": html.unescape(re.sub(r"<[^>]+>", "", desc.group(1))).strip() if desc else "",
                    "website": web.group(1) if web else "", "page": more.group(1) if more else ""})
seen = set()
usa = [u for u in usa if not (u["name"] in seen or seen.add(u["name"]))]
out["usagov"] = {"letter_pages": 22, "agencies": len(usa), "with_description": sum(1 for u in usa if u["description"]),
                 "description_chars": sum(len(u["description"]) for u in usa), "with_website": sum(1 for u in usa if u["website"]),
                 "with_detail_page": sum(1 for u in usa if u["page"]),
                 "name_has_acronym": sum(1 for u in usa if re.search(r"\([A-Z&]{2,}\)", u["name"]))}

# 4. United States Government Manual 2025 (GovInfo XML) ------------------------------------------
gm = S.get("govman_2025.xml", "https://www.govinfo.gov/content/pkg/GOVMAN-2025-12-31/xml/GOVMAN-2025-12-31.xml").decode("utf-8")
ents = []
ENT = r'<(?:Entity|SubEntityLevelOne|SubEntityLevelTwo|SubEntityLevelThree) EntityId='
for m in re.finditer(ENT[:-len(" EntityId=")] + r' EntityId="(\d+)" ParentId="(\d+)"[^>]*>(.*?)(?=' + ENT + r'|</GovernmentManual>)', gm, re.S):
    body = m.group(3)
    name = re.search(r"<AgencyName>(.*?)</AgencyName>", body, re.S)
    mission = re.search(r"<MissionStatement>(.*?)</MissionStatement>", body, re.S)
    legal = re.search(r"<LegalAuthority>(.*?)</LegalAuthority>", body, re.S)
    txt = lambda x: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>|<!--.*?-->", " ", x.group(1)))).strip() if x else ""
    webs = re.findall(r"<WebAddress>([^<]+)</WebAddress>", body)
    ents.append({"id": m.group(1), "parent": m.group(2), "type": (re.search(r"<EntityType>(.*?)</EntityType>", body) or [None, ""])[1],
                 "category": re.sub(r"\s+", " ", (re.search(r"<Category>(.*?)</Category>", body, re.S) or [None, ""])[1]),
                 "name": html.unescape(name.group(1)).strip() if name else "", "mission_chars": len(txt(mission)), "legal_chars": len(txt(legal)),
                 "legal_cites_usc": bool(re.search(r"U\.S\.C\.", txt(legal))), "webs": webs,
                 # Prose paragraphs (mission, history, programs); leadership tables are not counted.
                 "paragraph_chars": sum(len(re.sub(r"<[^>]+>", "", x)) for x in re.findall(r"<Paragraph>(.*?)</Paragraph>", body, re.S))})
out["govman_2025"] = {"bytes": len(gm), "entities": len(ents), "by_type": collections.Counter(e["type"] for e in ents).most_common(),
                      "by_category": collections.Counter(e["category"] for e in ents).most_common(),
                      "with_mission": sum(1 for e in ents if e["mission_chars"]), "mission_chars": sum(e["mission_chars"] for e in ents),
                      "with_legal_authority": sum(1 for e in ents if e["legal_chars"]), "legal_authority_cites_usc": sum(1 for e in ents if e["legal_cites_usc"]),
                      "with_web_address": sum(1 for e in ents if e["webs"]),
                      "paragraph_chars": sum(e["paragraph_chars"] for e in ents), "with_paragraphs": sum(1 for e in ents if e["paragraph_chars"])}

# 5. Wikidata: US government agencies (P31/P279* government agency, country US) -------------------
def wdq(name, url):
    """WDQS answered 429 ('1 req / min' during an outage) on 2026-12-06: wait and retry up to five times."""
    import time, urllib.error
    for attempt in range(5):
        try:
            return S.get(name, url, accept="application/sparql-results+json", timeout=120)
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 4:
                raise
            time.sleep(75)


q = """SELECT DISTINCT ?item ?label ?web ?dissolved WHERE { ?item wdt:P31/wdt:P279* wd:Q327333 ; wdt:P17 wd:Q30 ; wdt:P856 ?web .
 FILTER(CONTAINS(STR(?web), ".gov") || CONTAINS(STR(?web), ".mil"))
 OPTIONAL { ?item wdt:P576 ?dissolved } OPTIONAL { ?item rdfs:label ?label FILTER(lang(?label)="en") } }"""
wd = json.loads(wdq("wd_us_agencies.json", "https://query.wikidata.org/sparql?format=json&query=" + urllib.parse.quote(q)))
wdi = collections.defaultdict(lambda: {"label": "", "webs": set(), "dissolved": False})
for b in wd["results"]["bindings"]:
    it = wdi[b["item"]["value"].rsplit("/", 1)[1]]
    it["label"] = b.get("label", {}).get("value", it["label"])
    it["webs"].add(b["web"]["value"])
    it["dissolved"] = it["dissolved"] or "dissolved" in b
out["wikidata"] = {"items_us_agency_with_gov_website": len(wdi), "with_dissolved_date": sum(1 for i in wdi.values() if i["dissolved"])}

# 6. Joins ---------------------------------------------------------------------------------------
# Host/page keys that occur once on each side only, so a shared departmental host cannot propose a link.
def unique_index(rows, keyf):
    c = collections.Counter(k for r in rows for k in keyf(r) if k)
    idx = {}
    for r in rows:
        for k in keyf(r):
            if k and c[k] == 1:
                idx[k] = r
    return idx, c


fr_live = [a for a in fr if (a.get("agency_url") or "").strip()]
fr_idx, fr_cnt = unique_index(fr_live, lambda a: {page_key(a["agency_url"])})
usa_idx, usa_cnt = unique_index([u for u in usa if u["website"]], lambda u: {page_key(u["website"])})
pairs_web = []
for k, u in usa_idx.items():
    if k in fr_idx:
        a = fr_idx[k]
        pairs_web.append({"key": k, "usagov_name": u["name"], "fr_id": a["id"], "fr_slug": a["slug"], "fr_name": a["name"],
                          "same_normalised_name": norm(re.sub(r"\(.*?\)", "", u["name"])) == norm(a["name"])})
out["join_usagov_website_to_fr_agency_url"] = {"usagov_with_unique_site_key": len(usa_idx), "fr_with_unique_site_key": len(fr_idx),
                                               "matched": len(pairs_web), "matched_same_normalised_name": sum(1 for p in pairs_web if p["same_normalised_name"])}

fr_name = collections.defaultdict(list)
for a in fr:
    fr_name[norm(a["name"])].append(a)
names_usas = {}
for r in ac:
    names_usas.setdefault(norm(r["SUBTIER NAME"]), ("subtier", r["SUBTIER CODE"], r["SUBTIER NAME"], r["CGAC AGENCY CODE"], r["AGENCY NAME"]))
for r in ac:
    names_usas.setdefault(norm(r["AGENCY NAME"]), ("toptier", r["CGAC AGENCY CODE"], r["AGENCY NAME"], r["CGAC AGENCY CODE"], r["AGENCY NAME"]))
pairs_usas = []
for n, v in names_usas.items():
    if n in fr_name and len(fr_name[n]) == 1:
        a = fr_name[n][0]
        parent = fr_by_id.get(a["parent_id"], {}).get("name") if a["parent_id"] else None
        pairs_usas.append({"usaspending_level": v[0], "usaspending_code": v[1], "usaspending_name": v[2], "usaspending_cgac": v[3], "usaspending_toptier": v[4],
                           "fr_id": a["id"], "fr_slug": a["slug"], "fr_name": a["name"], "fr_parent": parent})
out["join_usaspending_name_to_fr"] = {"usaspending_distinct_names": len(names_usas), "fr_agencies": len(fr), "matched_one_fr_agency": len(pairs_usas),
                                      "matched_subtier": sum(1 for p in pairs_usas if p["usaspending_level"] == "subtier"),
                                      "fr_agencies_matched": len({p["fr_id"] for p in pairs_usas})}
# A matched subtier whose FR parent is the same department as the USAspending toptier is a stronger candidate.
def same_parent(p):
    return p["fr_parent"] is not None and norm(p["fr_parent"]) == norm(p["usaspending_toptier"])
out["join_usaspending_name_to_fr"]["subtier_with_same_parent_department"] = sum(1 for p in pairs_usas if p["usaspending_level"] == "subtier" and same_parent(p))

gm_name = collections.defaultdict(list)
for e in ents:
    gm_name[norm(e["name"])].append(e)
pairs_gm = [{"govman_entity": e[0]["id"], "govman_name": e[0]["name"], "fr_id": fr_name[n][0]["id"], "fr_name": fr_name[n][0]["name"]}
            for n, e in gm_name.items() if n and n in fr_name and len(fr_name[n]) == 1]
out["join_govman_name_to_fr"] = {"govman_named_entities": len(gm_name), "matched_one_fr_agency": len(pairs_gm)}

wd_rows = [{"qid": q_, **v} for q_, v in wdi.items()]
wd_idx, _ = unique_index(wd_rows, lambda r: {page_key(w) for w in r["webs"]})
pairs_wd = []
for k, w in wd_idx.items():
    if k in fr_idx:
        a = fr_idx[k]
        pairs_wd.append({"key": k, "qid": w["qid"], "wikidata_label": w["label"], "fr_id": a["id"], "fr_name": a["name"],
                         "same_normalised_name": norm(w["label"]) == norm(a["name"])})
out["join_wikidata_website_to_fr_agency_url"] = {"wikidata_with_unique_site_key": len(wd_idx), "matched": len(pairs_wd),
                                                 "matched_same_normalised_name": sum(1 for p in pairs_wd if p["same_normalised_name"])}
out["pairs"] = {"usagov_fr": pairs_web, "usaspending_fr": pairs_usas[:80], "govman_fr": pairs_gm[:60], "wikidata_fr": pairs_wd[:80]}

# 7. Terms and the key-gated member ---------------------------------------------------------------
out["regulations_gov_agencies_no_key_status"] = S.status("https://api.regulations.gov/v4/agencies")
out["terms"] = {
    "federal_register": T.check("terms_fr_request_access.html", "https://www.federalregister.gov/reader-aids/using-federalregister-gov/understanding-the-federal-register",
                                ["programmatic access to these sites is limited to access to our extensive developer APIs"], ["API"]),
    "usagov": T.check("terms_usagov_copyright.html", "https://www.usa.gov/government-copyright",
                      ["Government work is something created by a U.S. government officer or employee as part of their official duties."], ["copyright"]),
    "govinfo": T.check("terms_govinfo_policies.html", "https://www.govinfo.gov/about/policies",
                       ["The intent of the section is to place in the public domain all work of the United States Government, which is defined in 17 U.S.C. § 101 as work prepared by an officer or employee of the United States Government as part of the person's official duties."], []),
    "usaspending": T.check("terms_usas_readme.md", "https://raw.githubusercontent.com/fedspendingtransparency/usaspending-api/master/README.md",
                           ["all federal spending data which is open source and provided to the public as part of the DATA Act"], []),
    "wikidata": T.check("terms_wikidata_copyright.html", "https://www.wikidata.org/wiki/Wikidata:Copyright",
                        ["All structured data from the main, Property, Lexeme, and EntitySchema namespaces is available under the Creative Commons CC0 License"], []),
}
S.write(__file__, out)
