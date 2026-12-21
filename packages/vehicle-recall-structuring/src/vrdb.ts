/**
 * Transport Canada Vehicle Recalls Database rows to vehicle recall records. Pure and deterministic: no network, no
 * model, no fuzzy matching. A missing required column, an unknown category, system or notification type, a French label
 * that does not match its English one, an unparsable number or date, or rows of one recall that disagree on a
 * recall-level column all throw, so a format change stops the build instead of publishing guesses.
 */
import { CATEGORIES, NOTIFICATION_TYPES, SYSTEM_TYPES } from './taxonomy.js';
import {
  PARSER_VERSION,
  VRDB_COLUMNS,
  VRDB_DAILY_COLUMNS,
  type Bilingual,
  type CommentParts,
  type ProductClass,
  type StructuredVehicleRecall,
  type StructuredVrdbRow,
  type VehicleRecallModel,
  type VrdbCategory,
  type VrdbColumn,
  type VrdbRow,
} from './types.js';

export class VehicleRecallParseError extends Error {}

/** `COMMENT_FTXT` when no French text was published. */
export const FRENCH_NOT_AVAILABLE = 'Translation not available';

/** `YEAR` value the file uses for an unknown model year. */
const UNKNOWN_YEAR = -9999;

/** Columns that must be identical on every row of one recall (everything except make, model, year and category). */
const RECALL_LEVEL_COLUMNS: readonly VrdbColumn[] = [
  'RECALL_NUMBER_NUM',
  'MANUFACTURER_RECALL_NO_TXT',
  'UNIT_AFFECTED_NBR',
  'SYSTEM_TYPE_ETXT',
  'SYSTEM_TYPE_FTXT',
  'NOTIFICATION_TYPE_ETXT',
  'NOTIFICATION_TYPE_FTXT',
  'COMMENT_ETXT',
  'COMMENT_FTXT',
  'RECALL_DATE_DTE',
];

/** Which file a header belongs to: the 15-column full file or the 17-column daily file. Anything else throws. */
export function vrdbHeaderKind(header: readonly string[]): 'full' | 'daily' {
  const names = header.map((name, i) => (i === 0 ? name.replace(/^﻿/, '') : name));
  const full = VRDB_COLUMNS.every((name, i) => names[i] === name);
  if (full && names.length === VRDB_COLUMNS.length) return 'full';
  if (full && names.length === VRDB_COLUMNS.length + VRDB_DAILY_COLUMNS.length && VRDB_DAILY_COLUMNS.every((name, i) => names[VRDB_COLUMNS.length + i] === name)) {
    return 'daily';
  }
  throw new VehicleRecallParseError(`unexpected VRDB header ${JSON.stringify(header)}`);
}

/** One CSV record's fields, in file order, as a VrdbRow. The field count must match the header kind exactly. */
export function vrdbRow(values: readonly string[], kind: 'full' | 'daily' = 'full'): VrdbRow {
  const names: readonly string[] = kind === 'full' ? VRDB_COLUMNS : [...VRDB_COLUMNS, ...VRDB_DAILY_COLUMNS];
  if (values.length !== names.length) throw new VehicleRecallParseError(`row has ${values.length} fields, expected ${names.length}`);
  return Object.fromEntries(names.map((name, i) => [name, values[i]!])) as unknown as VrdbRow;
}

const column = (row: VrdbRow, name: VrdbColumn): string => {
  const value = row[name];
  if (typeof value !== 'string') throw new VehicleRecallParseError(`column ${name} is missing`);
  return value;
};

const requiredText = (row: VrdbRow, name: VrdbColumn): string => {
  const value = column(row, name);
  if (value.trim() === '') throw new VehicleRecallParseError(`${name} is empty`);
  return value;
};

/** `1975001` (or `198008T` for some older Transport Canada numbers). */
export function recallNumber(value: string): string {
  if (!/^(\d{7}|\d{6}T)$/.test(value)) throw new VehicleRecallParseError(`RECALL_NUMBER_NUM ${JSON.stringify(value)} is not a VRDB recall number`);
  return value;
}

/** `YYYY-MM-DD`, a real calendar date. */
export function isoDate(value: string, name: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!match || new Date(`${value}T00:00:00Z`).toISOString().slice(0, 10) !== value || Number.isNaN(Date.parse(`${value}T00:00:00Z`))) {
    throw new VehicleRecallParseError(`${name} ${JSON.stringify(value)} is not an ISO date`);
  }
  return value;
}

/** `YEAR` is printed as a float (`2019.0`); `-9999.0` means unknown. */
export function modelYear(value: string): number | null {
  const match = /^(-?\d+)\.0$/.exec(value);
  if (!match) throw new VehicleRecallParseError(`YEAR ${JSON.stringify(value)} is not a whole number`);
  const year = Number(match[1]);
  if (year === UNKNOWN_YEAR) return null;
  if (year < 1900 || year > 2100) throw new VehicleRecallParseError(`YEAR ${year} is out of range`);
  return year;
}

/** `UNIT_AFFECTED_NBR` is printed as a float (`2700.0`); blank is null. */
export function unitsAffected(value: string): number | null {
  if (value === '') return null;
  const match = /^(\d+)\.0$/.exec(value);
  if (!match) throw new VehicleRecallParseError(`UNIT_AFFECTED_NBR ${JSON.stringify(value)} is not a whole number`);
  return Number(match[1]);
}

function bilingual(row: VrdbRow, en: VrdbColumn, fr: VrdbColumn, vocabulary: Readonly<Record<string, string>>): Bilingual {
  const english = column(row, en);
  const french = column(row, fr);
  const expected = vocabulary[english];
  if (expected === undefined) throw new VehicleRecallParseError(`unknown ${en} ${JSON.stringify(english)}`);
  if (french !== expected) throw new VehicleRecallParseError(`${fr} ${JSON.stringify(french)} does not match ${en} ${JSON.stringify(english)}`);
  return { en: english, fr: french };
}

function category(row: VrdbRow): VrdbCategory {
  const english = column(row, 'CATEGORY_ETXT');
  const entry = CATEGORIES[english];
  if (!entry) throw new VehicleRecallParseError(`unknown CATEGORY_ETXT ${JSON.stringify(english)}`);
  const french = column(row, 'CATEGORY_FTXT');
  if (french !== entry.fr) throw new VehicleRecallParseError(`CATEGORY_FTXT ${JSON.stringify(french)} does not match CATEGORY_ETXT ${JSON.stringify(english)}`);
  return { en: english, fr: french, product_class: entry.product_class };
}

export function structureVrdbRow(row: VrdbRow): StructuredVrdbRow {
  const recall = recallNumber(column(row, 'RECALL_NUMBER_NUM'));
  const year = modelYear(column(row, 'YEAR'));
  const make = requiredText(row, 'MAKE_NAME_NM');
  const model = requiredText(row, 'MODEL_NAME_NM');
  return { recall_number: recall, model_year: year, make, model, category: category(row), raw: row };
}

// Labels as measured in the 2026-11-29 round (evidence/2026-11-29/scripts/tc_vrdb_assess.py), case-insensitive. A label
// must not continue a word (Python's `\b`, Unicode-aware): `(?<![\p{L}\p{N}_])`.
const REMEDY = /(?<![\p{L}\p{N}_])(?:Corrective Actions?|Correction)\s*:\s*/iu;
const ISSUE = /(?<![\p{L}\p{N}_])Issue\s*:\s*/iu;
const RISK = /(?<![\p{L}\p{N}_])Safety Risks?\s*:\s*/iu;
const NOTE = /(?<![\p{L}\p{N}_])(?:Additional )?Note\s*:\s*/iu;

const part = (text: string): string | null => {
  const trimmed = text.trim();
  return trimmed === '' ? null : trimmed;
};

/**
 * Splits `COMMENT_ETXT` by its own labels, with the same fixed rules as the measured round: the remedy starts at the
 * first `Correction:` / `Corrective Action(s):` label and stops at a following `Note:`; in the labelled format the
 * issue runs from `Issue:` to `Safety Risk:` and the safety risk from there to the remedy label (or the end).
 */
export function splitComment(text: string): CommentParts {
  const remedyMatch = REMEDY.exec(text);
  let remedy: string | null = null;
  let remedyNote: string | null = null;
  let remedyLabel: string | null = null;
  if (remedyMatch) {
    remedyLabel = remedyMatch[0].trim();
    const tail = text.slice(remedyMatch.index + remedyMatch[0].length);
    const note = NOTE.exec(tail);
    remedy = part(note ? tail.slice(0, note.index) : tail);
    remedyNote = note ? part(tail.slice(note.index + note[0].length)) : null;
  }
  const issueMatch = ISSUE.exec(text);
  const riskMatch = RISK.exec(text);
  if (issueMatch && riskMatch && issueMatch.index + issueMatch[0].length <= riskMatch.index) {
    const riskStart = riskMatch.index + riskMatch[0].length;
    const riskEnd = remedyMatch && remedyMatch.index > riskStart ? remedyMatch.index : text.length;
    return {
      format: 'labelled',
      description: part(text.slice(0, issueMatch.index)),
      issue: part(text.slice(issueMatch.index + issueMatch[0].length, riskMatch.index)),
      safety_risk: part(text.slice(riskStart, riskEnd)),
      remedy,
      remedy_label: remedyLabel,
      remedy_note: remedyNote,
    };
  }
  if (remedyMatch) {
    return {
      format: 'remedy-only',
      description: part(text.slice(0, remedyMatch.index)),
      issue: null,
      safety_risk: null,
      remedy,
      remedy_label: remedyLabel,
      remedy_note: remedyNote,
    };
  }
  return { format: 'unlabelled', description: part(text), issue: null, safety_risk: null, remedy: null, remedy_label: null, remedy_note: null };
}

/** All rows of one recall (any order, from anywhere in the file) to one recall record. */
export function structureVehicleRecall(rows: readonly VrdbRow[]): StructuredVehicleRecall {
  const first = rows[0];
  if (!first) throw new VehicleRecallParseError('a recall needs at least one row');
  const structured = rows.map(structureVrdbRow);
  for (const row of rows) {
    for (const name of RECALL_LEVEL_COLUMNS) {
      if (column(row, name) !== column(first, name)) {
        throw new VehicleRecallParseError(`recall ${first.RECALL_NUMBER_NUM}: rows disagree on ${name}`);
      }
    }
    if ((row.MANUFACTURER_NAME_NM === undefined) !== (first.MANUFACTURER_NAME_NM === undefined)) {
      throw new VehicleRecallParseError(`recall ${first.RECALL_NUMBER_NUM}: rows mix full-file and daily-file columns`);
    }
  }
  const commentEn = requiredText(first, 'COMMENT_ETXT');
  const commentFr = requiredText(first, 'COMMENT_FTXT');

  const categories = new Map<string, VrdbCategory>();
  const makes = new Set<string>();
  const models = new Map<string, VehicleRecallModel>();
  const years: number[] = [];
  for (const row of structured) {
    categories.set(row.category.en, row.category);
    makes.add(row.make);
    models.set(JSON.stringify([row.make, row.model, row.model_year]), { make: row.make, model: row.model, model_year: row.model_year });
    if (row.model_year !== null) years.push(row.model_year);
  }
  const productClasses = [...new Set<ProductClass>([...categories.values()].map((c) => c.product_class))];

  let lastUpdate: string | null = null;
  const manufacturerNames = new Set<string>();
  for (const row of rows) {
    if (row.LAST_UPDATE_DATE !== undefined) {
      const date = isoDate(row.LAST_UPDATE_DATE, 'LAST_UPDATE_DATE');
      if (lastUpdate === null || date > lastUpdate) lastUpdate = date;
    }
    if (row.MANUFACTURER_NAME_NM !== undefined && row.MANUFACTURER_NAME_NM.trim() !== '') manufacturerNames.add(row.MANUFACTURER_NAME_NM);
  }

  const manufacturerRecall = column(first, 'MANUFACTURER_RECALL_NO_TXT');
  return {
    parser_version: PARSER_VERSION,
    source: 'TC_VRDB',
    recall_number: recallNumber(first.RECALL_NUMBER_NUM),
    recall_date: isoDate(column(first, 'RECALL_DATE_DTE'), 'RECALL_DATE_DTE'),
    manufacturer_recall_number: manufacturerRecall.trim() === '' ? null : manufacturerRecall,
    units_affected: unitsAffected(column(first, 'UNIT_AFFECTED_NBR')),
    categories: [...categories.values()],
    product_classes: productClasses,
    system_type: bilingual(first, 'SYSTEM_TYPE_ETXT', 'SYSTEM_TYPE_FTXT', SYSTEM_TYPES),
    notification_type: bilingual(first, 'NOTIFICATION_TYPE_ETXT', 'NOTIFICATION_TYPE_FTXT', NOTIFICATION_TYPES),
    makes: [...makes],
    models: [...models.values()],
    model_year_min: years.length ? Math.min(...years) : null,
    model_year_max: years.length ? Math.max(...years) : null,
    comment_en: commentEn,
    comment_fr: commentFr === FRENCH_NOT_AVAILABLE ? null : commentFr,
    comment: splitComment(commentEn),
    last_update_date: lastUpdate,
    manufacturer_names: [...manufacturerNames],
    rows: [...rows],
  };
}

/** Groups rows by recall number (a recall's rows are not always contiguous in the file), in first-seen order. */
export function groupVrdbRows(rows: Iterable<VrdbRow>): Map<string, VrdbRow[]> {
  const groups = new Map<string, VrdbRow[]>();
  for (const row of rows) {
    const key = recallNumber(column(row, 'RECALL_NUMBER_NUM'));
    const list = groups.get(key);
    if (list) list.push(row);
    else groups.set(key, [row]);
  }
  return groups;
}
