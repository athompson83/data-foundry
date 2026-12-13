export const PARSER_VERSION = "regulatory-obligation-structuring@1";

/** The fields requested from the FederalRegister.gov documents API (tooling/snapshots/plans.json), in request order. */
export const FR_FIELDS = [
  "document_number",
  "title",
  "publication_date",
  "type",
  "agency_names",
  "cfr_references",
  "effective_on",
  "dates",
  "citation",
  "html_url",
  "docket_ids",
  "regulation_id_numbers",
  "correction_of",
  "abstract",
  "full_text_xml_url",
] as const;
export type FrField = (typeof FR_FIELDS)[number];

export interface FrCfrReference {
  readonly title: number | null;
  readonly part: string | null;
  readonly chapter: string | null;
  readonly citation_url: string | null;
}

/** One Federal Register document as the documents API returns it (null where the API sends null or omits it). */
export interface FrRuleRow {
  readonly document_number: string;
  readonly title: string;
  readonly publication_date: string;
  readonly type: string;
  readonly agency_names: readonly string[];
  readonly cfr_references: readonly FrCfrReference[];
  readonly effective_on: string | null;
  readonly dates: string | null;
  readonly citation: string | null;
  readonly html_url: string;
  readonly docket_ids: readonly string[];
  readonly regulation_id_numbers: readonly string[];
  readonly correction_of: string | null;
  readonly abstract: string | null;
  readonly full_text_xml_url: string | null;
}

/**
 * The role of one date inside the DATES text or abstract, decided only from the words between it and the previous
 * date (or the sentence start) and the few words after it. Never inferred from the date's value.
 */
export const DATE_ROLES = [
  "effective",
  "effective_until",
  "compliance",
  "comment_deadline",
  "new_date",
  "referenced_date",
  "referenced_publication",
  "incorporation_by_reference",
  "judicial_review",
  "other",
] as const;
export type DateRole = (typeof DATE_ROLES)[number];

export interface DatedClause {
  readonly date: string;
  readonly role: DateRole;
  readonly source: "dates" | "abstract";
  /** The sentence the date was read from, verbatim. */
  readonly sentence: string;
  /** The date as printed. */
  readonly verbatim: string;
}

export const ACTION_KINDS = [
  "delay",
  "postponement",
  "stay",
  "stay_lifted",
  "extension",
  "deferral",
  "suspension",
] as const;
export type ActionKind = (typeof ACTION_KINDS)[number];

export interface FrCitation {
  readonly volume: number;
  readonly page: number;
  /** Canonical form, "89 FR 104318". */
  readonly text: string;
}

/** A document that delays, stays, postpones, extends, defers or suspends an earlier date (one link of a stay chain). */
export interface TimelineAction {
  readonly kind: ActionKind;
  /** Where the action was read: the title or a sentence of the DATES text or abstract. */
  readonly found_in: "title" | "dates" | "abstract";
  readonly evidence: string;
  /** Federal Register citations printed in the DATES text or abstract: the documents whose dates are changed. */
  readonly amends: readonly FrCitation[];
  /** The date being changed ("the March 10, 2021 effective date", "from September 1, 2014"), when printed. */
  readonly from_date: string | null;
  /** The new date ("is delayed to March 21, 2021"), when printed. */
  readonly to_date: string | null;
  /** "until further notice" or "indefinitely". */
  readonly indefinite: boolean;
}

export interface StructuredFrRule {
  readonly parser_version: typeof PARSER_VERSION;
  readonly document_number: string;
  readonly publication_date: string;
  readonly citation: FrCitation | null;
  readonly title: string;
  readonly agencies: readonly string[];
  /** "33 CFR 117" for every reference with both a title and a part, in source order, de-duplicated. */
  readonly cfr_parts: readonly string[];
  readonly regulation_id_numbers: readonly string[];
  readonly docket_ids: readonly string[];
  readonly correction_of: string | null;
  /** The API's own effective_on, kept as published. */
  readonly effective_on: string | null;
  /** The first effective date stated in the DATES text (not a referenced or delayed date). */
  readonly effective_date: string | null;
  /** The end of a temporary rule ("from X through Y", "Expiration Date: Y"). */
  readonly effective_until: string | null;
  /** Compliance dates printed in the DATES text, or, when it prints none, in the abstract. */
  readonly compliance_dates: readonly string[];
  /** A compliance clause that defers its date to elsewhere ("specified in the amendatory provisions"). */
  readonly compliance_date_elsewhere: boolean;
  readonly comment_deadline: string | null;
  /** "unless ... adverse comments are received": the effective date is conditional (direct final rule). */
  readonly direct_final: boolean;
  readonly action: TimelineAction | null;
  readonly dated_clauses: readonly DatedClause[];
  /** Month-day-year strings that are not calendar dates (for example "February 30, 2004"), kept, never guessed. */
  readonly unparsed_dates: readonly string[];
  readonly raw: FrRuleRow;
}
