export const PARSER_VERSION = "device-clearance-structuring@1";

/**
 * The FDA advisory committee / review panel / medical specialty codes and their names, exactly as the archived openFDA
 * 510(k), PMA and classification partitions pair them (every code maps to one name in all three partitions).
 */
export const PANELS = {
  AN: "Anesthesiology",
  CH: "Clinical Chemistry",
  CV: "Cardiovascular",
  DE: "Dental",
  EN: "Ear, Nose, Throat",
  GU: "Gastroenterology, Urology",
  HE: "Hematology",
  HO: "General Hospital",
  IM: "Immunology",
  MG: "Medical Genetics",
  MI: "Microbiology",
  NE: "Neurology",
  OB: "Obstetrics/Gynecology",
  OP: "Ophthalmic",
  OR: "Orthopedic",
  PA: "Pathology",
  PM: "Physical Medicine",
  RA: "Radiology",
  SU: "General, Plastic Surgery",
  TX: "Clinical Toxicology",
} as const;
export type PanelCode = keyof typeof PANELS;

export interface Panel {
  readonly code: PanelCode;
  readonly name: string;
}

/** A 21 CFR classification regulation, e.g. `876.4300` (or a biologics section such as `660.20`). */
export interface Regulation {
  readonly number: string;
  readonly part: number;
  readonly citation: string;
}

/**
 * openFDA `device_class`: 1, 2, 3, U (unclassified), N (not classified) and f (humanitarian device exemption; the 51
 * product codes carrying it are HDE devices such as NAZ "Stimulator, Bladder").
 */
export const DEVICE_CLASSES = ["1", "2", "3", "unclassified", "not_classified", "hde"] as const;
export type DeviceClass = (typeof DEVICE_CLASSES)[number];

/** One row of the openFDA device classification partition, structured. */
export interface StructuredClassification {
  readonly parser_version: typeof PARSER_VERSION;
  readonly product_code: string;
  readonly device_name: string;
  readonly device_class: DeviceClass;
  readonly regulation: Regulation | null;
  readonly medical_specialty: Panel | null;
  readonly review_panel: Panel | null;
  /** openFDA `submission_type_id`, verbatim (no code table is published in the snapshot). */
  readonly submission_type_id: string | null;
  readonly unclassified_reason: string | null;
  readonly third_party_review_eligible: boolean | null;
  readonly implant: boolean | null;
  readonly life_sustaining: boolean | null;
  readonly gmp_exempt: boolean;
  readonly summary_malfunction_reporting_eligible: boolean;
  readonly definition: string | null;
  readonly raw: Readonly<Record<string, unknown>>;
}

/** What a product code resolves to in the classification partition. */
export interface ClassificationResolution {
  readonly product_code: string;
  readonly device_name: string;
  readonly device_class: DeviceClass;
  readonly regulation: Regulation | null;
  readonly medical_specialty: Panel | null;
  readonly review_panel: Panel | null;
  readonly implant: boolean | null;
  readonly life_sustaining: boolean | null;
}

export const K510_REVIEW_TYPES = {
  Traditional: "traditional",
  Special: "special",
  Abbreviated: "abbreviated",
  "Dual Track": "dual_track",
  Direct: "de_novo_direct",
  "Post-NSE": "de_novo_post_nse",
} as const;
export type K510ReviewType = (typeof K510_REVIEW_TYPES)[keyof typeof K510_REVIEW_TYPES];

/** The 510(k) clearance types that belong to a De Novo (DEN) request; the rest belong to a K number. */
export const DE_NOVO_REVIEW_TYPES: readonly K510ReviewType[] = ["de_novo_direct", "de_novo_post_nse"];

/**
 * 510(k) decision codes seen in the archive. Every SE code is a substantial-equivalence clearance; DENG grants a De
 * Novo request. The qualifier is openFDA's own `decision_description`, kept only where it is not "Unknown" (SESK,
 * SESU, SEKD, SESD and SESP carry "Unknown" in the snapshot and are left unqualified rather than guessed).
 */
export const K510_DECISION_CODES = ["SESE", "SN", "SESK", "DENG", "SESU", "SEKD", "ST", "SESD", "SESP", "PT", "SI"] as const;
export type K510DecisionCode = (typeof K510_DECISION_CODES)[number];
export type K510DecisionFamily = "substantially_equivalent" | "de_novo_granted";

export interface DeviceNumber {
  readonly prefix: "K" | "DEN";
  /** The fiscal-year digits as a four-digit year (K76xxxx to K99xxxx are 1976 to 1999). */
  readonly year: number;
  readonly sequence: string;
}

/** One openFDA 510(k) or De Novo record, structured. */
export interface Structured510k {
  readonly parser_version: typeof PARSER_VERSION;
  readonly k_number: string;
  readonly number: DeviceNumber;
  readonly submission: "510k" | "de_novo";
  readonly review_type: K510ReviewType;
  readonly decision: {
    readonly code: K510DecisionCode;
    readonly family: K510DecisionFamily;
    readonly qualifier: string | null;
  };
  readonly decision_date: string;
  readonly date_received: string;
  readonly review_days: number;
  /** Whether the number's year digits equal the year the submission was received. */
  readonly number_year_matches_received: boolean;
  readonly device_name: string;
  readonly applicant: string;
  readonly country_code: string | null;
  readonly product_code: string | null;
  readonly classification: ClassificationResolution | null;
  readonly advisory_committee: Panel | null;
  readonly review_advisory_committee: Panel | null;
  readonly third_party_review: boolean;
  readonly expedited_review: boolean;
  readonly summary_type: "summary" | "statement" | null;
  /** accessdata.fda.gov summary PDF location for a K-number Summary (cdrh_docs/pdf{YY}/K{...}.pdf). */
  readonly summary_pdf_url: string | null;
  /** openFDA's own enrichment of the record, verbatim, kept to cross-check the classification join. */
  readonly openfda_device_class: string | null;
  readonly openfda_regulation_number: string | null;
  /** Non-empty personal-data fields present in the source record and not carried (contact name, street address). */
  readonly personal_fields_dropped: readonly string[];
  /** Source fields verbatim, without personal-data fields and without openFDA's registration/FEI enrichment lists. */
  readonly raw: Readonly<Record<string, unknown>>;
}

export const PMA_SUPPLEMENT_TYPES = {
  "30-Day Notice": "thirty_day_notice",
  "135 Review Track For 30-Day Notice": "thirty_day_notice_135_day_review",
  "THIRTY DAY TRACK": "thirty_day_track",
  "Normal 180 Day Track": "normal_180_day",
  "Normal 180 Day Track No User Fee": "normal_180_day_no_user_fee",
  "Real-Time Process": "real_time",
  "Special (Immediate Track)": "special_immediate",
  Special: "special",
  "Panel Track": "panel_track",
} as const;
export type PmaSupplementType = (typeof PMA_SUPPLEMENT_TYPES)[keyof typeof PMA_SUPPLEMENT_TYPES];

export const PMA_SUPPLEMENT_REASONS = {
  "Process Change - Manufacturer/Sterilizer/Packager/Supplier": "process_change",
  "Change Design/Components/Specifications/Material": "design_change",
  "Labeling Change - Indications/instructions/shelf life/tradename": "labeling_change",
  "Labeling Change - PAS": "labeling_change_post_approval_study",
  "Location Change - Manufacturer/Sterilizer/Packager/Supplier": "location_change",
  "Postapproval Study Protocol": "post_approval_study_protocol",
  "Postapproval Study Protocol - OSB": "post_approval_study_protocol_osb",
  "Express GMP Supplement": "express_gmp",
  Other: "other",
} as const;
export type PmaSupplementReason = (typeof PMA_SUPPLEMENT_REASONS)[keyof typeof PMA_SUPPLEMENT_REASONS];

/** PMA decision codes seen in the archive, kept verbatim; only APPR and OK30 are given a family. */
export const PMA_DECISION_CODES = ["APPR", "OK30", "APWD", "APRL", "APCB", "APCV"] as const;
export type PmaDecisionCode = (typeof PMA_DECISION_CODES)[number];
export type PmaDecisionFamily = "approved" | "thirty_day_notice" | "other";

/**
 * Change categories read from a PMA approval-order statement by fixed keyword rules (several may apply). They describe
 * what the order says; the supplement reason field stays the classification FDA assigned.
 */
export const AO_CATEGORIES = [
  "indication",
  "labeling",
  "trade_name",
  "design",
  "software",
  "manufacturing_site",
  "manufacturing_process",
  "sterilization",
  "supplier",
  "packaging",
  "shelf_life",
  "testing",
  "post_approval_study",
  "distribution",
] as const;
export type AoCategory = (typeof AO_CATEGORIES)[number];

export interface StructuredAoStatement {
  readonly text: string;
  readonly categories: readonly AoCategory[];
  /** The verbatim text from the first "indicated for/as/to/in" clause to the end, if any. */
  readonly indication: string | null;
  /** Numbered list items "1) ... 2) ..." the order enumerates (0 when it is not a list). */
  readonly list_items: number;
  readonly cited_k_numbers: readonly string[];
  readonly cited_pma_numbers: readonly string[];
}

/** One openFDA PMA record (an original PMA or one supplement), structured. */
export interface StructuredPma {
  readonly parser_version: typeof PARSER_VERSION;
  /** `P010041` for an original, `P010041/S040` for a supplement. */
  readonly record_id: string;
  readonly pma_number: string;
  /** P = PMA, H = humanitarian device exemption, N = a device first approved as a new drug (transitional). */
  readonly application_kind: "pma" | "hde" | "transitional";
  readonly supplement_number: string | null;
  readonly supplement_sequence: number | null;
  readonly is_supplement: boolean;
  readonly supplement_type: PmaSupplementType | null;
  readonly supplement_reason: PmaSupplementReason | null;
  readonly decision: { readonly code: PmaDecisionCode; readonly family: PmaDecisionFamily };
  readonly decision_date: string;
  readonly date_received: string;
  readonly review_days: number;
  readonly expedited_review: boolean;
  readonly advisory_committee: Panel | null;
  readonly product_code: string | null;
  readonly classification: ClassificationResolution | null;
  readonly generic_name: string | null;
  readonly trade_name: string | null;
  readonly applicant: string;
  readonly docket_number: string | null;
  readonly fed_reg_notice_date: string | null;
  readonly approval_order: StructuredAoStatement | null;
  readonly openfda_device_class: string | null;
  readonly openfda_regulation_number: string | null;
  readonly raw: Readonly<Record<string, unknown>>;
}

/** The FDA decision letter's "Re:" header block at the top of a summary PDF. */
export interface DecisionLetterHeader {
  readonly trade_device_name: string | null;
  readonly regulation_numbers: readonly string[];
  readonly regulation_name: string | null;
  readonly regulatory_class: string | null;
  readonly product_codes: readonly string[];
  readonly dated: string | null;
  readonly received: string | null;
}

export type IndicationsSource = "form_3881" | "form_3881_2025" | "summary_section";

/** What deterministic rules read from the text of one 510(k) summary PDF (pdftotext -layout). */
export interface StructuredSummaryText {
  readonly parser_version: typeof PARSER_VERSION;
  readonly k_number: string;
  readonly own_number_found: boolean;
  readonly letter: DecisionLetterHeader | null;
  readonly indications_for_use: { readonly text: string; readonly source: IndicationsSource } | null;
  /** K/DEN numbers printed in a predicate context, in first-seen order. */
  readonly predicate_numbers: readonly string[];
  /** The number printed on a line saying "primary predicate", if one is. */
  readonly primary_predicate: string | null;
  /** K/DEN numbers printed in a reference-device context and never in a predicate context. */
  readonly reference_numbers: readonly string[];
  /** Every other K/DEN number the text prints (not its own). */
  readonly other_numbers: readonly string[];
  /** 21 CFR 8xx device regulation numbers printed, excluding the general-controls boilerplate parts. */
  readonly regulation_numbers: readonly string[];
  readonly product_code_found: boolean | null;
}
