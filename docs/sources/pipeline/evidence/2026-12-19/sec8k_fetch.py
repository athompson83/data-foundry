"""sec-8k-events, round 43 (2026-12-19): acquire the 8-K sample for Items 1.05, 1.03 and 4.01.

Acquisition only (stdlib). Lists 8-K and 8-K/A primary documents from EDGAR full-text search
(efts.sec.gov/LATEST/search-index) with its `items` filter and no text query, keeps a filing only when its
header `items` list carries the item and the hit is the filing's primary document (file_type 8-K or 8-K/A), sorts newest first by
(file_date, accession) and fetches the 120 most recent primary documents per item (every one for
Item 1.05, whose population is smaller) from www.sec.gov/Archives. Bodies are saved unchanged as
<SEC8K_INPUTS>/filings/<accession>.htm with index.json listing them; the assessment
(sec8k_assess.py) is replayed from that directory.

SEC fair access: declared User-Agent, one request at a time with scoutlib's 0.5 s pause (search pages 1 s),
below 2 requests a second; a 403/429/503 is retried with backoff from 10 s (see get_patient).
Run: cd docs/sources/pipeline/evidence/2026-12-19 && SCOUT_CACHE=... SEC8K_INPUTS=... python3 sec8k_fetch.py
"""
import hashlib, json, os, urllib.parse

import time, urllib.error

import scoutlib


def get_patient(name, url, timeout=90):
    """scoutlib.get with backoff: efts.sec.gov (Akamai) answers an intermittent 403 "Access Denied" under load;
    the request is retried after 10, 20, 40 and 80 s, never faster."""
    for attempt in range(5):
        try:
            return scoutlib.get(name, url, timeout=timeout)
        except urllib.error.HTTPError as e:
            if e.code not in (403, 429, 500, 503) or attempt == 4:
                raise
            RETRIES.append({"url": url, "status": e.code})
            time.sleep(10 * 2 ** attempt)


RETRIES = []

OUT = os.environ["SEC8K_INPUTS"]
os.makedirs(os.path.join(OUT, "filings"), exist_ok=True)
EFTS = "https://efts.sec.gov/LATEST/search-index"
PLAN = {
    # item: ([(query, startdt, enddt), ...], keep). query None = no text query, only the `items` filter, which
    # efts.sec.gov applies to the 8-K header items. Its CDN cache key ignores `items`, so each item uses its own
    # date range: identical ranges for two items returned the first item's cached hits (seen 2026-12-19).
    "1.05": ([(None, "2023-12-18", "2026-12-18")], None),
    "1.03": ([(None, "2025-01-01", "2026-12-18")], 120),
    "4.01": ([(None, "2026-06-01", "2026-12-17")], 120),
}
MAX_PAGES = 120

out = {"plan": {k: {"queries": v[0], "keep": v[1]} for k, v in PLAN.items()}, "items": {}}
index = []
for item, (queries, keep) in PLAN.items():
    found = {}
    seen_item_filings = set()
    pages = 0
    for q, start, end in queries:
        frm = 0
        while pages < MAX_PAGES:
            qs = f"q={urllib.parse.quote(q)}" if q else f"items={item}"
            url = f"{EFTS}?{qs}&forms=8-K&dateRange=custom&startdt={start}&enddt={end}&from={frm}"
            name = f"efts_{item}_{hashlib.sha1(url.encode()).hexdigest()[:12]}.json"
            d = json.loads(get_patient(name, url, timeout=60))
            time.sleep(0.5)
            pages += 1
            hits = d["hits"]["hits"]
            for h in hits:
                s = h["_source"]
                if item not in s.get("items", []):
                    continue
                seen_item_filings.add(s["adsh"])
                if s.get("file_type") not in ("8-K", "8-K/A"):
                    continue
                adsh, fn = h["_id"].split(":", 1)
                cik = s["ciks"][0].lstrip("0")
                found[adsh] = {
                    "item": item, "adsh": adsh, "cik": cik, "form": s["form"], "file_date": s["file_date"],
                    "items": s["items"], "filer": s["display_names"][0],
                    "url": f"https://www.sec.gov/Archives/edgar/data/{cik}/{adsh.replace('-', '')}/{fn}",
                }
            frm += len(hits)
            if not hits or frm >= d["hits"]["total"]["value"]:
                break
    ranked = sorted(found.values(), key=lambda r: (r["file_date"], r["adsh"]), reverse=True)
    chosen = ranked if keep is None else ranked[:keep]
    fetched = 0
    failures = []
    for r in chosen:
        try:
            body, err = get_patient(f"doc_{r['adsh']}.htm", r["url"]), None
        except Exception as e:
            body, err = None, f"{type(e).__name__} {getattr(e, 'code', '')}".strip()
        if body is None:
            failures.append({"adsh": r["adsh"], "error": err})
            continue
        path = f"filings/{r['adsh']}.htm"
        open(os.path.join(OUT, path), "wb").write(body)
        r.update(path=path, bytes=len(body), sha256=hashlib.sha256(body).hexdigest())
        index.append(r)
        fetched += 1
    out["items"][item] = {
        "search_pages": pages,
        "filings_with_item_in_hits": len(seen_item_filings),
        "filings_with_primary_document_hit": len(found),
        "chosen": len(chosen),
        "fetched": fetched,
        "fetch_failures": failures,
        "file_date_range": [min(r["file_date"] for r in chosen), max(r["file_date"] for r in chosen)] if chosen else None,
    }

index.sort(key=lambda r: (r["item"], r["file_date"], r["adsh"]))
json.dump(index, open(os.path.join(OUT, "index.json"), "w"), indent=1, sort_keys=True)
out["index_entries"] = len(index)
out["retries_after_403"] = RETRIES
scoutlib.write(__file__, out)
