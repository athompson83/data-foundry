"""dsc-fda-drug-safety-communications, round 44 (2026-12-20): deterministic extraction of typed fields from every FDA
Drug Safety Communication page.

Stdlib only, no network. Run from inside the preserved inputs directory (index.json plus pages/<slug>.html,
produced by dsc_fetch.py); the result is printed to stdout, which replay.sh compares with dsc_assess.json:
  cd <inputs> && python3 -I <evidence>/dsc_assess.py > <evidence>/dsc_assess.json

The page body is the text of <main> from the page title to "Content current as of". Fields:
  communication_date   the dated line on the page ("01-28-2020 FDA Drug Safety Communication" or
                       "FDA Drug Safety Communication – November 9, 2026"); compared with the index table date
  generic_names        nonproprietary names; brand_names: proprietary names. Taken from the title's
                       "name (name, name)" groups, the "What is/are X ...?" heading and product tables with
                       Generic/Brand (or Trade) name columns. A name is generic when the page body writes it in lower
                       case at least once (FDA writes nonproprietary names in lower case), brand otherwise; table
                       columns decide for table rows.
  drug_class           a pharmacologic class named in the title or the "What is/are" heading (fixed vocabulary
                       CLASSES), else the therapeutic descriptor before "medicine(s)/drug(s)" in the title
  safety_issue         a phrase from the title ("risk of ...", "warning about ...", ...), else the first sentence
                       of the "What safety concern ..." section
  action_type          one of boxed_warning_added_or_updated, label_change_or_contraindication, rems_change,
                       restriction, withdrawal_or_market_removal, under_evaluation, other; read from the
                       "What is FDA doing?" section (else the first 1,500 characters of the body) and the title,
                       first matching rule in that order of precedence: withdrawal, boxed warning, REMS,
                       restriction, label change, evaluation. action_labels lists every rule that matched;
                       removal is true when the action removes a warning or a REMS.
  application_numbers  NDA/BLA numbers cited in the body text or in links (Drugs@FDA ApplNo= links and
                       drugsatfda_docs label PDFs NNNNNNsSSSlbl.pdf); label_links: those label PDFs and
                       DailyMed setid links
A field "hits" when it is not null or empty.
"""
import html, json, re
from collections import Counter

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
MNUM = {m: i + 1 for i, m in enumerate(MONTHS.split("|"))}

CLASSES = [
    ("benzodiazepines", r"benzodiazepine"),
    ("opioids", r"\bopioid"),
    ("statins", r"\bstatins?\b"),
    ("NSAIDs", r"\bNSAIDs?\b|nonsteroidal anti-inflammatory"),
    ("GLP-1 receptor agonists", r"GLP-1 RAs?\b|glucagon-like peptide-1 receptor agonist"),
    ("JAK inhibitors", r"\bJAK\b|janus kinase"),
    ("CDK4/6 inhibitors", r"CDK ?4/6"),
    ("PI3K inhibitors", r"\bPI3K"),
    ("SGLT2 inhibitors", r"SGLT2"),
    ("sodium channel blockers", r"sodium channel blocker"),
    ("iodinated contrast media", r"(?:iodine-containing|iodinated) contrast|\bICM\b"),
    ("gabapentinoids", r"gabapentinoid"),
    ("fluoroquinolones", r"fluoroquinolone"),
    ("antihistamines", r"antihistamine"),
    ("antipsychotics", r"antipsychotic"),
    ("antiseizure medicines", r"antiseizure|anticonvulsant|antiepileptic"),
    ("prescription stimulants", r"\bstimulants?\b"),
    ("hand sanitizers", r"hand sanitizer"),
    ("nasal decongestants", r"nasal decongestant"),
    ("hepatitis C antivirals", r"hepatitis C medicine"),
    ("weight-loss medicines", r"weight[- ]loss (?:drug|medicine)"),
]
STOP = set("""a an the of for with and or to in on by from about taking take use used using called caused containing
medicine medicines drug drugs medication medications patch injection injections product products labeling label
fda requires required requiring adds add warns warn warning approves approve that cases patients patient risk
treat treatment certain all other these this its their over-the-counter otc prescription weight loss""".split())
ABBR = re.compile(r"^[A-Z0-9][A-Z0-9 .\-/]*s?$")


def text_of(raw):
    t = raw
    t = re.sub(r"(?is)<(script|style|head|nav).*?</\1>", " ", t)
    t = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</h\d>|</li>|</td>|</th>", "\n", t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = html.unescape(t)
    t = re.sub(r"[ \t\xa0\u200b\u2009\u202f]+", " ", t)
    return re.sub(r"\n\s*\n+", "\n", t)


def norm(s):
    return re.sub(r"\s+", " ", s).strip(" ,.;:")


def page_body(raw):
    main = raw[raw.find("<main"):] if "<main" in raw else raw
    t = text_of(main)
    end = t.find("Content current as of")
    return t[:end] if end > 0 else t


def comm_date(t):
    m = re.search(r"\b(\d{1,2})-(\d{1,2})-(\d{4})\s*FDA Drug Safety Communication", t)
    if m:
        return f"{int(m.group(3)):04d}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
    m = re.search(r"FDA Drug Safety Communication\s*[–—-]?\s*(" + MONTHS + r")\s+(\d{1,2}),\s*(\d{4})", t)
    if m:
        return f"{int(m.group(3)):04d}-{MNUM[m.group(1)]:02d}-{int(m.group(2)):02d}"
    m = re.search(r"\[\s*(\d{1,2})-(\d{1,2})-(\d{4})\s*\]", t)
    if m:
        return f"{int(m.group(3)):04d}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
    return None


def sections(t):
    """Split the body at question headings ('What is FDA doing?' ...); returns {heading: text}."""
    out = {}
    parts = re.split(r"\n\s*((?:What|How|Why|Where|Who)\b[^\n?]{0,160}\?)\s*\n", t)
    for i in range(1, len(parts) - 1, 2):
        out.setdefault(norm(parts[i]), parts[i + 1])
    return out


def find_section(secs, rx):
    for h, body in secs.items():
        if re.search(rx, h, re.I):
            return h, body
    return None, None


def split_names(s):
    s = re.sub(r"\band other (?:trade|brand) names\b|\bgenerics?\b|\bothers\b", "", s, flags=re.I)
    out = []
    for p in re.split(r",|;|/|\band\b|\bor\b", s):
        p = norm(p)
        if p:
            out.append(p)
    return out


def outer_names(before):
    """The name(s) written just before a parenthesis: the words after the last stop word, split at commas."""
    keep = []
    for w in reversed(before.split()[-6:]):
        lw = w.lower().strip(",;:")
        if lw in STOP or not re.match(r"^[\w’'\-ōéè]+$", w.strip(",")):
            break
        keep.insert(0, w)
    return split_names(" ".join(keep))


def names_from_title(title):
    found = []
    for m in re.finditer(r"([^()]*?)\(([^()]+)\)", title):
        inner = m.group(2)
        if ABBR.match(inner.strip()) and len(inner.strip()) <= 12:
            continue  # an abbreviation such as (GLP-1 RAs), (OTC), (REMS), (NAION)
        found += outer_names(m.group(1).strip())
        found += [n for n in split_names(inner) if not ABBR.match(n)]
    return found


def names_from_heading(secs):
    for h in secs:
        m = re.match(r"What (?:is|are) (?:the |a |an )?(.+?)(?:,)?(?: and how (?:can|could|do|does) (?:it|they)[^?]*| used for[^?]*)?\?$", h)
        if m and not re.match(r"(?:FDA|my|the risk)\b", m.group(1), re.I):
            s = re.sub(r"\(([^()]+)\)", r", \1", m.group(1))
            return [n for n in split_names(s) if not ABBR.match(n)]
    return []


def table_pairs(raw):
    pairs = []
    for tb in re.findall(r"(?is)<table.*?</table>", raw):
        rows = [[norm(html.unescape(re.sub(r"<[^>]+>", " ", c))) for c in re.findall(r"(?is)<t[hd][^>]*>(.*?)</t[hd]>", tr)]
                for tr in re.findall(r"(?is)<tr.*?</tr>", tb)]
        if not rows:
            continue
        hdr = [c.lower() for c in rows[0]]
        gi = next((i for i, c in enumerate(hdr) if "generic" in c or "active ingredient" in c), None)
        bi = next((i for i, c in enumerate(hdr) if "brand" in c or "trade" in c), None)
        if gi is None or bi is None:
            continue
        for r in rows[1:]:
            if len(r) > max(gi, bi):
                g = norm(re.sub(r"[*†‡§]+", "", r[gi]))
                bs = [norm(re.sub(r"[*†‡§]+", "", b)) for b in split_names(re.sub(r"\([^()]*\)?", "", r[bi]))]
                pairs.append((g, [b for b in bs if re.search(r"[A-Za-z]{2}", b) and not re.match(r"no brand", b, re.I)]))
    return pairs


def is_class_term(n):
    return any(re.search(rx, n, re.I) for _, rx in CLASSES) or re.search(r"\b(?:medicines|drugs|products|class)\b", n, re.I)


def classify_names(cands, body, pairs):
    generic, brand = [], []
    low = body
    for n in cands:
        n = norm(re.sub(r"\b(?:tablets?|capsules?|injection|oral|extended-release|transdermal system|for injectable suspension|patch)\b", "", n, flags=re.I))
        if not n or len(n) < 3 or is_class_term(n) or n.lower() in STOP:
            continue
        if re.search(r"(?<![A-Za-z])" + re.escape(n.lower()) + r"(?![A-Za-z])", low):
            if n.lower() not in generic:
                generic.append(n.lower())
        elif n not in brand:
            brand.append(n)
    for g, bs in pairs:
        if g and g.lower() not in generic:
            generic.append(g.lower())
        for b in bs:
            if b and b not in brand:
                brand.append(b)
    return generic, brand


def drug_class(title, heading_text, body_head):
    for label, rx in CLASSES:
        if re.search(rx, title, re.I) or (heading_text and re.search(rx, heading_text, re.I)):
            return label, "vocabulary"
    m = re.search(r"\b((?:[a-z][\w-]*\s){0,2}?[a-z][\w-]*)\s+(?:medicines?|drugs?|medications?)\b", title)
    if m:
        words = []
        for w in m.group(1).split():  # the words after the last stop word
            words = [] if w.lower() in STOP | {"approval", "disease", "pain"} else words + [w]
        if words:
            return " ".join(words) + " medicines", "title_descriptor"
    return None, None


ISSUE_END = r"(?=\s+(?:with|in (?:patients|babies|people|adults|children)|when|due to|for|from|associated with|taking|caused by|after|if)\b|;|$)"
ISSUE_RULES = [
    r"\brisks? of ([^;]+?)" + ISSUE_END,
    r"\b(?:warns?|warning|cautions?|alerts?)\s+(?:about|of|that|against)\s+(?:the\s+)?(?:possible\s+|potential\s+|rare\s+but\s+)?([^;]+?)" + ISSUE_END,
    r"\bwarnings? (?:about|for) ([^;]+?)" + ISSUE_END,
    r"\bdue to ([^;]+?)" + ISSUE_END,
    r"\babout ([^;]+?)" + ISSUE_END,
    r"^(?:serious )?([^;]+?) being observed",
    r"\bcases of ([^;]+?)" + ISSUE_END,
]


def safety_issue(title, concern):
    for rx in ISSUE_RULES:
        m = re.search(rx, title, re.I)
        if m and len(m.group(1).split()) <= 14:
            return norm(m.group(1)), "title"
    if concern:
        s = re.split(r"(?<!U\.S\.)(?<=[.!?])\s", norm(concern), maxsplit=1)[0]
        return s[:300], "concern_section"
    return None, None


ACTION_RULES = [
    ("withdrawal_or_market_removal", r"withdrawn|(?:request\w*|announc\w*)\s+(?:the\s+)?withdraw|withdraw\w* (?:the |its )?(?:approval|application|NDA|BLA)|withdrawal of (?:the |its )?(?:approval|application|[A-Z]\w+)|removed? from the market|market withdrawal|stop(?:ped)? marketing|approval[^.]{0,60}withdrawn"),
    ("boxed_warning_added_or_updated", r"boxed warning"),
    ("rems_change", r"\bREMS\b|risk evaluation and mitigation strateg"),
    ("restriction", r"\brestrict|\blimit(?:s|ing)? (?:the )?use|should only be (?:used|prescribed)|no longer be used|avoid (?:the )?use"),
    ("label_change_or_contraindication", r"(?:requir|add|updat|revis|approv|strengthen|chang|includ)\w*[^.]{0,120}(?:label|prescribing information|warnings? and precautions|medication guide|drug facts|warning|contraindicat)|(?:label|prescribing information|warning)[^.]{0,80}(?:requir|add|updat|revis|approv|chang)\w*|contraindicat"),
    ("under_evaluation", r"\b(?:evaluating|investigating|reviewing|investigation|under review|ongoing (?:review|evaluation)|will (?:evaluate|review|investigate))\b"),
]


def action(title, doing):
    text = (title + "\n" + (doing or "")).replace("\n", " ")
    labels = [k for k, rx in ACTION_RULES if re.search(rx, text, re.I)]
    removal = bool(re.search(r"remov\w*[^.]{0,80}(?:boxed warning|warning|REMS|risk evaluation)|(?:REMS|warning)[^.]{0,40}(?:eliminat|no longer)", text, re.I))
    primary = labels[0] if labels else "other"
    if primary == "boxed_warning_added_or_updated" and removal and re.search(r"remov\w*[^.]{0,40}boxed warning", text, re.I):
        primary = "label_change_or_contraindication"  # removing a Boxed Warning is a label change, not an addition
    return primary, labels, removal


def identifiers(raw_main, body):
    apps, labels = set(), set()
    for kind, num in re.findall(r"\b(NDA|BLA)\s*(?:#|No\.?|number)?\s*(\d{6})\b", body):
        apps.add(f"{kind} {num}")
    for href in re.findall(r'href="([^"]+)"', raw_main):
        href = html.unescape(href)
        m = re.search(r"[?&]ApplNo=(\d{6})", href, re.I)
        if m:
            apps.add(f"ApplNo {m.group(1)}")
        m = re.search(r"drugsatfda_docs/label/\d{4}/(\d{6})s\d+lbl\.pdf", href, re.I)
        if m:
            apps.add(f"ApplNo {m.group(1)}")
            labels.add(href.split("#")[0])
        m = re.search(r"dailymed\.nlm\.nih\.gov/dailymed/drugInfo\.cfm\?setid=([0-9a-f-]{36})", href, re.I)
        if m:
            labels.add("dailymed setid " + m.group(1).lower())
    return sorted(apps), sorted(labels)


index = json.load(open("index.json"))
out = {"communications": [], "method": __doc__.strip().splitlines()[0]}
stats, actions, removals, classes_src, issue_src = Counter(), Counter(), Counter(), Counter(), Counter()
for r in index:
    raw = open(r["path"], "rb").read().decode("utf-8", "ignore")
    raw_main = raw[raw.find("<main"):] if "<main" in raw else raw
    body = page_body(raw)
    secs = sections(body)
    date = comm_date(body)
    _, concern = find_section(secs, r"^What (?:safety (?:concern|information) )?is FDA announcing|What safety concern")
    _, doing = find_section(secs, r"^What is FDA doing")
    heading_names = names_from_heading(secs)
    heading_text = next((h for h in secs if re.match(r"What (?:is|are) (?!FDA|my)", h)), None)
    cands = names_from_title(r["title"]) + heading_names
    generic, brand = classify_names(cands, body, table_pairs(raw_main))
    dclass, csrc = drug_class(r["title"], heading_text, body[:1500])
    issue, isrc = safety_issue(r["title"], concern)
    dl = re.search(r"FDA Drug Safety Communication", body)
    primary, labels, removal = action(r["title"], doing if doing else body[dl.end() if dl else 0:][:1500])
    apps, label_links = identifiers(raw_main, body)
    rec = {
        "url": r["url"], "index_date": r["date"], "title": r["title"],
        "communication_date": date, "date_matches_index": date == r["date"] if date else None,
        "generic_names": generic, "brand_names": brand, "drug_class": dclass, "drug_class_source": csrc,
        "safety_issue": issue, "safety_issue_source": isrc,
        "action_type": primary, "action_labels": labels, "removal": removal,
        "doing_section_found": doing is not None, "concern_section_found": concern is not None,
        "application_numbers": apps, "label_links": label_links, "body_chars": len(norm(body)),
    }
    out["communications"].append(rec)
    stats["communication_date"] += date is not None
    stats["date_matches_index"] += bool(rec["date_matches_index"])
    stats["generic_names"] += bool(generic)
    stats["brand_names"] += bool(brand)
    stats["any_drug_name"] += bool(generic or brand)
    stats["drug_class"] += dclass is not None
    stats["drug_name_or_class"] += bool(generic or brand or dclass)
    stats["safety_issue"] += issue is not None
    stats["action_type_not_other"] += primary != "other"
    stats["application_numbers"] += bool(apps)
    stats["label_links"] += bool(label_links)
    stats["doing_section_found"] += doing is not None
    stats["concern_section_found"] += concern is not None
    actions[primary] += 1
    removals[primary] += removal
    classes_src[str(csrc)] += 1
    issue_src[str(isrc)] += 1
n = len(index)
out["summary"] = {
    "communications": n,
    "date_range": [index[0]["date"], index[-1]["date"]] if index else None,
    "by_year": dict(sorted(Counter(r["date"][:4] for r in index).items())),
    "hits": dict(sorted(stats.items())),
    "hit_rate": {k: round(v / n, 3) for k, v in sorted(stats.items())} if n else {},
    "action_type": dict(sorted(actions.items())),
    "removal_by_action_type": {k: v for k, v in sorted(removals.items()) if v},
    "drug_class_source": dict(sorted(classes_src.items())),
    "safety_issue_source": dict(sorted(issue_src.items())),
    "distinct_application_numbers": len({a for c in out["communications"] for a in c["application_numbers"]}),
    "body_chars_total": sum(c["body_chars"] for c in out["communications"]),
}
print(json.dumps(out, indent=1, sort_keys=True, ensure_ascii=False))
