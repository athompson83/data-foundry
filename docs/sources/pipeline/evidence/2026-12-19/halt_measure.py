"""Round 43 (2026-12-19) scout: securities-trading-halts. Stdlib only; run with python3 -I and SCOUT_CACHE set.

Entity: one trading halt or trading suspension of a security (issuer, symbol, identifiers, market or regulator,
halt and resumption date/time, reason, and for regulatory suspensions the order and its grounds).

Members measured:
  - SEC trading suspension orders (free text; existing candidate secur-sec-trading-suspensions)
  - Wikidata items carrying a CIK (structured identity register; existing candidate secur-wikidata-cik)
  - TWSE suspended securities (open data, Taiwan OGDL v1), TPEx halt/resumption history and warrant halt history
    (open data, OGDL v1), MOPS daily material information for listed and OTC companies (free text, OGDL v1)
  - Reference only, terms read and parked RED: FINRA OTC trading halts (API), NYSE trade halts (current JSON and
    historical download), Nasdaq Trader trade-halt RSS, Cboe halts CSV, FCA Official List suspended securities.
  - CIRO (Canada) trading halts: HTTP status only.
No person names are counted or copied.
"""
import collections, datetime, hashlib, html, json, os, random, re, sys, time, urllib.error, urllib.parse, urllib.request, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as S
import termslib as T

out = {"run_date": "2026-12-19"}
rng = random.Random(20261219)


def jpost(name, url, payload, timeout=120):
    """JSON POST with the declared User-Agent; cached and recorded like scoutlib.get."""
    path = os.path.join(S.CACHE, name) if S.CACHE else None
    if path and os.path.exists(path):
        body = open(path, "rb").read()
        S.REUSED.append(name)
    else:
        S.REQUESTS += 1
        req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"User-Agent": S.UA, "Accept": "application/json", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
        time.sleep(0.5)
        if path:
            open(path, "wb").write(body)
    S.FETCHED[name] = {"url": url, "json_body": payload, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}
    return body


def norm(s):
    s = html.unescape(s or "").lower().replace("&", " and ")
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    stop = {"the", "inc", "corp", "corporation", "co", "company", "ltd", "limited", "plc", "llc", "lp", "sa", "nv", "ag", "holdings", "holding",
            "group", "class", "common", "stock", "shares", "ordinary", "and", "of", "new", "com", "a", "f", "k", "n", "formerly", "fka", "aka", "incorporated"}
    return " ".join(w for w in s.split() if w not in stop)


def d(s):
    return datetime.date.fromisoformat(s[:10])


def roc(s):
    s = (s or "").strip()
    if not re.fullmatch(r"\d{6,7}", s):
        return None
    return datetime.date(int(s[:-4]) + 1911, int(s[-4:-2]), int(s[-2:]))


# 1. SEC trading suspensions: listing pages (all) -------------------------------------------------------------------
listing = []
for p in range(0, 30):
    b = S.get(f"sec_ts_p{p}.html", "https://www.sec.gov/enforcement-litigation/trading-suspensions" + (f"?page={p}" if p else ""))
    t = b.decode("utf-8", "replace")
    trs = re.findall(r'<tr class="pr-list-page-row">(.*?)</tr>', t, re.S)
    if not trs:
        break
    for tr in trs:
        dt = re.search(r'datetime="(\d{4}-\d{2}-\d{2})', tr)
        resp = re.findall(r"release-view__respondents'><a href='([^']+)'>(.*?)</a>", tr)
        rel = re.search(r'release_number">.*?view-table_subfield_value">\s*([^<]+?)\s*<', tr, re.S)
        files = re.findall(r'href="(/files/litigation/suspensions/[^"]+\.pdf)"', tr)
        listing.append({"date": dt.group(1) if dt else None, "respondents": [html.unescape(n).strip() for _, n in resp],
                        "order_pdf": resp[0][0] if resp else (files[0] if files else None), "release": rel.group(1).strip() if rel else None})
years = collections.Counter((r["date"] or "")[:4] for r in listing)
out["sec_listing"] = {"listing_pages": p, "rows": len(listing), "rows_with_order_pdf": sum(1 for r in listing if r["order_pdf"]),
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
    "ticker_in_parentheses": r"\(\"?([A-Z]{2,6})\"?\)",
    "market_named": r"(Nasdaq|NYSE|New York Stock Exchange|OTC Link|OTC Markets|OTC Pink|OTCQB|OTCQX|Grey Market|Expert Market|NYSE American|Cboe)",
    "reason_manipulation": r"potential manipulation|social media",
    "reason_delinquent": r"delinquent|not filed any periodic reports|has not filed",
    "reason_accuracy": r"questions (?:regarding|about) the accuracy|accuracy (?:and adequacy )?of (?:publicly available )?information",
    "suspension_period": r"(?:period from|from) [^.]{0,40}?(?:ET|EDT|EST) on ([A-Z][a-z]+ \d{1,2}, \d{4})",
    "terminating_date": r"(?:through|until) [^.]{0,30}?(?:ET|EDT|EST|p\.m\.|a\.m\.)[^.]{0,12}? on ([A-Z][a-z]+ \d{1,2}, \d{4})",
}
single = [r for r in listing if r["order_pdf"] and len(r["respondents"]) == 1]
overlap = [r for r in single[60:] if "2014-11-17" <= r["date"] <= "2023-11-14"]
sample = single[:60] + rng.sample(overlap, 60)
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
out["sec_orders"] = {
    "sampled": len(sample), "sample_rule": "the 60 newest single-respondent orders plus 60 seeded (20261219) from the single-respondent orders dated 2014-11-17 to 2023-11-14 (the FINRA H10 window)",
    "read": len(read), "errors": collections.Counter(o.get("error") for o in orders if "error" in o).most_common(),
    "text_chars": sum(o["chars"] for o in read), "median_chars": sorted(o["chars"] for o in read)[len(read) // 2] if read else 0,
    "empty_text": sum(1 for o in read if o["chars"] < 200),
    "regex_hits": {k: sum(1 for o in read if o["hits"][k]) for k in RX},
    "with_cik": sum(1 for o in read if o["cik"]), "with_symbol": sum(1 for o in read if o["symbol"]),
    "with_cik_or_symbol": sum(1 for o in read if o["cik"] or o["symbol"]),
    "market": collections.Counter(o.get("market") for o in read).most_common(),
}

# 2. Wikidata items with a CIK (P5531) ------------------------------------------------------------------------------
q = """SELECT ?item ?cik ?itemLabel (SAMPLE(?isin) AS ?isin1) WHERE {
 ?item wdt:P5531 ?cik . OPTIONAL { ?item wdt:P946 ?isin }
 SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } } GROUP BY ?item ?cik ?itemLabel"""
wd = None
for attempt in range(6):
    try:
        wd = json.loads(S.get("wd_p5531.json", "https://query.wikidata.org/sparql?format=json&query=" + urllib.parse.quote(q), accept="application/sparql-results+json", timeout=300))
        break
    except urllib.error.HTTPError as e:
        out.setdefault("wikidata_http_errors", []).append(e.code)
        if e.code != 429 or attempt == 5:
            raise
        time.sleep(65)
wd_by_cik = collections.defaultdict(list)
for b in wd["results"]["bindings"]:
    c = b["cik"]["value"].strip()
    if c.isdigit():
        wd_by_cik[int(c)].append({"qid": b["item"]["value"].rsplit("/", 1)[1], "label": b.get("itemLabel", {}).get("value"), "isin": b.get("isin1", {}).get("value")})
out["wikidata"] = {"bindings": len(wd["results"]["bindings"]), "distinct_numeric_cik": len(wd_by_cik), "cik_with_isin": sum(1 for v in wd_by_cik.values() if any(x["isin"] for x in v))}
cik_orders = [o for o in read if o["cik"]]
wd_pairs = [{"date": o["date"], "release": o["release"], "sec_company": o["company"], "cik": o["cik"], "wikidata": wd_by_cik[o["cik"]]} for o in cik_orders if o["cik"] in wd_by_cik]
out["join_sec_order_cik_to_wikidata"] = {"orders_with_cik": len(cik_orders), "distinct_cik": len({o["cik"] for o in cik_orders}),
                                         "orders_matched": len(wd_pairs), "distinct_cik_matched": len({p["cik"] for p in wd_pairs}),
                                         "matched_with_isin": sum(1 for p in wd_pairs if any(x["isin"] for x in p["wikidata"])), "pairs": wd_pairs}

# 3. FINRA OTC trading halts (reference only: RED) -----------------------------------------------------------------
FAPI = "https://api.finra.org/data/group/otcMarket/name/"
parts = json.loads(S.get("finra_partitions_history.json", "https://api.finra.org/partitions/group/otcMarket/name/tradingHaltsHistory", accept="application/json"))
latest = parts["availablePartitions"][0]["partitions"][0]
hist = []
for i in range(0, 20):
    page = json.loads(jpost(f"finra_hist_{latest}_{i}.json", FAPI + "tradingHaltsHistory",
                            {"limit": 5000, "offset": i * 5000, "compareFilters": [{"compareType": "EQUAL", "fieldName": "asOfDate", "fieldValue": latest}]}))
    hist += page
    if len(page) < 5000:
        break
cur = json.loads(S.get("finra_current.json", FAPI + "tradingHaltsCurrent?limit=5000", accept="application/json"))
halts = [r for r in hist if r["haltActionCode"] == "H"]
out["finra_otc_halts"] = {
    "history_partition": latest, "partitions_listed": len(parts["availablePartitions"]), "history_rows": len(hist),
    "action_code": collections.Counter(r["haltActionCode"] for r in hist).most_common(),
    "reason_code": collections.Counter(r["haltReasonCode"] for r in hist).most_common(),
    "halt_rows_by_year": sorted(collections.Counter(r["haltActionTimestamp"][:4] for r in halts).items()),
    "oldest": min(r["haltActionTimestamp"] for r in hist), "newest": max(r["haltActionTimestamp"] for r in hist),
    "halt_rows_with_trade_resumption": sum(1 for r in halts if r["tradeResumptionTimestamp"]),
    "originating_regulator": collections.Counter(r["originatingRegulatorCode"] for r in hist).most_common(8),
    "current_rows": len(cur), "current_asof_dates": len({r["asOfDate"] for r in cur}),
}
h10 = [r for r in hist if r["haltReasonCode"] == "H10" and r["haltActionCode"] == "H"]
out["finra_otc_halts"]["h10_sec_suspension_halts"] = {"rows": len(h10), "oldest": min(r["haltActionTimestamp"] for r in h10), "newest": max(r["haltActionTimestamp"] for r in h10),
                                                     "by_year": sorted(collections.Counter(r["haltActionTimestamp"][:4] for r in h10).items())}

# Reference join: SEC listing respondent name + order date vs FINRA H10 security name + halt date.
h10_by_name = collections.defaultdict(list)
for r in h10:
    h10_by_name[norm(r["securityDescription"])].append(r)
win = [r for r in listing if r["date"] and "2014-11-17" <= r["date"] <= "2023-11-14"]
name_pairs, same_day = [], 0
for r in win:
    hit = None
    for n in r["respondents"]:
        for h in h10_by_name.get(norm(n), []):
            dd = (d(h["haltActionTimestamp"]) - d(r["date"])).days
            if 0 <= dd <= 3:
                hit = (n, h, dd)
                break
        if hit:
            break
    if hit:
        same_day += hit[2] == 0
        name_pairs.append({"sec_date": r["date"], "release": r["release"], "sec_company": hit[0], "finra_symbol": hit[1]["issueSymbolIdentifier"],
                           "finra_name": hit[1]["securityDescription"], "finra_halt": hit[1]["haltActionTimestamp"], "days": hit[2]})
sym_pairs = []
h10_by_sym = collections.defaultdict(list)
for r in h10:
    h10_by_sym[r["issueSymbolIdentifier"]].append(r)
win_read = [o for o in read if "2014-11-17" <= o["date"] <= "2023-11-14"]
for o in win_read:
    if o["symbol"]:
        for h in h10_by_sym.get(o["symbol"], []):
            if 0 <= (d(h["haltActionTimestamp"]) - d(o["date"])).days <= 3:
                sym_pairs.append({"sec_date": o["date"], "sec_company": o["company"], "symbol": o["symbol"], "finra_name": h["securityDescription"], "finra_halt": h["haltActionTimestamp"]})
                break
out["reference_join_sec_to_finra_h10"] = {
    "note": "FINRA is RED (non-commercial terms); measured for reference only, not a dataset join",
    "sec_listing_rows_in_window": len(win), "name_date_matches_0_to_3_days": len(name_pairs), "same_day": same_day,
    "finra_h10_rows_in_window": len(h10),
    "sec_orders_read_in_window": len(win_read), "orders_with_symbol_in_window": sum(1 for o in win_read if o["symbol"]),
    "symbol_date_matches": len(sym_pairs),
    "name_pairs_sample": rng.sample(name_pairs, min(20, len(name_pairs))), "symbol_pairs": sym_pairs[:40],
}

# 4. NYSE trade halts (reference only: RED) ------------------------------------------------------------------------
ny_cur = json.loads(S.get("nyse_current.json", "https://www.nyse.com/api/trade-halts/current", accept="application/json"))
NYH = "https://www.nyse.com/api/trade-halts/historical/download?symbol=&reason=&sourceExchange=&haltDateFrom={}&haltDateTo={}"
ny = S.get("nyse_hist_2025-12-19_2026-12-18.csv", NYH.format("2025-12-19", "2026-12-18")).decode("utf-8", "replace").splitlines()
import csv
nyr = list(csv.DictReader(ny))
ny16 = list(csv.DictReader(S.get("nyse_hist_2016-01.csv", NYH.format("2016-01-04", "2016-01-29")).decode("utf-8", "replace").splitlines()))
out["nyse_halts"] = {
    "current_total": ny_cur.get("totalCount"), "current_last_updated": ny_cur["results"].get("lastUpdatedTime"),
    "current_fields": sorted(ny_cur["results"]["tradeHalts"][0].keys()) if ny_cur["results"]["tradeHalts"] else [],
    "hist_12m_columns": ny[0].split(",") if ny else [], "hist_12m_rows": len(nyr),
    "hist_12m_reason": collections.Counter(r["Reason"] for r in nyr).most_common(15),
    "hist_12m_exchange": collections.Counter(r["Exchange"] for r in nyr).most_common(),
    "hist_12m_with_resume_date": sum(1 for r in nyr if r.get("Resume Date")),
    "hist_12m_oldest": min((r["Halt Date"] for r in nyr), default=None), "hist_12m_newest": max((r["Halt Date"] for r in nyr), default=None),
    "hist_2016_01_rows": len(ny16), "hist_2016_01_reason": collections.Counter(r["Reason"] for r in ny16).most_common(6),
}
sec_2026 = [o for o in read if o["date"] >= "2025-12-19" and o["symbol"]]
nyr_by_sym = collections.defaultdict(list)
for r in nyr:
    nyr_by_sym[r["Symbol"]].append(r)
out["reference_join_sec_to_nyse"] = {"note": "NYSE/ICE terms are RED; reference only",
                                     "sec_orders_last_12m_with_symbol": len(sec_2026),
                                     "matched_symbol_within_3_days": [{"sec_date": o["date"], "symbol": o["symbol"], "nyse": [(r["Halt Date"], r["Reason"], r["Exchange"]) for r in nyr_by_sym[o["symbol"]] if 0 <= (d(r["Halt Date"]) - d(o["date"])).days <= 3]} for o in sec_2026 if any(0 <= (d(r["Halt Date"]) - d(o["date"])).days <= 3 for r in nyr_by_sym[o["symbol"]])]}

# 5. Nasdaq Trader trade-halt RSS and Cboe halts CSV (reference only: RED) -----------------------------------------
rss = S.get("nasdaq_tradehalts.rss", "https://www.nasdaqtrader.com/rss.aspx?feed=tradehalts").decode("utf-8-sig", "replace")
items = re.findall(r"<item>(.*?)</item>", rss, re.S)
out["nasdaq_rss"] = {"bytes": len(rss), "items": len(items), "copyright_tag": (re.search(r"<copyright>(.*?)</copyright>", rss) or [None, None])[1],
                     "fields": sorted(set(re.findall(r"<ndaq:([A-Za-z]+)>", rss))),
                     "reason_codes": collections.Counter(re.findall(r"<ndaq:ReasonCode>(.*?)</ndaq:ReasonCode>", rss)).most_common()}
cb = list(csv.DictReader(S.get("cboe_halts.csv", "https://www.cboe.com/us/equities/market_statistics/halts/downloads/market_data_halts.csv").decode("utf-8", "replace").splitlines()))
out["cboe_halts"] = {"rows": len(cb), "columns": list(cb[0].keys()) if cb else [], "market": collections.Counter(r["Market"] for r in cb).most_common(), "reason": collections.Counter(r["Reason"] for r in cb).most_common()}

# 6. FCA Official List suspended securities (reference only: RED) ---------------------------------------------------
stub = S.get("fca_suspended_stub.html", "https://marketsecurities.fca.org.uk/downloadOfficiallist/suspended").decode("utf-8", "replace")
m = re.search(r"window\.location\.replace\('([^']+)'\)", stub)
fca = list(csv.reader(S.get("fca_suspended.csv", m.group(1)).decode("utf-8-sig", "replace").splitlines())) if m else []
out["fca_suspended"] = {"rows": len(fca) - 1 if fca else 0, "columns": fca[0] if fca else [],
                        "with_isin": sum(1 for r in fca[1:] if len(r) > 6 and re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}\d", r[6].strip())),
                        "listing_category": collections.Counter(r[3] for r in fca[1:] if len(r) > 3).most_common(6)}

# 7. Taiwan: TWSE suspended securities, TPEx halt/resumption history, warrant halts, MOPS material information ------
tw = list(csv.DictReader(S.get("twse_twtawu.csv", "https://www.twse.com.tw/exchangeReport/TWTAWU?response=open_data").decode("utf-8-sig", "replace").splitlines()))
tw_api = json.loads(S.get("twse_twtawu_openapi.json", "https://openapi.twse.com.tw/v1/exchangeReport/TWTAWU", accept="application/json"))
out["twse_suspended"] = {"rows": len(tw), "openapi_rows": len(tw_api), "columns": list(tw[0].keys()) if tw else [],
                         "halt_dates": sorted(collections.Counter(str(roc(r["暫停交易日期"])) for r in tw).items()),
                         "with_resumption_date": sum(1 for r in tw if roc(r["恢復交易日期"])),
                         "code_length": collections.Counter(len(r["證券代號"]) for r in tw).most_common()}
tp = list(csv.DictReader(S.get("tpex_spendi_history.csv", "https://www.tpex.org.tw/web/stock/aftertrading/spendi/sprc_result.php?l=zh-tw&o=data").decode("utf-8-sig", "replace").splitlines()))
tp_today = S.get("tpex_spendi_today.csv", "https://www.tpex.org.tw/web/stock/aftertrading/spendi/sprc_today_result.php?l=zh-tw&o=data").decode("utf-8-sig", "replace").splitlines()
tpw = S.get("tpex_warrant_history.csv", "https://www.tpex.org.tw/web/extend/warrant/suspd/wsprc_result.php?l=zh-tw&o=data").decode("utf-8-sig", "replace").splitlines()
tp_halts = [r for r in tp if roc(r["暫停交易日期"])]
tp_res = [r for r in tp if roc(r["恢復交易日期"])]
out["tpex_halts"] = {"rows": len(tp), "halt_rows": len(tp_halts), "resumption_rows": len(tp_res), "columns": list(tp[0].keys()) if tp else [],
                     "data_year_roc": sorted(collections.Counter(r["資料日期"] for r in tp).items()),
                     "oldest_halt": str(min(roc(r["暫停交易日期"]) for r in tp_halts)), "newest_halt": str(max(roc(r["暫停交易日期"]) for r in tp_halts)),
                     "distinct_codes_halted": len({r["證券代號"] for r in tp_halts}), "four_digit_stock_codes_halted": len({r["證券代號"] for r in tp_halts if len(r["證券代號"]) == 4}),
                     "halts_by_month": sorted(collections.Counter(str(roc(r["暫停交易日期"]))[:7] for r in tp_halts).items()),
                     "today_lines": len(tp_today), "warrant_history_lines": len(tpw), "warrant_history_header": tpw[0] if tpw else None}
# pair each halt with the next resumption row of the same code
res_by_code = collections.defaultdict(list)
for r in tp_res:
    res_by_code[r["證券代號"]].append(roc(r["恢復交易日期"]))
paired, durations = 0, []
for r in tp_halts:
    nxt = [x for x in res_by_code[r["證券代號"]] if x >= roc(r["暫停交易日期"])]
    if nxt:
        paired += 1
        durations.append((min(nxt) - roc(r["暫停交易日期"])).days)
out["tpex_halts"]["halts_with_later_resumption_row"] = paired
out["tpex_halts"]["halt_to_resumption_calendar_days"] = {"median": sorted(durations)[len(durations) // 2] if durations else None, "max": max(durations) if durations else None}

# The catalogue's CSV distribution (mopsfin.twse.com.tw/opendata/t187ap04_L.csv) answers the scout with a
# "FOR SECURITY REASONS, THIS PAGE CAN NOT BE ACCESSED" page, so the same datasets are read from the two OpenAPIs.
out["mopsfin_csv_probe"] = {"url": "https://mopsfin.twse.com.tw/opendata/t187ap04_L.csv"}
try:
    _b = S.get("mopsfin_csv_probe.html", "https://mopsfin.twse.com.tw/opendata/t187ap04_L.csv")
    out["mopsfin_csv_probe"].update({"bytes": len(_b), "security_block_page": "FOR SECURITY REASONS" in _b.decode("utf-8", "replace")})
except Exception as e:
    out["mopsfin_csv_probe"]["error"] = type(e).__name__


def unify(r):
    m = {k.strip(): v for k, v in r.items()}
    return {"code": m.get("公司代號") or m.get("SecuritiesCompanyCode"), "date": m.get("發言日期"), "subject": m.get("主旨") or "", "desc": m.get("說明") or ""}


mops = {"L": [unify(r) for r in json.loads(S.get("mops_t187ap04_L.json", "https://openapi.twse.com.tw/v1/opendata/t187ap04_L", accept="application/json"))],
        "O": [unify(r) for r in json.loads(S.get("mops_t187ap04_O.json", "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap04_O", accept="application/json"))]}
allm = mops["L"] + mops["O"]
keys = ["code", "date", "subject", "desc"]
subj_k, desc_k, code_k, date_k = "subject", "desc", "code", "date"
HALT = re.compile(r"暫停交易|停止買賣|恢復交易|繼續買賣|終止上[市櫃]")
mh = [r for r in allm if HALT.search((r.get(subj_k) or "") + " " + (r.get(desc_k) or ""))]
out["mops_material_information"] = {
    "columns": keys, "listed_rows": len(mops["L"]), "otc_rows": len(mops["O"]),
    "announcement_dates": sorted(collections.Counter(str(roc(r[date_k])) for r in allm).items()),
    "text_chars": sum(len(r.get(desc_k) or "") + len(r.get(subj_k) or "") for r in allm),
    "median_desc_chars": sorted(len(r.get(desc_k) or "") for r in allm)[len(allm) // 2] if allm else 0,
    "halt_or_resumption_mentions": len(mh),
    "halt_mentions": [{"market": "L" if r in mops["L"] else "O", "code": r[code_k], "date": str(roc(r[date_k])), "subject": (r.get(subj_k) or "").strip()[:80]} for r in mh],
}
# join: MOPS announcement (company code, date) to a TPEx or TWSE halt/resumption row of the same code (or a 5-digit
# convertible bond whose first four digits are the company code) dated 0 to 5 calendar days after the announcement.
ex_rows = [("TPEx", r["證券代號"], roc(r["暫停交易日期"]) or roc(r["恢復交易日期"]), "halt" if roc(r["暫停交易日期"]) else "resume") for r in tp] + \
          [("TWSE", r["證券代號"], roc(r["暫停交易日期"]), "halt") for r in tw]
pairs_tw = []
for r in mh:
    ad = roc(r[date_k])
    hits = [e for e in ex_rows if (e[1] == r[code_k] or (len(e[1]) == 5 and e[1][:4] == r[code_k])) and e[2] and 0 <= (e[2] - ad).days <= 5]
    if hits:
        pairs_tw.append({"code": r[code_k], "announced": str(ad), "subject": (r.get(subj_k) or "").strip()[:80], "exchange_rows": [(e[0], e[1], str(e[2]), e[3]) for e in hits]})
out["join_mops_to_exchange_halts"] = {"mops_halt_mentions": len(mh), "matched": len(pairs_tw), "pairs": pairs_tw,
                                      "matched_to_tpex": sum(1 for p in pairs_tw if any(x[0] == "TPEx" for x in p["exchange_rows"])),
                                      "matched_to_twse": sum(1 for p in pairs_tw if any(x[0] == "TWSE" for x in p["exchange_rows"]))}
# join: TPEx convertible-bond halt (5-digit code; the first four digits are the issuer's stock code) to the TWSE halt of
# that stock on the same date. The TWSE open-data file holds only the current suspended list, so the overlap window is
# the dates it covers. The listed and OTC company registers (MOPS basic data, OpenAPI) say which market lists the issuer.
reg_l = {(r.get("公司代號") or "").strip() for r in json.loads(S.get("mops_t187ap03_L.json", "https://openapi.twse.com.tw/v1/opendata/t187ap03_L", accept="application/json"))}
reg_o = {(r.get("SecuritiesCompanyCode") or r.get("公司代號") or "").strip() for r in json.loads(S.get("mops_t187ap03_O.json", "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O", accept="application/json"))}
tw_stock = {(r["證券代號"], roc(r["暫停交易日期"])) for r in tw if len(r["證券代號"]) == 4}
tw_dates = {roc(r["暫停交易日期"]) for r in tw}
cb = [r for r in tp_halts if len(r["證券代號"]) == 5]
cb_pairs = [{"tpex_code": r["證券代號"], "tpex_name": r["證券名稱"], "date": str(roc(r["暫停交易日期"])), "twse_code": r["證券代號"][:4],
             "twse_name": next(x["證券名稱"] for x in tw if x["證券代號"] == r["證券代號"][:4]),
             "twse_resume": str(next(roc(x["恢復交易日期"]) for x in tw if x["證券代號"] == r["證券代號"][:4]))}
            for r in cb if (r["證券代號"][:4], roc(r["暫停交易日期"])) in tw_stock]
out["join_tpex_cb_to_twse_stock_halt"] = {
    "registers": {"listed_companies": len(reg_l), "otc_companies": len(reg_o)},
    "tpex_cb_halts_2026": len(cb), "tpex_cb_halts_issuer_listed_on_twse": sum(1 for r in cb if r["證券代號"][:4] in reg_l),
    "tpex_cb_halts_issuer_on_tpex": sum(1 for r in cb if r["證券代號"][:4] in reg_o),
    "twse_current_file_dates": sorted(str(x) for x in tw_dates), "twse_stock_halts_in_file": len(tw_stock),
    "tpex_cb_halts_on_twse_file_dates": sum(1 for r in cb if roc(r["暫停交易日期"]) in tw_dates),
    "matched": len(cb_pairs), "pairs": cb_pairs}

# open-data catalogue records (licence) for the Taiwan members
cat = {}
for nid in (11677, 48665, 48664, 52799, 18415, 18418):
    j = json.loads(S.get(f"datagovtw_{nid}.json", f"https://data.gov.tw/api/v2/rest/dataset/{nid}", accept="application/json"))
    res = j.get("result", {})
    cat[nid] = {"title": res.get("title"), "license": res.get("license"), "cost": res.get("cost"), "contact": res.get("publisherContactEmail"),
                "distribution": [x.get("resourceDownloadUrl") for x in res.get("distribution", [])][:2]}
out["datagovtw_catalogue"] = cat

# 8. Status checks for gated sources ---------------------------------------------------------------------------------
out["status"] = {u: S.status(u) for u in ("https://www.ciro.ca/newsroom/trading-halts", "https://iiroc.mediaroom.com/trading-halts",
                                          "https://www.securities-administrators.ca/enforcement/cease-trade-orders/")}

# 9. Terms -----------------------------------------------------------------------------------------------------------
out["terms"] = [
    T.check("terms_sec_privacy.html", "https://www.sec.gov/about/privacy-information", ["Information presented on sec.gov is considered public information and may be copied or further distributed by users of the web site without the SEC’s permission."]),
    T.check("terms_wikidata.html", "https://www.wikidata.org/wiki/Wikidata:Copyright", ["All structured data from the main, Property, Lexeme, and EntitySchema namespaces is available under the Creative Commons CC0 License"]),
    T.check("terms_datagovtw_license.html", "https://data.gov.tw/license", ["各機關所提供之開放資料，授權使用者不限目的、時間及地域、非專屬、不可撤回、免授權金進行利用，利用之方式包括重製、散布"]),
    T.check("terms_twse_use.html", "https://www.twse.com.tw/zh/terms/use.html", ["任何人除非事前取得台灣證券交易所或其他權利人之書面同意，不得逕自使用、修改、重製、公開播送、改作、散布、發行、公開發表、進行還原工程、解編或反向組譯，但臺灣證券交易所已授權「政府資料開放平臺」提供公眾使用之本網站資料，不在此限"]),
    T.check("terms_tpex.html", "https://www.tpex.org.tw/zh-tw/gtsm_disclaimer.html?l=zh-tw", ["任何人除非事前取得櫃檯買賣中心或其他權利人之書面同意，不得逕自使用、修改、重製、公開播送、改作、散布、販售、發行、公開發表、進行還原工程、解編或反向組譯，但櫃檯買賣中心已授權「政府資料開放平臺」(http://data.gov.tw) 提供公眾使用之本網站資料，不在此限"]),
    T.check("terms_finra.html", "https://www.finra.org/legal-notices", ["the content and material provided through the FINRA Website shall be used ONLY for your own non-commercial personal or professional use"]),
    T.check("terms_finra_dev.html", "https://developer.finra.org/docs", ["It is not intended for commercial purposes at this time."]),
    T.check("terms_ice.html", "https://www.ice.com/privacy-security-center/terms-of-use", ["to download and print copies of any content to which you have properly gained access, but only for your own personal, non-commercial use"]),
    T.check("terms_cboe.html", "https://www.cboe.com/terms", ["You may view, print and download one copy of the Materials for your personal non-commercial use in connection with products and services offered by Cboe"]),
    T.check("terms_nasdaqtrader.html", "https://www.nasdaqtrader.com/Trader.aspx?id=CopyDisclaimMain", ["may not be copied, reproduced, transmitted, displayed, performed, distributed, rented, sublicensed, altered, stored for subsequent use or otherwise used in whole or in part in any manner without the prior written consent of Nasdaq"]),
    T.check("terms_fca.html", "https://www.fca.org.uk/legal", ["You must not reproduce or store any part of this site in any other website or include it in any public or private electronic retrieval system or service without our prior written permission."]),
]
for t_ in out["terms"]:
    t_.pop("keyword_sentences", None)

out["sec_orders_rows"] = [{k: o.get(k) for k in ("date", "release", "company", "cik", "symbol", "market")} for o in orders]
S.write(__file__, out)
