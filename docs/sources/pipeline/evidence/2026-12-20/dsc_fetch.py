"""dsc-fda-drug-safety-communications, round 44 (2026-12-20): acquire every FDA Drug Safety Communication page.

Acquisition only (stdlib, scoutlib: declared User-Agent, one request at a time, 0.5 s pause plus 1 s here).
The listing is the table on https://www.fda.gov/drugs/drug-safety-and-availability/drug-safety-communications
(columns Date, Title; one row per communication, newest first). Every row is taken (a census, not a sample) and
each linked page is saved unchanged as <DSC_INPUTS>/pages/<slug>.html, with the listing as index.html and the
row metadata (date, title, url, path, bytes, sha256) as index.json. The assessment (dsc_assess.py) is replayed
from that directory.

Older communications: the index links "archived versions of Drug Safety Communications published before 2020"
on web.archive.org only. FDA's sitemap (https://www.fda.gov/sitemap.xml, 45 pages) is read to check whether any
communication page exists on www.fda.gov that the index omits; the sitemap's /drugs/drug-safety-communications/
URLs that are not in the index are recorded (they are Spanish and Chinese translations and two unrelated pages).
Run: cd docs/sources/pipeline/evidence/2026-12-20 && SCOUT_CACHE=... DSC_INPUTS=... python3 dsc_fetch.py
"""
import collections, hashlib, html, json, os, re, time, urllib.error

import scoutlib

OUT = os.environ["DSC_INPUTS"]
os.makedirs(os.path.join(OUT, "pages"), exist_ok=True)
BASE = "https://www.fda.gov"
INDEX = BASE + "/drugs/drug-safety-and-availability/drug-safety-communications"

out = {"listing": INDEX}
raw = scoutlib.get("dsc_index.html", INDEX)
open(os.path.join(OUT, "index.html"), "wb").write(raw)
page = raw.decode("utf-8")
table = page[page.index("<tbody>"):page.index("</tbody>")]
rows = []
for date, cell in re.findall(r"<tr>\s*<td>\s*([^<]*?)\s*</td>\s*<td>(.*?)</td>\s*</tr>", table, re.S):
    m = re.search(r'href="([^"]+)"[^>]*>(.*?)</a>', cell, re.S)
    href = m.group(1)
    url = href if href.startswith("http") else BASE + href
    title = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", m.group(2)))).strip()
    mo, d, y = (int(x) for x in date.strip().split("-"))
    if y < 100:  # one row is written with a two-digit year ("9-1-21")
        y += 2000
    rows.append({"date": f"{y:04d}-{mo:02d}-{d:02d}", "index_date_text": date.strip(), "title": title, "url": url})
out["index_rows"] = len(rows)
out["index_hosts_and_paths"] = dict(collections.Counter(r["url"].rsplit("/", 1)[0] for r in rows))
out["archive_links_on_index"] = sorted(set(u for u in re.findall(r'href="([^"]+)"', page) if "web.archive.org" in u or "archive-it" in u))

# Sitemap cross-check: communication pages on www.fda.gov that the index does not list.
smi = scoutlib.get("dsc_sitemap.xml", BASE + "/sitemap.xml").decode()
locs = []
for i, loc in enumerate(re.findall(r"<loc>([^<]+)</loc>", smi), 1):
    locs += re.findall(r"<loc>([^<]+)</loc>", scoutlib.get(f"dsc_sitemap_{i}.xml", loc).decode())
    time.sleep(1)
listed = {r["url"] for r in rows}
in_section = sorted(u for u in locs if "/drugs/drug-safety-communications/" in u)
out["sitemap"] = {"pages": len(re.findall(r"<loc>", smi)), "urls": len(locs),
                  "drug_safety_communications_section_urls": len(in_section),
                  "section_urls_listed_on_index": sum(u in listed for u in in_section),
                  "section_urls_not_on_index": [u for u in in_section if u not in listed],
                  "index_urls_not_in_sitemap": sorted(listed - set(locs))}

index, failures = [], []
for r in rows:
    slug = r["url"].rstrip("/").rsplit("/", 1)[1]
    try:
        body = scoutlib.get(f"dsc_page_{hashlib.sha1(r['url'].encode()).hexdigest()[:12]}.html", r["url"], timeout=90)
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
out["date_range"] = [index[0]["date"], index[-1]["date"]] if index else None
out["bytes_total"] = sum(r["bytes"] for r in index)
scoutlib.write(__file__, out)
