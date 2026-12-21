/**
 * Drug acquisition price tables structured into typed price records. First source: the CMS National Average Drug
 * Acquisition Cost (NADAC) weekly tables 2013 to 2026 and First Time NADAC Rates (rights record
 * docs/sources/drug-cost-cms-nadac-rights-record-20261108.md, GREEN). Identity is the 11-digit NDC; its 5-4-2 package
 * form is derived, never guessed from other layouts. Drug names only propose review links.
 */
export {
  DrugPriceParseError,
  decimal,
  explanationCodes,
  firstTimeClassification,
  firstTimeReason,
  firstTimeRow,
  nadacHeaderKind,
  nadacRow,
  ndc11,
  structureFirstTimeRow,
  structureNadacRow,
  usDate,
} from './nadac.js';
export {
  EXPLANATION_CODES,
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
