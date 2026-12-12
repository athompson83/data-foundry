/**
 * Regulatory documents structured into obligation timelines. First source: Federal Register final-rule metadata from
 * the FederalRegister.gov documents API, 1994-01 to 2026-10 (rights record
 * docs/sources/federal-register-obligations-rights-record-20261003.md, GREEN, 17 U.S.C. 105). Identity is the FR
 * document number; links to earlier documents use the printed FR citation ("89 FR 104318") or the RIN, never a title.
 */
export {
  ObligationParseError,
  frCitation,
  frDate,
  frRuleRow,
  sentences,
  structureFrRule,
} from "./federal-register.js";
export {
  ACTION_KINDS,
  DATE_ROLES,
  FR_FIELDS,
  PARSER_VERSION,
  type ActionKind,
  type DateRole,
  type DatedClause,
  type FrCfrReference,
  type FrCitation,
  type FrField,
  type FrRuleRow,
  type StructuredFrRule,
  type TimelineAction,
} from "./types.js";
