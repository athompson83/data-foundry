"""Round 40 (2026-12-06) capture check: Health Canada index rows that carry a consumer-product category but sit
under an organisation other than 'Consumer product safety', so the LIVE sync's organisation filter does not ingest
them. Writes hc_scope_measure.json next to itself. Stdlib only; one request."""
import collections, json, sys, time
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from scoutlib import get, write

URL = "https://recalls-rappels.canada.ca/sites/default/files/opendata-donneesouvertes/HCRSAMOpenData.json?t=" + str(int(time.time()))
rows = json.loads(get("HCRSAMOpenData.json", URL).decode("utf-8-sig"))
cp_org = "Consumer product safety"
cp_cats = {r.get("Category") for r in rows if r.get("Organization") == cp_org}
food_health = ("Food", "Natural health products", "Other", "Specialized products - Natural health products", "Specialized products")
outside = [r for r in rows if r.get("Organization") != cp_org and r.get("Category") in cp_cats and r.get("Category") not in food_health]
by = collections.Counter((r["Organization"], r["Category"]) for r in outside)
write(__file__, {
    "run_date": "2026-12-06",
    "index_rows": len(rows),
    "consumer_org_rows": sum(1 for r in rows if r.get("Organization") == cp_org),
    "consumer_categories": len(cp_cats),
    "outside_rows_consumer_category_excluding_food_health_other": len(outside),
    "outside_by_org_and_category": [[o, c, n] for (o, c), n in by.most_common()],
    "outside_newest_last_updated": max(r["Last updated"] for r in outside),
    "outside_oldest_last_updated": min(r["Last updated"] for r in outside),
    "outside_nids": sorted(r["NID"] for r in outside),
})
