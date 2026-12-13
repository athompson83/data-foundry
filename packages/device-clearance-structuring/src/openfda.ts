import { structureAoStatement } from "./ao-statement.js";
import {
  DE_NOVO_REVIEW_TYPES,
  K510_DECISION_CODES,
  K510_REVIEW_TYPES,
  PANELS,
  PARSER_VERSION,
  PMA_DECISION_CODES,
  PMA_SUPPLEMENT_REASONS,
  PMA_SUPPLEMENT_TYPES,
  type ClassificationResolution,
  type DeviceClass,
  type DeviceNumber,
  type K510DecisionCode,
  type K510ReviewType,
  type Panel,
  type PanelCode,
  type PmaDecisionCode,
  type PmaDecisionFamily,
  type Regulation,
  type Structured510k,
  type StructuredClassification,
  type StructuredPma,
} from "./types.js";

export class DeviceParseError extends Error {
  override name = "DeviceParseError";
}

type Row = Record<string, unknown>;

const fail = (message: string): never => {
  throw new DeviceParseError(message);
};

function asRow(value: unknown, known: ReadonlySet<string>, what: string): Row {
  if (typeof value !== "object" || value === null || Array.isArray(value)) fail(`${what}: not an object`);
  const row = value as Row;
  for (const key of Object.keys(row)) if (!known.has(key)) fail(`${what}: unexpected field ${key}`);
  return row;
}

function str(row: Row, key: string, what: string): string {
  const v = row[key];
  if (typeof v !== "string") fail(`${what}: ${key} must be a string`);
  return v as string;
}

/** A string field where "" means absent. */
function opt(row: Row, key: string, what: string): string | null {
  if (!(key in row)) return null;
  const v = str(row, key, what).trim();
  return v === "" ? null : v;
}

function required(row: Row, key: string, what: string): string {
  const v = opt(row, key, what);
  if (v === null) fail(`${what}: ${key} is required`);
  return v as string;
}

const DATE = /^(\d{4})-(\d{2})-(\d{2})$/;

/** A real calendar date in YYYY-MM-DD form (no repair of impossible dates). */
export function isoDate(value: string, what: string): string {
  const m = DATE.exec(value);
  if (!m) return fail(`${what}: ${JSON.stringify(value)} is not YYYY-MM-DD`);
  const d = new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])));
  if (d.toISOString().slice(0, 10) !== value) fail(`${what}: ${value} is not a calendar date`);
  return value;
}

const days = (from: string, to: string): number => Math.round((Date.parse(to) - Date.parse(from)) / 86_400_000);

function flag(row: Row, key: string, what: string, empty: boolean | null): boolean | null {
  const v = str(row, key, what);
  if (v === "Y") return true;
  if (v === "N") return false;
  if (v === "") return empty;
  return fail(`${what}: ${key} must be Y, N or empty, got ${JSON.stringify(v)}`);
}

const PRODUCT_CODE = /^[A-Z]{3}$/;

function productCode(row: Row, key: string, what: string): string | null {
  const v = opt(row, key, what);
  if (v !== null && !PRODUCT_CODE.test(v)) fail(`${what}: product code ${JSON.stringify(v)} is not three capital letters`);
  return v;
}

/** A panel code with its name; the record's own description, when given, must agree with the table. */
function panel(code: string | null, description: string | null, what: string): Panel | null {
  if (code === null) return null;
  if (!(code in PANELS)) return fail(`${what}: unknown panel code ${code}`);
  const name = PANELS[code as PanelCode];
  if (description !== null && description !== name) fail(`${what}: panel ${code} described as ${description}, expected ${name}`);
  return { code: code as PanelCode, name };
}

/** A 21 CFR section: device classifications sit in parts 862 to 892; a few biologics codes cite parts 610 and 660. */
const REGULATION = /^(\d{3})\.(\d{2,4})$/;

export function regulation(value: string | null, what: string): Regulation | null {
  if (value === null) return null;
  const m = REGULATION.exec(value);
  if (!m) return fail(`${what}: regulation number ${JSON.stringify(value)} is not ppp.nnnn`);
  return { number: value, part: Number(m[1]), citation: `21 CFR ${value}` };
}

/** openFDA's enrichment block: string fields kept; registration, FEI and K-number lists dropped from `raw`. */
function openfda(row: Row, what: string): { kept: Row; device_class: string | null; regulation_number: string | null } {
  const v = row["openfda"];
  if (v === undefined) return { kept: {}, device_class: null, regulation_number: null };
  if (typeof v !== "object" || v === null || Array.isArray(v)) return fail(`${what}: openfda must be an object`);
  const kept: Row = {};
  for (const [key, value] of Object.entries(v as Row)) {
    if (Array.isArray(value)) {
      if (!value.every((x) => typeof x === "string")) fail(`${what}: openfda.${key} must be a list of strings`);
      continue;
    }
    if (typeof value !== "string") fail(`${what}: openfda.${key} must be a string or list`);
    kept[key] = value;
  }
  const s = (k: string) => (typeof kept[k] === "string" && kept[k] !== "" ? (kept[k] as string) : null);
  return { kept, device_class: s("device_class"), regulation_number: s("regulation_number") };
}

/* ------------------------------------------------------------------ classification */

const CLASSIFICATION_FIELDS = new Set([
  "third_party_flag",
  "life_sustain_support_flag",
  "gmp_exempt_flag",
  "summary_malfunction_reporting",
  "product_code",
  "openfda",
  "review_panel",
  "medical_specialty",
  "device_name",
  "review_code",
  "unclassified_reason",
  "medical_specialty_description",
  "device_class",
  "definition",
  "regulation_number",
  "implant_flag",
  "submission_type_id",
]);

const DEVICE_CLASS: Record<string, DeviceClass> = {
  "1": "1",
  "2": "2",
  "3": "3",
  U: "unclassified",
  N: "not_classified",
  f: "hde",
};

export function structureClassification(value: unknown): StructuredClassification {
  const what = "classification";
  const row = asRow(value, CLASSIFICATION_FIELDS, what);
  const code = productCode(row, "product_code", what);
  if (code === null) return fail(`${what}: product_code is required`);
  const w = `${what} ${code}`;
  const cls = DEVICE_CLASS[str(row, "device_class", w)];
  if (!cls) return fail(`${w}: unknown device_class ${JSON.stringify(row["device_class"])}`);
  const malfunction = str(row, "summary_malfunction_reporting", w);
  if (malfunction !== "Eligible" && malfunction !== "Ineligible")
    fail(`${w}: summary_malfunction_reporting must be Eligible or Ineligible`);
  const gmp = flag(row, "gmp_exempt_flag", w, null);
  if (gmp === null) return fail(`${w}: gmp_exempt_flag is required`);
  if (opt(row, "review_code", w) !== null) fail(`${w}: review_code is always empty in the snapshot`);
  const specialty = opt(row, "medical_specialty", w);
  const { kept } = openfda(row, w);
  const raw: Row = { ...row };
  delete raw["openfda"];
  if (Object.keys(kept).length > 0) raw["openfda"] = kept;
  return {
    parser_version: PARSER_VERSION,
    product_code: code,
    device_name: required(row, "device_name", w),
    device_class: cls,
    regulation: regulation(opt(row, "regulation_number", w), w),
    medical_specialty: panel(specialty, specialty === null ? null : opt(row, "medical_specialty_description", w), w),
    review_panel: panel(opt(row, "review_panel", w), null, w),
    submission_type_id: opt(row, "submission_type_id", w),
    unclassified_reason: opt(row, "unclassified_reason", w),
    third_party_review_eligible: flag(row, "third_party_flag", w, null),
    implant: flag(row, "implant_flag", w, null),
    life_sustaining: flag(row, "life_sustain_support_flag", w, null),
    gmp_exempt: gmp,
    summary_malfunction_reporting_eligible: malfunction === "Eligible",
    definition: opt(row, "definition", w),
    raw,
  };
}

/** The product-code lookup over the classification partition. A product code may appear only once. */
export class ClassificationIndex {
  readonly #byCode = new Map<string, ClassificationResolution>();

  constructor(rows: Iterable<StructuredClassification>) {
    for (const r of rows) {
      if (this.#byCode.has(r.product_code)) fail(`classification: duplicate product code ${r.product_code}`);
      this.#byCode.set(r.product_code, {
        product_code: r.product_code,
        device_name: r.device_name,
        device_class: r.device_class,
        regulation: r.regulation,
        medical_specialty: r.medical_specialty,
        review_panel: r.review_panel,
        implant: r.implant,
        life_sustaining: r.life_sustaining,
      });
    }
  }

  get size(): number {
    return this.#byCode.size;
  }

  resolve(code: string | null): ClassificationResolution | null {
    return code === null ? null : (this.#byCode.get(code) ?? null);
  }
}

/* ------------------------------------------------------------------ 510(k) / De Novo */

const K510_FIELDS = new Set([
  "third_party_flag",
  "city",
  "advisory_committee_description",
  "address_1",
  "address_2",
  "statement_or_summary",
  "product_code",
  "zip_code",
  "applicant",
  "decision_date",
  "decision_code",
  "country_code",
  "device_name",
  "advisory_committee",
  "contact",
  "expedited_review_flag",
  "k_number",
  "state",
  "date_received",
  "review_advisory_committee",
  "postal_code",
  "decision_description",
  "clearance_type",
  "openfda",
]);

/** Personal data the rights record excludes from redistribution: contact names and street addresses. */
export const K510_PERSONAL_FIELDS = ["contact", "address_1", "address_2"] as const;
export const PMA_PERSONAL_FIELDS = ["street_1", "street_2"] as const;

const DEVICE_NUMBER = /^(K|DEN)(\d{2})(\d{4})$/;

/** Parses a 510(k) K-number (`K150140`) or De Novo number (`DEN170073`), case-insensitively. */
export function deviceNumber(value: string): DeviceNumber | null {
  const m = DEVICE_NUMBER.exec(value.toUpperCase());
  if (!m) return null;
  const yy = Number(m[2]);
  return {
    prefix: m[1] as "K" | "DEN",
    year: m[1] === "K" && yy >= 76 ? 1900 + yy : 2000 + yy,
    sequence: m[3]!,
  };
}

export function summaryPdfUrl(kNumber: string): string | null {
  const n = deviceNumber(kNumber);
  if (!n || n.prefix !== "K" || n.year < 2002) return null;
  return `https://www.accessdata.fda.gov/cdrh_docs/pdf${n.year - 2000}/${kNumber}.pdf`;
}

function personal(row: Row, fields: readonly string[], what: string): { raw: Row; dropped: string[] } {
  const raw: Row = { ...row };
  const dropped: string[] = [];
  for (const f of fields) {
    if (f in raw) {
      if (str(raw, f, what).trim() !== "") dropped.push(f);
      delete raw[f];
    }
  }
  return { raw, dropped };
}

export function structure510k(value: unknown, index: ClassificationIndex): Structured510k {
  const row = asRow(value, K510_FIELDS, "510(k)");
  const k = required(row, "k_number", "510(k)");
  const w = `510(k) ${k}`;
  const number = deviceNumber(k);
  if (!number || k !== k.toUpperCase()) return fail(`${w}: k_number is not K + 6 digits or DEN + 6 digits`);
  const submission = number.prefix === "K" ? "510k" : "de_novo";

  const clearance = required(row, "clearance_type", w);
  const reviewType = (K510_REVIEW_TYPES as Record<string, K510ReviewType>)[clearance];
  if (!reviewType) return fail(`${w}: unknown clearance_type ${clearance}`);
  if ((submission === "de_novo") !== DE_NOVO_REVIEW_TYPES.includes(reviewType))
    fail(`${w}: clearance_type ${clearance} does not belong to a ${number.prefix} number`);

  const code = required(row, "decision_code", w);
  if (!(K510_DECISION_CODES as readonly string[]).includes(code)) fail(`${w}: unknown decision_code ${code}`);
  const family = code === "DENG" ? "de_novo_granted" : "substantially_equivalent";
  if ((family === "de_novo_granted") !== (submission === "de_novo")) fail(`${w}: decision ${code} does not belong to a ${number.prefix} number`);
  const description = opt(row, "decision_description", w);

  const decided = isoDate(required(row, "decision_date", w), `${w} decision_date`);
  const received = isoDate(required(row, "date_received", w), `${w} date_received`);
  if (decided < received) fail(`${w}: decided before it was received`);

  const summary = str(row, "statement_or_summary", w);
  if (!["Summary", "Statement", ""].includes(summary)) fail(`${w}: statement_or_summary ${JSON.stringify(summary)}`);
  const summaryType = summary === "Summary" ? "summary" : summary === "Statement" ? "statement" : null;

  const thirdParty = flag(row, "third_party_flag", w, null);
  if (thirdParty === null) return fail(`${w}: third_party_flag is required`);
  const expedited = flag(row, "expedited_review_flag", w, false) as boolean;

  const pc = productCode(row, "product_code", w);
  const committee = opt(row, "advisory_committee", w);
  const ofda = openfda(row, w);
  const { raw, dropped } = personal(row, K510_PERSONAL_FIELDS, w);
  delete raw["openfda"];
  if (Object.keys(ofda.kept).length > 0) raw["openfda"] = ofda.kept;

  return {
    parser_version: PARSER_VERSION,
    k_number: k,
    number,
    submission,
    review_type: reviewType,
    decision: {
      code: code as K510DecisionCode,
      family,
      qualifier: description === null || description === "Unknown" ? null : description,
    },
    decision_date: decided,
    date_received: received,
    review_days: days(received, decided),
    number_year_matches_received: number.year === Number(received.slice(0, 4)),
    device_name: required(row, "device_name", w),
    applicant: required(row, "applicant", w),
    country_code: opt(row, "country_code", w),
    product_code: pc,
    classification: index.resolve(pc),
    advisory_committee: panel(committee, committee === null ? null : opt(row, "advisory_committee_description", w), w),
    review_advisory_committee: panel(opt(row, "review_advisory_committee", w), null, w),
    third_party_review: thirdParty,
    expedited_review: expedited,
    summary_type: summaryType,
    summary_pdf_url: summaryType === "summary" ? summaryPdfUrl(k) : null,
    openfda_device_class: ofda.device_class,
    openfda_regulation_number: ofda.regulation_number,
    personal_fields_dropped: dropped,
    raw,
  };
}

/* ------------------------------------------------------------------ PMA */

const PMA_FIELDS = new Set([
  "pma_number",
  "supplement_number",
  "applicant",
  "street_1",
  "street_2",
  "city",
  "state",
  "zip",
  "zip_ext",
  "generic_name",
  "trade_name",
  "product_code",
  "advisory_committee",
  "advisory_committee_description",
  "supplement_type",
  "supplement_reason",
  "expedited_review_flag",
  "date_received",
  "decision_date",
  "docket_number",
  "decision_code",
  "ao_statement",
  "openfda",
  "fed_reg_notice_date",
]);

/** P + 6 digits (PMA), H + 6 digits (HDE), N + 4 to 6 digits (transitional, first approved as a new drug). */
const PMA_NUMBER = /^(?:P\d{6}|H\d{6}|N\d{4,6})$/;
const SUPPLEMENT_NUMBER = /^S(\d{3})$/;

export function pmaNumberKind(value: string): "pma" | "hde" | "transitional" | null {
  if (!PMA_NUMBER.test(value)) return null;
  return value[0] === "P" ? "pma" : value[0] === "H" ? "hde" : "transitional";
}

export function structurePma(value: unknown, index: ClassificationIndex): StructuredPma {
  const row = asRow(value, PMA_FIELDS, "PMA");
  const pma = required(row, "pma_number", "PMA");
  const kind = pmaNumberKind(pma);
  if (!kind) return fail(`PMA ${pma}: pma_number is not P/H + 6 digits or N + 4 to 6 digits`);
  const supplement = opt(row, "supplement_number", `PMA ${pma}`);
  const recordId = supplement === null ? pma : `${pma}/${supplement}`;
  const w = `PMA ${recordId}`;
  let sequence: number | null = null;
  if (supplement !== null) {
    const m = SUPPLEMENT_NUMBER.exec(supplement);
    if (!m) return fail(`${w}: supplement_number is not S + 3 digits`);
    sequence = Number(m[1]);
  }

  const type = opt(row, "supplement_type", w);
  const supplementType = type === null ? null : (PMA_SUPPLEMENT_TYPES as Record<string, StructuredPma["supplement_type"]>)[type];
  if (supplementType === undefined) return fail(`${w}: unknown supplement_type ${type}`);
  const reason = opt(row, "supplement_reason", w);
  const supplementReason = reason === null ? null : (PMA_SUPPLEMENT_REASONS as Record<string, StructuredPma["supplement_reason"]>)[reason];
  if (supplementReason === undefined) return fail(`${w}: unknown supplement_reason ${reason}`);

  const code = required(row, "decision_code", w);
  if (!(PMA_DECISION_CODES as readonly string[]).includes(code)) fail(`${w}: unknown decision_code ${code}`);
  const family: PmaDecisionFamily = code === "APPR" ? "approved" : code === "OK30" ? "thirty_day_notice" : "other";

  const decided = isoDate(required(row, "decision_date", w), `${w} decision_date`);
  const received = isoDate(required(row, "date_received", w), `${w} date_received`);
  const fedReg = opt(row, "fed_reg_notice_date", w);
  const pc = productCode(row, "product_code", w);
  const committee = opt(row, "advisory_committee", w);
  const ao = opt(row, "ao_statement", w);
  const expedited = flag(row, "expedited_review_flag", w, false) as boolean;
  const ofda = openfda(row, w);
  const { raw } = personal(row, PMA_PERSONAL_FIELDS, w);
  delete raw["openfda"];
  if (Object.keys(ofda.kept).length > 0) raw["openfda"] = ofda.kept;

  return {
    parser_version: PARSER_VERSION,
    record_id: recordId,
    pma_number: pma,
    application_kind: kind,
    supplement_number: supplement,
    supplement_sequence: sequence,
    is_supplement: supplement !== null,
    supplement_type: supplementType,
    supplement_reason: supplementReason,
    decision: { code: code as PmaDecisionCode, family },
    decision_date: decided,
    date_received: received,
    review_days: days(received, decided),
    expedited_review: expedited,
    advisory_committee: panel(committee, committee === null ? null : opt(row, "advisory_committee_description", w), w),
    product_code: pc,
    classification: index.resolve(pc),
    generic_name: opt(row, "generic_name", w),
    trade_name: opt(row, "trade_name", w),
    applicant: required(row, "applicant", w),
    docket_number: opt(row, "docket_number", w),
    fed_reg_notice_date: fedReg === null ? null : isoDate(fedReg, `${w} fed_reg_notice_date`),
    approval_order: ao === null ? null : structureAoStatement(ao),
    openfda_device_class: ofda.device_class,
    openfda_regulation_number: ofda.regulation_number,
    raw,
  };
}
