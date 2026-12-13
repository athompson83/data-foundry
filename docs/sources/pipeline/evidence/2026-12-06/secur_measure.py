"""Round 40 (2026-12-06) scout: listed-securities. Stdlib only; run with python3 -I and SCOUT_CACHE set.

Members measured: SEC company_tickers_exchange.json (structured; CIK, name, ticker, exchange), SEC trading
suspension orders (free text: the order names the company, its CIK No., market and symbol), EDGAR quarterly form
index for Form 25-NSE delisting notifications (structured), Wikidata items carrying a Central Index Key (P5531)
with ISIN (P946) and ticker (P249 qualifier of P414), OpenFIGI mapping API (ticker -> FIGI, unauthenticated) and the
Nasdaq Trader symbol directory (terms read; parked RED). No person names are counted or copied.
"""
import collections, html, json, os, random, re, sys, time, urllib.error, urllib.parse, urllib.request, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as S
import termslib as T

out = {"run_date": "2026-12-06"}
rng = random.Random(20261206)


def norm(s):
    s = html.unescape(s or "").lower().replace("&", " and ")
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    stop = {"the", "inc", "corp", "corporation", "co", "company", "ltd", "limited", "plc", "llc", "lp", "sa", "nv", "ag", "holdings", "holding", "group", "class", "common", "stock", "shares", "ordinary", "and", "of"}
    return " ".join(w for w in s.split() if w not in stop)


# 1. SEC company_tickers_exchange.json ---------------------------------------------------------------
sec = json.loads(S.get("sec_company_tickers_exchange.json", "https://www.sec.gov/files/company_tickers_exchange.json"))
rows = [dict(zip(sec["fields"], r)) for r in sec["data"]]
by_cik = collections.defaultdict(list)
for r in rows:
    by_cik[int(r["cik"])].append(r)
by_ticker = {r["ticker"].upper(): r for r in rows}
out["sec_tickers_exchange"] = {
    "fields": sec["fields"], "rows": len(rows), "distinct_cik": len(by_cik), "distinct_ticker": len(by_ticker),
    "exchange": collections.Counter(r["exchange"] for r in rows).most_common(),
    "ciks_with_more_than_one_ticker": sum(1 for v in by_cik.values() if len(v) > 1),
}

# 2. SEC trading suspensions: listing pages and order PDFs (free text) --------------------------------
listing = []
for p in range(0, 30):
    b = S.get(f"sec_ts_p{p}.html", "https://www.sec.gov/enforcement-litigation/trading-suspensions" + (f"?page={p}" if p else ""))
    t = b.decode("utf-8", "replace")
    trs = re.findall(r'<tr class="pr-list-page-row">(.*?)</tr>', t, re.S)
    if not trs:
        break
    for tr in trs:
        d = re.search(r'datetime="(\d{4}-\d{2}-\d{2})', tr)
        resp = re.findall(r"release-view__respondents'><a href='([^']+)'>(.*?)</a>", tr)
        rel = re.search(r'release_number">.*?view-table_subfield_value">\s*([^<]+?)\s*<', tr, re.S)
        files = re.findall(r'href="(/files/litigation/suspensions/[^"]+\.pdf)"', tr)
        listing.append({"date": d.group(1) if d else None, "respondents": [html.unescape(n).strip() for _, n in resp], "order_pdf": resp[0][0] if resp else (files[0] if files else None),
                        "release": rel.group(1).strip() if rel else None})
years = collections.Counter((r["date"] or "")[:4] for r in listing)
out["sec_trading_suspensions_listing"] = {"listing_pages": p, "rows": len(listing), "rows_with_order_pdf": sum(1 for r in listing if r["order_pdf"]),
                                          "respondent_names": sum(len(r["respondents"]) for r in listing), "multi_respondent_rows": sum(1 for r in listing if len(r["respondents"]) > 1),
                                          "oldest": min(r["date"] for r in listing if r["date"]), "newest": max(r["date"] for r in listing if r["date"]), "by_year": sorted(years.items())}


def pdf_text(b):
    parts = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", b, re.S):
        try:
            s = zlib.decompress(m.group(1))
        except Exception:
            continue
        if b"TJ" in s or b"Tj" in s:
            parts.append(b"".join(re.findall(rb"\((.*?)(?<!\\)\)", s)))
    t = b" ".join(parts).decode("latin-1")
    t = t.replace("\\(", "(").replace("\\)", ")").replace("\\223", '"').replace("\\224", '"').replace("\\222", "'")
    return re.sub(r"\s+", " ", t)


RX = {
    "cik_no": r"CIK No\.?\s*(\d{4,10})",
    "symbol": r"(?:under the (?:ticker )?symbol|symbol)\s*\"?([A-Z]{1,6}(?:[.-][A-Z]{1,2})?)",
    "market_named": r"(Nasdaq|NYSE|New York Stock Exchange|OTC Link|OTC Markets|OTC Pink|OTCQB|OTCQX|Grey Market|Expert Market|NYSE American|Cboe)",
    "reason_manipulation": r"potential manipulation|social media",
    "reason_delinquent": r"delinquent|not filed any periodic reports|has not filed",
    "reason_accuracy": r"questions (?:regarding|about) the accuracy|accuracy (?:and adequacy )?of (?:publicly available )?information",
    "suspension_period": r"(?:period from|from) [^.]{0,40}?(?:ET|EDT|EST) on ([A-Z][a-z]+ \d{1,2}, \d{4})",
    "ticker_in_parentheses": r"\(\"?([A-Z]{2,6})\"?\)",
    "incorporated_in": r"incorporated in ([A-Z][A-Za-z ]{2,40}?)(?:,| and| whose| with)",
}
single = [r for r in listing if r["order_pdf"] and len(r["respondents"]) == 1]
sample = single[:50] + rng.sample(single[50:], 20)
orders = []
for r in sample:
    url = r["order_pdf"] if r["order_pdf"].startswith("http") else "https://www.sec.gov" + r["order_pdf"]
    b, err = S.try_get("sec_ts_" + url.rsplit("/", 1)[1], url)
    rec = {"date": r["date"], "release": r["release"], "company": r["respondents"][0], "url": url}
    if b is None:
        rec["error"] = err
    else:
        t = pdf_text(b)
        rec["chars"] = len(t)
        rec["hits"] = {k: bool(re.search(v, t, re.I if k.startswith("reason") else 0)) for k, v in RX.items()}
        m = re.search(RX["cik_no"], t)
        rec["cik"] = int(m.group(1)) if m else None
        m = re.search(RX["symbol"], t) or re.search(RX["ticker_in_parentheses"], t)
        rec["symbol"] = m.group(1) if m else None
        m = re.search(RX["market_named"], t)
        rec["market"] = m.group(1) if m else None
    orders.append(rec)
read = [o for o in orders if "chars" in o]
with_cik = [o for o in read if o["cik"]]
out["sec_trading_suspension_orders"] = {
    "sampled": len(sample), "sample_rule": "the 50 newest single-respondent orders plus 20 seeded (20261206) from the older ones", "read": len(read),
    "text_chars": sum(o["chars"] for o in read), "empty_text": sum(1 for o in read if o["chars"] < 200),
    "regex_hits": {k: sum(1 for o in read if o["hits"][k]) for k in RX},
    "cik_resolves_to_current_sec_ticker_file": sum(1 for o in with_cik if o["cik"] in by_cik),
    "cik_found": len(with_cik),
    "with_symbol_or_parenthesised_ticker": sum(1 for o in read if o["symbol"]),
    "with_cik_or_ticker": sum(1 for o in read if o["cik"] or o["symbol"]),
    "symbol_equals_sec_ticker_for_that_cik": sum(1 for o in with_cik if o["cik"] in by_cik and o["symbol"] and o["symbol"] in {x["ticker"] for x in by_cik[o["cik"]]}),
    "market": collections.Counter(o.get("market") for o in read).most_common(),
    "newest_sampled": sample[0]["date"], "oldest_sampled": min(o["date"] for o in sample),
}
out["sec_trading_suspension_orders_rows"] = [{k: o.get(k) for k in ("date", "release", "company", "cik", "symbol", "market")} for o in orders]

# 3. EDGAR quarterly form index: Form 25 / 25-NSE (delisting) ------------------------------------------
f25 = {}
for q in ("2026/QTR3", "2026/QTR4"):
    b = S.get("edgar_form_idx_" + q.replace("/", "_") + ".idx", f"https://www.sec.gov/Archives/edgar/full-index/{q}/form.idx")
    lines = b.decode("latin-1").splitlines()
    n = collections.Counter()
    ciks = set()
    for ln in lines:
        form = ln[:17].strip()
        if form in ("25", "25-NSE", "25/A", "25-NSE/A"):
            n[form] += 1
            m = re.search(r"\s(\d{1,10})\s+(\d{4}-\d{2}-\d{2})\s+edgar/data/", ln)
            if m and form.startswith("25-NSE"):
                ciks.add(int(m.group(1)))
    f25[q] = {"index_lines": len(lines), "forms": dict(n), "distinct_cik_25nse": len(ciks), "cik_25nse_still_in_sec_ticker_file": sum(1 for c in ciks if c in by_cik)}
out["edgar_form25"] = f25

# 4. Wikidata: Central Index Key (P5531), ISIN (P946), ticker (P414 / P249) ----------------------------
q = """SELECT ?item ?cik ?itemLabel (SAMPLE(?isin) AS ?isin1) (GROUP_CONCAT(DISTINCT ?tick; separator="|") AS ?ticks) WHERE {
 ?item wdt:P5531 ?cik . OPTIONAL { ?item wdt:P946 ?isin } OPTIONAL { ?item p:P414 ?st . ?st pq:P249 ?tick }
 SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } } GROUP BY ?item ?cik ?itemLabel"""
for attempt in range(6):  # WDQS answered HTTP 429 ("1 req / min" during an outage) on the first try; wait and retry
    try:
        wd = json.loads(S.get("wd_p5531.json", "https://query.wikidata.org/sparql?format=json&query=" + urllib.parse.quote(q), accept="application/sparql-results+json", timeout=300))
        break
    except urllib.error.HTTPError as e:
        if e.code != 429 or attempt == 5:
            raise
        out.setdefault("wikidata_429_retries", 0)
        out["wikidata_429_retries"] += 1
        time.sleep(75)
items = {}
for b in wd["results"]["bindings"]:
    qid = b["item"]["value"].rsplit("/", 1)[1]
    items.setdefault(qid, {"cik": [], "label": b["itemLabel"]["value"], "isin": b.get("isin1", {}).get("value"), "ticks": [t for t in b.get("ticks", {}).get("value", "").split("|") if t]})
    items[qid]["cik"].append(b["cik"]["value"])
def cik_int(s):
    s = s.strip()
    return int(s) if s.isdigit() else None
resolved = []
for qid, w in items.items():
    for c in w["cik"]:
        ci = cik_int(c)
        if ci in by_cik:
            resolved.append((qid, ci, w))
            break
res_q = {r[0] for r in resolved}
tick_compare = [(qid, ci, w) for qid, ci, w in resolved if w["ticks"]]
out["wikidata"] = {
    "items_with_p5531": len(items), "p5531_values": sum(len(w["cik"]) for w in items.values()),
    "numeric_p5531": sum(1 for w in items.values() for c in w["cik"] if cik_int(c) is not None),
    "items_with_isin": sum(1 for w in items.values() if w["isin"]), "items_with_ticker_qualifier": sum(1 for w in items.values() if w["ticks"]),
    "items_whose_cik_resolves_to_sec_ticker_file": len(res_q), "distinct_sec_ciks_reached": len({r[1] for r in resolved}),
    "resolved_with_ticker": len(tick_compare),
    "resolved_ticker_overlaps_sec_ticker": sum(1 for qid, ci, w in tick_compare if {t.upper() for t in w["ticks"]} & {x["ticker"].upper() for x in by_cik[ci]}),
    "resolved_normalised_name_equal": sum(1 for qid, ci, w in resolved if norm(w["label"]) == norm(by_cik[ci][0]["name"])),
}
seeded = rng.sample(sorted(resolved, key=lambda r: r[0]), 20)
out["wikidata_handcheck_sample"] = [{"qid": qid, "cik": ci, "wikidata_label": w["label"], "wikidata_isin": w["isin"], "wikidata_tickers": w["ticks"][:5],
                                     "sec_name": by_cik[ci][0]["name"], "sec_tickers": [x["ticker"] for x in by_cik[ci]][:5], "sec_exchange": by_cik[ci][0]["exchange"]} for qid, ci, w in seeded]

# 5. OpenFIGI mapping (unauthenticated: up to 10 jobs per request, 25 requests a minute) -------------------
listed = sorted([r for r in rows if r["exchange"] in ("Nasdaq", "NYSE")], key=lambda r: r["ticker"])
fsample = rng.sample(listed, 50)
figi = []
for i in range(0, len(fsample), 10):
    chunk = fsample[i:i + 10]
    jobs = [{"idType": "TICKER", "idValue": r["ticker"].replace("-", "/"), "exchCode": "US"} for r in chunk]
    name = f"openfigi_map_{i // 10}.json"
    path = os.path.join(S.CACHE, name) if S.CACHE else None
    if path and os.path.exists(path):
        body = open(path, "rb").read()
    else:
        req = urllib.request.Request("https://api.openfigi.com/v3/mapping", data=json.dumps(jobs).encode(), headers={"User-Agent": S.UA, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read()
        S.REQUESTS += 1
        time.sleep(3)
        if path:
            open(path, "wb").write(body)
    S.FETCHED[name] = {"url": "https://api.openfigi.com/v3/mapping", "jobs": [j["idValue"] for j in jobs], "bytes": len(body)}
    for r, res in zip(chunk, json.loads(body)):
        d = res.get("data") or []
        figi.append({"cik": r["cik"], "ticker": r["ticker"], "sec_name": r["name"], "sec_exchange": r["exchange"], "results": len(d), "error": res.get("error") or res.get("warning"),
                     "figi": d[0]["figi"] if d else None, "composite": d[0].get("compositeFIGI") if d else None, "share_class": d[0].get("shareClassFIGI") if d else None,
                     "figi_name": d[0].get("name") if d else None, "security_type": d[0].get("securityType") if d else None, "market_sector": d[0].get("marketSector") if d else None})
hit = [f for f in figi if f["results"]]
out["openfigi"] = {"sampled_tickers": len(figi), "sample_rule": "50 tickers seeded (20261206) from the SEC rows on Nasdaq or NYSE", "with_result": len(hit),
                   "exactly_one_result": sum(1 for f in figi if f["results"] == 1), "with_composite_figi": sum(1 for f in hit if f["composite"]), "with_share_class_figi": sum(1 for f in hit if f["share_class"]),
                   "security_type": collections.Counter(f["security_type"] for f in hit).most_common(),
                   "first_word_of_normalised_name_equal": sum(1 for f in hit if norm(f["sec_name"]).split()[:1] == norm(f["figi_name"]).split()[:1]),
                   "errors": collections.Counter(f["error"] for f in figi if f["error"]).most_common()}
out["openfigi_rows"] = figi

# 6. Nasdaq Trader symbol directory (read for counts; terms forbid redistribution, so parked RED) --------
nl = S.get("nasdaqlisted.txt", "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt").decode("latin-1").splitlines()
ol = S.get("otherlisted.txt", "https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt").decode("latin-1").splitlines()
nrows = [ln.split("|") for ln in nl[1:] if not ln.startswith("File Creation")]
orows = [ln.split("|") for ln in ol[1:] if not ln.startswith("File Creation")]
out["nasdaqtrader"] = {"nasdaqlisted_rows": len(nrows), "otherlisted_rows": len(orows), "file_creation": nl[-1],
                       "nasdaq_test_issues": sum(1 for r in nrows if r[3] == "Y"), "nasdaq_etf": sum(1 for r in nrows if r[6] == "Y"),
                       "other_exchange": collections.Counter(r[2] for r in orows).most_common(),
                       "nasdaq_symbols_in_sec_ticker_file": sum(1 for r in nrows if r[0].upper() in by_ticker)}

# 7. Terms --------------------------------------------------------------------------------------------
out["terms"] = [
    T.check("terms_sec_privacy.html", "https://www.sec.gov/about/privacy-information",
            ["Information presented on sec.gov is considered public information and may be copied or further distributed by users of the web site without the SEC’s permission."]),
    T.check("terms_openfigi.html", "https://www.openfigi.com/docs/terms-of-service",
            ["Bloomberg recognizes that FIGI Identifiers may be freely reproduced, distributed, transmitted, used, modified, built upon, or otherwise exploited by anyone for any purpose, commercial or non-commercial"]),
    T.check("terms_nasdaqtrader.html", "https://www.nasdaqtrader.com/Trader.aspx?id=CopyDisclaimMain",
            ['may not be copied, reproduced, transmitted, displayed, performed, distributed, rented, sublicensed, altered, stored for subsequent use or otherwise used in whole or in part in any manner without the prior written consent of Nasdaq']),
    T.check("terms_wikidata.html", "https://www.wikidata.org/wiki/Wikidata:Copyright",
            ["All structured data from the main, Property, Lexeme, and EntitySchema namespaces is available under the Creative Commons CC0 License"]),
]
S.write(__file__, out)
