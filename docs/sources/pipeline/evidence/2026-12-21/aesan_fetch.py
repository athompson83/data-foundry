"""widen2-es-aesan-food-alerts, round 45 (2026-12-21): acquire every AESAN food alert page.

Acquisition only (stdlib, scoutlib: declared User-Agent, one request at a time, 0.5 s pause plus 1 s here).
The listing is the alert search page https://www.aesan.gob.es/alertas/buscador-alertas?itemsPage=2000, which returns
every published alert as one card (path, title, alert-type icon, date) in a single GET. Every card is taken (a census,
not a sample) and each alert page is saved unchanged as <AESAN_INPUTS>/pages/<slug>.html, with the listing as
index.html and the card metadata (path, url, date, title, type, bytes, sha256) as index.json. The assessment
(aesan_assess.py) is replayed from that directory.

Cross-check: the site's sitemap (https://www.aesan.gob.es/sitemap.xml) is read and its /alertas/<yyyy>_<n> URLs are
compared with the listing. Older alert paths (2024 and earlier) are probed for their HTTP status only.
Run: cd docs/sources/pipeline/evidence/2026-12-21 && SCOUT_CACHE=... AESAN_INPUTS=... python3 aesan_fetch.py
"""
import collections, hashlib, html, json, os, re, time, urllib.error

import scoutlib

OUT = os.environ["AESAN_INPUTS"]
os.makedirs(os.path.join(OUT, "pages"), exist_ok=True)
BASE = "https://www.aesan.gob.es"
LISTING = BASE + "/alertas/buscador-alertas?itemsPage=2000"
MES = {m: i + 1 for i, m in enumerate("enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split())}
ICON = {"error_outline": "general population", "cookie": "allergy or intolerance", "pill": "food supplements"}

out = {"listing": LISTING}
raw = scoutlib.get("aesan_listing.html", LISTING)
open(os.path.join(OUT, "index.html"), "wb").write(raw)
page = raw.decode("utf-8", "replace")
cards = re.findall(r'<a class="seeMoreCard[^"]*" href="(/alertas/[^"]+)" title="([^"]*)">\s*<div class="seeMoreCard-heading">\s*'
                   r'<div[^>]*>\s*([a-z_]+)\s*</div>\s*<span class="seeMoreCard-heading__value">(\d{1,2}) (\w+) (\d{4})</span>', page)
rows = []
for path, title, icon, d, m, y in cards:
    rows.append({"path_on_site": path, "url": BASE + path, "title": html.unescape(title).strip(), "icon": icon,
                 "type": ICON.get(icon, icon), "date": f"{int(y):04d}-{MES[m.lower()]:02d}-{int(d):02d}"})
out["listing_cards"] = len(rows)
out["listing_distinct_paths"] = len({r["url"] for r in rows})
out["listing_card_anchors_total"] = len(re.findall(r'<a class="seeMoreCard', page))

smx = scoutlib.get("aesan_sitemap.xml", BASE + "/sitemap.xml").decode("utf-8", "replace")
locs = re.findall(r"<loc>([^<]*)</loc>", smx)
alert_locs = sorted({l.strip() for l in locs if re.search(r"/alertas/\d{4}_[^/?#]+$", l.strip())})
listed = {r["url"] for r in rows}
out["sitemap"] = {"urls": len(locs), "alert_page_urls": len(alert_locs),
                  "alert_urls_not_in_listing": [u for u in alert_locs if u not in listed],
                  "listing_urls_not_in_sitemap": sorted(listed - set(alert_locs))}
out["older_alert_path_status"] = {u: scoutlib.status(u) for u in (BASE + "/alertas/2024_93", BASE + "/alertas/2024_01")}

index, failures, seen = [], [], set()
for r in rows:
    if r["url"] in seen:
        continue
    seen.add(r["url"])
    slug = r["url"].rstrip("/").rsplit("/", 1)[1]
    try:
        body = scoutlib.get(f"aesan_page_{slug}.html", r["url"], timeout=90)
    except urllib.error.HTTPError as e:
        failures.append({"url": r["url"], "status": e.code})
        continue
    time.sleep(1)
    path = f"pages/{slug}.html"
    open(os.path.join(OUT, path), "wb").write(body)
    r.update(path=path, bytes=len(body), sha256=hashlib.sha256(body).hexdigest())
    index.append(r)
index.sort(key=lambda r: (r["date"], r["url"]))
json.dump(index, open(os.path.join(OUT, "index.json"), "w"), indent=1, sort_keys=True, ensure_ascii=False)
out["pages_fetched"] = len(index)
out["fetch_failures"] = failures
out["by_year"] = dict(sorted(collections.Counter(r["date"][:4] for r in index).items()))
out["by_type"] = dict(sorted(collections.Counter(r["type"] for r in index).items()))
out["date_range"] = [index[0]["date"], index[-1]["date"]] if index else None
out["bytes_total"] = sum(r["bytes"] for r in index)
scoutlib.write(__file__, out)
