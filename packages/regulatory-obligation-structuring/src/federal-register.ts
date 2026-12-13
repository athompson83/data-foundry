import {
  FR_FIELDS,
  PARSER_VERSION,
  type ActionKind,
  type DateRole,
  type DatedClause,
  type FrCfrReference,
  type FrCitation,
  type FrRuleRow,
  type StructuredFrRule,
  type TimelineAction,
} from "./types.js";

export class ObligationParseError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ObligationParseError";
  }
}

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;
const FR_DOC_NUMBER = /^[A-Z0-9][A-Za-z0-9-]*$/;

const str = (
  row: Record<string, unknown>,
  key: string,
  nullable: boolean,
): string | null => {
  const value = row[key];
  if (value === null || value === undefined) {
    if (nullable) return null;
    throw new ObligationParseError(`${key} is required`);
  }
  if (typeof value !== "string")
    throw new ObligationParseError(`${key} must be a string`);
  if (!nullable && value.trim() === "")
    throw new ObligationParseError(`${key} is empty`);
  return value === "" ? null : value;
};

const strings = (row: Record<string, unknown>, key: string): string[] => {
  const value = row[key];
  if (value === null || value === undefined) return [];
  if (!Array.isArray(value) || value.some((item) => typeof item !== "string"))
    throw new ObligationParseError(`${key} must be a list of strings`);
  return value as string[];
};

/** Validates one documents-API result and returns it typed. Throws ObligationParseError on a malformed row. */
export function frRuleRow(value: unknown): FrRuleRow {
  if (typeof value !== "object" || value === null || Array.isArray(value))
    throw new ObligationParseError("row must be an object");
  const row = value as Record<string, unknown>;
  for (const key of Object.keys(row))
    if (!(FR_FIELDS as readonly string[]).includes(key))
      throw new ObligationParseError(`unexpected field ${key}`);
  const documentNumber = str(row, "document_number", false)!;
  if (!FR_DOC_NUMBER.test(documentNumber))
    throw new ObligationParseError(
      `document_number ${documentNumber} is not a Federal Register document number`,
    );
  const publicationDate = str(row, "publication_date", false)!;
  if (!ISO_DATE.test(publicationDate))
    throw new ObligationParseError(
      `publication_date ${publicationDate} is not YYYY-MM-DD`,
    );
  const effectiveOn = str(row, "effective_on", true);
  if (effectiveOn !== null && !ISO_DATE.test(effectiveOn))
    throw new ObligationParseError(
      `effective_on ${effectiveOn} is not YYYY-MM-DD`,
    );
  const refs = row["cfr_references"] ?? [];
  if (!Array.isArray(refs))
    throw new ObligationParseError("cfr_references must be a list");
  const cfr: FrCfrReference[] = refs.map((ref: unknown) => {
    if (typeof ref !== "object" || ref === null)
      throw new ObligationParseError("cfr_references entry must be an object");
    const r = ref as Record<string, unknown>;
    const title =
      r["title"] === null || r["title"] === undefined
        ? null
        : Number(r["title"]);
    if (title !== null && !Number.isInteger(title))
      throw new ObligationParseError(
        `cfr title ${String(r["title"])} is not an integer`,
      );
    const part =
      r["part"] === null || r["part"] === undefined ? null : String(r["part"]);
    const chapter =
      r["chapter"] === null || r["chapter"] === undefined
        ? null
        : String(r["chapter"]);
    const citationUrl =
      typeof r["citation_url"] === "string" ? r["citation_url"] : null;
    return { title, part, chapter, citation_url: citationUrl };
  });
  return {
    document_number: documentNumber,
    title: str(row, "title", false)!,
    publication_date: publicationDate,
    type: str(row, "type", false)!,
    agency_names: strings(row, "agency_names"),
    cfr_references: cfr,
    effective_on: effectiveOn,
    dates: str(row, "dates", true),
    citation: str(row, "citation", true),
    html_url: str(row, "html_url", false)!,
    docket_ids: strings(row, "docket_ids"),
    regulation_id_numbers: strings(row, "regulation_id_numbers"),
    correction_of: str(row, "correction_of", true),
    abstract: str(row, "abstract", true),
    full_text_xml_url: str(row, "full_text_xml_url", true),
  };
}

const MONTHS: Record<string, number> = {
  jan: 1,
  feb: 2,
  mar: 3,
  apr: 4,
  may: 5,
  jun: 6,
  jul: 7,
  aug: 8,
  sep: 9,
  oct: 10,
  nov: 11,
  dec: 12,
};
const DATE =
  /\b(January|February|March|April|May|June|July|August|September|October|November|December|Jan\.|Feb\.|Mar\.|Apr\.|Jun\.|Jul\.|Aug\.|Sept\.|Sep\.|Oct\.|Nov\.|Dec\.)\s+(\d{1,2}),?\s+(\d{4})\b/g;

/** "March 9, 2021" (or "Sept. 9 2021") to "2021-03-09"; null when it is not a calendar date. */
export function frDate(
  month: string,
  day: string,
  year: string,
): string | null {
  const m = MONTHS[month.slice(0, 3).toLowerCase()];
  const d = Number(day);
  const y = Number(year);
  if (!m || y < 1900 || y > 2200) return null;
  const date = new Date(Date.UTC(y, m - 1, d));
  if (date.getUTCMonth() !== m - 1 || date.getUTCDate() !== d) return null;
  return `${y}-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
}

/** "89 FR 104318" (with or without a period) to a citation; null otherwise. */
export function frCitation(text: string | null): FrCitation | null {
  if (!text) return null;
  const m = /^(\d{1,3}) FR (\d{1,6})$/.exec(text.trim());
  return m
    ? {
        volume: Number(m[1]),
        page: Number(m[2]),
        text: `${Number(m[1])} FR ${Number(m[2])}`,
      }
    : null;
}

const ABBREVIATIONS = new Set([
  "u.s",
  "no",
  "nos",
  "jan",
  "feb",
  "mar",
  "apr",
  "jun",
  "jul",
  "aug",
  "sep",
  "sept",
  "oct",
  "nov",
  "dec",
  "e.g",
  "i.e",
  "a.m",
  "p.m",
  "sec",
  "secs",
  "st",
  "inc",
  "co",
  "corp",
  "dr",
  "mr",
  "ms",
  "mrs",
  "pub",
  "l",
  "stat",
  "u.s.c",
  "vol",
  "fig",
  "approx",
  "v",
  "et al",
]);

/** Splits text into sentences at ". " or "; " before a capital or "(", not after a known abbreviation. */
export function sentences(text: string | null): string[] {
  if (!text) return [];
  const out: string[] = [];
  let start = 0;
  const boundary = /[.;]\s+(?=[A-Z(])/g;
  for (let m = boundary.exec(text); m; m = boundary.exec(text)) {
    const before = text.slice(start, m.index);
    const word = /([A-Za-z.]+)$/.exec(before)?.[1]?.toLowerCase() ?? "";
    const open =
      (text.slice(start, m.index).match(/\(/g) ?? []).length -
      (text.slice(start, m.index).match(/\)/g) ?? []).length;
    if (open > 0) continue;
    if (
      text[m.index] === "." &&
      (ABBREVIATIONS.has(word) ||
        /^[a-z]$/i.test(word) ||
        /\.[a-z]$/i.test(word))
    )
      continue;
    out.push(text.slice(start, m.index + 1).trim());
    start = m.index + m[0].length;
  }
  const tail = text.slice(start).trim();
  if (tail) out.push(tail);
  return out;
}

const CONDITIONAL = /^\s*(If|In the event|Should)\b/;
const ACTION_WORD =
  /\b(delay(s|ed|ing)?|postpon\w*|stay(s|ed|ing)?|extend(s|ed|ing)?|extension|defer(s|red|ring)?|suspend(s|ed|ing)?|lift(s|ed|ing)?)\b/i;
const ACTION_TITLE =
  /\b(delay|postponement|stay|suspension|extension|deferral)s?\s+of\s+(the\s+)?(certain\s+)?([a-z-]+\s+){0,3}(effective|compliance|applicability|implementation)/i;
const ACTION_TITLE_START =
  /^(partial\s+|temporary\s+|administrative\s+|further\s+|second\s+|third\s+)*(delay|postponement|stay)\b/i;
const ACTION_TEXT = [
  /(effective|compliance|applicability|implementation)\s+dates?\b(?:[^.;]|\.(?=\d)){0,160}?\b(is|are|has been|have been|was|were|will be|is being|are being)\s+(further\s+|hereby\s+|temporarily\s+)?(delayed|postponed|stayed|extended|deferred|suspended)/i,
  /(?<!continue\s|continued\s|continuing\s|to\s)\b(delays?|delaying|postpones?|postponing|stays?|staying|extends?|extending|defers?|deferring)\s+(the\s+)?([a-z-]+\s+){0,3}(effective|compliance|applicability|implementation)\s+dates?/i,
  /\b(is|are)\s+(hereby\s+)?stayed\b/i,
];
const LIFT =
  /\blift(s|ed|ing)?\s+(of\s+)?(the\s+)?([a-z-]+\s+){0,2}stay\b|\bstay\b[^.;]{0,80}\b(is|are|was|has been)\s+(lifted|removed|terminated)/i;
const DIRECT_FINAL =
  /\bunless\b[^.;]{0,160}\b(adverse|critical|significant)\b[^.;]{0,60}\bcomment/i;
const COMPLIANCE_WORD = /complian\w*|\bcomply\b/i;
const INDEFINITE = /until further notice|\bindefinitely\b/i;
const FR_CITE = /\b(\d{1,3}) FR (\d{1,6})\b/g;

type Keyword =
  | "comment"
  | "compliance"
  | "until"
  | "effective"
  | "ibr"
  | "judicial";
const KEYWORDS: [Keyword, RegExp][] = [
  [
    "comment",
    /\b(comments?|objections?|hearings?|petitions?|requests?|received|postmarked|submit\w*|accepted)\b/gi,
  ],
  [
    "compliance",
    /\b(complian\w*|comply|required|must|mandatory|no later than|not later than)\b/gi,
  ],
  ["until", /\b(through|until|thru|expir\w*|terminat\w*|ends?)\b/gi],
  [
    "effective",
    /\b(effective|effectiveness|applicable|applicability|as of|beginning|starting|begins|(took|take|takes|went into|go into|goes into) effect|enforced|enforcement|in effect)\b/gi,
  ],
  [
    "ibr",
    /\b(incorporat\w+ by reference|approved by the Director of the Federal Register)\b/gi,
  ],
  ["judicial", /\bjudicial review\b/gi],
];

/** The keyword whose last occurrence in the text is nearest its end, with its position. */
function lastKeyword(text: string): { keyword: Keyword; at: number } | null {
  let best: { keyword: Keyword; at: number } | null = null;
  for (const [keyword, pattern] of KEYWORDS) {
    pattern.lastIndex = 0;
    for (let m = pattern.exec(text); m; m = pattern.exec(text))
      if (!best || m.index >= best.at) best = { keyword, at: m.index };
  }
  return best;
}

const has = (keyword: Keyword, text: string): boolean => {
  const pattern = KEYWORDS.find(([k]) => k === keyword)![1];
  pattern.lastIndex = 0;
  return pattern.test(text);
};

function roleOf(
  segment: string,
  before: string,
  after: string,
  sentence: string,
  isAction: boolean,
  priorRoles: DateRole[],
): DateRole {
  if (
    /^\s*,?\s*(effective|compliance|applicability|implementation)\s+dates?\b/i.test(
      after,
    )
  )
    return "referenced_date";
  if (
    /^\s*[,(]?\s*(at\s+)?\d{1,3} FR \d/.test(after) ||
    /\b(published|issued|signed|dated)\b[^,;]{0,40}$/i.test(segment) ||
    /\(\s*$/.test(segment)
  )
    return "referenced_publication";
  if (/\b\d{1,3} FR \d{1,6}\s*[;,]?\s*$/.test(segment))
    return "referenced_publication";
  if (
    /^\s*,?\s*(final|interim final|interim|direct final|proposed|temporary)?\s*(final\s+)?rule\b/i.test(
      after,
    )
  )
    return "referenced_publication";
  if (
    /\b(delayed|postponed|extended|deferred|stayed|suspended)\b[^.;]{0,30}\b(to|until|till|through)\b[^,;]{0,40}$/i.test(
      segment,
    )
  )
    return "new_date";
  if (
    /\b(unless|within|by)\b[^.;]{0,20}$/i.test(segment) &&
    /^[^.;]{0,40}\bcomments?\b/i.test(after)
  )
    return "comment_deadline";
  if (
    priorRoles[priorRoles.length - 1] === "effective" &&
    /^[^.;]{0,40}\b(to|through|until|thru)\b[^.;]{0,30}$/i.test(segment) &&
    !has("comment", segment) &&
    !has("compliance", segment) &&
    !isAction
  )
    return "effective_until";
  if (isAction) {
    if (
      /\b(effective|compliance|applicability|implementation)\s+dates?\s+(of|for)\s*$/i.test(
        segment,
      )
    )
      return "referenced_date";
    if (
      /\b(to|until|till|through)\b[^,;]{0,40}$/i.test(segment) ||
      /\bnew\s+(effective|compliance|applicability)?\s*date\b[^,;]{0,20}$/i.test(
        segment,
      )
    )
      return "new_date";
    if (/\bfrom\b[^,;]{0,30}$/i.test(segment)) return "referenced_date";
  }
  if (has("judicial", sentence)) return "judicial_review";
  const inSegment = lastKeyword(segment);
  const near = inSegment ?? lastKeyword(before);
  if (!near) {
    // A DATES text that is only a date ("May 18, 1998." or "0901 UTC, April 15, 2004.") states the effective date.
    const rest = sentence
      .replace(DATE, "")
      .replace(
        /\b\d{3,4}\s*(UTC|a\.m\.|p\.m\.)?|\b(UTC|e\.?s\.?t|eastern time)\b/gi,
        "",
      )
      .replace(/[\s.,:;()-]/g, "");
    return rest === "" ? "effective" : "other";
  }
  switch (near.keyword) {
    case "comment":
      return COMPLIANCE_WORD.test(segment) && !/\bcomments?\b/i.test(segment)
        ? "compliance"
        : "comment_deadline";
    case "compliance":
      return has("comment", segment) && !COMPLIANCE_WORD.test(segment)
        ? "comment_deadline"
        : "compliance";
    case "until": {
      const head = (inSegment ? segment : before).slice(0, near.at);
      if (has("comment", head) && !/\bfrom\b/i.test(segment))
        return "comment_deadline";
      if (
        has("compliance", head) &&
        !priorRoles.includes("effective") &&
        !/\bfrom\b/i.test(segment)
      )
        return "compliance";
      return "effective_until";
    }
    case "effective":
      if (COMPLIANCE_WORD.test(segment) && !/\beffective\b/i.test(segment))
        return "compliance";
      return has("ibr", sentence) ? "incorporation_by_reference" : "effective";
    case "ibr":
      return "incorporation_by_reference";
    case "judicial":
      return "judicial_review";
  }
}

interface SentenceReading {
  clauses: DatedClause[];
  unparsed: string[];
}

function readSentence(
  sentence: string,
  source: "dates" | "abstract",
): SentenceReading {
  const clauses: DatedClause[] = [];
  const unparsed: string[] = [];
  if (CONDITIONAL.test(sentence)) return { clauses, unparsed };
  const isAction =
    ACTION_WORD.test(sentence) && ACTION_TEXT.some((p) => p.test(sentence));
  let previousEnd = 0;
  const roles: DateRole[] = [];
  for (const m of sentence.matchAll(DATE)) {
    const date = frDate(m[1]!, m[2]!, m[3]!);
    const start = m.index!;
    const segment = sentence.slice(previousEnd, start);
    previousEnd = start + m[0].length;
    if (!date) {
      unparsed.push(m[0]);
      continue;
    }
    const role = roleOf(
      segment,
      sentence.slice(0, start),
      sentence.slice(previousEnd, previousEnd + 40),
      sentence,
      isAction,
      roles,
    );
    roles.push(role);
    clauses.push({ date, role, source, sentence, verbatim: m[0] });
  }
  return { clauses, unparsed };
}

function detectAction(
  title: string,
  dateSentences: string[],
  abstractSentences: string[],
): {
  kind: ActionKind;
  found_in: "title" | "dates" | "abstract";
  evidence: string;
} | null {
  const kindOf = (text: string): ActionKind => {
    if (LIFT.test(text)) return "stay_lifted";
    const word = /delay|postpon|stay|extend|extension|defer|suspend|suspension/i
      .exec(text)![0]
      .toLowerCase();
    return (
      {
        delay: "delay",
        postpon: "postponement",
        stay: "stay",
        extend: "extension",
        extension: "extension",
        defer: "deferral",
        suspend: "suspension",
        suspension: "suspension",
      } as const
    )[word as "delay"];
  };
  if (
    ACTION_TITLE.test(title) ||
    ACTION_TITLE_START.test(title) ||
    LIFT.test(title)
  )
    return { kind: kindOf(title), found_in: "title", evidence: title };
  for (const [found_in, list] of [
    ["dates", dateSentences],
    ["abstract", abstractSentences],
  ] as const) {
    for (const s of list) {
      if (CONDITIONAL.test(s)) continue;
      if (LIFT.test(s) || ACTION_TEXT.some((p) => p.test(s)))
        return { kind: kindOf(s), found_in, evidence: s };
    }
  }
  return null;
}

const unique = <T>(items: T[]): T[] => [...new Set(items)];

/** Structures one validated Federal Register rule into its obligation timeline. Deterministic; never throws on a validated row. */
export function structureFrRule(row: FrRuleRow): StructuredFrRule {
  const dateSentences = sentences(row.dates);
  const abstractSentences = sentences(row.abstract);
  const fromDates = dateSentences.map((s) => readSentence(s, "dates"));
  const fromAbstract = abstractSentences.map((s) =>
    readSentence(s, "abstract"),
  );
  const datesClauses = fromDates.flatMap((r) => r.clauses);
  const abstractClauses = fromAbstract.flatMap((r) => r.clauses);
  const pick = (clauses: DatedClause[], role: DateRole) =>
    clauses.filter((c) => c.role === role).map((c) => c.date);

  const effective = pick(datesClauses, "effective")[0] ?? null;
  const untilAfter = datesClauses.find(
    (c) =>
      c.role === "effective_until" &&
      (effective === null || c.date >= effective),
  );
  const complianceOf = (clauses: DatedClause[]) =>
    unique(
      clauses
        .filter(
          (c) =>
            c.role === "compliance" ||
            (c.role === "new_date" &&
              /complian\w*|\bcomply\b/i.test(c.sentence)),
        )
        .map((c) => c.date),
    );
  let compliance = complianceOf(datesClauses);
  if (compliance.length === 0) compliance = complianceOf(abstractClauses);
  const complianceSentence = (s: string) =>
    /complian\w*|\bcomply\b/i.test(s) && !/\bin compliance with\b/i.test(s);
  const complianceElsewhere =
    compliance.length === 0 &&
    dateSentences.some(
      (s) => complianceSentence(s) && [...s.matchAll(DATE)].length === 0,
    );

  const found = detectAction(row.title, dateSentences, abstractSentences);
  let action: TimelineAction | null = null;
  if (found) {
    const text = `${row.dates ?? ""} ${row.abstract ?? ""}`;
    const amends = unique(
      [...text.matchAll(FR_CITE)].map(
        (m) => `${Number(m[1])} FR ${Number(m[2])}`,
      ),
    )
      .filter((c) => c !== frCitation(row.citation)?.text)
      .map((c) => frCitation(c)!);
    action = {
      kind: found.kind,
      found_in: found.found_in,
      evidence: found.evidence,
      amends,
      from_date:
        (
          datesClauses.find((c) => c.role === "referenced_date") ??
          abstractClauses.find((c) => c.role === "referenced_date")
        )?.date ?? null,
      // The DATES text states the new date first; an abstract tells the history first and the new date last.
      to_date:
        (
          datesClauses.find((c) => c.role === "new_date") ??
          abstractClauses.filter((c) => c.role === "new_date").pop()
        )?.date ?? null,
      indefinite: INDEFINITE.test(text),
    };
  }
  const cfrParts = unique(
    row.cfr_references
      .filter((r) => r.title !== null && r.part !== null)
      .map((r) => `${r.title} CFR ${r.part}`),
  );
  return {
    parser_version: PARSER_VERSION,
    document_number: row.document_number,
    publication_date: row.publication_date,
    citation: frCitation(row.citation),
    title: row.title,
    agencies: row.agency_names,
    cfr_parts: cfrParts,
    regulation_id_numbers: row.regulation_id_numbers,
    docket_ids: row.docket_ids,
    correction_of: row.correction_of,
    effective_on: row.effective_on,
    effective_date: effective,
    effective_until: untilAfter?.date ?? null,
    compliance_dates: compliance,
    compliance_date_elsewhere: complianceElsewhere,
    comment_deadline: pick(datesClauses, "comment_deadline")[0] ?? null,
    direct_final:
      DIRECT_FINAL.test(row.dates ?? "") ||
      DIRECT_FINAL.test(row.abstract ?? ""),
    action,
    dated_clauses: [...datesClauses, ...abstractClauses],
    unparsed_dates: [...fromDates, ...fromAbstract].flatMap((r) => r.unparsed),
    raw: row,
  };
}
