#!/usr/bin/env python3
"""Round 36 (2026-11-29): cell lines. Cellosaurus (SIB) against the cell-line biosample types of ENCODE.

Counts the Cellosaurus release, then resolves the Cellosaurus accession that each ENCODE cell-line biosample
type cites. Writes cell_measure.json. Stdlib only.
"""
import collections, json, random, re
import scoutlib as s
from termslib import check

out = {"run_date": "2026-11-29"}
text = s.get("cellosaurus.txt", "https://ftp.expasy.org/databases/cellosaurus/cellosaurus.txt", timeout=900).decode("utf-8", "replace")
head = text[:text.find("\nID   ")]
out["cellosaurus_header"] = {"version": re.search(r"Version: (\S+)", head).group(1), "last_update": re.search(r"Last update: (\S+)", head).group(1),
    "licence_sentence_in_file": re.sub(r"\s+", " ", re.search(r"Licensing information:.*?\(https://creativecommons.org/licenses/by/4.0/\)", head, flags=re.S).group(0))}
recs, secondary = {}, {}
cat, species, dr, cc_kinds = collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
n = collections.Counter()
cc_chars = 0
for block in text[text.find("\nID   ") + 1:].split("\n//\n"):
    lines = block.split("\n")
    if not lines or not lines[0].startswith("ID   "):
        continue
    r = {"id": lines[0][5:], "sy": [], "ac": None}
    kinds = set()
    for ln in lines[1:]:
        code, val = ln[:2], ln[5:]
        if code == "AC":
            r["ac"] = val.strip()
        elif code == "AS":
            for a in val.split(";"):
                secondary[a.strip()] = r["ac"]
        elif code == "SY":
            r["sy"] = [x.strip() for x in val.split(";")]
        elif code == "DR":
            kinds.add("DR")
            dr[val.split(";")[0]] += 1
        elif code == "CC":
            kinds.add("CC")
            cc_chars += len(val)
            cc_kinds[val.split(":")[0]] += 1
        elif code == "CA":
            cat[val] += 1
        elif code == "OX":
            species[val.split("!")[-1].strip()] += 1
        elif code in ("DI", "RX", "ST", "HI", "SX", "AG"):
            kinds.add(code)
    for k in kinds:
        n[k] += 1
    recs[r["ac"]] = r
out["cellosaurus"] = {"cell_lines": len(recs), "secondary_accessions": len(secondary), "by_category": dict(cat.most_common()),
    "species_top": species.most_common(6), "with_cross_reference": n["DR"], "cross_references_top": dr.most_common(12),
    "with_comment_lines": n["CC"], "comment_characters": cc_chars, "comment_topics_top": cc_kinds.most_common(14),
    "with_disease": n["DI"], "with_reference": n["RX"], "with_str_profile": n["ST"], "with_parent_line": n["HI"],
    "problematic_cell_line_comments": cc_kinds["Problematic cell line"], "citing_an_encode_accession": dr["ENCODE"]}

enc = json.loads(s.get("encode_biosampletype_object.json", "https://www.encodeproject.org/search/?type=BiosampleType&classification=cell+line&format=json&limit=all&frame=object"))["@graph"]
pairs = [(e["term_id"], e["term_name"], x.split(":", 1)[1]) for e in enc for x in e.get("dbxrefs", []) if x.startswith("Cellosaurus:")]
res = [(t, nm, a, recs.get(a) or recs.get(secondary.get(a))) for t, nm, a in pairs]
norm = lambda x: re.sub(r"[^a-z0-9]", "", x.lower())
same = sum(1 for t, nm, a, r in res if r and norm(nm) in {norm(r["id"])} | {norm(x) for x in r["sy"]})
out["encode"] = {"cell_line_biosample_types": len(enc), "by_status": dict(collections.Counter(e["status"] for e in enc)),
    "citing_a_cellosaurus_accession": len({t for t, _, _ in pairs}), "citations": len(pairs),
    "term_id_prefixes": dict(collections.Counter(e["term_id"].split(":")[0] for e in enc))}
out["join_cellosaurus_accession"] = {"citations": len(res), "resolving_to_a_current_cell_line": sum(1 for x in res if x[3] and x[2] in recs),
    "resolving_through_a_secondary_accession": sum(1 for x in res if x[3] and x[2] not in recs), "not_found": [x[2] for x in res if not x[3]],
    "encode_name_equals_cellosaurus_name_or_synonym_after_normalising": same}
random.seed(20261129)
out["handcheck_sample"] = [{"encode_term_id": t, "encode_term_name": nm, "cellosaurus_accession": a, "cellosaurus_name": r["id"], "cellosaurus_synonyms": r["sy"][:6]}
    for t, nm, a, r in random.sample([x for x in res if x[3]], 20)]
out["terms"] = {
    "cellosaurus": check("terms_cellosaurus.html", "https://www.cellosaurus.org/", [], ("licen", "CC BY", "Creative Commons")),
    "encode": check("terms_encode.html", "https://www.encodeproject.org/about/data-use-policy/", [], ("freely", "restriction", "licen", "unrestricted", "without")),
}
s.write(__file__, out)
