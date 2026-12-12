"""Round 41 (2026-12-12) scout: nuclear-event-reports. Stdlib only (plus pdftotext for the CNSC report PDF);
run from this directory with python3 -I -B and SCOUT_CACHE set to a scratch directory.

Members measured: NRC Event Notification Reports for the last 12 months (one HTML page per day, free-text event
blocks), the NRC power reactor unit list (docket numbers), the NRC Power Reactor Status Report (365 days), the EIA
generator nuclear outages API (daily outage MW per EIA plant code and generator), the CNSC lost, stolen and found
sealed sources dataset (structured, OGL-Canada), the CNSC 2024 Regulatory Oversight Report for nuclear power
generating sites (free text PDF) and IAEA PRIS reactors for Canada. Screened, not added: INL LERSearch (Cloudflare
challenge), NRC ADAMS (proxy CONNECT 502), ASNR avis d'incident (commercial use excluded), ONR quarterly statement of
incidents (page renders no statements), IAEA NEWS (unreachable).
Joins: EN power-reactor facility, state and unit to the NRC unit list docket number (same publisher); EN SCRAM events
to the NRC status file (same publisher); EN power-reactor units and SCRAM events to EIA generator outages by site name
and unit number (cross-publisher candidate); CNSC report site names to PRIS Canadian sites (cross-publisher candidate).
Names of NRC officers, notifying individuals and patients in the event blocks are never parsed or written.
"""
import collections, datetime as dt, html, json, os, random, re, subprocess, sys, tempfile, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as S
import termslib as T

out = {"run_date": "2026-12-12"}
random.seed(20261212)
NRC = "https://www.nrc.gov"
ENB = NRC + "/documents-reports/document-collections/events-reports-associated-with/event-notification-reports/"


def vis(b):
    t = b.decode("utf-8", "replace")
    t = t[t.find("<main"):] if "<main" in t else t
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", t, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()


def mdy(s):
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", (s or "").strip())
    return f"{m.group(3)}-{m.group(1)}-{m.group(2)}" if m else None


# --- 1. NRC Event Notification Reports, last 12 months ------------------------------------------------------------
days = []
for y in (2025, 2026):
    idx = S.get(f"en_index_{y}.html", ENB + str(y)).decode("utf-8", "replace")
    days += sorted(set(re.findall(r"event-notification-reports/%d/(\d{8})en" % y, idx)))
days = [d for d in days if "20251212" <= d <= "20261211"]
CATS = ["Non-Agreement State", "Agreement State", "Power Reactor", "Fuel Cycle Facility", "Part 21", "Hospital", "Fuel Storage Installation",
        "Non-Power Reactor", "Research Reactor", "Decommissioning", "Other Nuclear Material", "Materials", "Emergency Preparedness"]
MODES = r"Power Operation|Refueling|Hot Shutdown|Hot Standby|Cold Shutdown|Startup|Defueled|Decommissioned|Shutdown"
events, failed, empty = {}, [], 0
for d in days:
    b, err = S.try_get(f"en_{d}.html", ENB + d[:4] + "/" + d + "en")
    if b is None:
        failed.append((d, err))
        continue
    t = vis(b)
    if "No events found" in t:
        empty += 1
    parts = re.split(r"Event Number: (\d+)", t)
    for i in range(1, len(parts) - 1, 2):
        prev, en, blk = parts[i - 1], parts[i], parts[i + 1]
        if not re.fullmatch(r"5\d{4}", en):  # a bare "Event Number: 090826" inside a narrative is not an EN
            continue
        cat = next((c for c in CATS if prev.rstrip().endswith(c)), "other")
        blk = re.split(r" (?:" + "|".join(re.escape(c) for c in CATS) + r")$", blk)[0]
        f = lambda rx: (re.search(rx, blk) or [None, None])[1]
        narrative = blk.split("Event Text", 1)[1] if "Event Text" in blk else ""
        units = re.findall(r"\[(\d)\]", f(r"Unit: ((?:\[\d*\]\s*)+)") or "")
        unit_info = []
        if "Power Reactor Unit Info" in blk:
            tab = blk.split("Current RX Mode", 1)[1].split("Event Text", 1)[0] if "Current RX Mode" in blk else ""
            for m in re.finditer(r"\b(\d) (N|M/R|A/R|M|A) (Y|N) (\d+) (" + MODES + r") (\d+) (" + MODES + r")", tab):
                unit_info.append({"unit": m.group(1), "scram": m.group(2), "crit": m.group(3), "init_pwr": int(m.group(4)), "init_mode": m.group(5),
                                  "cur_pwr": int(m.group(6)), "cur_mode": m.group(7)})
        # NRC Notified By, HQ OPS Officer and Person (Organization) name people: never captured.
        events[en] = {"en": en, "day": d, "category": cat, "facility": (f(r"Facility: (.*?) Region:") or "").strip() or None,
                      "licensee": (f(r"Licensee: (.*?) Region:") or "").strip() or None, "rep_org": (f(r"Rep Org: (.*?) Licensee:") or "").strip() or None,
                      "state": f(r"State: ([A-Z]{2})\b"), "units": units, "rx_type": (f(r"RX Type: (.*?) NRC Notified By") or "").strip() or None,
                      "docket": (f(r"Docket: (\S*) NRC Notified") or "").strip() or None, "licence_no": (f(r"License #: (.*?) Agreement:") or "").strip() or None,
                      "notification_date": mdy(f(r"Notification Date: (\S+)")), "event_date": mdy(f(r"Event Date: (\S+)")),
                      "emergency_class": (f(r"Emergency Class: (.*?) 10 CFR Section:") or "").strip() or None,
                      "cfr": (f(r"10 CFR Section: (.*?) Person \(Organization\)") or "").strip() or None,
                      "unit_info": unit_info, "narrative_chars": len(narrative),
                      "hits": {"retraction": bool(re.search(r"\bRETRACT", blk)), "update": bool(re.search(r"\* \* \* UPDATE|\bUPDATE (?:FROM|AT|ON)\b", blk)),
                               "cites_LER": bool(re.search(r"\bLER\b|licensee event report", narrative, re.I)),
                               "in_lieu_of_LER_60_day": "in lieu of" in narrative and "50.73(a)(1)" in narrative,
                               "cites_other_EN": bool(re.search(r"\bEN(?: No\.?|#)?\s*\d{5}\b", narrative)),
                               "state_event_report_id": bool(re.search(r"(?:Event Report ID|incident (?:No|number))\.?:? ?[A-Z]{2}[- ]?\d", narrative, re.I)),
                               "nuclide": bool(re.search(r"\b(?:Cs|Am|Ir|Co|Ra|Sr|I|Tc|Y|Lu|Se|Kr|H|Pu|U|Ge|F)-\d{1,3}m?\b", narrative)),
                               "gauge_or_device_maker": bool(re.search(r"\b(?:Troxler|Humboldt|CPN|InstroTek|Seaman|Thermo|Ohmart|Berthold|Vega|QSA|Varian|Elekta)\b", narrative)),
                               "serial_number": bool(re.search(r"serial (?:number|no\.?|#)", narrative, re.I)),
                               "scram_or_trip": bool(re.search(r"\bscram|reactor trip|tripped", narrative, re.I)),
                               "resident_inspector_notified": "Resident Inspector" in narrative}}
ev = list(events.values())
pr = [e for e in ev if e["category"] == "Power Reactor"]
cat_n = collections.Counter(e["category"] for e in ev)
out["nrc_events"] = {
    "index_days_in_window": len(days), "window": [days[0], days[-1]] if days else None, "pages_failed": failed, "pages_with_no_events": empty,
    "distinct_events": len(ev), "by_category": dict(cat_n.most_common()),
    "event_number_range": [min(ev, key=lambda e: int(e["en"]))["en"], max(ev, key=lambda e: int(e["en"]))["en"]] if ev else None,
    "event_date_range": [min(e["event_date"] for e in ev if e["event_date"]), max(e["event_date"] for e in ev if e["event_date"])],
    "notification_lag_days_median": sorted((dt.date.fromisoformat(e["notification_date"]) - dt.date.fromisoformat(e["event_date"])).days for e in ev if e["notification_date"] and e["event_date"])[len(ev) // 2],
    "narrative_chars_total": sum(e["narrative_chars"] for e in ev), "narrative_chars_median": sorted(e["narrative_chars"] for e in ev)[len(ev) // 2],
    "with_cfr_section": sum(1 for e in ev if e["cfr"]), "with_event_date": sum(1 for e in ev if e["event_date"]),
    "with_docket_field_value": {c: sum(1 for e in ev if e["category"] == c and e["docket"]) for c in cat_n},
    "with_licence_number": {c: sum(1 for e in ev if e["category"] == c and e["licence_no"]) for c in cat_n},
    "agreement_state_reporting_orgs": len({e["rep_org"] for e in ev if e["rep_org"]}),
    "narrative_hits": {k: sum(1 for e in ev if e["hits"][k]) for k in ev[0]["hits"]} if ev else {},
    "power_reactor": {"events": len(pr), "facilities": len({e["facility"] for e in pr}), "unit_mentions": sum(len(e["units"]) for e in pr),
                      "with_unit_info_rows": sum(1 for e in pr if e["unit_info"]),
                      "cfr_top": dict(collections.Counter((e["cfr"] or "").split(" - ")[0] for e in pr).most_common(10)),
                      "scram_codes": dict(collections.Counter(u["scram"] for e in pr for u in e["unit_info"])),
                      "events_with_scram": sum(1 for e in pr if any(u["scram"] != "N" for u in e["unit_info"])),
                      "emergency_class": dict(collections.Counter(e["emergency_class"] for e in pr))},
}
out["nrc_terms"] = T.check("nrc_disclaimer.html", "https://www.nrc.gov/about-nrc/site-disclaimer",
                           ["NRC's website constitutes a U.S. Government Work under federal copyright law and as such, it is not subject to copyright."])

# --- 2. NRC unit list (docket numbers) -----------------------------------------------------------------------------
lst = S.get("nrc_unit_list.html", NRC + "/reactors/operating/list-power-reactor-units.html").decode("utf-8", "replace")
units = []
for m in re.finditer(r'<tr><td scope="row"><p><a href="(/facilities-safety/facility-finder/reactors/[^"]+)">(.*?)</a><br>\s*(\d{8})</p></td>(.*?)</tr>', lst, re.S):
    cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip() for c in re.findall(r"<td>(.*?)</td>", m.group(4), re.S)]
    loc = cells[2] if len(cells) > 2 else ""
    st = re.search(r"\b([A-Z]{2})$", loc)
    units.append({"unit": html.unescape(re.sub(r"<[^>]+>", "", m.group(2))).strip(), "docket": m.group(3), "ref_state": st.group(1) if st else None})
out["nrc_unit_list"] = {"units": len(units), "distinct_dockets": len({u["docket"] for u in units})}

NUM = {"one": "1", "two": "2", "three": "3", "i": "1", "ii": "2", "iii": "3"}
GENERIC = {"nuclear", "power", "plant", "station", "generating", "generation", "steam", "electric", "unit", "units", "no", "the", "energy",
           "center", "clean", "atomic", "project", "and", "of", "point", "creek", "valley", "river", "island", "bay", "canyon", "mile", "cliffs",
           "peak", "bend", "county", "facility", "a", "b"}


def norm(s):
    s = (s or "").lower().replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", " ", re.sub(r"\bsaint\b", "st", s)).strip()


def site_key(name):
    w = norm(name).split()
    while w and (w[-1].isdigit() or w[-1] in NUM or w[-1] == "unit"):
        w.pop()
    return " ".join(w)


def same_site(a, b):
    ta = {t for t in site_key(a).split() if len(t) >= 3 and t not in GENERIC}
    tb = {t for t in site_key(b).split() if len(t) >= 3 and t not in GENERIC}
    sa, sb = "".join(site_key(a).split()), "".join(site_key(b).split())
    return bool(ta & tb) or (len(sa) >= 5 and sa in sb) or (len(sb) >= 5 and sb in sa)


def unit_number(name):
    m = re.search(r"(?:-|\s)(\d+)\s*$", (name or "").strip())
    return m.group(1) if m else None


hits = tot = 0
unres = collections.Counter()
for e in pr:
    e["dockets"] = {}
    for un in e["units"] or ["1"]:
        tot += 1
        c = [u for u in units if same_site(u["unit"], e["facility"] or "") and unit_number(u["unit"]) == un]
        if len(c) > 1:
            c = [u for u in c if u["ref_state"] == e["state"]] or c
        if len(c) == 1:
            hits += 1
            e["dockets"][un] = c[0]["docket"]
        else:
            unres[f"{e['facility']} {un}"] += 1
out["join_en_to_unit_list_docket"] = {"matched": hits, "total": tot, "unresolved_top": dict(unres.most_common(8)),
                                      "rule": "EN facility shares a distinctive site token with exactly one NRC unit of the same unit number (state breaks ties)"}

# --- 3. NRC Power Reactor Status Report -------------------------------------------------------------------------------
stb = S.get("nrc_status_365.txt", NRC + "/reading-rm/doc-collections/event-status/reactor-status/powerreactorstatusforlast365days.txt").decode("utf-8", "replace")
status = collections.defaultdict(dict)
for line in stb.splitlines()[1:]:
    p = line.split("|")
    if len(p) == 3 and p[2].strip().isdigit():
        dd = dt.datetime.strptime(p[0].split()[0], "%m/%d/%Y").date().isoformat()
        status[p[1].strip()][dd] = int(p[2])
st_days = sorted({d for v in status.values() for d in v})
out["nrc_status"] = {"units": len(status), "days": len(st_days), "first": st_days[0], "last": st_days[-1]}


def status_unit(fac, un):
    c = [n for n in status if same_site(n, fac) and unit_number(n) == un]
    return c[0] if len(c) == 1 else None


scr = [(e, u) for e in pr for u in e["unit_info"] if u["scram"] != "N" and e["event_date"]]
st_hit = st_tot = 0
for e, u in scr:
    n = status_unit(e["facility"], u["unit"])
    if not n or not (st_days[0] < e["event_date"] <= st_days[-1]):
        continue
    st_tot += 1
    before = [status[n][d] for d in sorted(status[n]) if d < e["event_date"]][-1:]
    after = [status[n][d] for d in sorted(status[n]) if e["event_date"] <= d <= (dt.date.fromisoformat(e["event_date"]) + dt.timedelta(days=2)).isoformat()]
    u["status_before"], u["status_after_min"] = (before[0] if before else None), (min(after) if after else None)
    st_hit += bool(after and min(after) == 0)
out["join_scram_to_status"] = {"matched": st_hit, "total": st_tot, "rule": "status report shows 0 percent power on the event date or within 2 days after, for SCRAM units in the 365-day window",
                               "scram_unit_rows": len(scr)}

# --- 4. EIA generator nuclear outages --------------------------------------------------------------------------------
EIA = "https://api.eia.gov/v2/nuclear-outages/generator-nuclear-outages/data/"
eia, off = [], 0
while True:
    q = {"api_key": "DEMO_KEY", "frequency": "daily", "data[0]": "outage", "data[1]": "capacity", "start": "2025-12-10", "end": "2026-12-11",
         "sort[0][column]": "period", "sort[0][direction]": "asc", "sort[1][column]": "facility", "sort[1][direction]": "asc",
         "sort[2][column]": "generator", "sort[2][direction]": "asc", "offset": off, "length": 5000}
    page = json.loads(S.get(f"eia_outages_{off}.json", EIA + "?" + urllib.parse.urlencode(q)))["response"]
    eia += page["data"]
    off += 5000
    if off >= int(page["total"]) or not page["data"]:
        break
gens = {(r["facility"], r["facilityName"], r["generator"]) for r in eia}
eia_out = collections.defaultdict(dict)
for r in eia:
    eia_out[(r["facility"], r["generator"])][r["period"]] = (float(r["outage"] or 0), float(r["capacity"] or 0))
out["eia_outages"] = {"rows": len(eia), "total_reported": page["total"], "generators": len(gens), "plants": len({g[0] for g in gens}),
                      "days": len({r["period"] for r in eia}), "first": min(r["period"] for r in eia), "last": max(r["period"] for r in eia),
                      "rows_with_outage_gt_0": sum(1 for r in eia if float(r["outage"] or 0) > 0)}
out["eia_terms"] = T.check("eia_copyrights.html", "https://www.eia.gov/about/copyrights_reuse.php",
                           ["U.S. government publications are in the public domain and are not subject to copyright protection."])


def eia_gen(fac, un):
    c = [g for g in gens if same_site(g[1], fac) and g[2] == un]
    return c[0] if len({(g[0], g[2]) for g in c}) == 1 else None


u_hit = u_tot = 0
for e in pr:
    for un in e["units"] or ["1"]:
        u_tot += 1
        u_hit += eia_gen(e["facility"] or "", un) is not None
sc_hit = sc_tot = 0
pairs = []
for e, u in scr:
    g = eia_gen(e["facility"], u["unit"])
    if not g or not ("2025-12-10" <= e["event_date"] <= "2026-12-10"):
        continue
    sc_tot += 1
    d0 = dt.date.fromisoformat(e["event_date"])
    win = [(d0 + dt.timedelta(days=k)).isoformat() for k in (-1, 0, 1, 2)]
    vals = [eia_out[(g[0], g[2])].get(d) for d in win]
    ok = any(v and v[0] > 0 for v in vals[1:])
    sc_hit += ok
    pairs.append({"en": e["en"], "facility": e["facility"], "state": e["state"], "unit": u["unit"], "event_date": e["event_date"], "scram": u["scram"],
                  "init_pwr": u["init_pwr"], "cfr": (e["cfr"] or "")[:60], "docket": e["dockets"].get(u["unit"]), "eia_plant_code": g[0], "eia_name": g[1],
                  "eia_generator": g[2], "eia_outage_mw_day_before_to_plus2": [v[0] if v else None for v in vals],
                  "eia_capacity_mw": next((v[1] for v in vals if v), None), "nrc_status_after_min": u.get("status_after_min"), "outage_seen": ok})
out["join_en_units_to_eia_generator"] = {"matched": u_hit, "total": u_tot, "rule": "EN facility shares a distinctive site token with exactly one EIA plant whose generator ID equals the EN unit number"}
out["join_scram_to_eia_outage"] = {"matched": sc_hit, "total": sc_tot, "rule": "matched EIA generator reports outage MW > 0 on the SCRAM date or the 2 days after"}

# --- 5. CNSC lost, stolen and found sealed sources (OGL-Canada) --------------------------------------------------------
pkg = json.loads(S.get("cnsc_lost_pkg.json", "https://open.canada.ca/data/api/action/package_show?id=a4d4b53b-143a-4d10-9ded-45abb164d239"))["result"]
res = next(r for r in pkg["resources"] if r["url"].endswith("en.csv") and "loststolen" in r["url"])
import csv, io
rows = list(csv.DictReader(io.StringIO(S.get("cnsc_lost_en.csv", res["url"]).decode("utf-8", "replace"))))
idk = next(k for k in rows[0] if k.startswith("Event Number"))
ev_ids = [r[idk].strip() for r in rows]
dates = sorted(dt.datetime.strptime(r["Event Date"].strip(), "%m/%d/%Y").date().isoformat() for r in rows if re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", r["Event Date"].strip()))
out["cnsc_lost_stolen"] = {"licence": pkg.get("license_id"), "frequency": pkg.get("frequency"), "metadata_modified": pkg.get("metadata_modified"),
                           "resource_last_modified": res.get("last_modified"), "columns": list(rows[0].keys()), "rows": len(rows),
                           "distinct_event_numbers": len({re.sub(r"-\d+$", "", i) for i in ev_ids}), "event_id_format_CNSC_n_nn": sum(1 for i in ev_ids if re.fullmatch(r"CNSC-\d+-\d+", i)),
                           "event_date_range": [dates[0], dates[-1]] if dates else None, "by_year": dict(sorted(collections.Counter(d[:4] for d in dates).items())),
                           "descriptions_top": dict(collections.Counter(re.sub(r"\s+", " ", r["Event Description"].strip().lower()) for r in rows).most_common(6)),
                           "ines_level": dict(collections.Counter(r["INES Level"].strip() for r in rows)),
                           "nuclides_top": dict(collections.Counter(r["Nuclear Substance"].strip() for r in rows).most_common(6)),
                           "not_recovered": sum(1 for r in rows if "not" in r["Recovery Date"].lower())}
out["ogl_terms"] = T.check("ogl_canada.html", "https://open.canada.ca/en/open-government-licence-canada",
                           ["You are free to: Copy, modify, publish, translate, adapt, distribute or otherwise use the Information in any medium, mode or format for any lawful purpose."])
# serial numbers in CNSC rows against serial numbers quoted in EN narratives (a lost source crossing the border)
cnsc_serials = {re.sub(r"\W", "", r["Sealed Source Serial Number"]).upper() for r in rows if len(re.sub(r"\W", "", r["Sealed Source Serial Number"])) >= 4}

# --- 6. CNSC 2024 Regulatory Oversight Report for NPGS (free text PDF) ------------------------------------------------------
rpkg = json.loads(S.get("cnsc_ror_pkg.json", "https://open.canada.ca/data/api/action/package_show?id=6d1e869d-8c98-4c23-a638-f6ad471cb7dc"))["result"]
rres = [r for r in rpkg["resources"] if "en" in (r.get("language") or [])]
pdf = S.get("cnsc_ror_2024.pdf", "https://open.canada.ca" + rres[0]["url"] if rres[0]["url"].startswith("/") else rres[0]["url"])
with tempfile.NamedTemporaryFile(suffix=".pdf") as fh:
    fh.write(pdf)
    fh.flush()
    txt = subprocess.run(["pdftotext", "-layout", fh.name, "-"], capture_output=True, timeout=300).stdout.decode("utf-8", "replace")
t4 = txt.split("Table 4: Total number of events reported", 1)[1][:1500] if "Table 4: Total number of events reported" in txt else ""
site_events = {m.group(1).strip(): [int(m.group(2)), int(m.group(3)), int(m.group(4))] for m in re.finditer(r"^\s*([A-Za-z][\w\- ]*?)\s{2,}(\d+)\s{2,}(\d+)\s{2,}(\d+)\s*$", t4, re.M)}
flat = re.sub(r"\s+", " ", txt)
abbr = {}
for m in re.finditer(r"([A-Z][A-Za-z\.\- ]{3,60}?(?:Nuclear )?Generating Station(?:s)?(?: [AB])?) \((\w[\w\-]*)\)", flat):
    abbr.setdefault(m.group(2), m.group(1).strip())
for k, name in (("PNGS", "Pickering"), ("PLNGS", "Point Lepreau"), ("DNGS", "Darlington"), ("BNGS", "Bruce")):
    m = re.search(r"\b(" + name + r" Nuclear Generating Station)\b", flat)
    if m and (k not in abbr or name not in abbr[k]):
        abbr[k] = m.group(1)  # the report defines some abbreviations only in headings ("2.3 Pickering Nuclear Generating Station")
eirs = sorted(set(re.findall(r"CMD \d{2}-[MH]\d+(?:\.\d+)?, “([^”]{10,160})”", flat)))
out["cnsc_ror_2024"] = {"licence": rpkg.get("license_id"), "resources": len(rpkg["resources"]), "pdf_bytes": len(pdf), "text_chars": len(txt),
                        "pages": txt.count("\f") + 1, "table4_events_per_site_2024_2023_2022": site_events,
                        "abbreviations_defined": abbr, "event_initial_reports_cited": eirs,
                        "reportable_event_sentences": len(re.findall(r"reportable events?", flat, re.I)),
                        "total_events_sentence": (re.search(r"reported to CNSC staff on (\d+) events", flat) or [None, None])[1]}

# --- 7. IAEA PRIS Canada and the CNSC site join -----------------------------------------------------------------------------
prisca = json.loads(S.get("pris_ca.json", "https://pris-stats.iaea.org/reactor/reactors-by-code/CA"))["items"]
out["pris_ca"] = {"reactors": len(prisca), "sites": sorted({r["siteName"] for r in prisca}), "by_status": dict(collections.Counter(r["statusName"] for r in prisca))}
out["pris_terms"] = T.check("iaea_disclaimer.html", "https://nucleus.iaea.org/Pages/Others/Disclaimer.aspx",
                            ["for use in commercial and non-commercial products or services, provided that appropriate acknowledgement of the IAEA as the source is given"])
npp_sites = {k: v for k, v in site_events.items() if not re.search(r"WMF|WOS|Total", k)}
site_pairs = []
for k in npp_sites:
    name = abbr.get(k, k)
    m = sorted({r["siteName"] for r in prisca if same_site(r["siteName"], name.replace("Nuclear Generating Station", ""))})
    site_pairs.append({"cnsc_site": k, "cnsc_name": name, "pris_sites": m, "pris_reactors": sum(1 for r in prisca if r["siteName"] in m),
                       "events_2024": npp_sites[k][0]})
out["join_cnsc_site_to_pris"] = {"matched": sum(1 for p in site_pairs if p["pris_sites"]), "total": len(site_pairs), "pairs": site_pairs,
                                 "rule": "CNSC site abbreviation expanded from the report text; PRIS site sharing a distinctive token"}


# --- 7b. ONR quarterly statements of civil incidents (free text, OGL v3) ----------------------------------------------------------
ONR = "https://www.onr.org.uk"
onr_idx = S.get("onr_qsi.html", ONR + "/publications/regulatory-reports/site-specific-reports/quarterly-statement-of-incidents").decode("utf-8", "replace")
stmts = sorted(set(re.findall(r'href="(/publications/regulatory-reports/site-specific-reports/quarterly-statement-of-incidents/\d{4}/\d{2}/[^"]+)"', onr_idx)))
incidents, reported, stmt_chars = [], [], 0
for i, u in enumerate(stmts):
    raw = S.get(f"onr_stmt_{i}.html", ONR + u).decode("utf-8", "replace")
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " | ", re.sub(r"<script.*?</script>|<style.*?</style>", " ", raw[raw.find("<h1"):], flags=re.S))))
    t = re.sub(r"(?:\| )+", "| ", t)
    stmt_chars += len(t.split("| Information | Published")[0])
    n = re.search(r"there (?:were|was) (\d+|one|two|three|four|five|six|no) incidents? within Great Britain", t)
    reported.append({"statement": u.rsplit("/", 1)[-1][:90], "incidents_reported": n.group(1) if n else None})
    D = r"(\d{1,2}/\d{1,2}/\d{2,4})"
    pats = [  # three page layouts are in use
        r"Incident ID: \| (\w+) \| Site / Consignor: \| (?P<site>[^|]+?) \| Date of Occurrence: \| " + D + r" \| ONR Incident Category: \| (?P<cat>[^|]+?) \| (?:Final )?INES R\w+: \| (?P<ines>[^|]+?) \|",
        r"\| (?P<site>[^|]{3,120}?) \| Incident ID Site/Consignor: \| (\w+) \| Date of occurrence: \| " + D + r" \| ONR incident category: \| (?P<cat>[^|]+?) \| INES r\w+: \| (?P<ines>[^|]+?) \|",
        r"Incident ID \| Site / Consignor \| Date of Occurrence \| ONR Incident Category \| INES Rating \| ONR Governance Category \| (\w+(?:/\d+)?) \| (?P<site>[^|]+?) \| " + D + r" \| (?P<cat>[^|]+?) \| (?P<ines>[^|]+?) \|"]
    for k, rx in enumerate(pats):
        for m in re.finditer(rx, t):
            iid = m.group(1) if k != 1 else m.group(2)
            dd = m.group(3)
            dparts = dd.split("/")
            year = dparts[2] if len(dparts[2]) == 4 else "20" + dparts[2]
            incidents.append({"statement": i, "layout": k, "site_heading": m.group("site").strip(), "incident_id": iid,
                              "date": f"{year}-{int(dparts[1]):02d}-{int(dparts[0]):02d}", "category": m.group("cat").strip(), "ines": m.group("ines").strip()})
    rs = re.search(r"Related sites \| (.*?) \| (?:Related licensees|Is this page useful)", t)
    reported[-1]["related_sites"] = [x.strip() for x in rs.group(1).split("|")] if rs else []
out["onr_qsi"] = {"statements_listed": len(stmts), "statements": reported, "incidents_parsed": len(incidents),
                  "with_numeric_ines": sum(1 for x in incidents if re.match(r"\d", x["ines"])), "layouts": dict(collections.Counter(x["layout"] for x in incidents)), "ines": dict(collections.Counter(x["ines"] for x in incidents)),
                  "categories": dict(collections.Counter(x["category"] for x in incidents)), "date_range": [min(x["date"] for x in incidents), max(x["date"] for x in incidents)] if incidents else None,
                  "statement_text_chars": stmt_chars, "site_headings": sorted({x["site_heading"] for x in incidents}),
                  "distinct_incident_ids": len({x["incident_id"] for x in incidents})}
out["onr_terms"] = T.check("onr_copyright.html", ONR + "/access-to-information/copyright",
                           ["You may use and reuse the material featured on this website free of charge in any format or medium, under the terms of the Open Government Licence."])
prisgb = json.loads(S.get("pris_gb.json", "https://pris-stats.iaea.org/reactor/reactors-by-code/GB"))["items"]
gb_sites = sorted({r["siteName"] for r in prisgb})
onr_pairs = []
for x in incidents:
    m = sorted({g for g in gb_sites if same_site(g, x["site_heading"])})
    onr_pairs.append({"incident_id": x["incident_id"], "site_heading": x["site_heading"], "date": x["date"], "ines": x["ines"], "pris_sites": m})
out["join_onr_site_to_pris"] = {"matched": sum(1 for p in onr_pairs if p["pris_sites"]), "total": len(onr_pairs), "pris_gb_reactors": len(prisgb), "pris_gb_sites": gb_sites,
                                "rule": "ONR incident site heading shares a distinctive token with a PRIS GB site name", "pairs": onr_pairs}

# --- 8. Screened, not added -----------------------------------------------------------------------------------------------------
import urllib.request, urllib.error
try:
    with urllib.request.urlopen(urllib.request.Request("https://lersearch.inl.gov/", headers={"User-Agent": S.UA}), timeout=60) as r:
        lb, lcode = r.read(), r.status
except urllib.error.HTTPError as e:
    lb, lcode = e.read(), e.code
out["inl_lersearch"] = {"http_status": lcode, "bytes": len(lb), "cloudflare_challenge": "Enable JavaScript and cookies to continue" in lb.decode("utf-8", "replace")}
out["inl_lersearch_status"] = S.status("https://lersearch.inl.gov/")
_, adams_err = S.try_get("adams.html", "https://adams.nrc.gov/wba/", timeout=40)
out["nrc_adams"] = {"error": adams_err}
asnr_idx, _ = S.try_get("asnr_index.html", "https://reglementation-controle.asnr.fr/controle/actualites-du-controle/installations-nucleaires/avis-d-incident-des-installations-nucleaires")
ai = asnr_idx.decode("utf-8", "replace") if asnr_idx else ""
pages_n = max([int(x) for x in re.findall(r"avis-d-incident-des-installations-nucleaires\?page=(\d+)", ai)] or [0])
out["asnr_avis_incident"] = {"notices_on_first_page": len(set(re.findall(r'href="(/controle/actualites-du-controle/installations-nucleaires/avis-d-incident-des-installations-nucleaires/[^"?]+)"', ai))),
                             "last_page_index": pages_n}
out["asnr_terms"] = T.check("asnr_mentions.html", "https://reglementation-controle.asnr.fr/divers/mentions-legales",
                            ["Les informations utilisées ne doivent l'être qu'à des fins personnelles, associatives ou professionnelles ; toute utilisation à des fins commerciales ou publicitaires est exclue."])
_, news_err = S.try_get("iaea_news.html", "https://news.iaea.org/", timeout=40)
out["iaea_news"] = {"error": news_err}

# --- 9. Cross-checks --------------------------------------------------------------------------------------------------------------
en_serials = set()
for d in days:
    p = os.path.join(S.CACHE, f"en_{d}.html") if S.CACHE else None
    if p and os.path.exists(p):
        en_serials |= {re.sub(r"\W", "", x).upper() for x in re.findall(r"serial (?:number|no\.?|#)s?:? ?([A-Z0-9\-]{4,})", vis(open(p, "rb").read()), re.I)}
out["cnsc_serial_in_en_narratives"] = {"cnsc_serials": len(cnsc_serials), "en_serials": len(en_serials), "shared": len(cnsc_serials & en_serials)}

random.shuffle(pairs)
out["sample_scram_eia_pairs"] = pairs[:14]
out["sample_power_reactor_events"] = [{k: e[k] for k in ("en", "day", "facility", "state", "units", "event_date", "cfr", "unit_info", "dockets")} for e in random.sample(pr, min(6, len(pr)))]
S.write(__file__, out)
