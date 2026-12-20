#!/usr/bin/env python3
"""Round 44 (2026-12-20), widening food-and-health-recalls-global (prefix widen2).

Screens five European national food-recall publishers not yet in the registry, in the order assigned:
  1. Italy, Ministero della Salute "Richiami prodotti alimentari da parte degli operatori" (salute.gov.it) and its
     open-data portal (dati.salute.gov.it);
  2. Spain, AESAN alertas alimentarias (aesan.gob.es);
  3. Belgium, AFSCA/FAVV product recalls (favv-afsca.be);
  4. Denmark, Fødevarestyrelsen tilbagekaldte fødevarer (foedevarestyrelsen.dk);
  5. Sweden, Livsmedelsverket återkallanden (livsmedelsverket.se).
For every reachable member it measures counts, dates, cadence, identifiers (EAN/GTIN, lot, EU identification mark)
and free text, and reads the reuse terms verbatim. It then measures links to existing members on real samples:
check-digit-valid GTIN/EAN equality with France's RappelConso food slice (fr-rappelconso-v2) and the openFDA food
enforcement reports (fda-recalls), and rare-brand-token + date-window candidate pairs with RappelConso and the UK
FSA alerts (uk-fsa-food-alerts). Finally it checks capture completeness of the LIVE fda-recalls feed: openFDA
totals and record fields against the columns of apps/recalls-worker and the live /v1/recalls/stats.

Run: SCOUT_CACHE=<dir> python3 widen2_measure.py  (writes widen2_measure.json next to this file). Stdlib only."""
import collections, datetime as dt, gzip, html, io, json, os, re, unicodedata, zipfile
from scoutlib import get, status, write, try_get
from termslib import check, visible

out = {"run_date": "2026-12-20"}
gunzip = lambda b: gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b
D = lambda s: dt.date.fromisoformat(s[:10])
REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", ".."))


def main_text(body):
    t = body.decode("utf-8", "replace")
    m = re.search(r"<main[^>]*>(.*?)</main>", t, re.S)
    t = m.group(1) if m else t
    t = re.sub(r"<script.*?</script>|<style.*?</style>|<nav.*?</nav>", " ", t, flags=re.S)
    t = re.sub(r"<br\s*/?>|</p>|</li>|</h\d>|</div>", "\n", t)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    return "\n".join(re.sub(r"[ \t\u00a0\u200b]+", " ", x).strip() for x in t.splitlines() if x.strip())


def gs1_valid(g):
    if not g.isdigit() or len(g) not in (8, 12, 13, 14) or set(g) == {"0"}:
        return False
    t = sum(int(c) * (3 if i % 2 == 0 else 1) for i, c in enumerate(reversed(g[:-1])))
    return (10 - t % 10) % 10 == int(g[-1])


def gtins_in(text):
    """Check-digit-valid 12-14 digit codes (GTIN-12/13/14) in free text, as GTIN-14."""
    s = set()
    for c in re.findall(r"(?<![\d/.,-])\d[\d ]{10,16}\d(?![\d/.,])", text):
        c = c.replace(" ", "")
        if len(c) in (12, 13, 14) and gs1_valid(c):
            s.add(c.zfill(14))
    return s


norm = lambda s: unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
HM = re.compile(r"\b(?:([A-Z]{2})[\s.-]*)?(\d{1,2}[\s.]?\d{3,5}[\s./]?[A-Z]{0,2}|\d{2,3}[\s.]?\d{3}[\s.]?\d{3})[\s.-]*(?:CE|EC|EF|EG|UE|EU)\b")

# ================================================================================================
# 1. Italy
# ================================================================================================
it = {}
for name, u in (("it_salute_recalls_theme.html", "https://www.salute.gov.it/new/it/tema/richiami-prodotti-alimentari-da-parte-degli-operatori/"),
                ("it_salute_recalls_legacy.html", "https://www.salute.gov.it/portale/news/p3_2_1_3.jsp?lingua=italiano&menu=notizie&p=avvisi"),
                ("it_salute_robots.txt", "https://www.salute.gov.it/robots.txt")):
    b, err = try_get(name, u)
    txt = visible(b.decode("utf-8", "replace")) if b else ""
    it[u] = {"error": err, "bytes": len(b or b""), "gcore_browser_validation_page": "Browser Validation Page" in txt,
             "text_head": txt[:220]}
smb, err = try_get("it_dati_sitemap.xml", "https://www.dati.salute.gov.it/sitemap-0.xml")
# Python's TLS handshake to dati.salute.gov.it fails from this egress (SSLV3_ALERT_HANDSHAKE_FAILURE); the error is
# recorded and the curl read of the same sitemap is reported in the research note.
if smb:
    locs = re.findall(r"<loc>([^<]*)</loc>", smb.decode())
    it["dati_salute_sitemap"] = {"urls": len(locs), "dataset_urls": sum(1 for l in locs if "/dataset/" in l),
                                 "recall_or_alert_dataset_urls": [l for l in locs if re.search(r"richiam|allert|ritir|recall", l, re.I)],
                                 "food_establishment_register_urls": [l for l in locs if "stabilimenti-italiani" in l]}
else:
    it["dati_salute_sitemap"] = {"error": err}
ck = json.loads(get("it_datigovit_ckan.json", "https://www.dati.gov.it/opendata/api/3/action/package_search?q=richiami%20alimentari&rows=5"))
it["dati_gov_it_ckan_richiami_alimentari_count"] = ck["result"]["count"]
out["italy"] = it

# ================================================================================================
# 2. Spain AESAN
# ================================================================================================
MES = {m: i + 1 for i, m in enumerate("enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split())}
lst = get("es_buscador_all.html", "https://www.aesan.gob.es/alertas/buscador-alertas?itemsPage=2000").decode("utf-8", "replace")
cards = re.findall(r'<a class="seeMoreCard[^"]*" href="(/alertas/[^"]+)" title="([^"]*)">\s*<div class="seeMoreCard-heading">\s*<div[^>]*>\s*([a-z_]+)\s*</div>\s*<span class="seeMoreCard-heading__value">(\d{1,2}) (\w+) (\d{4})</span>', lst)
ICON = {"error_outline": "general population", "cookie": "allergy or intolerance", "pill": "food supplements"}
es = []
for path, title, icon, d, m, y in cards:
    es.append({"path": path, "title": html.unescape(title), "type": ICON.get(icon, icon), "date": f"{y}-{MES[m.lower()]:02d}-{int(d):02d}"})
ES_TEXT = {}
for a in es:
    slug = a["path"].rsplit("/", 1)[-1]
    b, err = try_get(f"es_alert_{slug}.html", "https://www.aesan.gob.es" + a["path"])
    a["http_error"] = err
    ES_TEXT[a["path"]] = main_text(b) if b else ""


def es_parse(a, t):
    ref = re.findall(r"Ref\.?\s*:?\s*(ES\s?\d{4}/\d{2,4})", a["title"] + " " + t)
    rasff = re.findall(r"\b(20\d{2}\.\d{4})\b", t)
    a["sciri_ref"] = sorted({r.replace(" ", "") for r in ref})
    a["rasff_refs"] = sorted(set(rasff))
    a["update"] = bool(re.search(r"ampliaci[oó]n|actualizaci[oó]n", a["title"], re.I))
    a["brands"] = sorted({m.strip(" :•.") for m in re.findall(r"(?:Nombre de marca(?: comercial)?|Marcas? comercial(?:es)?|Marca/comercial)\s*:\s*([^\n•]{2,60})", t)}
                         | {m.strip(" :•.") for m in re.findall(r"(?:^|\n|•)\s*Marca\s*:?\s*([^\n•]{2,60})", t)})
    a["products"] = sorted({m.strip(" :•.") for m in re.findall(r"Nombre (?:comercial |del producto)\s*:?\s*([^\n•]{2,90})", t)})
    a["lots"] = sorted({m.strip(" :•.") for m in re.findall(r"(?:N[uú]mero(?:s)? de lote|Lote(?:s)?)\s*:?\s*([^\n•]{1,120})", t)})
    a["has_date_label"] = bool(re.search(r"[Ff]echa de (?:caducidad|consumo preferente)|[Cc]onsumo preferente", t))
    a["gtins"] = sorted(gtins_in(" ".join(re.findall(r"(?:EAN|[Cc][oó]digo de barras|GTIN)[^\n•]{0,200}", t))))
    a["gtins_anywhere"] = sorted(gtins_in(t))
    a["health_marks"] = sorted({" ".join(x for x in mm if x) for mm in HM.findall(t)})
    a["rgseaa"] = sorted(set(re.findall(r"\b(?:RGSEAA|R\.?G\.?S\.?E\.?A\.?A\.?)[^\d]{0,30}(\d{2}\.\d{4,6}/[A-Z]{1,2})", t)))
    o = re.search(r"procedentes? de ((?:[A-ZÁÉÍÓÚ][\wáéíóúñ]+)(?: (?:[A-ZÁÉÍÓÚ][\wáéíóúñ]+|de|del|y))*)", a["title"])
    a["origin"] = re.sub(r" (?:de|del|y)$", "", o.group(1)) if o else None
    a["chars"] = len(t)


for a in es:
    es_parse(a, ES_TEXT[a["path"]])
esd = sorted(a["date"] for a in es)
esweeks = collections.Counter(D(x).isocalendar()[:2] for x in esd if x >= "2026-01-01")
out["spain_aesan"] = {
    "listing_url": "https://www.aesan.gob.es/alertas/buscador-alertas?itemsPage=2000",
    "alerts_listed": len(es), "distinct_paths": len({a["path"] for a in es}), "pages_fetched_ok": sum(1 for a in es if not a["http_error"]),
    "oldest": esd[0] if esd else None, "newest": esd[-1] if esd else None,
    "by_year": dict(sorted(collections.Counter(x[:4] for x in esd).items())),
    "by_type": dict(collections.Counter(a["type"] for a in es)),
    "updates_ampliacion": sum(1 for a in es if a["update"]),
    "weeks_of_2026_with_an_alert": len(esweeks),
    "with_sciri_ref": sum(1 for a in es if a["sciri_ref"]), "distinct_sciri_refs": len({r for a in es for r in a["sciri_ref"]}),
    "with_rasff_style_ref": sum(1 for a in es if a["rasff_refs"]),
    "with_brand": sum(1 for a in es if a["brands"]), "with_product_name": sum(1 for a in es if a["products"]),
    "with_lot": sum(1 for a in es if a["lots"]), "with_date_label": sum(1 for a in es if a["has_date_label"]),
    "with_labelled_gtin": sum(1 for a in es if a["gtins"]), "with_any_valid_gtin_in_text": sum(1 for a in es if a["gtins_anywhere"]),
    "distinct_gtin14_anywhere": len({g for a in es for g in a["gtins_anywhere"]}),
    "with_eu_identification_mark": sum(1 for a in es if a["health_marks"]), "with_rgseaa_number": sum(1 for a in es if a["rgseaa"]),
    "origin_countries_in_title": dict(collections.Counter(a["origin"] for a in es if a["origin"]).most_common(12)),
    "free_text_characters": sum(a["chars"] for a in es),
    "hazard_mentions": {k: sum(1 for a in es if re.search(p, a["title"] + " " + ES_TEXT[a["path"]][:600], re.I))
                        for k, p in (("listeria", r"listeri"), ("salmonella", r"salmonel"), ("e_coli_stec", r"coli|STEC"), ("allergen", r"alerg"),
                                     ("foreign_body", r"fragmento|cuerpo extra|vidrio|metal|pl[aá]stico"), ("toxin_or_contaminant", r"aflatox|ocratox|alcaloide|toxin|plomo|mercurio|cadmio|[oó]xido de etileno"))},
    "older_alert_path_status": {u: status(u) for u in ("https://www.aesan.gob.es/alertas/2024_93", "https://www.aesan.gob.es/alertas/2023_01",
                                                         "https://www.aesan.gob.es/AECOSAN/web/seguridad_alimentaria/alertas_alimentarias/listado_alertas.htm")},
    "sample": [{k: a[k] for k in ("path", "date", "title", "brands", "lots", "gtins_anywhere", "health_marks", "sciri_ref")} for a in es[:3]],
}
# Sitemap count of alert pages (a second view of the archive size)
asm = get("es_sitemap.xml", "https://www.aesan.gob.es/sitemap.xml").decode("utf-8", "replace")
out["spain_aesan"]["sitemap_alert_pages"] = len([l for l in re.findall(r"<loc>([^<]*)</loc>", asm) if re.search(r"/alertas/\d{4}_", l)])

# ================================================================================================
# 3. Belgium AFSCA/FAVV
# ================================================================================================
be = {}
bl, err = try_get("be_produits.html", "https://favv-afsca.be/fr/produits")
be["listing_error"] = err
if bl:
    links = sorted(set(re.findall(r'href="(/fr/produits/rappel[^"#?]+)"', bl.decode("utf-8", "replace"))))
    be["recall_links_on_first_listing_page"] = len(links)
    be["pager_links"] = sorted(set(re.findall(r'href="(\?[^"]*page=\d+[^"]*)"', bl.decode("utf-8", "replace"))))[-3:]
bs, err = try_get("be_sample.html", "https://favv-afsca.be/fr/produits/rappel-de-messancydis-0")
if bs:
    t = main_text(bs)
    be["sample_fields_present"] = {k: bool(re.search(p, t)) for k, p in (("brand", r"Marque"), ("lot", r"lot"), ("best_before", r"DDM|DLC|durabilit"), ("ean", r"EAN|code[- ]barre"), ("named_contact_person", r"contactez\s*:\s*\n?\s*[A-Z][a-z]+ [A-Z]"))}
out["belgium_afsca"] = be

# ================================================================================================
# 4. Denmark Fødevarestyrelsen
# ================================================================================================
rss = get("dk_rss.xml", "https://www.foedevarestyrelsen.dk/handlers/DynamicRss.ashx?id=8c2cdc12-6a58-43d1-8b4e-97aa96dedd0c").decode("utf-8", "replace")
items = []
for it_ in re.findall(r"<item>(.*?)</item>", rss, re.S):
    g = lambda tag: html.unescape((re.search(rf"<{tag}>(.*?)</{tag}>", it_, re.S) or [None, ""])[1]).strip()
    items.append({"title": g("title"), "link": g("link"), "date": dt.datetime.strptime(g("pubDate")[5:16], "%d %b %Y").date().isoformat()})
dksm = get("dk_sitemap.xml", "https://www.foedevarestyrelsen.dk/sitemap.xml").decode("utf-8", "replace")
dk_pages = [l for l in re.findall(r"<loc>([^<]*)</loc>", dksm) if re.search(r"/tilbagekaldte-produkter/\d{4}/[a-z]{3}/.+", l)]
DK_FROM = "2025-01-01"
DK_TEXT = {}
for x in items:
    if x["date"] >= DK_FROM:
        slug = re.sub(r"[^a-z0-9]+", "_", x["link"].split("/tilbagekaldte-produkter/")[-1].lower())
        b, err = try_get(f"dk_{slug}.html", x["link"])
        x["http_error"] = err
        t = main_text(b) if b else ""
        t = t.split("\nFødevarestyrelsen\nFødevarestyrelsen er en styrelse")[0]
        DK_TEXT[x["link"]] = t


def dk_parse(x, t):
    x["gtins"] = sorted(gtins_in(" ".join(re.findall(r"(?:Stregkode|EAN|Varenummer|GTIN)[^\n]{0,300}", t, re.I))))
    x["gtins_anywhere"] = sorted(gtins_in(t))
    x["lots"] = sorted({m.strip() for m in re.findall(r"(?:Lot[- ]?(?:nummer|nr\.?)|LOT|Lot|(?:DK )?Batch[- ]?(?:nummer|nr\.?))\s*:\s*([^\n]{1,80})", t)})
    x["best_before"] = bool(re.search(r"Mindst holdbar|Bedst før|Sidste anvendelsesdato", t))
    x["products"] = sorted({m.strip() for m in re.findall(r"Produktnavn\s*:?\s*([^\n]{2,90})", t)})
    x["brands"] = sorted({m.strip() for m in re.findall(r"(?:Mærke|Varemærke|Brand)\s*:\s*([^\n]{2,60})", t)})
    x["health_marks"] = sorted({" ".join(p for p in mm if p) for mm in HM.findall(t)})
    w = re.search(r"Hvem tilbagekalder produktet\s*\n([^\n]+)", t)
    x["recalling_firm"] = w.group(1).strip() if w else None
    x["chars"] = len(t)


for x in items:
    if x["link"] in DK_TEXT:
        dk_parse(x, DK_TEXT[x["link"]])
dkf = [x for x in items if x["link"] in DK_TEXT]
dkd = sorted(x["date"] for x in items)
dkweeks = collections.Counter(D(x).isocalendar()[:2] for x in dkd if x >= "2026-01-01")
out["denmark_fvst"] = {
    "rss_items": len(items), "rss_distinct_links": len({x["link"] for x in items}), "rss_oldest": dkd[0], "rss_newest": dkd[-1],
    "rss_by_year": dict(sorted(collections.Counter(x[:4] for x in dkd).items())),
    "sitemap_recall_detail_pages": len(dk_pages), "sitemap_by_year": dict(sorted(collections.Counter(re.search(r"/(\d{4})/", l).group(1) for l in dk_pages).items())),
    "weeks_of_2026_with_a_notice": len(dkweeks), "median_notices_per_week_2026": sorted(dkweeks.values())[len(dkweeks) // 2] if dkweeks else 0,
    "detail_pages_fetched_since": DK_FROM, "detail_pages_requested": len(dkf), "detail_pages_ok": sum(1 for x in dkf if not x["http_error"]),
    "with_labelled_gtin": sum(1 for x in dkf if x["gtins"]), "distinct_labelled_gtin14": len({g for x in dkf for g in x["gtins"]}),
    "with_any_valid_gtin_in_text": sum(1 for x in dkf if x["gtins_anywhere"]),
    "with_lot": sum(1 for x in dkf if x["lots"]), "with_best_before_label": sum(1 for x in dkf if x["best_before"]),
    "with_product_name_label": sum(1 for x in dkf if x["products"]), "with_brand_label": sum(1 for x in dkf if x["brands"]), "with_recalling_firm": sum(1 for x in dkf if x["recalling_firm"]),
    "with_eu_identification_mark": sum(1 for x in dkf if x["health_marks"]),
    "free_text_characters": sum(x["chars"] for x in dkf),
    "hazard_mentions": {k: sum(1 for x in dkf if re.search(p, x["title"] + " " + DK_TEXT[x["link"]], re.I))
                        for k, p in (("listeria", r"listeria"), ("salmonella", r"salmonella"), ("e_coli_stec", r"coli|STEC|VTEC"), ("allergen", r"allergen|ikke deklareret|udeklareret"),
                                     ("foreign_body", r"fragment|fremmedlegeme|glas|metal|plast"), ("toxin_or_contaminant", r"aflatoksin|ochratoksin|alkaloid|ethylenoxid|bly|kviksølv|cadmium"))},
    "sample": [{k: x.get(k) for k in ("link", "date", "title", "gtins", "lots", "recalling_firm", "health_marks")} for x in dkf[:3]],
}

# ================================================================================================
# 5. Sweden Livsmedelsverket
# ================================================================================================
serss = get("se_rss.xml", "https://www.livsmedelsverket.se/rss/rss-aterkallanden/").decode("utf-8-sig", "replace")
sesm = get("se_sitemap.xml", "https://www.livsmedelsverket.se/MogulSeoManagerSitemap").decode("utf-8", "replace")
out["sweden_slv"] = {"rss_items": serss.count("<item>"), "rss_pubdates": re.findall(r"<pubDate>([^<]*)</pubDate>", serss),
                     "sitemap_urls": len(re.findall(r"<loc>", sesm)),
                     "sitemap_recall_pages": [l for l in re.findall(r"<loc>([^<]*)</loc>", sesm) if "/aterkallanden/" in l],
                     "list_page_statement": "Här listar vi aktuella återkallanden." in visible(get("se_list.html", "https://www.livsmedelsverket.se/om-oss/press/aterkallanden").decode("utf-8", "replace"))}

# ================================================================================================
# Terms (verbatim)
# ================================================================================================
out["terms_check"] = [
    check("es_aviso_legal.html", "https://www.aesan.gob.es/aviso-legal",
          ["La información disponible en este sitio web, salvo indicación expresa en contrario, es susceptible de reutilización; quedando autorizada su reproducción total o parcial, modificación, distribución y comunicación, para usos comerciales y no comerciales, con sujeción a las siguientes condiciones:",
           "Queda prohibida en cualquier circunstancia la desnaturalización del contenido de la información.",
           "El usuario queda obligado a citar la fuente de los documentos objeto de la reutilización.",
           "El usuario queda obligado a mencionar la fecha de la última actualización de los documentos objeto de la reutilización."]),
    check("be_conditions.html", "https://favv-afsca.be/fr/conditions-dutilisation",
          ["Seul le droit de reproduire des informations à des fins non commerciales est autorisé, moyennant mention de la source et date des informations réutilisées.",
           "Toute réutilisation du matériel multimédia (photos, images, sons, vidéos, etc.), y compris celui présent dans les documents téléchargeables (brochures, etc.), est soumise à une approbation préalable."]),
    check("dk_data_design_web.html", "https://www.foedevarestyrelsen.dk/om-os/data-design-og-web",
          ["Der er særlige regler for at bruge styrelsens logoer, mærker og design."], keywords=("ophavsret", "genbrug", "videreanvend", "copyright", "kommerciel")),
    check("dk_logo.html", "https://www.foedevarestyrelsen.dk/om-os/data-design-og-web/logo-og-designguide", [], keywords=("ophavsret", "genbrug", "videreanvend", "kommerciel", "må")),
    check("se_terms.html", "https://www.livsmedelsverket.se/om-oss/om-webbplatsen/far-man-anvanda-text-bild/",
          ["Livsmedelsverkets webbplats innehåller material som vi gärna vill sprida.",
           "Materialet får inte förvanskas eller användas i sådana sammanhang att det kan missuppfattas, misstolkas eller vilseleda.",
           "Det ska framgå att informationen kommer från Livsmedelsverket."]),
    check("it_iodl2.html", "https://www.dati.gov.it/iodl/2.0/", [], keywords=("commercial", "commerciale")),
]
for t in out["terms_check"]:
    t["keyword_sentences"] = t.get("keyword_sentences", [])[:3]

# ================================================================================================
# Existing members for the joins
# ================================================================================================
DS = "https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/rappelconso-v2-gtin-espaces"
fr = json.loads(gunzip(get("fr_rc_food.json", DS + '/exports/json?where=categorie_produit%3D%22alimentation%22', timeout=600)))


def fr_gtins(r):
    s = set()
    for item in r.get("identification_produits") or []:
        c = (item.split("$")[0] or "").strip().replace(" ", "")
        if gs1_valid(c) and len(c) >= 12:
            s.add(c.zfill(14))
    return s


for r in fr:
    r["_g"] = fr_gtins(r)
frg = collections.defaultdict(set)
for r in fr:
    for g in r["_g"]:
        frg[g].add(r["numero_fiche"])
rmap = {r["numero_fiche"]: r for r in fr}

zb = get("fda_food_enf.zip", "https://download.open.fda.gov/food/enforcement/food-enforcement-0001-of-0001.json.zip", timeout=600)
z = zipfile.ZipFile(io.BytesIO(zb))
fdaj = json.loads(z.read(z.namelist()[0]))
fda = fdaj["results"]
fda_by_no = {}
for x in fda:
    fda_by_no.setdefault(x["recall_number"], x)
fdag = collections.defaultdict(set)
for x in fda:
    t = (x.get("code_info", "") + " " + x.get("product_description", "")).replace("-", "").replace(" ", "")
    for c in re.findall(r"(?<!\d)\d{12,14}(?!\d)", t):
        if gs1_valid(c):
            fdag[c.zfill(14)].add(x["recall_number"])

fsaj = json.loads(get("fsa_alerts.json", "https://data.food.gov.uk/food-alerts/id?_limit=5000"))
fsa = fsaj["items"]
fmap = {i["notation"]: i for i in fsa}

# ---- GTIN joins (declared): new member GTIN == RappelConso GTIN / openFDA GTIN ----
def gtin_join(rows, idkey, label):
    pr, pf = [], []
    for x in rows:
        for g in x.get("gtins_anywhere", []):
            for n in sorted(frg.get(g, ())):
                r = rmap[n]
                pr.append({label: x[idkey], "date": x["date"], "title": x["title"][:110], "gtin14": g, "rc_notice": n, "rc_date": r["date_publication"][:10],
                           "rc_brand": r["marque_produit"], "rc_product": (r["libelle"] or "")[:80], "rc_reason": (r["motif_rappel"] or "")[:100]})
            for n in sorted(fdag.get(g, ())):
                f = fda_by_no[n]
                pf.append({label: x[idkey], "date": x["date"], "title": x["title"][:110], "gtin14": g, "fda_recall_number": n, "fda_firm": f["recalling_firm"],
                           "fda_initiation": f["recall_initiation_date"], "fda_product": f["product_description"][:110], "fda_reason": f["reason_for_recall"][:100]})
    with_g = [x for x in rows if x.get("gtins_anywhere")]
    return {
        "notices_with_valid_gtin": len(with_g), "distinct_gtin14": len({g for x in with_g for g in x["gtins_anywhere"]}),
        "rappelconso": {"rc_food_notices": len(fr), "rc_distinct_gtin14": len(frg), "notices_with_a_gtin_in_rc": len({p[label] for p in pr}),
                        "distinct_shared_gtins": len({p["gtin14"] for p in pr}), "rc_notices_matched": len({p["rc_notice"] for p in pr}), "pairs": pr},
        "openfda_food": {"fda_rows": len(fda), "fda_distinct_gtin14": len(fdag), "notices_with_a_gtin_in_fda": len({p[label] for p in pf}),
                         "distinct_shared_gtins": len({p["gtin14"] for p in pf}), "pairs": pf},
    }


for x in dkf:
    x["id"] = x["link"].split("/tilbagekaldte-produkter/")[-1]
for a in es:
    a["id"] = a["path"]
out["join_gtin"] = {"denmark_fvst": gtin_join(dkf, "id", "dk_notice"), "spain_aesan": gtin_join(es, "id", "es_alert")}
# new-to-new: Denmark EAN vs Spain EAN
dkg = {g: x["id"] for x in dkf for g in x["gtins_anywhere"]}
out["join_gtin"]["denmark_vs_spain_shared_gtins"] = sorted({(g, dkg[g], a["id"]) for a in es for g in a["gtins_anywhere"] if g in dkg})

# ---- Brand token + date window (candidate) ----
STOP = set("""sans marque marques produit produits france fermier fermiere maison saveurs nature rappel retrait
alerta alertas presencia posible productos producto marca espana spain denmark danmark tilbagekald tilbagekalder
fodevarestyrelsen organic original classic premium natural foods food store group company""".split())
toks = lambda s: {t for t in re.findall(r"[a-z]{5,}", norm(s)) if t not in STOP}
dfR = collections.Counter(t for r in fr for t in toks(r["marque_produit"]))
frt = [(r["numero_fiche"], D(r["date_publication"]), toks(r["marque_produit"])) for r in fr]
fsat = [(i["notation"], D(i["created"]), set(re.findall(r"[a-z]{5,}", norm(i["title"] + " " + " ".join(p.get("productName", "") for p in i.get("productDetails", [])) + " " + (i.get("reportingBusiness") or {}).get("commonName", ""))))) for i in fsa]
dfF = collections.Counter(t for _, _, ft in fsat for t in ft)
base = lambda n: re.sub(r"-update-\d+$", "", n)


def brand_join(rows, label, brand_fields, window=45):
    df_new = collections.Counter(t for x in rows for t in set().union(*(toks(b) for f in brand_fields for b in (x.get(f) or []))) if True)
    units_rc, units_fsa = {}, {}
    for x in rows:
        bt = set().union(*(toks(b) for f in brand_fields for b in (x.get(f) or [])))
        bt = {t for t in bt if df_new[t] <= 5}
        if not bt:
            continue
        d = D(x["date"])
        for n, rd, rt in frt:
            sh = {t for t in bt & rt if dfR[t] <= 40}
            if sh and abs((rd - d).days) <= window:
                u = units_rc.setdefault((x["id"], n), {label: x["id"], "date": x["date"], "title": x["title"][:110], "rc_notice": n, "rc_date": rd.isoformat(),
                                                        "rc_brand": rmap[n]["marque_produit"], "rc_product": (rmap[n]["libelle"] or "")[:80],
                                                        "rc_reason": (rmap[n]["motif_rappel"] or "")[:90], "shared_tokens": set()})
                u["shared_tokens"] |= sh
        for n, fd, ft in fsat:
            sh = {t for t in bt & ft if dfF[t] <= 5}
            if sh and abs((fd - d).days) <= window:
                u = units_fsa.setdefault((x["id"], base(n)), {label: x["id"], "date": x["date"], "title": x["title"][:110], "fsa_alert": base(n),
                                                               "fsa_created": fd.isoformat(), "fsa_title": fmap[n]["title"][:110], "shared_tokens": set()})
                u["shared_tokens"] |= sh
    fix = lambda us: [dict(u, shared_tokens=sorted(u["shared_tokens"])) for _, u in sorted(us.items())]
    return {"rule": f"brand token (5+ letters, not in a stop list) rare on the new side (<=5 notices) and on the counterpart (<=40 RappelConso brands / <=5 FSA alerts) appears in the RappelConso brand, or in the FSA title, product names or reporting business; dates within {window} days",
            "rows_with_brand_token": sum(1 for x in rows if set().union(*(toks(b) for f in brand_fields for b in (x.get(f) or [])))),
            "rappelconso": {"notices_in_a_pair": len({u[label] for u in units_rc.values()}), "pairs": fix(units_rc)},
            "uk_fsa": {"notices_in_a_pair": len({u[label] for u in units_fsa.values()}), "pairs": fix(units_fsa)}}


# Denmark: brand words come from the product name and the recalling firm (no brand label); Spain: the "Marca" lines.
for x in dkf:
    x["brand_src"] = (x.get("brands") or []) + (x.get("products") or []) + ([x["recalling_firm"]] if x.get("recalling_firm") else [])
out["join_brand"] = {"spain_aesan": brand_join(es, "es_alert", ("brands",)), "denmark_fvst": brand_join(dkf, "dk_notice", ("brand_src",))}

# ================================================================================================
# 6. fda-recalls (LIVE) capture completeness
# ================================================================================================
cap = {"categories": {}}
for cat in ("food", "drug", "device"):
    j = json.loads(get(f"openfda_{cat}_limit1.json", f"https://api.fda.gov/{cat}/enforcement.json?limit=1"))
    rec = j["results"][0]
    cap["categories"][cat] = {"openfda_total": j["meta"]["results"]["total"], "openfda_last_updated": j["meta"]["last_updated"],
                              "record_fields": sorted(rec.keys()), "openfda_subobject_keys": sorted((rec.get("openfda") or {}).keys())}
live = json.loads(get("aroqon_recalls_stats.json", "https://api.data.aroqon.com/v1/recalls/stats"))
cap["live_stats"] = {c["category"]: {"recalls": c["recalls"], "latest_report": c["latest_report"]} for c in live["categories"]}
cap["live_last_successful_sync"] = live["last_successful_sync"]
cap["live_rolling_windows"] = {k: v["latest_attempt"] for k, v in live.get("source_sync", {}).items()}
# The bulk food file: rows, distinct usable recall numbers (the worker publishes one row per recall number; "N/A" is held as evidence only)
nums = [x["recall_number"] for x in fda]
rs_src = open(os.path.join(REPO, "packages/recall-structuring/src/index.ts"), encoding="utf-8").read()
RN = re.compile("^" + re.search(r"RECALL_NUMBER_SOURCE = '([^']+)'", rs_src).group(1).replace("\\\\", "\\") + "$")
usable = lambda v: bool((v or "").strip()) and not re.match(r"^(?:n/?a|none|unknown|pending|tbd|null|-+)$", (v or "").strip(), re.I) and bool(RN.match((v or "").strip()))
# Drug and device: how many openFDA rows carry no usable recall number (the worker keeps them as evidence only)
cap["unusable_number_rows_by_api"] = {}
for cat in ("drug", "device"):
    q = {}
    for label, qs in (("N/A", 'recall_number.exact:"N/A"'), ("missing", "_missing_:recall_number")):
        b_, err = try_get(f"openfda_{cat}_{label.replace('/', '')}.json", f"https://api.fda.gov/{cat}/enforcement.json?search={qs}&limit=5")
        q[label] = (json.loads(b_)["meta"]["results"]["total"] if b_ else err)
    b_, err = try_get(f"openfda_{cat}_count_recall_number.json", f"https://api.fda.gov/{cat}/enforcement.json?count=recall_number.exact&limit=5")
    q["most_repeated_recall_numbers"] = json.loads(b_)["results"] if b_ else err
    cap["unusable_number_rows_by_api"][cat] = q
cap["food_bulk"] = {"rows": len(fda), "distinct_recall_numbers": len(set(nums)), "duplicate_rows": len(nums) - len(set(nums)),
                    "not_usable_by_isUsableRecallNumber": [n for n in nums if not usable(n)],
                    "irregular_but_usable_numbers": sum(1 for n in nums if usable(n) and not re.match(r"^[A-Z]-\d{4}-\d{4}$", n)),
                    "report_date_range": [min(x["report_date"] for x in fda), max(x["report_date"] for x in fda)], "last_updated": fdaj["meta"]["last_updated"]}
# Columns the worker stores (D1) vs the openFDA record fields
mig = "".join(open(os.path.join(REPO, "apps/recalls-worker/migrations", f), encoding="utf-8").read() for f in sorted(os.listdir(os.path.join(REPO, "apps/recalls-worker/migrations"))))
cols = re.search(r"CREATE TABLE IF NOT EXISTS recall \((.*?)\n\);", mig, re.S).group(1)
d1_cols = sorted({ln.split()[0] for ln in cols.splitlines() if ln.strip() and not ln.strip().startswith("--")} - {"raw"} | {"raw_ref"})
cap["d1_recall_columns"] = d1_cols
sync_src = open(os.path.join(REPO, "apps/recalls-worker/src/sync.ts"), encoding="utf-8").read()
store_src = open(os.path.join(REPO, "apps/recalls-worker/src/store.ts"), encoding="utf-8").read()
cap["code_facts"] = {
    "history_start_constant": re.search(r"HISTORY_START = '([^']+)'", sync_src).group(1),
    "raw_record_is_full_json": "const raw = JSON.stringify(record);" in store_src,
    "r2_put_in_sync": "env.RAW_ARTIFACTS.put(key, bundle.body" in sync_src,
    "r2_key_pattern": re.search(r"const key = `([^`]+)`", sync_src).group(1),
    "unchanged_records_keep_first_bundle_comment": "Unchanged\n        // records keep pointing at the bundle that first carried their bytes." in sync_src,
    "fetch_url_template": re.search(r"const url = `([^`]+)`", sync_src).group(1),
}
fields = sorted(set().union(*(set(v["record_fields"]) for v in cap["categories"].values())))
direct = {"recall_number": "recall_number", "event_id": "event_id", "classification": "classification", "status": "status", "voluntary_mandated": "voluntary",
          "recalling_firm": "firm_name", "city": "firm_city", "state": "firm_state", "postal_code": "firm_postal_code", "country": "firm_country",
          "recall_initiation_date": "initiated_on", "center_classification_date": "classified_on", "report_date": "reported_on", "termination_date": "terminated_on",
          "product_description": "product_description", "reason_for_recall": "reason_for_recall"}
derived = {"distribution_pattern": "nationwide_us, international + recall_key state/country", "product_quantity": "quantity_total, quantity_unit",
           "code_info": "structured codes + recall_key gtin/lot/ndc/serial/model/expiration", "more_code_info": "structured codes (parseCodes input)",
           "openfda": "package_ndc/product_ndc into structured NDC codes; other keys raw JSON in R2 only"}
cap["field_coverage"] = {f: ("column " + direct[f]) if f in direct else ("derived: " + derived[f]) if f in derived else "raw JSON in R2 only" for f in fields}
out["fda_recalls_capture"] = cap

write(__file__, out)
