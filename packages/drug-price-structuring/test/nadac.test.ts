import { readFileSync } from 'node:fs';

import { describe, expect, it } from 'vitest';

import {
  DrugPriceParseError,
  EXPLANATION_CODES,
  FIRST_TIME_COLUMNS,
  NADAC_COLUMNS,
  PARSER_VERSION,
  decimal,
  explanationCodes,
  firstTimeReason,
  firstTimeRow,
  nadacHeaderKind,
  nadacRow,
  ndc11,
  structureFirstTimeRow,
  structureNadacRow,
  usDate,
} from '../src/index.js';

// 21 weekly rows and 11 First Time NADAC Rates rows, copied verbatim from the 2026-11-29 archive (SHA-256 e17a8178…).
const golden = JSON.parse(readFileSync(new URL('./nadac-golden-rows.json', import.meta.url), 'utf8')) as {
  weekly: Record<string, { file: string; file_row: number; values: string[] }>;
  first_time: Record<string, { file: string; file_row: number; values: string[] }>;
};
const weekly = (name: string) => {
  const entry = golden.weekly[name];
  if (!entry) throw new Error(`no golden weekly row ${name}`);
  return structureNadacRow(nadacRow(entry.values));
};
const firstTime = (name: string) => {
  const entry = golden.first_time[name];
  if (!entry) throw new Error(`no golden first-time row ${name}`);
  return structureFirstTimeRow(firstTimeRow(entry.values));
};
const withField = (name: string, column: string, value: string): string[] => {
  const values = [...golden.weekly[name]!.values];
  values[NADAC_COLUMNS.indexOf(column as (typeof NADAC_COLUMNS)[number])] = value;
  return values;
};

describe('NADAC headers and rows', () => {
  it('accepts the 12-column weekly header (identical in all 14 yearly tables) and the 10-column first-time header', () => {
    expect(nadacHeaderKind([...NADAC_COLUMNS])).toBe('weekly');
    expect(nadacHeaderKind([`﻿${FIRST_TIME_COLUMNS[0]}`, ...FIRST_TIME_COLUMNS.slice(1)])).toBe('first-time');
    expect(() => nadacHeaderKind(NADAC_COLUMNS.slice(0, 11))).toThrow(DrugPriceParseError);
    expect(() => nadacHeaderKind([...NADAC_COLUMNS.slice(0, 11), 'As Of Date'])).toThrow(DrugPriceParseError);
    expect(() => nadacRow(golden.weekly['g_ea_code1_2013']!.values.slice(0, 11))).toThrow(DrugPriceParseError);
    expect(() => firstTimeRow([])).toThrow(DrugPriceParseError);
  });

  it('structures every golden row without error and keeps every column verbatim', () => {
    for (const [name, entry] of Object.entries(golden.weekly)) {
      const p = weekly(name);
      expect(p.parser_version).toBe(PARSER_VERSION);
      expect(NADAC_COLUMNS.map((c) => p.raw[c])).toEqual(entry.values);
    }
    for (const [name, entry] of Object.entries(golden.first_time)) {
      const r = firstTime(name);
      expect(FIRST_TIME_COLUMNS.map((c) => r.raw[c])).toEqual(entry.values);
    }
  });
});

describe('NADAC weekly rows', () => {
  it('structures the first 2013 row: a generic tablet priced each, code 1', () => {
    expect(weekly('g_ea_code1_2013')).toMatchObject({
      source: 'CMS_NADAC',
      ndc: { ndc11: '00555071558', package_5_4_2: '00555-0715-58', labeler: '00555', product: '0715', package: '58' },
      description: 'CAMILA TABLET',
      nadac_per_unit: '0.62977',
      pricing_unit: 'EA',
      effective_date: '2013-11-21',
      as_of_date: '2013-11-28',
      pharmacy_type: 'C/I',
      otc: false,
      explanation_codes: [1],
      rate_class: 'G',
      corresponding_generic_nadac_per_unit: null,
      corresponding_generic_effective_date: null,
    });
  });

  it('reads every pricing unit and the OTC flag', () => {
    expect(weekly('otc_gm_1_5_2013')).toMatchObject({ pricing_unit: 'GM', otc: true, explanation_codes: [1, 5] });
    expect(weekly('g_ml_4_5_6_2013')).toMatchObject({ pricing_unit: 'ML', otc: false, explanation_codes: [4, 5, 6], nadac_per_unit: '1.01000' });
    expect(weekly('code_3_5_6')).toMatchObject({ pricing_unit: 'ML', otc: true, explanation_codes: [3, 5, 6], rate_class: 'B' });
  });

  it('reads every rate-setting class: G, B, B-ANDA and B-BIO', () => {
    expect(weekly('code_4_6_b').rate_class).toBe('B');
    expect(weekly('b_anda_with_generic').rate_class).toBe('B-ANDA');
    expect(weekly('b_anda_without_generic')).toMatchObject({ rate_class: 'B-ANDA', corresponding_generic_nadac_per_unit: null, explanation_codes: [4, 6] });
    expect(weekly('b_bio_first')).toMatchObject({ rate_class: 'B-BIO', description: 'SEMGLEE (YFGN) 100 UNIT/ML PEN', pricing_unit: 'ML', as_of_date: '2022-02-23' });
    expect(weekly('b_bio_2026')).toMatchObject({ rate_class: 'B-BIO', ndc: { package_5_4_2: '00597-0375-97' }, nadac_per_unit: '3200.16786' });
  });

  it('reads the corresponding generic price and its date, including the 2013-era midnight timestamp', () => {
    expect(weekly('b_generic_midnight_2013')).toMatchObject({
      rate_class: 'B',
      explanation_codes: [1, 6],
      corresponding_generic_nadac_per_unit: '0.04523',
      corresponding_generic_effective_date: '2013-11-21',
    });
    expect(weekly('b_generic_plain_date_2014')).toMatchObject({
      corresponding_generic_nadac_per_unit: '0.35538',
      corresponding_generic_effective_date: '2013-12-18',
      effective_date: '2013-12-03',
      as_of_date: '2014-01-01',
      explanation_codes: [4],
    });
    expect(weekly('newest_b_generic_2026')).toMatchObject({ corresponding_generic_nadac_per_unit: '0.12366', corresponding_generic_effective_date: '2026-11-18' });
    expect(() => structureNadacRow(nadacRow(withField('b_generic_plain_date_2014', 'Corresponding Generic Drug Effective Date', '')))).toThrow(DrugPriceParseError);
    expect(() => structureNadacRow(nadacRow(withField('g_ea_code1_2013', 'Corresponding Generic Drug NADAC Per Unit', '0.1')))).toThrow(DrugPriceParseError);
    expect(() => structureNadacRow(nadacRow(withField('b_generic_midnight_2013', 'Corresponding Generic Drug Effective Date', '11/21/2013 1:00:00 PM')))).toThrow(DrugPriceParseError);
  });

  it('normalises explanation code 1.0 to 1 and reads codes 2 and 3 alone', () => {
    expect(weekly('code_1.0_2017')).toMatchObject({ explanation_codes: [1], raw: { 'Explanation Code': '1.0' }, nadac_per_unit: '867.98362' });
    expect(weekly('code_2_2016').explanation_codes).toEqual([2]);
    expect(weekly('code_2_5_6').explanation_codes).toEqual([2, 5, 6]);
    expect(weekly('code_3_2019')).toMatchObject({ explanation_codes: [3], description: 'KOMBIGLYZE XR 5-1,000 MG TAB' });
  });

  it('keeps descriptions as printed (internal double space kept) and exact decimal prices', () => {
    expect(weekly('double_space_description').description).toBe('BUTALBITAL-ACETAMINOPHEN 50-325 MG  TAB');
    expect(weekly('high_price_2025')).toMatchObject({ nadac_per_unit: '21122.43409', pricing_unit: 'ML' });
    expect(weekly('b_no_generic_ml')).toMatchObject({ nadac_per_unit: '3090.11950', pricing_unit: 'ML', rate_class: 'B' });
    expect(weekly('effective_old_2026')).toMatchObject({ effective_date: '2025-12-17', as_of_date: '2026-11-25' });
    expect(weekly('newest_as_of_2026')).toMatchObject({ ndc: { package_5_4_2: '24385-0054-52' }, otc: true, as_of_date: '2026-11-25' });
  });

  it('fails closed on invalid values', () => {
    const bad = (column: string, value: string) => () => structureNadacRow(nadacRow(withField('g_ea_code1_2013', column, value)));
    expect(bad('NDC', '0055507155')).toThrow(DrugPriceParseError);
    expect(bad('NDC', '0555-0715-58')).toThrow(DrugPriceParseError);
    expect(bad('NDC Description', '  ')).toThrow(DrugPriceParseError);
    expect(bad('NADAC Per Unit', '-0.1')).toThrow(DrugPriceParseError);
    expect(bad('NADAC Per Unit', '1e-3')).toThrow(DrugPriceParseError);
    expect(bad('NADAC Per Unit', '')).toThrow(DrugPriceParseError);
    expect(bad('Effective Date', '02/30/2013')).toThrow(DrugPriceParseError);
    expect(bad('As of Date', '2013-11-28')).toThrow(DrugPriceParseError);
    expect(bad('Pricing Unit', 'MG')).toThrow(DrugPriceParseError);
    expect(bad('Pharmacy Type Indicator', 'LTC')).toThrow(DrugPriceParseError);
    expect(bad('OTC', 'y')).toThrow(DrugPriceParseError);
    expect(bad('Explanation Code', '7')).toThrow(DrugPriceParseError);
    expect(bad('Explanation Code', '1, 1')).toThrow(DrugPriceParseError);
    expect(bad('Explanation Code', '')).toThrow(DrugPriceParseError);
    expect(bad('Classification for Rate Setting', 'B-BIOSIMILAR')).toThrow(DrugPriceParseError);
    try {
      bad('Pricing Unit', 'MG')();
    } catch (error) {
      expect((error as DrugPriceParseError).field).toBe('Pricing Unit');
    }
  });
});

describe('NADAC value helpers', () => {
  it('normalises NDCs, decimals, dates and explanation codes', () => {
    expect(ndc11('00054-2526-25').ndc11).toBe('00054252625');
    expect(decimal('0.62977', 'x')).toBe('0.62977');
    expect(decimal('007.10', 'x')).toBe('7.10');
    expect(decimal('.5', 'x')).toBe('0.5');
    expect(decimal('30', 'x')).toBe('30');
    expect(() => decimal('.', 'x')).toThrow(DrugPriceParseError);
    expect(usDate('02/29/2024', 'x')).toBe('2024-02-29');
    expect(() => usDate('02/29/2023', 'x')).toThrow(DrugPriceParseError);
    expect(() => usDate('11/21/2013 12:00:00 AM', 'x')).toThrow(DrugPriceParseError);
    expect(usDate('11/21/2013 12:00:00 AM', 'x', true)).toBe('2013-11-21');
    expect(explanationCodes('1, 5, 6')).toEqual([1, 5, 6]);
    expect(explanationCodes('4,5')).toEqual([4, 5]);
    expect(() => explanationCodes('0')).toThrow(DrugPriceParseError);
    expect(() => explanationCodes('1.5')).toThrow(DrugPriceParseError);
    expect(Object.keys(EXPLANATION_CODES)).toEqual(['1', '2', '3', '4', '5', '6']);
  });
});

describe('First Time NADAC Rates', () => {
  it('structures a first-time brand rate', () => {
    expect(firstTime('ft_first_row_brand')).toMatchObject({
      source: 'CMS_NADAC_FIRST_TIME',
      drug_product: 'DAYVIGO 5 MG TABLET',
      brief_indication: 'INSOMNIA',
      drug_class: 'Legend',
      package_size: '30',
      billing_unit: 'EA',
      nadac_rate: '8.7826',
      active_ndcs: 1,
      primary_reason: 'New Drug/New Generic',
      as_of_date: '2020-09-25',
      classification: 'Brand',
    });
  });

  it('folds the primary reason case and reads every reason', () => {
    expect(firstTime('ft_new_On_cod_case').primary_reason).toBe('New on COD File');
    expect(firstTime('ft_new_on_cod').primary_reason).toBe('New on COD File');
    expect(firstTime('ft_rx_to_otc')).toMatchObject({ primary_reason: 'Rx to OTC', drug_class: 'OTC', package_size: '2.5', billing_unit: 'ML', active_ndcs: 3 });
    expect(firstTime('ft_strength_form').primary_reason).toBe('New Strength or Dose Form');
    expect(firstTime('ft_package_size_changed').primary_reason).toBe('New or Changed Package Size');
    expect(firstTime('ft_package_multiple')).toMatchObject({ primary_reason: 'First Time Enough Qualifying Observations', package_size: null, active_ndcs: 7 });
    expect(() => firstTimeReason('New')).toThrow(DrugPriceParseError);
  });

  it('handles the truncated Generi class, the Multiple drug class, decimal package sizes and a trailing space', () => {
    expect(firstTime('ft_generi_truncated')).toMatchObject({ classification: 'Generic', raw: { 'Classification for Rate Setting': 'Generi' } });
    expect(firstTime('ft_drug_class_multiple')).toMatchObject({ drug_class: 'Multiple', classification: 'Brand' });
    expect(firstTime('ft_gm_decimal_package')).toMatchObject({ package_size: '28.4', billing_unit: 'GM', classification: 'Generic', drug_class: 'OTC' });
    expect(firstTime('ft_trailing_space_indication').brief_indication).toBe('SICKLE CELL ANEMIA');
  });

  it('fails closed on invalid first-time values', () => {
    const values = [...golden.first_time['ft_first_row_brand']!.values];
    const bad = (i: number, v: string) => () => {
      const copy = [...values];
      copy[i] = v;
      return structureFirstTimeRow(firstTimeRow(copy));
    };
    expect(bad(1, '')).toThrow(DrugPriceParseError);
    expect(bad(2, 'Rx')).toThrow(DrugPriceParseError);
    expect(bad(3, 'Several')).toThrow(DrugPriceParseError);
    expect(bad(6, '0')).toThrow(DrugPriceParseError);
    expect(bad(9, 'Gen')).toThrow(DrugPriceParseError);
  });
});
