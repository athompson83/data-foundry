import { AO_CATEGORIES, type AoCategory, type StructuredAoStatement } from "./types.js";

/**
 * Fixed keyword rules for the change categories of a PMA approval-order statement, matched case-insensitively against
 * the whole statement. A statement may fall in several categories or none.
 */
const RULES: Record<AoCategory, RegExp> = {
  indication: /\bindicated\b|\bindications\b|\b(?:new|expanded|additional|diagnostic|labeled|labelled|revised|modified|narrowed) indication\b|\bindication (?:for|to)\b|\bintended use\b|\bexpan(?:d|ded|sion of) (?:the )?(?:use|patient population)/i,
  labeling: /\blabel(?:l?ing|s?)\b|\binstructions? for use\b|\bIFU\b|\bpackage inserts?\b|\b(?:patient|physician'?s?|user|operator'?s?|technical) (?:manual|guide|information)\b/i,
  trade_name: /\btrade ?names?\b|\bproprietary name\b|\brenam(?:e|ed|ing)\b|\bname change\b|\bchange (?:in|of|to) the (?:device )?name\b/i,
  design: /\b(?:re-?)?design(?:ed|s)?\b|\bcomponents?\b|\bspecifications?\b|\bmaterials?\b|\bdimensions?\b|\bresin\b/i,
  software: /\bsoftware\b|\bfirmware\b|\balgorithm\b/i,
  manufacturing_site: /\b(?:manufacturing|production|sterilization|packaging|assembly|testing|alternate|alternative|additional|new|second|existing)\s+(?:sites?|locations?|plants?)\b|\bfacilit(?:y|ies)\b|\blocated (?:at|in)\b|\brelocat(?:e|ed|ion)\b|\bmove (?:of|the)\b|\btransfer (?:of|the) (?:manufactur|production|assembly)/i,
  manufacturing_process: /\bmanufactur(?:e|ed|ing)\b(?!\s+(?:sites?|facilit(?:y|ies)|locations?|plants?)\b)|\bprocess(?:es|ing)?\b|\bproduction\b|\bassembly\b|\bcleaning\b|\bmolding\b/i,
  sterilization: /\bsteril(?:e|ization|izer|izing)\b|\bethylene oxide\b|\bEtO\b|\bEO\b|\bgamma\b|\be-?beam\b|\birradiation\b|\baeration\b/i,
  supplier: /\bsuppliers?\b|\bvendors?\b|\bsubcontractors?\b|\b(?:alternate|alternative|second|additional|new) sourc(?:e|es|ing)\b|\bcontract manufactur/i,
  packaging: /\bpackag(?:e|es|ing)\b|\bpouch(?:es)?\b|\btrays?\b|\bcartons?\b|\bblister\b|\bseal(?:ing)?\b/i,
  shelf_life: /\bshelf[- ]?life\b|\bexpiration (?:date|dating|period)\b|\bexpiry\b|\bdating\b/i,
  testing: /\btest(?:s|ing)? (?:method|procedure|specification|equipment|fixture)s?\b|\binspections?\b|\bacceptance (?:test|testing|criteria|activit)|\brelease (?:test|testing|assay|specification)|\bqualif(?:y|ied|ication)\b|\bvalidat(?:e|ed|ion)\b|\bsampling\b/i,
  post_approval_study: /\bpost[- ]?approval stud(?:y|ies)\b|\bPAS\b|\bpost[- ]?market surveillance\b|\bcondition of approval\b/i,
  distribution: /\bdistribut(?:e|ed|ion|or|ors)\b/i,
};

const INDICATION = /\bindicated (?:for|as|to|in|when|on)\b/i;
const K_NUMBER = /\b(?:K|DEN)\d{6}\b/gi;
const PMA_NUMBER = /\b[PH]\d{6}(?=\b|\/|S\d)/g;

const unique = (values: Iterable<string>): string[] => [...new Set(values)];

/** Structures one approval-order statement; the text itself is kept verbatim. */
export function structureAoStatement(text: string): StructuredAoStatement {
  const ind = INDICATION.exec(text);
  let indication: string | null = null;
  let head = text;
  if (ind) {
    // Start at the beginning of the sentence holding the clause, so "The device is indicated for ..." is kept whole.
    const before = text.slice(0, ind.index);
    const stop = Math.max(before.lastIndexOf(". "), before.lastIndexOf(": "), before.lastIndexOf(".\n"));
    const start = stop === -1 ? 0 : stop + 2;
    indication = text.slice(start).trim();
    head = text.slice(0, start);
  }
  // Categories describe the change the order approves, so they are read before the indication clause (which restates
  // the device's indications and would otherwise match design, material and testing words).
  // "Modification" is a design change unless the order is about a process ("modification to the shrink wrap process").
  const modifiedDesign = /\bmodif(?:y|ied|ies|ication|ications)\b/i.test(head) && !/\bprocess(?:es)?\b/i.test(head);
  const categories = AO_CATEGORIES.filter((c) => RULES[c].test(head) || (c === "design" && modifiedDesign));
  // "1) ... 2) ..." items; a parenthesized count such as "TWENTY-EIGHT (28)" is not an item.
  const listed = text.match(/(?:^|[\s:;])(\d{1,2})\)\s/g) ?? [];
  const numbers = listed.map((m) => Number(/(\d{1,2})\)/.exec(m)![1]));
  // A list counts only when it starts at 1) and runs in order.
  let items = 0;
  for (const n of numbers) if (n === items + 1) items = n;
  return {
    text,
    categories,
    indication,
    list_items: items >= 2 ? items : 0,
    cited_k_numbers: unique([...text.matchAll(K_NUMBER)].map((m) => m[0].toUpperCase())),
    cited_pma_numbers: unique([...text.matchAll(PMA_NUMBER)].map((m) => m[0])),
  };
}
