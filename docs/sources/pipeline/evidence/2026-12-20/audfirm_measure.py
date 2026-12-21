"""Round 44 (2026-12-20) scout: audit-firm-registry (registered public-company audit firms and their issuer
engagements). Stdlib only.

Run from this directory: SCOUT_CACHE=<dir> python3 audfirm_measure.py  -> audfirm_measure.json

Members measured live:
  1. PCAOB Form AP / AuditorSearch bulk file (FirmFilings.zip, "updated daily"): engagements by firm ID and issuer CIK.
  2. PCAOB inspection data sets (firm-level CSV with the report PDF URL, Part I.A and Part I.B flat files) and a
     seeded sample of the inspection report PDFs (free text), read with the round 42 stdlib PDF text extractor.
  3. SEC EDGAR 10-K / 20-F / 40-F inline XBRL cover facts dei:AuditorName, dei:AuditorFirmId, dei:AuditorLocation for a
     seeded sample of the issuers in the round 43 sec-8k-events Item 4.01 sample (sec8k_assess.json).
  4. UK Register of Statutory Auditors (auditregister.org.uk, all firms in one listing) plus a seeded sample of firm
     detail pages, matched by name to the PCAOB firms whose country is the United Kingdom.
  5. CPAB participating audit firms list (one page), counted and name-matched only (terms forbid business use).
Status checks: PCAOB RASR firm search (registration status). Terms pages are read with termslib.

Personal data: Form AP names engagement partners and the signer (with phone and e-mail). This script counts those
fields and never copies a person's name, phone or e-mail into the output. UK register detail pages list individuals;
only the firm name, registration number, RSB and main-office town are read.
"""
import csv, datetime, html, io, json, os, random, re, statistics, zipfile, zlib
from collections import Counter, defaultdict

import scoutlib
from scoutlib import get, status, try_get, write
import termslib

out = {"round": "2026-12-20", "dataset": "audit-firm-registry"}
HERE = os.path.dirname(os.path.abspath(__file__))


def text(markup):
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", markup, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()


LEGAL = {"LLP", "LLC", "PLLC", "PC", "INC", "LTD", "LIMITED", "PA", "LP", "CPA", "CPAS", "SC", "PAC", "PLC", "CO",
         "CHARTERED", "ACCOUNTANTS", "PROFESSIONAL", "CORPORATION", "THE"}


def nn(s):
    """Normalised firm name: upper case, & -> AND, no parenthetical, no punctuation, no legal-form tokens."""
    s = re.sub(r"\(.*?\)", " ", (s or "").upper()).replace("&", " AND ").replace(".", "").replace(",", " ")
    toks = [t for t in re.sub(r"[^A-Z0-9]+", " ", s).split() if t not in LEGAL]
    return " ".join(toks)


def mdy(s):
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", s or "")
    return f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}" if m else None


def med(n):
    return statistics.median(n) if n else None


def pdf_text(b):
    """Text of a simple PDF: WinAnsi fonts and Identity-H fonts with ToUnicode (round 42 extractor, fincomp_measure.py)."""
    objs = {}
    for m in re.finditer(rb"(\d+) 0 obj(.*?)endobj", b, flags=re.S):
        objs[int(m.group(1))] = m.group(2)
    for k, v in list(objs.items()):
        if b"/ObjStm" in v:
            st = re.search(rb"stream\r?\n(.*)\r?\nendstream", v, flags=re.S)
            first = re.search(rb"/First (\d+)", v)
            try:
                d = zlib.decompress(st.group(1))
            except Exception:
                continue
            nums = list(map(int, d[: int(first.group(1))].split()))
            offs = nums[1::2] + [len(d) - int(first.group(1))]
            for i in range(0, len(nums), 2):
                objs.setdefault(nums[i], d[int(first.group(1)) + nums[i + 1]: int(first.group(1)) + offs[i // 2 + 1]])

    def stream(o):
        st = re.search(rb"stream\r?\n(.*?)\r?\nendstream", objs.get(o, b""), flags=re.S)
        if not st:
            return b""
        try:
            return zlib.decompress(st.group(1))
        except Exception:
            return st.group(1)

    cmaps = {}

    def cmap(o):
        if o in cmaps:
            return cmaps[o]
        d, mp = stream(o), {}
        for blk in re.findall(rb"beginbfchar(.*?)endbfchar", d, flags=re.S):
            for a, u in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", blk):
                mp[int(a, 16)] = bytes.fromhex(u.decode()).decode("utf-16-be", "replace")
        for blk in re.findall(rb"beginbfrange(.*?)endbfrange", d, flags=re.S):
            for a, z, arr in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*\[([^\]]*)\]", blk):
                for i, u in enumerate(re.findall(rb"<([0-9A-Fa-f]+)>", arr)):
                    mp[int(a, 16) + i] = bytes.fromhex(u.decode()).decode("utf-16-be", "replace")
            for a, z, u in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", blk):
                base = int(u, 16)
                for i, c in enumerate(range(int(a, 16), int(z, 16) + 1)):
                    mp[c] = chr(base + i)
        cmaps[o] = mp
        return mp

    fonts = {}
    for v in objs.values():
        for fd_ in re.findall(rb"/Font\s*<<(.*?)>>", v, flags=re.S):
            for nm, o in re.findall(rb"/([\w.+-]+)\s+(\d+) 0 R", fd_):
                fo = objs.get(int(o), b"")
                tu = re.search(rb"/ToUnicode (\d+) 0 R", fo)
                fonts.setdefault(nm, ("cid", cmap(int(tu.group(1)))) if (b"Identity" in fo and tu) else ("ansi", None))
    pages = []
    for v in objs.values():
        if re.search(rb"/Type\s*/Page[^s]", v):
            c = re.search(rb"/Contents\s*(\[[^\]]*\]|\d+ 0 R)", v)
            if c:
                pages.append([int(x) for x in re.findall(rb"(\d+) 0 R", c.group(1))])
    out_t = []
    tok = re.compile(rb"\((?:\\.|[^\\)])*\)|<[0-9A-Fa-f\s]*>|\[|\]|/[\w.+-]+|-?\d*\.?\d+|[A-Za-z\'\"*]+")
    for conts in pages:
        data = b"".join(stream(o) for o in conts)
        font, stack, last_y = ("ansi", None), [], None
        for t in tok.findall(data):
            if t.startswith(b"/"):
                stack.append(t)
            elif t in (b"Tf",):
                nm = stack[-2][1:] if len(stack) >= 2 else b""
                font = fonts.get(nm, ("ansi", None))
                stack = []
            elif t in (b"Tj", b"TJ", b"'", b'"'):
                s = ""
                for x in stack:
                    if x.startswith(b"("):
                        raw = re.sub(rb"\\([nrtbf()\\]|[0-7]{1,3})", lambda m: {b"n": b"\n", b"r": b"", b"t": b" ", b"b": b"", b"f": b"", b"(": b"(", b")": b")", b"\\": b"\\"}.get(m.group(1), bytes([int(m.group(1), 8) & 255]) if m.group(1)[:1].isdigit() else m.group(1)), x[1:-1])
                        if font[0] == "cid":
                            s += "".join(font[1].get(int.from_bytes(raw[i:i + 2], "big"), "") for i in range(0, len(raw) - 1, 2))
                        else:
                            s += raw.decode("cp1252", "replace")
                    elif x.startswith(b"<"):
                        h = re.sub(rb"\s", b"", x[1:-1])
                        if font[0] == "cid":
                            s += "".join(font[1].get(int(h[i:i + 4], 16), "") for i in range(0, len(h) - 3, 4))
                        else:
                            s += bytes.fromhex(h.decode()).decode("cp1252", "replace")
                    elif re.fullmatch(rb"-?\d*\.?\d+", x) and float(x) < -180:
                        s += " "
                out_t.append(s)
                stack = []
            elif t in (b"Tm", b"Td", b"TD", b"T*"):
                try:
                    y = float(stack[-1]) if t == b"Tm" else (last_y + float(stack[-1]) if t != b"T*" else None)
                except (ValueError, IndexError, TypeError):
                    y = None
                if y is None or last_y is None or abs(y - last_y) > 1:
                    out_t.append("\n")
                last_y = y
                stack = []
            elif t in (b"[", b"]"):
                continue
            else:
                stack.append(t)
    return re.sub(r"[ \t]+", " ", "".join(out_t))


# ---------------------------------------------------------------- 1. PCAOB Form AP (AuditorSearch bulk file)
zb = get("pcaob_formap_zip", "https://assets.pcaobus.org/firm-filings/FirmFilings.zip")
zf = zipfile.ZipFile(io.BytesIO(zb))
rd = csv.DictReader(io.TextIOWrapper(zf.open("FirmFilings.csv"), encoding="utf-8-sig", errors="replace"))
ap = list(rd)
cols = rd.fieldnames
fdates = sorted(d for d in (mdy(r["Filing Date"]) for r in ap) if d)
person_cols = [c for c in cols if re.search(r"Partner (Last|First|Middle) Name|Signed (Last|First) Name|Phone|Email", c)]
latest = [r for r in ap if r["Latest Form AP Filing"] == "1"]
firm_names = defaultdict(set)   # firm ID -> names seen (Firm Name, Firm Other Name)
firm_country = {}
for r in ap:
    firm_names[r["Firm ID"]].add(r["Firm Name"])
    if r["Firm Other Name"]:
        firm_names[r["Firm ID"]].add(r["Firm Other Name"])
    firm_country[r["Firm ID"]] = r["Firm Country"]
by_cik = defaultdict(list)
for r in latest:
    if r["Issuer CIK"]:
        by_cik[r["Issuer CIK"].lstrip("0")].append(r)
other_firm_ids = set()
for r in latest:
    for col in ("Audit Divided Information", "Audit Not Divided Percent Information"):
        if r[col].startswith("["):
            try:
                for p in json.loads(r[col]):
                    if p.get("FirmID"):
                        other_firm_ids.add(p["FirmID"])
            except ValueError:
                pass
out["pcaob_form_ap"] = {
    "zip_bytes": len(zb), "csv_member": zf.namelist(), "columns": len(cols),
    "rows": len(ap), "latest_filing_rows": len(latest), "amended_or_superseded_rows": len(ap) - len(latest),
    "distinct_firm_ids": len(firm_names), "distinct_issuer_ciks": len({r["Issuer CIK"] for r in ap if r["Issuer CIK"]}),
    "rows_issuer_cik_none": sum(1 for r in ap if r["Issuer CIK None"] == "true"),
    "filing_dates": [fdates[0], fdates[-1]], "by_filing_year": dict(sorted(Counter(d[:4] for d in fdates).items())),
    "filed_last_30_days": sum(1 for d in fdates if d >= "2026-11-20"),
    "audit_report_type": Counter(r["Audit Report Type"] for r in ap).most_common(),
    "firm_country_top": Counter(r["Firm Country"] for r in ap).most_common(10),
    "distinct_firm_countries": len({r["Firm Country"] for r in ap}),
    "with_fiscal_period_end": sum(1 for r in ap if mdy(r["Fiscal Period End Date"])),
    "with_engagement_partner_id": sum(1 for r in ap if r["Engagement Partner ID"]),
    "with_other_firms_divided": sum(1 for r in ap if r["Is Audit Divided"] == "true"),
    "with_other_firms_not_divided_info": sum(1 for r in ap if r["Audit Not Divided Percent Information"].startswith("[")),
    "with_number_of_participants": sum(1 for r in ap if r["Number of Participants"]),
    "other_participant_firm_ids_distinct": len(other_firm_ids),
    "other_participant_firm_ids_also_lead_filers": len(other_firm_ids & set(firm_names)),
    "personal_data_columns": person_cols,
    "rows_with_engagement_partner_name": sum(1 for r in ap if r["Engagement Partner Last Name"]),
    "rows_with_signer_email": sum(1 for r in ap if r["Signed Email Address"]),
}

# ---------------------------------------------------------------- 2. PCAOB inspection data sets and report PDFs
GEN = "https://pcaobus.org/docs/default-source/generated-reports/"
ins_b = get("pcaob_insp_csv", GEN + "inspection-reports-csv.csv?download=true")
ins = list(csv.DictReader(io.StringIO(ins_b.decode("utf-16"))))
p1a = list(csv.DictReader(io.StringIO(get("pcaob_part1a_csv", GEN + "part-i-a-flat-file-(csv).csv?download=true").decode("utf-8-sig"))))
p1b = list(csv.DictReader(io.StringIO(get("pcaob_part1b_csv", GEN + "part-i-b-flat-file-(csv).csv?download=true").decode("utf-8-sig"))))


def dmy(s):
    for f in ("%d-%b-%Y", "%d-%b-%y"):
        try:
            return datetime.datetime.strptime(s, f).date().isoformat()
        except ValueError:
            pass
    return None


idates = sorted(d for d in (dmy(r["Inspection Report Date"]) for r in ins) if d)
rate = [r for r in ins if re.fullmatch(r"\d+%", r["Part I.A Deficiency Rate"])]
desc = [len(r["Description in the Firm's Inspection Report"]) for r in p1a]
out["pcaob_inspections"] = {
    "reports": len(ins), "distinct_registration_ids": len({r["Registration ID"] for r in ins}),
    "report_dates": [idates[0], idates[-1]], "by_report_year": dict(sorted(Counter(d[:4] for d in idates).items())),
    "inspection_type": Counter(r["Inspection Type"] for r in ins).most_common(),
    "with_pdf_url": sum(1 for r in ins if r["PDF Inspection Report"].startswith("https://")),
    "with_numeric_part_ia_rate": len(rate),
    "part_ia_rate_100pct": sum(1 for r in rate if r["Part I.A Deficiency Rate"] == "100%"),
    "part_ia_rate_0pct": sum(1 for r in rate if r["Part I.A Deficiency Rate"] == "0%"),
    "with_qc_criticisms_public": sum(1 for r in ins if r["Includes public quality control criticisms?"] == "Yes"),
    "country_top": Counter(r["Country"] for r in ins).most_common(8),
    "registration_ids_also_in_form_ap": len({r["Registration ID"] for r in ins} & set(firm_names)),
    "part_ia_rows": len(p1a), "part_ia_reports": len({(r["Registration ID"], r["Inspection Report Date"]) for r in p1a}),
    "part_ia_audit_areas_top": Counter(r["Audit Area"] for r in p1a).most_common(8),
    "part_ia_standards_top": Counter(r["Auditing Standard"] for r in p1a).most_common(5),
    "part_ia_description_chars": {"total": sum(desc), "median": med(desc)},
    "part_ib_rows": len(p1b),
}
rng = random.Random(20261220)
recent = sorted([r for r in ins if (dmy(r["Inspection Report Date"]) or "") >= "2022-01-01"], key=lambda r: r["PDF Inspection Report"])
older = sorted([r for r in ins if (dmy(r["Inspection Report Date"]) or "9") < "2015-01-01"], key=lambda r: r["PDF Inspection Report"])
pdf_sample = rng.sample(recent, 12) + rng.sample(older, 3)
pdf_rows = []
for r in pdf_sample:
    body, err = try_get("pcaob_pdf_" + re.sub(r"\W", "_", r["Registration ID"] + "_" + (dmy(r["Inspection Report Date"]) or "")), r["PDF Inspection Report"], timeout=120)
    rec = {"registration_id": r["Registration ID"], "report_date": dmy(r["Inspection Report Date"]), "type": r["Inspection Type"],
           "csv_part_ia_audits": r["Audits With Part I.A Deficiencies"], "csv_reviewed": r["Total Audits Reviewed"], "csv_rate": r["Part I.A Deficiency Rate"]}
    if err:
        rec["error"] = err
        pdf_rows.append(rec)
        continue
    t = pdf_text(body)
    flat = re.sub(r"\s+", " ", t)
    rel = re.search(r"PCAOB RELEASE NO\.? (104-\d{4}-\d{3}[A-Z]?)", flat, flags=re.I)
    pct = re.search(r"Percentage of audits with Part I\.A deficiencies (\d+)\s?%", flat)
    n1a = re.search(r"Audits with Part I\.A deficiencies ?(\d+)", flat)
    issuers = sorted(set(re.findall(r"\bIssuer ([A-Z])\b", flat)))
    rec.update({"pdf_bytes": len(body), "text_chars": len(t), "release_no": rel.group(1) if rel else None,
                "pdf_rate": pct.group(1) + "%" if pct else None, "pdf_part_ia_audits": n1a.group(1) if n1a else None,
                "issuer_letters": len(issuers),
                "mentions_part_ia": flat.count("Part I.A"), "mentions_part_ii": flat.count("Part II")})
    rec["rate_agrees_with_csv"] = (rec["pdf_rate"] == r["Part I.A Deficiency Rate"]) if rec["pdf_rate"] else None
    # The overview table has two columns (this and the previous inspection); the first number after the label is the
    # current one. "Total audits reviewed" is not parsed: footnote markers run into its value in the extracted text.
    rec["part_ia_audits_agree_with_csv"] = (rec["pdf_part_ia_audits"] == r["Audits With Part I.A Deficiencies"]) if rec["pdf_part_ia_audits"] else None
    pdf_rows.append(rec)
ok = [x for x in pdf_rows if "error" not in x]
out["pcaob_inspection_pdf_sample"] = {
    "n": len(pdf_rows), "fetched": len(ok), "with_text": sum(1 for x in ok if x["text_chars"] > 1000),
    "text_chars_median": med([x["text_chars"] for x in ok]),
    "with_release_no": sum(1 for x in ok if x["release_no"]),
    "recent_with_pdf_rate": sum(1 for x in ok[:12] if x.get("pdf_rate")),
    "rate_agrees_with_csv": sum(1 for x in ok if x["rate_agrees_with_csv"]),
    "rate_compared": sum(1 for x in ok if x["rate_agrees_with_csv"] is not None),
    "part_ia_audits_agree_with_csv": sum(1 for x in ok if x["part_ia_audits_agree_with_csv"]),
    "part_ia_audits_compared": sum(1 for x in ok if x["part_ia_audits_agree_with_csv"] is not None),
    "records": pdf_rows,
}
out["pcaob_rasr_status"] = {"url": "https://rasr.pcaobus.org/Search/Search.aspx", "http_status": status("https://rasr.pcaobus.org/Search/Search.aspx")}

# ---------------------------------------------------------------- 3. SEC 10-K inline XBRL dei auditor facts
s8 = json.load(open(os.path.join(HERE, "..", "2026-12-19", "sec8k_assess.json")))
f401 = [f for f in s8["filings"] if f.get("item") == "4.01"]
for f in f401:
    f["cik"] = re.search(r"/edgar/data/(\d+)/", f["url"]).group(1)
ciks = sorted({f["cik"] for f in f401}, key=int)
sec_sample = sorted(rng.sample(ciks, 50), key=int)
dei_rows = []
for cik in sec_sample:
    body, err = try_get(f"sec_sub_{cik}", f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json")
    if err:
        dei_rows.append({"cik": cik, "error": "submissions " + err})
        continue
    rec = json.loads(body)["filings"]["recent"]
    idx = [i for i, fm in enumerate(rec["form"]) if fm in ("10-K", "20-F", "40-F")]
    if not idx:
        dei_rows.append({"cik": cik, "annual_report": None})
        continue
    i = idx[0]
    acc = rec["accessionNumber"][i]
    url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{rec['primaryDocument'][i]}"
    doc, err = try_get(f"sec_doc_{cik}", url, timeout=180)
    row = {"cik": cik, "form": rec["form"][i], "filing_date": rec["filingDate"][i], "report_date": rec["reportDate"][i], "url": url}
    if err:
        row["error"] = "document " + err
        dei_rows.append(row)
        continue
    s = doc.decode("utf-8", "replace")
    for tag in ("AuditorName", "AuditorFirmId", "AuditorLocation", "DocumentPeriodEndDate"):
        m = re.search(r'<ix:nonNumeric[^>]*name="dei:' + tag + r'"[^>]*>(.*?)</ix:nonNumeric>', s, flags=re.S | re.I)
        row[tag] = text(m.group(1)) if m else None
    row["inline_xbrl"] = "ix:nonNumeric" in s or "ix:nonnumeric" in s
    dei_rows.append(row)
dei_ok = [r for r in dei_rows if "error" not in r and r.get("form")]
out["sec_dei"] = {
    "issuers_in_8k_401_sample": len(ciks), "sampled": len(sec_sample),
    "with_annual_report": len(dei_ok), "inline_xbrl": sum(1 for r in dei_ok if r["inline_xbrl"]),
    "with_auditor_name": sum(1 for r in dei_ok if r["AuditorName"]),
    "with_auditor_firm_id": sum(1 for r in dei_ok if r["AuditorFirmId"]),
    "with_auditor_location": sum(1 for r in dei_ok if r["AuditorLocation"]),
    "firm_id_numeric": sum(1 for r in dei_ok if re.fullmatch(r"\d{1,5}", (r["AuditorFirmId"] or "").strip())),
    "forms": Counter(r["form"] for r in dei_ok).most_common(),
    "filing_dates": [min(r["filing_date"] for r in dei_ok), max(r["filing_date"] for r in dei_ok)] if dei_ok else None,
    "errors": [r for r in dei_rows if "error" in r],
}

# ---------------------------------------------------------------- Join A: SEC dei AuditorFirmId = PCAOB Form AP firm ID (+ issuer CIK)
ja = []
for r in dei_ok:
    fid = (r["AuditorFirmId"] or "").strip().lstrip("0")
    if not fid:
        continue
    aps = by_cik.get(r["cik"], [])
    same = [a for a in aps if a["Firm ID"] == fid]
    per = (r.get("DocumentPeriodEndDate") or "")
    ja.append({"cik": r["cik"], "firm_id": fid, "firm_id_in_form_ap": fid in firm_names,
               "form_ap_rows_for_cik": len(aps), "form_ap_rows_cik_and_firm": len(same),
               "fiscal_period_match": any(mdy(a["Fiscal Period End Date"]) == r["report_date"] for a in same),
               "dei_name": r["AuditorName"], "form_ap_names": sorted(firm_names.get(fid, [])),
               "name_normalised_equal": nn(r["AuditorName"]) in {nn(n) for n in firm_names.get(fid, [])}})
out["join_sec_dei_to_form_ap"] = {
    "dei_with_firm_id": len(ja),
    "firm_id_in_form_ap": sum(1 for x in ja if x["firm_id_in_form_ap"]),
    "cik_and_firm_id_in_form_ap": sum(1 for x in ja if x["form_ap_rows_cik_and_firm"]),
    "cik_firm_id_and_fiscal_period_end": sum(1 for x in ja if x["fiscal_period_match"]),
    "dei_name_equals_form_ap_name_normalised": sum(1 for x in ja if x["name_normalised_equal"]),
    "records": ja,
}

# ---------------------------------------------------------------- Join B: 8-K Item 4.01 auditor names -> PCAOB firm ID (candidate)
name_index = defaultdict(set)
for fid, names in firm_names.items():
    for n in names:
        name_index[nn(n)].add(fid)
for r in ins:
    name_index[nn(r["Firm Names"])].add(r["Registration ID"])
jb = []
for f in f401:
    for role in ("former_auditor", "new_auditor"):
        nm = f.get(role)
        if not nm:
            continue
        ids = sorted(name_index.get(nn(nm), set()), key=int)
        cik_ids = {a["Firm ID"] for a in by_cik.get(f["cik"], [])}
        chosen = [i for i in ids if i in cik_ids] if len(ids) > 1 else ids
        if len(chosen) != 1:
            chosen = ids if len(ids) == 1 else chosen
        rec = {"adsh": f["adsh"], "cik": f["cik"], "file_date": f["file_date"], "role": role, "name": nm,
               "candidate_firm_ids": ids, "resolved_firm_id": chosen[0] if len(chosen) == 1 else None}
        fid = rec["resolved_firm_id"]
        rows = [a for a in by_cik.get(f["cik"], []) if a["Firm ID"] == fid] if fid else []
        rec["form_ap_rows_cik_and_firm"] = len(rows)
        rec["form_ap_last_filing_cik_and_firm"] = max((mdy(a["Filing Date"]) for a in rows), default=None)
        jb.append(rec)


def jb_stats(role):
    x = [r for r in jb if r["role"] == role]
    return {"names": len(x), "matched_any_firm_id": sum(1 for r in x if r["candidate_firm_ids"]),
            "resolved_one_firm_id": sum(1 for r in x if r["resolved_firm_id"]),
            "ambiguous": sum(1 for r in x if len(r["candidate_firm_ids"]) > 1),
            "resolved_and_confirmed_by_form_ap_cik": sum(1 for r in x if r["form_ap_rows_cik_and_firm"]),
            "unmatched_names": sorted({r["name"] for r in x if not r["candidate_firm_ids"]})}


out["join_8k_401_names_to_pcaob"] = {"filings": len(f401), "former": jb_stats("former_auditor"), "new": jb_stats("new_auditor"), "records": jb}

# 10-K dei auditor versus the 8-K change (same publisher; consistency check, not a cross-publisher join)
by8 = defaultdict(list)
for r in jb:
    by8[r["cik"]].append(r)
cmp_ = []
for r in dei_ok:
    fid = (r["AuditorFirmId"] or "").strip().lstrip("0")
    ev = by8.get(r["cik"], [])
    if not fid or not ev:
        continue
    former = {e["resolved_firm_id"] for e in ev if e["role"] == "former_auditor" and e["resolved_firm_id"]}
    new = {e["resolved_firm_id"] for e in ev if e["role"] == "new_auditor" and e["resolved_firm_id"]}
    eight = min(e["file_date"] for e in ev)
    cmp_.append({"cik": r["cik"], "tenk_filed": r["filing_date"], "eightk_filed": eight, "tenk_firm_id": fid,
                 "equals_former": fid in former, "equals_new": fid in new, "tenk_after_8k": r["filing_date"] > eight})
out["tenk_vs_8k_change"] = {
    "compared": len(cmp_),
    "tenk_before_8k_equals_former": sum(1 for c in cmp_ if not c["tenk_after_8k"] and c["equals_former"]),
    "tenk_before_8k": sum(1 for c in cmp_ if not c["tenk_after_8k"]),
    "tenk_after_8k_equals_new": sum(1 for c in cmp_ if c["tenk_after_8k"] and c["equals_new"]),
    "tenk_after_8k": sum(1 for c in cmp_ if c["tenk_after_8k"]),
    "records": cmp_,
}

# ---------------------------------------------------------------- 4. UK Register of Statutory Auditors
ARU = "https://www.auditregister.org.uk"
lst = get("uk_register_all", f"{ARU}/firm?pageNumber=0&pageSize=4000&orderBy=ASC").decode("utf-8", "replace")
uk = []
for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", lst, flags=re.S):
    a = re.search(r'href="/firm/firmdetails/(\d+)"[^>]*>(.*?)</a>', tr, flags=re.S)
    tds = [text(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, flags=re.S)]
    if a and tds:
        uk.append({"id": a.group(1), "rsb": tds[0], "name": text(a.group(2)), "row": " | ".join(tds)})
upd = re.search(r"Updated: ([A-Za-z]+ \d+ [A-Za-z]+ \d{4})", text(lst))
uk_index = defaultdict(set)
for u in uk:
    uk_index[nn(u["name"])].add(u["id"])
    tn = re.search(r"Trading Name Of: (.*)$", u["row"])
    if tn:
        uk_index[nn(tn.group(1))].add(u["id"])
out["uk_register"] = {
    "rows": len(uk), "distinct_detail_ids": len({u["id"] for u in uk}), "updated": upd.group(1) if upd else None,
    "by_rsb": Counter(u["rsb"] for u in uk).most_common(),
    "trading_name_rows": sum(1 for u in uk if "Trading Name Of:" in u["row"]),
}
# PCAOB firms in the United Kingdom: lead auditors (Firm Country) and other participants named in Form AP.
uk_firms = defaultdict(lambda: {"names": set(), "cities": set(), "as": set()})
for a in latest:
    if a["Firm Country"] == "United Kingdom":
        f = uk_firms[a["Firm ID"]]
        f["names"].add(a["Firm Name"]); f["cities"].add(a["Firm Issuing City"]); f["as"].add("lead")
    for col in ("Audit Divided Information", "Audit Not Divided Percent Information"):
        if a[col].startswith("["):
            try:
                parts = json.loads(a[col])
            except ValueError:
                continue
            for p in parts:
                if p.get("Country") == "United Kingdom" and p.get("FirmID"):
                    f = uk_firms[p["FirmID"]]
                    f["names"].add(p.get("FirmName") or p.get("AuditorName") or ""); f["cities"].add(p.get("City") or ""); f["as"].add("participant")
jc = []
for fid in sorted(uk_firms, key=int):
    f = uk_firms[fid]
    hits = set()
    for n in f["names"]:
        hits |= uk_index.get(nn(n), set())
    jc.append({"firm_id": fid, "names": sorted(n for n in f["names"] if n), "cities": sorted(c for c in f["cities"] if c),
               "role": sorted(f["as"]), "uk_register_ids": sorted(hits, key=int)})
matched = [x for x in jc if x["uk_register_ids"]]
budget = 45
for x in matched:
    x["details"] = []
    for did in x["uk_register_ids"]:
        if budget <= 0:
            break
        budget -= 1
        body, err = try_get(f"uk_firm_{did}", f"{ARU}/firm/firmdetails/{did}")
        if err:
            x["details"].append({"id": did, "error": err})
            continue
        t = text(body.decode("utf-8", "replace"))
        reg = re.search(r"Reg No: (\S+)", t)
        office = re.search(r"Main Office: (.*?) Registered By: (.*?) (?:Also|Legal Form)", t)
        x["details"].append({"id": did, "reg_no": reg.group(1) if reg else None,
                             "main_office": office.group(1) if office else None, "registered_by": office.group(2) if office else None,
                             "city_match": bool(office and any(c and c.lower() in office.group(1).lower() for c in x["cities"]))})
    x["checked"] = bool(x["details"])
    x["any_city_match"] = any(d.get("city_match") for d in x["details"])
out["join_form_ap_uk_firms_to_uk_register"] = {
    "pcaob_uk_firm_ids": len(jc), "as_lead": sum(1 for x in jc if "lead" in x["role"]),
    "matched_by_normalised_name": len(matched), "uk_register_ids_per_match": Counter(len(x["uk_register_ids"]) for x in matched).most_common(),
    "matched_and_checked": sum(1 for x in matched if x["checked"]),
    "checked_with_a_candidate_whose_main_office_is_in_the_form_ap_city": sum(1 for x in matched if x["any_city_match"]),
    "unmatched": [x["names"] for x in jc if not x["uk_register_ids"]],
    "records": jc,
}

# ---------------------------------------------------------------- 5. CPAB participating audit firms (RED; counted only)
cp = get("cpab_participating", "https://www.cpab-ccrc.ca/registration/participating-audit-firms").decode("utf-8", "replace")
cprows = []
for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", cp, flags=re.S):
    a = re.search(r"FirmNumber=(\d+)\"[^>]*>(.*?)</a>", tr, flags=re.S)
    tds = [text(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, flags=re.S)]
    if a and len(tds) >= 5:
        cprows.append({"no": a.group(1), "name": text(a.group(2)), "ris": tds[1], "offices": tds[2], "country": tds[3], "registered": tds[4]})
cp_names = {nn(r["name"]) for r in cprows}
out["cpab"] = {
    "rows": len(cprows), "distinct_firm_numbers": len({r["no"] for r in cprows}),
    "by_country_top": Counter(r["country"] for r in cprows).most_common(6),
    "names_matching_a_pcaob_firm_name": sum(1 for n in cp_names if n in name_index), "distinct_names": len(cp_names),
}

# ---------------------------------------------------------------- terms
out["terms"] = {
    "pcaob": termslib.check("terms_pcaob", "https://pcaobus.org/privacypolicy", [
        "Sell, resell or otherwise exploit for any commercial purposes, the use of or access to a Website or any portion thereof without the prior written consent of the PCAOB;",
        "Use any data mining, bots, spiders, automated tools or similar data gathering and extraction methods, directly or indirectly, on a Website or to collect any information from a Website or any other user of a Website;",
        "Subject to third-party copyright noted on the Websites, the PCAOB therefore allows, and will not assert copyright infringement claims based solely on, the use, publication, display or distribution of all or any portion of such PCAOB Public Materials.",
        "You may use the PCAOB Public Materials from the Websites explicitly made available by the PCAOB for public use, provided that you (a) keep intact all copyright and other proprietary notices;",
        "(e) make no modifications to the PCAOB Public Materials;",
    ]),
    "pcaob_auditorsearch": termslib.check("terms_pcaob_auditorsearch", "https://pcaobus.org/resources/auditorsearch", [
        "Download the entire data set (updated daily) from AuditorSearch.",
    ]),
    "cpab": termslib.check("terms_cpab", "https://www.cpab-ccrc.ca/terms", [
        "You may access and use the information contained on the CPAB website for information purposes only.",
        "You may not use or rely on the information for business purposes.",
    ]),
    "uk_register_about": termslib.check("terms_uk_register", f"{ARU}/about", [
        "If you experience any issues with the site then please contact the site administrators at ICAEW .",
        "Register of Statutory Auditors © 2026, All Rights Reserved",
    ]),
    "frc": termslib.check("terms_frc", "https://www.frc.org.uk/about-us/policies-and-procedures/disclaimer-and-copyright/", [], keywords=("reproduce",)),
    "sec": termslib.check("terms_sec", "https://www.sec.gov/about/privacy-information", [
        "Information presented on sec.gov is considered public information and may be copied or further distributed by users of the web site without the SEC’s permission.",
    ]),
}

write(__file__, out)
