"""Round 41 (2026-12-12) widening of the recalls datasets.

1. Mexico PROFECO recall alerts ("llamados a revision") - the assigned member. Reachability of gob.mx/profeco, the
   press archive (titles and dates only), a small sample of recall bulletins, datos.gob.mx, and the gob.mx terms.
   The gob.mx terms restrict downloads to personal, non-commercial use, so the source is parked RED and no
   linkage is built on it.
2. Argentina Defensa del Consumidor "Alertas de Productos" - the fallback member. The argentina.gob.ar page renders
   a published Google Sheet (CSV export); argentina.gob.ar licenses its content CC BY 4.0. Measured: rows, dates,
   categories, free-text fields, and candidate links to CPSC recalls and Health Canada consumer-product notices by
   brand + model tokens (date window for CPSC), plus any cited CPSC recall number or URL (declared).
Run: SCOUT_CACHE=<scratch dir> python3 -I -B widen_measure.py  (stdlib only; writes widen_measure.json).
Only firm, brand and product names are kept; the sources name firms, not people."""
import collections, csv, datetime as dt, html, io, json, os, random, re, sys, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as S
import termslib as T

out = {"run_date": "2026-12-12"}


def text(b):
    t = b.decode("utf-8", "replace")
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", t, flags=re.S)
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t))).strip()


def fold(s):
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


# --- 1. PROFECO -------------------------------------------------------------------------------------------
pro = {"home_status": S.status("https://www.gob.mx/profeco"),
       "profeco_gob_mx_redirect_status": S.status("https://www.profeco.gob.mx/"),
       "datos_gob_mx_status": S.status("https://datos.gob.mx/"),
       "datos_gob_mx_ckan_search_status": S.status("https://datos.gob.mx/api/3/action/package_search?q=profeco"),
       "revista_del_consumidor_status": S.status("https://revistadelconsumidor.profeco.gob.mx/")}
first = S.get("profeco_prensa_1.js", "https://www.gob.mx/profeco/es/archivo/prensa?idiom=es&order=DESC&page=1").decode("utf-8", "replace")
last_page = max(int(n) for n in re.findall(r"page=(\d+)", first))
items = []
for p in range(1, last_page + 1):
    body, err = S.try_get(f"profeco_prensa_{p}.js", f"https://www.gob.mx/profeco/es/archivo/prensa?idiom=es&order=DESC&page={p}")
    if body is None:
        continue
    t = body.decode("utf-8", "replace").replace('\\"', '"').replace("\\/", "/")
    for when, title, href in re.findall(r'<time datetime="([\d-]+)[^"]*">.*?<h2>(.*?)</h2>.*?href="(/profeco/prensa/[^"?]+)', t, re.S):
        items.append({"date": when, "title": html.unescape(re.sub(r"\s+", " ", title)).strip(), "href": href})
RECALL = re.compile(r"llamado[s]? a revisi[oó]n|llamado[s]? de revisi[oó]n|retiro (?:voluntario|del mercado)|recall", re.I)
rec = [i for i in items if RECALL.search(i["title"])]
VEHT = re.compile(r"veh[ií]cul|autom[oó]vil|motocicl|cami[oó]n|camioneta|\b(?:Ford|Honda|Nissan|Toyota|Hyundai|Kia|Mazda|BMW|Mercedes|Volkswagen|Chevrolet|General Motors|"
                  r"Harley|Kawasaki|MG|Jeep|Stellantis|FCA|Audi|Seat|Volvo|Tesla|Suzuki|Mitsubishi|Subaru|Porsche|Peugeot|Renault|Hino|BRP|Chirey|Dodge|RAM)\b", re.I)
dates = sorted(i["date"] for i in items)
rdates = sorted(i["date"] for i in rec)
pro["press_archive"] = {"listing_pages": last_page, "items_read": len(items), "oldest": dates[0] if dates else None, "newest": dates[-1] if dates else None,
                        "recall_titles": len(rec), "recall_oldest": rdates[0] if rdates else None, "recall_newest": rdates[-1] if rdates else None,
                        "recall_titles_by_year": dict(sorted(collections.Counter(d[:4] for d in rdates).items())),
                        "recall_titles_naming_vehicles_or_vehicle_makers": sum(1 for i in rec if VEHT.search(i["title"])),
                        "recall_titles_other": [i["date"] + " " + i["title"] for i in rec if not VEHT.search(i["title"])],
                        "titles_with_word_alerta": sum(1 for i in items if re.search(r"\balerta", i["title"], re.I)),
                        "recall_title_examples": [i["title"] for i in rec[:8]]}
# A small seeded sample of recall bulletins: which free-text fields they carry.
FIELDS = {"brand": r"\bmarca\b", "model": r"\bmodelo", "units": r"\b(?:unidades|piezas|veh[ií]culos)\b", "defect": r"\b(?:falla|defecto|riesgo)",
          "remedy": r"\b(?:reparaci[oó]n|reemplazo|sustituci[oó]n|reembolso|devoluci[oó]n|bonificaci[oó]n)", "sale_period": r"\b(?:comercializad|vendid)",
          "cites_cpsc": r"\bCPSC\b|Comisi[oó]n para la Seguridad de (?:los )?Productos", "cites_health_canada": r"Health Canada|Salud Canad[aá]"}
rnd = random.Random(20261212)
sample = rnd.sample(rec, min(20, len(rec)))
hits = collections.Counter()
ok = 0
for i in sample:
    body, err = S.try_get("profeco_b_" + i["href"].rsplit("/", 1)[1][:150] + ".html", "https://www.gob.mx" + i["href"])
    if body is None:
        continue
    ok += 1
    t = text(body)
    for k, p in FIELDS.items():
        hits[k] += bool(re.search(p, t, re.I))
pro["bulletin_sample"] = {"seed": 20261212, "sampled": len(sample), "read": ok, "field_hits": {k: hits[k] for k in FIELDS}}
GOBMX_Q = ["Se autoriza al Usuario a visualizar y descargar los materiales contenidos en el sitio solamente para su uso personal y no para un uso comercial.",
           "El Usuario no deberá modificar, reproducir o mostrar pública o comercialmente los materiales, ni podrá distribuir o utilizarlos con algún propósito público o comercial;",
           "La información del portal gob.mx es pública a menos que se indique lo contrario, en cuyo caso antes de reproducirla, deberás observar si tiene derechos reservados y respetarlos en términos de las normas relativas a derechos de autor y propiedad industrial."]
pro["terms"] = T.check("gobmx_terminos.html", "https://www.gob.mx/terminos", GOBMX_Q)
out["profeco"] = pro

# --- 1b. Other agencies probed as fallbacks (status and terms only) --------------------------------------
NCC_Q = ["No one may edit, vary, reproduce, or disseminate information accessed, acquired, or obtained through this Website without having obtained the necessary consent of the NCC."]
out["fallbacks_probed"] = {
    "za_ncc_product_recalls_status": S.status("https://thencc.org.za/product-recalls/"),
    "za_ncc_terms": T.check("ncc_terms.html", "https://thencc.org.za/terms-and-conditions-of-use-of-the-ncc-website/", NCC_Q),
    "es_consumo_red_alertas_page_status": S.status("https://www.dsca.gob.es/es/consumo/vigilamos-mercado/red-alertas/prod-no-alimenticios-notif-red-alerta"),
    "br_dados_gov_br_api_status": S.status("https://dados.gov.br/api/publico/conjuntos-dados?nomeConjuntoDados=recall"),
}

# --- 2. Argentina Alertas de Productos ---------------------------------------------------------------------
page = S.get("ar_alertas.html", "https://www.argentina.gob.ar/produccion/defensadelconsumidor/alertas-de-productos").decode("utf-8", "replace")
sheet = re.search(r'"idSpread":\s*"([^"]+)"', page).group(1)
raw = S.get("ar_alertas.csv", f"https://docs.google.com/spreadsheets/d/{sheet}/export?format=csv&gid=0").decode("utf-8")
rows = list(csv.reader(io.StringIO(raw)))
hdr, rows = rows[1], [r for r in rows[2:] if any(c.strip() for c in r)]
ar = []
for r in rows:
    r = (r + [""] * 6)[:6]
    cat, when, brand, prod, defect, risk = [re.sub(r"\s+", " ", c).strip() for c in r]
    m = re.match(r"(\d{4})/(\d{2})/(\d{2})", when)
    iso, swapped = None, False
    if m:
        y, a_, b_ = m.groups()
        try:
            iso = dt.date(int(y), int(a_), int(b_)).isoformat()
        except ValueError:  # a few rows print yyyy/dd/mm; read them day-first and count them
            try:
                iso, swapped = dt.date(int(y), int(b_), int(a_)).isoformat(), True
            except ValueError:
                iso = None
    ar.append({"cat": cat, "date": iso, "date_swapped": swapped, "raw_date": when, "brand": brand, "product": prod, "defect": defect, "risk": risk})
VEH = re.compile(r"veh[ií]culo|motocicleta|lancha", re.I)
for a in ar:
    a["vehicle"] = bool(VEH.search(a["cat"]))
ad = sorted(a["date"] for a in ar if a["date"])
AR_FIELDS = {"model_token_with_digit": r"\b(?=[A-Za-z0-9-]*\d)(?=[A-Za-z0-9-]*[A-Za-z])[A-Za-z0-9-]{3,}\b", "model_year": r"\b(?:modelo|año|model)s?\s*(?:19|20)\d{2}\b|\b(?:19|20)\d{2}\s*(?:-|a)\s*(?:19|20)\d{2}\b",
             "vin_or_serial": r"\b(?:VIN|chasis|n[uú]mero de serie|serie|lote)\b", "units": r"\b\d[\d.]*\s*(?:unidades|veh[ií]culos|piezas)\b",
             "remedy": r"\b(?:reemplaz|reparaci|sustitu|reembols|devoluci|actualizaci[oó]n de software|inspecci[oó]n|contactar|concesionari)", "cites_cpsc": r"\bCPSC\b|cpsc\.gov",
             "cites_health_canada": r"Health Canada|Sant[eé] Canada|recalls-rappels"}
out["argentina"] = {
    "page_status": 200, "sheet_id": sheet, "header": hdr[:6], "rows": len(ar), "oldest": ad[0], "newest": ad[-1], "rows_without_date": sum(1 for a in ar if not a["date"]), "rows_with_day_month_swapped": sum(a["date_swapped"] for a in ar),
    "by_year": dict(sorted(collections.Counter(d[:4] for d in ad).items())), "since_2026_11_01": sum(1 for d in ad if d >= "2026-11-01"),
    "vehicle_rows": sum(a["vehicle"] for a in ar), "non_vehicle_rows": sum(not a["vehicle"] for a in ar),
    "categories_folded": dict(collections.Counter(fold(a["cat"]).strip(" .") for a in ar).most_common(12)),
    "defect_text_chars_total": sum(len(a["defect"]) for a in ar), "defect_text_chars_median": sorted(len(a["defect"]) for a in ar)[len(ar) // 2],
    "rows_with_risk": sum(1 for a in ar if a["risk"]),
    "field_hits": {k: sum(1 for a in ar if re.search(p, " ".join([a["product"], a["defect"]]), re.I)) for k, p in AR_FIELDS.items()},
}
AR_Q = ["El Administrador licencia todos sus contenidos bajo la licencia Creative Commons Atribución 4.0 Internacional, cuyo texto legal puede encontrarse en creativecommons.org/licenses/by/4.0/deed.es , excepto cuando se declare lo contrario.",
        "Los contenidos de Argentina.gob.ar están licenciados bajo Creative Commons Atribución 4.0 Internacional"]
out["argentina"]["terms"] = T.check("ar_terminos.html", "https://www.argentina.gob.ar/terminos-y-condiciones", AR_Q)
out["argentina"]["page_footer_licence"] = AR_Q[1] in T.visible(page)

# --- 3. CPSC recalls since mid-2016 and the Health Canada index ---------------------------------------------
cp = json.loads(S.get("cpsc_since_2016.json", "https://www.saferproducts.gov/RestWebServices/Recall?format=json&RecallDateStart=2016-06-01", timeout=600))
hc = json.loads(S.get("hc_index.json", "https://recalls-rappels.canada.ca/sites/default/files/opendata-donneesouvertes/HCRSAMOpenData.json", timeout=600))
hcc = [h for h in hc if h.get("Organization") == "Consumer product safety"]


def names(lst, key="Name"):
    return " ".join(str(x.get(key, "")) for x in (lst or []) if isinstance(x, dict))


for c in cp:
    c["_firm"] = fold(" ".join([names(c.get("Manufacturers")), names(c.get("Importers")), names(c.get("Distributors")), c.get("Title") or ""]))
    c["_text"] = fold(" ".join([c.get("Title") or "", c.get("Description") or "", names(c.get("Products")), names(c.get("Products"), "Model")]))
for h in hcc:
    h["_firm"] = h["_text"] = fold(" ".join([h.get("Title") or "", h.get("Product") or "", (h.get("URL") or "").rsplit("/", 1)[-1].replace("-", " ")]))
out["cpsc"] = {"recalls_since_2016_06_01": len(cp), "newest": max(c["RecallDate"] for c in cp)[:10]}
out["health_canada"] = {"index_rows": len(hc), "consumer_product_safety_rows": len(hcc), "newest_last_updated": max(h.get("Last updated") or "" for h in hc)}

FIRM_STOP = set("s.a. sa srl s.r.l. sca saic inc inc. llc ltd corp co argentina argetina de del la el los las y international electric herramientas motor group grupo company "
                "mercadolibre impulso creativo educando toys montessori".split())
WORD_STOP = set("para con sin por los las del una uno unos unas este esta modelo modelos marca serie tipo producto productos juego universal agua contra entre desde hasta "
                "generacion nuevo nueva color negro blanco black white green blue matte".split())


def brand_tokens(a):
    src = a["brand"] + " " + " ".join(re.findall(r"Marca:\s*([^\s,]+)", a["product"]))
    return {t for t in re.findall(r"[a-z0-9][a-z0-9&'-]{2,}", fold(src)) if t not in FIRM_STOP}


def model_tokens(a):
    return {t.lower() for t in re.findall(r"\b(?=[A-Za-z0-9-]*\d)(?=[A-Za-z0-9-]*[A-Za-z])[A-Za-z0-9-]{3,}\b", a["product"])}


def word_tokens(a):
    return {t for t in re.findall(r"[a-z][a-z']{3,}", fold(a["product"])) if t not in WORD_STOP}


def match(a, pool, window):
    bt, mt, wt = brand_tokens(a), model_tokens(a), word_tokens(a)
    res = []
    for c in pool:
        if not any(re.search(rf"\b{re.escape(b)}\b", c["_firm"]) or re.search(rf"\b{re.escape(b)}\b", c["_text"]) for b in bt):
            continue
        mhit = [m for m in mt if re.search(rf"\b{re.escape(m)}\b", c["_text"])]
        whit = [w for w in wt if re.search(rf"\b{re.escape(w)}\b", c["_text"])]
        if not (mhit or len(whit) >= 2):
            continue
        if window and a["date"]:
            d = abs((dt.date.fromisoformat(a["date"]) - dt.date.fromisoformat(c["RecallDate"][:10])).days)
            if d > window:
                continue
        else:
            d = None
        res.append((c, mhit, whit, d))
    return res


nv = [a for a in ar if not a["vehicle"]]
pairs = []
cp_hit = hc_hit = 0
for a in nv:
    mc = match(a, cp, 400)
    mh = match(a, hcc, None)
    cp_hit += bool(mc)
    hc_hit += bool(mh)
    for c, mhit, whit, d in mc:
        pairs.append({"ar_date": a["date"], "ar_brand": a["brand"], "ar_product": a["product"][:140], "counterpart": "cpsc", "cpsc_recall_number": c["RecallNumber"],
                      "cpsc_date": c["RecallDate"][:10], "cpsc_title": c["Title"][:160], "model_tokens": mhit, "word_tokens": whit[:6], "days_apart": d})
    for h, mhit, whit, d in mh:
        pairs.append({"ar_date": a["date"], "ar_brand": a["brand"], "ar_product": a["product"][:140], "counterpart": "health_canada", "hc_url": h["URL"],
                      "hc_title": h["Title"][:160], "model_tokens": mhit, "word_tokens": whit[:6]})
cited = sum(1 for a in ar if re.search(AR_FIELDS["cites_cpsc"], a["product"] + " " + a["defect"], re.I) or re.search(r"\b\d{2}-\d{3}\b", a["defect"]) and "CPSC" in a["defect"])
out["joins"] = {
    "declared_cited_cpsc_recall_number_or_url": f"{cited}/{len(ar)} Argentina rows cite a CPSC recall number or cpsc.gov URL",
    "candidate_ar_to_cpsc_brand_model_400d": f"{cp_hit}/{len(nv)} non-vehicle Argentina rows match >=1 CPSC recall (brand token + model token or 2 product words, within 400 days)",
    "candidate_ar_to_hc_brand_model": f"{hc_hit}/{len(nv)} non-vehicle Argentina rows match >=1 Health Canada consumer-product notice (brand token + model token or 2 product words; the index has no issue date)",
    "pairs": len(pairs), "pairs_by_counterpart": dict(collections.Counter(p["counterpart"] for p in pairs)),
    "pair_list": pairs,
}
S.write(__file__, out)
