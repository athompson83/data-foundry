"""widen2-es-aesan-food-alerts, round 45 (2026-12-21): deterministic extraction of typed fields from every AESAN
food alert page.

Stdlib only, no network. Run from inside the preserved inputs directory (index.json plus pages/<slug>.html, produced
by aesan_fetch.py); the result is printed to stdout, which replay.sh compares with aesan_assess.json:
  cd <inputs> && python3 -I <evidence>/aesan_assess.py > <evidence>/aesan_assess.json

The page body is the text from the <h1> alert title to "Volver a todos"; the date and the category come from the
page's pageInfo block. Product data is written as "Label: value" lines ("Nombre del producto:", "Nombre de marca:",
"Número de lote:", "Fecha de caducidad:", "Código de barras:" ...); a label with an empty value takes the following
lines up to the next label. Fields:
  sciri_ref        the "ES<yyyy>/<n>" reference (title first, then body); sciri_refs: every one on the page
  alert_date       the page date (dd/mm/yyyy in pageInfo), compared with the listing card date
  alert_type       general_population | allergy_intolerance | food_supplements, from the page category, compared
                   with the listing icon; notice_kind: alert | update (Ampliación) | correction (Corrección de
                   errores) | withdrawal_of_alert (Retirada de la alerta), from the title
  brands           labelled brand values ("Nombre de marca", "Marca", "Marca comercial", "Marca/comercial", list
                   items "Marca X:"); if none, "de la marca X" in the prose (brand_source says which)
  products         labelled product names ("Nombre del producto", "Producto N", "Nombre de los productos"); if none,
                   the supplement prose "retirada de(l complemento alimenticio) X ..." (product_source says which)
  lots             labelled lot values (any label containing "lote"), verbatim; lots_all: the page says all lots
  dates            best-before (consumo preferente) and use-by (caducidad) dates found in labelled values or in a
                   sentence naming the date type, as ISO dates (or yyyy-mm when only month and year are given)
  gtins            check-digit-valid GTIN-8/12/13/14 written after an EAN / código de barras / GTIN label, plus
                   check-digit-valid 12-14 digit codes anywhere in the body; as GTIN-14. gtin_labelled_invalid:
                   labelled codes that fail the check digit
  origin_countries ISO 3166 alpha-2 codes for "procedente(s) de <country>" in the title (else the body); a
                   transit country after "a través de" is not the origin; "origen desconocido" gives "unknown"
  hazard_class     allergen | microbiological | foreign_body | pharmacological_substance | chemical_or_toxin |
                   composition | physical_other | other, first match in that order over the title (then the
                   first 600 characters of the body); hazard_agents: the matched agents
  distribution     comunidades autónomas named in sentences about distribution (fixed vocabulary of 17 + Ceuta and
                   Melilla); distribution_national: the page says national distribution ("todo el territorio
                   nacional", "gran parte del territorio"); distribution_abroad: other countries are named as
                   destinations ("otros países", "exportado")
A field "hits" when it is not null or empty. Personal-data screen: e-mail addresses, phone numbers and honorific
titles (D., Dña., Sr., Sra.) in the body are counted; images (<img>) in the alert body are counted, not used.
"""
import html, json, re
from collections import Counter

MES = {m: i + 1 for i, m in enumerate("enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split())}
TYPE = {"toda la población": "general_population", "alergias": "allergy_intolerance", "complementos alimenticios": "food_supplements"}
LISTING_TYPE = {"general population": "general_population", "allergy or intolerance": "allergy_intolerance",
                "food supplements": "food_supplements"}

COUNTRIES = [
    ("ES", r"España"), ("FR", r"Francia"), ("DE", r"Alemania"), ("IT", r"Italia"), ("PT", r"Portugal"),
    ("NL", r"Pa[ií]ses Bajos|Holanda"), ("BE", r"B[ée]lgica"), ("GB", r"Reino Unido"), ("IE", r"Irlanda"),
    ("PL", r"Polonia"), ("CZ", r"Rep[uú]blica Checa|Chequia"), ("SK", r"Eslovaquia"), ("HU", r"Hungr[ií]a"),
    ("RO", r"Ruman[ií]a"), ("BG", r"Bulgaria"), ("GR", r"Grecia"), ("AT", r"Austria"), ("DK", r"Dinamarca"),
    ("SE", r"Suecia"), ("FI", r"Finlandia"), ("NO", r"Noruega"), ("CH", r"Suiza"), ("LT", r"Lituania"),
    ("LV", r"Letonia"), ("EE", r"Estonia"), ("SI", r"Eslovenia"), ("HR", r"Croacia"), ("CY", r"Chipre"),
    ("MT", r"Malta"), ("LU", r"Luxemburgo"), ("TR", r"Turqu[ií]a"), ("UA", r"Ucrania"), ("RS", r"Serbia"),
    ("US", r"Estados Unidos|EE\.? ?UU\.?"), ("CA", r"Canad[aá]"), ("MX", r"M[ée]xico"), ("CO", r"Colombia"),
    ("PE", r"Per[uú]"), ("AR", r"Argentina"), ("BR", r"Brasil"), ("CL", r"Chile"), ("EC", r"Ecuador"),
    ("HN", r"Honduras"), ("GT", r"Guatemala"), ("CR", r"Costa Rica"), ("VE", r"Venezuela"), ("CU", r"Cuba"),
    ("DO", r"Rep[uú]blica Dominicana"), ("CN", r"China"), ("JP", r"Jap[oó]n"), ("KR", r"Corea del Sur|Corea"),
    ("TW", r"Taiw[aá]n"), ("TH", r"Tailandia"), ("VN", r"Vietnam"), ("PH", r"Filipinas"), ("ID", r"Indonesia"),
    ("MY", r"Malasia"), ("IN", r"(?:la )?India"), ("PK", r"Pakist[aá]n"), ("LK", r"Sri Lanka"), ("BD", r"Bangladesh"),
    ("IR", r"Ir[aá]n"), ("IL", r"Israel"), ("LB", r"L[ií]bano"), ("SY", r"Siria"), ("EG", r"Egipto"),
    ("MA", r"Marruecos"), ("TN", r"T[uú]nez"), ("DZ", r"Argelia"), ("ZA", r"Sud[aá]frica"), ("NG", r"Nigeria"),
    ("GH", r"Ghana"), ("SN", r"Senegal"), ("KE", r"Kenia"), ("ET", r"Etiop[ií]a"), ("AU", r"Australia"),
    ("NZ", r"Nueva Zelanda"),
]
CCAA = [
    ("Andalucía", r"Andaluc[ií]a"), ("Aragón", r"Arag[oó]n"), ("Asturias", r"Asturias"),
    ("Illes Balears", r"Baleares|Balears"), ("Canarias", r"Canarias"), ("Cantabria", r"Cantabria"),
    ("Castilla-La Mancha", r"Castilla\s*-?\s*La Mancha"), ("Castilla y León", r"Castilla y Le[oó]n"),
    ("Cataluña", r"Catalu[ñn]a|Catalunya"), ("Comunitat Valenciana", r"(?:Comunidad|C\.|Comunitat) Valenciana|\bValencia\b"),
    ("Extremadura", r"Extremadura"), ("Galicia", r"Galicia"), ("Comunidad de Madrid", r"\bMadrid\b"),
    ("Región de Murcia", r"\bMurcia\b"), ("Navarra", r"Navarra"), ("País Vasco", r"Pa[ií]s Vasco|Euskadi"),
    ("La Rioja", r"\bRioja\b"), ("Ceuta", r"\bCeuta\b"), ("Melilla", r"\bMelilla\b"),
]
ALLERGENS = [
    ("gluten", r"gluten"), ("wheat", r"\btrigo\b"), ("milk", r"\bleche\b|l[aá]cte|lactosa|caseína"),
    ("lactose", r"lactosa"), ("egg", r"\bhuevos?\b"), ("soy", r"\bsoja\b"), ("peanut", r"cacahuete|cachuete|man[ií]\b"),
    ("tree_nuts", r"frutos? (?:secos|de c[aá]scara)|almendra|avellana|anacardo|nuec|nuez|pistacho|macadamia|pecana"),
    ("celery", r"\bapio\b"), ("mustard", r"mostaza"), ("sesame", r"s[eé]samo"), ("sulphites", r"sulfito"),
    ("fish", r"\bpescado"), ("crustaceans", r"crust[aá]ceo"), ("molluscs", r"molusco"), ("lupin", r"altramuz"),
]
HAZARDS = [  # (class, agent, pattern) in order of precedence by class
    ("microbiological", "Listeria monocytogenes", r"listeria"), ("microbiological", "Salmonella", r"salmonel"),
    ("microbiological", "STEC / E. coli", r"escherichia|e\. ?coli|\bSTEC\b"), ("microbiological", "Bacillus cereus / cereulide", r"bacillus|cereulida"),
    ("microbiological", "Pseudomonas aeruginosa", r"pseudomonas"), ("microbiological", "staphylococcal toxin", r"estafiloc"),
    ("microbiological", "Clostridium botulinum", r"botul"), ("microbiological", "norovirus / hepatitis A", r"norovirus|hepatitis"),
    ("microbiological", "moulds", r"\bmohos?\b"),
    ("foreign_body", "glass", r"vidrio|cristal"), ("foreign_body", "metal", r"met[aá]l|alumin"), ("foreign_body", "plastic", r"pl[aá]stico"),
    ("foreign_body", "stone", r"piedra"), ("foreign_body", "wood", r"astilla|madera"), ("foreign_body", "rubber", r"caucho"),
    ("foreign_body", "other foreign body", r"cuerpos? extra[ñn]|fragmentos?"),
    ("pharmacological_substance", "sildenafil", r"sildenafil"), ("pharmacological_substance", "tadalafil", r"tadalafil"),
    ("pharmacological_substance", "sibutramine", r"sibutramin"), ("pharmacological_substance", "pharmacological substance", r"sustancia farmacol|medicamento"),
    ("chemical_or_toxin", "tropane alkaloids", r"alcaloides? trop"), ("chemical_or_toxin", "THC / HHC", r"\bTHC\b|\bHHC\b|tetrahidrocannabinol|hexahidrocannabinol"),
    ("chemical_or_toxin", "hydrocyanic acid", r"cianh[ií]drico"), ("chemical_or_toxin", "histamine", r"histamina"),
    ("chemical_or_toxin", "Abrus precatorius seeds", r"abrus"), ("chemical_or_toxin", "aflatoxins", r"aflatox"),
    ("chemical_or_toxin", "ochratoxin", r"ocratox"), ("chemical_or_toxin", "ethylene oxide", r"[oó]xido de etileno"),
    ("chemical_or_toxin", "heavy metals", r"\bplomo\b|mercurio|cadmio|ars[eé]nico"), ("chemical_or_toxin", "pesticide residues", r"plaguicida|pesticida"),
    ("chemical_or_toxin", "toxin", r"toxina|t[oó]xic"),
    ("composition", "excess vitamin or mineral", r"vitamina|\bzinc\b|melatonina|hierro|yodo|selenio|cantidad elevada|exceso|elevado contenido"),
    ("physical_other", "choking", r"asfixia|atragant"), ("other", "adverse reaction", r"reacci[oó]n adversa"),
]
CLASS_ORDER = ["allergen", "microbiological", "foreign_body", "pharmacological_substance", "chemical_or_toxin",
               "composition", "physical_other", "other"]
LABEL = re.compile(r"^•?\s*([A-Za-zÁÉÍÓÚáéíóúÑñ0-9,/(). ]{2,60}?)\s*:\s*(.*)$")


def text_of(fragment):
    t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", fragment)
    t = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</h\d>|</div>|</tr>|</td>|<li[^>]*>", "\n", t)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    return "\n".join(re.sub(r"[ \t\u00a0\u200b]+", " ", x).strip() for x in t.splitlines() if x.strip())


def norm(s):
    return re.sub(r"\s+", " ", s or "").strip(" ,.;:•-")


def gs1_valid(g):
    if not g.isdigit() or len(g) not in (8, 12, 13, 14) or set(g) == {"0"}:
        return False
    t = sum(int(c) * (3 if i % 2 == 0 else 1) for i, c in enumerate(reversed(g[:-1])))
    return (10 - t % 10) % 10 == int(g[-1])


def label_kind(lab):
    l = lab.lower().strip()
    if re.search(r"ean|c[oó]digo de barras|gtin", l):
        return "gtin"
    if "lote" in l:
        return "lot"  # "Número de lote y fecha de caducidad" is a lot label; its dates are read separately
    if re.search(r"caducidad|consumo preferente", l):
        return "date"
    if re.match(r"^(?:nombre de )?marcas?(?: comercial(?:es)?|/comercial)?$|^nombre de marca(?: comercial|/comercial)?$", l):
        return "brand"
    if re.match(r"^nombre(?: del producto| de los productos)?(?: \(?en (?:la )?etiqueta\)?)?$|^productos?(?: \d+)?$|^productos implicados$", l):
        return "product"
    return "other"


def labelled(lines):
    """[(kind, label, value)] for 'Label: value' lines; an empty value takes the following non-label lines (max 6)."""
    out = []
    for i, line in enumerate(lines):
        m = re.match(r"^•?\s*Marca ([^:]{2,40}):\s*$", line) or \
            re.match(r"^•?\s*(?:MARCA|Marca)\s+[“\"]?([^:“”\"]{2,40}?)[”\"]?\s*$", line)
        if m and not re.search(r"sanitaria", line, re.I):
            out.append(("brand", "Marca X", norm(m.group(1))))
            continue
        m = LABEL.match(line)
        if not m:
            continue
        kind = label_kind(m.group(1))
        if kind == "other" and re.match(r"lotes?\b", m.group(2).strip(), re.I):
            kind = "lot"  # "Quesos de 350 g: lote 08125 y ..."
        if kind == "other":
            continue
        val = m.group(2).strip()
        if not val:
            more = []
            for nxt in lines[i + 1:i + 7]:
                if LABEL.match(nxt) or re.match(r"^(?:Según|Esta información|Se adjunt|Los datos|Los productos|Nombre)", nxt):
                    break
                more.append(nxt)
            val = " | ".join(more)
        val = norm(val)
        if val:
            out.append((kind, m.group(1).strip(), val[:300]))
    return out


DATE_RX = re.compile(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})\b|\b(\d{1,2})/(\d{4})\b|\b(" + "|".join(MES) + r")\s+(?:de\s+)?(\d{4})\b", re.I)


def dates_in(s):
    out = []
    for m in DATE_RX.finditer(s):
        if m.group(1):
            d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
            y = y + 2000 if y < 100 else y
            if 1 <= mo <= 12 and 1 <= d <= 31 and 2020 <= y <= 2035:
                out.append(f"{y:04d}-{mo:02d}-{d:02d}")
        elif m.group(4):
            mo, y = int(m.group(4)), int(m.group(5))
            if 1 <= mo <= 12 and 2020 <= y <= 2035:
                out.append(f"{y:04d}-{mo:02d}")
        else:
            y = int(m.group(7))
            if 2020 <= y <= 2035:
                out.append(f"{y:04d}-{MES[m.group(6).lower()]:02d}")
    return out


def countries(s):
    s = re.split(r"\ba trav[eé]s de\b", s)[0]
    found = []
    for code, rx in COUNTRIES:
        m = re.search(r"\b(?:" + rx + r")\b", s)
        if m:
            found.append((m.start(), code))
    return [c for _, c in sorted(found)]


def origin(title, body):
    for src, s in (("title", title), ("body", body[:2500])):
        if re.search(r"origen desconocido", s, re.I):
            return ["unknown"], src
        for m in re.finditer(r"procedentes? de ([^.()\n]{2,80})", s):
            cs = countries(m.group(1))
            if cs:
                return cs, src
    return [], None


def hazard(title, head):
    for src, s in (("title", title), ("body", head)):
        if re.search(r"alergi|intoleran|al[eé]rgeno|gluten|sulfito|lactosa", s, re.I) and not re.search(r"listeria|salmonel|vidrio", s, re.I):
            agents = [a for a, rx in ALLERGENS if re.search(rx, s, re.I)]
            return "allergen", agents or ["unspecified allergens"], src
        hits = [(c, a) for c, a, rx in HAZARDS if re.search(rx, s, re.I)]
        if hits:
            best = min(hits, key=lambda h: CLASS_ORDER.index(h[0]))[0]
            agents = []
            for c, a in hits:
                if c == best and a not in agents:
                    agents.append(a)
            return best, agents, src
    return "other", [], None


def distribution(body):
    sents = [s for s in re.split(r"(?<=[.!?])\s+|\n", body) if re.search(r"distribu|comercializ\w* en", s, re.I)]
    sents = [s for s in sents if not re.search(r"canales de comercializaci", s, re.I)]
    joined = " ".join(sents)
    regions = [name for name, rx in CCAA if re.search(rx, joined)]
    national = bool(re.search(r"territorio nacional|todo el territorio|toda España|ámbito nacional", joined, re.I))
    abroad = bool(re.search(r"otros pa[ií]ses|export", joined, re.I))
    return regions, national, abroad, bool(sents)


index = json.load(open("index.json"))
out = {"alerts": [], "method": __doc__.strip().splitlines()[0]}
st, types, kinds, hclass, hagents, origins, regions_c, brand_src, prod_src, origin_src = (Counter() for _ in range(10))
date_kinds = Counter()
pd = Counter()
for r in index:
    raw = open(r["path"], "rb").read().decode("utf-8", "replace")
    title = norm(html.unescape(re.sub(r"<[^>]+>", " ", re.search(r'<h1 class="aesan-title[^>]*>(.*?)</h1>', raw, re.S).group(1))))
    m = re.search(r'pageInfo__date">.*?<span>\s*(\d{1,2})/(\d{1,2})/(\d{4})\s*</span>', raw, re.S)
    adate = f"{int(m.group(3)):04d}-{int(m.group(2)):02d}-{int(m.group(1)):02d}" if m else None
    m = re.search(r'pageInfo__category">.*?<p>(.*?)</p>', raw, re.S)
    cat = norm(html.unescape(m.group(1))) if m else None
    atype = next((v for k, v in TYPE.items() if cat and k in cat), None)
    start = raw.find('<h1 class="aesan-title')
    end = raw.find("Volver a todos", start)
    frag = raw[start:end if end > 0 else len(raw)]
    frag_body = frag[frag.find("</h1>"):]
    body = text_of(frag_body)
    body = "\n".join(l for l in body.splitlines() if l not in ("calendar_today", "error_outline", "cookie", "pill", "arrow_back", "notifications") and l != cat)
    lines = body.splitlines()
    lab = labelled(lines)

    refs = []
    for x in re.findall(r"\bES\s?(\d{4})\s?/\s?(\d{2,4})\b", title + "\n" + body):
        v = f"ES{x[0]}/{int(x[1]):03d}"
        if v not in refs:
            refs.append(v)
    tref = re.search(r"\bES\s?(\d{4})\s?/\s?(\d{2,4})\b", title)
    sciri = f"ES{tref.group(1)}/{int(tref.group(2)):03d}" if tref else (refs[0] if refs else None)

    kind = ("withdrawal_of_alert" if re.match(r"retirada de la alerta", title, re.I) else
            "correction" if re.match(r"correcci[oó]n de errores", title, re.I) else
            "update" if re.match(r"ampliaci[oó]n", title, re.I) else "alert")

    brands = []
    for k, _, v in lab:
        if k == "brand" and v not in brands:
            brands.append(v)
    bsrc = "label" if brands else None
    if not brands:
        for mm in re.finditer(r"\bde (?:la|las) (?:marca|MARCA)s? ([A-ZÁÉÍÓÚÑ0-9][\w&'’-]*(?:\s+(?:[A-ZÁÉÍÓÚÑ0-9&][\w&'’-]*|de|del|y))*)", body):
            for v in re.split(r"\s+y\s+", mm.group(1)):
                v = re.sub(r"\s+(?:de|del|y)$", "", v).strip()
                if v and v not in brands:
                    brands.append(v)
        bsrc = "prose" if brands else None

    products = []
    for k, _, v in lab:
        if k == "product" and v not in products:
            products.append(v)
    psrc = "label" if products else None
    if not products:  # unlabelled product lines in the data block, each followed by a label line ("Lotes: ...")
        blk, pending = False, []
        for line in lines:
            if re.match(r"^Los datos\b.*\bson\b", line):
                blk = True
                continue
            if not blk:
                continue
            if re.match(r"^(?:Según|Esta información|Se recomienda|Estos productos)", line):
                break
            if LABEL.match(line):
                for v in pending:
                    if v not in products:
                        products.append(v)
                pending = []
            elif not re.match(r"^(?:Se adjunt|Imagen|•?\s*Marca\b|MARCA\b)", line, re.I) and len(line) <= 120:
                pending.append(norm(line))
        psrc = "data_block" if products else None
    if not products:
        for mm in re.finditer(r"retirada (?:de|del complemento alimenticio|de los complementos alimenticios)\s+([^\n]{2,80}?)\s*(?:,|\bcomercializad|\bpor\b)", body):
            v = norm(mm.group(1))
            if v and not re.match(r"(?:la|los|las|el|un|una)\b", v, re.I) and v not in products:
                products.append(v)
        psrc = "prose" if products else None

    lots = []
    for k, _, v in lab:
        if k == "lot" and v not in lots:
            lots.append(v)
    for line in lines:
        if re.match(r"^•?\s*N[uú]meros? de lotes?\s+(?!y\b)[^:]{2,}$", line) and norm(line) not in lots:
            lots.append(norm(line)[:300])  # "Número de lote OOY3154711 con fecha de consumo preferente ..." (no colon)
    lots_all = bool(re.search(r"todos los lotes", body, re.I))

    dates = []
    for k, lb, v in lab:
        if k in ("date", "lot") and re.search(r"caducidad|consumo preferente", lb + " " + v, re.I):
            dk = "use_by" if re.search(r"caducidad", lb + " " + v, re.I) and not re.search(r"consumo preferente", lb + " " + v, re.I) else \
                 "best_before" if not re.search(r"caducidad", lb + " " + v, re.I) else "best_before_or_use_by"
            for d in dates_in(v):
                e = {"kind": dk, "date": d}
                if e not in dates:
                    dates.append(e)
    for line in lines:
        if LABEL.match(line) or re.match(r"Fecha y hora", line):
            continue
        for mm in re.finditer(r"(?:fechas? de )?(caducidad|consumo preferente)[^.\n]{0,80}", line, re.I):
            dk = "use_by" if mm.group(1).lower() == "caducidad" else "best_before"
            for d in dates_in(mm.group(0)):
                e = {"kind": dk, "date": d}
                if e not in dates:
                    dates.append(e)

    gtins, bad = [], []
    for k, _, v in lab:
        if k == "gtin":
            for c in re.findall(r"(?<![\d])\d[\d ]{6,16}\d(?![\d])", v):
                c = c.replace(" ", "")
                if len(c) in (8, 12, 13, 14):
                    (gtins if gs1_valid(c) else bad).append(c.zfill(14))
    for line in lines:
        if re.search(r"ean|c[oó]digo de barras|gtin", line, re.I) and not LABEL.match(line):
            for c in re.findall(r"(?<![\d])\d{8}(?:\d{4,6})?(?![\d])", line):
                if gs1_valid(c):
                    gtins.append(c.zfill(14))
    for c in re.findall(r"(?<![\d/.,-])\d[\d ]{10,16}\d(?![\d/.,])", body):
        c = c.replace(" ", "")
        if len(c) in (12, 13, 14) and gs1_valid(c):
            gtins.append(c.zfill(14))
    gtins = sorted(set(gtins))
    bad = sorted(set(bad) - set(gtins))

    ocs, osrc = origin(title, body)
    hc, ha, hsrc = hazard(title, body[:600])
    regs, national, abroad, dist_found = distribution(body)

    persons = {"emails": len(re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", body)),
               "phone_numbers": len(re.findall(r"(?<!\d)(?:\+34\s?)?[6789]\d{2}[\s.]?\d{3}[\s.]?\d{3}(?!\d)", body)),
               "honorifics": len(re.findall(r"\b(?:D\.|Dña\.|Sr\.|Sra\.|Don|Doña)\s+[A-ZÁÉÍÓÚ]", body))}
    imgs = len(re.findall(r"<img\b", frag_body))
    rec = {
        "path": r["path"], "url": r["url"], "listing_date": r["date"], "listing_type": r["type"], "title": title,
        "sciri_ref": sciri, "sciri_refs": refs, "alert_date": adate, "date_matches_listing": adate == r["date"] if adate else None,
        "alert_type": atype, "type_matches_listing": atype == LISTING_TYPE.get(r["type"]) if atype else None, "notice_kind": kind,
        "brands": brands, "brand_source": bsrc, "products": products, "product_source": psrc,
        "lots": lots, "lots_all": lots_all, "dates": dates, "gtins": gtins, "gtin_labelled_invalid": bad,
        "origin_countries": ocs, "origin_source": osrc, "hazard_class": hc, "hazard_agents": ha, "hazard_source": hsrc,
        "distribution": regs, "distribution_national": national, "distribution_abroad": abroad,
        "personal_data_screen": persons, "images_in_body": imgs, "body_chars": len(body),
    }
    out["alerts"].append(rec)
    st["sciri_ref"] += sciri is not None
    st["alert_date"] += adate is not None
    st["date_matches_listing"] += bool(rec["date_matches_listing"])
    st["alert_type"] += atype is not None
    st["type_matches_listing"] += bool(rec["type_matches_listing"])
    st["brand"] += bool(brands)
    st["product"] += bool(products)
    st["lot"] += bool(lots)
    st["lot_or_all_lots"] += bool(lots or lots_all)
    st["best_before_or_use_by_date"] += bool(dates)
    st["gtin"] += bool(gtins)
    st["origin_country"] += bool(ocs)
    st["hazard_class_not_other"] += hc != "other"
    st["distribution_regions"] += bool(regs)
    st["distribution_regions_or_national"] += bool(regs or national)
    st["distribution_sentence_found"] += dist_found
    types[str(atype)] += 1
    kinds[kind] += 1
    hclass[hc] += 1
    for a in ha:
        hagents[a] += 1
    for c in ocs:
        origins[c] += 1
    for g in regs:
        regions_c[g] += 1
    brand_src[str(bsrc)] += 1
    prod_src[str(psrc)] += 1
    origin_src[str(osrc)] += 1
    for d in dates:
        date_kinds[d["kind"]] += 1
    for k, v in persons.items():
        pd[k] += bool(v)
    pd["pages_with_images_in_body"] += bool(imgs)
n = len(index)
out["summary"] = {
    "alerts": n,
    "date_range": [index[0]["date"], index[-1]["date"]] if index else None,
    "by_year": dict(sorted(Counter(r["date"][:4] for r in index).items())),
    "hits": dict(sorted(st.items())),
    "hit_rate": {k: round(v / n, 3) for k, v in sorted(st.items())} if n else {},
    "alert_type": dict(sorted(types.items())),
    "notice_kind": dict(sorted(kinds.items())),
    "hazard_class": dict(sorted(hclass.items())),
    "hazard_agents": dict(sorted(hagents.items())),
    "origin_countries": dict(sorted(origins.items())),
    "origin_source": dict(sorted(origin_src.items())),
    "distribution_regions": dict(sorted(regions_c.items())),
    "brand_source": dict(sorted(brand_src.items())),
    "product_source": dict(sorted(prod_src.items())),
    "date_kinds": dict(sorted(date_kinds.items())),
    "distinct_sciri_refs": len({a["sciri_ref"] for a in out["alerts"] if a["sciri_ref"]}),
    "distinct_gtins": len({g for a in out["alerts"] for g in a["gtins"]}),
    "labelled_codes_failing_check_digit": sum(len(a["gtin_labelled_invalid"]) for a in out["alerts"]),
    "personal_data_screen_pages": dict(sorted(pd.items())),
    "body_chars_total": sum(a["body_chars"] for a in out["alerts"]),
}
print(json.dumps(out, indent=0, sort_keys=True, ensure_ascii=False))
