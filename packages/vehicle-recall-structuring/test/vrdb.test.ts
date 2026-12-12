import { readFileSync } from 'node:fs';

import { describe, expect, it } from 'vitest';

import {
  PARSER_VERSION,
  VRDB_COLUMNS,
  VehicleRecallParseError,
  groupVrdbRows,
  modelYear,
  splitComment,
  structureVehicleRecall,
  structureVrdbRow,
  unitsAffected,
  vrdbHeaderKind,
  vrdbRow,
  type VrdbRow,
} from '../src/index.js';

// Every row of 11 recalls, copied verbatim from vrdb_full_monthly.csv (archived 2026-12-01, SHA-256 f213e8bb…).
const golden = JSON.parse(readFileSync(new URL('./vrdb-golden-rows.json', import.meta.url), 'utf8')) as {
  recalls: Record<string, string[][]>;
};
const rowsOf = (recall: string): VrdbRow[] => {
  const values = golden.recalls[recall];
  if (!values) throw new Error(`no golden rows for ${recall}`);
  return values.map((v) => vrdbRow(v));
};
const recall = (number: string) => structureVehicleRecall(rowsOf(number));

describe('VRDB header and rows', () => {
  it('accepts the 15-column full file and the 17-column daily file, and nothing else', () => {
    expect(vrdbHeaderKind([...VRDB_COLUMNS])).toBe('full');
    expect(vrdbHeaderKind([`﻿${VRDB_COLUMNS[0]}`, ...VRDB_COLUMNS.slice(1)])).toBe('full');
    expect(vrdbHeaderKind([...VRDB_COLUMNS, 'LAST_UPDATE_DATE', 'MANUFACTURER_NAME_NM'])).toBe('daily');
    expect(() => vrdbHeaderKind(VRDB_COLUMNS.slice(0, 14))).toThrow(VehicleRecallParseError);
    expect(() => vrdbHeaderKind([...VRDB_COLUMNS.slice(0, 14), 'RECALL_DATE'])).toThrow(VehicleRecallParseError);
  });

  it('keeps all 15 columns verbatim on every row', () => {
    const values = golden.recalls['2021211']![0]!;
    const structured = recall('2021211');
    expect(structured.rows).toHaveLength(2);
    expect(VRDB_COLUMNS.map((name) => structured.rows[0]![name])).toEqual(values);
  });

  it('reads model years and units printed as floats', () => {
    expect(modelYear('2019.0')).toBe(2019);
    expect(modelYear('-9999.0')).toBeNull();
    expect(() => modelYear('2019')).toThrow(VehicleRecallParseError);
    expect(() => modelYear('1800.0')).toThrow(VehicleRecallParseError);
    expect(unitsAffected('2700.0')).toBe(2700);
    expect(unitsAffected('0.0')).toBe(0);
    expect(unitsAffected('')).toBeNull();
    expect(() => unitsAffected('12.5')).toThrow(VehicleRecallParseError);
  });
});

describe('Transport Canada Vehicle Recalls Database', () => {
  it('structures a 1970s recall with no labels and no French text', () => {
    const r = recall('1975001');
    expect(r).toMatchObject({
      parser_version: PARSER_VERSION,
      source: 'TC_VRDB',
      recall_number: '1975001',
      recall_date: '1975-01-14',
      manufacturer_recall_number: null,
      units_affected: 2700,
      categories: [{ en: 'Car', fr: 'Voiture', product_class: 'vehicle' }],
      product_classes: ['vehicle'],
      system_type: { en: 'Steering', fr: 'Direction' },
      notification_type: { en: 'Safety Mfr', fr: 'Sécurité - fabricant' },
      makes: ['VOLVO'],
      models: [{ make: 'VOLVO', model: '200 SERIES', model_year: 1975 }],
      comment_en: 'On certain Volvo 242, 244 and 245, the steering shaft nut could loosen',
      comment_fr: null,
      last_update_date: null,
      manufacturer_names: [],
    });
    expect(r.comment).toEqual({
      format: 'unlabelled',
      description: 'On certain Volvo 242, 244 and 245, the steering shaft nut could loosen',
      issue: null,
      safety_risk: null,
      remedy: null,
      remedy_label: null,
      remedy_note: null,
    });
  });

  it('groups a recall that spans two categories and keeps distinct models and years', () => {
    const r = recall('1975089');
    expect(r.rows).toHaveLength(8);
    expect(r.categories.map((c) => c.en)).toEqual(['School Bus', 'Bus']);
    expect(r.models).toHaveLength(4);
    expect([r.model_year_min, r.model_year_max]).toEqual([1974, 1975]);
    expect(r.comment.format).toBe('unlabelled');
  });

  it('splits a modern labelled tire recall into issue, safety risk and remedy', () => {
    const r = recall('2026546');
    expect(r.categories).toEqual([{ en: 'Tire', fr: 'Pneu', product_class: 'tire' }]);
    expect(r.manufacturer_recall_number).toBe('G075');
    expect(r.comment.format).toBe('labelled');
    expect(r.comment.issue).toBe('Certain tires may not have been manufactured properly and could fail. \r\nNote: This recall only affects tires with date code 2226.');
    expect(r.comment.safety_risk).toBe('A tire failure could cause a loss of control and increase the risk of a crash.');
    expect(r.comment.remedy_label).toBe('Corrective Actions:');
    expect(r.comment.remedy).toMatch(/^Yokohama will notify registered owners by mail .* All tires affected by this recall will be replaced\.$/s);
    expect(r.comment.remedy_note).toBeNull();
    expect(r.comment_fr).toMatch(/^Problème : /);
  });

  it('reads the singular "Corrective Action:" label on a child car seat recall', () => {
    const r = recall('2019657');
    expect(r.product_classes).toEqual(['child-restraint']);
    expect(r.notification_type.en).toBe('Inconsequential');
    expect(r.comment.issue).toMatch(/^The National Safety Mark was not applied to one seat\./);
    expect(r.comment.safety_risk).toBe('As the only affected seat was replaced, there is no risk to safety.');
    expect(r.comment.remedy_label).toBe('Corrective Action:');
    expect(r.comment.remedy).toBe('The affected seat was replaced.');
  });

  it('stops the remedy at a trailing Note and keeps the note separately', () => {
    const r = recall('2021211');
    expect(r.comment.remedy).toBe(
      'Keystone will notify owners by mail and instruct you to take your trailer to a dealer to inspect the ramp door hinge fasteners and add nuts with a lock washer.',
    );
    expect(r.comment.remedy_note).toBe('Keystone recommends that you should not use the ramp door until the nuts and lock washers have been installed.');
    expect(r.models.map((m) => m.model_year)).toEqual([2020, 2021]);
  });

  it('reads an upper-case CORRECTION label in an older free-text comment', () => {
    const r = recall('1990079');
    expect(r.comment).toMatchObject({
      format: 'remedy-only',
      description: 'FRAME CRACKING MAY RESULT IN LOSS OF VEHICLE CONTROL.',
      remedy_label: 'CORRECTION:',
      remedy: 'FRAME WILL BE REPAIRED WITH IMPROVED MATERIAL.',
    });
  });

  it('keeps a leading NOTE in the description of a booster seat recall', () => {
    const r = recall('1997161');
    expect(r.product_classes).toEqual(['child-restraint']);
    expect(r.notification_type.en).toBe('Safety TC');
    expect(r.comment.format).toBe('remedy-only');
    expect(r.comment.description).toMatch(/^NOTE: BOOSTER CUSHIONS\./);
    expect(r.comment.remedy).toBe('CONSUMERS SHOULD CALL 1-800-465-5795 TO RECEIVE A CORRECT LABEL AND INSTALLATION INSTRUCTIONS.');
  });

  it('accepts a T-suffixed recall number and an unknown model year', () => {
    const r = recall('200003T');
    expect(r.recall_number).toBe('200003T');
    expect(r.models).toEqual([
      { make: 'METZELER', model: 'ME880 MARATHON P160/80R16', model_year: null },
      { make: 'METZELER', model: 'ME880 MARATHON P130/70R18', model_year: 1999 },
    ]);
    expect([r.model_year_min, r.model_year_max]).toEqual([1999, 1999]);
    expect(r.comment.remedy).toBe('Tires will be replaced.');
  });

  it('structures an equipment recall with system and notification "Not Entered"', () => {
    const r = recall('1984051');
    expect(r.product_classes).toEqual(['equipment']);
    expect(r.system_type).toEqual({ en: 'Not Entered', fr: 'Non Saisie' });
    expect(r.comment.format).toBe('unlabelled');
  });

  it('keeps blank units affected as null', () => {
    const r = recall('2025479');
    expect(r.units_affected).toBeNull();
    expect(r.comment.issue).toMatch(/UPDATE - After the company notified Transport Canada/);
  });

  it('keeps French text that merely contains "not available"', () => {
    const r = recall('2024592');
    expect(r.comment_fr).toMatch(/« Park Assist is not available »/);
  });

  it('splits comments with the measured label rules', () => {
    expect(splitComment('Issue: a\r\nSafety Risk: b\r\nCorrective Actions: c').remedy).toBe('c');
    expect(splitComment('Safety Risk: b Issue: a Correction: c').format).toBe('remedy-only');
    expect(splitComment('TCORRECTION: not a label').format).toBe('unlabelled');
    expect(splitComment('Correction:   ').remedy).toBeNull();
  });
});

describe('fail-closed', () => {
  const base = golden.recalls['1975001']![0]!;
  const withField = (name: (typeof VRDB_COLUMNS)[number], value: string): VrdbRow => {
    const values = [...base];
    values[VRDB_COLUMNS.indexOf(name)] = value;
    return vrdbRow(values);
  };

  it('rejects a row with the wrong number of fields', () => {
    expect(() => vrdbRow([...base, 'extra'])).toThrow(/16 fields, expected 15/);
    expect(() => vrdbRow(base.slice(0, 14))).toThrow(VehicleRecallParseError);
    expect(() => vrdbRow(base, 'daily')).toThrow(/expected 17/);
  });

  it('rejects malformed values', () => {
    expect(() => structureVrdbRow(withField('RECALL_NUMBER_NUM', '19750A1'))).toThrow(/recall number/);
    expect(() => structureVrdbRow(withField('MAKE_NAME_NM', ' '))).toThrow(/MAKE_NAME_NM is empty/);
    expect(() => structureVrdbRow(withField('CATEGORY_ETXT', 'Hovercraft'))).toThrow(/unknown CATEGORY_ETXT/);
    expect(() => structureVrdbRow(withField('CATEGORY_FTXT', 'Auto'))).toThrow(/does not match/);
    expect(() => structureVehicleRecall([withField('RECALL_DATE_DTE', '1975-02-30')])).toThrow(/not an ISO date/);
    expect(() => structureVehicleRecall([withField('SYSTEM_TYPE_ETXT', 'Wipers')])).toThrow(/unknown SYSTEM_TYPE_ETXT/);
    expect(() => structureVehicleRecall([withField('NOTIFICATION_TYPE_FTXT', 'Sécurité')])).toThrow(/does not match/);
    expect(() => structureVehicleRecall([withField('COMMENT_ETXT', '')])).toThrow(/COMMENT_ETXT is empty/);
    expect(() => structureVehicleRecall([withField('UNIT_AFFECTED_NBR', 'n/a')])).toThrow(/UNIT_AFFECTED_NBR/);
    expect(() => structureVehicleRecall([])).toThrow(VehicleRecallParseError);
  });

  it('rejects rows of one recall that disagree on a recall-level column', () => {
    expect(() => structureVehicleRecall([vrdbRow(base), withField('COMMENT_ETXT', 'something else')])).toThrow(/rows disagree on COMMENT_ETXT/);
  });

  it('groups non-contiguous rows by recall number', () => {
    const rows = [...rowsOf('1975001'), ...rowsOf('2021211').slice(0, 1), ...rowsOf('2021211').slice(1), ...rowsOf('1975001')];
    const groups = groupVrdbRows(rows);
    expect([...groups.keys()]).toEqual(['1975001', '2021211']);
    expect(groups.get('1975001')).toHaveLength(2);
  });
});
