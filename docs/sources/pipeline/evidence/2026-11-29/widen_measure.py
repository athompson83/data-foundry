#!/usr/bin/env python3
"""Round 36 (2026-11-29): widening. The Medsafe Online Recalls Database (New Zealand) as a member of
food-and-health-recalls-global, with a review-only link to the openFDA device recall records.

Reads the two search result lists for 2026 (devices, medicines), 20 seeded device detail pages, and for each of
those one openFDA device-recall query by manufacturer for the same year. Writes widen_measure.json. Stdlib only.
"""
import collections, html, json, random, re, urllib.parse
import scoutlib as s
from termslib import check, visible

URL = "https://www.medsafe.govt.nz/hot/Recalls/RecallSearch.asp"
out = {"run_date": "2026-11-29"}


def search(kind):
    # The form reads the first date month-first: "01/11/2026" is taken as 11 January 2026 (the page echoes
    # "between 11/1/2026 and 29/11/2026"), so the window is 2026-01-11 to 2026-11-29.
    body = s.post(f"medsafe_search_{kind.lower()}.html", URL, {"optType": kind, "txtName": "", "Ingredients": "", "txtDateFrom": "01/11/2026", "txtDateTo": "29/11/2026", "cmdSearch": "Search"}).decode("utf-8", "replace")
    part = body[body.find('id="results"'):]
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", part, flags=re.S):
        tds = [visible(td) for td in re.findall(r"<td[^>]*>(.*?)</td>", tr, flags=re.S)]
        link = re.search(r"RecallDetail\.asp\?ID=(\d+)", tr)
        if link and len(tds) >= 3:
            rows.append({"id": link.group(1), "date": tds[0], "brand": tds[1], "action": tds[2]})
    echo = re.search(r"Commencement date between ([^<|]+?)\s*<", part)
    stated = re.search(r"Number of product recall actions:\s*(\d+)", visible(part[:3000]))
    return rows, (echo.group(1).strip() if echo else None), (stated and int(stated.group(1)))

dev, echo, n_dev = search("Device")
med, _, n_med = search("Medicine")
iso = lambda d: "-".join(p.zfill(2) for p in reversed(d.split("/")))
out["medsafe_search"] = {"window_echoed_by_the_page": echo, "device_actions_stated": n_dev, "device_rows_parsed": len(dev), "medicine_actions_stated": n_med, "medicine_rows_parsed": len(med),
    "device_dates": [min(iso(r["date"]) for r in dev), max(iso(r["date"]) for r in dev)], "medicine_dates": [min(iso(r["date"]) for r in med), max(iso(r["date"]) for r in med)] if med else None,
    "device_by_action": dict(collections.Counter(r["action"] for r in dev).most_common()), "medicine_by_action": dict(collections.Counter(r["action"] for r in med).most_common()),
    "distinct_detail_ids": len({r["id"] for r in dev + med})}
random.seed(20261129)
sample = random.sample(dev, 20)
details, labels = [], collections.Counter()
chars = 0
for r in sample:
    page = s.get(f"medsafe_detail_{r['id']}.html", f"https://www.medsafe.govt.nz/hot/Recalls/RecallDetail.asp?ID={r['id']}").decode("utf-8", "replace")
    fields = {}
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", page, flags=re.S):
        cells = [visible(c) for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr, flags=re.S)]
        if len(cells) == 2 and cells[0]:
            fields[cells[0].rstrip(":")] = cells[1]
    for k, v in fields.items():
        if v:
            labels[k] += 1
    chars += sum(len(v) for v in fields.values())
    details.append({"id": r["id"], "date": r["date"], "brand": r["brand"], "action": r["action"], "fields": fields})
out["medsafe_detail_pages"] = {"read": len(details), "field_labels_with_a_value": dict(labels.most_common()), "characters_in_fields": chars}


def fda(firm):
    word = re.sub(r"[^A-Za-z0-9 ]", " ", firm).split()
    if not word:
        return None, []
    q = f'recalling_firm:"{word[0]}" AND event_date_initiated:[2026-01-01 TO 2026-11-29]'
    body, err = s.try_get(f"openfda_device_recall_{word[0].lower()}.json", "https://api.fda.gov/device/recall.json?limit=25&search=" + urllib.parse.quote(q))
    if err:
        return err, []
    j = json.loads(body)
    return j["meta"]["results"]["total"], [{"firm": x.get("recalling_firm"), "product": (x.get("product_description") or "")[:160], "res": x.get("product_res_number"), "initiated": x.get("event_date_initiated")} for x in j["results"]]

pairs = []
for d in details:
    firm = next((d["fields"][k] for k in d["fields"] if re.search(r"Manufacturer", k, re.I) and d["fields"][k]), "")
    total, hits = fda(firm)
    pairs.append({"medsafe_id": d["id"], "medsafe_date": d["date"], "medsafe_brand": d["brand"], "medsafe_action": d["action"], "medsafe_manufacturer": firm,
        "medsafe_reference": next((d["fields"][k] for k in d["fields"] if re.search(r"Reference|Recall number|Recall Ref", k, re.I)), ""),
        "openfda_recalls_of_a_firm_with_the_same_first_word_in_2026": total, "openfda_candidates": hits[:25]})
out["candidate_link_to_openfda_device_recalls"] = {"device_actions_sampled": len(pairs), "with_a_manufacturer_on_the_detail_page": sum(1 for p in pairs if p["medsafe_manufacturer"]),
    "with_at_least_one_openfda_recall_by_a_like_named_firm_in_2026": sum(1 for p in pairs if isinstance(p["openfda_recalls_of_a_firm_with_the_same_first_word_in_2026"], int) and p["openfda_recalls_of_a_firm_with_the_same_first_word_in_2026"] > 0)}
out["handcheck_sample"] = pairs
out["terms"] = {
    "medsafe_copyright": check("terms_medsafe.html", "https://www.medsafe.govt.nz/other/copyright.asp", [], ("copyright", "reproduc", "permission", "licen", "Creative Commons")),
    "medsafe_recalls_home": check("terms_medsafe_recalls.html", "https://www.medsafe.govt.nz/hot/ProductRecallInformation/ProductRecallHome.asp", [], ("database", "updated", "1 July 2012")),
}
s.write(__file__, out)
