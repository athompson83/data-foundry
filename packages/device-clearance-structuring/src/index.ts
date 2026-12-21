/**
 * FDA medical-device premarket decisions, structured. First source: the openFDA device 510(k), PMA and product
 * classification bulk partitions (CC0; rights record docs/sources/openfda-device-clearances-rights-record-20261004.md,
 * GREEN) and the text of 510(k) summary PDFs (acquired for extraction only, never republished). Identity is the K/DEN
 * number or the PMA number plus supplement number; the product code links a decision to its classification, and a
 * predicate K/DEN number printed in a summary links two clearances only as that number names them.
 */
export { structureAoStatement } from "./ao-statement.js";
export {
  ClassificationIndex,
  DeviceParseError,
  K510_PERSONAL_FIELDS,
  PMA_PERSONAL_FIELDS,
  deviceNumber,
  isoDate,
  pmaNumberKind,
  regulation,
  structure510k,
  structureClassification,
  structurePma,
  summaryPdfUrl,
} from "./openfda.js";
export {
  classificationRegulations,
  classifyNumbers,
  decisionLetterHeader,
  indicationsForUse,
  letterDate,
  structureSummaryText,
} from "./summary-text.js";
export {
  AO_CATEGORIES,
  DEVICE_CLASSES,
  DE_NOVO_REVIEW_TYPES,
  K510_DECISION_CODES,
  K510_REVIEW_TYPES,
  PANELS,
  PARSER_VERSION,
  PMA_DECISION_CODES,
  PMA_SUPPLEMENT_REASONS,
  PMA_SUPPLEMENT_TYPES,
  type AoCategory,
  type ClassificationResolution,
  type DecisionLetterHeader,
  type DeviceClass,
  type DeviceNumber,
  type IndicationsSource,
  type K510DecisionCode,
  type K510DecisionFamily,
  type K510ReviewType,
  type Panel,
  type PanelCode,
  type PmaDecisionCode,
  type PmaDecisionFamily,
  type PmaSupplementReason,
  type PmaSupplementType,
  type Regulation,
  type Structured510k,
  type StructuredAoStatement,
  type StructuredClassification,
  type StructuredPma,
  type StructuredSummaryText,
} from "./types.js";
