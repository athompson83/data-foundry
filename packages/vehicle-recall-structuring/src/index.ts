/**
 * Vehicle, tire and child-seat recall listings structured into one vehicle recall shape. First source: the Transport
 * Canada Vehicle Recalls Database (rights record docs/sources/ca-tc-vehicle-recalls-database-rights-record-20261102.md,
 * AMBER on OGL-Canada attribution). Identity is the recall number; the manufacturer campaign number is kept for declared
 * links only. Make and model names only propose review links.
 */
export {
  FRENCH_NOT_AVAILABLE,
  VehicleRecallParseError,
  groupVrdbRows,
  isoDate,
  modelYear,
  recallNumber,
  splitComment,
  structureVehicleRecall,
  structureVrdbRow,
  unitsAffected,
  vrdbHeaderKind,
  vrdbRow,
} from './vrdb.js';
export { CATEGORIES, NOTIFICATION_TYPES, SYSTEM_TYPES } from './taxonomy.js';
export {
  PARSER_VERSION,
  PRODUCT_CLASSES,
  VRDB_COLUMNS,
  VRDB_DAILY_COLUMNS,
  type Bilingual,
  type CommentParts,
  type ProductClass,
  type StructuredVehicleRecall,
  type StructuredVrdbRow,
  type VehicleRecallModel,
  type VrdbCategory,
  type VrdbColumn,
  type VrdbDailyColumn,
  type VrdbRow,
} from './types.js';
