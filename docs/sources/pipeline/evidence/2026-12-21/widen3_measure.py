#!/usr/bin/env python3
"""Round 45 (2026-12-21), widening food-and-health-recalls-global / home-product-recalls-global (prefix widen3).

Screens national recall publishers that are not yet in the registry (members already present, such as RappelConso,
AESAN, Denmark FVST, FSA, FSAI, Hong Kong CFS, FSANZ, NZ MPI/MBIE, OPSS, Safety Gate, ACCC, USCG, Transport Canada,
Health Canada and NVWA, are not re-screened; Italy, Belgium, Sweden, Germany lebensmittelwarnung.de and Singapore
SFA were parked in earlier rounds):
  1. UK, Food Standards Scotland alerts (foodstandards.gov.scot/alerts): Scotland-only notices plus listing cards that
     cite FSA alert references;
  2. Hungary, Nébih termékvisszahívás (portal.nebih.gov.hu, public Liferay object REST list);
  3. Switzerland, RecallSwiss (recallswiss.admin.ch, BLV and other federal market-surveillance bodies; public JSON);
  4. Austria, AGES Produktwarnungen und Produktrückrufe (ages.at);
  5. Luxembourg, sécurité alimentaire (securite-alimentaire.public.lu);
  6. Norway, Mattilsynet tilbakekallinger (mattilsynet.no);
  7. reachability only: Japan MHLW IFAS food recall register, Japan METI product recalls, Germany BAuA product recalls.
For every reachable member it measures counts, dates, cadence, identifiers and free text, and reads the reuse terms
verbatim. It then measures links to existing members: the FSA alert reference an FSS listing card cites (resolved in
the FSA alerts API), and rare-brand-token + 45-day candidate pairs with the RappelConso food export
(fr-rappelconso-v2) and the FSA alerts (uk-fsa-food-alerts), as round 44 (evidence/2026-12-20/widen2_measure.py) did.
Finally it re-measures the Health Canada organisation-filter capture gap of the LIVE member
health-canada-consumer-product-recalls in today's open-data index, and samples 10 of those rows for HTTP status.

Run: SCOUT_CACHE=<dir> python3 widen3_measure.py  (writes widen3_measure.json next to this file). Stdlib only, except
that `pdftotext` (poppler) is called through subprocess for two RecallSwiss press-release PDFs when it is installed.
"""
import collections, datetime as dt, gzip, html, json, random, re, shutil, subprocess, tempfile, unicodedata
from scoutlib import get, status, write, try_get
from termslib import check, visible

out = {"run_date": "2026-12-21"}
gunzip = lambda b: gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b
D = lambda s: dt.date.fromisoformat(s[:10])
MON = {m: i + 1 for i, m in enumerate("january february march april may june july august september october november december".split())}


def main_text(body):
    t = body.decode("utf-8", "replace")
    m = re.search(r"<main[^>]*>(.*?)</main>", t, re.S)
    t = m.group(1) if m else t
    t = re.sub(r"<script.*?</script>|<style.*?</style>|<nav.*?</nav>", " ", t, flags=re.S)
    t = re.sub(r"<br\s*/?>|</p>|</li>|</h\d>|</div>|</tr>|</td>|</th>", "\n", t)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    return "\n".join(re.sub(r"[ \t\u00a0\u200b]+", " ", x).strip() for x in t.splitlines() if x.strip())


def gs1_valid(g):
    if not g.isdigit() or len(g) not in (8, 12, 13, 14) or set(g) == {"0"}:
        return False
    t = sum(int(c) * (3 if i % 2 == 0 else 1) for i, c in enumerate(reversed(g[:-1])))
    return (10 - t % 10) % 10 == int(g[-1])


def gtins_in(text):
    s = set()
    for c in re.findall(r"(?<![\d/.,-])\d[\d ]{10,16}\d(?![\d/.,])", text):
        c = c.replace(" ", "")
        if len(c) in (12, 13, 14) and gs1_valid(c):
            s.add(c.zfill(14))
    return s


norm = lambda s: unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
HAZ = (("listeria", r"listeri"), ("salmonella", r"salmonel"), ("e_coli_stec", r"\bcoli\b|STEC|VTEC"),
       ("allergen", r"allerg|undeclared|not mentioned on the label|nicht deklariert|nem jelölt|allergén"),
       ("foreign_body", r"metal|plastic|glass|stone|fragment|Fremdkörper|fém|műanyag|üveg"),
       ("toxin_or_contaminant", r"aflatox|ochratox|alkaloid|ethylene oxide|lead|mercury|cadmium|pesticide|toxin|etilén-oxid|mikotoxin"))

# ================================================================================================
# 1. Food Standards Scotland alerts
# ================================================================================================
cards, last_page = [], None
for page in range(1, 60):
    u = "https://www.foodstandards.gov.scot/alerts" + ("" if page == 1 else f"?&page={page}")
    b, err = try_get(f"fss_list_{page:02d}.html", u)
    if not b:
        break
    t = b.decode("utf-8", "replace")
    found = re.findall(r'<a href="([^"]+)" class="grid-card">\s*(?:<div class="grid-card-label">\s*(.*?)</div>)?\s*<div class="grid-card-info">\s*<date>([^<]+)</date>\s*<div class="grid-card-title"><h3>(.*?)</h3>', t, re.S)
    if not found:
        break
    for href, label, d, title in found:
        dd = d.strip().split()
        cards.append({"href": html.unescape(href), "label": re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", label or ""))).strip(),
                      "date": f"{dd[2]}-{MON[dd[1].lower()]:02d}-{int(dd[0]):02d}", "title": html.unescape(title).strip(), "page": page})
    last_page = page
    pages_listed = [int(x) for x in re.findall(r"page=(\d+)", t)]
    if pages_listed and page >= max(pages_listed):
        break
own = [c for c in cards if c["href"].startswith("/alerts/") or "foodstandards.gov.scot/alerts/" in c["href"]]
# Cards for UK-wide alerts link the FSA alert page (alerts.food.gov.uk since 2026, www.food.gov.uk before); the last
# path segment is the FSA alert reference (notation), e.g. fsa-prin-57-2026 or fsa-aa-56-2026-update-1.
FSA_LINK = re.compile(r"/news-alerts/alert/(fsa-[a-z]+-\d+-\d{4}(?:-update-\d+)?)/?$", re.I)
cited = [c for c in cards if FSA_LINK.search(c["href"])]
other_cards = [c for c in cards if c not in own and c not in cited]
for c in cited:
    c["fsa_ref"] = FSA_LINK.search(c["href"]).group(1).upper().replace("-UPDATE-", "-update-")
def table_products(markup):
    """First-column cells of every product table whose header names a product (FSS 'Product details' tables)."""
    names = set()
    for tb in re.findall(r"<table.*?</table>", markup, re.S):
        rows = re.findall(r"<tr[^>]*>(.*?)</tr>", tb, re.S)
        if not rows:
            continue
        cell = lambda x: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip()
        head = [cell(x) for x in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", rows[0], re.S)]
        if not head or not re.search(r"product", head[0], re.I):
            continue
        for r in rows[1:]:
            cells = [cell(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)]
            if cells and 2 <= len(cells[0]) <= 120:
                names.add(cells[0])
    return names


FSS_TEXT = {}
for c in own:
    slug = c["href"].rstrip("/").rsplit("/", 1)[-1]
    b, err = try_get(f"fss_alert_{slug[:120]}.html", "https://www.foodstandards.gov.scot" + c["href"] if c["href"].startswith("/") else c["href"])
    c["http_error"] = err
    t = main_text(b) if b else ""
    t = t.split("Did you find this helpful?")[0]
    FSS_TEXT[c["href"]] = t
    c["id"] = slug
    f = re.match(r"(?:Update \d+ - )?(.+?) (?:recalls|is recalling|withdraws|is withdrawing|recall)\b", c["title"])
    c["firm"] = f.group(1) if f else None
    c["products"] = sorted(table_products(b.decode("utf-8", "replace")) if b else [])
    c["batch"] = bool(re.search(r"Batch [Cc]ode|Lot [Nn]umber|Batch [Nn]umber", t))
    c["use_by_or_bb"] = bool(re.search(r"Use [Bb]y|Best [Bb]efore", t))
    c["gtins_anywhere"] = sorted(gtins_in(t))
    c["cites_fsa"] = sorted(set(m.upper() for m in re.findall(r"\b(FSA-(?:PRIN|AA|FAFA)-\d{2}-\d{4})\b", t, re.I)))
    c["risk_line"] = (re.search(r"Risk\s*:\s*\n?\s*([^\n]{1,120})", t) or [None, None])[1]
    c["chars"] = len(t)
    c["brand_src"] = ([c["firm"]] if c["firm"] else []) + c["products"]
cd = sorted(c["date"] for c in cards)
fss_weeks = collections.Counter(D(c["date"]).isocalendar()[:2] for c in own if c["date"] >= "2026-01-01")
out["scotland_fss"] = {
    "listing_url": "https://www.foodstandards.gov.scot/alerts", "listing_pages_read": last_page, "cards": len(cards),
    "oldest": cd[0] if cd else None, "newest": cd[-1] if cd else None,
    "by_year": dict(sorted(collections.Counter(x[:4] for x in cd).items())),
    "labels": dict(collections.Counter(c["label"] for c in cards).most_common()),
    "fss_own_alert_pages": len(own), "fss_own_by_year": dict(sorted(collections.Counter(c["date"][:4] for c in own).items())),
    "fss_own_pages_ok": sum(1 for c in own if not c.get("http_error")),
    "weeks_of_2026_with_an_fss_own_alert": len(fss_weeks),
    "cards_citing_an_fsa_alert": len(cited), "cards_other": len(other_cards), "other_card_examples": [c["href"] for c in other_cards[:5]], "distinct_fsa_refs_cited": len({c["fsa_ref"] for c in cited}),
    "own_with_firm_in_title": sum(1 for c in own if c["firm"]), "own_with_product_name": sum(1 for c in own if c["products"]),
    "own_with_batch_code": sum(1 for c in own if c["batch"]), "own_with_use_by_or_best_before": sum(1 for c in own if c["use_by_or_bb"]),
    "own_with_valid_gtin": sum(1 for c in own if c["gtins_anywhere"]), "own_text_citing_an_fsa_ref": sum(1 for c in own if c["cites_fsa"]),
    "own_free_text_characters": sum(c["chars"] for c in own),
    "own_hazard_mentions": {k: sum(1 for c in own if re.search(p, c["title"] + " " + (c["risk_line"] or ""), re.I)) for k, p in HAZ},
    "sample_own": [{k: c.get(k) for k in ("href", "date", "label", "title", "firm", "products", "risk_line")} for c in own[:3]],
    "sample_cited": [{k: c.get(k) for k in ("href", "date", "label", "title", "fsa_ref")} for c in cited[:3]],
}

# ================================================================================================
# 2. Hungary Nébih
# ================================================================================================
hu_list = json.loads(get("hu_recalls.json", "https://portal.nebih.gov.hu/o/c/datalisttermekvisszahivases/?pageSize=500", accept="application/json"))
HU = []
for x in hu_list["items"]:
    raw = x.get("reszletek") or ""
    t = main_text(raw.encode())
    lab = lambda k: [m.strip(" :") for m in re.findall(rf"{k}\s*:?\s*([^\n]{{1,120}})", t)]
    r = {"id": str(x["id"]), "date": x["datum"][:10], "title": (x.get("termekNeve") or "").strip(), "problem": (x.get("problemaJellege") or "").strip(),
         "notifier": (lab("Bejelentő") or [None])[0], "mode": (lab("Visszahívás módja") or [None])[0],
         "rasff": sorted(set(re.findall(r"\b(20\d{2}\.\d{4,5})\b", t))), "brands": sorted(set(lab("Márka"))), "origin": (lab("Termékek eredete") or [None])[0],
         "lots": sorted(set(lab("Tételszám"))), "best_before": bool(re.search(r"Minőségmegőrzési idő|Fogyaszthatósági idő|Lejárati", t)),
         "gtins_anywhere": sorted(gtins_in(t)), "ean_label": bool(re.search(r"EAN|vonalkód", t, re.I)), "images_in_text": raw.count("<img"),
         "chars": len(t)}
    r["products"] = sorted(set(lab("Termék megnevezése")))
    r["brand_src"] = r["brands"] + ([r["notifier"]] if r["notifier"] else []) + [r["title"]]
    HU.append(r)
hud = sorted(r["date"] for r in HU)
out["hungary_nebih"] = {
    "api_url": "https://portal.nebih.gov.hu/o/c/datalisttermekvisszahivases/?pageSize=500", "totalCount": hu_list.get("totalCount"),
    "items": len(HU), "oldest": hud[0] if hud else None, "newest": hud[-1] if hud else None,
    "by_year": dict(sorted(collections.Counter(x[:4] for x in hud).items())),
    "item_fields": sorted(hu_list["items"][0].keys()) if hu_list["items"] else [],
    "items_with_creator_person_name": sum(1 for x in hu_list["items"] if (x.get("creator") or {}).get("familyName")),
    "with_rasff_reference": sum(1 for r in HU if r["rasff"]), "with_brand": sum(1 for r in HU if r["brands"]),
    "with_notifier": sum(1 for r in HU if r["notifier"]), "with_lot": sum(1 for r in HU if r["lots"]),
    "with_best_before": sum(1 for r in HU if r["best_before"]), "with_valid_gtin": sum(1 for r in HU if r["gtins_anywhere"]),
    "with_ean_label": sum(1 for r in HU if r["ean_label"]), "with_embedded_images": sum(1 for r in HU if r["images_in_text"]),
    "origins": dict(collections.Counter(r["origin"] for r in HU if r["origin"]).most_common(10)),
    "recall_mode": dict(collections.Counter(r["mode"] for r in HU if r["mode"]).most_common()),
    "problem_types": dict(collections.Counter(r["problem"] for r in HU).most_common(12)),
    "free_text_characters": sum(r["chars"] for r in HU),
    "sample": [{k: r[k] for k in ("id", "date", "title", "problem", "notifier", "rasff", "brands", "lots")} for r in HU[:3]],
}
hb, err = try_get("hu_listing.html", "https://portal.nebih.gov.hu/termekvisszahivas")
out["hungary_nebih"]["listing_page_object_path_present"] = bool(hb and b'object-path="datalisttermekvisszahivases"' in hb)

# ================================================================================================
# 3. Switzerland RecallSwiss
# ================================================================================================
RS = "https://www.recallswiss.admin.ch/customer-access-backend/resources/recalls"
rs_entries, rs_meta = [], {}
for p in range(1, 20):
    j = json.loads(get(f"ch_recalls_p{p}.json", f"{RS}?pageSize=200&page={p}", accept="application/json"))
    rs_meta = {k: j[k] for k in ("pageSize", "pages", "count")}
    rs_entries += j["entries"]
    if p >= j["pages"]:
        break
rsd = []
for e in rs_entries:
    m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", e.get("metaDe") or "")
    e["_date"] = f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}" if m else None
    if e["_date"]:
        rsd.append(e["_date"])
rsd.sort()
rs_detail = json.loads(get("ch_recall_1220.json", f"{RS}/1220", accept="application/json"))
pdf_text = None
if shutil.which("pdftotext"):
    pb = get("ch_recall_1220_de.pdf", rs_detail["documents"][0]["urlDe"])
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(pb)
        f.flush()
        pdf_text = subprocess.run(["pdftotext", "-layout", f.name, "-"], capture_output=True, text=True).stdout
out["switzerland_recallswiss"] = {
    "api_url": RS, "meta": rs_meta, "entries_read": len(rs_entries), "distinct_ids": len({e["id"] for e in rs_entries}),
    "oldest": rsd[0] if rsd else None, "newest": rsd[-1] if rsd else None, "by_year": dict(sorted(collections.Counter(x[:4] for x in rsd).items())),
    "authority": dict(collections.Counter(e["marktaufsichtsbehoerde"]["kuerzelDe"] for e in rs_entries).most_common()),
    "languages_per_entry": ["De", "Fr", "It"],
    "detail_keys": sorted(rs_detail.keys()), "detail_type": rs_detail.get("type"),
    "detail_taxonomy": {"branche": rs_detail["kodierung"]["produktegruppe"]["branche"]["nameDe"], "produktegruppe": rs_detail["kodierung"]["produktegruppe"]["nameDe"],
                        "gefahr": rs_detail["kodierung"]["gefahr"]["nameDe"], "inverkehrbringer": rs_detail["kodierung"]["inverkehrbringer"]["nameDe"]},
    "detail_disclaimer_de": rs_detail.get("disclaimerDe"),
    "press_release_pdf_text_head": (pdf_text or "")[:600] if pdf_text else None,
    "press_release_pdf_has_mhd": bool(pdf_text and re.search(r"Mindesthaltbarkeit|MHD", pdf_text)),
}

# ================================================================================================
# 4-6. Austria AGES, Luxembourg, Norway Mattilsynet (reach, volume)
# ================================================================================================
ab = get("at_ages_list.html", "https://www.ages.at/mensch/produktwarnungen-produktrueckrufe").decode("utf-8", "replace")
out["austria_ages"] = {"recall_links_on_page_1": len(set(re.findall(r'href="(/mensch/produktwarnungen-produktrueckrufe/produkt/[^"]+)"', ab))),
                       "last_listing_page": max([int(x) for x in re.findall(r"page%5D=(\d+)", ab)] or [1])}
lb = get("lu_actualites.html", "https://securite-alimentaire.public.lu/fr/actualites.html").decode("utf-8", "replace")
out["luxembourg_alimentaire"] = {"filter_rappels_de_produits_present": "Rappels de produits" in html.unescape(lb)}
mb = get("no_list.html", "https://www.mattilsynet.no/tilbakekallinger").decode("utf-8", "replace")
msm = get("no_sitemap.xml", "https://www.mattilsynet.no/sitemap.xml").decode("utf-8", "replace")
mpages = re.findall(r"<url><loc>(https://www\.mattilsynet\.no/tilbakekallinger/[^<]+)</loc><lastmod>([^<]+)</lastmod>", msm)
mlm = sorted(x[1][:10] for x in mpages)
hits = re.search(r"Treff:\s*(\d+)\s*tilbakekallinger", visible(mb))
out["norway_mattilsynet"] = {"listing_hits": int(hits.group(1)) if hits else None, "sitemap_urls": msm.count("<loc>"),
                             "sitemap_recall_pages": len(mpages), "recall_page_lastmod_oldest": mlm[0] if mlm else None, "recall_page_lastmod_newest": mlm[-1] if mlm else None,
                             "recall_lastmod_by_year": dict(sorted(collections.Counter(x[:4] for x in mlm).items()))}

# ================================================================================================
# 7. Reachability only
# ================================================================================================
reach = {}
for u in ("https://ifas.mhlw.go.jp/faspub/", "https://www.meti.go.jp/product_safety/recall/index.html",
          "https://www.baua.de/DE/Themen/Monitoring-Evaluation/Produktsicherheit/Produktrueckrufe/Produktrueckrufe_node.html",
          "https://www.konsumentverket.se/produktsakerhet/aterkallelser/"):
    try:
        reach[u] = status(u, timeout=30)
    except Exception as e:  # connection failure is recorded, not hidden
        reach[u] = type(e).__name__
out["reachability_only"] = reach

# ================================================================================================
# Terms (verbatim)
# ================================================================================================
out["terms_check"] = [
    check("t_fss_copyright.html", "https://www.foodstandards.gov.scot/copyright",
          ["You may use and re-use the information featured on this website (not including logos) free of charge in any format or medium, under the terms of the Open Government Licence .",
           "Any material on this site which is identified as the copyright of a third party is not covered by Crown copyright."]),
    check("t_ogl3.html", "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/",
          ["exploit the Information commercially and non-commercially for example, by combining it with other Information, or by including it in your own product or application."]),
    check("t_admin_ch_rechtliches.html", "https://www.admin.ch/de/rechtliches",
          ["Die Urheber- und alle anderen Rechte an Inhalten, Bildern, Fotos oder anderen Dateien auf den Websites der Bundesbehörden gehören ausschliesslich diesen oder den speziell genannten Rechtsinhabern.",
           "Für die Reproduktion jeglicher Elemente ist die schriftliche Zustimmung der Urheberrechtsträger im Voraus einzuholen."]),
    check("t_ages_impressum.html", "https://www.ages.at/impressum",
          ["Die Vervielfältigung von Texten und Daten einschließlich der (digitalen) Speicherung und Nutzung auf optischen und elektronischen Datenträgern darf nur mit vorheriger schriftlicher Zustimmung durch die AGES erfolgen.",
           "Der Download sowie der Ausdruck zum persönlichen, nicht kommerziellen Gebrauch ist jedoch gestattet."]),
    check("t_lu_aspects_legaux.html", "https://securite-alimentaire.public.lu/fr/support/aspects-legaux.html",
          ["De plus, aucune reproduction des informations ou Services, totale ou partielle, sous quelque forme que ce soit et par quelque moyen que ce soit, n'est permise sans l'autorisation écrite préalable de l’Organisme.",
           "Les documents ne peuvent être utilisés qu'à titre personnel, pour information et dans un cadre strictement privé ;"]),
    check("t_no_bruke_innhold.html", "https://www.mattilsynet.no/om-mattilsynet/vil-du-bruke-innhold-fra-mattilsynet",
          ["Mattilsynet.no har mange tekstar som du gjerne kan spreie, så lenge du følger retningslinjene du finn her.",
           "Du kan ikkje bruke tekstane i samanhengar der dei kan misforståast, mistolkast eller villeie.",
           "Du må oppgi oss som kjelde, og under ser du eksempel på korleis du kan gjere det."]),
    check("t_hu_kozadatok.html", "https://portal.nebih.gov.hu/kozadatok-ujrahasznositasa", [],
          keywords=("szerzői", "engedély", "díjmentes", "ingyenes", "kereskedelmi")),
]
for t in out["terms_check"]:
    t["keyword_sentences"] = t.get("keyword_sentences", [])[:4]

# ================================================================================================
# Existing members for the joins
# ================================================================================================
DS = "https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/rappelconso-v2-gtin-espaces"
fr = json.loads(gunzip(get("fr_rc_food.json", DS + '/exports/json?where=categorie_produit%3D%22alimentation%22', timeout=600)))
rmap = {r["numero_fiche"]: r for r in fr}
fsaj = json.loads(get("fsa_alerts.json", "https://data.food.gov.uk/food-alerts/id?_limit=5000"))
fsa = fsaj["items"]
fmap = {i["notation"].upper(): i for i in fsa}

# ---- Declared: FSS listing card -> cited FSA alert reference ----
res = []
for c in cited:
    f = fmap.get(c["fsa_ref"].upper())
    res.append({"fss_date": c["date"], "fss_title": c["title"][:110], "fsa_ref": c["fsa_ref"], "in_fsa_api": bool(f),
                "fsa_created": f["created"] if f else None, "fsa_title": f["title"][:110] if f else None,
                "days_apart": (D(c["date"]) - D(f["created"])).days if f else None,
                "same_title": bool(f and norm(re.sub(r"^Update \d+ - ", "", c["title"])) == norm(re.sub(r"^Update \d+ - ", "", f["title"])))})
out["join_fss_cited_fsa_ref"] = {
    "cards_citing": len(res), "resolved_in_fsa_api": sum(1 for r in res if r["in_fsa_api"]),
    "resolved_same_title": sum(1 for r in res if r["same_title"]),
    "resolved_within_7_days": sum(1 for r in res if r["in_fsa_api"] and abs(r["days_apart"]) <= 7),
    "fsa_alerts_total": len(fsa), "unresolved": [r for r in res if not r["in_fsa_api"]][:20],
    "seeded_pairs": random.Random(20261221).sample([r for r in res if r["in_fsa_api"]], min(20, sum(1 for r in res if r["in_fsa_api"]))),
}

# ---- Brand token + 45-day window (candidate), as round 44 ----
STOP = set("""sans marque marques produit produits france fermier fermiere maison saveurs nature rappel retrait
recalls recall recalling withdraws various products product range limited foods food store stores group company
scotland scottish organic original classic premium natural because undeclared bakery butchers butcher market
termek termekek marka izesitett markaju""".split())
toks = lambda s: {t for t in re.findall(r"[a-z]{5,}", norm(s)) if t not in STOP}
dfR = collections.Counter(t for r in fr for t in toks(r["marque_produit"]))
frt = [(r["numero_fiche"], D(r["date_publication"]), toks(r["marque_produit"])) for r in fr]
fsat = [(i["notation"], D(i["created"]), set(re.findall(r"[a-z]{5,}", norm(i["title"] + " " + " ".join(p.get("productName", "") for p in i.get("productDetails", [])) + " " + (i.get("reportingBusiness") or {}).get("commonName", ""))))) for i in fsa]
dfF = collections.Counter(t for _, _, ft in fsat for t in ft)
base = lambda n: re.sub(r"-update-\d+$", "", n, flags=re.I)


def brand_join(rows, label, window=45, to_fsa=True):
    df_new = collections.Counter(t for x in rows for t in set().union(*(toks(b) for b in x["brand_src"])))
    units_rc, units_fsa = {}, {}
    for x in rows:
        bt = {t for t in set().union(*(toks(b) for b in x["brand_src"])) if df_new[t] <= 5}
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
        if not to_fsa:
            continue
        for n, fd, ft in fsat:
            sh = {t for t in bt & ft if dfF[t] <= 5}
            if sh and abs((fd - d).days) <= window:
                u = units_fsa.setdefault((x["id"], base(n)), {label: x["id"], "date": x["date"], "title": x["title"][:110], "fsa_alert": base(n),
                                                               "fsa_created": fd.isoformat(), "fsa_title": fmap[n.upper()]["title"][:110], "shared_tokens": set()})
                u["shared_tokens"] |= sh
    fix = lambda us: [dict(u, shared_tokens=sorted(u["shared_tokens"])) for _, u in sorted(us.items())]
    return {"rule": f"brand, firm or product token (5+ letters, not in a stop list) rare on the new side (<=5 notices) and on the counterpart (<=40 RappelConso brands / <=5 FSA alerts) appears in the RappelConso brand, or in the FSA title, product names or reporting business; dates within {window} days",
            "rows": len(rows), "rows_with_token": sum(1 for x in rows if set().union(*(toks(b) for b in x["brand_src"]))),
            "rappelconso": {"notices_in_a_pair": len({u[label] for u in units_rc.values()}), "pairs": fix(units_rc)},
            "uk_fsa": {"notices_in_a_pair": len({u[label] for u in units_fsa.values()}), "pairs": fix(units_fsa)}}


out["join_brand"] = {"scotland_fss_own": brand_join(own, "fss_alert"), "hungary_nebih": brand_join(HU, "hu_notice")}
# GTIN (declared) from the new members against RappelConso, if any carry one
frg = collections.defaultdict(set)
for r in fr:
    for item in r.get("identification_produits") or []:
        c = (item.split("$")[0] or "").strip().replace(" ", "")
        if gs1_valid(c) and len(c) >= 12:
            frg[c.zfill(14)].add(r["numero_fiche"])
out["join_gtin"] = {lab: {"rows_with_valid_gtin": sum(1 for x in rows if x["gtins_anywhere"]),
                          "rows_sharing_a_gtin_with_rappelconso": sum(1 for x in rows if any(g in frg for g in x["gtins_anywhere"])),
                          "pairs": sorted({(x["id"], g, n) for x in rows for g in x["gtins_anywhere"] for n in frg.get(g, ())})}
                    for lab, rows in (("scotland_fss_own", own), ("hungary_nebih", HU))}
out["join_gtin"]["rappelconso_food_notices"] = len(fr)
out["join_gtin"]["rappelconso_distinct_gtin14"] = len(frg)

# ================================================================================================
# Capture completeness: Health Canada organisation-filter gap (LIVE health-canada-consumer-product-recalls)
# ================================================================================================
hc = json.loads(get("hc_index.json", "https://recalls-rappels.canada.ca/sites/default/files/opendata-donneesouvertes/HCRSAMOpenData.json", timeout=600).decode("utf-8-sig"))
CONSUMER = r"Household|Consumer products|Electronics|Chemicals|Outdoor|Sports|Children|Toys|Clothing|Furniture|Appliances"  # the 2026-12-13 rule
gap = [h for h in hc if h.get("Organization") in ("HC", "Communications and Public Affairs Branch") and re.search(CONSUMER, h.get("Category") or "", re.I)]
cps = [h for h in hc if h.get("Organization") == "Consumer product safety"]
dates = sorted((h.get("Last updated") or "")[:10] for h in gap if h.get("Last updated"))
samp = random.Random(20261221).sample(gap, min(10, len(gap)))
sample_status = []
for h in samp:
    sample_status.append({"nid": h["NID"], "org": h["Organization"], "category": h.get("Category"), "title": (h.get("Title") or "").strip()[:100],
                          "last_updated": (h.get("Last updated") or "")[:10], "url": h.get("URL"),
                          "source_url_status": status(h["URL"]) if h.get("URL") else None,
                          "data_aroqon_status": status("https://data.aroqon.com/product-recalls/hc-" + h["NID"])})
out["hc_org_filter_gap"] = {
    "index_rows": len(hc), "organizations": dict(collections.Counter(h.get("Organization") for h in hc).most_common()),
    "consumer_product_safety_rows": len(cps),
    "rule": "Organization in ('HC', 'Communications and Public Affairs Branch') and Category matches " + CONSUMER + " (the 2026-12-13 rule)",
    "gap_rows": len(gap), "gap_by_org": dict(collections.Counter(h["Organization"] for h in gap)),
    "gap_by_category": dict(collections.Counter(h.get("Category") for h in gap).most_common()),
    "gap_last_updated_oldest": dates[0] if dates else None, "gap_last_updated_newest": dates[-1] if dates else None,
    "gap_newer_than_2026_12_13": sum(1 for d in dates if d > "2026-12-13"),
    "all_rows_under_cpab": sum(1 for h in hc if h.get("Organization") == "Communications and Public Affairs Branch"),
    "all_rows_under_hc": sum(1 for h in hc if h.get("Organization") == "HC"),
    "sample_seed": 20261221, "sample": sample_status,
    "sample_source_200": sum(1 for s in sample_status if s["source_url_status"] == 200),
    "sample_data_aroqon_200": sum(1 for s in sample_status if s["data_aroqon_status"] == 200),
}

write(__file__, out)
