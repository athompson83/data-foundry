"""Round 44 (2026-12-20) scout: air-carrier-safety-bans (carriers or States banned or restricted for safety). Stdlib only.

Run from this directory: SCOUT_CACHE=<dir> python3 acban_measure.py  -> acban_measure.json

Members measured live:
  1. EU Air Safety List (European Commission, DG MOVE): the page, its Excel (Annex A full bans, Annex B restrictions)
     and the English PDF (the authentic-annex layout, read with the system `pdftotext` when present).
  2. Official Journal implementing regulations amending Regulation (EC) No 474/2006, through the Publications Office
     CELLAR SPARQL endpoint and the CELLAR content-negotiation URL for each act (EUR-Lex itself answered HTTP 202 with
     an empty body, a bot challenge, so it is only status-checked).
  3. UK Air Safety List (GOV.UK content API: prose sections per State and change history).
  4. EASA list of authorised Third Country Operators (Part-TCO status report PDF).
  5. Wikidata items carrying an ICAO airline designator (P230), via the SPARQL endpoint (CC0).
Status checks: FAA IASA results (faa.gov), ICAO Doc 8585 (ICAO store) and the ICAO API data service.
Carrier names are organisations; no personal names are read.
"""
import csv, html, io, json, re, shutil, subprocess, sys, unicodedata, urllib.parse
from collections import Counter

import scoutlib
from scoutlib import get, try_get, status, write, xlsx_rows
import termslib

out = {"round": "2026-12-20", "dataset": "air-carrier-safety-bans"}


def text(markup):
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", markup, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()


def get_lang(name, url, timeout=120):
    """scoutlib.get() with the headers CELLAR content negotiation needs (an XHTML/HTML manifestation in English)."""
    import hashlib, os, time, urllib.request
    path = os.path.join(scoutlib.CACHE, name) if scoutlib.CACHE else None
    if path and os.path.exists(path):
        body = open(path, "rb").read()
        scoutlib.REUSED.append(name)
    else:
        scoutlib.REQUESTS += 1
        req = urllib.request.Request(url, headers={"User-Agent": scoutlib.UA, "Accept": "text/html, application/xhtml+xml",
                                                   "Accept-Language": "eng"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
        time.sleep(0.5)
        if path:
            open(path, "wb").write(body)
    scoutlib.FETCHED[name] = {"url": url, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}
    return body


def pdftext(body):
    if not shutil.which("pdftotext"):
        return None
    return subprocess.run(["pdftotext", "-layout", "-", "-"], input=body, capture_output=True, timeout=120).stdout.decode("utf-8", "replace")


ALIAS = {
    "congo brazzaville": "congo", "republic of the congo": "congo",
    "democratic republic of the congo drc": "dr congo", "democratic republic of congo drc": "dr congo",
    "democratic republic of the congo": "dr congo",
    "democratic people s republic of korea": "north korea", "korea democratic people s republic of": "north korea",
    "russian federation": "russia", "iran islamic republic of": "iran", "united republic of tanzania": "tanzania",
    "viet nam": "vietnam", "people s republic of china": "china", "united states of america": "united states",
    "kingdom of the netherlands": "netherlands", "republic of moldova": "moldova", "turkiye": "turkey",
    "republic of korea": "south korea", "korea republic of": "south korea", "lao people s democratic republic": "laos",
    "syrian arab republic": "syria", "the gambia": "gambia", "kyrgyz republic": "kyrgyzstan",
}


def state(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z]+", " ", s).strip()
    s = re.sub(r"^the ", "", s)
    return ALIAS.get(s, s)


STOP = {"airlines", "airline", "airways", "air", "aviation", "company", "co", "ltd", "limited", "llc", "jsc", "joint", "stock",
        "the", "n", "v", "s", "a", "sa", "services", "service", "lda", "dba", "pvt", "inc", "corporation", "aircompany", "of"}


def name_key(s):
    """Normalised carrier-name key for review-only candidate matching (never a declared link)."""
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\(.*?\)", " ", s)
    toks = [t for t in re.findall(r"[a-z0-9]+", s) if t not in STOP]
    return " ".join(toks)


def aoc_key(s):
    """AOC number normalised for comparison: upper case, separators and leading 'AOC' / 'No' removed."""
    s = (s or "").upper()
    s = re.sub(r"^(AOC\s*(NO\.?)?\s*)", "", s.strip())
    return re.sub(r"[^A-Z0-9]", "", s)


# ---------------------------------------------------------------- 1. EU Air Safety List (DG MOVE)
EC = "https://transport.ec.europa.eu"
page = get("ec_page", f"{EC}/transport-themes/eu-air-safety-list_en").decode("utf-8", "replace")
pt = text(page)
links = sorted(set(re.findall(r'href="([^"]+)"', page)))
xlsx_url = next(EC + l for l in links if l.endswith("air-safety-list.xlsx"))
pdf_url = next(EC + l for l in links if "_en?filename=air-safety-list.pdf" in l)
m_list = re.search(r"EU air safety list (\d{1,2} \w+ \d{4})", pt)
facts = {k: (int(m.group(1)) if m else None) for k, m in {
    "updates_since_2006": re.search(r"(\d+) updates since 2006", pt),
    "airlines_currently_banned": re.search(r"(\d+) airlines currently banned", pt),
    "states_lacking_oversight": re.search(r"(\d+) States.{0,3} aviation authorities identified", pt)}.items()}
out["eu_page"] = {"list_dated": m_list.group(1) if m_list else None, "facts_and_figures": facts,
                  "celex_links": sorted({c for c in re.findall(r"CELEX:(\d{5}R\d{4})", page)}),
                  "pdf_languages": len({l for l in links if "Air%20Safety%20List" in l or "air-safety-list.pdf" in l})}

xb = get("ec_xlsx", xlsx_url)
annex_a, whole_state, current = [], [], None
for r in xlsx_rows(xb, 1):
    r = [c.strip() for c in r] + [""] * 4
    if r[0].startswith(("All air carriers certified", "The following air carriers certified")):
        current = r[3]
        whole_state.append({"state": r[3], "all_carriers": r[0].startswith("All"),
                            "exceptions_text": (re.search(r"with the exception of (.*?), including", r[0]) or [None, None])[1]})
        continue
    if r[3] and r[0] and not r[0].startswith(("Name of the legal", "DISCLAIMER", "ANNEX", "LIST OF")) and r[1] + r[2]:
        annex_a.append({"name": r[0], "aoc": r[1], "icao": r[2], "state": r[3], "under_state_entry": current == r[3]})
annex_b = []
for r in xlsx_rows(xb, 2):
    r = [c.strip() for c in r] + [""] * 7
    if r[0] and r[3] and not r[0].startswith(("Name of the legal", "DISCLAIMER", "ANNEX", "LIST OF")):
        annex_b.append({"name": r[0], "aoc": r[1], "icao": r[2], "state": r[3], "aircraft_type_restricted": r[4],
                        "registrations_restricted": r[5], "state_of_registry": r[6]})
icao_re = re.compile(r"^[A-Z]{3}$")
eu_all = annex_a + annex_b
out["eu_xlsx"] = {
    "annex_a_carriers": len(annex_a), "annex_b_carriers": len(annex_b),
    "annex_a_individually_listed_outside_state_entries": sum(1 for c in annex_a if not c["under_state_entry"]),
    "state_entries": len(whole_state), "state_entries_all_carriers": sum(1 for s in whole_state if s["all_carriers"]),
    "state_entries_detail": whole_state,
    "states_with_listed_carriers": len({state(c["state"]) for c in eu_all}),
    "by_state": Counter(c["state"] for c in eu_all).most_common(),
    "with_valid_icao": sum(1 for c in eu_all if icao_re.match(c["icao"])),
    "icao_unknown_or_blank": sum(1 for c in eu_all if not icao_re.match(c["icao"])),
    "with_aoc": sum(1 for c in eu_all if c["aoc"] and c["aoc"].lower() != "unknown"),
    "aoc_digits_only": sum(1 for c in eu_all if re.fullmatch(r"\d+", c["aoc"])),
    "annex_b": annex_b,
}

pb = get("ec_pdf_en", pdf_url)
ptxt = pdftext(pb)
if ptxt is not None:
    toks = set(re.findall(r"\b[A-Z]{3}\b", ptxt))
    pdf_aoc = {}
    for c in eu_all:
        if re.fullmatch(r"\d+", c["aoc"]):
            m = re.search(re.escape(c["name"][:20]) + r"\s{2,}(0*" + c["aoc"] + r")\b", ptxt)
            pdf_aoc[c["name"]] = m.group(1) if m else None
    out["eu_pdf"] = {
        "pages": ptxt.count("\f") + (0 if ptxt.endswith("\f") else 1), "chars": len(ptxt),
        "xlsx_icao_codes_found_in_pdf": sum(1 for c in eu_all if icao_re.match(c["icao"]) and c["icao"] in toks),
        "xlsx_icao_codes": sum(1 for c in eu_all if icao_re.match(c["icao"])),
        "numeric_aoc_in_xlsx_with_leading_zeros_in_pdf": {k: v for k, v in pdf_aoc.items() if v and v != v.lstrip("0")},
        "footnote_markers": len(re.findall(r"^\s*\d+\s+[A-Z][a-z]", ptxt, flags=re.M)),
        "legal_notice_present": "LEGAL NOTICE" in ptxt,
    }
else:
    out["eu_pdf"] = {"pdftotext": False}

# ---------------------------------------------------------------- 2. Official Journal amending acts via CELLAR
SPARQL_OP = "https://publications.europa.eu/webapi/rdf/sparql"
q = ('PREFIX cdm: <http://publications.europa.eu/ontology/cdm#> SELECT DISTINCT ?celex ?date WHERE { '
     '?act cdm:resource_legal_amends_resource_legal ?base . '
     '?base cdm:resource_legal_id_celex "32006R0474"^^<http://www.w3.org/2001/XMLSchema#string> . '
     '?act cdm:resource_legal_id_celex ?celex . OPTIONAL { ?act cdm:work_date_document ?date } } ORDER BY ?date ?celex')
acts_csv = get("cellar_amending_acts", SPARQL_OP + "?" + urllib.parse.urlencode({"query": q, "format": "text/csv"}))
acts = [(r["celex"], r["date"]) for r in csv.DictReader(io.StringIO(acts_csv.decode("utf-8")))]
acts = [("32006R0474", "2006-03-22")] + acts
act_text, act_err = {}, {}
for celex, date in acts:
    try:
        body = get_lang(f"cellar_{celex}", f"https://publications.europa.eu/resource/celex/{celex}")
    except Exception as e:
        act_err[celex] = getattr(e, "code", None) and f"HTTP {e.code}" or type(e).__name__
        continue
    s = body.decode("utf-8", "replace")
    if not s.lstrip().startswith("<"):
        act_err[celex] = "not html"
        continue
    act_text[celex] = text(s)
latest = acts[-1][0]
lt = act_text.get(latest, "")
recitals = re.findall(r"\(\d+\) ", lt.split("HAS ADOPTED THIS REGULATION")[0]) if lt else []
first_seen = {}
for c in eu_all:
    nk = c["name"].upper()
    for celex, date in acts:
        if nk in act_text.get(celex, "").upper():
            first_seen[c["name"]] = (celex, date)
            break
by_year = Counter(d[:4] for _, d in acts)
out["oj_acts"] = {
    "amending_acts_listed": len(acts) - 1, "with_base_regulation": len(acts), "fetched_html": len(act_text), "errors": act_err,
    "dates": [acts[0][1], acts[-1][1]], "by_year": dict(sorted(by_year.items())), "latest": acts[-1],
    "latest_chars": len(lt), "latest_recitals": len(recitals),
    "chars_total": sum(len(t) for t in act_text.values()),
    "chars_median": sorted(len(t) for t in act_text.values())[len(act_text) // 2] if act_text else None,
    "latest_icao_codes_matching_xlsx": sum(1 for c in eu_all if icao_re.match(c["icao"]) and re.search(r"\b" + c["icao"] + r"\b", lt)),
    "xlsx_icao_codes": sum(1 for c in eu_all if icao_re.match(c["icao"])),
    "latest_aoc_matching_xlsx": sum(1 for c in eu_all if c["aoc"] and c["aoc"].lower() != "unknown" and c["aoc"] in lt),
    "carriers_with_name_in_an_act": len(first_seen),
    "first_act_naming_carrier_by_year": dict(sorted(Counter(d[:4] for _, d in first_seen.values()).items())),
    "first_act_naming_carrier_sample": {k: first_seen[k] for k in sorted(first_seen)[:12]},
}

# ---------------------------------------------------------------- 3. UK Air Safety List (GOV.UK content API)
uk = json.loads(get("uk_content", "https://www.gov.uk/api/content/guidance/uk-air-safety-list"))
body = uk["details"]["body"]
parts = re.split(r'<h2 id="[^"]*">(.*?)</h2>', body)
uk_states, uk_carriers = [], []
for i in range(1, len(parts), 2):
    st, sec = html.unescape(parts[i]).strip(), parts[i + 1]
    if "certified by the authorities" not in sec:
        continue  # guidance sections (why, advice, disclaimer), not a State entry
    blocks = re.split(r"<h[34][^>]*>(.*?)</h[34]>", sec)
    permitted = False
    entry = {"state": st, "all_carriers": bool(re.search(r"all airlines certified", sec, flags=re.I)),
             "other_than_exceptions": "Other than the exception" in sec,
             "banned_listed": 0, "permitted_listed": 0}
    for j, blk in enumerate(blocks):
        if j % 2 == 1:
            permitted = "ermitted" in blk
            continue
        if "are permitted to operate" in blk or "are exempt from the restrictions" in blk:
            permitted = True
        for li in re.findall(r"<li>(.*?)</li>", blk, flags=re.S):
            nm = text(li)
            restr = bool(re.search(r"with the exception|when operating|are banned", nm, flags=re.I))
            uk_carriers.append({"state": st, "name": nm, "permitted": permitted, "restriction_text": restr})
            entry["permitted_listed" if permitted else "banned_listed"] += 1
    uk_states.append(entry)
uk_banned = [c for c in uk_carriers if not c["permitted"]]
out["uk_list"] = {
    "first_published": uk.get("first_published_at"), "public_updated_at": uk.get("public_updated_at"),
    "change_history": uk["details"].get("change_history"),
    "body_chars": len(text(body)), "state_sections": len(uk_states),
    "all_carriers_state_bans": sum(1 for s in uk_states if s["all_carriers"]),
    "named_banned_carriers": len(uk_banned), "named_permitted_or_exempt": sum(1 for c in uk_carriers if c["permitted"]),
    "entries_with_restriction_text": [c["name"] for c in uk_carriers if c["restriction_text"]],
    "states": uk_states, "icao_codes_in_body": len(re.findall(r"\b[A-Z]{3}\b", text(body))),
}

# ---------------------------------------------------------------- 4. EASA Part-TCO authorised operators
tb = get("easa_tco_pdf", "https://www.easa.europa.eu/download/tco-lists/TCO%20Status%20Report.pdf")
tt = pdftext(tb) or ""
tco = []
for line in tt.splitlines():
    m = re.search(r"\s([A-Z]{3})-(\d{4})\s*$", line)
    if not m or not re.match(r"\S", line):
        continue
    cols = re.split(r"\s{2,}", line.strip())
    if len(cols) < 3:
        continue
    tco.append({"state": cols[0], "name": cols[1], "aoc": cols[-2], "tco_code": cols[-1], "iso3": m.group(1)})
upd = re.search(r"Last updated on: (\S+ \S+)", tt)
out["easa_tco"] = {"rows_with_tco_code": len(tco), "distinct_tco_codes": len({t["tco_code"] for t in tco}),
                   "states": len({t["iso3"] for t in tco}), "last_updated": upd.group(1) if upd else None,
                   "pages": tt.count("\f"), "top_states": Counter(t["state"] for t in tco).most_common(8),
                   "icao_codes_present": False}

# ---------------------------------------------------------------- 5. Wikidata airline ICAO designators (P230)
wq = ('SELECT ?item ?icao ?countryLabel ?itemLabel ?dissolved WHERE { ?item wdt:P230 ?icao . '
      'OPTIONAL { ?item wdt:P17 ?country } OPTIONAL { ?item wdt:P576 ?dissolved } '
      'SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } }')
wb = get("wikidata_p230", "https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": wq}), accept="text/csv")
wd = {}
for r in csv.DictReader(io.StringIO(wb.decode("utf-8"))):
    wd.setdefault(r["icao"].strip().upper(), {}).setdefault(r["item"].rsplit("/", 1)[-1], r)
out["wikidata"] = {"distinct_icao_values": len(wd), "items": len({q for v in wd.values() for q in v}),
                   "icao_values_well_formed": sum(1 for k in wd if icao_re.match(k)),
                   "icao_values_on_several_items": sum(1 for v in wd.values() if len(v) > 1),
                   "items_with_dissolution_date": len({q for v in wd.values() for q, r in v.items() if r["dissolved"]})}

# ---------------------------------------------------------------- Joins
# J1: EU ICAO three-letter designator = Wikidata P230 (declared identifier)
j1 = []
for c in eu_all:
    if not icao_re.match(c["icao"]):
        continue
    hits = wd.get(c["icao"], {})
    same_state = [q for q, r in hits.items() if state(r["countryLabel"]) == state(c["state"])]
    j1.append({"icao": c["icao"], "eu_name": c["name"], "eu_state": c["state"], "wikidata_items": len(hits),
               "same_state_items": same_state,
               "wikidata": [(q, r["itemLabel"], r["countryLabel"], r["dissolved"][:10]) for q, r in sorted(hits.items())]})
out["join_eu_icao_wikidata"] = {
    "eu_with_icao": len(j1), "matched": sum(1 for x in j1 if x["wikidata_items"]),
    "matched_same_state": sum(1 for x in j1 if x["same_state_items"]),
    "matched_only_other_state": [x for x in j1 if x["wikidata_items"] and not x["same_state_items"]],
    "matched_several_items": sum(1 for x in j1 if x["wikidata_items"] > 1),
    "unmatched": [(x["icao"], x["eu_name"], x["eu_state"]) for x in j1 if not x["wikidata_items"]],
    "rows": j1,
}

# J2: EU AOC number = EASA TCO AOC number within the same State (declared identifier, scoped by State)
tco_by = {}
for t in tco:
    tco_by.setdefault((state(t["state"]), aoc_key(t["aoc"])), []).append(t)
j2 = [{"eu": c["name"], "state": c["state"], "aoc": c["aoc"], "tco": tco_by[(state(c["state"]), aoc_key(c["aoc"]))]}
      for c in eu_all if aoc_key(c["aoc"]) and (state(c["state"]), aoc_key(c["aoc"])) in tco_by]
eu_states_all = {state(s["state"]) for s in whole_state if s["all_carriers"]}
tco_in_banned_states = [t for t in tco if state(t["state"]) in eu_states_all]
eu_names = {name_key(c["name"]) for c in eu_all}
out["join_eu_aoc_tco"] = {
    "eu_with_aoc": sum(1 for c in eu_all if aoc_key(c["aoc"]) and c["aoc"].lower() != "unknown"),
    "matched_same_state_aoc": len(j2), "matches": j2,
    "tco_rows_in_states_under_eu_all_carrier_entries": [(t["state"], t["name"], t["aoc"], t["tco_code"]) for t in tco_in_banned_states],
    "tco_name_key_equal_to_eu_listed_name_key": [(t["state"], t["name"], t["tco_code"]) for t in tco if name_key(t["name"]) in eu_names],
}

# J3/J4: EU list vs UK list. State level (State names normalised) and carrier level (name key within the same State).
eu_state_set = {state(s["state"]) for s in whole_state if s["all_carriers"]}
uk_state_all = {state(s["state"]) for s in uk_states if s["all_carriers"]}
uk_state_any = {state(s["state"]) for s in uk_states}
eu_state_any = {state(c["state"]) for c in eu_all} | eu_state_set
out["join_eu_uk_states"] = {
    "eu_all_carrier_states": sorted(eu_state_set), "uk_all_carrier_states": sorted(uk_state_all),
    "both_all_carrier": sorted(eu_state_set & uk_state_all),
    "eu_only_all_carrier": sorted(eu_state_set - uk_state_all), "uk_only_all_carrier": sorted(uk_state_all - eu_state_set),
    "states_with_any_entry_eu": len(eu_state_any), "states_with_any_entry_uk": len(uk_state_any),
    "states_with_any_entry_both": sorted(eu_state_any & uk_state_any),
}
eu_key = {}
for c in eu_all:
    eu_key.setdefault((state(c["state"]), name_key(c["name"])), []).append(c)
j3 = []
for u in uk_carriers:
    k = (state(u["state"]), name_key(re.split(r",\s*with the exception", u["name"])[0]))
    if k in eu_key:
        e = eu_key[k][0]
        j3.append({"uk": u["name"], "uk_permitted": u["permitted"], "eu": e["name"], "eu_icao": e["icao"], "eu_aoc": e["aoc"], "state": e["state"],
                   "eu_annex": "B" if e in annex_b else "A"})
out["join_eu_uk_carriers"] = {"uk_named": len(uk_carriers), "uk_named_banned": len(uk_banned), "eu_carriers": len(eu_all),
                              "matched_name_key_same_state": len(j3),
                              "matched_banned_on_both": sum(1 for x in j3 if not x["uk_permitted"]), "matches": j3,
                              "uk_unmatched": [(u["state"], u["name"]) for u in uk_carriers
                                               if (state(u["state"]), name_key(re.split(r",\s*with the exception", u["name"])[0])) not in eu_key]}

# J5: UK carrier name within State -> Wikidata label within country (review-only; would give the UK list ICAO codes)
wd_key = {}
for code, items in wd.items():
    for q, r in items.items():
        wd_key.setdefault((state(r["countryLabel"]), name_key(r["itemLabel"])), set()).add((q, code, r["itemLabel"]))
j5 = [{"uk": u["name"], "state": u["state"], "wikidata": sorted(wd_key[k])} for u in uk_carriers
      for k in [(state(u["state"]), name_key(re.split(r",\s*with the exception", u["name"])[0]))] if k in wd_key]
out["join_uk_name_wikidata"] = {"uk_named": len(uk_carriers), "matched": len(j5), "matches": j5}

# ---------------------------------------------------------------- Status checks for parked members, and terms
out["status_checks"] = {
    "faa_iasa_results": status("https://www.faa.gov/about/initiatives/iasa/results"),
    "faa_iasa": status("https://www.faa.gov/about/initiatives/iasa"),
    "faa_home": status("https://www.faa.gov/"),
    "eurlex_celex_latest": status(f"https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:{latest}"),
    "icao_api_data_service_page": status("https://www.icao.int/safety/iStars/Pages/API-Data-Service.aspx"),
}
store = get("icao_store_8585", "https://store.icao.int/en/catalogsearch/result/?q=8585").decode("utf-8", "replace")
m = re.search(r"(Designators for Aircraft Operating Agencies[^<]{0,120}?\(Doc 8585/\d+\)).{0,400}?(USD [\d,.]+)", text(store))
out["icao_doc8585_store"] = {"title": m.group(1) if m else None, "price": m.group(2) if m else None}
ds = get("icao_dataservices", "https://dataservices.icao.int/default.aspx").decode("utf-8", "replace")
out["icao_dataservices_requires_key"] = "Enter a valid API key" in text(ds)

out["terms"] = {
    "ec": termslib.check("terms_ec", "https://commission.europa.eu/legal-notice_en", [
        "Unless otherwise indicated (e.g. in individual copyright notices), content owned by the EU on this website is licensed under the Creative Commons Attribution 4.0 International (CC BY 4.0) licence",
        "This means that reuse is allowed, provided appropriate credit is given and changes are indicated."]),
    "op": termslib.check("terms_op", "https://op.europa.eu/en/web/about-us/legal-notices/publications-office-of-the-european-union-copyright",
                         ["The editorial content of this website, which is owned by the EU, is licensed under the Creative Commons Attribution 4.0 International licence",
                          "This means that you can reuse it provided you acknowledge the source and indicate any changes you have made."],
                         keywords=("reuse", "reproduc", "Official Journal")),
    "gov_uk": termslib.check("terms_govuk", "https://www.gov.uk/help/terms-conditions", [
        "You can reproduce content published on GOV.UK under the OGL as long as you follow the licence’s conditions."]),
    "easa": termslib.check("terms_easa", "https://www.easa.europa.eu/en/copyright-disclaimer", [
        "Reproduction is authorised, provided the source is acknowledged, save where otherwise stated."]),
    "wikidata": termslib.check("terms_wikidata", "https://www.wikidata.org/wiki/Wikidata:Copyright", [
        "All structured data from the main, Property, Lexeme, and EntitySchema namespaces is available under the Creative Commons CC0 License"]),
}

write(__file__, out)
