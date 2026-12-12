#!/usr/bin/env python3
"""Round 38 (2026-12-03): capture check of the North American consumer-product recalls composite.

Reads the full CPSC Recall API list and the Health Canada open-data index (cache-busted), and measures how CPSC
Inconjunctions citations of a Health Canada notice resolve against the index, before and after the link-parser fix in
packages/product-recall-structuring/src/links.ts (innermost URL; the rsams.prod.cloud.openplus.ca platform host).
Also screens Japan's Consumer Affairs Agency recall site (recall.caa.go.jp) as a further member. Writes
widen_measure.json. Stdlib only.
"""
import collections, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as s
from termslib import check, visible

out = {"run_date": "2026-12-03"}
cpsc = json.loads(s.get("cpsc_full.json", "https://www.saferproducts.gov/RestWebServices/Recall?format=json"))
hc = json.loads(s.get("hc_index.json", "https://recalls-rappels.canada.ca/sites/default/files/opendata-donneesouvertes/HCRSAMOpenData.json?scout=20261203").decode("utf-8-sig"))

OLD = re.compile(r"^(?:https?://)?(?:www\.)?recalls-rappels\.canada\.ca/(en/alert-recall|fr/avis-rappel)/([^?#\s]+?)/?(?:[?#].*)?$", re.I)
NEW = re.compile(r"^(?:https?://)?(?:www\.)?(?:recalls-rappels\.canada\.ca|rsams\.prod\.cloud\.openplus\.ca)/(en/alert-recall|fr/avis-rappel)/([^?#\s]+?)/?(?:[?#].*)?$", re.I)


def innermost(u):
    u = u.strip()
    starts = [m.start() for m in re.finditer(r"https?://", u, re.I)]
    return u[starts[-1]:] if starts and starts[-1] > 0 else u


def canon(u, new):
    m = (NEW if new else OLD).match(innermost(u) if new else u.strip())
    return f"https://recalls-rappels.canada.ca/{m.group(1).lower()}/{m.group(2).lower()}" if m else None


idx = {}
for r in hc:
    c = canon(r.get("URL") or "", True)
    if c:
        idx.setdefault(c, r)
res = {}
for label, new in (("before_fix", False), ("after_fix", True)):
    cited, resolved, consumer, other_org, mislabelled_tc, recalls = 0, 0, 0, collections.Counter(), 0, set()
    for r in cpsc:
        for i in r.get("Inconjunctions") or []:
            u = i.get("URL") or ""
            c = canon(u, new)
            if not c:
                continue
            if "tc.gc.ca" in c:
                mislabelled_tc += 1
                continue
            cited += 1
            hit = idx.get(c)
            if hit:
                resolved += 1
                recalls.add(r["RecallID"])
                if hit["Organization"] == "Consumer product safety":
                    consumer += 1
                else:
                    other_org[hit["Organization"]] += 1
    res[label] = {"hc_citations": cited, "resolved_in_index": resolved, "resolved_consumer_product": consumer,
                  "resolved_other_organisation": dict(other_org), "cpsc_recalls_linked": len(recalls),
                  "tc_urls_read_as_hc_notice": mislabelled_tc}
out["cpsc_to_hc_current_host"] = res
gained = []
for r in cpsc:
    for i in r.get("Inconjunctions") or []:
        u = i.get("URL") or ""
        if canon(u, True) in idx and canon(u, False) not in idx:
            gained.append({"cpsc_recall_number": r["RecallNumber"], "cpsc_recall_date": (r.get("RecallDate") or "")[:10],
                           "hc_nid": idx[canon(u, True)]["NID"], "hc_last_updated": idx[canon(u, True)]["Last updated"],
                           "hc_organisation": idx[canon(u, True)]["Organization"]})
out["links_gained"] = gained
out["cpsc_rows"] = len(cpsc)
out["hc_rows"] = len(hc)

# Japan, Consumer Affairs Agency recall information site
home = s.get("jp_home.html", "https://www.recall.caa.go.jp/").decode("utf-8", "replace")
ids = sorted({int(x) for x in re.findall(r"rcl=(\d{11})", home)})
cats = {}
for c in range(1, 11):
    t = visible(s.get(f"jp_cat_{c}.html", f"https://www.recall.caa.go.jp/result/index.php?screenkbn=01&category={c}").decode("utf-8", "replace"))
    m = re.search(r"(\d[\d,]*)件中", t)
    cats[c] = int(m.group(1).replace(",", "")) if m else None
detail = visible(s.get("jp_detail_36234.html", "https://www.recall.caa.go.jp/result/detail.php?rcl=00000036234&screenkbn=06").decode("utf-8", "replace"))
out["jp_caa_recall_site"] = {
    "newest_ids_on_home_page": ids[-5:], "max_id": ids[-1] if ids else None,
    "listing_count_by_category_1_to_10": cats,
    "detail_labels_present": [k for k in ("商品名", "連絡先", "対応方法", "対応開始日", "対象の特定情報", "参照情報", "備考", "管理番号") if k in detail],
    "footer_all_rights_reserved": "All Rights Reserved" in detail,
}
out["jp_terms"] = check("jp_caa_policy.html", "https://www.caa.go.jp/policy/",
                        [], keywords=("利用", "著作権", "政府標準利用規約", "クリエイティブ", "CC BY"))
s.write(__file__, out)
