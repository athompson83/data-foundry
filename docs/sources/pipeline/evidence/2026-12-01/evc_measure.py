#!/usr/bin/env python3
"""Round 37 (2026-12-01): EV charging stations. NREL/NLR AFDC stations, Open Charge Map and the Bundesnetzagentur
Ladesaeulenregister.

Counts the full AFDC electric station list (DEMO_KEY, one request), the Bundesnetzagentur register CSV and the
keyless 2021 Open Charge Map snapshot; reads a seeded sample of current Open Charge Map POIs from the per-POI
ocm-export repository; resolves the data-provider reference that AFDC- and BNetzA-imported POIs carry. Writes
evc_measure.json. Stdlib only. Station phone numbers and OCM contributor identities are never written.
"""
import collections, csv, gzip, io, json, math, os, random, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoutlib as s
from termslib import check

csv.field_size_limit(10**8)
out = {"run_date": "2026-12-01"}


def ft(values):
    v = [x.strip() for x in values if x and x.strip()]
    return {"filled": len(v), "characters": sum(map(len, v)), "median_characters": sorted(map(len, v))[len(v) // 2] if v else 0}


# --- AFDC (NREL, now the National Laboratory of the Rockies) -------------------------------------------------
AFDC_URL = "https://developer.nlr.gov/api/alt-fuel-stations/v1.csv?api_key=DEMO_KEY&fuel_type=ELEC&country=all&limit=all"
try:  # the old host; the proxy refused it (CONNECT 502) in the probe
    out["afdc_old_host_developer_nrel_gov"] = s.status("https://developer.nrel.gov/api/alt-fuel-stations/v1.json?api_key=DEMO_KEY&limit=1")
except Exception as e:
    out["afdc_old_host_developer_nrel_gov"] = type(e).__name__ + ": " + str(e)[:120]
afdc = list(csv.DictReader(io.StringIO(s.get("afdc_elec_all.csv", AFDC_URL, timeout=900).decode("utf-8", "replace"))))
afdc_by_id = {r["ID"]: r for r in afdc}
upd = sorted(r["Updated At"][:10] for r in afdc if r["Updated At"])
conf = sorted(r["Date Last Confirmed"] for r in afdc if r["Date Last Confirmed"])
out["afdc"] = {
    "rows": len(afdc), "distinct_ids": len(afdc_by_id), "columns": len(afdc[0]),
    "by_country": dict(collections.Counter(r["Country"] for r in afdc)),
    "by_status_code": dict(collections.Counter(r["Status Code"] for r in afdc)),
    "by_access_code": dict(collections.Counter(r["Access Code"] for r in afdc)),
    "evse_ports_level2": sum(int(r["EV Level2 EVSE Num"] or 0) for r in afdc), "evse_ports_dc_fast": sum(int(r["EV DC Fast Count"] or 0) for r in afdc),
    "networks": len({r["EV Network"] for r in afdc}), "networks_top": collections.Counter(r["EV Network"] for r in afdc).most_common(8),
    "newest_updated_at": upd[-1], "updated_since_2026_11_01": sum(1 for d in upd if d >= "2026-11-01"),
    "newest_date_last_confirmed": conf[-1],
    "free_text": {"ev_pricing": ft(r["EV Pricing"] for r in afdc), "access_days_time": ft(r["Access Days Time"] for r in afdc),
                  "intersection_directions": ft(r["Intersection Directions"] for r in afdc), "ev_other_info": ft(r["EV Other Info"] for r in afdc),
                  "ev_pricing_french": ft(r["EV Pricing (French)"] for r in afdc)},
    "ev_pricing_with_a_digit": sum(1 for r in afdc if re.search(r"\d", r["EV Pricing"])),
    "ev_pricing_with_free_word": sum(1 for r in afdc if re.search(r"\bfree\b", r["EV Pricing"], re.I)),
    "station_phone_filled_counted_only": sum(1 for r in afdc if r["Station Phone"].strip()),
}

dt = lambda v: (v.get("$date") if isinstance(v, dict) else v) or ""

# --- Open Charge Map: 2021 keyless snapshot, reference data, current per-POI export ----------------------------
snap = [json.loads(l) for l in gzip.open(io.BytesIO(s.get("ocm_poi_2021.json.gz", "https://raw.githubusercontent.com/openchargemap/ocm-data/master/poi.json.gz"))) if l.strip()]
ref = json.loads(s.get("ocm_referencedata.json", "https://raw.githubusercontent.com/openchargemap/ocm-export/main/data/referencedata.json"))
iso = {c["ID"]: c["ISOCode"] for c in ref["Countries"]}
prov = {p["ID"]: p for p in ref["DataProviders"]}
snap_afdc = [p for p in snap if p.get("DataProviderID") == 2]
snap_bnetza = [p for p in snap if p.get("DataProviderID") == 29]
out["ocm_snapshot_2021"] = {
    "pois": len(snap), "newest_date_created": max(dt(p.get("DateCreated")) for p in snap)[:10],
    "by_provider_top": [(prov.get(k, {}).get("Title", k), c) for k, c in collections.Counter(p.get("DataProviderID") for p in snap).most_common(8)],
    "afdc_provider_pois": len(snap_afdc), "afdc_pois_with_reference": sum(1 for p in snap_afdc if p.get("DataProvidersReference")),
    "afdc_references_resolving_to_a_current_afdc_id": sum(1 for p in snap_afdc if str(p.get("DataProvidersReference") or "").strip() in afdc_by_id),
    "bnetza_provider_pois": len(snap_bnetza),
}
out["ocm_referencedata"] = {"data_providers": len(ref["DataProviders"]), "operators": len(ref["Operators"]),
    "providers_of_interest": {str(k): {"title": prov[k].get("Title"), "licence": (prov[k].get("License") or "")[:160],
        "date_last_imported": prov[k].get("DateLastImported"), "is_open_data_licensed": prov[k].get("IsOpenDataLicensed"),
        "is_restricted_edit": prov[k].get("IsRestrictedEdit")} for k in (1, 2, 29, 18) if k in prov}}

random.seed(20261201)
cur = {}
for label, pool, n in (("afdc", snap_afdc, 200), ("bnetza", snap_bnetza, 60)):
    found, missing = [], 0
    for p in random.sample(pool, n):
        cc = iso.get(p["AddressInfo"]["CountryID"], "XX")
        body, err = s.try_get(f"ocm_{cc}_{p['ID']}.json", f"https://raw.githubusercontent.com/openchargemap/ocm-export/main/data/{cc}/OCM-{p['ID']}.json")
        if body is None:
            missing += 1
            continue
        found.append(json.loads(body))
    cur[label] = (found, missing)
allcur = cur["afdc"][0] + cur["bnetza"][0]
dates = sorted((p.get("DateLastStatusUpdate") or "")[:10] for p in allcur if p.get("DateLastStatusUpdate"))
out["ocm_current_export_sample"] = {
    "method": "seeded sample (20261201) of 2021-snapshot POI ids of providers 2 (afdc.energy.gov, 200) and 29 (Bundesnetzagentur, 60), read from ocm-export data/<ISO>/OCM-<id>.json",
    "afdc_sampled": 200, "afdc_found": len(cur["afdc"][0]), "afdc_not_in_export": cur["afdc"][1],
    "bnetza_sampled": 60, "bnetza_found": len(cur["bnetza"][0]), "bnetza_not_in_export": cur["bnetza"][1],
    "found_provider_unchanged": sum(1 for p in cur["afdc"][0] if p.get("DataProviderID") == 2) + sum(1 for p in cur["bnetza"][0] if p.get("DataProviderID") == 29),
    "newest_date_last_status_update_in_sample": dates[-1] if dates else None,
    "status_updated_2026": sum(1 for d in dates if d >= "2026-01-01"),
    "free_text": {"usage_cost": ft(p.get("UsageCost") for p in allcur), "general_comments": ft(p.get("GeneralComments") for p in allcur),
                  "access_comments": ft((p.get("AddressInfo") or {}).get("AccessComments") for p in allcur)},
    "with_user_comments_counted_only": sum(1 for p in allcur if p.get("UserComments")),
}

# Join 1 (declared): AFDC station id carried in an AFDC-imported OCM POI's DataProvidersReference.
pairs = []
for p in cur["afdc"][0]:
    r = afdc_by_id.get(str(p.get("DataProvidersReference") or "").strip())
    if r:
        pairs.append((p, r))


def km(a1, o1, a2, o2):
    a1, o1, a2, o2 = map(math.radians, (a1, o1, a2, o2))
    return 6371 * 2 * math.asin(math.sqrt(math.sin((a2 - a1) / 2) ** 2 + math.cos(a1) * math.cos(a2) * math.sin((o2 - o1) / 2) ** 2))


norm = lambda x: re.sub(r"[^a-z0-9]", "", (x or "").lower())
dist = [km(p["AddressInfo"]["Latitude"], p["AddressInfo"]["Longitude"], float(r["Latitude"]), float(r["Longitude"])) for p, r in pairs]
out["join_afdc_station_id"] = {
    "current_afdc_provider_pois_read": len(cur["afdc"][0]),
    "with_reference": sum(1 for p in cur["afdc"][0] if p.get("DataProvidersReference")),
    "resolving_to_a_current_afdc_station": len(pairs),
    "within_100_m": sum(1 for d in dist if d <= 0.1), "within_1_km": sum(1 for d in dist if d <= 1.0),
    "town_equals_city_after_normalising": sum(1 for p, r in pairs if norm(p["AddressInfo"].get("Town")) == norm(r["City"])),
    "title_equals_station_name_after_normalising": sum(1 for p, r in pairs if norm(p["AddressInfo"].get("Title")) == norm(r["Station Name"])),
}
# The references that do not resolve: is the OCM POI still marked operational, and is any AFDC station at the same place?
cell = collections.defaultdict(list)
for r in afdc:
    cell[(round(float(r["Latitude"]), 3), round(float(r["Longitude"]), 3))].append(r)
unres = [p for p in cur["afdc"][0] if p.get("DataProvidersReference") and str(p["DataProvidersReference"]).strip() not in afdc_by_id]
status_title = {x["ID"]: x["Title"] for x in ref.get("StatusTypes", [])}
out["join_afdc_station_id"]["unresolved"] = {
    "count": len(unres),
    "ocm_status": dict(collections.Counter(status_title.get(p.get("StatusTypeID"), str(p.get("StatusTypeID"))) for p in unres)),
    "ocm_last_status_update_year": dict(sorted(collections.Counter((p.get("DateLastStatusUpdate") or "none")[:4] for p in unres).items())),
    "an_afdc_station_in_the_same_0_001_degree_cell": sum(1 for p in unres if cell.get((round(p["AddressInfo"]["Latitude"], 3), round(p["AddressInfo"]["Longitude"], 3)))),
    "afdc_id_range_now": [min(map(int, afdc_by_id)), max(map(int, afdc_by_id))],
}
out["handcheck_sample"] = [{"ocm_id": p["ID"], "afdc_id": r["ID"], "ocm_title": p["AddressInfo"].get("Title"), "afdc_station_name": r["Station Name"],
    "ocm_address": p["AddressInfo"].get("AddressLine1"), "afdc_address": r["Street Address"], "ocm_town": p["AddressInfo"].get("Town"),
    "afdc_city": r["City"], "afdc_state": r["State"], "distance_km": round(km(p["AddressInfo"]["Latitude"], p["AddressInfo"]["Longitude"], float(r["Latitude"]), float(r["Longitude"])), 3),
    "afdc_network": r["EV Network"], "afdc_status": r["Status Code"]} for p, r in random.sample(pairs, min(20, len(pairs)))]

# --- Bundesnetzagentur Ladesaeulenregister --------------------------------------------------------------------
page = s.get("bnetza_ladesaeulenkarte.html", "https://www.bundesnetzagentur.de/DE/Fachthemen/ElektrizitaetundGas/E-Mobilitaet/Ladesaeulenkarte/start.html").decode("utf-8", "replace")
csv_url = re.search(r'https://data\.bundesnetzagentur\.de/[^"]+?Ladesaeulenregister_BNetzA_[\d-]+\.csv', page).group(0)
raw = s.get("bnetza_register.csv", csv_url, timeout=600)
try:
    text = raw.decode("utf-8")
    enc = "utf-8"
except UnicodeDecodeError:
    text, enc = raw.decode("cp1252"), "cp1252"
lines = text.splitlines()
hi = next(i for i, l in enumerate(lines) if l.startswith("Ladeeinrichtungs-ID;"))
bn = [r for r in csv.DictReader(io.StringIO("\n".join(lines[hi:])), delimiter=";") if r.get("Ladeeinrichtungs-ID", "").strip()]
bn_ids = {r["Ladeeinrichtungs-ID"].strip() for r in bn}
comm = sorted("%s-%s-%s" % tuple(reversed(r["Inbetriebnahmedatum"].split("."))) for r in bn if re.fullmatch(r"\d\d\.\d\d\.\d{4}", r["Inbetriebnahmedatum"].strip()))
evse = [r[f"EVSE-ID{i}"].strip() for r in bn for i in range(1, 7) if r.get(f"EVSE-ID{i}", "").strip()]
out["bnetza"] = {
    "csv_url": csv_url, "encoding": enc, "update_line": next((l.split(";")[0] for l in lines[:hi] if l.startswith("Letzte Aktualisierung")), None),
    "rows": len(bn), "distinct_ids": len(bn_ids), "columns": len(bn[0]),
    "charging_points": sum(int(r["Anzahl Ladepunkte"] or 0) for r in bn if r["Anzahl Ladepunkte"].strip().isdigit()),
    "by_status": dict(collections.Counter(r["Status"] for r in bn)), "by_kind": dict(collections.Counter(r["Art der Ladeeinrichtung"] for r in bn)),
    "operators": len({r["Betreiber"] for r in bn}), "states": len({r["Bundesland"] for r in bn}),
    "newest_commissioning_date_not_after_run": max(d for d in comm if d <= "2026-12-01"),
    "evse_ids": len(evse), "distinct_evse_ids": len(set(evse)),
    "free_text": {"standortbezeichnung": ft(r["Standortbezeichnung"] for r in bn), "informationen_zum_parkraum": ft(r["Informationen zum Parkraum"] for r in bn),
                  "adresszusatz": ft(r["Adresszusatz"] for r in bn), "oeffnungszeiten_tageszeiten": ft(r["Öffnungszeiten: Tageszeiten"] for r in bn)},
    "bezahlsysteme_filled": sum(1 for r in bn if r["Bezahlsysteme"].strip()),
}
# Join 2 (declared on paper): the BNetzA reference carried by BNetzA-imported OCM POIs, against the current register id.
brefs = [str(p.get("DataProvidersReference") or "").strip() for p in cur["bnetza"][0]]
out["join_bnetza_reference"] = {"current_bnetza_provider_pois_read": len(brefs), "with_reference": sum(1 for x in brefs if x),
    "resolving_to_a_current_ladeeinrichtungs_id": sum(1 for x in brefs if x in bn_ids),
    "reference_length_distribution": dict(collections.Counter(len(x) for x in brefs)),
    "register_id_length_distribution": dict(collections.Counter(len(x) for x in bn_ids).most_common(4))}

# Join 3 (candidate): an OCM BNetzA-imported POI against the nearest register row within 50 m (coordinates only propose a link).
grid = collections.defaultdict(list)
for r in bn:
    try:
        la, lo = float(r["Breitengrad"].replace(",", ".")), float(r["Längengrad"].replace(",", "."))
    except ValueError:
        continue
    grid[(round(la, 2), round(lo, 2))].append((la, lo, r))
near = []
for p in cur["bnetza"][0]:
    la, lo = p["AddressInfo"]["Latitude"], p["AddressInfo"]["Longitude"]
    best = None
    for dla in (-0.01, 0, 0.01):
        for dlo in (-0.01, 0, 0.01):
            for a2, o2, r in grid.get((round(la + dla, 2), round(lo + dlo, 2)), []):
                d = km(la, lo, a2, o2)
                if best is None or d < best[0]:
                    best = (d, r)
    near.append((p, best))
within = [(p, b) for p, b in near if b and b[0] <= 0.05]
out["join_bnetza_coordinates_candidate"] = {"ocm_bnetza_pois": len(near), "nearest_register_row_within_50_m": len(within),
    "within_50_m_same_postcode": sum(1 for p, b in within if (p["AddressInfo"].get("Postcode") or "").strip() == b[1]["Postleitzahl"].strip())}
out["bnetza_handcheck_sample"] = [{"ocm_id": p["ID"], "ocm_title": p["AddressInfo"].get("Title"), "ocm_address": p["AddressInfo"].get("AddressLine1"),
    "ocm_town": p["AddressInfo"].get("Town"), "ocm_postcode": p["AddressInfo"].get("Postcode"), "bnetza_id": b[1]["Ladeeinrichtungs-ID"],
    "bnetza_operator": b[1]["Betreiber"], "bnetza_address": (b[1]["Straße"] + " " + b[1]["Hausnummer"]).strip(), "bnetza_town": b[1]["Ort"],
    "bnetza_postcode": b[1]["Postleitzahl"], "distance_m": round(b[0] * 1000)} for p, b in random.sample(within, min(20, len(within)))]

out["terms"] = {
    "afdc_data_download": check("terms_afdc.html", "https://afdc.energy.gov/data_download",
        ['These data and software code ("Data") are provided by the National Laboratory of the Rockies ("NLR"), which is operated by the Alliance for Energy Innovation, LLC ("Alliance"), for the U.S. Department of Energy ("DOE"), and may be used for any purpose whatsoever.'], ("any purpose", "endorse", "licen")),
    "open_charge_map": check("terms_ocm.html", "https://openchargemap.org/about/terms",
        ["Data contributed to us by our users which we then redistribute is licensed under a Creative Commons Attribution 4.0 International (CC BY 4.0)",
         "Data imported from 3rd party Data Providers is copyright the original Data Provider in each case and is not provided under the same terms as the user-contributed data detailed above."], ("licen", "Data Provider", "attribution")),
    "bundesnetzagentur": check("terms_bnetza.html", "https://www.bundesnetzagentur.de/DE/Fachthemen/ElektrizitaetundGas/E-Mobilitaet/Ladesaeulenkarte/start.html",
        ["Die Daten sind durch eine Creative Commons Namensnennung 4.0 International Lizenz lizenziert.",
         "Als Namensnennung für Daten dieser Internetseite ist Bundesnetzagentur.de zu verwenden."], ("Lizenz", "Namensnennung", "kostenfrei")),
}
s.write(__file__, out)
