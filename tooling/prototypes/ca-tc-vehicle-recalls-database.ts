/**
 * PROTOTYPED runner for ca-tc-vehicle-recalls-database: structures every row of a Transport Canada Vehicle Recalls
 * Database full file, groups the rows into recalls, splits each English comment into issue, safety risk and remedy,
 * and writes field coverage. The full file is the one archived by the "Archive source snapshot" workflow
 * (tooling/snapshots/plans.json). The optional daily file (17 columns) is structured the same way and compared with the
 * full file by recall number.
 *
 *   pnpm exec tsx tooling/prototypes/ca-tc-vehicle-recalls-database.ts <vrdb_full_monthly.csv> [vrdb_60days_daily.csv] [coverage-fields.json] [--sample=30]
 *
 * `--sample=N` also prints N recalls drawn (mulberry32, seed 20261201) from those with a remedy, sorted by recall number,
 * with their English comment and extracted remedy: the hand-check sample in
 * docs/sources/pipeline/prototypes/ca-tc-vehicle-recalls-database/handcheck.json.
 */
import { createReadStream, writeFileSync } from 'node:fs';

import {
  structureVehicleRecall,
  vrdbHeaderKind,
  vrdbRow,
  type StructuredVehicleRecall,
  type VrdbRow,
} from '@data-foundry/vehicle-recall-structuring';

/** RFC 4180 rows from a stream: quoted fields may contain commas, doubled quotes and line breaks. */
async function* csvRows(path: string): AsyncGenerator<string[]> {
  let field = '';
  let row: string[] = [];
  let quoted = false;
  let afterQuote = false;
  for await (const chunk of createReadStream(path, { encoding: 'utf8', highWaterMark: 1 << 20 })) {
    for (let i = 0; i < chunk.length; i += 1) {
      const c = chunk[i]!;
      if (quoted) {
        if (c === '"') {
          quoted = false;
          afterQuote = true;
        } else field += c;
      } else if (c === '"') {
        if (afterQuote) field += '"';
        quoted = true;
        afterQuote = false;
      } else if (c === ',') {
        row.push(field);
        field = '';
        afterQuote = false;
      } else if (c === '\n') {
        row.push(field.endsWith('\r') ? field.slice(0, -1) : field);
        yield row;
        row = [];
        field = '';
        afterQuote = false;
      } else {
        field += c;
        afterQuote = false;
      }
    }
  }
  if (quoted) throw new Error(`${path}: unterminated quoted field`);
  if (field !== '' || row.length > 0) {
    row.push(field);
    yield row;
  }
}

interface FileResult {
  rows: number;
  row_errors: number;
  recalls: Map<string, StructuredVehicleRecall>;
  recall_errors: number;
  non_contiguous_recalls: number;
}

async function structureFile(path: string): Promise<FileResult> {
  let kind: 'full' | 'daily' | null = null;
  let rows = 0;
  let rowErrors = 0;
  let nonContiguous = 0;
  let previous: string | null = null;
  const groups = new Map<string, VrdbRow[]>();
  for await (const values of csvRows(path)) {
    if (kind === null) {
      kind = vrdbHeaderKind(values);
      continue;
    }
    rows += 1;
    let row: VrdbRow;
    try {
      row = vrdbRow(values, kind);
    } catch (error) {
      rowErrors += 1;
      if (rowErrors <= 20) console.error(`${path} row ${rows}:`, (error as Error).message);
      continue;
    }
    const key = row.RECALL_NUMBER_NUM;
    if (key !== previous && groups.has(key)) nonContiguous += 1;
    previous = key;
    const list = groups.get(key);
    if (list) list.push(row);
    else groups.set(key, [row]);
  }
  const recalls = new Map<string, StructuredVehicleRecall>();
  let recallErrors = 0;
  for (const [key, list] of groups) {
    try {
      recalls.set(key, structureVehicleRecall(list));
    } catch (error) {
      recallErrors += 1;
      if (recallErrors <= 20) console.error(`${path} recall ${key}:`, (error as Error).message);
    }
  }
  return { rows, row_errors: rowErrors, recalls, recall_errors: recallErrors, non_contiguous_recalls: nonContiguous };
}

const sampleFlag = process.argv.slice(2).find((a) => a.startsWith('--sample='));
const sampleSize = sampleFlag ? Number(sampleFlag.slice('--sample='.length)) : 0;
const args = process.argv.slice(2).filter((a) => !a.startsWith('--'));
const fullPath = args[0];
const dailyPath = args[1]?.endsWith('.csv') ? args[1] : undefined;
const output = dailyPath ? args[2] : args[1];
if (!fullPath) throw new Error('usage: ca-tc-vehicle-recalls-database.ts <vrdb_full_monthly.csv> [vrdb_60days_daily.csv] [coverage-fields.json]');

const started = Date.now();
const full = await structureFile(fullPath);
const recalls = [...full.recalls.values()];
const n = recalls.length;
const hits: Record<string, number> = {};
const hit = (name: string, test: boolean) => {
  hits[name] = (hits[name] ?? 0) + (test ? 1 : 0);
};
const formats: Record<string, number> = {};
const productClasses: Record<string, number> = {};
const byDecade: Record<string, { recalls: number; remedy: number; labelled: number }> = {};
let rowsInRecalls = 0;
let modelRows = 0;
let minDate = '9999-99-99';
let maxDate = '0000-00-00';
for (const recall of recalls) {
  rowsInRecalls += recall.rows.length;
  modelRows += recall.models.length;
  if (recall.recall_date < minDate) minDate = recall.recall_date;
  if (recall.recall_date > maxDate) maxDate = recall.recall_date;
  formats[recall.comment.format] = (formats[recall.comment.format] ?? 0) + 1;
  for (const c of recall.product_classes) productClasses[c] = (productClasses[c] ?? 0) + 1;
  const labelled = recall.comment.issue !== null && recall.comment.safety_risk !== null;
  const decade = `${recall.recall_date.slice(0, 3)}0s`;
  const d = (byDecade[decade] ??= { recalls: 0, remedy: 0, labelled: 0 });
  d.recalls += 1;
  d.remedy += recall.comment.remedy !== null ? 1 : 0;
  d.labelled += labelled ? 1 : 0;
  hit('recall_number', true);
  hit('recall_date', true);
  hit('manufacturer_recall_number', recall.manufacturer_recall_number !== null);
  hit('units_affected', recall.units_affected !== null);
  hit('units_affected_above_zero', (recall.units_affected ?? 0) > 0);
  hit('categories', recall.categories.length > 0);
  hit('multiple_categories', recall.categories.length > 1);
  hit('system_type', recall.system_type.en !== 'Not Entered');
  hit('notification_type', recall.notification_type.en !== 'Not Entered');
  hit('makes', recall.makes.length > 0);
  hit('multiple_makes', recall.makes.length > 1);
  hit('models', recall.models.length > 0);
  hit('model_year', recall.model_year_min !== null);
  hit('comment_en', recall.comment_en.trim() !== '');
  hit('comment_fr', recall.comment_fr !== null);
  hit('comment.description', recall.comment.description !== null);
  hit('comment.issue', recall.comment.issue !== null);
  hit('comment.safety_risk', recall.comment.safety_risk !== null);
  hit('comment.labelled_issue_and_risk', labelled);
  hit('comment.remedy', recall.comment.remedy !== null);
  hit('comment.remedy_note', recall.comment.remedy_note !== null);
}
const fields = Object.fromEntries(Object.entries(hits).map(([name, count]) => [name, { hits: count, of: n }]));

let daily: Record<string, unknown> | undefined;
if (dailyPath) {
  const result = await structureFile(dailyPath);
  let inFull = 0;
  let sameRecallFields = 0;
  let sameRows = 0;
  for (const [key, recall] of result.recalls) {
    const other = full.recalls.get(key);
    if (!other) continue;
    inFull += 1;
    const same =
      other.recall_date === recall.recall_date &&
      other.comment_en === recall.comment_en &&
      other.comment_fr === recall.comment_fr &&
      other.units_affected === recall.units_affected &&
      other.manufacturer_recall_number === recall.manufacturer_recall_number;
    if (same) sameRecallFields += 1;
    if (other.rows.length === recall.rows.length) sameRows += 1;
  }
  const dates = [...result.recalls.values()].map((r) => r.recall_date).sort();
  daily = {
    rows: result.rows,
    recalls: result.recalls.size,
    errors: result.row_errors + result.recall_errors,
    recall_dates: dates.length ? [dates[0], dates[dates.length - 1]] : null,
    with_manufacturer_name: [...result.recalls.values()].filter((r) => r.manufacturer_names.length > 0).length,
    in_full_file: inFull,
    same_recall_fields_as_full_file: sameRecallFields,
    same_row_count_as_full_file: sameRows,
  };
}

const summary = {
  rows: full.rows,
  rows_in_recalls: rowsInRecalls,
  recalls: n,
  distinct_models: modelRows,
  recall_dates: [minDate, maxDate],
  non_contiguous_recalls: full.non_contiguous_recalls,
  errors: full.row_errors + full.recall_errors,
  row_errors: full.row_errors,
  recall_errors: full.recall_errors,
  comment_formats: formats,
  product_classes: productClasses,
  by_decade: Object.fromEntries(Object.entries(byDecade).sort(([a], [b]) => a.localeCompare(b))),
  fields,
  ...(daily ? { daily } : {}),
  seconds: Math.round((Date.now() - started) / 1000),
};
console.log(JSON.stringify(summary, null, 1));
if (sampleSize > 0) {
  const population = recalls.filter((r) => r.comment.remedy !== null).sort((a, b) => a.recall_number.localeCompare(b.recall_number));
  let seed = 20261201;
  const rand = () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = seed;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  const picked = new Set<number>();
  while (picked.size < Math.min(sampleSize, population.length)) picked.add(Math.floor(rand() * population.length));
  const sample = [...picked].sort((a, b) => a - b).map((i) => population[i]!).map((r) => ({
    recall_number: r.recall_number,
    format: r.comment.format,
    remedy_label: r.comment.remedy_label,
    comment_en: r.comment_en,
    remedy: r.comment.remedy,
  }));
  console.log(JSON.stringify({ handcheck_population: population.length, handcheck_sample: sample }, null, 1));
}
if (output) writeFileSync(output, `${JSON.stringify(summary, null, 2)}\n`);
