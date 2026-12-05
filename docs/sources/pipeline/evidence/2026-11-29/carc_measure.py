#!/usr/bin/env python3
"""Round 36 (2026-11-29): carcinogen listings. The substance profiles of the NTP Report on Carcinogens
(15th edition) against the EPA IRIS assessment list, on the CAS number each side prints.

Needs `pdftotext` (poppler) to read the profile PDFs; everything else is stdlib. Writes carc_measure.json.
"""
import collections, html, os, random, re, subprocess, tempfile
import scoutlib as s
from termslib import check

out = {"run_date": "2026-11-29"}
CAS = r"\b(\d{2,7}-\d\d-\d)\b"


def pdf_text(body):
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        f.write(body)
    try:
        return subprocess.run(["pdftotext", f.name, "-"], capture_output=True, text=True).stdout
    finally:
        os.unlink(f.name)

home = s.get("roc_home.html", "https://ntp.niehs.nih.gov/whatwestudy/assessments/cancer/roc").decode("utf-8", "replace")
links = sorted(set(re.findall(r'href="(/sites/default/files/ntp/roc/content/profiles/[^"]+\.pdf)"', home)))
listed = pdf_text(s.get("roc_listed.pdf", "https://ntp.niehs.nih.gov/sites/default/files/ntp/roc/content/listed_substances_508.pdf"))
known = listed[listed.find("Known To Be Human Carcinogens"):listed.find("Reasonably Anticipated To Be Human Carcinogens")]
rahc = listed[listed.find("Reasonably Anticipated To Be Human Carcinogens"):]
entries = lambda t: [ln.strip() for ln in t.split("\n")[1:] if ln.strip() and "(see " not in ln and not ln.startswith(("Report on", "Substances Listed", "Bold entries", "For Table"))]
out["roc_listed_substances_pdf"] = {"characters": len(listed), "lines_under_known": len(entries(known)), "lines_under_reasonably_anticipated": len(entries(rahc)),
    "cross_reference_lines": listed.count("(see ")}
prof = {}
failed = []
for link in links:
    slug = link.rsplit("/", 1)[1][:-4]
    body, err = s.try_get(f"roc_profile_{slug}.pdf", "https://ntp.niehs.nih.gov" + link, timeout=120)
    if err:
        failed.append((slug, err))
        continue
    t = pdf_text(body)
    headz = t[:1500]
    title = next((ln.strip() for ln in t.split("\n")[2:12] if ln.strip() and not ln.startswith(("Report on", "For Table"))), "")
    prof[slug] = {"title": title, "chars": len(t), "cas_head": sorted(set(re.findall(r"CAS No\.?\s*" + CAS, headz))), "cas_all": sorted(set(re.findall(r"CAS No\.?\s*" + CAS, t))),
        "no_cas_statement": bool(re.search(r"No separate CAS|CAS No\.: none|No CAS", headz)),
        "known": bool(re.search(r"Known to be (a )?human carcinogens?", headz)), "rahc": bool(re.search(r"Reasonably anticipated to be (a )?human carcinogens?", headz)),
        "first_listed": (re.search(r"First listed in the ([A-Za-z-]+) (?:Annual )?Report on Carcinogens \((\d{4})\)", headz) or [None, None, None])[2],
        "has_sections": {k: (k in t) for k in ("Carcinogenicity", "Properties", "Use", "Production", "Exposure", "Regulations")}}
allcas = {c for p in prof.values() for c in p["cas_all"]}
out["roc_profiles"] = {"profile_links_on_the_page": len(links), "profiles_read": len(prof), "failed": failed, "characters": sum(p["chars"] for p in prof.values()),
    "median_characters": sorted(p["chars"] for p in prof.values())[len(prof) // 2], "stating_a_cas_number_in_the_heading": sum(1 for p in prof.values() if p["cas_head"]),
    "stating_a_cas_number_anywhere": sum(1 for p in prof.values() if p["cas_all"]), "distinct_cas_numbers": len(allcas),
    "heading_says_known": sum(1 for p in prof.values() if p["known"]), "heading_says_reasonably_anticipated": sum(1 for p in prof.values() if p["rahc"]),
    "with_first_listed_year": sum(1 for p in prof.values() if p["first_listed"]),
    "with_every_standard_section": sum(1 for p in prof.values() if all(p["has_sections"].values()))}
iris_html = s.get("iris_atoz.html", "https://iris.epa.gov/AtoZ/?list_type=alpha").decode("utf-8", "replace")
cell = lambda c: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip()
iris = []
for num, row in re.findall(r'<tr>\s*<th scope="row">(\d+)</th>(.*?)</tr>', iris_html, flags=re.S):
    c = [cell(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", row, flags=re.S)]
    sid = re.search(r"substance_nmbr=(\d+)", row)
    iris.append({"name": c[0], "cas": c[1], "revised": c[2][:8], "tumor_site": c[9], "rfd": c[5], "rfc": c[7], "archived": c[11], "substance_nmbr": sid and sid.group(1)})
icas = collections.defaultdict(list)
for r in iris:
    if re.fullmatch(CAS[2:-2], r["cas"]):
        icas[r["cas"]].append(r)
out["iris"] = {"rows": len(iris), "with_a_cas_number": sum(len(v) for v in icas.values()), "distinct_cas_numbers": len(icas), "cas_values_not_a_cas_number": collections.Counter(r["cas"] for r in iris if r["cas"] not in icas).most_common(4),
    "with_a_tumor_site": sum(1 for r in iris if r["tumor_site"] not in ("", "None")), "with_an_oral_reference_dose": sum(1 for r in iris if r["rfd"]), "with_an_inhalation_reference_concentration": sum(1 for r in iris if r["rfc"]),
    "archived": sum(1 for r in iris if r["archived"]), "newest_revision": max(r["revised"] for r in iris if r["revised"].isdigit())}
pairs = [(slug, c) for slug, p in prof.items() for c in p["cas_all"]]
hit = [(slug, c) for slug, c in pairs if c in icas]
out["join_cas_number"] = {"roc_cas_citations": len(pairs), "found_in_iris": len(hit), "distinct_roc_cas_numbers": len(allcas), "distinct_found_in_iris": len({c for _, c in hit}),
    "roc_profiles_with_at_least_one_iris_match": len({sl for sl, _ in hit}), "matched_iris_rows_with_a_tumor_site": sum(1 for _, c in set(hit) for r in icas[c] if r["tumor_site"] not in ("", "None")),
    "iris_cas_numbers_not_in_any_roc_profile": len(set(icas) - allcas)}
random.seed(20261129)
out["handcheck_sample"] = [{"roc_profile": slug, "roc_title": prof[slug]["title"], "cas_number": c, "iris_name": icas[c][0]["name"], "iris_tumor_site": icas[c][0]["tumor_site"]}
    for slug, c in random.sample(sorted(set(hit)), 20)]
out["prop65"] = {"list_page_http_status": s.status("https://oehha.ca.gov/proposition-65/proposition-65-list")}
b, err = s.try_get("prop65_list_page.html", "https://oehha.ca.gov/proposition-65/proposition-65-list")
out["prop65"]["body_bytes"] = b and len(b)
out["prop65"]["body_is_a_bot_challenge"] = bool(b and b"_Incapsula_Resource" in b)
b, err = s.try_get("iarc_list.html", "https://monographs.iarc.who.int/list-of-classifications")
out["iarc"] = {"list_page_bytes": b and len(b), "table_rows_in_the_page": (b or b"").count(b"<tr"), "note": "the page loads its table from a script; no data file was read"}
out["terms"] = {
    "ntp": check("terms_ntp.html", "https://ntp.niehs.nih.gov/about/policies", [], ("public domain", "copyright", "reproduc", "permission")),
    "nih": check("terms_nih.html", "https://www.nih.gov/web-policies-notices", [], ("public domain", "copyright", "reproduc", "permission")),
    "epa": check("terms_epa.html", "https://www.epa.gov/web-policies-and-procedures/epa-disclaimers", [], ("Commercial use", "public domain", "copyright")),
    "iarc": check("terms_iarc.html", "https://www.iarc.who.int/terms-of-use/", [], ("commercial", "reproduc", "permission", "licen")),
}
s.write(__file__, out)
