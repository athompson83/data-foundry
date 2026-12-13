export const PARSER_VERSION = 'drug-price-structuring@1';

/** The 12 columns of every NADAC yearly table (2013 to 2026, identical headers), in file order. */
export const NADAC_COLUMNS = [
  'NDC Description',
  'NDC',
  'NADAC Per Unit',
  'Effective Date',
  'Pricing Unit',
  'Pharmacy Type Indicator',
  'OTC',
  'Explanation Code',
  'Classification for Rate Setting',
  'Corresponding Generic Drug NADAC Per Unit',
  'Corresponding Generic Drug Effective Date',
  'As of Date',
] as const;
export type NadacColumn = (typeof NADAC_COLUMNS)[number];

/** One NADAC weekly row, as published. */
export type NadacRow = { readonly [K in NadacColumn]: string };

/** The 10 columns of the First Time NADAC Rates table, in file order. */
export const FIRST_TIME_COLUMNS = [
  'Drug Product',
  'Brief Indication/Description',
  'Drug Class',
  'Package Size',
  'NCPDP Billing Unit Standard',
  'NADAC Rate',
  'Number of Active NDCs Within The RateGroup That Are On The Covered Outpatient Drug File',
  'Primary Reason Code',
  'As of Date',
  'Classification for Rate Setting',
] as const;
export type FirstTimeColumn = (typeof FIRST_TIME_COLUMNS)[number];

/** One First Time NADAC Rates row, as published. */
export type FirstTimeRow = { readonly [K in FirstTimeColumn]: string };

/** `Pricing Unit`: each, millilitre, gram. */
export const PRICING_UNITS = ['EA', 'ML', 'GM'] as const;
export type PricingUnit = (typeof PRICING_UNITS)[number];

/** `Classification for Rate Setting`: generic, brand, brand approved under an ANDA, biosimilar (brand). */
export const RATE_CLASSES = ['G', 'B', 'B-ANDA', 'B-BIO'] as const;
export type RateClass = (typeof RATE_CLASSES)[number];

export const EXPLANATION_CODE_VALUES = [1, 2, 3, 4, 5, 6] as const;
export type ExplanationCode = (typeof EXPLANATION_CODE_VALUES)[number];

/**
 * The meaning of each explanation code, quoted from the CMS NADAC Data Dictionary (data.medicaid.gov metastore
 * data-dictionary de58d5ec-4515-494e-ae3f-620200f72989, field `explanation_code`, read 2026-12-06). Code 6 is the first
 * sentence of a longer description. "Codes 7 through 10: Reserved for future use." so they are rejected.
 */
export const EXPLANATION_CODES: Readonly<Record<ExplanationCode, string>> = {
  1: 'The NADAC was calculated using information from the most recently completed pharmacy survey.',
  2: 'The average acquisition cost of the most recent survey was within ± 2%of the current NADAC; therefore, the NADAC was carried forward from the previous file.',
  3: 'The NADAC based on survey data has been adjusted to reflect changes in published pricing, or as a result of an inquiry to the help desk.',
  4: 'The NADAC was carried forward from the previous file.',
  5: 'The NADAC was calculated based on package size.',
  6: "The CMS Covered Outpatient Drug Product File drug category type of 'S/I/N' (Single Source/Innovator/Non-Innovator) has not been applied.",
};

/** An NDC in its two printed forms. */
export interface Ndc {
  /** 11 digits, as NADAC prints it. */
  readonly ndc11: string;
  /** The 5-4-2 package form of the same 11 digits, e.g. `00054-2526-25`. */
  readonly package_5_4_2: string;
  readonly labeler: string;
  readonly product: string;
  readonly package: string;
}

/** One NADAC weekly row, typed, with the row verbatim. */
export interface StructuredNadacPrice {
  readonly parser_version: typeof PARSER_VERSION;
  readonly source: 'CMS_NADAC';
  readonly ndc: Ndc;
  /** `NDC Description`, trimmed (internal spacing kept). */
  readonly description: string;
  /** `NADAC Per Unit` as an exact decimal string (never a float): leading zeros of the integer part removed, the fraction as printed. */
  readonly nadac_per_unit: string;
  readonly pricing_unit: PricingUnit;
  /** `Effective Date`, ISO. */
  readonly effective_date: string;
  /** `As of Date`, ISO: the weekly file the row was published in. */
  readonly as_of_date: string;
  /** `Pharmacy Type Indicator`: only `C/I` (chain and independent pharmacies) is in use. */
  readonly pharmacy_type: 'C/I';
  /** `OTC`: Y is true, N is false. */
  readonly otc: boolean;
  /** `Explanation Code`, split, `1.0` read as 1, in published order, no duplicates. */
  readonly explanation_codes: readonly ExplanationCode[];
  readonly rate_class: RateClass;
  /** `Corresponding Generic Drug NADAC Per Unit`, exact decimal string; null when blank. */
  readonly corresponding_generic_nadac_per_unit: string | null;
  /** `Corresponding Generic Drug Effective Date`, ISO; null when blank. */
  readonly corresponding_generic_effective_date: string | null;
  /** Every source column verbatim. */
  readonly raw: NadacRow;
}

/** `Primary Reason Code` of a first-time rate, with case variants folded to one spelling. */
export const FIRST_TIME_REASONS = [
  'First Time Enough Qualifying Observations',
  'New Drug/New Generic',
  'New on COD File',
  'New Strength or Dose Form',
  'New or Changed Package Size',
  'Rx to OTC',
] as const;
export type FirstTimeReason = (typeof FIRST_TIME_REASONS)[number];

export const FIRST_TIME_DRUG_CLASSES = ['Legend', 'OTC', 'Multiple'] as const;
export type FirstTimeDrugClass = (typeof FIRST_TIME_DRUG_CLASSES)[number];

/** One First Time NADAC Rates row, typed. */
export interface StructuredFirstTimeRate {
  readonly parser_version: typeof PARSER_VERSION;
  readonly source: 'CMS_NADAC_FIRST_TIME';
  /** `Drug Product`: the rate group's name, strength and form (there is no NDC in this table). */
  readonly drug_product: string;
  /** `Brief Indication/Description`, trimmed free text. */
  readonly brief_indication: string;
  readonly drug_class: FirstTimeDrugClass;
  /** `Package Size` as an exact decimal string; null where it says `Multiple`. */
  readonly package_size: string | null;
  readonly billing_unit: PricingUnit;
  /** `NADAC Rate`, exact decimal string. */
  readonly nadac_rate: string;
  /** `Number of Active NDCs Within The RateGroup That Are On The Covered Outpatient Drug File`. */
  readonly active_ndcs: number;
  readonly primary_reason: FirstTimeReason;
  /** `As of Date`, ISO. */
  readonly as_of_date: string;
  /** `Classification for Rate Setting`: `Brand` or `Generic` (the one truncated `Generi` is read as `Generic`). */
  readonly classification: 'Brand' | 'Generic';
  readonly raw: FirstTimeRow;
}
