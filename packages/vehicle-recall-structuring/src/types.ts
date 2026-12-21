export const PARSER_VERSION = 'vehicle-recall-structuring@1';

/** The 15 columns of the Transport Canada Vehicle Recalls Database full file (`vrdb_full_monthly.csv`), in file order. */
export const VRDB_COLUMNS = [
  'RECALL_NUMBER_NUM',
  'YEAR',
  'MANUFACTURER_RECALL_NO_TXT',
  'CATEGORY_ETXT',
  'CATEGORY_FTXT',
  'MAKE_NAME_NM',
  'MODEL_NAME_NM',
  'UNIT_AFFECTED_NBR',
  'SYSTEM_TYPE_ETXT',
  'SYSTEM_TYPE_FTXT',
  'NOTIFICATION_TYPE_ETXT',
  'NOTIFICATION_TYPE_FTXT',
  'COMMENT_ETXT',
  'COMMENT_FTXT',
  'RECALL_DATE_DTE',
] as const;
export type VrdbColumn = (typeof VRDB_COLUMNS)[number];

/** The two extra columns the daily file (`vrdb_60days_daily.csv`) appends after the 15 above. */
export const VRDB_DAILY_COLUMNS = ['LAST_UPDATE_DATE', 'MANUFACTURER_NAME_NM'] as const;
export type VrdbDailyColumn = (typeof VRDB_DAILY_COLUMNS)[number];

/** One VRDB CSV row (one recall x make x model x model year x category), as published. */
export type VrdbRow = { readonly [K in VrdbColumn]: string } & { readonly [K in VrdbDailyColumn]?: string };

/** What the recalled thing is, from the VRDB category. */
export const PRODUCT_CLASSES = ['vehicle', 'tire', 'child-restraint', 'equipment'] as const;
export type ProductClass = (typeof PRODUCT_CLASSES)[number];

export interface Bilingual {
  readonly en: string;
  readonly fr: string;
}

export interface VrdbCategory extends Bilingual {
  readonly product_class: ProductClass;
}

/** One structured row: the per-model fields, plus the row verbatim. */
export interface StructuredVrdbRow {
  readonly recall_number: string;
  /** `YEAR`: the model year; `-9999.0` (the file's "unknown") is null. */
  readonly model_year: number | null;
  readonly make: string;
  readonly model: string;
  readonly category: VrdbCategory;
  readonly raw: VrdbRow;
}

/** The English comment split by its own labels. Each part is a trimmed, verbatim substring of `COMMENT_ETXT`. */
export interface CommentParts {
  /**
   * `labelled`: `Issue:` then `Safety Risk:` (with or without a remedy label).
   * `remedy-only`: a `Correction:` / `Corrective Action(s):` label but no Issue/Safety Risk pair.
   * `unlabelled`: no label; the whole comment is the description.
   */
  readonly format: 'labelled' | 'remedy-only' | 'unlabelled';
  /** The text before the first label used (the whole comment when unlabelled); null when empty. */
  readonly description: string | null;
  /** Text after `Issue:` up to `Safety Risk:` (labelled format only). */
  readonly issue: string | null;
  /** Text after `Safety Risk:` up to the remedy label or the end (labelled format only). */
  readonly safety_risk: string | null;
  /** Text after the first `Correction:` / `Corrective Action(s):` label, up to a following `Note:` label. */
  readonly remedy: string | null;
  /** The remedy label as printed, e.g. `Corrective Actions:` or `CORRECTION :`. */
  readonly remedy_label: string | null;
  /** Text after a `Note:` / `Additional Note:` label that follows the remedy. */
  readonly remedy_note: string | null;
}

export interface VehicleRecallModel {
  readonly make: string;
  readonly model: string;
  readonly model_year: number | null;
}

export interface StructuredVehicleRecall {
  readonly parser_version: typeof PARSER_VERSION;
  readonly source: 'TC_VRDB';
  /** `RECALL_NUMBER_NUM`: Transport Canada's recall number (`YYYYNNN`, or `YYYYNNT` for some older TC numbers). */
  readonly recall_number: string;
  /** `RECALL_DATE_DTE`, ISO date. */
  readonly recall_date: string;
  /** `MANUFACTURER_RECALL_NO_TXT`; null when blank. */
  readonly manufacturer_recall_number: string | null;
  /** `UNIT_AFFECTED_NBR` as an integer; null when blank. 0 is kept as 0 (the file uses it for "not entered"). */
  readonly units_affected: number | null;
  /** Distinct categories across the recall's rows, in first-seen order (a recall may span e.g. Bus and School Bus). */
  readonly categories: readonly VrdbCategory[];
  readonly product_classes: readonly ProductClass[];
  readonly system_type: Bilingual;
  readonly notification_type: Bilingual;
  /** Distinct makes in first-seen order. */
  readonly makes: readonly string[];
  /** Distinct (make, model, model year) in first-seen order. */
  readonly models: readonly VehicleRecallModel[];
  readonly model_year_min: number | null;
  readonly model_year_max: number | null;
  /** `COMMENT_ETXT` verbatim. */
  readonly comment_en: string;
  /** `COMMENT_FTXT` verbatim, or null where it says "Translation not available" (never synthesised). */
  readonly comment_fr: string | null;
  readonly comment: CommentParts;
  /** Daily file only: `LAST_UPDATE_DATE` (latest across rows) and `MANUFACTURER_NAME_NM` (distinct). */
  readonly last_update_date: string | null;
  readonly manufacturer_names: readonly string[];
  /** Every source row, all columns verbatim, in file order. */
  readonly rows: readonly VrdbRow[];
}
