/**
 * PROTOTYPED runner for drug-cost-cms-nadac: structures every row of the fourteen CMS NADAC yearly tables (2013 to
 * 2026) and the First Time NADAC Rates table, as archived by the "Archive source snapshot" workflow on 2026-11-29
 * (research/pipeline/snapshots/drug-cost-cms-nadac/2026-11-29/snapshot.tar.gz), and writes per-field coverage.
 * Streams each file; nothing but counters, the distinct NDC set and one year's (NDC, as-of) keys is held in memory.
 *
 *   pnpm exec tsx tooling/prototypes/drug-cost-cms-nadac.ts <extracted drug-cost-cms-nadac/ directory> [coverage-fields.json] [--sample=30]
 *
 * `--sample=N` re-reads the tables and prints N weekly rows drawn (mulberry32, seed 20261206) from all rows in file
 * order (2013 first), each with its raw CSV fields and the structured record: the hand-check sample in
 * docs/sources/pipeline/prototypes/drug-cost-cms-nadac/handcheck.json.
 */
import { createReadStream, writeFileSync } from 'node:fs';
import { join } from 'node:path';

import {
  EXPLANATION_CODE_VALUES,
  firstTimeRow,
  nadacHeaderKind,
  nadacRow,
  structureFirstTimeRow,
  structureNadacRow,
  type StructuredNadacPrice,
} from '@data-foundry/drug-price-structuring';

const YEARS = Array.from({ length: 14 }, (_, i) => 2013 + i);

/** Splits one CSV line (RFC 4180 quoting). */
function splitLine(line: string): string[] {
  if (!line.includes('"')) return line.split(',');
  const out: string[] = [];
  let field = '';
  let quoted = false;
  for (let i = 0; i < line.length; i += 1) {
    const c = line[i]!;
    if (quoted) {
      if (c === '"') {
        if (line[i + 1] === '"') {
          field += '"';
          i += 1;
        } else quoted = false;
      } else field += c;
    } else if (c === '"') quoted = true;
    else if (c === ',') {
      out.push(field);
      field = '';
    } else field += c;
  }
  if (quoted) throw new Error('unterminated quoted field');
  out.push(field);
  return out;
}

const quotesBalanced = (s: string): boolean => {
  let n = 0;
  for (let i = s.indexOf('"'); i !== -1; i = s.indexOf('"', i + 1)) n += 1;
  return n % 2 === 0;
};

/** CSV records from a stream, one line at a time; a line with an open quote is joined to the next (quoted newline). */
async function* csvRecords(path: string): AsyncGenerator<string[]> {
  let rest = '';
  let pending = '';
  const emit = function* (raw: string): Generator<string[]> {
    const line = raw.endsWith('\r') ? raw.slice(0, -1) : raw;
    const record = pending === '' ? line : `${pending}\n${line}`;
    if (!quotesBalanced(record)) {
      pending = record;
      return;
    }
    pending = '';
    yield splitLine(record);
  };
  for await (const chunk of createReadStream(path, { encoding: 'utf8', highWaterMark: 1 << 22 })) {
    const text = rest + (chunk as string);
    const lines = text.split('\n');
    rest = lines.pop()!;
    for (const line of lines) yield* emit(line);
  }
  if (rest !== '') yield* emit(rest);
  if (pending !== '') throw new Error(`${path}: unterminated quoted field`);
}

const sampleFlag = process.argv.slice(2).find((a) => a.startsWith('--sample='));
const sampleSize = sampleFlag ? Number(sampleFlag.slice('--sample='.length)) : 0;
const args = process.argv.slice(2).filter((a) => !a.startsWith('--'));
const dir = args[0];
const output = args[1];
if (!dir) throw new Error('usage: drug-cost-cms-nadac.ts <drug-cost-cms-nadac directory> [coverage-fields.json] [--sample=30]');

const started = Date.now();
const hits: Record<string, number> = {};
const hit = (name: string, test: boolean) => {
  hits[name] = (hits[name] ?? 0) + (test ? 1 : 0);
};
const count = (table: Record<string, number>, key: string) => {
  table[key] = (table[key] ?? 0) + 1;
};
const units: Record<string, number> = {};
const classes: Record<string, number> = {};
const codeSets: Record<string, number> = {};
const codes: Record<string, number> = {};
const perYear: Record<string, unknown> = {};
const allNdcs = new Set<string>();
let rows = 0;
let errors = 0;
let duplicateKeys = 0;
let newestAsOf = '0000-00-00';
let newestFileNdcs = new Set<string>();
let minEffective = '9999-99-99';
let maxEffective = '0000-00-00';
let minPrice = Infinity;
let maxPrice = -Infinity;
const files: string[] = [];

for (const year of YEARS) {
  const path = join(dir, `nadac-${year}.csv`);
  files.push(path);
  let header = true;
  let yearRows = 0;
  const yearNdcs = new Set<string>();
  const asOfs = new Set<string>();
  const keys = new Set<string>();
  for await (const values of csvRecords(path)) {
    if (header) {
      if (nadacHeaderKind(values) !== 'weekly') throw new Error(`${path}: not a weekly NADAC table`);
      header = false;
      continue;
    }
    rows += 1;
    yearRows += 1;
    let p: StructuredNadacPrice;
    try {
      p = structureNadacRow(nadacRow(values));
    } catch (error) {
      errors += 1;
      if (errors <= 20) console.error(`${path} row ${yearRows}:`, (error as Error).message);
      continue;
    }
    const ndc = p.ndc.ndc11;
    allNdcs.add(ndc);
    yearNdcs.add(ndc);
    asOfs.add(p.as_of_date);
    const key = `${ndc}|${p.as_of_date}`;
    if (keys.has(key)) duplicateKeys += 1;
    else keys.add(key);
    if (p.as_of_date > newestAsOf) {
      newestAsOf = p.as_of_date;
      newestFileNdcs = new Set();
    }
    if (p.as_of_date === newestAsOf) newestFileNdcs.add(ndc);
    if (p.effective_date < minEffective) minEffective = p.effective_date;
    if (p.effective_date > maxEffective) maxEffective = p.effective_date;
    const price = Number(p.nadac_per_unit);
    if (price < minPrice) minPrice = price;
    if (price > maxPrice) maxPrice = price;
    count(units, p.pricing_unit);
    count(classes, p.rate_class);
    count(codeSets, p.explanation_codes.join(','));
    for (const c of p.explanation_codes) count(codes, String(c));
    const raw = p.raw;
    hit('ndc', true);
    hit('ndc.package_5_4_2', p.ndc.package_5_4_2.length === 13);
    hit('description', p.description !== '');
    hit('description_trimmed_or_respaced', p.description !== raw['NDC Description'] || /\s{2}/.test(p.description));
    hit('nadac_per_unit', true);
    hit('nadac_per_unit_above_zero', price > 0);
    hit('nadac_per_unit_verbatim', p.nadac_per_unit === raw['NADAC Per Unit']);
    hit('pricing_unit', true);
    hit('effective_date', true);
    hit('as_of_date', true);
    hit('effective_on_or_before_as_of', p.effective_date <= p.as_of_date);
    hit('pharmacy_type', true);
    hit('otc', true);
    hit('otc_true', p.otc);
    hit('explanation_codes', p.explanation_codes.length > 0);
    hit('explanation_codes_multiple', p.explanation_codes.length > 1);
    hit('explanation_code_1.0_normalised', /\.0\b/.test(raw['Explanation Code']));
    hit('rate_class', true);
    hit('corresponding_generic_nadac_per_unit', p.corresponding_generic_nadac_per_unit !== null);
    hit('corresponding_generic_effective_date', p.corresponding_generic_effective_date !== null);
    hit('corresponding_generic_effective_date_with_midnight_time', raw['Corresponding Generic Drug Effective Date'].endsWith(' 12:00:00 AM'));
    hit(`corresponding_generic_on_brand`, p.corresponding_generic_nadac_per_unit !== null && p.rate_class !== 'G');
  }
  const sorted = [...asOfs].sort();
  perYear[year] = { rows: yearRows, distinct_ndc: yearNdcs.size, weekly_as_of_dates: asOfs.size, as_of: [sorted[0], sorted[sorted.length - 1]] };
  console.error(`${year}: ${yearRows} rows, ${Math.round((Date.now() - started) / 1000)} s`);
}

// First Time NADAC Rates.
const ftPath = join(dir, 'nadac-first-time-rates.csv');
files.push(ftPath);
const ftHits: Record<string, number> = {};
const ftHit = (name: string, test: boolean) => {
  ftHits[name] = (ftHits[name] ?? 0) + (test ? 1 : 0);
};
const reasons: Record<string, number> = {};
const ftClasses: Record<string, number> = {};
let ftRows = 0;
let ftErrors = 0;
let ftIndicationChars = 0;
let ftHeader = true;
for await (const values of csvRecords(ftPath)) {
  if (ftHeader) {
    if (nadacHeaderKind(values) !== 'first-time') throw new Error(`${ftPath}: not the First Time NADAC Rates table`);
    ftHeader = false;
    continue;
  }
  ftRows += 1;
  try {
    const r = structureFirstTimeRow(firstTimeRow(values));
    count(reasons, r.primary_reason);
    count(ftClasses, r.drug_class);
    ftIndicationChars += r.brief_indication.length;
    ftHit('drug_product', true);
    ftHit('brief_indication', r.brief_indication !== '');
    ftHit('drug_class', true);
    ftHit('package_size', r.package_size !== null);
    ftHit('billing_unit', true);
    ftHit('nadac_rate', true);
    ftHit('active_ndcs', r.active_ndcs > 0);
    ftHit('primary_reason', true);
    ftHit('primary_reason_case_folded', r.primary_reason !== r.raw['Primary Reason Code']);
    ftHit('as_of_date', true);
    ftHit('classification', true);
    ftHit('classification_truncated_generi', r.raw['Classification for Rate Setting'] === 'Generi');
  } catch (error) {
    ftErrors += 1;
    if (ftErrors <= 20) console.error(`${ftPath} row ${ftRows}:`, (error as Error).message);
  }
}

const asFields = (table: Record<string, number>, of: number) => Object.fromEntries(Object.entries(table).map(([name, n]) => [name, { hits: n, of }]));
const summary = {
  rows,
  errors: errors + ftErrors,
  weekly_errors: errors,
  distinct_ndc: allNdcs.size,
  newest_as_of: newestAsOf,
  ndc_priced_in_newest_file: newestFileNdcs.size,
  effective_dates: [minEffective, maxEffective],
  nadac_per_unit_range: [minPrice, maxPrice],
  duplicate_ndc_as_of_within_year: duplicateKeys,
  pricing_units: units,
  rate_classes: classes,
  explanation_codes: Object.fromEntries(EXPLANATION_CODE_VALUES.map((c) => [String(c), codes[String(c)] ?? 0])),
  explanation_code_sets: Object.fromEntries(Object.entries(codeSets).sort(([, a], [, b]) => b - a)),
  per_year: perYear,
  fields: asFields(hits, rows),
  first_time_rates: {
    rows: ftRows,
    errors: ftErrors,
    brief_indication_chars: ftIndicationChars,
    primary_reasons: reasons,
    drug_classes: ftClasses,
    fields: asFields(ftHits, ftRows),
  },
  seconds: Math.round((Date.now() - started) / 1000),
};
console.log(JSON.stringify(summary, null, 1));
if (output) writeFileSync(output, `${JSON.stringify(summary, null, 2)}\n`);

if (sampleSize > 0) {
  let seed = 20261206;
  const rand = () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = seed;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  const picked = new Set<number>();
  while (picked.size < Math.min(sampleSize, rows)) picked.add(Math.floor(rand() * rows));
  const wanted = [...picked].sort((a, b) => a - b);
  const sample: unknown[] = [];
  let index = 0;
  for (const year of YEARS) {
    if (sample.length === wanted.length) break;
    const path = join(dir, `nadac-${year}.csv`);
    let header = true;
    let fileRow = 0;
    for await (const values of csvRecords(path)) {
      if (header) {
        header = false;
        continue;
      }
      fileRow += 1;
      if (index === wanted[sample.length]) {
        const p = structureNadacRow(nadacRow(values));
        const { raw, parser_version: _v, source: _s, ...structured } = p;
        sample.push({ index, file: `nadac-${year}.csv`, file_row: fileRow, raw: values, structured });
      }
      index += 1;
      if (sample.length === wanted.length) break;
    }
  }
  console.log(JSON.stringify({ handcheck_population: rows, handcheck_sample: sample }, null, 1));
}
