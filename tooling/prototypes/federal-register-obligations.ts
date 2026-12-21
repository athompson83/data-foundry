/**
 * PROTOTYPED runner for federal-register-obligations: structures every Federal Register final rule in the 394 monthly
 * documents-API files (1994-01 to 2026-10) archived by the "Archive source snapshot" workflow on 2026-11-29
 * (research/pipeline/snapshots/federal-register-obligations/2026-11-29/snapshot.tar.gz), and writes per-field coverage.
 *
 *   pnpm exec tsx tooling/prototypes/federal-register-obligations.ts <extracted federal-register-obligations/ directory> [coverage-fields.json] [--sample=30]
 *
 * `--sample=N` prints N rules drawn (mulberry32, seed 20261212) from all rules in file order (1994-01 first), each with
 * its raw DATES text and the structured timeline: the hand-check sample in
 * docs/sources/pipeline/prototypes/federal-register-obligations/handcheck.json.
 */
import { readFileSync, readdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

import {
  frRuleRow,
  structureFrRule,
  type StructuredFrRule,
} from "@data-foundry/regulatory-obligation-structuring";

const sampleFlag = process.argv.slice(2).find((a) => a.startsWith("--sample="));
const sampleSize = sampleFlag
  ? Number(sampleFlag.slice("--sample=".length))
  : 0;
const args = process.argv.slice(2).filter((a) => !a.startsWith("--"));
const dir = args[0];
const output = args[1];
if (!dir)
  throw new Error(
    "usage: federal-register-obligations.ts <federal-register-obligations directory> [coverage-fields.json] [--sample=30]",
  );

const files = readdirSync(dir)
  .filter((name) => /^fr-rules-\d{4}-\d{2}\.json$/.test(name))
  .sort();
if (files.length !== 394)
  throw new Error(`expected 394 monthly files, found ${files.length}`);

const hits: Record<string, number> = {};
const hit = (name: string, test: boolean) => {
  hits[name] = (hits[name] ?? 0) + (test ? 1 : 0);
};
const tally = (table: Record<string, number>, key: string) => {
  table[key] = (table[key] ?? 0) + 1;
};
const roles: Record<string, number> = {};
const actionKinds: Record<string, number> = {};
const perYear: Record<string, number> = {};
const structured: StructuredFrRule[] = [];
let errors = 0;
let rows = 0;
let emptyMonths = 0;

for (const name of files) {
  const doc = JSON.parse(readFileSync(join(dir, name), "utf8")) as {
    count: number;
    results?: unknown[];
  };
  const results = doc.results ?? [];
  if (results.length !== doc.count)
    throw new Error(
      `${name}: count ${doc.count} but ${results.length} results`,
    );
  if (results.length === 0) emptyMonths += 1;
  results.forEach((value, i) => {
    rows += 1;
    try {
      structured.push(structureFrRule(frRuleRow(value)));
    } catch (error) {
      errors += 1;
      if (errors <= 20)
        console.error(`${name} result ${i}:`, (error as Error).message);
    }
  });
}

const citations = new Map<string, string[]>();
for (const r of structured)
  if (r.citation)
    citations.set(r.citation.text, [
      ...(citations.get(r.citation.text) ?? []),
      r.document_number,
    ]);
let amendsTotal = 0;
let amendsResolved = 0;
let amendsAmbiguous = 0;

for (const r of structured) {
  tally(perYear, r.publication_date.slice(0, 4));
  const raw = r.raw;
  hit("document_number", true);
  hit("citation", r.citation !== null);
  hit(
    "citation_verbatim",
    r.citation !== null && r.citation.text === raw.citation,
  );
  hit("agencies", r.agencies.length > 0);
  hit("cfr_parts", r.cfr_parts.length > 0);
  hit("regulation_id_numbers", r.regulation_id_numbers.length > 0);
  hit("docket_ids", r.docket_ids.length > 0);
  hit("correction_of", r.correction_of !== null);
  hit("dates_text", raw.dates !== null);
  hit("abstract", raw.abstract !== null);
  hit("effective_on", r.effective_on !== null);
  hit("effective_date", r.effective_date !== null);
  hit(
    "effective_date_and_effective_on",
    r.effective_date !== null && r.effective_on !== null,
  );
  hit(
    "effective_date_equals_effective_on",
    r.effective_date !== null && r.effective_date === r.effective_on,
  );
  hit(
    "effective_date_without_effective_on",
    r.effective_date !== null && r.effective_on === null,
  );
  hit("effective_until", r.effective_until !== null);
  hit("compliance_dates", r.compliance_dates.length > 0);
  hit(
    "compliance_date_after_effective_date",
    r.effective_date !== null &&
      r.compliance_dates.some((d) => d > r.effective_date!),
  );
  hit("compliance_date_elsewhere", r.compliance_date_elsewhere);
  hit("comment_deadline", r.comment_deadline !== null);
  hit("direct_final", r.direct_final);
  hit("action", r.action !== null);
  hit("action_amends_fr_citation", (r.action?.amends.length ?? 0) > 0);
  hit("action_to_date", r.action?.to_date != null);
  hit("action_from_date", r.action?.from_date != null);
  hit("action_indefinite", r.action?.indefinite === true);
  hit("dated_clauses", r.dated_clauses.length > 0);
  hit("unparsed_dates", r.unparsed_dates.length > 0);
  for (const c of r.dated_clauses) tally(roles, `${c.source}:${c.role}`);
  if (r.action) {
    tally(actionKinds, r.action.kind);
    for (const a of r.action.amends) {
      amendsTotal += 1;
      const found = citations.get(a.text);
      if (found) amendsResolved += 1;
      if (found && found.length > 1) amendsAmbiguous += 1;
    }
  }
}

const n = structured.length;
const fields = Object.fromEntries(
  Object.entries(hits).map(([k, v]) => [k, { hits: v, of: rows }]),
);
fields["action_amends_resolves_to_archived_rule_citation"] = {
  hits: amendsResolved,
  of: Math.max(amendsTotal, 1),
};
const pubs = structured.map((r) => r.publication_date).sort();
const summary = {
  files: files.length,
  months_with_no_rules: emptyMonths,
  rules: rows,
  structured: n,
  errors,
  distinct_document_numbers: new Set(structured.map((r) => r.document_number))
    .size,
  publication_dates: [pubs[0], pubs[pubs.length - 1]],
  rules_per_year: perYear,
  date_roles: Object.fromEntries(Object.entries(roles).sort()),
  action_kinds: actionKinds,
  action_amends: {
    citations: amendsTotal,
    resolve_to_archived_rule: amendsResolved,
    resolve_to_more_than_one_rule: amendsAmbiguous,
  },
};
console.log(JSON.stringify(summary, null, 1));
if (output) writeFileSync(output, `${JSON.stringify(fields, null, 2)}\n`);

if (sampleSize > 0) {
  // mulberry32, seed 20261212.
  let state = 20261212;
  const rand = () => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  const picked = new Set<number>();
  while (picked.size < sampleSize) picked.add(Math.floor(rand() * n));
  const sample = [...picked].map((i) => {
    const r = structured[i]!;
    return {
      index: i,
      document_number: r.document_number,
      publication_date: r.publication_date,
      citation: r.citation?.text ?? null,
      title: r.title,
      effective_on: r.effective_on,
      dates: r.raw.dates,
      structured: {
        effective_date: r.effective_date,
        effective_until: r.effective_until,
        compliance_dates: r.compliance_dates,
        compliance_date_elsewhere: r.compliance_date_elsewhere,
        comment_deadline: r.comment_deadline,
        direct_final: r.direct_final,
        action: r.action && {
          kind: r.action.kind,
          found_in: r.action.found_in,
          amends: r.action.amends.map((a) => a.text),
          from_date: r.action.from_date,
          to_date: r.action.to_date,
        },
        cfr_parts: r.cfr_parts,
        roles: r.dated_clauses
          .filter((c) => c.source === "dates")
          .map((c) => `${c.date}:${c.role}`),
      },
    };
  });
  console.log(JSON.stringify(sample, null, 1));
}
