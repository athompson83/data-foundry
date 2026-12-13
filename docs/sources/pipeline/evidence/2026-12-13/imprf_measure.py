"""Round 42 (2026-12-13) screening of `food-import-refusals`: border refusals of imported food and consumer health
products from FDA (Import Refusal Report data files and Import Alert red lists), Australia's Imported Food Inspection
Scheme failing food reports (data.gov.au), Japan MHLW imported-food violation lists and EU RASFF Window border
rejection notifications. Stdlib only; every request goes through scoutlib (declared User-Agent, one at a time).

Run: SCOUT_CACHE=<dir> python3 imprf_measure.py  -> imprf_measure.json (same directory).
Firm names are compared only for the join; names that look like private individuals are not copied into the output
samples (the hand-check pairs below carry company names only), and RASFF contact persons are never read out.
"""
import collections, csv, html, io, json, random, re, statistics, sys, zipfile
from datetime import date, datetime, timedelta

sys.path.insert(0, __import__("os").path.dirname(__file__))
import scoutlib
import termslib

SEED = 42
out = {"seed": SEED}

# ---------------------------------------------------------------- name and country normalisation
SUFFIX = set("""CO COMPANY COMPANIES LTD LIMITED INC INCORPORATED CORP CORPORATION LLC PVT PRIVATE PTE PLC SA SAS SRL SL
SPA GMBH AG BV NV KG JSC JOINT STOCK SDN BHD CV TBK PT LP THE AND OF DE LDA SARL SAC EIRL OOO TRADING IMPORT EXPORT IMP EXP
INDUSTRIAL INDUSTRY INDUSTRIES ENTERPRISE ENTERPRISES GROUP INTERNATIONAL INTL MANUFACTURING MFG FACTORY""".split())
COMPANY_TOKENS = SUFFIX | set("FOOD FOODS AGRO SEAFOOD SEAFOODS FARM FARMS PRODUCTS EXPORTS IMPORTS COOPERATIVE MILLS".split())


def norm(name):
    s = html.unescape(name or "").upper().replace("&", " AND ")
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"[^A-Z0-9 ]+", " ", s)
    toks = [t for t in s.split() if t not in SUFFIX]
    return " ".join(toks)


def looks_individual(name):
    toks = set(re.sub(r"[^A-Z ]+", " ", (name or "").upper()).split())
    return bool(toks) and not (toks & COMPANY_TOKENS) and len(toks) <= 3


AU_ISO = {"china": "CN", "vietnam": "VN", "viet nam": "VN", "india": "IN", "thailand": "TH", "sri lanka": "LK",
          "indonesia": "ID", "malaysia": "MY", "philippines": "PH", "korea": "KR", "south korea": "KR",
          "republic of korea": "KR", "korea, republic of": "KR", "japan": "JP", "taiwan": "TW", "pakistan": "PK",
          "bangladesh": "BD", "turkey": "TR", "turkiye": "TR", "türkiye": "TR", "iran": "IR", "united states": "US",
          "usa": "US", "united states of america": "US", "italy": "IT", "spain": "ES", "france": "FR", "greece": "GR",
          "germany": "DE", "netherlands": "NL", "new zealand": "NZ", "lebanon": "LB", "egypt": "EG", "fiji": "FJ",
          "myanmar": "MM", "cambodia": "KH", "nepal": "NP", "mexico": "MX", "brazil": "BR", "peru": "PE",
          "chile": "CL", "ecuador": "EC", "argentina": "AR", "south africa": "ZA", "nigeria": "NG", "ghana": "GH",
          "united kingdom": "GB", "uk": "GB", "canada": "CA", "hong kong": "HK", "singapore": "SG", "poland": "PL",
          "portugal": "PT", "belgium": "BE", "denmark": "DK", "ireland": "IE", "israel": "IL", "jordan": "JO",
          "syria": "SY", "united arab emirates": "AE", "uae": "AE", "laos": "LA", "uzbekistan": "UZ",
          "ukraine": "UA", "russia": "RU", "bulgaria": "BG", "serbia": "RS", "croatia": "HR", "kenya": "KE",
          "ethiopia": "ET", "afghanistan": "AF", "tunisia": "TN", "morocco": "MA", "colombia": "CO"}
JP_ISO = {"中華人民共和国": "CN", "アメリカ合衆国": "US", "ベトナム": "VN", "タイ": "TH", "インド": "IN", "大韓民国": "KR",
          "ネパール": "NP", "フランス": "FR", "インドネシア": "ID", "ブラジル": "BR", "フィリピン": "PH", "イタリア": "IT",
          "コートジボワール": "CI", "バングラデシュ": "BD", "台湾": "TW", "スペイン": "ES", "タンザニア": "TZ",
          "オーストラリア": "AU", "ミャンマー": "MM", "トルコ": "TR", "ドイツ": "DE", "オランダ": "NL", "ブルキナファソ": "BF",
          "ペルー": "PE", "メキシコ": "MX", "パキスタン": "PK", "カナダ": "CA", "ルーマニア": "RO", "スリランカ": "LK",
          "チリ": "CL", "エクアドル": "EC", "英国": "GB", "マレーシア": "MY", "アイルランド": "IE", "ハンガリー": "HU",
          "アラブ首長国連邦": "AE", "ガーナ": "GH", "セルビア": "RS", "ベルギー": "BE", "ナイジェリア": "NG",
          "グアテマラ": "GT", "エストニア": "EE", "スロバキア共和国": "SK", "トーゴ": "TG", "カンボジア": "KH",
          "コスタリカ": "CR", "スイス": "CH", "ニュージーランド": "NZ", "シンガポール": "SG", "ポルトガル": "PT",
          "ギリシャ": "GR", "エジプト": "EG", "イラン": "IR", "ラオス": "LA", "香港": "HK", "南アフリカ共和国": "ZA"}

HAZARDS_EN = {"salmonella": r"salmonella", "listeria": r"listeria", "e_coli_stec": r"e\.?\s?coli|escherichia|stec|shiga",
              "aflatoxin": r"aflatoxin", "ochratoxin": r"ochratoxin", "histamine": r"histamine",
              "pesticide_mrl": r"\bmrl\b|pesticide|chlorpyrifos|carbendazim|acetamiprid|dichlorvos|propiconazole|difenoconazole|imidacloprid|ethylene oxide|chlorpropham",
              "vet_drug": r"enrofloxacin|ciprofloxacin|nitrofuran|chloramphenicol|malachite|leucomalachite|sulfa|oxytetracycline|semicarbazide",
              "heavy_metal": r"\blead\b|cadmium|arsenic|mercury",
              "cyanide": r"hydrocyanic|cyanide|cyanogen", "sulphite": r"sulphite|sulfite|sulphur dioxide|sulfur dioxide",
              "colour_additive": r"colou?r|sudan|rhodamine|tartrazine|additive not permitted|not permitted in this food",
              "allergen_label": r"allerg|undeclared|label", "filth": r"filth|insect|rodent|decompos",
              "microbial_other": r"bacillus|coliform|staphylococc|clostridium|norovirus|hepatitis|mould|mold|yeast|vibrio|campylobacter|cronobacter"}
HAZARDS_JA = {"aflatoxin": "アフラトキシン", "salmonella": "サルモネラ", "listeria": "リステリア", "e_coli": "大腸菌",
              "bacteria_count": "細菌数", "pesticide_mrl": "残留基準|農薬|クロルピリホス|イミダクロプリド|アセタミプリド|カルベンダジム",
              "cyanide": "シアン", "vet_drug": "エンロフロキサシン|スルファ|オキシテトラサイクリン|ニトロフラン|クロラムフェニコール",
              "additive": "指定外添加物|使用基準不適合|甘味料|着色料|保存料|ソルビン酸|安息香酸|二酸化硫黄|TBHQ|サイクラミン",
              "spec_fail": "成分規格不適合|規格不適合", "mould": "カビ|異臭|腐敗|変敗", "heavy_metal": "鉛|カドミウム|ヒ素|水銀",
              "radioactive_gmo": "放射性|安全性未審査|遺伝子組換え"}


def hits(texts, lexicon, flags=re.I):
    c = collections.Counter()
    for t in texts:
        found = [k for k, rx in lexicon.items() if re.search(rx, t or "", flags)]
        for k in found:
            c[k] += 1
        if found:
            c["_any"] += 1
    return dict(c)


def lenstats(texts):
    ls = [len(t) for t in texts if t]
    return {"n": len(ls), "chars": sum(ls), "median": statistics.median(ls) if ls else 0, "max": max(ls) if ls else 0}


# ---------------------------------------------------------------- 1. FDA Import Refusal Report data files
IRR = "https://www.accessdata.fda.gov/scripts/importrefusals/downloads/"
irr_rows, charges = [], {}
irr = {"landing": "https://www.accessdata.fda.gov/scripts/importrefusals/", "files": {}}
for fn in ["Import_Refusal_2019-2023.zip", "Import_Refusal_2024-present.zip"]:
    z = zipfile.ZipFile(io.BytesIO(scoutlib.get("imprf_" + fn, IRR + fn)))
    for n in z.namelist():
        text = z.read(n).decode("latin-1")
        rows = list(csv.DictReader(io.StringIO(text)))
        if n.upper().startswith("ACT_SECTION"):
            for r in rows:
                charges[r["ASC_ID"]] = r
        else:
            irr["files"][n] = len(rows)
            irr_rows += rows


def irr_date(s):
    return datetime.strptime(s.strip(), "%d-%b-%y").date()


for r in irr_rows:
    r["_d"] = irr_date(r["REFUSAL_DATE"])
    r["_n"] = norm(r["LGL_NAME"])
ds = sorted(r["_d"] for r in irr_rows)
by_month = collections.Counter(r["_d"].strftime("%Y-%m") for r in irr_rows)
chg_ct = collections.Counter(c.strip() for r in irr_rows for c in r["REFUSAL_CHARGES"].split(",") if c.strip())
irr.update({
    "rows": len(irr_rows), "date_min": str(ds[0]), "date_max": str(ds[-1]),
    "rows_per_year": dict(sorted(collections.Counter(d.year for d in ds).items())),
    "latest_6_months": dict(sorted(by_month.items())[-6:]),
    "with_fei": sum(1 for r in irr_rows if r["MFG_FIRM_FEI_NUM"].strip()),
    "distinct_fei": len({r["MFG_FIRM_FEI_NUM"] for r in irr_rows if r["MFG_FIRM_FEI_NUM"].strip()}),
    "countries": len({r["ISO_CNTRY_CODE"] for r in irr_rows}),
    "top_countries": collections.Counter(r["ISO_CNTRY_CODE"] for r in irr_rows).most_common(8),
    "industry_codes_top": collections.Counter(r["PRODUCT_CODE"][:2] for r in irr_rows).most_common(8),
    "fda_sample_analysis_Y": sum(1 for r in irr_rows if r["FDA_SAMPLE_ANALYSIS"].strip().upper() in ("Y", "YES")),
    "charge_table_rows": len(charges),
    "charge_statement_length": lenstats([c["CHRG_STMNT_TEXT"] for c in charges.values()]),
    "top_charges": [(charges.get(k, {}).get("CHRG_CODE", k), v) for k, v in chg_ct.most_common(12)],
    "charge_ids_unresolved": sum(v for k, v in chg_ct.items() if k not in charges),
    "names_without_company_token": sum(1 for r in irr_rows if looks_individual(r["LGL_NAME"])),
})
rnd = random.Random(SEED)
irr_sample = rnd.sample(irr_rows, 25)
st = [" ".join(charges.get(c.strip(), {}).get("CHRG_CODE", "") + " " + charges.get(c.strip(), {}).get("CHRG_STMNT_TEXT", "")
               for c in r["REFUSAL_CHARGES"].split(",")) for r in irr_sample]
irr["sample_25"] = {"firm": sum(1 for r in irr_sample if r["LGL_NAME"].strip()),
                    "country": sum(1 for r in irr_sample if r["ISO_CNTRY_CODE"].strip()),
                    "charge_resolved": sum(1 for r in irr_sample if all(c.strip() in charges for c in r["REFUSAL_CHARGES"].split(","))),
                    "hazard_in_charge_text": hits(st, HAZARDS_EN),
                    "product_desc": sum(1 for r in irr_sample if r["PRDCT_CODE_DESC_TEXT"].strip())}
out["fda_irr"] = irr

# ---------------------------------------------------------------- 2. FDA Import Alerts (red lists, free text)
ial = scoutlib.get("imprf_ialist", "https://www.accessdata.fda.gov/cms_ia/ialist.html").decode("latin-1")
alerts = re.findall(r'href="(importalert_\d+\.html)"[^>]*>(.*?)</a>', ial, re.S)
food = [a for a in alerts if re.search(r"salmonella|aflatoxin|pesticide|filth|histamine|colou?r|seafood|spice|listeria|mycotoxin|insanitary|decompos", a[1], re.I)]
pick = sorted(random.Random(SEED).sample(food, 8))
ia = {"alerts_listed": len(alerts), "food_hazard_titles": len(food), "sampled": [], "red_list_firms": 0}
ia_firms, ia_feis = [], set()
for href, title in pick:
    body, err = scoutlib.try_get("imprf_" + href, "https://www.accessdata.fda.gov/cms_ia/" + href, timeout=120)
    if body is None:
        ia["sampled"].append({"alert": href, "error": err})
        continue
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " | ", body.decode("latin-1"))))
    blocks = re.findall(r"\| ([^|]{3,140}?) \| \| Date Published ?: (\d\d/\d\d/\d{4}) \| \| ([^|]{5,240}?) \|", t)
    feis = re.findall(r"FEI[#:\s]*(\d{7,10})", t)
    probs = re.findall(r"Problems: ([^|]+)", t)
    ia_feis |= set(feis)
    firms = []
    for name, dp, addr in blocks:
        ctry = addr.strip().split(" ")[-1] if addr.strip() else ""
        firms.append({"name": name.strip(), "published": dp, "country_word": ctry, "alert": href})
    ia_firms += firms
    ia["sampled"].append({"alert": href, "title": re.sub(r"\s+", " ", html.unescape(title)).strip()[:160], "bytes": len(body),
                          "firm_blocks": len(firms), "fei_mentions": len(feis), "problems_lines": len(probs),
                          "text_chars": len(t)})
ia["red_list_firms"] = len(ia_firms)
irr_fei = {r["MFG_FIRM_FEI_NUM"] for r in irr_rows}
# Country words in red-list addresses are upper-case English names; map with the AU table where possible.
irr_key = collections.defaultdict(list)
for r in irr_rows:
    if len(r["_n"]) >= 6:
        irr_key[(r["_n"], r["ISO_CNTRY_CODE"])].append(r)
irr_by_name = collections.defaultdict(list)
for r in irr_rows:
    if len(r["_n"]) >= 6:
        irr_by_name[r["_n"]].append(r)
m = [f for f in ia_firms if norm(f["name"]) in irr_by_name and len(norm(f["name"])) >= 6]
ia["red_list_firm_name_in_irr_2019_on"] = f"{len(m)}/{len(ia_firms)}"
out["fda_import_alerts"] = ia

# ---------------------------------------------------------------- 3. Australia IFIS failing food reports
pkg = json.loads(scoutlib.get("imprf_au_pkg", "https://data.gov.au/data/api/3/action/package_show?id=imported-food-inspection-scheme-monthly-failing-food-reports"))["result"]
au_rows, au_files, au_bad, au_headerless = [], 0, [], []
for res in pkg["resources"]:
    if "csv" not in (res.get("format") or "").lower():
        continue
    body, err = scoutlib.try_get("imprf_au_" + res["id"], res["url"])
    if body is None:
        au_bad.append((res["name"], err))
        continue
    au_files += 1
    text = body.decode("utf-8-sig", "replace") if b"\xef\xbb\xbf" in body[:3] else body.decode("cp1252", "replace")
    rows = list(csv.reader(io.StringIO(text)))
    hi = next((i for i, r in enumerate(rows[:10]) if any("date" in c.lower() for c in r)), None)
    if hi is None and rows and re.fullmatch(r"4\d{4}", rows[0][0].strip()):
        # One month (February 2025) is published without a header row and with Excel serial dates; the column
        # order is the standard one of the other files.
        hdr, hi = ["date of fail", "product description", "country of origin", "producer name", "test applied / reason for fail", "results"], -1
        au_headerless.append(res["name"])
    elif hi is None:
        au_bad.append((res["name"], "no header"))
        continue
    else:
        hdr = [c.strip().lower() for c in rows[hi]]

    def col(*keys):
        return next((i for i, h in enumerate(hdr) if any(k in h for k in keys)), None)
    ci = {"date": col("date"), "product": col("product", "description"), "country": col("countr", "county", "origin"),
          "producer": col("producer", "manufacturer"), "reason": col("test", "reason"), "result": col("result")}
    for r in rows[hi + 1:]:
        if not any(c.strip() for c in r):
            continue
        g = lambda k: (r[ci[k]].strip() if ci[k] is not None and ci[k] < len(r) else "")
        au_rows.append({k: g(k) for k in ci} | {"file": res["name"]})


def au_date(s):
    if re.fullmatch(r"4\d{4}", s.strip()):
        return date(1899, 12, 30) + timedelta(days=int(s.strip()))
    for f in ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d", "%d-%b-%y", "%d.%m.%Y"):
        try:
            return datetime.strptime(s.strip(), f).date()
        except ValueError:
            pass
    return None


for r in au_rows:
    r["_d"] = au_date(r["date"])
    r["_iso"] = AU_ISO.get(r["country"].strip().lower())
    r["_n"] = norm(r["producer"])
ad = sorted(r["_d"] for r in au_rows if r["_d"])
au = {"resources": len(pkg["resources"]), "csv_files_parsed": au_files, "failed": au_bad, "headerless_files": au_headerless, "licence": pkg.get("license_title"),
      "metadata_modified": pkg.get("metadata_modified"), "rows": len(au_rows), "dated": len(ad),
      "date_min": str(ad[0]) if ad else None, "date_max": str(ad[-1]) if ad else None,
      "rows_per_year": dict(sorted(collections.Counter(d.year for d in ad).items())),
      "with_producer": sum(1 for r in au_rows if r["producer"]), "distinct_producers": len({r["_n"] for r in au_rows if r["_n"]}),
      "country_mapped_iso": sum(1 for r in au_rows if r["_iso"]),
      "top_countries": collections.Counter(r["country"] for r in au_rows).most_common(8),
      "reason_text": lenstats([r["reason"] for r in au_rows]),
      "hazard_all_rows": hits([r["reason"] for r in au_rows], HAZARDS_EN),
      "producer_without_company_token": sum(1 for r in au_rows if r["producer"] and looks_individual(r["producer"]))}
aus = random.Random(SEED).sample(au_rows, 25)
au["sample_25"] = {"firm": sum(1 for r in aus if r["producer"]), "country_iso": sum(1 for r in aus if r["_iso"]),
                   "date": sum(1 for r in aus if r["_d"]), "hazard": hits([r["reason"] for r in aus], HAZARDS_EN),
                   "reasons": [r["reason"][:120] for r in aus[:8]]}
out["au_ifis"] = au

# ---------------------------------------------------------------- 4. Japan MHLW imported food violations (FY2026 to date)
JP_URL = "https://www.mhlw.go.jp/content/001778806.xlsx"
jp_raw = scoutlib.xlsx_rows(scoutlib.get("imprf_jp_fy2026", JP_URL))
hdr_i = next(i for i, r in enumerate(jp_raw) if r and r[0].replace("　", "") == "品名")
jp_rows = []
for r in jp_raw[hdr_i + 1:]:
    r = r + [""] * 12
    if not r[0].strip():
        continue
    serial = r[11].strip()
    d = date(1899, 12, 30) + timedelta(days=int(float(serial))) if re.fullmatch(r"\d+(\.\d+)?", serial) else None
    jp_rows.append({"product": r[0], "article": r[1], "maker": r[2], "shipper": r[3], "country": r[4], "finding": r[5],
                    "station": r[6], "importer": r[7], "cause": r[8], "action": r[9], "inspection": r[10], "_d": d,
                    "_iso": JP_ISO.get(r[4].strip()), "_n": norm(r[2])})
jd = sorted(r["_d"] for r in jp_rows if r["_d"])
idx = scoutlib.get("imprf_jp_index", "https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/kenkou_iryou/shokuhin/yunyu_kanshi/ihan/index.html").decode("utf-8", "replace")
jp = {"index_xlsx_links": len(re.findall(r'href="/content/\d+\.xlsx"', idx)), "index_xls_links": len(re.findall(r'href="/content/\d+\.xls"', idx)),
      "file": JP_URL, "rows": len(jp_rows), "published_min": str(jd[0]) if jd else None, "published_max": str(jd[-1]) if jd else None,
      "rows_per_month": dict(sorted(collections.Counter(d.strftime("%Y-%m") for d in jd).items())),
      "with_maker": sum(1 for r in jp_rows if r["maker"].strip()), "country_mapped_iso": sum(1 for r in jp_rows if r["_iso"]),
      "unmapped_countries": collections.Counter(r["country"] for r in jp_rows if not r["_iso"]).most_common(6),
      "top_countries": collections.Counter(r["country"] for r in jp_rows).most_common(6),
      "articles": collections.Counter(r["article"] for r in jp_rows).most_common(6),
      "inspection_type": collections.Counter(r["inspection"] for r in jp_rows).most_common(5),
      "finding_text": lenstats([r["finding"] for r in jp_rows]),
      "hazard_all_rows": hits([r["finding"] for r in jp_rows], HAZARDS_JA, 0)}
jps = random.Random(SEED).sample(jp_rows, 25)
jp["sample_25"] = {"maker": sum(1 for r in jps if r["maker"].strip()), "country_iso": sum(1 for r in jps if r["_iso"]),
                   "date": sum(1 for r in jps if r["_d"]), "hazard": hits([r["finding"] for r in jps], HAZARDS_JA, 0),
                   "numeric_value_in_finding": sum(1 for r in jps if re.search(r"\d", r["finding"]))}
out["jp_mhlw"] = jp

# ---------------------------------------------------------------- 5. EU RASFF Window border rejections
RS = "https://webgate.ec.europa.eu/rasff-window/backend/public/notification/search/consolidated/"


def rasff_page(p, size=100):
    body = json.dumps({"parameters": {"pageNumber": p, "itemsPerPage": size}, "notificationClassification": [305]})
    path = f"imprf_rasff_p{p}"
    import os, hashlib, urllib.request
    cpath = os.path.join(scoutlib.CACHE, path) if scoutlib.CACHE else None
    if cpath and os.path.exists(cpath):
        raw = open(cpath, "rb").read()
        scoutlib.REUSED.append(path)
    else:
        scoutlib.REQUESTS += 1
        req = urllib.request.Request(RS, data=body.encode(), headers={"User-Agent": scoutlib.UA, "Content-Type": "application/json", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as r:
            raw = r.read()
        __import__("time").sleep(0.5)
        if cpath:
            open(cpath, "wb").write(raw)
    scoutlib.FETCHED[path] = {"url": RS, "post": body, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    return json.loads(raw)


first = rasff_page(1)
total, pages = first["totalElements"], first["totalPages"]
notifs = list(first["notifications"])
for p in range(2, pages + 1):
    notifs += rasff_page(p)["notifications"]
for n in notifs:
    n["_d"] = datetime.strptime(n["ecValidationDate"][:10], "%d-%m-%Y").date()
rd = sorted(n["_d"] for n in notifs)
subj = [n["subject"] for n in notifs]
rasff = {"border_rejections_total": total, "fetched": len(notifs), "date_min": str(rd[0]), "date_max": str(rd[-1]),
         "per_year": dict(sorted(collections.Counter(d.year for d in rd).items())),
         "top_origin": collections.Counter(o["isoCode"] for n in notifs for o in n.get("originCountries") or []).most_common(8),
         "product_type": collections.Counter(n["productType"]["description"] for n in notifs).most_common(4),
         "risk": collections.Counter((n.get("riskDecision") or {}).get("description") for n in notifs).most_common(5),
         "subject_text": lenstats(subj), "hazard_in_subject": hits(subj, HAZARDS_EN),
         "subject_with_cn_code": sum(1 for s in subj if re.search(r"\(\d{4,10}\)", s))}
rs = random.Random(SEED).sample(notifs, 25)
det = []
for n in rs:
    b, err = scoutlib.try_get(f"imprf_rasff_d{n['notifId']}", f"https://webgate.ec.europa.eu/rasff-window/backend/public/notification/view/id/{n['notifId']}/")
    if b is None:
        det.append({"id": n["notifId"], "error": err})
        continue
    d = json.loads(b)
    prod = d.get("product") or {}
    flags = [f["flagType"] for o in d.get("organizationFlags") or [] for f in o.get("notificationFlags") or []]
    det.append({"reference": d["reference"], "basis": (d.get("notificationBasis") or {}).get("description"),
                "product_desc": prod.get("description"), "findings": len(prod.get("findings") or []),
                "finding_names": [f.get("name") for f in prod.get("findings") or []][:3],
                "operator_country_flag": "OPERATOR" in flags,
                "has_operator_name_field": any(k in json.dumps(d).lower() for k in ('"operatorname"', '"businessname"', '"companyname"'))})
rasff["sample_25_detail"] = {"fetched": sum(1 for x in det if "reference" in x),
                             "with_product_desc": sum(1 for x in det if x.get("product_desc")),
                             "with_findings": sum(1 for x in det if x.get("findings")),
                             "operator_name_field": sum(1 for x in det if x.get("has_operator_name_field")),
                             "basis": collections.Counter(x.get("basis") for x in det).most_common(5),
                             "examples": det[:6]}
rasff["sample_25_subject_hazard"] = hits([n["subject"] for n in rs], HAZARDS_EN)
out["eu_rasff"] = rasff

# ---------------------------------------------------------------- 6. joins: firm name + country across publishers
def join(left, right_key, label, lname, window_days=365):
    """left rows have _n, _iso, _d; right_key maps (norm, iso) -> FDA rows."""
    keyed = [r for r in left if r["_n"] and len(r["_n"]) >= 6 and r["_iso"]]
    matched = [r for r in keyed if (r["_n"], r["_iso"]) in right_key]
    win = [r for r in matched if r["_d"] and any(abs((x["_d"] - r["_d"]).days) <= window_days for x in right_key[(r["_n"], r["_iso"])])]
    firms = {(r["_n"], r["_iso"]) for r in keyed}
    mf = {(r["_n"], r["_iso"]) for r in matched}
    pairs = []
    for k in sorted(mf):
        lr = next(r for r in matched if (r["_n"], r["_iso"]) == k)
        fr = sorted(right_key[k], key=lambda x: abs(((x["_d"] - lr["_d"]).days) if lr["_d"] else 0))[0]
        pairs.append({"key": " | ".join(k), lname: {"name": lr.get("producer") or lr.get("maker"), "country": lr["country"],
                      "date": str(lr["_d"]), "product": lr["product"][:100], "reason": (lr.get("reason") or lr.get("finding"))[:120]},
                      "fda": {"fei": fr["MFG_FIRM_FEI_NUM"], "name": fr["LGL_NAME"], "address": f'{fr["LINE1_ADRS"]}, {fr["CITY_NAME"]}, {fr["PROVINCE_STATE"]}',
                              "country": fr["ISO_CNTRY_CODE"], "date": str(fr["_d"]), "product": fr["PRDCT_CODE_DESC_TEXT"][:80],
                              "charges": [charges.get(c.strip(), {}).get("CHRG_CODE", c) for c in fr["REFUSAL_CHARGES"].split(",")][:4],
                              "fda_refusals_for_key": len(right_key[k])}})
    sample = random.Random(SEED).sample(pairs, min(20, len(pairs)))
    return {"label": label, "rows_keyed": len(keyed), "rows_matched": f"{len(matched)}/{len(keyed)}",
            "rows_matched_within_365d": len(win), "firms_keyed": len(firms), "firms_matched": f"{len(mf)}/{len(firms)}",
            "handcheck_sample": sample}


out["join_au_fda"] = join(au_rows, irr_key, "AU IFIS producer + country = FDA IRR LGL_NAME + ISO country (normalised)", "au")
out["join_jp_fda"] = join(jp_rows, irr_key, "MHLW maker + country = FDA IRR LGL_NAME + ISO country (normalised)", "jp")
au_key = collections.defaultdict(list)
for r in au_rows:
    if r["_n"] and len(r["_n"]) >= 6 and r["_iso"]:
        au_key[(r["_n"], r["_iso"])].append(r)
jk = {(r["_n"], r["_iso"]) for r in jp_rows if r["_n"] and len(r["_n"]) >= 6 and r["_iso"]}
jau = sorted(k for k in jk if k in au_key)
out["join_jp_au"] = {"firms_keyed_jp": len(jk), "firms_matched": f"{len(jau)}/{len(jk)}", "keys": [" | ".join(k) for k in jau]}

# FEI from red-list notes resolving in IRR (same publisher).
out["fda_import_alerts"]["fei_in_notes_resolving_in_irr_2019_on"] = f"{len(ia_feis & irr_fei)}/{len(ia_feis)}"

# ---------------------------------------------------------------- 7. terms
out["terms"] = {
    "fda": termslib.check("imprf_t_fda", "https://www.fda.gov/about-fda/about-website/website-policies",
                          ["They are in the public domain and may be republished, reprinted and otherwise used freely by anyone without the need to obtain permission from FDA."]),
    "datagovau": termslib.check("imprf_t_au", "https://data.gov.au/data/dataset/imported-food-inspection-scheme-monthly-failing-food-reports",
                                ["With the exception of the Commonwealth Coat of Arms and where otherwise noted, this work is licensed under the CC BY 4.0 license."]),
    "ec": termslib.check("imprf_t_ec", "https://commission.europa.eu/legal-notice_en",
                         ["This means that reuse is allowed, provided appropriate credit is given and changes are indicated."]),
    "rasff_page": termslib.check("imprf_t_rasff", "https://food.ec.europa.eu/food-safety/rasff_en",
                                 ["Notifications in RASFF Window do however, not reveal commercial details such as brands and business operators."]),
    "mhlw": termslib.check("imprf_t_mhlw", "https://www.mhlw.go.jp/chosakuken/index.html",
                           ["権利表記の記載がない限り「 公共データ利用規約（第1.0版） 」（PDL1.0）に準拠した利用条件の下で、利用することができます。"]),
}
scoutlib.write(__file__, out)
