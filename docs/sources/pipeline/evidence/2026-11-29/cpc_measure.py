#!/usr/bin/env python3
"""Round 36 (2026-11-29): patent classification entries. The Cooperative Patent Classification (EPO and USPTO)
against the International Patent Classification (WIPO), on the IPC group symbol that the CPC-to-IPC
concordance names for each CPC group.

The CPC definitions archive is 843,733,227 bytes (it carries the figures); it is read once and kept in the
same-day cache. Writes cpc_measure.json. Stdlib only.
"""
import collections, io, random, re, zipfile
import scoutlib as s
from termslib import check, visible

B = "https://www.cooperativepatentclassification.org/sites/default/files/cpc/"
out = {"run_date": "2026-11-29"}
zf = zipfile.ZipFile(io.BytesIO(s.get("cpc_titles.zip", B + "bulk/CPCTitleList202608.zip")))
cpc = {}
for name in zf.namelist():
    for ln in zf.read(name).decode("utf-8", "replace").split("\n"):
        p = ln.rstrip("\r").split("\t")
        if len(p) >= 3 and p[0]:
            cpc[p[0]] = {"level": p[1], "title": p[2]}
groups = [k for k in cpc if "/" in k]
out["cpc_title_list"] = {"files": zf.namelist(), "symbols": len(cpc), "groups": len(groups), "main_groups": sum(1 for k in groups if k.endswith("/00")),
    "subclasses": sum(1 for k in cpc if re.fullmatch(r"[A-HY]\d\d[A-Z]", k)), "by_section": dict(sorted(collections.Counter(k[0] for k in cpc).items())),
    "title_characters": sum(len(v["title"]) for v in cpc.values()), "titles_with_a_reference_in_brackets": sum(1 for v in cpc.values() if "(" in v["title"])}
dz = zipfile.ZipFile(io.BytesIO(s.get("cpc_defs.zip", B + "bulk/FullCPCDefinitionXML202608.zip", timeout=1800)))
xmls = [n for n in dz.namelist() if n.endswith(".xml")]
random.seed(20261129)
items = chars = 0
for n in random.sample(xmls, 60):
    x = dz.read(n).decode("utf-8", "replace")
    items += x.count("<definition-item")
    chars += len(visible(x))
out["cpc_definitions"] = {"archive_members": len(dz.namelist()), "definition_xml_files": len(xmls), "image_members": len(dz.namelist()) - len(xmls),
    "sample_of_60_files": {"definition_items": items, "visible_characters": chars}}
ipc_zip = zipfile.ZipFile(io.BytesIO(s.get("ipc_scheme.zip", "https://www.wipo.int/ipc/itos4ipc/ITSupport_and_download_area/20260101/MasterFiles/ipc_scheme_20260101.zip")))
ix = ipc_zip.read(next(n for n in ipc_zip.namelist() if n.startswith("EN_"))).decode("utf-8")
ipc = {}
for m in re.finditer(r'<ipcEntry kind="([^"]+)" symbol="([^"]+)"[^>]*>(.*?)(?=<ipcEntry |</ipcEntry>)', ix, flags=re.S):
    title = re.search(r"<title>(.*?)</title>", m.group(3), flags=re.S)
    ipc[m.group(2)] = {"kind": m.group(1), "title": visible(title.group(1)) if title else ""}
out["ipc_scheme"] = {"edition": re.search(r'edition="(\d+)"', ix).group(1), "entries": len(ipc), "by_kind": dict(collections.Counter(v["kind"] for v in ipc.values()).most_common()),
    "group_entries": sum(1 for k in ipc if len(k) == 14), "entries_with_a_title": sum(1 for v in ipc.values() if v["title"])}


def ipc_symbol(sym):
    """A01B1/02 -> A01B0001020000 (the 14-character form of the IPC master file)."""
    m = re.fullmatch(r"([A-H]\d\d[A-Z])(\d+)/(\d+)", sym)
    return m and m.group(1) + m.group(2).zfill(4) + m.group(3).ljust(6, "0")

rows = [ln.rstrip("\r").split("\t") for ln in s.get("cpc_ipc_concordance.txt", B + "concordances/cpc-ipc-concordance.txt").decode("utf-8", "replace").split("\n")[1:] if ln.strip()]
rows = [[c for c in r if c != ""] for r in rows]
pairs = [(r[0], r[1]) for r in rows if len(r) >= 2]
conv = [(c, i, ipc_symbol(i)) for c, i in pairs]
found = [(c, i, k) for c, i, k in conv if k in ipc]
miss = [(c, i) for c, i, k in conv if k not in ipc]
cset = {c for c, _ in pairs}
out["concordance"] = {"rows": len(rows), "pairs": len(pairs), "distinct_cpc_groups": len(cset), "distinct_ipc_groups": len({i for _, i in pairs}),
    "cpc_group_in_the_cpc_title_list": sum(1 for c, _ in pairs if c in cpc), "pairs_where_cpc_symbol_equals_ipc_symbol": sum(1 for c, i in pairs if c == i),
    "ipc_values_not_shaped_like_a_group": sum(1 for _, i, k in conv if not k), "values_not_shaped_like_a_group_top": collections.Counter(i for _, i, k in conv if not k).most_common(5)}
out["join_ipc_group_symbol"] = {"pairs": len(pairs), "ipc_group_found_in_ipc_2026_01": len(found), "not_found": len(miss), "not_found_examples": miss[:12],
    "cpc_groups_in_title_list_without_a_concordance_row": sum(1 for k in groups if k not in cset),
    "ipc_groups_never_named_by_the_concordance": sum(1 for k in ipc if len(k) == 14) - len({k for _, _, k in found})}
diff = [x for x in found if x[0] != x[1] and x[0] in cpc]
out["handcheck_sample"] = [{"cpc_group": c, "cpc_title": cpc[c]["title"][:200], "ipc_group": i, "ipc_title": ipc[k]["title"][:200]} for c, i, k in random.sample(diff, 20)]
out["terms"] = {
    "cpc": check("terms_cpc.html", "https://www.cooperativepatentclassification.org/about", [], ("copyright", "licen", "free", "reproduc", "terms")),
    "cpc_legal": check("terms_cpc_legal.html", "https://www.cooperativepatentclassification.org/legal-notice", [], ("copyright", "licen", "free", "reproduc", "commercial")),
    "wipo": check("terms_wipo.html", "https://www.wipo.int/tools/en/disclaim.html", [], ("commercial", "reproduc", "licen", "permission", "Creative Commons")),
    "wipo_ipc": check("terms_wipo_ipc.html", "https://www.wipo.int/classifications/ipc/en/ITsupport/", [], ("commercial", "reproduc", "licen", "permission", "free")),
}
s.write(__file__, out)
