"""widen2-es-aesan-food-alerts, round 45 (2026-12-21): read the AESAN aviso legal live and check each quoted sentence
verbatim (section "Derechos de Propiedad Intelectual y de Propiedad Industrial" and the opening disclaimers), then
check that no alert page carries an "indicación expresa en contrario" (a contrary reuse notice) in its own body.

Stdlib only (scoutlib/termslib). The alert-page scan reads the preserved inputs (AESAN_INPUTS, written by
aesan_fetch.py) and makes no requests; it looks between the <h1> alert title and "Volver a todos" for reuse,
copyright or intellectual-property wording.
Run: cd docs/sources/pipeline/evidence/2026-12-21 && SCOUT_CACHE=... AESAN_INPUTS=... python3 aesan_terms.py
"""
import json, os, re

import scoutlib, termslib

PAGES = {
    "aesan_aviso_legal.html": ("https://www.aesan.gob.es/aviso-legal", [
        "La información disponible en este sitio web, salvo indicación expresa en contrario, es susceptible de reutilización; quedando autorizada su reproducción total o parcial, modificación, distribución y comunicación, para usos comerciales y no comerciales, con sujeción a las siguientes condiciones:",
        "Queda prohibida en cualquier circunstancia la desnaturalización del contenido de la información.",
        "El usuario queda obligado a citar la fuente de los documentos objeto de la reutilización.",
        "El usuario queda obligado a mencionar la fecha de la última actualización de los documentos objeto de la reutilización.",
        "Tanto el diseño del Portal y sus códigos fuente, como los logos, marcas, elementos gráficos asociados a campañas institucionales, y demás signos distintivos que aparecen en el mismo, pertenecen a la Agencia Española de Seguridad Alimentaria y Nutrición o entidades colaboradoras y están protegidos por los correspondientes derechos de propiedad intelectual e industrial.",
        "Tampoco garantiza que éste se encuentre siempre y en todos los casos actualizado, aunque hará todo lo posible para subsanar los errores técnicos y velará por la actualidad y exactitud de sus contenidos.",
    ], ("reutiliz", "propiedad intelectual", "fuente", "actualizaci", "desnaturaliz")),
}
out = {"pages": {}}
for name, (url, quotes, keys) in PAGES.items():
    out["pages"][name] = termslib.check(name, url, quotes, keys)
out["all_quotes_verbatim"] = all(all(p.get("quotes", {}).values()) and p.get("http_status") == 200 for p in out["pages"].values())

inputs = os.environ.get("AESAN_INPUTS")
if inputs:
    index = json.load(open(os.path.join(inputs, "index.json")))
    rx = re.compile(r"reutiliz|derechos de autor|copyright|©|propiedad intelectual|prohibid[ao] (?:la|su) reproducci", re.I)
    hits = []
    for r in index:
        raw = open(os.path.join(inputs, r["path"]), "rb").read().decode("utf-8", "replace")
        s = raw.find('<h1 class="aesan-title')
        e = raw.find("Volver a todos", s)
        body = termslib.visible(raw[s:e if e > 0 else len(raw)])
        m = rx.search(body)
        if m:
            hits.append({"path": r["path"], "context": body[max(0, m.start() - 120):m.end() + 120]})
    out["alert_pages_scanned"] = len(index)
    out["alert_pages_with_reuse_or_copyright_wording"] = hits
scoutlib.write(__file__, out)
