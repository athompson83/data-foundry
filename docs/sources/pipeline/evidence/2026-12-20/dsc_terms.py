"""dsc-fda-drug-safety-communications, round 44 (2026-12-20): read the FDA website policies page live and check each
quoted sentence verbatim (section "Linking to or Copying Information on the FDA Website").

Stdlib only (scoutlib/termslib). Run: cd docs/sources/pipeline/evidence/2026-12-20 && SCOUT_CACHE=... python3 dsc_terms.py
"""
import scoutlib, termslib

PAGES = {
    "dsc_fda_website_policies.html": ("https://www.fda.gov/about-fda/about-website/website-policies", [
        "Unless otherwise noted, the contents of the FDA website (www.fda.gov) — both text and graphics — are not copyrighted.",
        "They are in the public domain and may be republished, reprinted and otherwise used freely by anyone without the need to obtain permission from FDA.",
        "Credit to the U.S. Food and Drug Administration as the source is appreciated but not required.",
        "People are also free to link to any URL on FDA's site.",
        "If a person, nonetheless, decides to copy content or images, FDA strongly recommends that the copied item lists the date that the material was copied and provides a link back to its source on the FDA website.",
        "Providing consumers or health professionals with advice that is not fully up to date can lead to serious public health consequences.",
        "Reference in any referred (linked) website to commercial products, services, manufacturers, or companies does not constitute an endorsement by the U.S. government, the Department of Health and Human Services, or FDA.",
    ], ("public domain", "copyright", "republish", "link back", "credit")),
}
out = {"pages": {}}
for name, (url, quotes, keys) in PAGES.items():
    out["pages"][name] = termslib.check(name, url, quotes, keys)
out["all_quotes_verbatim"] = all(all(p.get("quotes", {}).values()) and p.get("http_status") == 200 for p in out["pages"].values())
scoutlib.write(__file__, out)
