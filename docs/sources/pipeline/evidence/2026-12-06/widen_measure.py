"""Round 40 (2026-12-06) widening: Netherlands NVWA safety warnings (veiligheidswaarschuwingen) as a new
member of home-product-recalls-global, joined to France's RappelConso V2 and to EU Safety Gate weekly reports
by check-digit-valid GTIN (the NVWA page prints it as "Streepjescode" or "EAN-code").
Run: SCOUT_CACHE=<scratch dir> python3 -I -B widen_measure.py  (stdlib only; writes widen_measure.json).
Only organisation, brand, product and place names are kept; NVWA pages name firms, not people."""
import collections, datetime as dt, gzip, html, json, os, random, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as S

out = {"run_date": "2026-12-06"}


def gs1_valid(code):
    if not code.isdigit() or len(code) not in (8, 12, 13, 14):
        return False
    d = [int(c) for c in code]
    s = sum(x * (3 if i % 2 == 0 else 1) for i, x in enumerate(reversed(d[:-1])))
    return (10 - s % 10) % 10 == d[-1]


def gunzip(b):
    return gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b


def text(b):
    t = b.decode("utf-8", "replace")
    m = re.search(r"<main.*?</main>", t, re.S)
    t = m.group(0) if m else t
    t = re.sub(r"<script.*?</script>", "", t, flags=re.S)
    t = re.sub(r"<[^>]+>", " ", t)
    return html.unescape(re.sub(r"\s+", " ", t)).strip()


# --- 1. NVWA warning URLs from the sitemap ---------------------------------------------------------------
idx = S.get("nvwa_sitemap.xml", "https://www.nvwa.nl/sitemap.xml").decode()
urls = []
for i, loc in enumerate(re.findall(r"<loc>(.*?)</loc>", idx)):
    body, err = S.try_get(f"nvwa_sm_{i}.xml", loc)
    if body:
        urls += re.findall(r"<loc>(.*?)</loc>", body.decode("utf-8", "replace"))
WARN = re.compile(r"^https://www\.nvwa\.nl/(documenten|actueel/nieuws)/(\d{4})/(\d{2})/(\d{2})/(?:belangrijke-)?veiligheidswaarschuwing-")
wurls = sorted({u for u in urls if WARN.match(u)})
out["nvwa_sitemap"] = {"sitemap_files": len(re.findall(r"<loc>", idx)), "urls_in_sitemaps": len(urls), "warning_urls": len(wurls),
                       "by_section": dict(collections.Counter(WARN.match(u).group(1) for u in wurls))}

# --- 2. Read every warning page -------------------------------------------------------------------------
LABELS = {
    "product": r"\bProduct(?:en)?:", "barcode_label": r"\b(?:Streepjescode|EAN|Barcode|GTIN)", "best_before_THT": r"\(THT\)|\bTHT\b|Ten minste houdbaar",
    "use_by_TGT": r"\bTGT\b|Te gebruiken tot", "batch_or_lot": r"\b(?:Batch|Lot|Partij)(?:nummer|code)?s?\b", "article_or_model_number": r"\b(?:Artikelnummer|Art\.?nr|Modelnummer|Model|Typenummer)",
    "sale_period": r"\bVerkoopperiode\b|verkocht (?:van|tussen|in de periode)", "points_of_sale": r"\bVerkooppunt|verkocht (?:in|bij|via) de", "allergen": r"\ballergen|niet op het etiket|niet vermeld",
    "pathogen": r"\b(?:Listeria|Salmonella|E\. ?coli|STEC|Bacillus cereus|norovirus|hepatitis)", "foreign_body": r"\b(?:glas|metaal|plastic|steentjes)\b(?:deeltjes|stukjes|scherven)?",
    "safety_gate_word": r"\b(?:Safety Gate|RAPEX)\b", "safety_gate_case_number": r"\b(?:A12/\d{4,5}/\d{2}|SR/\d{4,5}/\d{2})\b",
    "firm_site_link": r"Bekijk de waarschuwing op de website|Zie de website van",
}
rows = []
for u in wurls:
    sec, y, m, d = WARN.match(u).groups()
    slug = u.rsplit("/", 1)[1]
    body, err = S.try_get("nvwa_w_" + re.sub(r"[^a-z0-9]+", "_", u.split("nvwa.nl/")[1])[:180] + ".html", u)
    if body is None:
        rows.append({"url": u, "error": err})
        continue
    t = text(body)
    t = t.split("Blijf op de hoogte van veiligheidswaarschuwingen")[0] if "Blijf op de hoogte" in t else t
    tail = body.decode("utf-8", "replace")
    # The page's own newsletter call-to-action names the stream: /abonneren/nieuwsbrieven/veiligheidswaarschuwingen-food or -non-food.
    kind = "non_food" if "veiligheidswaarschuwingen-non-food" in tail else ("food_or_feed" if "veiligheidswaarschuwingen-food" in tail else "unstated")
    pm = re.search(r"(?:Nieuwsbericht|Waarschuwing|Document)\s+(\d{2})-(\d{2})-(\d{4})", t)
    pub = f"{pm.group(3)}-{pm.group(2)}-{pm.group(1)}" if pm else f"{y}-{m}-{d}"
    g = {c.zfill(14) for c in re.findall(r"(?<!\d)(\d{12,14})(?!\d)", t) if gs1_valid(c)}
    firm = re.match(r"^(?:Nieuwsbericht|Waarschuwing|Document)\s+[\d-]+(?:\s*\|\s*[\d:]+)?\s+(.+?)\s+waarschuw", t)
    prod = re.search(r"Product(?:en)?:\s*(.{3,120}?)(?:\s+(?:Streepjescode|EAN|Diverse|Ten minste|Te gebruiken|Batch|Lot|Artikel|Verkoop|Het product|De producten|Beeld)|$)", t)
    rows.append({"url": u, "section": sec, "slug": slug, "pub": pub, "kind": kind, "chars": len(t), "gtins": g,
                 "firm": firm.group(1)[:80] if firm else None, "product": prod.group(1) if prod else None,
                 "hits": {k: bool(re.search(p, t, re.I)) for k, p in LABELS.items()}, "_t": t})
ok = [r for r in rows if "error" not in r]
# Pages from before mid-2025 carry no stream call-to-action; infer food from the food-only labels (THT/TGT date, allergen, pathogen).
for r in ok:
    h = r["hits"]
    r["kind_content"] = "food_or_feed" if (h["best_before_THT"] or h["use_by_TGT"] or h["allergen"] or h["pathogen"]) else "non_food"
pubs = sorted(r["pub"] for r in ok)
chars = sorted(r["chars"] for r in ok)
out["nvwa_pages"] = {
    "warning_pages_read": len(ok), "errors": dict(collections.Counter(r["error"] for r in rows if "error" in r)),
    "oldest": pubs[0], "newest": pubs[-1], "by_year": dict(sorted(collections.Counter(p[:4] for p in pubs).items())),
    "since_2026_11_01": sum(1 for p in pubs if p >= "2026-11-01"),
    "kind": dict(collections.Counter(r["kind"] for r in ok)),
    "kind_by_content": dict(collections.Counter(r["kind_content"] for r in ok)),
    "kind_by_content_agrees_with_stated_kind": f'{sum(1 for r in ok if r["kind"] != "unstated" and r["kind"] == r["kind_content"])}/{sum(1 for r in ok if r["kind"] != "unstated")}',
    "pages_with_valid_gtin_by_content_kind": dict(collections.Counter(r["kind_content"] for r in ok if r["gtins"])),
    "text_chars_total": sum(chars), "text_chars_median": chars[len(chars) // 2],
    "label_hits": {k: sum(1 for r in ok if r["hits"][k]) for k in LABELS},
    "pages_with_valid_gtin": sum(1 for r in ok if r["gtins"]), "distinct_valid_gtins": len(set().union(*(r["gtins"] for r in ok))),
    "pages_with_valid_gtin_by_kind": dict(collections.Counter(r["kind"] for r in ok if r["gtins"])),
    "pages_with_firm_parsed": sum(1 for r in ok if r["firm"]), "pages_with_product_line": sum(1 for r in ok if r["product"]),
    "gtin13_prefix_87_netherlands": len({g for r in ok for g in r["gtins"] if g[1:3] == "87"}),
}

# --- 3. Terms --------------------------------------------------------------------------------------------
cr = text(S.get("nvwa_copyright.html", "https://www.nvwa.nl/service/copyright"))
out["terms_found"] = {q[:80]: (q in cr) for q in [
    "Tenzij anders vermeld is op de inhoud van deze website de Creative Commons zero verklaring (CC0) van toepassing.",
    "Dit houdt in dat hergebruik van de inhoud van deze site is toegestaan",
    "Voor foto's en video's is de CC0 niet van toepassing.",
    "Bij hergebruik van de inhoud van deze website is naamsvermelding niet verplicht."]}

# --- 4. RappelConso V2 export ----------------------------------------------------------------------------
DS = "https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/rappelconso-v2-gtin-espaces"
fr = json.loads(gunzip(S.get("fr_rc.json", DS + "/exports/json", timeout=900)))
def fr_gtins(r):
    found = set()
    for item in r.get("identification_produits") or []:
        code = (item.split("$")[0] or "").strip().replace(" ", "")
        if len(code) >= 12 and gs1_valid(code):
            found.add(code.zfill(14))
    return found
fr_by_g = collections.defaultdict(set)
frix = {}
for r in fr:
    frix[r["id"]] = r
    for g in fr_gtins(r):
        fr_by_g[g].add(r["id"])
frd = sorted((r.get("date_publication") or "")[:10] for r in fr if r.get("date_publication"))
out["rappelconso"] = {"records": len(fr), "oldest": frd[0], "newest": frd[-1], "records_with_valid_gtin": len({i for s in fr_by_g.values() for i in s}), "distinct_gtin14": len(fr_by_g)}

# --- 5. Safety Gate weekly reports from 2023 (the oldest NVWA page is 2023) -----------------------------
lst = S.get("sg-list.xml", "https://ec.europa.eu/safety-gate-alerts/api/download/weeklyReport/list/xml/en").decode("utf-8", "replace")
reps = [(r, d, html.unescape(u)) for r, d, u in re.findall(r"<reference>(Report-\d+-\d+)</reference>\s*<publicationDate>([^<]+)</publicationDate>.*?<URL>([^<]+)</URL>", lst, re.S)]
key = lambda x: tuple(int(n) for n in re.findall(r"\d+", x[0]))
reps.sort(key=key, reverse=True)
use = [x for x in reps if key(x)[0] >= int(pubs[0][:4])]
alerts = {}
for ref, d, url in use:
    body, err = S.try_get(f"sg-{ref}.xml", url)
    if body is None:
        continue
    t = body.decode("utf-8", "replace")
    for blk in re.findall(r"<notifications\b.*?</notifications>", t, re.S):
        def v(tag):
            m = re.search(rf"<{tag}>(?:<!\[CDATA\[(.*?)\]\]>|([^<]*))</{tag}>", blk, re.S)
            return ((m.group(1) or m.group(2) or "") if m else "").strip()
        case = v("caseNumber").upper()
        if case:
            codes = {c.zfill(14) for c in re.findall(r"(?<!\d)\d{12,14}(?!\d)", v("barcode").replace(" ", "")) if gs1_valid(c)}
            dm = re.match(r"(\d{2})/(\d{2})/(\d{4})", d)
            alerts[case] = {"report": ref, "date": f"{dm.group(3)}-{dm.group(2)}-{dm.group(1)}" if dm else d[:10], "country": v("notifyingCountry"),
                            "brand": html.unescape(v("brand")), "name": html.unescape(v("name")), "product": html.unescape(v("product")), "gtins": codes}
sg_by_g = collections.defaultdict(set)
for c, a in alerts.items():
    for g in a["gtins"]:
        sg_by_g[g].add(c)
out["safety_gate"] = {"reports_listed": len(reps), "reports_read": len(use), "oldest_report_read": use[-1][0], "newest_report_read": use[0][0],
                      "newest_publication_date": use[0][1], "distinct_case_numbers": len(alerts),
                      "alerts_notified_by_netherlands": sum(1 for a in alerts.values() if "netherlands" in a["country"].lower()),
                      "notifying_country_spelling_for_nl": sorted({a["country"] for a in alerts.values() if "nether" in a["country"].lower()}),
                      "alerts_with_valid_gtin": sum(1 for a in alerts.values() if a["gtins"])}


# --- 6. GTIN joins (product level; a shared GTIN links a warning to a product, never merges two recall events) ---
def tok(s):
    s = re.sub(r"[^a-z0-9 ]", " ", html.unescape(s or "").lower())
    return [w for w in s.split() if len(w) > 2]


def join(name, by_g, info):
    with_g = [r for r in ok if r["gtins"]]
    pairs = [(r, g, c) for r in with_g for g in sorted(r["gtins"]) for c in sorted(by_g.get(g, ()))]
    hit = {r["url"] for r, _, _ in pairs}
    gaps = sorted(abs((dt.date.fromisoformat(r["pub"]) - dt.date.fromisoformat(info(c)["date"])).days) for r, _, c in pairs if info(c)["date"][:4].isdigit())
    brand_in = sum(1 for r, _, c in pairs if any(w in r["_t"].lower() for w in tok(info(c)["brand"])[:1]))
    out[name] = {
        "nvwa_pages_with_valid_gtin": len(with_g), "nvwa_pages_sharing_a_gtin": len(hit), "pairs": len(pairs),
        "distinct_counterpart_records": len({c for _, _, c in pairs}),
        "matched_nvwa_by_content_kind": dict(collections.Counter(r["kind_content"] for r in ok if r["url"] in hit)),
        "matched_nvwa_by_year": dict(sorted(collections.Counter(r["pub"][:4] for r in ok if r["url"] in hit).items())),
        "date_gap_days_median": gaps[len(gaps) // 2] if gaps else None, "pairs_within_90_days": sum(1 for x in gaps if x <= 90),
        "pairs_within_365_days": sum(1 for x in gaps if x <= 365),
        "pairs_on_restricted_circulation_prefix": sum(1 for _, g, _ in pairs if g[1:3] in {"02", "04"} or g[1] == "2"),
        "pairs_where_counterpart_brand_first_token_in_nvwa_text": brand_in,
    }
    first = {}
    for r, g, c in pairs:
        first.setdefault(r["url"], (r, g, c))
    return first


def fr_info(i):
    r = frix[i]
    return {"date": (r.get("date_publication") or "")[:10], "brand": r.get("marque_produit") or "", "label": r.get("libelle") or "",
            "category": r.get("categorie_produit"), "numero_fiche": r.get("numero_fiche"), "motif": (r.get("motif_rappel") or "")[:160]}


fr_first = join("gtin_join_rappelconso", fr_by_g, fr_info)
sg_first = join("gtin_join_safety_gate", sg_by_g, lambda c: alerts[c])
out["either_join"] = {"nvwa_pages_sharing_a_gtin_with_rappelconso_or_safety_gate": len(set(fr_first) | set(sg_first))}

random.seed(20261206)
s_fr = random.sample(sorted(fr_first.values(), key=lambda p: p[0]["url"]), min(14, len(fr_first)))
s_sg = random.sample(sorted(sg_first.values(), key=lambda p: p[0]["url"]), min(6, len(sg_first)))
out["gtin_handcheck_sample"] = (
    [{"counterpart": "rappelconso", "nvwa_url": r["url"], "nvwa_date": r["pub"], "nvwa_kind": r["kind"], "nvwa_firm": r["firm"], "nvwa_product": r["product"],
      "gtin": g, "rc_id": c, **{"rc_" + k: v for k, v in fr_info(c).items()}} for r, g, c in s_fr]
    + [{"counterpart": "safety_gate", "nvwa_url": r["url"], "nvwa_date": r["pub"], "nvwa_kind": r["kind"], "nvwa_firm": r["firm"], "nvwa_product": r["product"],
        "gtin": g, "sg_case": c, "sg_date": alerts[c]["date"], "sg_country": alerts[c]["country"], "sg_brand": alerts[c]["brand"],
        "sg_name": alerts[c]["name"], "sg_product": alerts[c]["product"]} for r, g, c in s_sg])
S.write(__file__, out)
