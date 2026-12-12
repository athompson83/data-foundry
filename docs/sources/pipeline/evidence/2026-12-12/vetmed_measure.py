"""Round 41 (2026-12-12) screening: veterinary-medicines (one authorised veterinary medicinal product).

Members measured: FDA Animal Drugs @ FDA (Green Book applications, NADA/ANADA, with label indication and withdrawal
text), openFDA animal and veterinary adverse events (registration numbers that carry the NADA/ANADA), EMA medicines
register (veterinary rows, indication text), EU Union Product Database public site (medicine index and product
pages), Health Canada Drug Product Database (veterinary class, DIN), APVMA PubCRIS (veterinary products), and the
UK VMD Product Information Database (reachability only).
Joins: NADA/ANADA application number (openFDA -> Animal Drugs @ FDA, declared, same publisher); brand name +
shared active ingredient across FDA, Health Canada, EMA and APVMA (candidates, hand-checked in vetmed_handcheck.json).
Run: SCOUT_CACHE=<scratch dir> python3 -I -B vetmed_measure.py  (stdlib only; writes vetmed_measure.json).
Holders are companies; FDA sponsor street addresses are not kept."""
import collections, csv, hashlib, html, io, json, os, random, re, sys, time, unicodedata, urllib.request, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as S
import termslib as T

out = {"run_date": "2026-12-12"}
rnd = random.Random(20261212)


def fold(s):
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def text(b):
    t = b.decode("utf-8", "replace")
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", t, flags=re.S)
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t))).strip()


def post_json(name, url, payload, timeout=300):
    path = os.path.join(S.CACHE, name) if S.CACHE else None
    if path and os.path.exists(path):
        body = open(path, "rb").read()
        S.REUSED.append(name)
    else:
        S.REQUESTS += 1
        req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"User-Agent": S.UA, "Content-Type": "application/json", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
        time.sleep(0.5)
        if path:
            open(path, "wb").write(body)
    S.FETCHED[name] = {"url": url, "post_json": {k: v for k, v in payload.items() if v is not None}, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}
    return body


SALTS = set("hydrochloride hcl sodium potassium calcium magnesium sulfate sulphate phosphate acetate maleate tartrate citrate besylate mesylate "
            "succinate propionate dipropionate benzoate chloride bromide disodium trihydrate monohydrate dihydrate hydrate anhydrous base as and with "
            "free acid hydrobromide fumarate lactate gluconate pamoate embonate tosylate decanoate valerate cypionate".split())


def ing_keys(s):
    """Normalised active-ingredient keys: lowercase, accents folded, salt words dropped, first remaining word."""
    keys = set()
    for part in re.split(r"[;,/+]| and |\n", fold(s)):
        words = [w for w in re.findall(r"[a-z][a-z-]{3,}", part) if w not in SALTS]
        if words:
            keys.add(words[0][:9])
    return keys


BRAND_STOP = set("injection injectable tablets tablet chewable chewables solution suspension oral topical for dogs cats cattle swine horses sheep "
                 "the and with plus spot spot-on pour-on premix powder medicated feed type sterile soluble flavored flavoured liquid paste gel".split())


def brand_key(s):
    for w in re.findall(r"[a-z][a-z'-]{3,}", fold(re.sub(r"[®™©]", " ", s or ""))):
        if w not in BRAND_STOP:
            return w
    return None


# --- 1. FDA Animal Drugs @ FDA -----------------------------------------------------------------------------
ADA = "https://animaldrugsatfda.fda.gov/adafda/app/search/public/"
crit = {"basicSearchTerm": None, "applicationNumber": None, "sponsorName": None, "activeIngredientName": None, "applicationStatusCode": None,
        "applicationStatusValue": None, "indication": None, "proprietaryName": None, "doseFormName": None, "routeName": None, "speciesName": None,
        "isExact": False, "sortField": "applicationNumber", "sortDirection": "false", "pageSize": 5000, "pageNumber": 1}
fda = json.loads(post_json("ada_all.json", ADA + "advancedSearch", crit))
apps = fda["content"]
monthly = json.loads(S.get("ada_monthly.json", ADA + "monthlyUpdates"))
mfiles = sorted((y["year"], m["gmuMonth"]) for y in monthly for m in y["monthlyUpdatesDTO"])
appnum = lambda a: f'{a["applicationType"]}{int(a["applicationNumber"]):06d}' if a.get("applicationType") and a.get("applicationNumber") is not None else None
num_set = {appnum(a) for a in apps if appnum(a)}
fda_out = {
    "rows": fda["totalElements"], "rows_read": len(apps), "distinct_application_numbers": len(num_set),
    "by_type_status": {f"{k[0]}/{k[1]}": v for k, v in collections.Counter((a["applicationType"], a["applicationStatusCode"]) for a in apps).items()},
    "distinct_sponsors": len({a["sponsorName"] for a in apps}), "distinct_active_ingredient_strings": len({a["activeIngredientName"] for a in apps}),
    "monthly_green_book_updates": {"files": len(mfiles), "first": f"{mfiles[0][0]}-{mfiles[0][1]:02d}", "latest": f"{mfiles[-1][0]}-{mfiles[-1][1]:02d}"},
}
approved = [a for a in apps if a["applicationStatusCode"] == "A"]
sample = rnd.sample(approved, 60)
fh = collections.Counter()
ind_chars, wd_chars, ok = [], [], 0
for a in sample:
    body, err = S.try_get(f"ada_prev_{a['applicationId']}.json", ADA + f"retrievePreviewBean/{a['applicationId']}")
    if body is None:
        continue
    ok += 1
    b = json.loads(body)
    props = b.get("proprietaryPreviewBean") or []
    inds = [x.get("indication") or "" for p in props for h in (p.get("ailHeader") or []) for x in (h.get("ails") or [])]
    wds = [re.sub(r"<[^>]+>", " ", w) for p in props for w in (p.get("withdrawals") or [])]
    fh["species"] += any(p.get("species") for p in props)
    fh["indication_text"] += any(i.strip() for i in inds)
    fh["dosage_text"] += any((x.get("dosageAmount") or "").strip() for p in props for h in (p.get("ailHeader") or []) for x in (h.get("ails") or []))
    fh["withdrawal_text"] += any(w.strip() for w in wds)
    fh["withdrawal_days_or_hours"] += any(re.search(r"\b\d+\s*(?:days?|hours?)\b", w) for w in wds)
    fh["specifications_text"] += any((p.get("specifications") or "").strip() for p in props)
    fh["ingredient_tolerance_text"] += any((i.get("activeIngredientTolerance") or "").strip() for i in (b.get("ingredientsPreviewBean") or []))
    fh["marketing_status_rx_otc_vfd"] += any(p.get("statusDescription") for p in props)
    ind_chars.append(sum(len(i) for i in inds))
    wd_chars.append(sum(len(w) for w in wds))
fda_out["preview_sample"] = {"seed": 20261212, "approved_sampled": len(sample), "read": ok, "field_hits": dict(fh),
                             "indication_chars_median": sorted(ind_chars)[len(ind_chars) // 2], "withdrawal_chars_total": sum(wd_chars)}
FDA_Q = ["They are in the public domain and may be republished, reprinted and otherwise used freely by anyone without the need to obtain permission from FDA."]
fda_out["terms"] = T.check("fda_policies.html", "https://www.fda.gov/about-fda/about-website/website-policies", FDA_Q)
out["fda_animal_drugs"] = fda_out

# --- 2. openFDA animal and veterinary adverse events: registration numbers -----------------------------------
ev = json.loads(S.get("ofda_regs.json", "https://api.fda.gov/animalandveterinary/event.json?count=drug.manufacturer.registration_number&limit=1000"))
terms_ = ev["results"]
tot = json.loads(S.get("ofda_total.json", "https://api.fda.gov/animalandveterinary/event.json?limit=1"))["meta"]
REG = re.compile(r"^[A-Z]{3}-[A-Z]+-([NA])(\d{6})$")
hit = [t for t in terms_ if REG.match(t["term"])]
res = [t for t in hit if "".join(REG.match(t["term"]).groups()) in num_set]
out["openfda_ae"] = {
    "reports_total": tot["results"]["total"], "last_updated": tot["last_updated"], "registration_terms_read": len(terms_), "drug_entries_in_those_terms": sum(t["count"] for t in terms_),
    "prefix_counts": dict(collections.Counter(t["term"][:13] for t in terms_).most_common(8)),
    "terms_with_nada_anada": len(hit), "terms_resolving_to_ada_application": len(res),
    "drug_entries_resolving": sum(t["count"] for t in res), "drug_entries_with_nada_anada": sum(t["count"] for t in hit),
}
OFDA_Q = ["public domain by waiving all rights to the work worldwide under copyright law, including all related and neighboring rights, to the extent allowed by law."]
out["openfda_ae"]["terms"] = T.check("ofda_license.html", "https://open.fda.gov/license/", OFDA_Q)

# --- 3. EMA medicines register, veterinary rows ---------------------------------------------------------------
rows = S.xlsx_rows(S.get("ema_medicines.xlsx", "https://www.ema.europa.eu/en/documents/report/medicines-output-medicines-report_en.xlsx"))
hi = next(i for i, r in enumerate(rows) if r and r[0] == "Category")
H = [h.replace("\n", " ") for h in rows[hi]]
ema = [dict(zip(H, r + [""] * (len(H) - len(r)))) for r in rows[hi + 1:] if r and r[0]]
vet = [r for r in ema if r["Category"] == "Veterinary"]
va = [r for r in vet if r["Medicine status"] == "Authorised"]
ind = sorted(len(r["Therapeutic indication"]) for r in va)
out["ema_register"] = {
    "generated": rows[0][3] if len(rows[0]) > 3 else None, "rows": len(ema), "veterinary_rows": len(vet),
    "veterinary_by_status": dict(collections.Counter(r["Medicine status"] for r in vet)),
    "authorised_with_indication": sum(1 for r in va if r["Therapeutic indication"].strip()), "indication_chars_median": ind[len(ind) // 2] if ind else 0,
    "authorised_with_species": sum(1 for r in va if r["Species (veterinary)"].strip()), "authorised_with_atcvet": sum(1 for r in va if r["ATCvet code (veterinary)"].strip()),
    "authorised_with_product_number_EMEA_V_C": sum(1 for r in va if re.match(r"EMEA/V/C/\d{6}", r["EMA product number"])),
    "withdrawal_period_in_indication": sum(1 for r in va if re.search(r"withdrawal period", r["Therapeutic indication"], re.I)),
    "authorised_with_holder": sum(1 for r in va if r["Marketing authorisation developer / applicant / holder"].strip()),
    "authorised_with_active_substance": sum(1 for r in va if r["Active substance"].strip()),
    "authorised_with_epar_url": sum(1 for r in va if r["Medicine URL"].startswith("https://")),
    "newest_last_updated": max((("/".join(reversed(r["Last updated date"].split("/")))) for r in vet if r["Last updated date"]), default=None),
}
EMA_Q = ["Information and documents made available on EMA's webpages are public and may be reproduced and / or distributed, totally or in part, irrespective of the means and / or the formats used, for non-commercial and commercial purposes, provided that EMA is always acknowledged as the source of the material."]
out["ema_register"]["terms"] = T.check("ema_legal.html", "https://www.ema.europa.eu/en/about-us/legal-notice", EMA_Q)

# --- 4. Union Product Database public site ---------------------------------------------------------------
UPD = "https://medicines.health.europa.eu/veterinary/en/"
UPD_429 = collections.Counter()


def upd_get(name, url):
    """The UPD site answers HTTP 429 to bursts: wait 5 s between requests and retry twice after 45 s."""
    for attempt in range(3):
        body, err = S.try_get(name, url)
        time.sleep(5)
        if err != "HTTP 429":
            return body, err
        UPD_429[name.split("_")[1]] += 1
        time.sleep(45)
    return body, err
letters, ids = {}, []
for L in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
    body, err = upd_get(f"upd_index_{L}.html", UPD + f"medicine-index/{L}")
    if body is None:
        letters[L] = err
        continue
    t = body.decode("utf-8", "replace")
    m = re.search(r"Starting with \S(?:&quot;|\")?" + L + r"\S*\s*\((\d+)\)", html.unescape(re.sub(r"<[^>]+>", " ", t)))
    letters[L] = int(m.group(1)) if m else None
    ids += sorted(set(re.findall(r'href="/veterinary/en/(\d{12})"', t)))
counted = sum(v for v in letters.values() if isinstance(v, int))
psample = random.Random(20261212).sample(ids, min(20, len(ids)))
UF = {"authorisation_number_given": r"Authorisation number : (?!This information is not available)\S", "holder": r"Marketing authorisation holder : \S",
      "target_species": r"Target species : \S", "active_substance": r"Active substance : \S", "atcvet": r"\bQ[A-Z]\d{2}[A-Z]{0,2}\d{0,2}\b",
      "authorisation_status_valid": r"Authorisation status : Valid", "responsible_authority": r"Responsible authority : \S",
      "product_information_pdf": r"Product information", "authorised_in_more_than_one_country": None}
uh, uok, auths, fails = collections.Counter(), 0, collections.Counter(), 0
for pid in psample:
    if fails >= 3:  # stop after three products in a row are refused even after the retries
        uh["not_requested_after_rate_limit"] += 1
        continue
    body, err = upd_get(f"upd_p_{pid}.html", UPD + pid)
    if body is None:
        uh["error_" + err] += 1
        fails += 1
        continue
    fails = 0
    uok += 1
    t = text(body)
    for k, p in UF.items():
        if p:
            uh[k] += bool(re.search(p, t))
    m = re.search(r"Authorised in: (.*?) (?:Available in|Package description|Additional information)", t)
    uh["authorised_in_more_than_one_country"] += bool(m and len(m.group(1).split(" ")) > 1)
    ra = re.search(r"Responsible authority : (.{3,80}?) (?:Authorisation number|Date of)", t)
    if ra:
        auths[ra.group(1)] += 1
out["upd"] = {"http_429_retries": dict(UPD_429), "index_letter_counts": letters, "index_entries_counted": counted, "product_ids_on_index_first_pages": len(ids),
              "product_page_sample": {"seed": 20261212, "sampled": len(psample), "read": uok, "field_hits": dict(uh), "responsible_authorities": dict(auths.most_common(10))}}

# --- 5. Health Canada Drug Product Database, veterinary class --------------------------------------------
def dpd(name, url):
    z = zipfile.ZipFile(io.BytesIO(S.get(name, url)))
    rd = lambda f: list(csv.reader(io.StringIO(z.read(f).decode("latin-1"))))
    return rd
rd = dpd("dpd_allfiles.zip", "https://www.canada.ca/content/dam/hc-sc/documents/services/drug-product-database/allfiles.zip")
drug = {r[0]: r for r in rd("drug.txt")}
hcv = {k: r for k, r in drug.items() if r[2] == "Veterinary"}
ingr = collections.defaultdict(list)
for r in rd("ingred.txt"):
    if r[0] in hcv:
        ingr[r[0]].append(r[2])
comp = {r[0]: r[3] for r in rd("comp.txt") if r[0] in hcv}
spec = collections.defaultdict(set)
for r in rd("vet.txt"):
    if r[0] in hcv:
        spec[r[0]].add(r[1])
stat = {r[0]: r[2] for r in rd("status.txt") if r[0] in hcv and r[1] == "Y"}
out["hc_dpd"] = {"extract": "allfiles.zip (marketed products)", "products": len(drug), "veterinary_products": len(hcv),
                 "veterinary_with_din": sum(1 for r in hcv.values() if re.fullmatch(r"\d{8}", r[3])), "veterinary_with_species": sum(1 for k in hcv if spec[k]),
                 "species_top": dict(collections.Counter(s for k in hcv for s in spec[k]).most_common(8)), "veterinary_current_status": dict(collections.Counter(stat.values())),
                 "veterinary_distinct_companies": len(set(comp.values())), "newest_last_update": max((r[9] for r in hcv.values()), key=lambda d: time.strptime(d, "%d-%b-%Y") if d else time.gmtime(0))}
OGL_Q = ["You are free to: Copy, modify, publish, translate, adapt, distribute or otherwise use the Information in any medium, mode or format for any lawful purpose."]
out["hc_dpd"]["terms"] = T.check("ogl_canada.html", "https://open.canada.ca/en/open-government-licence-canada", OGL_Q)

# --- 6. APVMA PubCRIS, veterinary products -----------------------------------------------------------------
B = "https://data.gov.au/data/dataset/0de37904-43e0-4814-b21b-5b64fafefe6f/resource/"
prod = list(csv.DictReader(io.StringIO(S.get("apvma_product.csv", B + "b4bb5394-b60b-4602-8bde-2e206ffc498f/download/product.csv").decode("latin-1"))))
pcon = list(csv.DictReader(io.StringIO(S.get("apvma_prodcon.csv", B + "eb08d8fc-bb61-4191-9a4b-a20ee44dac1f/download/prodcon.csv").decode("latin-1"))))
cons = {r["ccode"].strip(): r["cname"] for r in csv.DictReader(io.StringIO(S.get("apvma_constit.csv", B + "de913672-c51a-483a-b467-f2f9df51f671/download/constit.csv").decode("latin-1")))}
apv = {r["pcode"]: r for r in prod if r["prodtype"] in ("V", "VM", "VP")}
apv_ing = collections.defaultdict(list)
for r in pcon:
    if r["pcode"] in apv and r["ctype"].strip() == "A":
        apv_ing[r["pcode"]].append(cons.get(r["ccode"].strip(), ""))
out["apvma"] = {"products": len(prod), "veterinary_products": len(apv), "veterinary_by_type": dict(collections.Counter(r["typedesc"] for r in apv.values())), "veterinary_by_regcode": dict(collections.Counter(r["regcode"] for r in apv.values())),
                "veterinary_with_active_constituent": sum(1 for k in apv if apv_ing[k]), "veterinary_distinct_registrants": len({r["sname"] for r in apv.values()})}

# --- 7. UK VMD Product Information Database (reachability) -------------------------------------------------
body, err = S.try_get("vmd_pid.html", "https://www.vmd.defra.gov.uk/productinformationdatabase/")
out["uk_vmd"] = {"product_information_database": "ok" if body else err}

# --- 8. Joins -------------------------------------------------------------------------------------------------
def index(items):
    ix = collections.defaultdict(list)
    for it in items:
        if it["brand"]:
            ix[it["brand"]].append(it)
    return ix


F = [{"src": "fda", "id": appnum(a), "name": a["proprietaryName"], "holder": a["sponsorName"], "brand": brand_key(a["proprietaryName"]), "ings": ing_keys(a["activeIngredientName"] or ""), "ing_text": a["activeIngredientName"]}
     for a in approved if appnum(a)]
C = [{"src": "hc", "id": r[3], "name": r[4], "holder": comp.get(k, ""), "brand": brand_key(r[4]), "ings": set().union(*[ing_keys(i) for i in ingr[k]]) if ingr[k] else set(), "ing_text": "; ".join(ingr[k])}
     for k, r in hcv.items()]
E = [{"src": "ema", "id": r["EMA product number"], "name": r["Name of medicine"], "holder": r["Marketing authorisation developer / applicant / holder"], "brand": brand_key(r["Name of medicine"]),
      "ings": ing_keys(r["Active substance"]), "ing_text": r["Active substance"]} for r in va]
A = [{"src": "apvma", "id": k, "name": r["fpname"], "holder": r["sname"], "brand": brand_key(r["fpname"]), "ings": set().union(*[ing_keys(i) for i in apv_ing[k]]) if apv_ing[k] else set(), "ing_text": "; ".join(apv_ing[k])}
     for k, r in apv.items() if r["regcode"] == "R"]
joins, pairs_all = {}, {}
for la, xa, lb, xb in [("fda", F, "hc", C), ("fda", F, "ema", E), ("hc", C, "ema", E), ("ema", E, "apvma", A), ("fda", F, "apvma", A)]:
    ib = index(xb)
    matched, fam, pairs = set(), set(), []
    for a in xa:
        for b in ib.get(a["brand"], []):
            if a["ings"] & b["ings"]:
                fam.add(a["id"])
            if a["ings"] and a["ings"] == b["ings"]:
                matched.add(a["id"])
                pairs.append((a, b))
    da = {a["id"] for a in xa}
    joins[f"{la}_to_{lb}"] = {"matched": len(matched), "total": len(da), "pairs": len(pairs), "family_level_matched": len(fam),
                              "measured": f"{len(matched)}/{len(da)} {la} products share the first brand word and the same active-ingredient set with a {lb} product ({len(pairs)} pairs); {len(fam)} share the brand word and >=1 ingredient"}
    pairs_all[f"{la}_to_{lb}"] = pairs
# Brand-word collisions without a shared ingredient (what the ingredient condition removes).
joins["fda_to_hc_brand_only_no_shared_ingredient"] = sum(1 for a in F for b in index(C).get(a["brand"], []) if not (a["ings"] & b["ings"]))
# Seeded review sample: up to 8 pairs from each of the four cross-publisher joins, one per left-hand product.
review = []
for k in ["fda_to_hc", "fda_to_ema", "hc_to_ema", "ema_to_apvma", "fda_to_apvma"]:
    seen, uniq = set(), []
    for a, b in pairs_all[k]:
        if a["id"] not in seen:
            seen.add(a["id"])
            uniq.append((a, b))
    for a, b in random.Random(20261212).sample(uniq, min(6, len(uniq))):
        review.append({"join": k, "a": {x: (sorted(a[x]) if isinstance(a[x], set) else a[x]) for x in ("id", "name", "holder", "ing_text")},
                       "b": {x: (sorted(b[x]) if isinstance(b[x], set) else b[x]) for x in ("id", "name", "holder", "ing_text")}})
joins["review_sample"] = review
# Declared: NADA/ANADA (openFDA registration number -> Animal Drugs @ FDA application).
joins["nada_anada_openfda_to_ada"] = f'{len(res)}/{len(hit)} openFDA registration numbers carrying an N/A + 6-digit application number resolve to an Animal Drugs @ FDA application ({out["openfda_ae"]["drug_entries_resolving"]}/{out["openfda_ae"]["drug_entries_with_nada_anada"]} drug entries)'
out["joins"] = joins
S.write(__file__, out)
