"""Shared fetch helper for the round 41 (2026-12-12; first written for round 38) scout scripts. Stdlib only.

Every request carries the declared User-Agent and is made one at a time with a pause. When the
environment variable SCOUT_CACHE names a directory, a response body is kept there and reused on the
next run of the same day, so a re-run does not download the large files again; without it every
request goes to the source. Each fetched body is recorded with its byte count and SHA-256.
"""
import hashlib, json, os, time, urllib.error, urllib.request

UA = "data-foundry-scout/1.0 (data@mail.proviciency.com)"
CACHE = os.environ.get("SCOUT_CACHE")
FETCHED = {}
REQUESTS = 0
REUSED = []


def get(name, url, timeout=300, accept="*/*"):
    """Return the response body as bytes; record url, bytes and sha256 under `name`."""
    global REQUESTS
    path = os.path.join(CACHE, name) if CACHE else None
    if path and os.path.exists(path):
        body = open(path, "rb").read()
        REUSED.append(name)
    else:
        REQUESTS += 1
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
        time.sleep(0.5)
        if path:
            open(path, "wb").write(body)
    FETCHED[name] = {"url": url, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}
    return body


def status(url, timeout=60):
    """HTTP status of a GET, without raising on 4xx/5xx."""
    global REQUESTS
    REQUESTS += 1
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            code = r.status
    except urllib.error.HTTPError as e:
        code = e.code
    time.sleep(0.5)
    return code


def write(script_file, out):
    out["fetched"] = FETCHED
    # A body fetched earlier the same day by one of this round's scripts is reused, not downloaded again.
    out["requests"] = {"made_this_run": REQUESTS, "bodies_reused_from_same_day_cache": len(REUSED), "source_bodies": len(FETCHED)}
    target = os.path.splitext(os.path.abspath(script_file))[0] + ".json"
    json.dump(out, open(target, "w"), indent=1, sort_keys=True, ensure_ascii=False)
    print(json.dumps({k: v for k, v in out.items() if k != "fetched"}, indent=1, ensure_ascii=False)[:9000])


def getz(name, url, timeout=300):
    """Like get(), but sends Accept-Encoding: gzip and decompresses (the eCFR API answers HTTP 406 without it)."""
    global REQUESTS
    import gzip
    path = os.path.join(CACHE, name) if CACHE else None
    if path and os.path.exists(path):
        body = open(path, "rb").read()
        REUSED.append(name)
    else:
        REQUESTS += 1
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            if r.headers.get("Content-Encoding") == "gzip":
                body = gzip.decompress(body)
        time.sleep(0.5)
        if path:
            open(path, "wb").write(body)
    FETCHED[name] = {"url": url, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}
    return body


def try_get(name, url, timeout=90):
    """get() that returns (body, None) or (None, reason) instead of raising."""
    try:
        return get(name, url, timeout=timeout), None
    except urllib.error.HTTPError as e:
        return None, f"HTTP {e.code}"
    except Exception as e:
        return None, type(e).__name__


def xlsx_rows(body, sheet=1):
    """Rows of one worksheet of an .xlsx file as lists of strings (stdlib only; shared and inline strings)."""
    import io, re, zipfile, html
    zf = zipfile.ZipFile(io.BytesIO(body))
    shared = []
    if "xl/sharedStrings.xml" in zf.namelist():
        for si in re.findall(r"<si>(.*?)</si>", zf.read("xl/sharedStrings.xml").decode("utf-8"), flags=re.S):
            shared.append(html.unescape("".join(re.findall(r"<t[^>]*>(.*?)</t>", si, flags=re.S))))
    xml = zf.read(f"xl/worksheets/sheet{sheet}.xml").decode("utf-8")
    rows = []
    for row in re.findall(r"<row[^>]*>(.*?)</row>", xml, flags=re.S):
        cells = {}
        for ref, attrs, inner in re.findall(r'<c r="([A-Z]+)\d+"([^>]*?)(?:/>|>(.*?)</c>)', row, flags=re.S):
            v = re.search(r"<v>(.*?)</v>", inner or "", flags=re.S)
            t = re.search(r"<t[^>]*>(.*?)</t>", inner or "", flags=re.S)
            if 't="s"' in attrs and v:
                val = shared[int(v.group(1))]
            elif t:
                val = html.unescape(t.group(1))
            else:
                val = html.unescape(v.group(1)) if v else ""
            col = 0
            for ch in ref:
                col = col * 26 + ord(ch) - 64
            cells[col] = val
        if cells:
            rows.append([cells.get(i, "") for i in range(1, max(cells) + 1)])
    return rows


def post(name, url, fields, timeout=120):
    """POST a form (urlencoded) and return the body; recorded like get()."""
    global REQUESTS
    import urllib.parse
    path = os.path.join(CACHE, name) if CACHE else None
    if path and os.path.exists(path):
        body = open(path, "rb").read()
        REUSED.append(name)
    else:
        REQUESTS += 1
        req = urllib.request.Request(url, data=urllib.parse.urlencode(fields).encode(), headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
        time.sleep(0.5)
        if path:
            open(path, "wb").write(body)
    FETCHED[name] = {"url": url, "form": fields, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}
    return body
