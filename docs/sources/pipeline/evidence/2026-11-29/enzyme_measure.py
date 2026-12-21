#!/usr/bin/env python3
"""Round 36 (2026-11-29): enzyme classes. The ENZYME nomenclature file (SIB) against the EC-to-GO mapping of
the Gene Ontology Consortium, and against Rhea (also SIB, so not an independent link).

Writes enzyme_measure.json. Stdlib only.
"""
import collections, random, re
import scoutlib as s
from termslib import check

out = {"run_date": "2026-11-29"}
text = s.get("enzyme.dat", "https://ftp.expasy.org/databases/enzyme/enzyme.dat").decode("latin-1")
head = text[:text.find("\nID   ")]
out["enzyme_header"] = {"release": re.search(r"Release of (\S+)", head).group(1),
    "licence_sentences_in_file": [re.sub(r"\s+", " ", re.sub(r"\nCC ", " ", m)).strip() for m in re.findall(r"CC   [^\n]*(?:Creative Commons|license|licence)[^\n]*(?:\nCC   [^\n-][^\n]*){0,3}", head)][:3]}
ec = {}
for block in text[text.find("\nID   ") + 1:].split("\n//\n"):
    lines = block.split("\n")
    if not lines[0].startswith("ID   "):
        continue
    r = {"de": "", "an": 0, "ca": 0, "cc": "", "dr": 0}
    for ln in lines[1:]:
        code, val = ln[:2], ln[5:]
        if code == "DE":
            r["de"] += val
        elif code == "AN":
            r["an"] += 1
        elif code == "CA":
            r["ca"] += 1
        elif code == "CC":
            r["cc"] += val + " "
        elif code == "DR":
            r["dr"] += val.count(";")
    r["state"] = "transferred" if r["de"].startswith("Transferred entry") else "deleted" if r["de"].startswith("Deleted entry") else "active"
    ec[lines[0][5:].strip()] = r
act = [r for r in ec.values() if r["state"] == "active"]
out["enzyme"] = {"entries": len(ec), "by_state": dict(collections.Counter(r["state"] for r in ec.values())),
    "active_by_class": dict(sorted(collections.Counter(k.split(".")[0] for k, r in ec.items() if r["state"] == "active").items())),
    "active_with_catalytic_activity": sum(1 for r in act if r["ca"]), "active_with_alternative_names": sum(1 for r in act if r["an"]),
    "active_with_comment": sum(1 for r in act if r["cc"].strip()), "comment_characters": sum(len(r["cc"]) for r in act),
    "active_citing_uniprot_records": sum(1 for r in act if r["dr"]), "uniprot_citations": sum(r["dr"] for r in act),
    "comments_naming_a_former_ec_number": sum(1 for r in act if "Formerly EC" in r["cc"])}

go = s.get("ec2go", "https://current.geneontology.org/ontology/external2go/ec2go").decode("utf-8")
maps = re.findall(r"^EC:(\S+) > GO:(.*?) ; (GO:\d+)$", go, flags=re.M)
full = [(e, n, g) for e, n, g in maps if "-" not in e]
miss = sorted({e for e, _, _ in full if e not in ec})
out["ec2go"] = {"generated_line": go.split("\n")[0].lstrip("! "), "mappings": len(maps), "to_a_complete_ec_number": len(full),
    "to_a_class_or_subclass": len(maps) - len(full), "distinct_complete_ec_numbers": len({e for e, _, _ in full}), "distinct_go_terms": len({g for _, _, g in maps})}
out["join_ec_number_go"] = {"mappings": len(full), "resolving_to_an_enzyme_entry": sum(1 for e, _, _ in full if e in ec),
    "by_state_of_the_entry": dict(collections.Counter(ec[e]["state"] for e, _, _ in full if e in ec)), "not_found": miss[:30], "not_found_count": len(miss),
    "active_enzyme_entries_with_a_go_mapping": len({e for e, _, _ in full if e in ec and ec[e]["state"] == "active"}),
    "active_enzyme_entries_without_a_go_mapping": len(act) - len({e for e, _, _ in full if e in ec and ec[e]["state"] == "active"})}
rhea = [ln.split("\t") for ln in s.get("rhea2ec.tsv", "https://ftp.expasy.org/databases/rhea/tsv/rhea2ec.tsv").decode().strip().split("\n")[1:]]
out["join_ec_number_rhea_same_publisher"] = {"rows": len(rhea), "distinct_reactions": len({r[0] for r in rhea}), "distinct_ec_numbers": len({r[3] for r in rhea}),
    "rows_resolving_to_an_enzyme_entry": sum(1 for r in rhea if r[3] in ec), "rows_to_an_active_entry": sum(1 for r in rhea if r[3] in ec and ec[r[3]]["state"] == "active")}
random.seed(20261129)
out["handcheck_sample"] = [{"ec_number": e, "enzyme_name": ec[e]["de"], "go_id": g, "go_term_name": n}
    for e, n, g in random.sample([m for m in full if m[0] in ec and ec[m[0]]["state"] == "active"], 20)]
out["terms"] = {
    "enzyme": check("terms_enzyme.html", "https://enzyme.expasy.org/", [], ("licen", "Creative Commons", "CC BY")),
    "rhea": check("terms_rhea.html", "https://www.rhea-db.org/help/license-disclaimer", [], ("licen", "Creative Commons", "CC BY")),
    "go": check("terms_go.html", "https://geneontology.org/docs/go-citation-policy/", [], ("Creative Commons", "CC BY", "licen")),
}
s.write(__file__, out)
