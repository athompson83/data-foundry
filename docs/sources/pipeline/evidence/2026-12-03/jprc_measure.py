#!/usr/bin/env python3
"""Round 38 (2026-12-03): Japan Consumer Affairs Agency recall information site (recall.caa.go.jp) as a member of
home-product-recalls-global, and a candidate join to CPSC.

Reads every listing page of categories 2 (household appliances), 3 (home goods) and 4 (stationery, toys and leisure)
at 60 rows a page (the site's own paging form: viewCountdden=60, pagingHidden is 0-based), then proposes CPSC counterparts: a Latin-script brand or firm token
of 4 or more letters in the Japanese notice title that also appears in a CPSC recall title, with the CPSC recall dated
within 120 days of the Japanese listing date. Proposals are candidates (names only), hand-checked in
jprc_handcheck.json. Writes jprc_measure.json. Stdlib only.
"""
import collections, datetime, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as s
from termslib import visible

out = {"run_date": "2026-12-03"}
URL = "https://www.recall.caa.go.jp/result/index.php"
ROW = re.compile(r'detail\.php\?rcl=(\d{11})[^"]*"[^>]*>(.*?)</a>.*?result_list_post_date">(\d{4}/\d{2}/\d{2})</span>.*?result_list_start_date">(\d{4}/\d{2}/\d{2})?', re.S)
rows = {}
pages = collections.Counter()
for cat in (2, 3, 4):
    page = 1
    while True:
        body = s.post(f"jprc_cat{cat}_p{page}.html", URL, {"screenkbn": "01", "category": str(cat), "viewCount": "60", "viewCountdden": "60", "portarorder": "2", "actionorder": "0", "pagingHidden": str(page - 1)}).decode("utf-8", "replace")
        found = 0
        for rid, title, listed, start in ROW.findall(body):
            t = visible(title)
            if not t:
                continue
            found += 1
            rows.setdefault(rid, {"id": rid, "category": cat, "title": t, "listed": listed.replace("/", "-"), "start": (start or "").replace("/", "-")})
        pages[cat] += 1
        total = re.search(r"(\d[\d,]*)件中", visible(body))
        if not found or page * 60 >= int(total.group(1).replace(",", "")) or page >= 40:
            break
        page += 1
listed = sorted(r["listed"] for r in rows.values())
out["jp"] = {"pages_read": dict(pages), "notices": len(rows), "by_category": dict(collections.Counter(r["category"] for r in rows.values())),
             "oldest_listed": listed[0] if listed else None, "newest_listed": listed[-1] if listed else None,
             "listed_since_2026_11_01": sum(1 for d in listed if d >= "2026-11-01"),
             "titles_with_latin_token": sum(1 for r in rows.values() if re.search(r"[A-Za-z]{4,}", r["title"]))}

cpsc = json.loads(s.get("cpsc_full.json", "https://www.saferproducts.gov/RestWebServices/Recall?format=json"))
STOP = {"with", "from", "recall", "recalls", "recalled", "brand", "branded", "japan", "corporation", "company", "limited", "inc", "ltd", "co",
        "type", "model", "series", "the", "and", "for", "new", "mini", "plus", "smart", "home", "japanese", "free", "made", "usb", "led",
        "pro", "max", "air", "power", "light", "baby", "kids", "pack", "set", "edition", "version", "black", "white"}
index = collections.defaultdict(list)
for r in cpsc:
    title = (r.get("Title") or "")
    for tok in set(re.findall(r"[A-Za-z][A-Za-z'&-]{3,}", title)):
        if tok.lower() not in STOP:
            index[tok.lower()].append(r)
proposals = []
for r in sorted(rows.values(), key=lambda x: x["id"]):
    d0 = datetime.date.fromisoformat(r["listed"])
    for tok in sorted(set(re.findall(r"[A-Za-z][A-Za-z'&-]{3,}", r["title"]))):
        if tok.lower() in STOP:
            continue
        for c in index.get(tok.lower(), []):
            cd = (c.get("RecallDate") or "")[:10]
            if cd and abs((datetime.date.fromisoformat(cd) - d0).days) <= 120:
                proposals.append({"jp_id": r["id"], "jp_listed": r["listed"], "jp_title": r["title"], "token": tok,
                                  "cpsc_recall_number": c["RecallNumber"], "cpsc_date": cd, "cpsc_title": c.get("Title")})
out["candidate_join"] = {"rule": "Latin-script token (>=4 letters, stop-list removed) shared by the JP title and a CPSC title; CPSC date within 120 days",
                         "proposals": len(proposals), "jp_notices_with_a_proposal": len({p["jp_id"] for p in proposals}),
                         "cpsc_recalls_proposed": len({p["cpsc_recall_number"] for p in proposals})}
out["proposals"] = proposals
s.write(__file__, out)
