"""sec-8k-events, round 43 (2026-12-19): deterministic extraction of typed fields from 8-K Items 1.05, 1.03 and 4.01.

Stdlib only, no network. Run from inside the preserved inputs directory (index.json plus filings/<accession>.htm,
produced by sec8k_fetch.py); the result is printed to stdout, which replay.sh compares with sec8k_assess.json:
  cd <inputs> && python3 -I <evidence>/sec8k_assess.py > <evidence>/sec8k_assess.json

For each filing the Item section is located (the heading "Item N.NN" followed by the item title; the section ends at
the next item heading, the signature block or a forward-looking-statements heading), and typed fields are extracted:
  1.05 discovery_date, materiality (material | not_material | undetermined), ransomware, data_affected,
       operations_disrupted, law_enforcement (the disclosure date is the filing date in the EDGAR header)
  1.03 event (petition | confirmation | effective | receivership), court, chapter, case_number, petition_date
  4.01 change (dismissed | resigned | declined), change_date, former_auditor, new_auditor, adverse_or_disclaimer,
       going_concern, disagreements, reportable_events
A field "hits" when it is not null. Flags are always set (true/false) and their rate counts true values.
"""
import html, json, re
from collections import Counter

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
DATE = re.compile(r"\b(" + MONTHS + r")\s+(\d{1,2})\s*,\s*(\d{4})")
MNUM = {m: i + 1 for i, m in enumerate(MONTHS.split("|"))}
TITLES = {
    "1.05": r"Material\s+Cybersecurity",
    "1.03": r"Bankruptcy\s+or\s+Receivership",
    "4.01": r"Changes?\s+in\s+(?:the\s+)?Registrant[’'`s]*\s+Certifying\s+Accountants?",
}
END = re.compile(r"\n\s*Item\s*\d{1,2}\s*\.\s*\d{2}\b|\n\s*SIGNATURES?\b|\n\s*(?:Cautionary\s+(?:Note|Statement)|Forward[\s-]+Looking\s+Statements?)\b", re.I)


def text_of(raw):
    t = raw.decode("utf-8", "ignore")
    t = re.sub(r"(?is)<(script|style|head).*?</\1>", " ", t)
    t = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</h\d>|</li>", "\n", t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = html.unescape(t)
    t = re.sub(r"[ \t\xa0\u200b\u2009\u202f]+", " ", t)
    return re.sub(r"\n\s*\n+", "\n", t)


def section(t, item):
    num = item.replace(".", r"\s*\.\s*")
    m = re.search(r"Item\s*" + num + r"\s*[.:\-–—]?\s*" + TITLES[item], t, re.I)
    if not m:  # a heading without its title, not a cross-reference ("Item 1.03 of this Current Report")
        for c in re.finditer(r"Item\s*" + num + r"\b(?!\s*(?:of|in|above|below|is|are|hereof|herein|to)\b)", t, re.I):
            m = c
            break
    if not m:
        return None
    rest = t[m.end():]
    e = END.search(rest)
    return rest[: e.start() if e else 6000]


def iso(m):
    return f"{int(m.group(3)):04d}-{MNUM[m.group(1)]:02d}-{int(m.group(2)):02d}"


ABBR = re.compile(r"(?:\b(?:Inc|Corp|Co|Ltd|No|Nos|L\.P|N\.A|U\.S|Mr|Ms|Dr|St|Jr|P\.C|L\.L\.C|L\.L\.P|S\.A|N\.V|Bros|Cos|et al|Sec|v|vs)\.|\b[A-Z]\.)$")


def sentences(s):
    out = []
    for x in re.split(r"(?<=[.;])\s+(?=[A-Z“\"(])", re.sub(r"\s+", " ", s)):
        if out and ABBR.search(out[-1]):
            out[-1] += " " + x
        elif x.strip():
            out.append(x.strip())
    return out


def first_date(s):
    m = DATE.search(s)
    return iso(m) if m else None




def body_of(t):
    """The document before its signature block, for fields an Item section incorporates from elsewhere."""
    m = re.search(r"\n\s*SIGNATURES?\b", t)
    return t[: m.start()] if m else t


def negated(before):
    return bool(re.search(r"\b(not|no|neither|nor|none|without|never)\b|n[’']t\b", before, re.I))


# --- 1.05 -------------------------------------------------------------------------------------------------------
DISCOVER = re.compile(r"\b(discover\w*|detect\w*|identif\w*|became aware|become aware|learn\w*|notic\w*|observed|was alerted|alerted|was notified|were notified|experienced|determined that)\b", re.I)
MONTH_YEAR = re.compile(r"\b(" + MONTHS + r")\s+(\d{4})\b")
UNDETERMINED = re.compile(r"not\s+(?:yet\s+)?(?:been\s+)?(?:determined|able\s+to\s+(?:determine|estimate|assess)|confirmed|known)|has\s+not\s+(?:yet\s+)?determined|have\s+not\s+(?:yet\s+)?determined|unable\s+to\s+(?:determine|estimate|assess)|cannot\s+(?:yet\s+)?(?:be\s+)?(?:determined|estimated|reasonably\s+estimated|determine|estimate|predict)|too\s+early|(?:continu\w*\s+to|is|are)\s+(?:evaluat\w*|assess\w*|monitor\w*)\s+(?:whether|the\s+(?:full\s+)?(?:impact|scope|materiality|timing\s+and\s+materiality))|remains?\s+(?:unknown|uncertain|under\s+evaluation)|whether\s+the\s+incident\s+(?:is|will|may|has)", re.I)
IMPACT = re.compile(r"material(?:ly)?\s+(?:adverse\s+)?(?:impact|affect|effect)\w*|materially\s+(?:and\s+adversely\s+)?(?:impact|affect)\w*|(?:a|any)\s+material\s+(?:adverse\s+)?(?:impact|effect)", re.I)
ASSERT = re.compile(r"\b(will|would|has\s+had|have\s+had|had|is\s+reasonably\s+likely|are\s+reasonably\s+likely|was\s+reasonably\s+likely|determined|expects?|believes?|anticipates?|resulted|caused)\b", re.I)


def materiality_of(sec):
    """Classify each sentence that speaks of a material impact; material > undetermined > not_material."""
    found = set()
    for s in sentences(sec):
        m = IMPACT.search(s)
        if not m:
            if UNDETERMINED.search(s) and re.search(r"material", s, re.I):
                found.add("undetermined")
            continue
        before = s[: m.start()]
        if re.search(r"in\s+all\s+$", before):
            continue
        if UNDETERMINED.search(s):
            found.add("undetermined")
        elif negated(before[-140:]):
            found.add("not_material")
        elif re.search(r"\b(whether|if)\b", before[-140:], re.I):
            found.add("undetermined")
        elif ASSERT.search(before):
            found.add("material")
    for v in ("material", "undetermined", "not_material"):
        if v in found:
            return v
    return None


DATA = re.compile(r"exfiltrat\w*|personal(?:ly)?\s+(?:identifiable\s+)?(?:information|data)|\bPII\b|protected health information|\bPHI\b|(?:customer|employee|patient|client|member|consumer)s?['’]?\s+(?:personal\s+)?(?:data|information|records)|(?:impacted|affected|stolen|accessed|exfiltrated)\s+(?:data|information|files)|stole\s+(?:certain\s+)?(?:data|information|files)|data\s+(?:was|were|had been|may have been|has been)\s+(?:accessed|acquired|taken|stolen|copied|exfiltrated|viewed)|(?:accessed|acquired|obtained|copied|took)\s+(?:certain\s+)?(?:company\s+)?(?:data|information|files)", re.I)
DISRUPT = re.compile(r"disrupt\w*|offline|off-line|outage|shut\s*down|shutting\s+down|shut\s+(?:off|down)|interrupt\w*|took\s+[^.]{0,40}systems?\s+(?:down|offline)|isolat\w+\s+(?:the\s+|certain\s+)?(?:impacted|affected)?\s*systems|restor\w*\s+(?:the\s+)?(?:affected|impacted)\s+(?:services|systems|operations)|resume\s+normal\s+(?:business\s+)?operations", re.I)
PRIOR_REF = re.compile(r"(?:filed|furnished)\b[^.;]{0,60}?\bon\s*$|\bdated\s*$", re.I)


def flagged(sec, pattern):
    """True when a sentence matches the pattern and the match is not negated earlier in that sentence."""
    for s in sentences(sec):
        for m in pattern.finditer(s):
            if not re.search(r"\b(?:not|no|neither|nor|never|without)\b[^.;]{0,80}$", s[: m.start()], re.I):
                return True
    return False


def assess_105(sec, body):
    disc = None
    for s in sentences(sec):
        if not DISCOVER.search(s):
            continue
        for m in DATE.finditer(s):
            if PRIOR_REF.search(s[: m.start()]) or re.match(r"\s*\(\s*(?:the\s+)?[“\"]\s*(?:Prior|Original|Initial)", s[m.end():]):
                continue
            disc = iso(m)
            break
        if disc:
            break
    if disc is None:
        m = next((MONTH_YEAR.search(s) for s in sentences(sec) if DISCOVER.search(s) and MONTH_YEAR.search(s)), None)
        disc = f"{int(m.group(2)):04d}-{MNUM[m.group(1)]:02d}" if m else None
    return {
        "discovery_date": disc,
        "materiality": materiality_of(sec),
        "ransomware": bool(re.search(r"\bransomware\b|\bencrypt\w*", sec, re.I)),
        "data_affected": flagged(sec, DATA),
        "operations_disrupted": flagged(sec, DISRUPT),
        "law_enforcement": bool(re.search(r"law enforcement|\bFBI\b|Federal Bureau of Investigation", sec, re.I)),
    }


# --- 1.03 -------------------------------------------------------------------------------------------------------
STATE = r"(?:New\s+Jersey|New\s+York|New\s+Mexico|New\s+Hampshire|North\s+Carolina|South\s+Carolina|North\s+Dakota|South\s+Dakota|West\s+Virginia|Rhode\s+Island|Puerto\s+Rico|Columbia|[A-Z][a-z]+)"
COURT = re.compile(r"Bankruptcy\s+Court\s*(?:for\s+the|,)\s+((?:(?:Northern|Southern|Eastern|Western|Middle|Central)\s+)?District\s+of\s+" + STATE + r")")
OTHER_COURT = re.compile(r"((?:Ontario\s+)?Superior\s+Court\s+of\s+(?:Justice|Québec|Quebec)(?:\s+\(Commercial\s+List\))?|Grand\s+Court\s+of\s+the\s+Cayman\s+Islands|Supreme\s+Court\s+of\s+(?:British\s+Columbia|Bermuda|the\s+State\s+of\s+[A-Z][a-z]+)|High\s+Court\s+of\s+(?:Justice\s+)?(?:of\s+)?[A-Z][a-z]+(?:\s+(?:and\s+)?[A-Z][a-z]+)?|Court\s+of\s+Chancery\s+of\s+the\s+State\s+of\s+Delaware|[A-Z][a-z]+\s+Superior\s+Court\s+(?:for|of|in)\s+[A-Z][a-z]+\s+County|(?:Circuit|District|Superior)\s+Court\s+(?:of|for|in)\s+(?:the\s+)?[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\s+County|District\s+of\s+British\s+Columbia)")
CASE = re.compile(r"\b(?:Lead\s+)?Case\s+(?:Nos?\s*\.?|[Nn]umbers?)?\s*:?\s*(\d{2}\s*-\s*\d{3,7}|\d{2,4}[A-Z]{2,4}\d{3,6})\s*(?:\(\s*([A-Z]{2,5})\s*\))?", re.I)


CASE_ALT = re.compile(r"\b(\d:\d{2}-bk-\d{4,6}(?:-[A-Z]{2,4})?)|case\s+number\s+is\s+(\d{2}-\d{3,7})|In\s+re:?\s+[^()]{3,120}?\((?:Case\s+No\.?\s*)?(\d{2}-\d{4,6})\)", re.I)


def fields_103(text):
    court = COURT.search(text)
    court_v = re.sub(r"\s+", " ", court.group(1)) if court else None
    if court_v is None:
        oc = OTHER_COURT.search(text)
        court_v = re.sub(r"\s+", " ", oc.group(1)).strip() if oc else None
    ch = Counter(re.findall(r"\bchapter\s+(7|11|15)\b", text, re.I))
    chapter = ch.most_common(1)[0][0] if ch else None
    if chapter is None and re.search(r"\bCCAA\b|Companies[’'] Creditors Arrangement Act", text):
        chapter = "CCAA"
    case = CASE.search(text)
    case_v = (re.sub(r"\s+", "", case.group(1)) + (f" ({case.group(2)})" if case.group(2) else "")) if case else None
    if case_v is None:
        alt = CASE_ALT.search(text)
        case_v = next(g for g in alt.groups() if g) if alt else None
    pet = re.search(DATE.pattern + r"\s*\(\s*(?:the\s+)?[“\"]\s*(?:Petition|Commencement|Filing)\s+Date\s*[”\"]", text)
    petition = iso(pet) if pet else None
    if petition is None:
        petition = next((first_date(s) for s in sentences(text) if re.search(r"\b(filed|commenced|file|filing)\b", s, re.I) and re.search(r"petition|chapter\s+(?:7|11|15)|bankruptcy\s+code|CCAA|Bankruptcy\s+and\s+Insolvency", s, re.I) and DATE.search(s)), None)
    return {"court": court_v, "chapter": chapter, "case_number": case_v, "petition_date": petition}


def event_103(sec):
    if re.search(r"order\s+[^.]{0,160}confirm\w*|confirmation\s+order|confirmed\s+the\s+[^.]{0,60}plan|entered\s+[^.]{0,80}confirming", sec, re.I):
        return "confirmation"
    if re.search(r"convert\w*\s+[^.]{0,80}chapter\s+7", sec, re.I):
        return "conversion"
    if re.search(r"(?:filed|file|commenced)\s+[^.]{0,100}(?:voluntary\s+|involuntary\s+)?petitions?|petition\s+date|(?:filed|commenced)\s+[^.]{0,60}(?:chapter\s+(?:7|11|15)|proceedings?\s+under)", sec, re.I):
        return "petition"
    if re.search(r"\breceiver(?:ship)?\b", sec, re.I):
        return "receivership"
    if re.search(r"assignment\s+for\s+the\s+benefit\s+of\s+creditors|assignment\s+(?:in\s+bankruptcy|pursuant\s+to\s+the\s+[^.]{0,40}Bankruptcy)", sec, re.I):
        return "assignment"
    if re.search(r"effective\s+date\s+of\s+the\s+plan|plan\s+became\s+effective|emerged", sec, re.I):
        return "effective"
    return None


def assess_103(sec, body):
    out = {"event": event_103(sec) or event_103(body)}
    own = fields_103(sec)
    whole = fields_103(body)
    out.update({k: (v if v is not None else whole[k]) for k, v in own.items()})
    out["fields_from_outside_section"] = sorted(k for k, v in own.items() if v is None and whole[k] is not None)
    return out


# --- 4.01 -------------------------------------------------------------------------------------------------------
SUFFIX = r"(?:L\.L\.P\.|LLP|L\.L\.C\.|LLC|PLLC|P\.L\.L\.C\.|P\.C\.|PC|P\.A\.|CPAs?|PAC|Inc\.?|INC\.?|Ltd\.?|LTD\.?|Limited|LIMITED|Chartered(?:\s+Accountants)?|&\s+Co\.?|&\s+Company)"
TOKEN = r"(?:[A-Z0-9][\w'’.+\-&]*|&|and|of|de)"
NAME = r"([A-Z][\w'’.+\-&]*(?:,?\s+" + TOKEN + r"){0,7}?)"
DEFINED = re.compile(NAME + r"\s*,?\s*\(\s*(?:the\s+|collectively,?\s+)?[“\"]\s*([^”\"]{1,40}?)\s*[”\"]|" + NAME + r"\s*\(\s*(?:PCAOB|Firm)\s+(?:ID|No)")
PLAIN = re.compile(r"\b([A-Z][\w'’.+\-&]*(?:,?\s+" + TOKEN + r"){0,6}?,?\s+" + SUFFIX + r")(?![\w])")
LEAD = set("On The In By During As For From Effective Upon Following After Our Its Board Committee Registrant Item Report Form Current And Directors Also Accordingly Therefore Further Furthermore Additionally Previously Thereafter Subsequently Each That This With Whereas Pursuant Since Until While".split()) | set(MONTHS.split("|"))
NOT_FIRM = re.compile(r"\b((?<!& )Company|Board|Committee|Commission|Exchange|Regulation|Act|Report|Form|Item|Agreement|Merger|Plan|Directors|Business\s+Combination|Effective\s+Time|Closing|Sponsor|Holdings?\s+Corp|Acquisition\s+Corp)\b")
FIRMISH = re.compile(r"\b(?:L\.?L\.?P\.?|LLC|PLLC|P\.C\.|PC|P\.A\.|CPAs?|PAC|Chartered|Accountants?|Audit\w*|Assurance|Advisory|Partners|Ernst|Deloitte|KPMG|Pricewaterhouse\w*|PwC|BDO|Grant\s+Thornton|RSM|Marcum|Moss\s+Adams|Crowe|Baker\s+Tilly|CohnReznick|Mazars|Forvis|CBIZ|UHY|WithumSmith|Withum)\b|&\s*(?:Co|Company|Associates|Young|Touche)\b")
SHORT_COMPANY = re.compile(r"^(?:the\s+)?(?:Company|we|us|our|Registrant|Issuer|Board|Committee|Audit\s+Committee|Parent|Purchaser|Buyer|Seller|Sponsor|SPAC|Merger\s+Sub|Combined\s+Company|New\s+\w+|Holdings?)$", re.I)
FORMER_V = re.compile(r"\b(dismiss\w*|discharg\w*|resign\w*|declin\w*|terminat\w*|not\s+be\s+(?:re-?(?:appointed|engaged)|continuing)|not\s+(?:to\s+)?(?:continue|stand)|ceas\w*|replac\w*|parted\s+ways|chang\w*\s+from|predecessor|former)\b", re.I)
NEW_V = re.compile(r"\b(engag\w*|appoint\w*|approv\w*\s+(?:the\s+)?(?:engagement|appointment|selection|retention)|retain\w*|select\w*|ratif\w*|successor|new\s+independent)\b", re.I)


HEADING = re.compile(r"\.\s+|\b(?:Dismissal|Engagement|Resignation|Appointment|Termination|Change|Approval)\s+of\s+|\bFirm\.?\s+|\b(?:" + MONTHS + r")\s+\d{1,2},?\s+\d{4},?\s+")


def strip_lead(name):
    name = HEADING.split(name)[-1]
    half = name[: len(name) // 2].strip()
    if half and name == half + " " + half:
        name = half
    toks = name.replace(",", " , ").split()
    while toks and (toks[0] in LEAD or toks[0] == "," or re.fullmatch(r"[\d,.()]+", toks[0])):
        toks.pop(0)
    return re.sub(r"\s+,", ",", " ".join(toks)).strip(" ,")


def auditors(flat, filer):
    """Candidate audit firms in order: (position, name, short name or None)."""
    filer_head = re.sub(r"[^a-z0-9]", "", filer.split()[0].lower()) if filer else ""
    out, seen = [], set()
    cands = []
    for m in DEFINED.finditer(flat):
        name, short = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), None)
        cands.append((m.start(), strip_lead(name), short))
    for m in PLAIN.finditer(flat):
        cands.append((m.start(), strip_lead(m.group(1)), None))
    for pos, name, short in sorted(cands, key=lambda c: (c[0], -len(c[1] or ""))):
        if not name or len(name) < 3:
            continue
        head = re.sub(r"[^a-z0-9]", "", name.split()[0].lower())
        if head == filer_head or NOT_FIRM.search(name):
            continue
        if short and SHORT_COMPANY.match(short.strip()):
            continue
        if not (FIRMISH.search(name) or (short and re.search(r"Auditor|Accountant|Firm|^[A-Z]{2,6}$|^[A-Z][a-z]+$", short.strip()))):
            continue
        key = head
        if key in seen:
            continue
        seen.add(key)
        out.append((pos, name, short.strip() if short else None))
    return out


def role_at(flat, pos):
    start = max(flat.rfind(". ", 0, pos), flat.rfind("; ", 0, pos), pos - 400, 0)
    before = flat[start:pos]
    lastf = max((m.end() for m in FORMER_V.finditer(before)), default=-1)
    lastn = max((m.end() for m in NEW_V.finditer(before)), default=-1)
    if lastf > lastn:
        return "former"
    if lastn > lastf:
        return "new"
    end = flat.find(". ", pos)
    after = flat[pos: end if end > 0 else pos + 260]
    if re.search(r"\b(resign\w*|declin\w*|dismiss\w*|discharg\w*|would\s+not\s+stand|not\s+be\s+continuing|not\s+continu\w*)\b", after, re.I):
        return "former"
    if re.search(r"\b(engag\w*|appoint\w*)\b", after, re.I):
        return "new"
    return None


def role(flat, pos, name, short):
    """former if any mention of the firm (its name or defined short name) is governed by a dismissal, resignation or
    similar verb; otherwise new if any mention is governed by an engagement verb."""
    if short and re.search(r"Prior|Former|Predecessor|Previous|Old", short):
        return "former", pos
    if short and re.search(r"New|Successor|Incoming", short):
        return "new", pos
    keys = [re.escape(name)] + ([re.escape(short)] if short else [])
    roles = [(role_at(flat, m.start()), m.start()) for m in re.finditer("|".join(keys), flat)] or [(role_at(flat, pos), pos)]
    for want in ("former", "new"):
        hit = next((p for r, p in roles if r == want), None)
        if hit is not None:
            return want, hit
    return None, pos


def assess_401(sec, body, filer):
    flat = re.sub(r"\s+", " ", sec)
    change = None
    if re.search(r"declin\w*\s+to\s+stand|not\s+(?:to\s+)?stand\s+for\s+re|would\s+not\s+stand", flat, re.I):
        change = "declined"
    elif re.search(r"\bresign\w*", flat, re.I) and not re.search(r"\b(?:dismiss\w*|discharg\w*)", flat, re.I):
        change = "resigned"
    elif re.search(r"\b(?:dismiss\w*|discharg\w*|parted\s+ways|not\s+be\s+continuing|terminat\w*\s+(?:the\s+)?(?:engagement|services))", flat, re.I):
        change = "dismissed"
    elif re.search(r"\b(?:engag\w*|appoint\w*)\b", flat, re.I):
        change = "engaged_only"
    former = new = None
    for pos, name, short in auditors(flat, filer):
        r, at = role(flat, pos, name, short)
        if r == "former" and former is None:
            former = (at, name)
        elif r == "new" and new is None:
            new = (at, name)
    change_date = None
    if former:
        # The date of the sentence that carries the dismissal or resignation; fiscal period ends are skipped.
        a = max(flat.rfind(". ", 0, former[0]), 0)
        b = flat.find(". ", former[0])
        for m in DATE.finditer(flat[a: b if b > 0 else former[0] + 400]):
            if not re.search(r"(?:end(?:ed|ing)|through|year|period)\s*$", flat[a: a + m.start()][-30:], re.I):
                change_date = iso(m)
                break
    ss = sentences(sec)
    adverse = None
    for s in ss:
        m = re.search(r"adverse\s+opinion|disclaimer\s+of\s+opinion", s, re.I)
        if m:
            adverse = (adverse or False) or not negated(s[: m.start()])
    going = None
    for s in ss:
        m = re.search(r"going\s+concern", s, re.I)
        if m:
            g = bool(re.search(r"except|other\s+than|however|includ\w*|contain\w*\s+(?:an\s+)?explanatory|substantial\s+doubt", s, re.I)) or not negated(s[: m.start()])
            going = (going or False) or g
    disagree = None
    for s in ss:
        m = re.search(r"disagreements?", s, re.I)
        if m:
            disagree = not negated(s[max(0, m.start() - 160): m.start()])
            break
    reportable = None
    for s in ss:
        if re.search(r"reportable\s+events?|material\s+weakness", s, re.I):
            mw = re.search(r"material\s+weakness", s, re.I)
            if mw and (re.search(r"except|other\s+than|following|identified|advised|existence|disclosed|reported", s, re.I) or not negated(s[: mw.start()])):
                reportable = True
            elif reportable is None:
                m = re.search(r"reportable\s+events?", s, re.I)
                reportable = not negated(s[: m.start()]) if m else None
    return {
        "change": change, "change_date": change_date,
        "former_auditor": former[1] if former else None, "new_auditor": new[1] if new else None,
        "adverse_or_disclaimer": adverse, "going_concern": going,
        "disagreements": disagree, "reportable_events": reportable,
    }


FLAGS = {"ransomware", "data_affected", "operations_disrupted", "law_enforcement"}
TALLY = ("materiality", "event", "chapter", "change", "disagreements", "reportable_events", "adverse_or_disclaimer", "going_concern")

index = json.load(open("index.json"))
out = {"items": {}, "filings": []}
for item in ("1.05", "1.03", "4.01"):
    rows = [r for r in index if r["item"] == item]
    stats = Counter()
    values = {}
    for r in rows:
        t = text_of(open(r["path"], "rb").read())
        sec = section(t, item)
        rec = {"item": item, "adsh": r["adsh"], "form": r["form"], "file_date": r["file_date"], "url": r["url"],
               "section_found": sec is not None, "section_chars": len(sec) if sec else 0}
        if sec:
            body = body_of(t)
            fields = assess_105(sec, body) if item == "1.05" else assess_103(sec, body) if item == "1.03" else assess_401(sec, body, r["filer"])
            rec.update(fields)
            for k, v in fields.items():
                if k == "fields_from_outside_section":
                    for f in v:
                        stats[f"{f}_from_outside_section"] += 1
                    continue
                stats[k] += bool(v) if k in FLAGS else (v is not None)
                if k in TALLY:
                    values.setdefault(k, Counter())[str(v)] += 1
        stats["section_found"] += sec is not None
        out["filings"].append(rec)
    n = len(rows)
    out["items"][item] = {
        "filings": n,
        "forms": dict(Counter(r["form"] for r in rows)),
        "file_date_range": [min(r["file_date"] for r in rows), max(r["file_date"] for r in rows)] if rows else None,
        "hits": dict(sorted(stats.items())),
        "hit_rate": {k: round(v / n, 3) for k, v in sorted(stats.items())} if n else {},
        "value_counts": {k: dict(sorted(c.items())) for k, c in sorted(values.items())},
    }
print(json.dumps(out, indent=1, sort_keys=True, ensure_ascii=False))
