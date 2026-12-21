"""Round 45 (2026-12-21) scout: drinking-water-quality-standards (prefix dwqs). Stdlib only (plus the system
`pdftotext` for the California PDF when present).

Entity: one regulatory or guideline limit for one parameter in drinking water in one jurisdiction (parameter with CAS
number where it has one, limit value and unit, limit type, jurisdiction, legal instrument, effective date, notes).

Members measured live:
  1. US 40 CFR part 141 through the eCFR versioner API (MCLs, MCLGs, MRDLs, action levels; CAS numbers for organics).
  2. US EPA National Primary Drinking Water Regulations table (epa.gov HTML with health-effect and source prose).
  3. EU Directive (EU) 2020/2184 Annex I (Publications Office Cellar XHTML; EUR-Lex is not used).
  4. UK Water Supply (Water Quality) Regulations 2016 (SI 2016/614) Schedule 1 (legislation.gov.uk CLML XML).
  5. Ireland European Union (Drinking Water) Regulations 2023 (SI 99/2023) Schedule (irishstatutebook.ie).
  6. Health Canada Guidelines for Canadian Drinking Water Quality summary table (canada.ca HTML, listed as a resource of
     an open.canada.ca record under the Open Government Licence - Canada) and one technical document for CAS evidence.
  7. Minnesota Department of Health human-health-based water guidance table (HRL/HBV/RAA with CAS numbers).
  8. California State Water Board MCLs, DLRs and PHGs PDF (22 CCR, with effective dates and US EPA comparison columns).
  9. Germany Trinkwasserverordnung 2023 Anlagen 1-3 (gesetze-im-internet.de HTML; the host resets some connections, so
     an Anlage that fails is recorded with its error).
Status-checked only (parked): NHMRC Australian Drinking Water Guidelines, New Zealand drinking water standards
regulations (legislation.govt.nz), WHO GDWQ (licence read on the IRIS record), OEHHA PHG page.

Run: SCOUT_CACHE=<dir> python3 dwqs_measure.py   (writes dwqs_measure.json next to this file)
"""
import collections, html, json, os, re, shutil, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as S  # noqa: E402
import termslib as T  # noqa: E402

out = {"run_date": "2026-12-21", "dataset": "drinking-water-quality-standards"}


def txt(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def cells(row, tag="t[hd]"):
    return [txt(c) for c in re.findall(rf"<(?:xhtml:)?(?:{tag})[\s>].*?</(?:xhtml:)?(?:{tag})>", row, flags=re.S | re.I)]


def rows_of(table):
    return [cells(r) for r in re.findall(r"<(?:xhtml:)?tr[\s>].*?</(?:xhtml:)?tr>", table, flags=re.S | re.I)]


class _Tables(__import__("html.parser").parser.HTMLParser):
    """Nested-table aware parser: every <table> (outer and inner) becomes a list of rows of cell texts; an inner table's
    text is also kept in the enclosing cell (Directive 2020/2184 nests the pesticide list inside the Part B table)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.done = [], []

    def handle_starttag(self, tag, attrs):
        tag = tag.split(":")[-1].lower()
        if tag == "table":
            self.stack.append([])
        elif self.stack and tag == "tr":
            self.stack[-1].append([])
        elif self.stack and tag in ("td", "th") and self.stack[-1]:
            self.stack[-1][-1].append("")

    def handle_endtag(self, tag):
        if tag.split(":")[-1].lower() == "table" and self.stack:
            t = self.stack.pop()
            self.done.append(t)
            if self.stack and self.stack[-1] and self.stack[-1][-1]:
                self.stack[-1][-1][-1] += " " + " ".join(" ".join(r) for r in t)

    def handle_data(self, data):
        if self.stack and self.stack[-1] and self.stack[-1][-1]:
            self.stack[-1][-1][-1] += data


def nested_tables(markup):
    p = _Tables()
    p.feed(markup)
    return [[[re.sub(r"\s+", " ", c).strip() for c in r] for r in t] for t in p.done]


def tables(markup):
    return re.findall(r"<(?:xhtml:)?table[\s>].*?</(?:xhtml:)?table>", markup, flags=re.S | re.I)


def cas_valid(cas):
    m = re.fullmatch(r"(\d{2,7})-(\d{2})-(\d)", cas or "")
    if not m:
        return False
    digits = (m.group(1) + m.group(2))[::-1]
    return sum((i + 1) * int(d) for i, d in enumerate(digits)) % 10 == int(m.group(3))


def safe_status(url):
    try:
        return S.status(url, timeout=60)
    except Exception as e:  # a timeout or reset is recorded, not hidden
        return type(e).__name__


CAS_RE = re.compile(r"\b\d{2,7}-\d{2}-\d\b")

# ---------------------------------------------------------------- parameter keys (name mapping, reviewed candidates)
# Name/title similarity only proposes a link. This explicit alias table is part of the measurement and is recorded in
# the output; every link it makes is a candidate that needs review.
ALIAS = {
    "aluminium": "aluminum", "sulphate": "sulfate", "escherichia coli": "e. coli", "escherichia coli (e. coli)": "e. coli",
    "e. coli": "e. coli", "total coliforms": "coliform bacteria", "coliform bacteria": "coliform bacteria",
    "trichloroethene": "trichloroethylene", "tetrachloroethene": "tetrachloroethylene",
    "tetrachloroethene and trichloroethene": "tetrachloroethylene and trichloroethylene",
    "1,2-dichloroethane": "1,2-dichloroethane", "1,2 dichloroethane": "1,2-dichloroethane",
    "benzo(a)pyrene": "benzo[a]pyrene", "benzo[a]pyrene": "benzo[a]pyrene",
    "dichloromethane (methylene chloride)": "dichloromethane", "dichloromethane": "dichloromethane",
    "nitrate (as nitrogen)": "nitrate", "nitrate": "nitrate", "nitrite": "nitrite", "nitrite (as nitrogen)": "nitrite",
    "mercury (inorganic)": "mercury", "inorganic mercury": "mercury", "chromium, total": "chromium", "total chromium": "chromium",
    "chromium (total)": "chromium", "cyanide (as free cyanide)": "cyanide", "cyanide (free)": "cyanide",
    "trihalomethanes total": "total trihalomethanes", "total trihalomethanes (tthms)": "total trihalomethanes",
    "trihalomethanes - total": "total trihalomethanes", "trihalomethanes (thms)": "total trihalomethanes",
    "total trihalomethanes": "total trihalomethanes", "haloacetic acids (haa5)": "haloacetic acids",
    "haloacetic acids": "haloacetic acids", "haloacetic acids (haas)": "haloacetic acids",
    "vinyl chloride": "vinyl chloride", "chloroethene (vinyl chloride)": "vinyl chloride",
    "polycyclic aromatic hydrocarbons": "polycyclic aromatic hydrocarbons", "2,4-dichlorophenoxyacetic acid (2,4-d)": "2,4-d",
    "2,4-dichlorophenoxyacetic acid": "2,4-d", "2,4-d": "2,4-d", "monochlorobenzene": "monochlorobenzene",
    "chlorobenzene": "monochlorobenzene", "ethylbenzene": "ethylbenzene", "xylenes (total)": "xylenes", "xylenes": "xylenes",
    "xylene": "xylenes", "1,1-dichloroethylene": "1,1-dichloroethylene", "pfoa": "pfoa",
    "perfluorooctanoic acid (pfoa)": "pfoa", "perfluorooctanoate (pfoa)": "pfoa", "pfos": "pfos",
    "perfluorooctane sulfonate (pfos)": "pfos", "perfluorooctane sulfonate": "pfos", "dioxin (2,3,7,8-tcdd)": "2,3,7,8-tcdd",
    "2,3,7,8-tcdd (dioxin)": "2,3,7,8-tcdd", "polychlorinated biphenyls (pcbs)": "polychlorinated biphenyls",
    "polychlorinated biphenyls": "polychlorinated biphenyls", "radium 226 and radium 228 (combined)": "radium-226 + radium-228",
    "combined radium-226 and radium-228": "radium-226 + radium-228", "gross alpha": "gross alpha", "alpha particles": "gross alpha",
    "uranium": "uranium", "lead": "lead", "copper": "copper", "arsenic": "arsenic", "bromate": "bromate",
    "ethylene dibromide": "ethylene dibromide", "ethylene dibromide (edb)": "ethylene dibromide",
    "1,2-dibromoethane": "ethylene dibromide", "tetrachloroethylene (pce)": "tetrachloroethylene",
    "trichloroethylene (tce)": "trichloroethylene", "1,4-dichlorobenzene (p-dcb)": "para-dichlorobenzene",
    "para-dichlorobenzene": "para-dichlorobenzene", "1,4-dichlorobenzene": "para-dichlorobenzene",
    "1,2-dichlorobenzene": "o-dichlorobenzene", "o-dichlorobenzene": "o-dichlorobenzene",
    "di(2-ethylhexyl) phthalate": "di(2-ethylhexyl)phthalate", "di(2-ethylhexyl)phthalate (dehp)": "di(2-ethylhexyl)phthalate",
    "di(2-ethylhexyl) adipate": "di(2-ethylhexyl)adipate", "dibromochloropropane": "1,2-dibromo-3-chloropropane",
    "dibromochloropropane (dbcp)": "1,2-dibromo-3-chloropropane", "1,2-dibromo-3-chloropropane (dbcp)": "1,2-dibromo-3-chloropropane",
    "hexacholorbenzene": "hexachlorobenzene", "endothal": "endothall", "fluoride": "fluoride", "fluorides": "fluoride",
    "glyphosate": "glyphosate", "turbidity": "turbidity",
}
# German TrinkwV parameter names (an explicit translation table, recorded and reviewed like the aliases above)
DE_ALIAS = {
    "arsen": "arsenic", "blei": "lead", "benzol": "benzene", "nitrat": "nitrate", "nitrit": "nitrite", "uran": "uranium",
    "quecksilber": "mercury", "selen": "selenium", "chrom": "chromium", "cyanid": "cyanide", "fluorid": "fluoride", "bor": "boron",
    "bromat": "bromate", "antimon": "antimony", "kupfer": "copper", "vinylchlorid": "vinyl chloride", "benzo(a)pyren": "benzo[a]pyrene",
    "cadmium": "cadmium", "nickel": "nickel", "acrylamid": "acrylamide", "epichlorhydrin": "epichlorohydrin",
    "1,2-dichlorethan": "1,2-dichloroethane", "tetrachlorethen und trichlorethen": "tetrachloroethylene and trichloroethylene",
    "chlorat": "chlorate", "chlorit": "chlorite", "trihalogenmethane (thm)": "total trihalomethanes",
    "halogenessigsäuren (haa-5)": "haloacetic acids", "pestizide": "pesticides", "pestizide-gesamt": "pesticides total",
    "intestinale enterokokken": "intestinal enterococci", "bisphenol a": "bisphenol a", "microcystin-lr": "microcystin-lr",
    "polyzyklische aromatische kohlenwasserstoffe": "polycyclic aromatic hydrocarbons", "summe pfas-20": "sum of pfas",
}
ALIAS.update(DE_ALIAS)
ALIAS.update({"trichloroethene and tetrachloroethene": "tetrachloroethylene and trichloroethylene", "pesticides — total": "pesticides total",
              "pesticides - total": "pesticides total", "pesticides – total": "pesticides total", "pesticides total": "pesticides total"})


def pkey(name):
    n = name.lower().replace("\u2011", "-").replace("\u2010", "-").replace("–", "-")
    n = re.sub(r"\s+\d+$", "", n.strip())  # trailing footnote number
    n = re.sub(r"\s*\((?:\d{4}(?:, \d{4})*)\).*$", "", n)  # HC "(2006) Water talk ..."
    n = re.sub(r"\s+", " ", n).strip(" .*")
    if n in ALIAS:
        return ALIAS[n]
    n2 = re.sub(r"\s*\([^)]*\)", "", n).strip()
    return ALIAS.get(n2, n2)


def to_ugl(value, unit):
    """Numeric value in µg/L for mass/volume units, else None."""
    if value is None:
        return None
    u = (unit or "").lower().replace("μ", "µ").replace(" ", "")
    if u.startswith("mg/"):
        return value * 1000
    if u.startswith("µg/"):
        return value
    if u.startswith("ng/"):
        return value / 1000
    return None


def num(s):
    s = (s or "").replace(",", ".") if re.fullmatch(r"\s*[<>]?\s*\d+,\d+\s*", s or "") else (s or "").replace(",", "")
    m = re.search(r"(\d*\.?\d+)\s*(?:×\s*10\s*[−-]\s*(\d+))?", s)
    if not m:
        return None
    v = float(m.group(1))
    if m.group(2):
        v *= 10 ** (-int(m.group(2)))
    return v


# ---------------------------------------------------------------- terms
Q_EPA = "Unless otherwise specified, all data produced by the U.S EPA is by default in the public domain and is not subject to domestic copyright protection under 17 U.S.C. § 105"
Q_GOVINFO = "Copyright protection under this title is not available for any work of the United States Government"
Q_OP = "This means that you can reuse it provided you acknowledge the source and indicate any changes you have made."
Q_LEG = "All content is available under the Open Government Licence v3.0 except where otherwise stated"
Q_OGL3 = "exploit the Information commercially and non-commercially"
Q_IE = "This licence incorporates the Creative Commons Attribution 4.0 International License for the re-use of Public Sector Information."
Q_OGLC = "The Information Provider grants you a worldwide, royalty-free, perpetual, non-exclusive licence to use the Information, including for commercial purposes, subject to the terms below."
Q_CA = "In general, information presented on this web site, unless otherwise indicated, is considered in the public domain. It may be distributed or copied as permitted by law."
Q_WHO = "License: CC BY-NC-SA 3.0 IGO"
out["terms"] = {
    "epa_data_license": T.check("terms_epa_license.html", "https://edg.epa.gov/EPA_Data_License.html", [Q_EPA]),
    "govinfo_policies": T.check("terms_govinfo.html", "https://www.govinfo.gov/about/policies", [Q_GOVINFO]),
    "publications_office": T.check("terms_op.html", "https://op.europa.eu/en/web/about-us/legal-notices/publications-office-of-the-european-union-copyright", [Q_OP]),
    "legislation_gov_uk": T.check("terms_leg.html", "https://www.legislation.gov.uk/developer/formats/xml", [Q_LEG]),
    "ogl_v3": T.check("terms_ogl3.html", "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/", [Q_OGL3]),
    "irishstatutebook_open_data": T.check("terms_ie.html", "https://www.irishstatutebook.ie/open-data.html", [Q_IE]),
    "ogl_canada": T.check("terms_oglc.html", "https://open.canada.ca/en/open-government-licence-canada", [Q_OGLC]),
    "ca_water_boards": T.check("terms_cawb.html", "https://www.waterboards.ca.gov/conditions_of_use.html", [Q_CA]),
    "who_gdwq_iris_record": T.check("terms_who_iris.html", "https://iris.who.int/handle/10665/352532", [Q_WHO]),
}

# ---------------------------------------------------------------- 1. eCFR 40 CFR part 141
ver = json.loads(S.getz("ecfr_versions.json", "https://www.ecfr.gov/api/versioner/v1/versions/title-40.json?part=141"))
issue = ver["meta"]["latest_issue_date"]
ecfr = {"versions_meta": ver["meta"], "sections_versions": len(ver["content_versions"])}
latest_by_sec = {}
for c in ver["content_versions"]:
    latest_by_sec[c["identifier"]] = max(latest_by_sec.get(c["identifier"], ""), c["date"])
SECS = ["141.50", "141.51", "141.53", "141.55", "141.61", "141.62", "141.64", "141.65", "141.66", "141.80"]
ecfr["section_last_amended"] = {s: latest_by_sec.get(s) for s in SECS}
sec = {}
for s in SECS:
    sec[s] = S.getz(f"ecfr_{s}.xml", f"https://www.ecfr.gov/api/versioner/v1/full/{issue}/title-40.xml?part=141&section={s}").decode("utf-8")
US = []  # records: param, cas, limit_type, value, unit, citation
cas_typos = []
for r in rows_of(sec["141.61"]):
    if len(r) < 3:
        continue
    m = re.match(r"^\(([ivxl\d]+)\)\s*(.*)$", r[0])
    if not m:
        continue
    cas = m.group(2) if CAS_RE.fullmatch(m.group(2)) else None
    val = r[2]
    if val.strip().upper() == "X":
        continue
    rec = {"param": r[1], "cas": cas, "limit_type": "MCL", "value_text": val, "value": num(val) if "individual" not in val and "unitless" not in val else None,
           "unit": "mg/L" if "unitless" not in val else "unitless", "citation": "40 CFR 141.61"}
    if len(r) >= 4 and r[3] not in ("Not applicable.", "Not applicable"):
        rec["hbwc_mg_l"] = num(r[3])
    US.append(rec)
# BAT table (paragraph b) also lists CAS numbers: compare them with the MCL table for the same contaminant
bat = {}
for r in rows_of(sec["141.61"]):
    if len(r) == 5 and CAS_RE.fullmatch(r[0] or ""):
        bat[pkey(r[1])] = r[0]
for rec in US:
    if rec["cas"]:
        k = pkey(rec["param"])
        if not cas_valid(rec["cas"]) or (k in bat and bat[k] != rec["cas"]):
            cas_typos.append({"param": rec["param"], "mcl_table_cas": rec["cas"], "mcl_table_cas_check_digit_valid": cas_valid(rec["cas"]),
                              "bat_table_cas": bat.get(k), "bat_table_cas_check_digit_valid": cas_valid(bat.get(k)) if bat.get(k) else None})
for r in rows_of(sec["141.62"]):
    m = re.match(r"^\((\d+)\)\s*(.*)$", r[0]) if r else None
    if m and len(r) == 2 and "Reserved" not in r[1]:
        US.append({"param": re.sub(r"\s*\(as free Cyanide\)", " (as free cyanide)", m.group(2)), "cas": None, "limit_type": "MCL", "value_text": r[1],
                   "value": num(r[1]), "unit": "MFL" if "Fibers" in r[1] else "mg/L", "citation": "40 CFR 141.62(b)"})
seen64 = set()
for r in rows_of(sec["141.64"]):
    # 141.64(a) and (b)(1)/(b)(2) repeat TTHM and HAA5 (running annual vs locational running annual average): keep one
    if len(r) == 2 and re.fullmatch(r"[\d.]+", r[1]) and r[0] not in seen64:
        seen64.add(r[0])
        US.append({"param": re.sub(r"^\(\d+\)\s*", "", r[0]), "cas": None, "limit_type": "MCL", "value_text": r[1], "value": num(r[1]), "unit": "mg/L", "citation": "40 CFR 141.64"})
t66 = txt(sec["141.66"])
for name, pat, unit in [("Combined radium-226 and radium-228", r"radium-228 is (\d+) pCi/L", "pCi/L"),
                        ("Gross alpha particle activity", r"gross alpha particle activity \(including[^)]*\) is (\d+) pCi/L", "pCi/L"),
                        ("Beta particle and photon radioactivity", r"greater than (\d+) millirem/year", "mrem/year"),
                        ("Uranium", r"uranium is (\d+) .?g/L", "µg/L")]:
    m = re.search(pat, t66)
    if m:
        US.append({"param": name, "cas": None, "limit_type": "MCL", "value_text": m.group(0), "value": float(m.group(1)), "unit": unit, "citation": "40 CFR 141.66"})
t80 = txt(sec["141.80"])
for name, pat in [("Lead", r"lead action level is exceeded if the 90th percentile concentration of lead[^.]*?greater than ([\d.]+) mg/L"),
                  ("Copper", r"copper action level is exceeded if the 90th percentile concentration of copper[^.]*?greater than ([\d.]+) mg/L")]:
    m = re.search(pat, t80)
    if m:
        US.append({"param": name, "cas": None, "limit_type": "action level (90th percentile, treatment technique trigger)", "value_text": m.group(1),
                   "value": float(m.group(1)), "unit": "mg/L", "citation": "40 CFR 141.80(c)"})
eff = re.search(r"effective as of ([A-Z][a-z]+ \d+, \d{4})", t80)
lcri_comply = re.search(r"no later than ([A-Z][a-z]+ \d+, \d{4})", t80)
# MCLGs: zero list (141.50(a)) and table (141.50(b), 141.51(b))
t50 = txt(sec["141.50"])
zero = [z.strip().rstrip(".") for z in re.split(r"\(\d+\)\s+", t50.split("(b)")[0].split("following contaminants:")[1])[1:]]
mclg = [{"param": z.strip(), "limit_type": "MCLG", "value": 0.0, "unit": "mg/L", "citation": "40 CFR 141.50(a)"} for z in zero]
for s in ("141.50", "141.51"):
    for r in rows_of(sec[s]):
        m = re.match(r"^(?:\((\d+)\)\s*)?(.*)$", r[0]) if r else None
        if m and len(r) >= 2 and r[0] != "Contaminant" and re.match(r"^(zero|\.?\d)", r[1]):
            mclg.append({"param": m.group(2), "limit_type": "MCLG", "value_text": r[1], "value": num(r[1]) if "zero" not in r[1].lower() else 0.0, "unit": "mg/L", "citation": f"40 CFR {s}"})
cas_rows = [r for r in US if r["cas"]]
ecfr.update({
    "issue_date_read": issue,
    "limit_records": len(US) + len(mclg),
    "mcl_or_action_level_records": len(US),
    "mclg_records": len(mclg),
    "records_by_citation": dict(collections.Counter(r["citation"] for r in US + mclg)),
    "records_with_cas": len(cas_rows),
    "distinct_cas": len({r["cas"] for r in cas_rows}),
    "cas_check_digit_valid": sum(1 for r in cas_rows if cas_valid(r["cas"])),
    "cas_discrepancies_between_mcl_and_bat_tables": cas_typos,
    "pfas_rows": [{k: r.get(k) for k in ("param", "cas", "value_text", "hbwc_mg_l")} for r in US if r["citation"] == "40 CFR 141.61" and r["cas"] in ("122499-17-6", "45187-15-3", "108427-53-8", "72007-68-2", "45285-51-6", "45298-90-6") or "Hazard Index" in r["param"]],
    "lead_copper": {"effective": eff.group(1) if eff else None, "comply_by": lcri_comply.group(1) if lcri_comply else None,
                    "action_levels": [r for r in US if r["citation"] == "40 CFR 141.80(c)"]},
    "inorganic_mcls": [{"param": r["param"], "value_text": r["value_text"]} for r in US if r["citation"] == "40 CFR 141.62(b)"],
})
out["ecfr_40cfr141"] = ecfr

# ---------------------------------------------------------------- 2. EPA NPDWR HTML table
npb = S.get("epa_npdwr.html", "https://www.epa.gov/ground-water-and-drinking-water/national-primary-drinking-water-regulations").decode("utf-8", "replace")
NP = []
groups = ["Microorganisms", "Disinfection byproducts", "Disinfectants", "Inorganic chemicals", "Organic chemicals", "PFAS", "Radionuclides"]
for gi, t in enumerate(tables(npb)):
    rs = rows_of(t)
    for r in rs[1:]:
        if len(r) >= 5:
            mcl = r[2]
            NP.append({"group": groups[gi] if gi < len(groups) else str(gi), "param": re.sub(r"\s*(Quick reference guide|Consumer fact sheet).*$", "", r[0]).strip(),
                       "mclg": r[1], "mcl_or_tt": mcl, "health_effects": r[-2], "sources": r[-1]})
mod = re.search(r'dcterms\.modified"[^>]*content="([^"]+)"|Last updated[^<]*?([A-Z][a-z]+ \d+, \d{4})', npb)
out["epa_npdwr_html"] = {
    "tables": len(tables(npb)), "rows": len(NP), "rows_by_group": dict(collections.Counter(r["group"] for r in NP)),
    "rows_treatment_technique": sum(1 for r in NP if r["mcl_or_tt"].startswith("TT")),
    "rows_mrdl": sum(1 for r in NP if "MRDL" in r["mcl_or_tt"]),
    "health_effects_prose_chars": sum(len(r["health_effects"]) for r in NP), "sources_prose_chars": sum(len(r["sources"]) for r in NP),
    "page_modified": [g for g in (mod.groups() if mod else []) if g],
    "cas_numbers_on_page": len(set(CAS_RE.findall(txt(npb)))),
    "sample_rows": [r for r in NP if pkey(r["param"]) in ("arsenic", "lead", "pfoa", "benzene", "nitrate")],
}

# ---------------------------------------------------------------- 3. EU Directive (EU) 2020/2184 Annex I (Cellar)
eu_status = safe_status("https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32020L2184")
eub = S.get("eu_2020_2184.xhtml", "https://publications.europa.eu/resource/cellar/7e65c36f-44c0-11eb-b59f-01aa75ed71a1.0006.03/DOC_1").decode("utf-8")
i0 = eub.find("ANNEX I")
i1 = eub.find("ANNEX II", i0)
annex = eub[i0:i1]
annex_plain = txt(annex)


def annex_order(t):
    first = next((r[0] for r in t[1:] if r and r[0]), "")
    return annex_plain.find(first) if first else 10 ** 9


EU = []
parts = iter(["A microbiological", "B chemical", "C indicator", "D domestic distribution"])
for rs in sorted(nested_tables(annex), key=lambda t: annex_order(t)):
    if rs and rs[0][:2] == ["Parameter", "Parametric value"]:
        part = next(parts)
        for r in rs[1:]:
            if len(r) >= 3:
                EU.append({"part": part, "param": r[0], "value_text": r[1], "value": num(r[1]), "unit": r[2], "notes": r[3] if len(r) > 3 else ""})
annex_t = txt(annex)
pfas20 = re.search(r"3\.\s*Sum of PFAS(.*?)(?:4\.|$)", txt(eub[i1:]), flags=re.S)
out["eu_2020_2184"] = {
    "eurlex_html_status": eu_status, "cellar_bytes": len(eub), "annex_i_records": len(EU), "records_by_part": dict(collections.Counter(r["part"] for r in EU)),
    "records_with_notes": sum(1 for r in EU if r["notes"]), "notes_chars": sum(len(r["notes"]) for r in EU),
    "cas_numbers_in_annex_i": len(set(CAS_RE.findall(annex_t))), "cas_numbers_in_whole_act": len(set(CAS_RE.findall(txt(eub)))),
    "sample": [r for r in EU if pkey(r["param"]) in ("arsenic", "lead", "benzene", "nitrate") or "PFAS" in r["param"]],
    "annex_iii_sum_of_pfas_list_chars": len(pfas20.group(1)) if pfas20 else 0,
}

# ---------------------------------------------------------------- 4. UK SI 2016/614 Schedule 1
ukb = S.get("uk_2016_614_sch1.xml", "https://www.legislation.gov.uk/uksi/2016/614/schedule/1/data.xml").decode("utf-8")
UK = []
for t in tables(ukb):
    for r in rows_of(t):
        if len(r) >= 5 and re.fullmatch(r"\d+\.", r[0]):
            UK.append({"item": r[0], "param": r[1], "value_text": r[2], "value": num(r[2]), "unit": r[3], "point_of_compliance": r[4]})
ukmod = re.search(r"<dc:modified>(.*?)</dc:modified>", ukb)
out["uk_si_2016_614"] = {
    "records": len(UK), "dc_modified": ukmod.group(1) if ukmod else None, "restrict_extent": (re.search(r'RestrictExtent="([^"]+)"', ukb) or [None, None])[1],
    "footnotes_chars": sum(len(" ".join(r)) for t in tables(ukb) for r in rows_of(t) if len(r) == 1),
    "cas_numbers": len(set(CAS_RE.findall(txt(ukb)))), "has_pfas_parameter": any("PFAS" in r["param"] or "fluoro" in r["param"].lower() for r in UK),
    "sample": [r for r in UK if pkey(r["param"]) in ("arsenic", "lead", "benzene", "nitrate")],
}

# ---------------------------------------------------------------- 5. Ireland SI 99/2023
ieb = S.get("ie_si_99_2023.html", "https://www.irishstatutebook.ie/eli/2023/si/99/made/en/print").decode("utf-8", "replace")
IE = []
for t in tables(ieb):
    rs = rows_of(t)
    if rs and rs[0][:2] == ["Parameter", "Parametric value"]:
        for r in rs[1:]:
            if len(r) >= 3:
                IE.append({"param": r[0], "value_text": r[1], "value": num(r[1]), "unit": r[2], "notes": r[3] if len(r) > 3 else ""})
trans = re.search(r"Transitional provisions 34\. \(1\)(.*?)\(2\)", txt(ieb))
out["ie_si_99_2023"] = {"records": len(IE), "cas_numbers": len(set(CAS_RE.findall(txt(ieb)))),
                        "transitional_provision_34_1": trans.group(1).strip() if trans else None,
                        "sample": [r for r in IE if pkey(r["param"]) in ("arsenic", "lead") or "PFAS" in r["param"]]}

# ---------------------------------------------------------------- 5b. Germany TrinkwV 2023 Anlagen 1-3 (gesetze-im-internet.de)
DE, de_status = [], {}
for a in (1, 2, 3):
    body, err = S.try_get(f"de_trinkwv_anlage{a}.html", f"https://www.gesetze-im-internet.de/trinkwv_2023/anlage_{a}.html")
    de_status[f"anlage_{a}"] = err or len(body)
    if not body:
        continue
    mk = body.decode("iso-8859-1")
    last = None
    for ti, t in enumerate(tables(mk)):
        for r in rows_of(t)[1:]:
            if len(r) >= 2 and r[0] and num(r[0].replace(" ", "")) is None and num(r[1]) is not None:
                last = {"anlage": a, "table": ti, "param": r[0], "value_text": r[1], "value": num(r[1].replace(" ", "")), "unit": "mg/L" if a == 2 else ("number/" + r[1].split("/", 1)[1]) if a == 1 and "/" in r[1] else "",
                        "notes": r[2] if len(r) > 2 else ""}
                DE.append(last)
            elif len(r) == 2 and last and num(r[0].replace(" ", "")) is not None:  # a dated second value for the same parameter
                DE.append(dict(last, value_text=r[0], value=num(r[0].replace(" ", "")), notes=r[1], dated_successor=True))
de_dated = [r for r in DE if re.search(r"gilt (?:bis|ab)", r["notes"])]
out["de_trinkwv_2023"] = {"status": de_status, "records": len(DE), "records_with_dated_validity_note": len(de_dated), "notes_chars": sum(len(r["notes"]) for r in DE),
                          "sample": [r for r in DE if pkey(r["param"]) in ("arsenic", "lead", "chromium", "sum of pfas") or "PFAS" in r["param"]]}
# The page is ISO-8859-1, so it is decoded here rather than by termslib (which assumes UTF-8). It says nothing about
# copyright or reuse terms; it offers XML for automated further processing.
Q_GII = ["Dieses Format ist insbes. für die Nutzer geeignet, die die hier zur Verfügung gestellten Gesetze und Rechtsverordnungen über automatisierte Verfahren weiterverarbeiten möchten."]
gii, gii_err = S.try_get("terms_gii.html", "https://www.gesetze-im-internet.de/hinweise.html")
gii_t = T.visible(gii.decode("iso-8859-1")) if gii else ""
out["terms"]["gesetze_im_internet_hinweise"] = {"url": "https://www.gesetze-im-internet.de/hinweise.html", "error": gii_err, "bytes": len(gii or b""),
                                               "quotes": {q: q in gii_t for q in Q_GII},
                                               "mentions_urheberrecht_or_lizenz": bool(re.search(r"Urheberrecht|Lizenz|urheberrechtlich", gii_t))}

# ---------------------------------------------------------------- 6. Health Canada GCDWQ summary table
HC_URL = "https://www.canada.ca/en/health-canada/services/environmental-workplace-health/reports-publications/water-quality/guidelines-canadian-drinking-water-quality-summary-table.html"
hcb = S.get("hc_summary.html", HC_URL).decode("utf-8", "replace")
HC = []
for ti, t in enumerate(tables(hcb)[:3]):
    rs = rows_of(t)
    for r in rs[1:]:
        if ti == 1 and len(r) >= 7:
            HC.append({"table": "chemical/physical", "type": r[0], "param": re.sub(r"\s+Water [Tt]alk.*$|\s+Drinking water:.*$", "", r[1]), "mac": r[2], "other": r[3], "comments": r[6]})
        elif ti == 2 and len(r) >= 5:
            HC.append({"table": "radiological", "type": "R", "param": r[0], "mac": r[1] + " Bq/L", "other": "", "comments": r[4]})
        elif ti == 0 and len(r) >= 5:
            HC.append({"table": "microbiological", "type": "M", "param": r[0], "mac": r[1], "other": "", "comments": r[4]})
hcmod = re.search(r'dcterms\.modified"[^>]*content="([^"]+)"', hcb)
ck = json.loads(S.get("ckan_gcdwq_all.json", "https://open.canada.ca/data/api/3/action/package_search?q=%22Guidelines%20for%20Canadian%20Drinking%20Water%20Quality%22&fq=organization:hc-sc&rows=300"))["result"]
summary_records = [{"id": p["name"], "title": p["title_translated"]["en"], "license_id": p.get("license_id"), "metadata_modified": p.get("metadata_modified")}
                   for p in ck["results"] if any(r["url"] == HC_URL for r in p["resources"])]
gtd = S.get("hc_gtd_pfoa.html", "https://www.canada.ca/en/health-canada/services/publications/healthy-living/guidelines-canadian-drinking-water-quality-technical-document-perfluorooctanoic-acid/document.html").decode("utf-8", "replace")
gtd_t = txt(re.sub(r"<script.*?</script>|<style.*?</style>", " ", gtd, flags=re.S))
out["hc_gcdwq_summary"] = {
    "dcterms_modified": hcmod.group(1) if hcmod else None, "records": len(HC), "records_by_table": dict(collections.Counter(r["table"] for r in HC)),
    "chemical_with_numeric_mac": sum(1 for r in HC if r["table"] == "chemical/physical" and num(r["mac"]) is not None and "None" not in r["mac"]),
    "chemical_with_aesthetic_or_operational_value": sum(1 for r in HC if re.search(r"\b(AO|OG)\b", r["other"])),
    "alara_flags": sum(1 for r in HC if "ALARA" in r["mac"] + r["other"]), "comments_chars": sum(len(r["comments"]) for r in HC),
    "cas_numbers_on_summary_page": len(set(CAS_RE.findall(txt(hcb)))),
    "ckan_gcdwq_records": ck["count"], "ckan_licences": dict(collections.Counter(p.get("license_id") for p in ck["results"])),
    "ckan_records_listing_the_summary_table_url": summary_records,
    "pfoa_technical_document": {"bytes": len(gtd), "valid_cas_numbers": len({c for c in CAS_RE.findall(gtd_t) if cas_valid(c)}),
                                "has_pfoa_acid_cas_335_67_1": "335-67-1" in gtd_t, "has_pfoa_anion_cas_45285_51_6": "45285-51-6" in gtd_t},
    "sample": [r for r in HC if pkey(r["param"]) in ("arsenic", "lead", "benzene", "nitrate") or "PFAS" in r["param"]],
}

# ---------------------------------------------------------------- 7. Minnesota MDH guidance table
mnb = S.get("mn_guidance.html", "https://www.health.state.mn.us/communities/environment/risk/guidance/gw/table.html").decode("utf-8", "replace")
MN = []
cur = None
for r in re.findall(r"<tr.*?</tr>", tables(mnb)[0], flags=re.S):
    # A chemical block starts with a first cell holding <strong>name</strong> and its CAS numbers (rowspan when the
    # chemical has values for several durations, a plain cell when it has one).
    first = re.match(r'<tr[^>]*>\s*<td[^>]*>(?:\s|<br>|<p[^>]*>)*<strong>(.*?)</strong>(.*?)</td>', r, flags=re.S)
    if first:
        rest = first.group(2).split("<a ")[0]
        cas = [c for c in CAS_RE.findall(txt(rest))]
        vt = re.findall(r'<td[^>]*>\s*((?:HRL|HBV|RAA)[^<]*)(?:<sub>([^<]+)</sub>)?', r)
        cur = {"param": txt(first.group(1)), "cas": cas, "value_type": vt[0][0].strip() if vt else None, "year": vt[0][1] if vt else None, "values": {}}
        MN.append(cur)
    c = cells(r, "td")
    if cur is not None and len(c) >= 3:
        dur, val = c[-3], c[-2]  # (duration, value, endpoint) end every row
        if dur in ("Acute", "Short-term", "Subchronic", "Chronic", "Cancer"):
            cur["values"][dur] = val
mn_cas = collections.defaultdict(list)
for m in MN:
    for c in m["cas"]:
        mn_cas[c].append(m)
out["mn_mdh_guidance"] = {
    "chemicals": len(MN), "with_cas": sum(1 for m in MN if m["cas"]), "distinct_cas": len(mn_cas),
    "cas_check_digit_valid": sum(1 for c in mn_cas if cas_valid(c)), "value_types": dict(collections.Counter(m["value_type"] or "none" for m in MN)),
    "chemicals_with_numeric_value": sum(1 for m in MN if any(num(v) is not None for v in m["values"].values())),
    "duration_values": sum(1 for m in MN for v in m["values"].values() if num(v) is not None),
    "sample": [m for m in MN if pkey(m["param"]) in ("pfoa", "pfos", "benzene", "arsenic", "trichloroethylene")],
}

# ---------------------------------------------------------------- 8. California SWRCB MCLs, DLRs, PHGs PDF
cab = S.get("ca_mcls_dlrs_phgs.pdf", "https://www.waterboards.ca.gov/drinking_water/certlic/drinkingwater/documents/mclreview/mcls_dlrs_phgs.pdf")
cat = subprocess.run(["pdftotext", "-layout", "-", "-"], input=cab, capture_output=True, timeout=120).stdout.decode("utf-8", "replace") if shutil.which("pdftotext") else ""
ca_lines = cat.splitlines()
ca_named = [l for l in ca_lines if re.match(r"^[A-Z0-9][A-Za-z0-9,\-\(\) ]{2,40}\S\s{2,}[\d,.]+", l)]
out["ca_swrcb_mcls_phgs"] = {
    "pdf_bytes": len(cab), "text_chars": len(cat), "pages": cat.count("\f") + 1 if cat else 0,
    "updated_line": (re.search(r"Updated [A-Z][a-z]+ \d{4}", cat) or [None])[0],
    "section_headings": [l.strip() for l in ca_lines if re.fullmatch(r"(Inorganic Chemicals|Volatile Organic Chemicals \(VOCs\)|Synthetic Organic Chemicals \(SOCs\)|Disinfection Byproducts.*|Radioactivity|Radionuclides.*|Lead and Copper.*|.*Treatment Technique.*)", l.strip())],
    "rows_starting_with_a_name_and_value": len(ca_named), "dated_cells_yyyy_mm_dd": len(re.findall(r"\b(?:19|20)\d\d-\d\d-\d\d\b", cat)),
    "cas_numbers": len(set(CAS_RE.findall(cat))),
}

# ---------------------------------------------------------------- parked members: status checks
out["parked_status"] = {
    "nhmrc_adwg": safe_status("https://www.nhmrc.gov.au/about-us/publications/australian-drinking-water-guidelines"),
    "nz_dws_regulations_2022": safe_status("https://www.legislation.govt.nz/regulation/public/2022/0168/latest/whole.html"),
    "oehha_phgs": None,
}
oe, err = S.try_get("oehha_phg.html", "https://oehha.ca.gov/water/public-health-goals-phgs")
out["parked_status"]["oehha_phgs"] = err or ("Incapsula challenge page, %d bytes" % len(oe) if oe and b"Incapsula" in oe else len(oe))

# ---------------------------------------------------------------- joins
# (a) declared: CAS number in 40 CFR 141.61 -> MDH guidance chemical listing the same CAS number
ecfr_cas = sorted({r["cas"] for r in US if r["cas"] and cas_valid(r["cas"])})
hit = [c for c in ecfr_cas if c in mn_cas]
out["join_ecfr_cas_to_mdh"] = {"ecfr_valid_distinct_cas": len(ecfr_cas), "found_in_mdh": len(hit), "not_found": [c for c in ecfr_cas if c not in mn_cas],
                               "invalid_ecfr_cas_found_in_mdh": [t["mcl_table_cas"] for t in cas_typos if t["mcl_table_cas"] in mn_cas],
                               "sample_pairs": [{"cas": c, "ecfr": next(r for r in US if r["cas"] == c), "mdh": {k: mn_cas[c][0][k] for k in ("param", "cas", "value_type", "year", "values")}}
                                                for c in hit[:: max(1, len(hit) // 8)][:8]]}
# CAS forms: MDH lists the acid and the anion and salts; eCFR names the anion for PFOA/PFOS
out["join_ecfr_cas_to_mdh"]["pfoa_pfos_forms"] = {c: [m["param"] for m in mn_cas.get(c, [])] for c in ("45285-51-6", "335-67-1", "45298-90-6", "1763-23-1")}


def name_join(a, b, value=True):
    bk = collections.defaultdict(list)
    for r in b:
        bk[pkey(r["param"])].append(r)
    matched, same_value, pairs = 0, 0, []
    for r in a:
        k = pkey(r["param"])
        if k in bk:
            matched += 1
            o = bk[k][0]
            eq = value and r.get("value") is not None and o.get("value") is not None and abs((to_ugl(r["value"], r.get("unit")) or r["value"]) - (to_ugl(o["value"], o.get("unit")) or o["value"])) < 1e-9
            same_value += bool(eq)
            pairs.append({"key": k, "a": {x: r.get(x) for x in ("param", "value_text", "unit")}, "b": {x: o.get(x) for x in ("param", "value_text", "unit", "mac", "mcl_or_tt")}, "same_value": bool(eq)})
    return {"a_records": len(a), "matched_by_name_key": matched, "same_value_and_unit_family": same_value, "pairs": pairs}


j_eu_ie = name_join(EU, IE)
j_eu_uk = name_join(EU, UK)
j_eu_de = name_join(EU, DE)
hc_rows = [dict(r, value=num(r["mac"]) if "None" not in r["mac"] else None, unit="Bq/L" if r["table"] == "radiological" else "mg/L") for r in HC]
np_rows = [dict(r, value=num(r["mcl_or_tt"]) if not r["mcl_or_tt"].startswith(("TT", "MRDL", "n/a")) else None, unit="mg/L") for r in NP]
j_hc_np = name_join(hc_rows, np_rows)
j_np_ecfr = name_join(np_rows, US)
# California PDF: which eCFR parameters are named in it (name presence, candidate)
ca_low = re.sub(r"\s+", " ", cat.lower())
ca_present = [r["param"] for r in US if re.sub(r"\s*\(.*?\)", "", r["param"].lower()).strip() in ca_low]
out["joins_by_name"] = {
    "eu_to_ie": {k: v for k, v in j_eu_ie.items() if k != "pairs"}, "eu_to_ie_differences": [p for p in j_eu_ie["pairs"] if not p["same_value"]][:20],
    "eu_to_uk": {k: v for k, v in j_eu_uk.items() if k != "pairs"}, "eu_to_uk_differences": [p for p in j_eu_uk["pairs"] if not p["same_value"]][:25],
    "eu_to_de": {k: v for k, v in j_eu_de.items() if k != "pairs"}, "eu_to_de_differences": [p for p in j_eu_de["pairs"] if not p["same_value"]][:25],
    "hc_to_epa_npdwr": {k: v for k, v in j_hc_np.items() if k != "pairs"}, "hc_to_epa_npdwr_pairs_sample": j_hc_np["pairs"][::6][:12],
    "epa_npdwr_to_ecfr": {k: v for k, v in j_np_ecfr.items() if k != "pairs"}, "epa_npdwr_to_ecfr_differences": [p for p in j_np_ecfr["pairs"] if not p["same_value"]][:20],
    "handcheck_pairs": {
        "eu_to_ie": [p for p in j_eu_ie["pairs"] if p["key"] in ("arsenic", "lead", "pfas total", "sum of pfas", "uranium", "benzene")],
        "eu_to_uk": [p for p in j_eu_uk["pairs"] if p["key"] in ("arsenic", "lead", "benzene", "chromium", "antimony")],
        "eu_to_de": [p for p in j_eu_de["pairs"] if p["key"] in ("arsenic", "lead", "benzene", "nitrate", "uranium", "sum of pfas")],
        "hc_to_epa_npdwr": [p for p in j_hc_np["pairs"] if p["key"] in ("arsenic", "lead", "benzene", "tetrachloroethylene", "uranium", "barium")],
        "epa_npdwr_to_ecfr": [p for p in j_np_ecfr["pairs"] if p["key"] in ("arsenic", "pfoa", "benzene", "lead", "atrazine")],
        "ca_pdf_lines": [l.strip() for l in ca_lines if re.match(r"^(Arsenic|Benzene|Alachlor|Atrazine|Uranium|Perchlorate|Chromium, Hexavalent)\b", l.strip())],
    },
    "ecfr_params_named_in_ca_pdf": {"ecfr_records": len(US), "named": len(ca_present)},
    "alias_table_entries": len(ALIAS),
}

# ---------------------------------------------------------------- CAS coverage per source (own CAS or name -> CAS mapping)
name2cas = {}
for r in US:
    if r["cas"] and cas_valid(r["cas"]):
        name2cas.setdefault(pkey(r["param"]), r["cas"])
for m in MN:
    if m["cas"]:
        name2cas.setdefault(pkey(m["param"]), m["cas"][0])
cov = {}
for label, recs in [("ecfr", US), ("epa_npdwr", NP), ("eu", EU), ("uk", UK), ("ie", IE), ("de", DE), ("hc", HC), ("mn", MN)]:
    own = sum(1 for r in recs if (r.get("cas") if isinstance(r.get("cas"), str) else r.get("cas")))
    mapped = sum(1 for r in recs if pkey(r["param"]) in name2cas)
    cov[label] = {"records": len(recs), "own_cas": own, "mapped_by_name_key_to_ecfr_or_mdh_cas": mapped}
out["cas_coverage"] = {"name_to_cas_dictionary_size": len(name2cas), "by_source": cov}

# ---------------------------------------------------------------- cross-jurisdiction overlap
J = {"US (eCFR)": {pkey(r["param"]) for r in US} | {pkey(r["param"]) for r in NP}, "EU": {pkey(r["param"]) for r in EU},
     "UK (E+W)": {pkey(r["param"]) for r in UK}, "Ireland": {pkey(r["param"]) for r in IE}, "Germany": {pkey(r["param"]) for r in DE}, "Canada": {pkey(r["param"]) for r in HC},
     "Minnesota": {pkey(m["param"]) for m in MN}}
cnt = collections.Counter(k for s in J.values() for k in s)
out["overlap"] = {"keys_per_jurisdiction": {k: len(v) for k, v in J.items()}, "distinct_keys": len(cnt),
                  "keys_in_n_jurisdictions": dict(sorted(collections.Counter(cnt.values()).items())),
                  "keys_in_all": sorted(k for k, n in cnt.items() if n == len(J)), "keys_in_5_or_more": sorted(k for k, n in cnt.items() if n >= 5)}


def pick(recs, key, fields):
    return [{f: r.get(f) for f in fields} for r in recs if pkey(r["param"]) == key]


heads = {}
for key in ("arsenic", "lead", "pfoa", "benzene", "nitrate", "trichloroethylene", "uranium"):
    heads[key] = {"US_ecfr": pick(US, key, ("param", "limit_type", "value_text", "unit", "citation")),
                  "US_npdwr": pick(NP, key, ("param", "mclg", "mcl_or_tt")),
                  "EU": pick(EU, key, ("param", "value_text", "unit")), "UK": pick(UK, key, ("param", "value_text", "unit")),
                  "IE": pick(IE, key, ("param", "value_text", "unit")), "DE": pick(DE, key, ("param", "value_text", "unit", "notes")), "CA_HC": pick(HC, key, ("param", "mac", "other")),
                  "MN": pick(MN, key, ("param", "cas", "value_type", "values"))}
heads["pfas_group_limits"] = {"EU": [r for r in EU if "PFAS" in r["param"]], "IE": [r for r in IE if "PFAS" in r["param"]],
                              "CA_HC": [r for r in HC if "PFAS" in r["param"]], "DE": [r for r in DE if "PFAS" in r["param"]], "UK_schedule_1": [r for r in UK if "PFAS" in r["param"]]}
out["headline_parameters"] = heads

S.write(__file__, out)
