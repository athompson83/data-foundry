/**
 * CMS National Average Drug Acquisition Cost (NADAC) rows to typed price records. Pure and deterministic: no network,
 * no model, no float arithmetic on prices. A wrong header or field count, an NDC that is not 11 digits, a price that is
 * not a plain non-negative decimal, an impossible date, a pricing unit, class, pharmacy type or OTC flag outside the
 * published vocabulary, an explanation code outside 1 to 6, or a corresponding-generic price without its date (or the
 * reverse) all throw, so a format change stops the build instead of publishing guesses.
 */
import {
  EXPLANATION_CODE_VALUES,
  FIRST_TIME_COLUMNS,
  FIRST_TIME_DRUG_CLASSES,
  FIRST_TIME_REASONS,
  NADAC_COLUMNS,
  PARSER_VERSION,
  PRICING_UNITS,
  RATE_CLASSES,
  type ExplanationCode,
  type FirstTimeColumn,
  type FirstTimeDrugClass,
  type FirstTimeReason,
  type FirstTimeRow,
  type NadacColumn,
  type NadacRow,
  type Ndc,
  type PricingUnit,
  type RateClass,
  type StructuredFirstTimeRate,
  type StructuredNadacPrice,
} from './types.js';

export class DrugPriceParseError extends Error {
  constructor(
    readonly field: string,
    message: string,
  ) {
    super(`${field}: ${message}`);
    this.name = 'DrugPriceParseError';
  }
}

const stripBom = (name: string): string => name.replace(/^﻿/, '');

function checkHeader(header: readonly string[], expected: readonly string[], what: string): void {
  const names = header.map((name, i) => (i === 0 ? stripBom(name) : name));
  if (names.length !== expected.length || expected.some((name, i) => names[i] !== name)) {
    throw new DrugPriceParseError('header', `unexpected ${what} header ${JSON.stringify(header)}`);
  }
}

/** Which table a CSV header belongs to: a NADAC weekly (yearly) table or First Time NADAC Rates. Anything else throws. */
export function nadacHeaderKind(header: readonly string[]): 'weekly' | 'first-time' {
  const first = stripBom(header[0] ?? '');
  if (first === FIRST_TIME_COLUMNS[0]) {
    checkHeader(header, FIRST_TIME_COLUMNS, 'First Time NADAC Rates');
    return 'first-time';
  }
  checkHeader(header, NADAC_COLUMNS, 'NADAC weekly');
  return 'weekly';
}

function toRow<K extends string>(values: readonly string[], names: readonly K[]): { readonly [P in K]: string } {
  if (values.length !== names.length) throw new DrugPriceParseError('row', `row has ${values.length} fields, expected ${names.length}`);
  return Object.fromEntries(names.map((name, i) => [name, values[i]!])) as { readonly [P in K]: string };
}

/** One weekly CSV record's fields, in file order. The field count must be 12. */
export const nadacRow = (values: readonly string[]): NadacRow => toRow(values, NADAC_COLUMNS);

/** One First Time NADAC Rates CSV record's fields, in file order. The field count must be 10. */
export const firstTimeRow = (values: readonly string[]): FirstTimeRow => toRow(values, FIRST_TIME_COLUMNS);

/** An 11-digit NDC and its 5-4-2 package form. Hyphenated 5-4-2 input is accepted; other layouts are not guessed. */
export function ndc11(value: string, field = 'NDC'): Ndc {
  const digits = /^\d{5}-\d{4}-\d{2}$/.test(value) ? value.replaceAll('-', '') : value;
  if (!/^\d{11}$/.test(digits)) throw new DrugPriceParseError(field, `${JSON.stringify(value)} is not an 11-digit NDC`);
  const labeler = digits.slice(0, 5);
  const product = digits.slice(5, 9);
  const pkg = digits.slice(9, 11);
  return { ndc11: digits, package_5_4_2: `${labeler}-${product}-${pkg}`, labeler, product, package: pkg };
}

/**
 * A non-negative plain decimal (`0.62977`, `346.94686`, `.5`, `12`) as an exact string: the integer part loses
 * leading zeros (an empty or all-zero integer part becomes `0`), the fraction is kept as printed. No exponent, sign or
 * thousands separator is accepted, and the value is never passed through a float.
 */
export function decimal(value: string, field: string): string {
  const match = /^(\d*)(?:\.(\d+))?$/.exec(value);
  if (!match || (match[1] === '' && match[2] === undefined)) throw new DrugPriceParseError(field, `${JSON.stringify(value)} is not a plain decimal`);
  const whole = match[1]!.replace(/^0+(?=\d)/, '') || '0';
  return match[2] === undefined ? whole : `${whole}.${match[2]}`;
}

/**
 * `MM/DD/YYYY` to `YYYY-MM-DD`, a real calendar date. With `allowMidnight`, a trailing ` 12:00:00 AM` is accepted
 * and dropped: 80,598 `Corresponding Generic Drug Effective Date` values print it (6,493 in the 2013 table, 50,251 in 2019, 23,854 in 2021). Any
 * other time throws.
 */
export function usDate(value: string, field: string, allowMidnight = false): string {
  const match = (allowMidnight ? /^(\d{2})\/(\d{2})\/(\d{4})(?: 12:00:00 AM)?$/ : /^(\d{2})\/(\d{2})\/(\d{4})$/).exec(value);
  const iso = match ? `${match[3]}-${match[1]}-${match[2]}` : '';
  const parsed = iso ? new Date(`${iso}T00:00:00Z`) : null;
  if (!parsed || Number.isNaN(parsed.getTime()) || parsed.toISOString().slice(0, 10) !== iso) {
    throw new DrugPriceParseError(field, `${JSON.stringify(value)} is not an MM/DD/YYYY date`);
  }
  return iso;
}

function oneOf<T extends string>(value: string, allowed: readonly T[], field: string): T {
  if (!(allowed as readonly string[]).includes(value)) throw new DrugPriceParseError(field, `unknown value ${JSON.stringify(value)}`);
  return value as T;
}

/**
 * `Explanation Code`: one code or a comma-separated list (`1`, `"4, 5"`, `"1, 5, 6"`). Each code must be 1 to 6;
 * `1.0` (9 rows) is read as 1. Codes 7 to 10 are "Reserved for future use" and throw, as do an empty value and a
 * repeated code.
 */
export function explanationCodes(value: string, field = 'Explanation Code'): ExplanationCode[] {
  const tokens = value.split(',').map((t) => t.trim());
  const codes: ExplanationCode[] = [];
  for (const token of tokens) {
    const match = /^([0-9]+)(?:\.0)?$/.exec(token);
    const code = match ? Number(match[1]) : NaN;
    if (!(EXPLANATION_CODE_VALUES as readonly number[]).includes(code)) throw new DrugPriceParseError(field, `${JSON.stringify(value)} has code ${JSON.stringify(token)} outside 1 to 6`);
    if (codes.includes(code as ExplanationCode)) throw new DrugPriceParseError(field, `${JSON.stringify(value)} repeats code ${code}`);
    codes.push(code as ExplanationCode);
  }
  return codes;
}

const text = (row: Readonly<Record<string, string>>, name: string): string => {
  const value = row[name];
  if (typeof value !== 'string') throw new DrugPriceParseError(name, 'column is missing');
  return value;
};

const requiredText = (row: Readonly<Record<string, string>>, name: string): string => {
  const value = text(row, name).trim();
  if (value === '') throw new DrugPriceParseError(name, 'is empty');
  return value;
};

/** Structures one NADAC weekly row. */
export function structureNadacRow(row: NadacRow): StructuredNadacPrice {
  const col = (name: NadacColumn) => text(row, name);
  const genericPrice = col('Corresponding Generic Drug NADAC Per Unit');
  const genericDate = col('Corresponding Generic Drug Effective Date');
  if ((genericPrice === '') !== (genericDate === '')) {
    throw new DrugPriceParseError('Corresponding Generic Drug NADAC Per Unit', 'the corresponding generic price and its effective date must both be present or both be blank');
  }
  const otc = oneOf(col('OTC'), ['Y', 'N'], 'OTC');
  return {
    parser_version: PARSER_VERSION,
    source: 'CMS_NADAC',
    ndc: ndc11(col('NDC')),
    description: requiredText(row, 'NDC Description'),
    nadac_per_unit: decimal(col('NADAC Per Unit'), 'NADAC Per Unit'),
    pricing_unit: oneOf<PricingUnit>(col('Pricing Unit'), PRICING_UNITS, 'Pricing Unit'),
    effective_date: usDate(col('Effective Date'), 'Effective Date'),
    as_of_date: usDate(col('As of Date'), 'As of Date'),
    pharmacy_type: oneOf(col('Pharmacy Type Indicator'), ['C/I'], 'Pharmacy Type Indicator'),
    otc: otc === 'Y',
    explanation_codes: explanationCodes(col('Explanation Code')),
    rate_class: oneOf<RateClass>(col('Classification for Rate Setting'), RATE_CLASSES, 'Classification for Rate Setting'),
    corresponding_generic_nadac_per_unit: genericPrice === '' ? null : decimal(genericPrice, 'Corresponding Generic Drug NADAC Per Unit'),
    corresponding_generic_effective_date: genericDate === '' ? null : usDate(genericDate, 'Corresponding Generic Drug Effective Date', true),
    raw: row,
  };
}

/** `Primary Reason Code`, matched case-insensitively (`New On COD File` is `New on COD File`). */
export function firstTimeReason(value: string): FirstTimeReason {
  const folded = value.trim().toLowerCase();
  const reason = FIRST_TIME_REASONS.find((r) => r.toLowerCase() === folded);
  if (!reason) throw new DrugPriceParseError('Primary Reason Code', `unknown value ${JSON.stringify(value)}`);
  return reason;
}

/** `Classification for Rate Setting` of a first-time rate: `Brand` or `Generic`; one row prints the truncated `Generi`. */
export function firstTimeClassification(value: string): 'Brand' | 'Generic' {
  if (value === 'Brand') return 'Brand';
  if (value === 'Generic' || value === 'Generi') return 'Generic';
  throw new DrugPriceParseError('Classification for Rate Setting', `unknown value ${JSON.stringify(value)}`);
}

/** Structures one First Time NADAC Rates row. */
export function structureFirstTimeRow(row: FirstTimeRow): StructuredFirstTimeRate {
  const col = (name: FirstTimeColumn) => text(row, name);
  const packageSize = col('Package Size');
  const active = col('Number of Active NDCs Within The RateGroup That Are On The Covered Outpatient Drug File');
  if (!/^[1-9]\d*$/.test(active)) {
    throw new DrugPriceParseError('Number of Active NDCs Within The RateGroup That Are On The Covered Outpatient Drug File', `${JSON.stringify(active)} is not a positive integer`);
  }
  return {
    parser_version: PARSER_VERSION,
    source: 'CMS_NADAC_FIRST_TIME',
    drug_product: requiredText(row, 'Drug Product'),
    brief_indication: requiredText(row, 'Brief Indication/Description'),
    drug_class: oneOf<FirstTimeDrugClass>(col('Drug Class'), FIRST_TIME_DRUG_CLASSES, 'Drug Class'),
    package_size: packageSize === 'Multiple' ? null : decimal(packageSize, 'Package Size'),
    billing_unit: oneOf<PricingUnit>(col('NCPDP Billing Unit Standard'), PRICING_UNITS, 'NCPDP Billing Unit Standard'),
    nadac_rate: decimal(col('NADAC Rate'), 'NADAC Rate'),
    active_ndcs: Number(active),
    primary_reason: firstTimeReason(col('Primary Reason Code')),
    as_of_date: usDate(col('As of Date'), 'As of Date'),
    classification: firstTimeClassification(col('Classification for Rate Setting')),
    raw: row,
  };
}
