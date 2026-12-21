"""Round 42 (2026-12-13) scout: trade-remedy-measures. Stdlib only; run with SCOUT_CACHE set.

Members measured: US Commerce ITA antidumping/countervailing notices in the Federal Register (API metadata 2015-2026,
docket_ids carry the Commerce case numbers; notice text from GovInfo), USITC Title VII notices in the Federal
Register (docket_ids carry 701-TA/731-TA investigation numbers), EU trade defence implementing regulations
(Publications Office CELLAR SPARQL: CELEX, date, English title), UK Trade Remedies Authority public case list
(OGL v3). Read and parked: CBSA SIMA measures in force (Canada.ca terms forbid commercial redistribution without
permission), WTO I-TIP (WTO copyright page requires written permission for commercial use), Australian
Anti-Dumping Commission (HTTP 403 to the scout), USITC orders list on www.usitc.gov (HTTP 403).
Joins: USITC investigation numbers cited in Commerce order notices = USITC Federal Register docket_ids (declared,
same host); same product and subject country across the US, EU and UK (candidate, hand-checked).
Contact names ("FOR FURTHER INFORMATION CONTACT"), counsel and petitioner representatives are not counted or copied.
"""
import collections, html, json, os, random, re, sys, urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as S
import termslib as T

out = {"run_date": "2026-12-13"}
random.seed(20261213)
C = collections.Counter
FR = "https://www.federalregister.gov/api/v1/documents.json?"
FIELDS = ["document_number", "title", "docket_ids", "publication_date", "type", "abstract"]
YEARS = range(2015, 2027)
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"


def fr_list(name, agency, term, year):
    docs, page = [], 1
    while True:
        q = [("conditions[agencies][]", agency), ("conditions[term]", term), ("conditions[publication_date][year]", str(year)),
             ("per_page", "1000"), ("page", str(page)), ("order", "oldest")] + [("fields[]", f) for f in FIELDS]
        d = json.loads(S.get(f"{name}_{year}_p{page}.json", FR + urllib.parse.urlencode(q)))
        docs += d.get("results", [])
        if page >= d.get("total_pages", 1):
            return docs, d.get("count", 0)
        page += 1


def visible(markup):
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", markup, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()


def govinfo(doc):
    body, err = S.try_get(f"govinfo_{doc['document_number']}.htm",
                          f"https://www.govinfo.gov/content/pkg/FR-{doc['publication_date']}/html/{doc['document_number']}.htm")
    return (visible(body.decode("utf-8", "replace")) if body else None), err


RX = {
    "commerce_case_number": r"\b[AC]-\d{3}-\d{3}\b",
    "itc_investigation_number": r"\b7(?:01|31)-TA-\d{2,4}\b",
    "duty_rate_percent": r"\b\d{1,3}(?:\.\d{1,2})?\s*(?:percent|%)",
    "date": rf"\b(?:{MONTHS}) \d{{1,2}}, (?:19|20)\d\d\b",
    "hts_number": r"\b\d{4}\.\d{2}\.\d{4}\b|\b\d{4}\.\d{2}\.\d{2}\.\d{2}\b",
    "sunset_review": r"\bsunset review|five-year review|expiry review\b",
}

COUNTRIES = {"china": ["people's republic of china", "people’s republic of china", "china", "prc"], "south korea": ["republic of korea", "south korea", "korea"],
             "taiwan": ["taiwan", "chinese taipei"], "vietnam": ["vietnam", "viet nam"], "india": ["india"], "indonesia": ["indonesia"],
             "turkey": ["turkey", "türkiye", "turkiye"], "russia": ["russian federation", "russia"], "thailand": ["thailand"], "malaysia": ["malaysia"],
             "mexico": ["mexico"], "brazil": ["brazil"], "japan": ["japan"], "egypt": ["egypt"], "ukraine": ["ukraine"], "united states": ["united states"],
             "south africa": ["south africa"], "argentina": ["argentina"], "oman": ["oman"], "pakistan": ["pakistan"], "cambodia": ["cambodia"],
             "canada": ["canada"], "australia": ["australia"], "norway": ["norway"], "germany": ["germany"], "italy": ["italy"], "spain": ["spain"],
             "united kingdom": ["united kingdom"], "belarus": ["belarus"], "kazakhstan": ["kazakhstan"], "saudi arabia": ["saudi arabia"],
             "united arab emirates": ["united arab emirates"], "bahrain": ["bahrain"], "philippines": ["philippines"], "sri lanka": ["sri lanka"],
             "israel": ["israel"], "netherlands": ["netherlands"], "france": ["france"], "austria": ["austria"], "colombia": ["colombia"],
             "chile": ["chile"], "algeria": ["algeria"], "morocco": ["morocco"], "laos": ["laos", "lao people"], "singapore": ["singapore"]}


def countries(text):
    t = (text or "").lower()
    found = set()
    for k, names in COUNTRIES.items():
        for n in names:
            if re.search(r"(?<![a-z])" + re.escape(n) + r"(?![a-z])", t):
                found.add(k)
                break
    if "south africa" in found:
        found.discard("south korea") if "korea" not in t else None
    return found


STOP = {"certain", "of", "and", "the", "or", "other", "products", "product", "imports", "for", "with", "in", "on", "a", "an", "from",
        "whether", "not", "including", "their", "its", "thereof", "parts", "use", "used", "type", "types", "made", "s"}


def toks(s):
    s = (s or "").lower().replace("-", " ")
    out_ = set()
    for w in re.findall(r"[a-z]+", s):
        if w in STOP or len(w) < 3:
            continue
        if w.endswith("ies"):
            w = w[:-3] + "y"
        elif w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out_.add(w)
    return out_


GENERIC = {"steel", "iron", "carbon", "alloy", "pipe", "tube", "wire", "sheet", "plate", "flat", "rolled", "hot", "cold", "stainless",
           "fitting", "aluminum", "aluminium", "metal", "chemical", "acid", "glass", "paper", "fiber", "fibre", "coated", "welded", "bar", "rod"}


def prod_match(a, b):
    a, b = toks(a), toks(b)
    if not a or not b:
        return False
    small, big = (a, b) if len(a) <= len(b) else (b, a)
    distinctive = [w for w in small if w not in GENERIC and len(w) >= 5]
    return (len(a & b) / len(a | b) >= 0.5 and len(a & b) >= 1 and bool(set(distinctive) & big)) or (small <= big and bool(distinctive))


# --- 1. Commerce ITA AD/CVD notices in the Federal Register ----------------------------------------------------------
ita, ita_years = [], {}
for y in YEARS:
    docs, n = fr_list("fr_ita", "international-trade-administration", "antidumping | countervailing", y)
    ita += docs
    ita_years[y] = n
ita = list({d["document_number"]: d for d in ita}.values())
case_rx = re.compile(RX["commerce_case_number"])
with_case = [d for d in ita if case_rx.search(" ".join(d.get("docket_ids") or []))]
all_cases = C(c for d in ita for c in case_rx.findall(" ".join(d.get("docket_ids") or [])))


IMPOSE_EXCL = r"continuation|sunset|results|circumvention|initiation|preliminary|revocation|rescission|correction|partial|scope|changed circumstances|termination|suspension|reinstatement|amendment of"


def kind(title):
    t = title.lower()
    tail = t.rsplit(":", 1)[-1]
    if re.search(r"sunset|five-year|continuation of", t):
        return "sunset_or_continuation"
    if re.search(r"circumvention|scope ruling|\bscope\b", t):
        return "scope_circumvention"
    if re.search(r"(antidumping|countervailing).*duty orders?\s*$", tail) and not re.search(IMPOSE_EXCL, tail):
        return "order_imposed"
    for k, p in [("initiation_investigation", r"initiation of (less-than-fair-value|countervailing duty) investigation"),
                 ("preliminary_determination", r"preliminary (affirmative|negative)? ?determination|preliminary determination"),
                 ("final_determination", r"final (affirmative|negative)? ?determination|final determination"),
                 ("admin_review", r"administrative review"), ("revocation", r"revocation")]:
        if re.search(p, t):
            return k
    return "other"


out["fr_ita"] = {
    "query": "agency international-trade-administration, term 'antidumping | countervailing', 2015-2026",
    "documents": len(ita), "per_year": ita_years,
    "date_range": [min(d["publication_date"] for d in ita), max(d["publication_date"] for d in ita)],
    "with_commerce_case_number_in_docket_ids": len(with_case), "distinct_case_numbers": len(all_cases),
    "distinct_case_numbers_by_prefix": dict(C(c[0] for c in all_cases)),
    "distinct_country_codes": len(set(c[2:5] for c in all_cases)),
    "title_kinds": dict(C(kind(d["title"]) for d in ita).most_common()),
    "abstract_chars_median": sorted(len(d.get("abstract") or "") for d in ita)[len(ita) // 2],
}

# Seeded sample of 25 notices: full text from GovInfo, extraction hit rates.
sample = random.sample(sorted(ita, key=lambda d: d["document_number"]), 25)
hits, lengths, failed, contacts = C(), [], [], 0
for d in sample:
    text, err = govinfo(d)
    if text is None:
        failed.append([d["document_number"], err])
        continue
    lengths.append(len(text))
    contacts += "FOR FURTHER INFORMATION CONTACT" in text
    for k, p in RX.items():
        hits[k] += bool(re.search(p, text, flags=re.I))
lengths.sort()
out["fr_ita"]["sample"] = {"seed": 20261213, "n": len(sample), "fetched": len(lengths), "failed": failed,
                           "text_chars": {"min": lengths[0], "median": lengths[len(lengths) // 2], "max": lengths[-1], "total": sum(lengths)},
                           "hits": dict(hits), "with_contact_person_block (not copied)": contacts,
                           "documents": [[d["document_number"], d["publication_date"], d["title"][:120]] for d in sample]}

# --- 2. USITC Title VII notices in the Federal Register ---------------------------------------------------------------
itc, itc_years = [], {}
for y in YEARS:
    docs, n = fr_list("fr_itc", "international-trade-commission", "731-TA | 701-TA", y)
    itc += docs
    itc_years[y] = n
itc = list({d["document_number"]: d for d in itc}.values())


def inv_numbers(s):
    """Expand '701-TA-799 and 731-TA-1795' and ranges '731-TA-1782-1785' into individual numbers."""
    nums = set()
    for pre, a, b in re.findall(r"\b(7(?:01|31))-TA-(\d{2,4})(?:-(\d{2,4}))?", s or ""):
        a = int(a)
        bb = int(b) if b and int(b) >= a and int(b) - a < 60 else a
        for n in range(a, bb + 1):
            nums.add(f"{pre}-TA-{n}")
    return nums


itc_inv = collections.defaultdict(list)
for d in itc:
    for n in inv_numbers(" ".join(d.get("docket_ids") or [])):
        itc_inv[n].append(d)
out["fr_itc"] = {"query": "agency international-trade-commission, term '731-TA | 701-TA', 2015-2026", "documents": len(itc), "per_year": itc_years,
                 "with_investigation_number_in_docket_ids": sum(1 for d in itc if inv_numbers(" ".join(d.get("docket_ids") or []))),
                 "distinct_investigation_numbers": len(itc_inv), "by_prefix": dict(C(n[:3] for n in itc_inv)),
                 "title_has_final_or_preliminary": dict(C(("Final" if "(Final)" in " ".join(d.get("docket_ids") or []) else "Preliminary" if "(Preliminary)" in " ".join(d.get("docket_ids") or []) else "Review" if "(Review)" in " ".join(d.get("docket_ids") or []) else "other") for d in itc))}

# --- Join A: ITC investigation numbers cited in Commerce order notices (declared, same host) --------------------------
ORDER_RX = re.compile(r"^(.*?)\s+[Ff]rom\s+(.*?):\s*(?:.*?\b)?(Antidumping|Countervailing)( and Countervailing)? Duty Orders?\b")
orders = []
for d in ita:
    m = ORDER_RX.search(d["title"])
    if m and kind(d["title"]) in ("order_imposed", "sunset_or_continuation"):
        orders.append({"doc": d, "kind": kind(d["title"]), "product": m.group(1).strip(), "countries": sorted(countries(m.group(2))), "case_numbers": case_rx.findall(" ".join(d.get("docket_ids") or []))})
imposed = [o for o in orders if o["kind"] == "order_imposed"]
out["us_orders"] = {"order_or_continuation_notices_2015_2026": len(orders), "orders_imposed_2015_2026": len(imposed),
                    "imposed_per_year": dict(sorted(C(o["doc"]["publication_date"][:4] for o in imposed).items())), "per_year": dict(sorted(C(o["doc"]["publication_date"][:4] for o in orders).items())),
                    "with_case_numbers": sum(1 for o in orders if o["case_numbers"]), "subject_countries_imposed": dict(C(c for o in imposed for c in o["countries"]).most_common(15))}
recent = [o for o in orders if o["doc"]["publication_date"] >= "2024-01-01"]
cites, resolved, title_agree, join_rows = 0, 0, 0, []
for o in recent:
    text, err = govinfo(o["doc"])
    if text is None:
        continue
    o["text"] = text
    nums = sorted(inv_numbers(text))
    o["itc_numbers"] = nums
    for n in nums:
        cites += 1
        hit = itc_inv.get(n)
        if hit:
            resolved += 1
            agree = bool(toks(o["product"]) & toks(hit[0]["title"].split(";")[0]))
            title_agree += agree
            join_rows.append({"commerce_doc": o["doc"]["document_number"], "commerce_title": o["doc"]["title"][:110], "case_numbers": o["case_numbers"],
                              "itc_number": n, "itc_doc": hit[0]["document_number"], "itc_title": hit[0]["title"][:110], "product_tokens_agree": agree})
out["join_itc_number_cited_by_commerce"] = {"order_or_continuation_notices_2024_2026": len(recent), "of_which_imposed": sum(1 for o in recent if o["kind"] == "order_imposed"),
                                            "imposed_citing_an_itc_number": sum(1 for o in recent if o["kind"] == "order_imposed" and o.get("itc_numbers")), "with_text": sum(1 for o in recent if "text" in o),
                                            "notices_citing_an_itc_number": sum(1 for o in recent if o.get("itc_numbers")),
                                            "citations": cites, "resolved_to_itc_docket_ids": resolved, "product_tokens_agree": title_agree,
                                            "sample": random.sample(join_rows, min(10, len(join_rows)))}

# --- 3. EU trade defence regulations (CELLAR SPARQL) -----------------------------------------------------------------
Q = """PREFIX cdm: <http://publications.europa.eu/ontology/cdm#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
SELECT ?celex ?date ?title ?rt WHERE {
 ?w cdm:resource_legal_id_celex ?celex ; cdm:work_date_document ?date ; cdm:work_has_resource-type ?rt .
 FILTER(?rt IN (<http://publications.europa.eu/resource/authority/resource-type/REG_IMPL>, <http://publications.europa.eu/resource/authority/resource-type/REG>))
 FILTER(?date >= "1995-01-01"^^xsd:date)
 ?e cdm:expression_belongs_to_work ?w ; cdm:expression_title ?title ;
    cdm:expression_uses_language <http://publications.europa.eu/resource/authority/language/ENG> .
 FILTER(CONTAINS(LCASE(STR(?title)),"anti-dumping") || CONTAINS(LCASE(STR(?title)),"countervailing") || CONTAINS(LCASE(STR(?title)),"safeguard measure"))
} LIMIT 20000"""
url = "https://publications.europa.eu/webapi/rdf/sparql?" + urllib.parse.urlencode({"query": Q, "format": "application/sparql-results+json"})
rows = json.loads(S.get("eu_cellar_tdi.json", url, accept="application/sparql-results+json"))["results"]["bindings"]
eu = {}
for r in rows:
    eu.setdefault(r["celex"]["value"], {"celex": r["celex"]["value"], "date": r["date"]["value"][:10], "title": r["title"]["value"]})
eu = list(eu.values())


def eu_kind(t):
    t = t.lower()
    for k, p in [("correcting", r"^[^,]*correcting"), ("definitive", r"imposing a definitive|definitive (anti-dumping|countervailing) dut(y|ies)"),
                 ("provisional", r"provisional (anti-dumping|countervailing)"), ("extension_circumvention", r"extending|circumvention"),
                 ("terminating", r"terminating"), ("safeguard", r"safeguard"), ("amending", r"amending")]:
        if re.search(p, t):
            return k
    return "other"


EU_RX = re.compile(r"on imports of (.*?) originating in (.*?)(?:,| and terminating| following| as extended| and definitively| and collecting|$)", re.I)
eu_def = []
for e in eu:
    e["kind"] = eu_kind(e["title"])
    m = EU_RX.search(e["title"])
    if m:
        e["product"], e["countries"] = m.group(1), sorted(countries(m.group(2)))
    if e["kind"] == "definitive" and e.get("countries"):
        eu_def.append(e)
tl = sorted(len(e["title"]) for e in eu)
out["eu_cellar"] = {"regulations": len(eu), "date_range": [min(e["date"] for e in eu), max(e["date"] for e in eu)],
                    "per_year": dict(sorted(C(e["date"][:4] for e in eu).items())), "kinds": dict(C(e["kind"] for e in eu).most_common()),
                    "with_product_and_country_parsed": sum(1 for e in eu if e.get("countries")), "definitive_with_country": len(eu_def),
                    "title_chars": {"median": tl[len(tl) // 2], "max": tl[-1]}, "subject_countries_definitive": dict(C(c for e in eu_def for c in e["countries"]).most_common(10))}
eurlex = S.status("https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32026R0913")
out["eu_cellar"]["eur_lex_html_status"] = eurlex

# --- 4. UK Trade Remedies Authority public case list -----------------------------------------------------------------
page = S.get("uk_tra_cases.html", "https://www.trade-remedies.service.gov.uk/public/cases/").decode("utf-8", "replace")
uk = []
for r in re.findall(r"<tr.*?</tr>", page, flags=re.S)[1:]:
    cells = [visible(c) for c in re.findall(r"<td.*?</td>", r, flags=re.S)]
    txt = visible(r)
    m = re.search(r"No\.\s+([A-Z]{2}\d{4})\s+Case\s+(.*?)\s+Commodity\s+(.*?)\s+Country\s+(.*?)\s+Type\s+(.*?)\s+Initiated\s+(\d{4}-\d{2}-\d{2})", txt)
    if m:
        uk.append({"no": m.group(1), "case": m.group(2), "commodity": m.group(3), "country": m.group(4), "type": m.group(5), "initiated": m.group(6),
                   "closed": bool(re.search(r"\bClosed\b", txt)), "countries": sorted(countries(m.group(4)))})
out["uk_tra"] = {"cases": len(uk), "open": sum(1 for u in uk if not u["closed"]), "closed": sum(1 for u in uk if u["closed"]),
                 "initiated_range": [min(u["initiated"] for u in uk), max(u["initiated"] for u in uk)],
                 "types": dict(C(u["type"] for u in uk).most_common()), "case_prefixes": dict(C(u["no"][:2] for u in uk).most_common()),
                 "countries": dict(C(u["country"] for u in uk).most_common(10)), "licence_line_on_page": "Open Government Licence v3.0" in page}

# --- Join B: same product and subject country across jurisdictions (candidate) ---------------------------------------
def pairs(left, right, lp, rp):
    res = []
    for a in left:
        for b in right:
            common = set(a["countries"]) & set(b["countries"])
            if common and prod_match(lp(a), rp(b)):
                res.append((a, b, sorted(common)))
    return res


us_eu = pairs(imposed, eu_def, lambda o: o["product"], lambda e: e["product"])
uk_prod = lambda u: re.split(r"\s+(?:from|originating in)\s+", u["case"], flags=re.I)[0]
uk_eu = pairs(uk, eu_def, uk_prod, lambda e: e["product"])
uk_us = pairs(uk, imposed, uk_prod, lambda o: o["product"])
out["join_same_product_country"] = {
    "us_orders_x_eu_definitive": {"pairs": len(us_eu), "us_orders_matched": len({id(a) for a, _, _ in us_eu}), "us_orders_imposed": len(imposed),
                                  "eu_regulations_matched": len({b["celex"] for _, b, _ in us_eu}), "eu_definitive": len(eu_def)},
    "uk_cases_x_eu_definitive": {"pairs": len(uk_eu), "uk_cases_matched": len({a["no"] for a, _, _ in uk_eu}), "uk_cases": len(uk)},
    "uk_cases_x_us_orders": {"pairs": len(uk_us), "uk_cases_matched": len({a["no"] for a, _, _ in uk_us}), "uk_cases": len(uk)},
}
# Hand-check sample: 20 US-EU pairs (one per US order) with the US scope paragraph, 10 UK-US and 10 UK-EU pairs.
seen, hc = set(), {"us_eu": [], "uk_us": [], "uk_eu": []}
for a, b, c in random.sample(us_eu, len(us_eu)):
    if a["doc"]["document_number"] in seen or len(hc["us_eu"]) >= 20:
        continue
    seen.add(a["doc"]["document_number"])
    text = a.get("text") or govinfo(a["doc"])[0] or ""
    i = text.find("Scope of the Order")
    hc["us_eu"].append({"us_doc": a["doc"]["document_number"], "us_date": a["doc"]["publication_date"], "us_title": a["doc"]["title"],
                        "us_scope": text[i:i + 700] if i >= 0 else None, "eu_celex": b["celex"], "eu_date": b["date"], "eu_title": b["title"], "country": c})
for a, b, c in random.sample(uk_us, min(10, len(uk_us))):
    hc["uk_us"].append({"uk_no": a["no"], "uk_case": a["case"], "uk_commodity": a["commodity"], "uk_type": a["type"], "uk_initiated": a["initiated"],
                        "us_doc": b["doc"]["document_number"], "us_title": b["doc"]["title"], "country": c})
for a, b, c in random.sample(uk_eu, min(10, len(uk_eu))):
    hc["uk_eu"].append({"uk_no": a["no"], "uk_case": a["case"], "uk_commodity": a["commodity"], "uk_type": a["type"], "uk_initiated": a["initiated"],
                        "eu_celex": b["celex"], "eu_title": b["title"], "country": c})
json.dump(hc, open(os.path.join(os.environ.get("SCOUT_CACHE", "/tmp"), "trem_handcheck_sample.json"), "w"), indent=1, ensure_ascii=False)
out["join_same_product_country"]["handcheck_sample_sizes"] = {k: len(v) for k, v in hc.items()}

# --- 5. Parked members and terms -------------------------------------------------------------------------------------
cbsa = S.get("cbsa_mif.html", "https://www.cbsa-asfc.gc.ca/sima-lmsi/mif-mev/menu-eng.html").decode("utf-8", "replace")
cb_rows = re.findall(r"<tr.*?</tr>", cbsa[cbsa.find("<main"):], flags=re.S)[1:]
cb = [[visible(c) for c in re.findall(r"<t[dh].*?</t[dh]>", r, flags=re.S)] for r in cb_rows]
rb1 = visible(S.get("cbsa_rb1.html", "https://www.cbsa-asfc.gc.ca/sima-lmsi/mif-mev/rb1-eng.html").decode("utf-8", "replace"))
out["ca_cbsa"] = {"measure_rows": len(cb), "distinct_mif_codes": len({r[0] for r in cb if r}), "types": dict(C(r[2] for r in cb if len(r) > 2)),
                  "rb1_page_chars": len(rb1), "rb1_dates": len(re.findall(RX["date"], rb1)), "rb1_percent": len(re.findall(RX["duty_rate_percent"], rb1))}
out["status_checks"] = {u: S.status(u) for u in ["https://www.industry.gov.au/anti-dumping-commission",
                                                  "https://www.usitc.gov/trade_remedy/731_ad_701_cvd/investigations.htm",
                                                  "https://i-tip.wto.org/goods/"]}
out["terms"] = {
    "federal_register": T.check("t_fr.html", "https://www.federalregister.gov/reader-aids/using-federalregister-gov/understanding-the-federal-register",
                                ["programmatic access to these sites is limited to access to our extensive developer APIs"]),
    "govinfo": T.check("t_govinfo.html", "https://www.govinfo.gov/about/policies",
                       ["Copyright protection under this title is not available for any work of the United States Government"]),
    "eu_op": T.check("t_op.html", "https://op.europa.eu/en/web/about-us/legal-notices/publications-office-of-the-european-union-copyright",
                     ["This means that you can reuse it provided you acknowledge the source and indicate any changes you have made."]),
    "uk_tra": {"url": "https://www.trade-remedies.service.gov.uk/public/cases/", "quote": "All content is available under the Open Government Licence v3.0, except where otherwise stated",
               "found": "All content is available under the Open Government Licence v3.0 , except where otherwise stated" in visible(page)},
    "canada": T.check("t_canada.html", "https://www.canada.ca/en/transparency/terms.html",
                      ["Unless otherwise specified, you may not reproduce materials on this site, in whole or in part, for the purposes of commercial redistribution without prior written permission from the copyright administrator."]),
    "wto": T.check("t_wto.html", "https://www.wto.org/english/info_e/copyrights_permissions_e.htm",
                   ["Commercial use of materials from the website requires written permission from the WTO."]),
}
S.write(__file__, out)
