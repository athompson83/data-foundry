/**
 * Vitest workspace definition for the Data Foundry monorepo.
 *
 * Each workspace package owns its own test project so that a failing package is
 * attributable without inspecting file paths. Wave 1 ships the two contract
 * packages; later waves append their own entries here rather than creating
 * competing runner configs.
 */
export const projects = [
  'packages/canonical-schema',
  'packages/source-registry',
  'packages/api-keys',
  'packages/billing',
  'packages/access-auth',
  'packages/usage-events',
  'packages/private-canary',
  'packages/rights-engine',
  'packages/acquisition',
  'packages/extraction',
  'packages/normalization',
  'packages/canonical-store',
  'packages/provenance',
  'packages/query-model',
  'packages/recall-structuring',
  'packages/product-recall-structuring',
  'packages/equipment-model-structuring',
  'packages/vehicle-recall-structuring',
  'packages/drug-price-structuring',
  'packages/device-clearance-structuring',
  'packages/regulatory-obligation-structuring',
  'services/ingest-worker',
  'services/export-builder',
  'apps/api',
  'apps/mcp',
  'apps/mcp-worker',
  'apps/edge',
  'apps/private-canary',
  'apps/usage-consumer',
  'apps/acquisition-worker',
  'apps/ingestion-worker',
  'apps/web',
  'apps/recalls-worker',
  'verticals/hvac',
  'verticals/vehicles',
  'tooling',
  // The repo-root `tests/` tree: integration, end-to-end and contract suites
  // that span packages and therefore belong to no single one of them. Its root
  // is the repository, so the runner's `tests/**` include pattern finds it.
  '.',
] as const;

export default projects;
