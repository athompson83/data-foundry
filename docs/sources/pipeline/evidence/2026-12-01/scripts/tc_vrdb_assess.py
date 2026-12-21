#!/usr/bin/env python3
"""Round 37 (2026-12-01, re-run on the monthly file archived that day): Transport Canada Vehicle Recalls Database, assessed over the archived full file.

Run from the root of the extracted snapshot (see ../replay.sh). Reads only the three archived files and prints
a deterministic report: population, field coverage, the hit rates of the fixed rules that split the English
comment into issue, safety risk and correction, and a 25-recall sample evenly spaced by recall number.
Stdlib only.
"""
import collections, csv, re

rows = list(csv.DictReader(open('ca-tc-vehicle-recalls-database/vrdb_full_monthly.csv', encoding='utf-8-sig', newline='')))
licence = open('ca-tc-vehicle-recalls-database/open-government-licence-canada.html', encoding='utf-8').read()
package = open('ca-tc-vehicle-recalls-database/vrdb.package.json', encoding='utf-8').read()

rec = collections.OrderedDict()
models = collections.Counter()
for r in rows:
    rec.setdefault(r['RECALL_NUMBER_NUM'], r)
    models[r['RECALL_NUMBER_NUM']] += 1
n = len(rec)
pct = lambda k: f"{k}/{n} ({100 * k / n:.1f}%)"

REMEDY = re.compile(r'\b(Corrective Actions?|Correction)\s*:\s*', re.I)
ISSUE = re.compile(r'\bIssue\s*:\s*', re.I)
RISK = re.compile(r'\bSafety Risks?\s*:\s*', re.I)
NOTE = re.compile(r'\b(Additional )?Note\s*:\s*', re.I)


def split(text):
    """Fixed rules only: the remedy starts at the first Correction/Corrective Action(s) label; in the labelled
    format the issue and safety risk are the text after their labels, up to the next label."""
    out = {}
    m = REMEDY.search(text)
    if m:
        tail = text[m.end():]
        cut = NOTE.search(tail)
        out['remedy'] = (tail[:cut.start()] if cut else tail).strip()
    i, k = ISSUE.search(text), RISK.search(text)
    if i and k and i.end() <= k.start():
        out['issue'] = text[i.end():k.start()].strip()
        end = m.start() if m and m.start() > k.end() else len(text)
        out['risk'] = text[k.end():end].strip()
    return out

dates = sorted(r['RECALL_DATE_DTE'] for r in rec.values() if r['RECALL_DATE_DTE'])
parsed = {k: split(r['COMMENT_ETXT']) for k, r in rec.items()}
print('TRANSPORT CANADA VEHICLE RECALLS DATABASE: archived full file')
print(f"rows (one per recall and model): {len(rows)}")
print(f"columns: {', '.join(rows[0].keys())}")
print(f"distinct recall numbers: {n}")
print(f"recall dates: {dates[0]} to {dates[-1]}")
print(f"recalls dated 2026: {sum(1 for d in dates if d.startswith('2026'))}")
print(f"models per recall: median {sorted(models.values())[n // 2]}, max {max(models.values())}")
print(f"distinct makes: {len({r['MAKE_NAME_NM'] for r in rows})}")
print('recalls by category:')
for k, v in collections.Counter(r['CATEGORY_ETXT'] for r in rec.values()).most_common():
    print(f"  {k or '(blank)'}: {v}")
print('recalls by notification type:')
for k, v in collections.Counter(r['NOTIFICATION_TYPE_ETXT'] for r in rec.values()).most_common():
    print(f"  {k or '(blank)'}: {v}")
print('recalls by system type (top 10):')
for k, v in collections.Counter(r['SYSTEM_TYPE_ETXT'] for r in rec.values()).most_common(10):
    print(f"  {k or '(blank)'}: {v}")
print('field coverage over recalls:')
print(f"  manufacturer recall number: {pct(sum(1 for r in rec.values() if r['MANUFACTURER_RECALL_NO_TXT'].strip()))}")
print(f"  units affected above zero: {pct(sum(1 for r in rec.values() if r['UNIT_AFFECTED_NBR'] not in ('', '0.0', '0')))}")
print(f"  English comment: {pct(sum(1 for r in rec.values() if r['COMMENT_ETXT'].strip()))}")
print(f"  French comment other than 'Translation not available': {pct(sum(1 for r in rec.values() if r['COMMENT_FTXT'].strip() and 'not available' not in r['COMMENT_FTXT']))}")
print(f"  English comment characters: {sum(len(r['COMMENT_ETXT']) for r in rec.values())}")
print('deterministic split of the English comment:')
print(f"  remedy after a Correction / Corrective Action(s) label: {pct(sum(1 for p in parsed.values() if p.get('remedy')))}")
print(f"  labelled format (Issue: ... Safety Risk: ...): {pct(sum(1 for p in parsed.values() if p.get('issue') and p.get('risk')))}")
print(f"  no remedy label: {pct(sum(1 for p in parsed.values() if not p.get('remedy')))}")
by_decade = collections.OrderedDict()
for k, r in rec.items():
    d = r['RECALL_DATE_DTE'][:3] + '0s'
    a = by_decade.setdefault(d, [0, 0, 0])
    a[0] += 1
    a[1] += bool(parsed[k].get('remedy'))
    a[2] += bool(parsed[k].get('issue'))
print('  by decade of recall date (recalls, with remedy, labelled format):')
for d in sorted(by_decade):
    print(f"    {d}: {by_decade[d][0]}, {by_decade[d][1]}, {by_decade[d][2]}")
print('licence file:')
for q in ('You are free to:', 'Copy, modify, publish, translate, adapt, distribute or otherwise use the Information in any medium, mode or format for any lawful purpose.',
          'Contains information licensed under the Open Government Licence'):
    print(f"  contains {q!r}: {q in re.sub(r'<[^>]+>', '', licence)}")
print(f"package metadata names the licence id: {'ca-ogl-lgo' in package}")
keys = sorted(rec)
step = len(keys) // 25
print('sample: 25 recalls evenly spaced by recall number')
for k in keys[::step][:25]:
    r, p = rec[k], parsed[k]
    print(f"  {k} | {r['RECALL_DATE_DTE']} | {r['CATEGORY_ETXT']} | {r['MAKE_NAME_NM']} | system {r['SYSTEM_TYPE_ETXT']} | models {models[k]} | remedy {'yes' if p.get('remedy') else 'no'} | labelled {'yes' if p.get('issue') else 'no'} | {(p.get('remedy') or '')[:70]}")
