"""Round 39 (2026-12-05) widening: Ireland CCPC product safety notifications as a new member of
home-product-recalls-global, joined to EU Safety Gate weekly reports by check-digit-valid GTIN.
Run: SCOUT_CACHE=<scratch dir> python3 -I -B widen_measure.py  (stdlib only; writes widen_measure.json)."""
import collections, datetime as dt, html, json, os, random, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as S

API = "https://www.ccpc.ie/api/default/productsafetynotices"
out = {}


def gs1_valid(code):
    d = [int(c) for c in code]
    s = sum(x * (3 if i % 2 == 0 else 1) for i, x in enumerate(reversed(d[:-1])))
    return (10 - s % 10) % 10 == d[-1]


def iso(d):
    """Safety Gate list dates are DD/MM/YYYY."""
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", d)
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else d[:10]


def text(h):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h or ""))).strip()


# --- CCPC notices: keyset paging on PublicationDate ($skip answered repeated pages to urllib) -----------
count_declared = int(S.get("ccpc_count.txt", API + "/$count").decode("utf-8-sig").strip())
rows, seen, cursor, page = [], set(), None, 0
while True:
    flt = "" if cursor is None else f"&$filter=PublicationDate%20le%20{cursor}"
    v = json.loads(S.get(f"ccpc_page_{page:02d}.json", f"{API}?$top=100&$orderby=PublicationDate%20desc{flt}"))["value"]
    new = [r for r in v if r["Id"] not in seen]
    for r in new:
        seen.add(r["Id"])
        rows.append(r)
    page += 1
    if len(v) < 100 or not new:
        break
    cursor = v[-1]["PublicationDate"]
dates = sorted(r["PublicationDate"][:10] for r in rows)
for r in rows:
    r["_t"] = text(r["Content"])
    r["_g"] = {c.zfill(14) for c in re.findall(r"(?<!\d)(\d{12,14})(?!\d)", r["_t"]) if gs1_valid(c)}
chars = sorted(len(r["_t"]) for r in rows)


def hits(p, flags=0):
    return sum(1 for r in rows if re.search(p, r["_t"], flags))


out["ccpc"] = {
    "api_count": count_declared, "notices_read": len(rows), "pages": page,
    "oldest_publication": dates[0], "newest_publication": dates[-1],
    "by_year": dict(sorted(collections.Counter(d[:4] for d in dates).items())),
    "notice_type": dict(collections.Counter((r.get("NoticeType") or {}).get("Text") for r in rows)),
    "content_chars_total": sum(chars), "content_chars_median": chars[len(chars) // 2],
    "regex_hits": {
        "model_word": hits(r"\bmodel\b", re.I), "batch_or_lot_word": hits(r"\b(batch|lot)\b", re.I),
        "barcode_ean_gtin_word": hits(r"\b(barcode|EAN|GTIN|UPC)\b", re.I), "valid_gtin": sum(1 for r in rows if r["_g"]),
        "online_platform_named": hits(r"\b(Amazon|Temu|AliExpress|Shein|eBay|Wish)\b"),
        "hazard_word": hits(r"\b(choking|fire|electric shock|burn|strangulation|suffocation|injur)", re.I),
        "safety_gate_or_rapex_word": hits(r"\b(RAPEX|Safety Gate)\b"),
        "safety_gate_case_number_A12_or_SR": hits(r"\b(A12/\d{4,5}/\d{2}|SR/\d{4,5}/\d{2})\b"),
    },
    "distinct_valid_gtins": len(set().union(*(r["_g"] for r in rows))),
}

# --- Terms ----------------------------------------------------------------------------------------------
legal = text(S.get("ccpc_legal.html", "https://www.ccpc.ie/legal").decode("utf-8", "replace"))
out["terms_found"] = {n[:70]: (n in legal) for n in [
    "Users are free to re-use the information on this website without seeking prior permission",
    "With the exception of logos, images, photographs, video, and third-party material, all the information featured on our website is licensed under the CC-BY 4.0 licence",
    "Not use the information for the principal purpose of advertising or promoting a particular product or service"]}

# --- Safety Gate weekly reports from the year before the oldest CCPC notice -----------------------------
lst = S.get("sg-list.xml", "https://ec.europa.eu/safety-gate-alerts/api/download/weeklyReport/list/xml/en").decode("utf-8", "replace")
reps = [(r, d, html.unescape(u)) for r, d, u in re.findall(r"<reference>(Report-\d+-\d+)</reference>\s*<publicationDate>([^<]+)</publicationDate>.*?<URL>([^<]+)</URL>", lst, re.S)]
key = lambda x: tuple(int(n) for n in re.findall(r"\d+", x[0]))
reps.sort(key=key, reverse=True)
use = [x for x in reps if key(x)[0] >= int(dates[0][:4]) - 1]
alerts = {}
for ref, d, url in use:
    t = S.get(f"sg-{ref}.xml", url).decode("utf-8", "replace")
    for blk in re.findall(r"<notifications\b.*?</notifications>", t, re.S):
        def v(tag):
            m = re.search(rf"<{tag}>(?:<!\[CDATA\[(.*?)\]\]>|([^<]*))</{tag}>", blk, re.S)
            return ((m.group(1) or m.group(2) or "") if m else "").strip()
        case = v("caseNumber").upper()
        if case:
            codes = {c.zfill(14) for c in re.findall(r"(?<!\d)\d{12,14}(?!\d)", v("barcode").replace(" ", "")) if gs1_valid(c)}
            alerts[case] = {"report": ref, "date": iso(d), "country": v("notifyingCountry"), "brand": v("brand"), "name": v("name"),
                            "product": v("product"), "model": v("modelTypeNumber") or v("typeNumberOfModel"), "gtins": codes}
out["safety_gate"] = {"reports_listed": len(reps), "reports_read": len(use), "oldest_report_read": use[-1][0], "newest_report_read": use[0][0],
                      "newest_publication_date": use[0][1], "distinct_case_numbers": len(alerts),
                      "alerts_notified_by_ireland": sum(1 for a in alerts.values() if a["country"].lower() == "ireland"),
                      "alerts_with_valid_gtin": sum(1 for a in alerts.values() if a["gtins"])}
cited = collections.Counter(m for r in rows for m in re.findall(r"\b(A12/\d{4,5}/\d{2}|SR/\d{4,5}/\d{2})\b", r["_t"]))
out["safety_gate_case_numbers_cited_by_ccpc"] = {"distinct": len(cited), "resolve_to_a_read_alert": sum(1 for c in cited if c in alerts)}

# --- Declared GTIN join (product level; never merges recall events) -------------------------------------
by_g = collections.defaultdict(set)
for case, a in alerts.items():
    for g in a["gtins"]:
        by_g[g].add(case)
with_g = [r for r in rows if r["_g"]]
pairs = [(r, g, c) for r in with_g for g in sorted(r["_g"]) for c in sorted(by_g.get(g, ()))]
hit_ids = {r["Id"] for r, _, _ in pairs}
gaps = sorted(abs((dt.date.fromisoformat(r["PublicationDate"][:10]) - dt.date.fromisoformat(alerts[c]["date"])).days) for r, g, c in pairs)
out["gtin_join"] = {
    "ccpc_notices": len(rows), "ccpc_notices_with_valid_gtin": len(with_g), "ccpc_notices_matching_a_safety_gate_gtin": len(hit_ids),
    "pairs": len(pairs), "distinct_safety_gate_cases_matched": len({p[2] for p in pairs}),
    "matched_alert_notifying_country": dict(collections.Counter(alerts[c]["country"] for _, _, c in pairs).most_common(8)),
    "matched_ccpc_by_year": dict(sorted(collections.Counter(r["PublicationDate"][:4] for r in rows if r["Id"] in hit_ids).items())),
    "date_gap_days_median": gaps[len(gaps) // 2] if gaps else None,
    "pairs_within_365_days": sum(1 for x in gaps if x <= 365),
    # GTIN-13 prefixes 020-029 and 040-049 are restricted-circulation (in-store) numbers, not globally unique.
    "pairs_on_restricted_circulation_prefix": sum(1 for _, g, _ in pairs if g[1:3] in {"02", "04"} and g[0] == "0" and g[1:4] < "050" and g[1:4] >= "020" and not g[1:4].startswith("03")),
    "pairs_where_safety_gate_brand_token_appears_in_ccpc_text": sum(1 for r, _, c in pairs if alerts[c]["brand"] and re.sub(r"[^a-z0-9]", "", html.unescape(alerts[c]["brand"]).lower().split()[0]) in re.sub(r"[^a-z0-9]", "", r["_t"].lower())),
}
first_pair = {}
for r, g, c in pairs:
    first_pair.setdefault(r["Id"], (r, g, c))
random.seed(20261205)
sample = random.sample(sorted(first_pair.values(), key=lambda p: p[0]["Id"]), min(20, len(first_pair)))
out["gtin_handcheck_sample"] = [{"ccpc_id": r["Id"], "ccpc_date": r["PublicationDate"][:10], "ccpc_title": r["Title"], "gtin": g,
                                 "sg_case": c, "sg_date": alerts[c]["date"], "sg_country": alerts[c]["country"], "sg_brand": alerts[c]["brand"],
                                 "sg_name": alerts[c]["name"], "sg_product": alerts[c]["product"], "sg_model": alerts[c]["model"]} for r, g, c in sample]
S.write(__file__, out)
