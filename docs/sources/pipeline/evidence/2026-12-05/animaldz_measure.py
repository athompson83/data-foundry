#!/usr/bin/env python3
"""Round 39 (2026-12-05): animal-disease-outbreaks. Writes animaldz_measure.json. Stdlib plus the `pdftotext` binary.

Sources measured live:
  Poland, Glowny Inspektorat Weterynarii (GIW, wetgiw.gov.pl): the ASF page's 2026 wild-boar outbreak workbooks (English
    versions; each row carries the ADIS outbreak number, the national reference, municipality, coordinates, date and
    count), the 2026 ASF-in-pigs PDF, and the HPAI 2026/27 season PDF (served from the GIW SharePoint share linked on
    the bird-flu page; it lists "Nr ADIS ogniska" next to the national outbreak number).
  EU ADIS current-year outbreak PDF (European Commission DG SANTE), parsed with the round-36 text decoder.
  GIW terms: the BIP re-use page and the site's legal-notice page.
Join measured (declared): the ADIS number GIW prints on each row -> the ADIS outbreak reference in the ADIS report,
  then checked against the municipality list of the ADIS block that carries the reference.

No personal data: GIW rows hold no keeper names; only references, municipality/locality names, dates and counts are kept.
"""
import collections, datetime, http.cookiejar, json, os, random, re, subprocess, sys, tempfile, time, urllib.parse, urllib.request, zlib, hashlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as s
from termslib import check, visible

out = {"run_date": "2026-12-05"}
RETRIED = []


def getr(name, url, tries=4):
    """s.get with retries: wetgiw.gov.pl answered HTTP 503 to some consecutive downloads on 2026-12-05."""
    import urllib.error
    for i in range(tries):
        try:
            return s.get(name, url)
        except urllib.error.HTTPError as e:
            if e.code < 500 or i == tries - 1:
                raise
            RETRIED.append({"name": name, "http_status": e.code})
            time.sleep(10 * (i + 1))

# ---------------- terms ----------------
out["terms"] = {
    "giw_reuse": check("giw_reuse.html", "https://bip.wetgiw.gov.pl/743---ponowne-wykorzystanie-informacji",
                       ["w celach komercyjnych lub niekomercyjnych, innych niż pierwotny publiczny cel dla którego informacja została wytworzona"],
                       ["komercyjn", "ponowne"]),
    "giw_legal_notice": check("giw_legal.html", "https://www.wetgiw.gov.pl/main/zastrzezenia",
                              ["Copyright Główny Inspektorat Weterynarii. Wszelkie prawa zastrzeżone."], ["prawa"]),
}

# ---------------- GIW ASF page ----------------
page = s.get("giw_asf_page.html", "https://www.wetgiw.gov.pl/nadzor-weterynaryjny/asf-w-polsce").decode("utf-8", "replace")
start = page.find("ASF - ogniska u dzików 2026")
stop = page.find("kategoria:", start + 30)
section = page[start:stop]
en_links = list(dict.fromkeys(re.findall(r'href="(https://www\.wetgiw\.gov\.pl/download/ASF-outbreaks[^"]+\.xlsx)"', section)))
pl_links = list(dict.fromkeys(re.findall(r'href="(https://www\.wetgiw\.gov\.pl/download/[^"]+\.xlsx)"', section)))
out["giw_asf_page"] = {"wild_boar_2026_files_listed": len(pl_links), "english_files": len(en_links),
                       "pig_outbreak_pdfs_listed": len(set(re.findall(r'download/Ogniska-[Aa][Ss][Ff][^"]*\.pdf', page)))}


def xdate(v):
    try:
        return (datetime.date(1899, 12, 30) + datetime.timedelta(days=int(float(v)))).isoformat()
    except ValueError:
        return None


boar = {}
desc = collections.Counter()
voiv = collections.Counter()
for i, u in enumerate(en_links):
    rows = s.xlsx_rows(getr(f"giw_boar_{i:02d}.xlsx", u))
    for r in rows:
        if not r or not re.fullmatch(r"\s*\d{4}-\d{5}\s*", r[0] or ""):
            continue
        r = r + [""] * (13 - len(r))
        adis = r[0].strip()
        boar[adis] = {"adis_no": adis, "national_ref": r[1].strip(), "voivodeship": r[3].strip(), "district": r[4].strip(),
                      "municipality": r[5].strip(), "locality": re.sub(r"\s+", " ", r[6]).strip(), "zone": r[7].strip(),
                      "lat": r[8].strip(), "lon": r[9].strip(), "confirmed": xdate(r[10]), "positive": r[11].strip(),
                      "description": r[12].strip(), "file": u.rsplit("/", 1)[1]}
        desc[r[12].strip().lower()] += 1
        voiv[r[3].strip()] += 1
dates = sorted(v["confirmed"] for v in boar.values() if v["confirmed"])
out["giw_wild_boar_2026"] = {"rows_with_adis_number": len(boar), "distinct_national_refs": len({v["national_ref"] for v in boar.values()}),
                             "with_coordinates": sum(1 for v in boar.values() if v["lat"] and v["lon"]),
                             "confirmation_date_range_2026": [min(d for d in dates if d[:4] == "2026"), max(d for d in dates if d[:4] == "2026")],
                             "dates_outside_2026": sorted(d for d in dates if d[:4] != "2026"),
                             "voivodeships": len(voiv), "top_voivodeships": voiv.most_common(5),
                             "description_values": desc.most_common(8)}


def pdftext(body):
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(body)
        f.flush()
        return subprocess.run(["pdftotext", "-layout", f.name, "-"], capture_output=True, text=True).stdout


pigs = pdftext(s.get("giw_pigs_2026.pdf", "https://www.wetgiw.gov.pl/download/Ogniska-ASF-u-swin-w-2026,5634.pdf"))
pig_rows = re.findall(r"^\s*(\d{1,3})\s+\S+.*?(\d{2}\.\d{2}\.2026)", pigs, flags=re.M)
out["giw_pigs_2026_pdf"] = {"outbreak_rows": len(pig_rows), "date_range": [min(d for _, d in pig_rows), max(d for _, d in pig_rows)] if pig_rows else None,
                            "has_adis_column": "ADIS" in pigs}


# ---------------- GIW HPAI season PDF via the public SharePoint share link ----------------
def sharepoint(link):
    """Anonymous share link: the first GET sets a FedAuth cookie for the shared item, then download.aspx serves it."""
    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    op.addheaders = [("User-Agent", s.UA)]
    with op.open(link, timeout=60) as r:
        landing = r.geturl()
        r.read()
    time.sleep(1)
    path = urllib.parse.parse_qs(urllib.parse.urlparse(landing).query)["id"][0]
    dl = "https://iwgiw.sharepoint.com/sites/hpai/_layouts/15/download.aspx?SourceUrl=" + urllib.parse.quote(path)
    with op.open(dl, timeout=120) as r:
        body = r.read()
    time.sleep(1)
    s.FETCHED["giw_hpai_season.pdf"] = {"url": link, "served_path": path, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}
    return body


bird = s.get("giw_birdflu_page.html", "https://www.wetgiw.gov.pl/nadzor-weterynaryjny/grypa-ptakow").decode("utf-8", "replace")
m = re.search(r'href="(https://iwgiw\.sharepoint\.com/[^"]+)"[^>]*>\s*Sezon jesienno-zimowy 2026/2027', bird)
hpai_rows = []
if m:
    t = pdftext(sharepoint(m.group(1).replace("&amp;", "&")))
    upd = re.search(r"Aktualizacja na dzień:\s*(\S+)", t)
    for mm in re.finditer(r"(PL-HPAI\(P\)-2026-\d{5})\s+(\d+)\s+(\S+)\s+(\S+)\s+(.+?)\s{2,}(.+?)\s*$", t, flags=re.M):
        hpai_rows.append({"adis_ref": mm.group(1), "national_no": mm.group(2), "voivodeship": mm.group(3), "district": mm.group(4),
                          "municipality": mm.group(5).strip(), "locality": mm.group(6).strip()})
    out["giw_hpai_season_pdf"] = {"share_link_found": True, "updated": upd.group(1) if upd else None, "rows": hpai_rows}
else:
    out["giw_hpai_season_pdf"] = {"share_link_found": False}


# ---------------- ADIS current-year report (decoder from evidence/2026-11-15/ahd_measure.py) ----------------
def pdf_items(b):
    pages = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", b, re.S):
        try:
            d = zlib.decompress(m.group(1))
        except Exception:
            continue
        if b"Tj" not in d:
            continue
        items = []
        for bt in re.findall(rb"BT(.*?)ET", d, re.S):
            mm = re.search(rb"([\d.]+) ([\d.]+) Td", bt)
            if not mm:
                continue
            st = "".join("".join(chr(int(h[i:i + 4], 16) + 29) for i in range(0, len(h), 4))
                         for h in (x.decode() for x in re.findall(rb"<([0-9a-f]+)>Tj", bt)))
            items.append((float(mm.group(1)), float(mm.group(2)), st))
        pages.append(items)
    return pages


REF = re.compile(r"(?<![A-Z])([A-Z]{2})-([A-Z]+(?:\((?:NON-)?P\))?)-(\d{4})-(\d{5})(?!\d)")


def adis_blocks(pages):
    blocks = []
    for items in pages:
        if not any("administrative division" in st for _, _, st in items):
            continue
        header_y = max(y for x, y, st in items if st.startswith("Country")) if any(st.startswith("Country") for _, _, st in items) else 9999
        body = sorted([it for it in items if it[1] < header_y - 10], key=lambda t: (-t[1], t[0]))
        ys = sorted({round(y, 1) for _, y, _ in body}, reverse=True)
        groups, cur, last = [], [], None
        for y in ys:
            if last is not None and last - y > 12:
                groups.append(cur)
                cur = []
            cur.append(y)
            last = y
        if cur:
            groups.append(cur)
        xs_admin = [x for x, _, st in items if st.startswith("Administrative")]
        admin_x = (xs_admin[0] - 15) if xs_admin else 480
        xs_sp = [x for x, _, st in items if st.startswith("Species")]
        species_x = (xs_sp[0] - 15) if xs_sp else admin_x - 60
        for g in groups:
            gi = [it for it in body if round(it[1], 1) in g]
            mid = "".join(st for x, y, st in sorted(gi, key=lambda t: (-t[1], t[0])) if 100 < x < species_x)
            admins, buf = [], []
            for x, y, st in sorted([it for it in gi if it[0] >= admin_x], key=lambda t: -t[1]):
                if st.strip():
                    buf.append(st.strip())
                elif buf:
                    admins.append(" ".join(buf))
                    buf = []
            if buf:
                admins.append(" ".join(buf))
            refs = ["-".join(m) for m in REF.findall(mid.replace(" ", ""))]
            blocks.append({"text": mid[:60], "refs": refs, "admins": admins})
    return blocks


def ascii_key(name):
    """ADIS's decoder garbles Polish diacritics, so compare on the ASCII letters only (Morąg -> morg, ADIS 'Moräg' -> morg)."""
    name = re.sub(r"\s*\((rural|urban)\)\s*$", "", name)
    name = re.sub(r"^(miasto|gmina)\s+", "", name.strip(), flags=re.I)
    return "".join(ch for ch in name.lower() if "a" <= ch <= "z")


adis_body = s.get("adis_current_year.pdf", "https://webgate.ec.europa.eu/tracesnt/adis/public/notification/outbreaks-current-year-report")
pages = pdf_items(adis_body)
blocks = adis_blocks(pages)
period = re.search(r"Reporting period: (\S+) - (\S+)", " ".join(st for p in pages[:1] for _, _, st in p))
# A long block continues over several line groups; a continuation group starts with a reference and inherits the
# disease label of the last labelled group with the same country-disease prefix (e.g. PL-ASF).
ref_block, group_of, group_admins, last_label = {}, [], collections.defaultdict(set), {}
for i, bl in enumerate(blocks):
    prefix = bl["refs"][0].rsplit("-", 2)[0] if bl["refs"] else None
    own = re.match(r"([A-Za-z][^,]*?)\s*(?=[A-Z]{2}-[A-Z])", bl["text"])
    if prefix and own:
        last_label[prefix] = own.group(1).strip()
    key = (prefix, last_label.get(prefix, ""))
    group_of.append(key)
    group_admins[key] |= {ascii_key(a) for a in bl["admins"]}
    for r in bl["refs"]:
        ref_block[r] = (i, key[1])
pl_asf = [r for r in ref_block if r.startswith("PL-ASF-2026-")]
out["adis_current_year"] = {"bytes": len(adis_body), "pages": len(pages), "reporting_period": period.groups() if period else None,
                            "references": len(ref_block), "pl_asf_refs": len(pl_asf),
                            "pl_asf_wild_boar_refs": sum(1 for r in pl_asf if "wild boar" in ref_block[r][1]),
                            "pl_hpai_poultry_refs": sum(1 for r in ref_block if r.startswith("PL-HPAI(P)-2026-"))}


end = datetime.datetime.strptime(period.group(2), "%d/%m/%Y").date().isoformat() if period else "9999-12-31"
in_window = {k: v for k, v in boar.items() if v["confirmed"] and v["confirmed"] <= end}
matched, muni_ok, muni_own, species_ok = [], 0, 0, 0
for k, v in in_window.items():
    ref = "PL-ASF-" + k
    if ref in ref_block:
        bi, lab = ref_block[ref]
        own = ascii_key(v["municipality"]) in {ascii_key(a) for a in blocks[bi]["admins"]}
        ok = ascii_key(v["municipality"]) in group_admins[group_of[bi]]
        muni_own += own
        muni_ok += ok
        species_ok += "wild boar" in lab
        matched.append({**v, "adis_ref": ref, "adis_block_label": lab, "municipality_in_adis_block": own, "municipality_in_adis_disease_section": ok})
out["join_giw_adis_number"] = {"giw_rows_confirmed_within_adis_period": len(in_window), "matched_adis_reference": len(matched),
                               "matched_in_wild_boar_block": species_ok, "municipality_listed_in_own_adis_line_block": muni_own, "municipality_listed_in_adis_disease_section": muni_ok,
                               "giw_rows_after_adis_period": len(boar) - len(in_window)}
out["join_giw_hpai_season"] = [{**r, "in_adis_current_year": r["adis_ref"] in ref_block} for r in hpai_rows]

random.seed(20261205)
sample = random.sample(matched, min(20, len(matched)))
out["handcheck_pairs"] = [{k: p[k] for k in ("adis_ref", "national_ref", "voivodeship", "municipality", "locality", "confirmed",
                                              "positive", "description", "adis_block_label", "municipality_in_adis_block", "municipality_in_adis_disease_section")} for p in sample]

out["retried"] = RETRIED
s.write(__file__, out)
