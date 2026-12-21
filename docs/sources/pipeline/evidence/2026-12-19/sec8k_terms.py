"""sec-8k-events, round 43 (2026-12-19): read the SEC terms pages live and check each quoted sentence verbatim.

Stdlib only (scoutlib/termslib). https://www.sec.gov/os/accessing-edgar-data redirects (HTTP 301) to
https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data, which is fetched directly.
Run: cd docs/sources/pipeline/evidence/2026-12-19 && SCOUT_CACHE=... python3 sec8k_terms.py
"""
import scoutlib, termslib

PAGES = {
    "sec_privacy_information.html": ("https://www.sec.gov/about/privacy-information", [
        "Information presented on sec.gov is considered public information and may be copied or further distributed by users of the web site without the SEC’s permission.",
        "Please consider appropriate citation to the SEC as the source.",
        "Please do not use the SEC seal or any of the other logos or artwork from this site.",
        "In addition, please be advised that “SEC,” the EDGAR logo, and the names EDGAR, EDGARLink, and EDGARLink Online are the SEC's registered trademarks.",
        "Current guidelines limit users to a total of no more than 10 requests per second, regardless of the number of machines used to submit requests.",
    ], ("public information", "trademark", "requests per second", "seal")),
    "sec_accessing_edgar_data.html": ("https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data", [
        "Anyone can access and download this information for free or query it through a variety of EDGAR public searches",
        "Current max request rate: 10 requests/second.",
        "Please declare your user agent in request headers",
        "Download only what you need and please moderate requests to minimize server load.",
    ], ("user agent", "request rate", "free")),
}
out = {"pages": {}}
for name, (url, quotes, keys) in PAGES.items():
    out["pages"][name] = termslib.check(name, url, quotes, keys)
out["os_accessing_edgar_data_status_after_redirect"] = scoutlib.status("https://www.sec.gov/os/accessing-edgar-data")
scoutlib.write(__file__, out)
