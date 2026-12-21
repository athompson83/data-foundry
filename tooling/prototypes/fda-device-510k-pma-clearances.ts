/**
 * PROTOTYPED runner for fda-device-510k-pma-clearances: structures every record of the openFDA device 510(k), PMA and
 * product-classification bulk partitions archived by the "Archive source snapshot" workflow on 2026-11-29
 * (research/pipeline/snapshots/fda-device-510k-pma-clearances/2026-11-29/snapshot.tar.gz), resolves each product code
 * to its classification, and writes per-field coverage. The 1.6 GB 510(k) JSON is inflated straight from the archived
 * zip and split into records as it streams; only counters and the K-number to decision-date map are held in memory.
 *
 *   pnpm exec tsx tooling/prototypes/fda-device-510k-pma-clearances.ts <extracted fda-device-510k-pma-clearances/ directory> [coverage.json] [--pdfs=<summary-pdfs directory>] [--sample=30] [--handcheck=<handcheck.json>]
 *
 * `--pdfs` also runs the summary-text parser over each `K*.pdf` in that directory (the 30 PDFs of the 2026-12-03 round
 * archive), converting it with `pdftotext -layout` (poppler). `--sample=N` prints N records drawn (mulberry32, seed
 * 20261213) as two thirds 510(k) and one third PMA, each with its raw fields (personal data removed) and the structured
 * record: the hand-check sample in docs/sources/pipeline/prototypes/fda-device-510k-pma-clearances/handcheck.json.
 * `--handcheck` merges that file's `precision` block into the coverage written.
 */
import { createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { closeSync, existsSync, fstatSync, openSync, readFileSync, readSync, readdirSync, writeFileSync, createReadStream } from 'node:fs';
import { join } from 'node:path';
import { StringDecoder } from 'node:string_decoder';
import { createInflateRaw, inflateRawSync } from 'node:zlib';

import {
  AO_CATEGORIES,
  ClassificationIndex,
  PARSER_VERSION,
  structure510k,
  structureClassification,
  structurePma,
  structureSummaryText,
  type Structured510k,
  type StructuredClassification,
  type StructuredPma,
} from '@data-foundry/device-clearance-structuring';

const KEY = 'fda-device-510k-pma-clearances';
const ARCHIVE = {
  bucket: 'data-foundry-raw-artifacts',
  key: `research/pipeline/snapshots/${KEY}/2026-11-29/snapshot.tar.gz`,
  bytes: 275958353,
  sha256: '9e98ae7e0d8bdc9844956f8dd431c080b233123a06b264ff7b9e53ff80817f37',
};
const PARTITIONS = {
  k510: 'device-510k.json.zip',
  pma: 'device-pma.json.zip',
  classification: 'device-classification.json.zip',
} as const;

const flags = Object.fromEntries(
  process.argv
    .slice(2)
    .filter((a) => a.startsWith('--'))
    .map((a) => {
      const [k, ...v] = a.slice(2).split('=');
      return [k!, v.join('=')];
    }),
);
const args = process.argv.slice(2).filter((a) => !a.startsWith('--'));
const dir = args[0];
const output = args[1];
const sampleSize = flags['sample'] ? Number(flags['sample']) : 0;
if (!dir) throw new Error('usage: fda-device-510k-pma-clearances.ts <extracted directory> [coverage.json] [--pdfs=dir] [--sample=30] [--handcheck=file]');

/* ---------------------------------------------------------------- archive integrity */

const manifest = JSON.parse(readFileSync(join(dir, 'manifest.json'), 'utf8')) as {
  files: { path: string; bytes: number; sha256: string }[];
};
for (const f of manifest.files) {
  const bytes = readFileSync(join(dir, f.path));
  const sha = createHash('sha256').update(bytes).digest('hex');
  if (bytes.length !== f.bytes || sha !== f.sha256) throw new Error(`${f.path}: does not match manifest.json`);
}

/* ---------------------------------------------------------------- zip and JSON streaming */

/** Locates the single member of a zip archive from its central directory: data offset, sizes and method. */
function zipMember(path: string): { name: string; start: number; compressed: number; size: number; method: number } {
  const fd = openSync(path, 'r');
  try {
    const total = fstatSync(fd).size;
    const tailLength = Math.min(total, 65_557);
    const tail = Buffer.alloc(tailLength);
    readSync(fd, tail, 0, tailLength, total - tailLength);
    const eocd = tail.lastIndexOf(Buffer.from([0x50, 0x4b, 0x05, 0x06]));
    if (eocd === -1) throw new Error(`${path}: no end of central directory`);
    if (tail.readUInt16LE(eocd + 10) !== 1) throw new Error(`${path}: expected one member`);
    const cdOffset = tail.readUInt32LE(eocd + 16);
    const cd = Buffer.alloc(46 + 1024);
    readSync(fd, cd, 0, cd.length, cdOffset);
    if (cd.readUInt32LE(0) !== 0x02014b50) throw new Error(`${path}: bad central directory`);
    const method = cd.readUInt16LE(10);
    const compressed = cd.readUInt32LE(20);
    const size = cd.readUInt32LE(24);
    const nameLength = cd.readUInt16LE(28);
    const localOffset = cd.readUInt32LE(42);
    if ([compressed, size, localOffset].includes(0xffffffff)) throw new Error(`${path}: zip64 member not supported`);
    const name = cd.subarray(46, 46 + nameLength).toString('utf8');
    const local = Buffer.alloc(30);
    readSync(fd, local, 0, 30, localOffset);
    if (local.readUInt32LE(0) !== 0x04034b50) throw new Error(`${path}: bad local header`);
    const start = localOffset + 30 + local.readUInt16LE(26) + local.readUInt16LE(28);
    return { name, start, compressed, size, method };
  } finally {
    closeSync(fd);
  }
}

function readSmallPartition(path: string): { meta: Record<string, unknown>; results: unknown[] } {
  const m = zipMember(path);
  if (m.method !== 8) throw new Error(`${path}: member is not deflated`);
  const raw = readFileSync(path).subarray(m.start, m.start + m.compressed);
  return JSON.parse(inflateRawSync(raw).toString('utf8')) as { meta: Record<string, unknown>; results: unknown[] };
}

/**
 * Streams an openFDA bulk partition (`{"meta": {...}, "results": [ {...}, ... ]}`) record by record, inflating the
 * zip member as it reads. Calls `onMeta` once with the parsed meta block, then `onRecord` with each parsed record.
 */
async function streamPartition(
  path: string,
  onMeta: (meta: { results: { total: number } } & Record<string, unknown>) => void,
  onRecord: (record: unknown, index: number) => void,
): Promise<{ records: number; bytes: number }> {
  const m = zipMember(path);
  if (m.method !== 8) throw new Error(`${path}: member is not deflated`);
  const decoder = new StringDecoder('utf8');
  let header = '';
  let inResults = false;
  let finished = false;
  let depth = 0;
  let inString = false;
  let escaped = false;
  let pieces: string[] = [];
  let pieceStart = -1;
  let index = 0;
  let bytes = 0;
  const source = createReadStream(path, { start: m.start, end: m.start + m.compressed - 1, highWaterMark: 1 << 22 }).pipe(createInflateRaw());
  for await (const chunk of source) {
    bytes += (chunk as Buffer).length;
    let text = decoder.write(chunk as Buffer);
    if (!inResults) {
      header += text;
      // The top-level results array (meta also holds a "results" object, which is not followed by "[").
      const found = /"results"\s*:\s*\[/.exec(header);
      if (!found) continue;
      const at = found.index;
      const bracket = at + found[0].length - 1;
      const head = header.slice(0, at).trim().replace(/,$/, '');
      onMeta((JSON.parse(`${head}}`) as { meta: { results: { total: number } } }).meta);
      inResults = true;
      text = header.slice(bracket + 1);
      header = '';
    }
    pieceStart = depth > 0 ? 0 : -1;
    for (let i = 0; i < text.length; i += 1) {
      const c = text.charCodeAt(i);
      if (inString) {
        if (escaped) escaped = false;
        else if (c === 0x5c) escaped = true;
        else if (c === 0x22) inString = false;
        continue;
      }
      if (c === 0x22) {
        inString = true;
      } else if (c === 0x7b) {
        if (depth === 0) pieceStart = i;
        depth += 1;
      } else if (c === 0x7d) {
        depth -= 1;
        if (depth === 0) {
          pieces.push(text.slice(pieceStart, i + 1));
          onRecord(JSON.parse(pieces.join('')), index);
          index += 1;
          pieces = [];
          pieceStart = -1;
        }
      } else if (c === 0x5d && depth === 0) {
        finished = true;
        break;
      }
    }
    if (depth > 0) pieces.push(text.slice(pieceStart === -1 ? 0 : pieceStart));
    if (finished) {
      source.destroy();
      break;
    }
  }
  if (!finished) throw new Error(`${path}: results array not closed`);
  return { records: index, bytes };
}

/* ---------------------------------------------------------------- counters */

const started = Date.now();
const fields: Record<string, { hits: number; of: number }> = {};
const hit = (name: string, test: boolean, of = 1) => {
  const f = (fields[name] ??= { hits: 0, of: 0 });
  f.hits += test ? 1 : 0;
  f.of += of;
};
const tally = (table: Record<string, number>, key: string) => {
  table[key] = (table[key] ?? 0) + 1;
};
const errors: string[] = [];
const fail = (where: string, error: unknown) => {
  errors.push(`${where}: ${(error as Error).message}`);
  if (errors.length <= 20) console.error(where, (error as Error).message);
};

// mulberry32, seed 20261213.
let state = 20261213;
const rand = () => {
  state = (state + 0x6d2b79f5) | 0;
  let t = Math.imul(state ^ (state >>> 15), 1 | state);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};
const pick = (n: number, of: number): Set<number> => {
  const s = new Set<number>();
  while (s.size < Math.min(n, of)) s.add(Math.floor(rand() * of));
  return s;
};
const sample: Record<string, unknown>[] = [];

/* ---------------------------------------------------------------- classification */

const cls = readSmallPartition(join(dir, PARTITIONS.classification));
const classRows: StructuredClassification[] = [];
const classStats = { device_class: {} as Record<string, number> };
cls.results.forEach((value, i) => {
  try {
    classRows.push(structureClassification(value));
  } catch (error) {
    fail(`classification ${i}`, error);
  }
});
for (const r of classRows) {
  tally(classStats.device_class, r.device_class);
  hit('classification.product_code', true);
  hit('classification.device_class', true);
  hit('classification.regulation_number', r.regulation !== null);
  hit('classification.medical_specialty', r.medical_specialty !== null);
  hit('classification.review_panel', r.review_panel !== null);
  hit('classification.submission_type_id', r.submission_type_id !== null);
  hit('classification.implant_flag', r.implant !== null);
  hit('classification.implant', r.implant === true);
  hit('classification.life_sustaining', r.life_sustaining === true);
  hit('classification.definition', r.definition !== null);
}
const index = new ClassificationIndex(classRows);

/* ---------------------------------------------------------------- 510(k) / De Novo */

const decided = new Map<string, string>();
const k510Stats = {
  review_type: {} as Record<string, number>,
  decision_code: {} as Record<string, number>,
  summary_type: {} as Record<string, number>,
  device_class: {} as Record<string, number>,
  per_decade: {} as Record<string, number>,
  personal_fields_dropped: {} as Record<string, number>,
  review_days_median: 0,
};
const reviewDays: number[] = [];
let k510Picks = new Set<number>();
let k510Total = 0;
let newestK510 = '0000-00-00';
let oldestK510 = '9999-99-99';
const k510Run = await streamPartition(
  join(dir, PARTITIONS.k510),
  (meta) => {
    k510Total = meta.results.total;
    k510Picks = pick(Math.round((sampleSize * 2) / 3), k510Total);
  },
  (value, i) => {
    let r: Structured510k;
    try {
      r = structure510k(value, index);
    } catch (error) {
      fail(`510(k) ${i}`, error);
      return;
    }
    decided.set(r.k_number, r.decision_date);
    if (r.decision_date > newestK510) newestK510 = r.decision_date;
    if (r.decision_date < oldestK510) oldestK510 = r.decision_date;
    tally(k510Stats.review_type, r.review_type);
    tally(k510Stats.decision_code, r.decision.code);
    tally(k510Stats.summary_type, r.summary_type ?? 'none');
    tally(k510Stats.per_decade, `${r.decision_date.slice(0, 3)}0s`);
    for (const f of r.personal_fields_dropped) tally(k510Stats.personal_fields_dropped, f);
    reviewDays.push(r.review_days);
    hit('k510.k_number', true);
    hit('k510.de_novo', r.submission === 'de_novo');
    hit('k510.review_type', true);
    hit('k510.decision_normalized', true);
    hit('k510.decision_qualifier_published', r.decision.qualifier !== null);
    hit('k510.decision_date', true);
    hit('k510.date_received', true);
    hit('k510.number_year_matches_received', r.number_year_matches_received);
    hit('k510.product_code', r.product_code !== null);
    hit('k510.product_code_resolves_to_classification', r.classification !== null);
    hit('k510.device_class', r.classification !== null);
    hit('k510.regulation_number', r.classification?.regulation != null);
    hit('k510.medical_specialty', r.classification?.medical_specialty != null);
    hit('k510.review_panel', r.classification?.review_panel != null);
    hit('k510.advisory_committee', r.advisory_committee !== null);
    hit('k510.review_advisory_committee', r.review_advisory_committee !== null);
    hit('k510.third_party_review', r.third_party_review);
    hit('k510.expedited_review', r.expedited_review);
    hit('k510.summary', r.summary_type === 'summary');
    hit('k510.statement', r.summary_type === 'statement');
    hit('k510.summary_pdf_url', r.summary_pdf_url !== null);
    if (r.classification) tally(k510Stats.device_class, r.classification.device_class);
    // Cross-check of the classification join against openFDA's own enrichment of the record.
    if (r.classification && r.openfda_device_class !== null) {
      const ours = { '1': '1', '2': '2', '3': '3', unclassified: 'U', not_classified: 'N', hde: 'f' }[r.classification.device_class];
      hit('k510.device_class_equals_openfda_enrichment', ours === r.openfda_device_class);
    }
    if (r.classification?.regulation && r.openfda_regulation_number !== null)
      hit('k510.regulation_number_equals_openfda_enrichment', r.classification.regulation.number === r.openfda_regulation_number);
    if (k510Picks.has(i)) sample.push({ partition: '510k', index: i, raw: r.raw, structured: { ...r, raw: undefined } });
  },
);

/* ---------------------------------------------------------------- PMA */

const pmaStats = {
  application_kind: {} as Record<string, number>,
  supplement_type: {} as Record<string, number>,
  supplement_reason: {} as Record<string, number>,
  decision_code: {} as Record<string, number>,
  ao_categories: {} as Record<string, number>,
  original_numbers: 0,
  supplements_with_original_record: 0,
  ao_cited_k_numbers: 0,
  ao_cited_k_numbers_resolving: 0,
};
const originals = new Set<string>();
const supplementParents: string[] = [];
let pmaPicks = new Set<number>();
let pmaTotal = 0;
let newestPma = '0000-00-00';
let oldestPma = '9999-99-99';
const pmaRun = await streamPartition(
  join(dir, PARTITIONS.pma),
  (meta) => {
    pmaTotal = meta.results.total;
    pmaPicks = pick(sampleSize - Math.round((sampleSize * 2) / 3), pmaTotal);
  },
  (value, i) => {
    let r: StructuredPma;
    try {
      r = structurePma(value, index);
    } catch (error) {
      fail(`PMA ${i}`, error);
      return;
    }
    if (r.decision_date > newestPma) newestPma = r.decision_date;
    if (r.decision_date < oldestPma) oldestPma = r.decision_date;
    tally(pmaStats.application_kind, r.application_kind);
    tally(pmaStats.supplement_type, r.supplement_type ?? 'none');
    tally(pmaStats.supplement_reason, r.supplement_reason ?? 'none');
    tally(pmaStats.decision_code, r.decision.code);
    if (r.is_supplement) supplementParents.push(r.pma_number);
    else originals.add(r.pma_number);
    hit('pma.pma_number', true);
    hit('pma.supplement', r.is_supplement);
    hit('pma.supplement_type', r.supplement_type !== null);
    hit('pma.supplement_reason', r.supplement_reason !== null);
    hit('pma.decision_family_known', r.decision.family !== 'other');
    hit('pma.decision_date', true);
    hit('pma.expedited_review', r.expedited_review);
    hit('pma.advisory_committee', r.advisory_committee !== null);
    hit('pma.product_code', r.product_code !== null);
    hit('pma.product_code_resolves_to_classification', r.classification !== null);
    hit('pma.device_class', r.classification !== null);
    hit('pma.regulation_number', r.classification?.regulation != null);
    hit('pma.trade_name', r.trade_name !== null);
    hit('pma.docket_number', r.docket_number !== null);
    hit('pma.fed_reg_notice_date', r.fed_reg_notice_date !== null);
    const ao = r.approval_order;
    hit('pma.ao_statement', ao !== null);
    hit('pma.ao_categories', (ao?.categories.length ?? 0) > 0);
    hit('pma.ao_indication', ao?.indication != null);
    hit('pma.original_with_ao_indication', !r.is_supplement && ao?.indication != null);
    hit('pma.ao_list_items', (ao?.list_items ?? 0) > 0);
    hit('pma.ao_cited_pma_numbers', (ao?.cited_pma_numbers.length ?? 0) > 0);
    hit('pma.ao_cited_k_numbers', (ao?.cited_k_numbers.length ?? 0) > 0);
    for (const c of ao?.categories ?? []) tally(pmaStats.ao_categories, c);
    for (const k of ao?.cited_k_numbers ?? []) {
      pmaStats.ao_cited_k_numbers += 1;
      if (decided.has(k)) pmaStats.ao_cited_k_numbers_resolving += 1;
    }
    if (r.classification && r.openfda_device_class !== null) {
      const ours = { '1': '1', '2': '2', '3': '3', unclassified: 'U', not_classified: 'N', hde: 'f' }[r.classification.device_class];
      hit('pma.device_class_equals_openfda_enrichment', ours === r.openfda_device_class);
    }
    if (pmaPicks.has(i)) sample.push({ partition: 'pma', index: i, raw: r.raw, structured: { ...r, raw: undefined } });
  },
);
pmaStats.original_numbers = originals.size;
pmaStats.supplements_with_original_record = supplementParents.filter((p) => originals.has(p)).length;
fields['pma.supplement_parent_has_original_record'] = { hits: pmaStats.supplements_with_original_record, of: supplementParents.length };
for (const c of AO_CATEGORIES) pmaStats.ao_categories[c] ??= 0;

/* ---------------------------------------------------------------- summary PDF text */

const pdfReport: Record<string, unknown>[] = [];
const pdfDir = flags['pdfs'];
const k510Lookup = new Map<string, { product_code: string | null; decision_date: string }>();
if (pdfDir) {
  const files = readdirSync(pdfDir).filter((f) => /^K\d{6}\.pdf$/.test(f)).sort();
  const wanted = new Set(files.map((f) => f.slice(0, 7)));
  // Second pass over the 510(k) partition for the product codes of the PDFs' own records.
  await streamPartition(join(dir, PARTITIONS.k510), () => {}, (value) => {
    const k = (value as { k_number: string }).k_number;
    if (wanted.has(k)) {
      const v = value as { product_code: string; decision_date: string };
      k510Lookup.set(k, { product_code: v.product_code === '' ? null : v.product_code, decision_date: v.decision_date });
    }
  });
  let predicates = 0;
  let resolving = 0;
  let earlier = 0;
  for (const f of files) {
    const k = f.slice(0, 7);
    const rec = k510Lookup.get(k);
    const text = execFileSync('pdftotext', ['-layout', join(pdfDir, f), '-'], { encoding: 'utf8', maxBuffer: 1 << 28 });
    try {
      const s = structureSummaryText(text, k, rec?.product_code ?? null);
      hit('summary_pdf.text_extracted', text.replace(/\s+/g, ' ').length >= 200);
      hit('summary_pdf.own_number', s.own_number_found);
      hit('summary_pdf.letter_header', s.letter !== null);
      hit('summary_pdf.letter_product_codes', (s.letter?.product_codes.length ?? 0) > 0);
      hit('summary_pdf.letter_product_code_equals_record', rec?.product_code != null && s.letter?.product_codes[0] === rec.product_code);
      hit('summary_pdf.letter_regulation_number', (s.letter?.regulation_numbers.length ?? 0) > 0);
      hit('summary_pdf.record_product_code_found', s.product_code_found === true);
      hit('summary_pdf.indications_for_use', s.indications_for_use !== null);
      hit('summary_pdf.indications_from_form_3881', s.indications_for_use?.source.startsWith('form_3881') === true);
      hit('summary_pdf.predicate_numbers', s.predicate_numbers.length > 0);
      hit('summary_pdf.primary_predicate', s.primary_predicate !== null);
      hit('summary_pdf.reference_numbers', s.reference_numbers.length > 0);
      hit('summary_pdf.classification_regulation_numbers', s.regulation_numbers.length > 0);
      for (const p of s.predicate_numbers) {
        predicates += 1;
        const d = decided.get(p);
        if (d !== undefined) {
          resolving += 1;
          if (rec && d < rec.decision_date) earlier += 1;
        }
      }
      pdfReport.push({ ...s, record_product_code: rec?.product_code ?? null });
    } catch (error) {
      fail(`summary ${f}`, error);
    }
  }
  fields['summary_pdf.predicate_numbers_resolve_to_archived_510k'] = { hits: resolving, of: Math.max(predicates, 1) };
  fields['summary_pdf.predicate_numbers_decided_earlier'] = { hits: earlier, of: Math.max(predicates, 1) };
}

/* ---------------------------------------------------------------- report */

reviewDays.sort((a, b) => a - b);
k510Stats.review_days_median = reviewDays[Math.floor(reviewDays.length / 2)] ?? 0;
const seconds = Math.round((Date.now() - started) / 100) / 10;
const records = classRows.length + k510Run.records + pmaRun.records;
const summary = {
  manifest_verified: manifest.files.length,
  seconds,
  records: { classification: cls.results.length, k510: k510Run.records, pma: pmaRun.records, total: records },
  meta_totals: { k510: k510Total, pma: pmaTotal },
  inflated_bytes: { k510: k510Run.bytes, pma: pmaRun.bytes },
  errors: errors.length,
  k510: { ...k510Stats, decision_dates: [oldestK510, newestK510], distinct_k_numbers: decided.size },
  pma: { ...pmaStats, decision_dates: [oldestPma, newestPma] },
  classification: { ...classStats, product_codes: index.size },
};
console.log(JSON.stringify(summary, null, 1));
if (pdfDir) console.log(JSON.stringify({ summary_pdfs: pdfReport }, null, 1));
if (sampleSize > 0) console.log(JSON.stringify({ sample }, null, 1));
if (errors.length > 0) process.exitCode = 1;

if (output) {
  const handcheck = flags['handcheck'];
  const precision =
    handcheck && existsSync(handcheck) ? (JSON.parse(readFileSync(handcheck, 'utf8')) as { precision?: unknown }).precision : undefined;
  const coverage = {
    key: KEY,
    parser_version: PARSER_VERSION,
    package: 'packages/device-clearance-structuring',
    golden_tests: [
      'packages/device-clearance-structuring/test/openfda.test.ts',
      'packages/device-clearance-structuring/test/summary-text.test.ts',
    ],
    runner: `tooling/prototypes/${KEY}.ts`,
    command: `pnpm exec tsx tooling/prototypes/${KEY}.ts <extracted>/${KEY} docs/sources/pipeline/prototypes/${KEY}/coverage.json --pdfs=<round-inputs>/${KEY}/summary-pdfs --sample=30 --handcheck=docs/sources/pipeline/prototypes/${KEY}/handcheck.json (snapshot restored from the archive below, manifest verified; ${records.toLocaleString('en-US')} records: classification ${cls.results.length.toLocaleString('en-US')}, 510(k)/De Novo ${k510Run.records.toLocaleString('en-US')}, PMA ${pmaRun.records.toLocaleString('en-US')}; summary-text parser over the ${pdfReport.length} summary PDFs of the 2026-12-03 round archive; about ${Math.round(seconds)} s)`,
    snapshot: {
      source: 'https://api.fda.gov/download.json',
      retrieved: '2026-11-29',
      records,
      archives: [
        ARCHIVE,
        {
          bucket: 'data-foundry-raw-artifacts',
          key: `research/pipeline/snapshots/${KEY}/2026-12-03/round-inputs.tar.gz`,
          bytes: 307892569,
          sha256: 'f5a20d4862d3a3f995dee73a4311e1f7978366f0abe60520e1fa852c0c53d62d',
        },
      ],
    },
    errors: errors.length,
    fields,
    ...(precision ? { precision } : {}),
  };
  writeFileSync(output, `${JSON.stringify(coverage, null, 2)}\n`);
}
