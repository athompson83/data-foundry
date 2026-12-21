import {
  PARSER_VERSION,
  type DecisionLetterHeader,
  type IndicationsSource,
  type StructuredSummaryText,
} from "./types.js";

/** A K-number or De Novo number as printed (`K150140`, `K 150140`, `k150140`, `DEN170073`). */
const NUMBER = /\b(K|DEN)\s?(\d{6})\b/gi;

const MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"];

/** `August 7, 2024` (or `Aug 7, 2024`) as YYYY-MM-DD; null when it is not a calendar date. */
export function letterDate(value: string): string | null {
  const m = /^([A-Za-z]{3,9})\.?\s+(\d{1,2}),\s*(\d{4})$/.exec(value.trim());
  if (!m) return null;
  const month = MONTHS.findIndex((name) => name.startsWith(m[1]!.toLowerCase()) && m[1]!.length >= 3) + 1;
  if (month === 0) return null;
  const iso = `${m[3]}-${String(month).padStart(2, "0")}-${m[2]!.padStart(2, "0")}`;
  const d = new Date(`${iso}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === iso ? iso : null;
}

const collapse = (s: string): string => s.replace(/\s+/g, " ").trim();

function numbersIn(line: string): string[] {
  return [...line.matchAll(NUMBER)].map((m) => `${m[1]!.toUpperCase()}${m[2]}`);
}

/* ------------------------------------------------------------------ decision letter */

const LETTER_LABELS: Record<string, keyof DecisionLetterHeader | "skip"> = {
  "trade/device name": "trade_device_name",
  "trade name": "trade_device_name",
  "device name": "trade_device_name",
  "regulation number": "regulation_numbers",
  "regulation numbers": "regulation_numbers",
  "regulation name": "regulation_name",
  "regulatory class": "regulatory_class",
  "product code": "product_codes",
  "product codes": "product_codes",
  dated: "dated",
  received: "received",
};

/** The "Re: K…" block of the FDA decision letter, up to "Dear". */
export function decisionLetterHeader(lines: readonly string[]): DecisionLetterHeader | null {
  const start = lines.findIndex((l) => /^\s*Re:\s*(?:K|DEN)\s?\d{6}\b/i.test(l));
  if (start === -1) return null;
  const values = new Map<string, string>();
  let current: string | null = null;
  for (let i = start + 1; i < Math.min(lines.length, start + 30); i += 1) {
    const line = lines[i]!;
    if (/^\s*Dear\b/.test(line)) break;
    if (line.trim() === "") {
      current = null;
      continue;
    }
    const m = /^\s*([A-Za-z/ ]+?)\s*:\s*(.*)$/.exec(line);
    const field = m ? LETTER_LABELS[m[1]!.toLowerCase()] : undefined;
    if (m && field) {
      current = field;
      values.set(field, collapse(`${values.get(field) ?? ""} ${m[2]}`));
    } else if (current) {
      values.set(current, collapse(`${values.get(current)} ${line}`));
    }
  }
  if (values.size === 0) return null;
  const v = (k: string) => values.get(k) ?? null;
  return {
    trade_device_name: v("trade_device_name"),
    regulation_numbers: [...new Set((v("regulation_numbers") ?? "").match(/\b8\d\d\.\d{2,4}\b/g) ?? [])],
    regulation_name: v("regulation_name"),
    regulatory_class: v("regulatory_class"),
    product_codes: [...new Set((v("product_codes") ?? "").match(/\b[A-Z]{3}\b/g) ?? [])],
    dated: v("dated") === null ? null : letterDate(v("dated")!),
    received: v("received") === null ? null : letterDate(v("received")!),
  };
}

/* ------------------------------------------------------------------ indications for use */

const FORM_STOP = /^\s*(?:Continued on next page|Type of Use|Prescription Use|Over-The-Counter|CONTINUE ON A SEPARATE PAGE|PLEASE DO NOT WRITE BELOW|FOR FDA USE ONLY|This section applies only|FORM FDA 3881|PSC Publishing)/i;

function block(lines: readonly string[], from: number, stop: RegExp, max = 60): string[] {
  const out: string[] = [];
  for (let i = from; i < Math.min(lines.length, from + max); i += 1) {
    if (stop.test(lines[i]!)) break;
    out.push(lines[i]!);
  }
  return out;
}

/** Indications text from the FDA Form 3881 enclosure (both layouts) or, failing that, the summary's own section. */
export function indicationsForUse(lines: readonly string[]): { text: string; source: IndicationsSource } | null {
  // Form 3881 up to 2025: "Indications for Use (Describe)" then the text, then "Type of Use".
  const form = lines.findIndex((l) => /Indications for Use \(Describe\)/i.test(l));
  if (form !== -1) {
    const inline = lines[form]!.replace(/^.*Indications for Use \(Describe\)/i, "");
    // Some applicants repeat the label inside the box ("Indications for Use : The device ...").
    const text = collapse([inline, ...block(lines, form + 1, FORM_STOP)].join(" ")).replace(/^Indications? for Use\s*:\s*/i, "");
    if (text.length >= 20) return { text, source: "form_3881" };
  }
  // The older Form 3881 layout: a bare "Indications for Use" title, "510(k) Number (if known)", "Device Name:", then the
  // text up to "Prescription Use".
  const title = lines.findIndex(
    (l, i) => /^\s*Indications for Use\s*$/i.test(l) && lines.slice(i + 1, i + 8).some((n) => /510\(k\) Number \(if known\)/i.test(n)),
  );
  if (title !== -1) {
    let i = lines.findIndex((l, j) => j > title && j < title + 12 && /^\s*Device Name/i.test(l));
    if (i !== -1) {
      i += 1;
      while (i < lines.length && lines[i]!.trim() !== "") i += 1; // the device name may wrap
      const text = collapse(block(lines, i, FORM_STOP).join(" "));
      if (text.length >= 20) return { text, source: "form_3881" };
    }
  }
  // Form 3881 from 2025: "Please provide your Indications for Use below." with a help-text column on the right.
  const form25 = lines.findIndex((l) => /Please provide your Indications for Use below/i.test(l));
  if (form25 !== -1) {
    const body = block(lines, form25 + 1, /Please select the types? of uses/i).map((l) =>
      l.replace(/\s{6,}\S{1,4}\s*$/, "").replace(/\s+[.?]$/, ""),
    );
    const text = collapse(body.filter((l) => !/^\s*\S{1,4}\s*$/.test(l)).join(" "));
    if (text.length >= 20) return { text, source: "form_3881_2025" };
  }
  // The summary's own heading: "Indications for Use:", "5. INDICATIONS FOR USE", "Indications for Use Statement".
  const heading =
    /^\s*(?:(?:\d+(?:\.\d+)*[.)]?|[IVX]+[.)]|[A-Z][.)])\s+)?(?:Intended Use\s*\/\s*)?I\s?ndications?\s+for\s+Use(?:\s+Statement)?(?:\s*\/\s*Intended Use)?(?:\s*[:\-–]\s*|\s{2,}|\s*$)(.*)$/i;
  for (let i = 0; i < lines.length; i += 1) {
    // A two-column label split over two lines: "Indications for   The device is ..." / "Use:              ...".
    const split = /^(\s*Indications? for\s{2,})(\S.*)$/i.exec(lines[i]!);
    if (split && /^\s*Use:?\s{2,}\S/i.test(lines[i + 1] ?? "")) {
      const column = split[1]!.length;
      const out = [split[2]!];
      for (let j = i + 1; j < Math.min(lines.length, i + 40); j += 1) {
        const l = lines[j]!;
        if (l.trim() === "" || (j > i + 1 && l.slice(0, column).trim() !== "")) break;
        out.push(l.slice(column));
      }
      const text = collapse(out.join(" "));
      if (text.length >= 20) return { text, source: "summary_section" };
    }
    const m = heading.exec(lines[i]!);
    if (!m) continue;
    const rest = m[1] ?? "";
    // A comparison-table row ("Indications for Use   Indicated for ...   Same") is not the section.
    if (/\S\s{4,}\S/.test(rest)) continue;
    const out: string[] = [rest];
    let blanks = 0;
    for (let j = i + 1; j < Math.min(lines.length, i + 40); j += 1) {
      const l = lines[j]!;
      if (l.trim() === "") {
        blanks += 1;
        if (blanks >= 2 && out.join("").trim() !== "") break;
        continue;
      }
      if (/^\s*(?:\d+(?:\.\d+)*[.)]|[IVX]+\.)\s+[A-Z]/.test(l) && out.join("").trim() !== "") break;
      if (/^[A-Z][\w /()&,-]{2,60}:\s*(?:\S.*)?$/.test(l) && out.join("").trim() !== "" && blanks > 0) break;
      if (/^\s*(?:K|DEN)\d{6}\b.{0,40}$/i.test(l.trim()) || /\bPage\s+\d+\s+of\s+\d+\b/i.test(l)) continue;
      if (/\S\s{8,}\S/.test(l.trim())) break; // a table starts
      if (blanks > 0 && out.join("").trim() !== "" && /^[A-Z][A-Z /&()-]{3,60}$/.test(l.trim())) break; // an all-caps heading
      blanks = 0;
      out.push(l);
    }
    const text = collapse(out.join(" "));
    if (text.length >= 20) return { text, source: "summary_section" };
  }
  return null;
}

/* ------------------------------------------------------------------ predicates */

/** Words that put a printed number in a predicate context ("marketed pursuant to" introduces the cleared predecessors). */
const PREDICATE = /predicate|marketed pursuant to/i;
const REFERENCE = /\breference\b/i;
const WINDOW = 8;

type Cue = "predicate" | "reference" | "both" | null;
const cue = (line: string): Cue => {
  const p = PREDICATE.test(line);
  const r = REFERENCE.test(line);
  return p && r ? "both" : p ? "predicate" : r ? "reference" : null;
};
/** A short label line without a number of its own, such as "(Reference)" or "(PRIMARY)" under a table row. */
const labelLine = (line: string | undefined): boolean =>
  line !== undefined && line.trim().length > 0 && line.trim().length <= 40 && numbersIn(line).length === 0;

/**
 * Classifies every K/DEN number the text prints (other than its own) from the words around each printing:
 *
 * - explicit: the number's own line, or a short label line just above or below it, says "predicate" or "reference"
 *   ("reference predicate" counts as reference);
 * - context: otherwise the nearest line within eight lines above that says either word decides (a heading naming
 *   both, "Predicate and Reference Devices", reads as predicate), then a table header just below that says
 *   "predicate", then the context of the nearest numbered line above (a long table or list keeps its heading).
 *
 * The first printing that gets a class decides the number's class: summaries identify their predicate and reference
 * devices before they discuss them, and later prose ("... and the reference devices") or comparison tables whose
 * header names both kinds would otherwise mislabel them.
 */
export function classifyNumbers(
  lines: readonly string[],
  own: string,
): { predicates: string[]; primary: string | null; references: string[]; others: string[] } {
  const seen: string[] = [];
  const decided = new Map<string, "predicate" | "reference">();
  let primary: string | null = null;
  let lastNumbered = -Infinity;
  let lastContext: "predicate" | "reference" | null = null;

  const explicit = (i: number): "predicate" | "reference" | null => {
    const line = lines[i]!;
    if (/reference\s+predicate/i.test(line)) return "reference";
    const c = cue(line);
    if (c === "reference") return "reference";
    if (c === "predicate" || c === "both") return "predicate";
    for (const j of [i + 1, i - 1]) {
      if (!labelLine(lines[j])) continue;
      const l = cue(lines[j]!);
      if (l === "reference") return "reference";
      if (l === "predicate") return "predicate";
    }
    return null;
  };
  const context = (i: number): "predicate" | "reference" | null => {
    for (let j = i - 1; j >= Math.max(0, i - WINDOW); j -= 1) {
      const c = cue(lines[j]!);
      if (c === "both" || c === "predicate") return "predicate";
      if (c === "reference") return "reference";
    }
    if (cue(lines[i + 1] ?? "") === "predicate") return "predicate";
    if (i - lastNumbered <= WINDOW) return lastContext;
    return null;
  };

  lines.forEach((line, i) => {
    const numbers = numbersIn(line).filter((n) => n !== own);
    if (numbers.length === 0) return;
    const e = explicit(i);
    const c = e ?? context(i);
    for (const n of numbers) {
      if (!seen.includes(n)) seen.push(n);
      if (c !== null && !decided.has(n)) decided.set(n, c);
      // "Primary" on the number's line, the line above or the two below, unless the number's own line says secondary,
      // additional or reference.
      const near = [lines[i - 1] ?? "", line, lines[i + 1] ?? "", lines[i + 2] ?? ""].join(" ");
      if (primary === null && c === "predicate" && /\bprimary\b/i.test(near) && !/secondary|additional|reference/i.test(line))
        primary = n;
    }
    lastNumbered = i;
    lastContext = c;
  });

  const kind = (n: string): "predicate" | "reference" | "other" => decided.get(n) ?? "other";
  const predicates = seen.filter((n) => kind(n) === "predicate");
  return {
    predicates,
    primary: primary !== null && predicates.includes(primary) ? primary : null,
    references: seen.filter((n) => kind(n) === "reference"),
    others: seen.filter((n) => kind(n) === "other"),
  };
}

/** 21 CFR device classification regulations live in parts 862 to 892; general-controls cites (801, 803, 807, 820, 830) are boilerplate. */
export function classificationRegulations(text: string): string[] {
  const out = new Set<string>();
  for (const m of text.matchAll(/\b(8\d\d)\.(\d{2,4})\b/g)) {
    const part = Number(m[1]);
    if (part >= 862 && part <= 892 && part % 2 === 0) out.add(`${m[1]}.${m[2]}`);
  }
  return [...out];
}

/**
 * Structures the text of one 510(k) summary PDF (as `pdftotext -layout` prints it) for the clearance `kNumber`.
 * `productCode` is the record's own product code, looked for in the letter header and the text.
 */
export function structureSummaryText(text: string, kNumber: string, productCode: string | null): StructuredSummaryText {
  const lines = text.replace(/\f/g, "\n").split(/\r?\n/);
  const own = kNumber.toUpperCase();
  const letter = decisionLetterHeader(lines);
  const numbers = classifyNumbers(lines, own);
  return {
    parser_version: PARSER_VERSION,
    k_number: own,
    own_number_found: lines.some((l) => numbersIn(l).includes(own)),
    letter,
    indications_for_use: indicationsForUse(lines),
    predicate_numbers: numbers.predicates,
    primary_predicate: numbers.primary,
    reference_numbers: numbers.references,
    other_numbers: numbers.others,
    regulation_numbers: classificationRegulations(text),
    product_code_found:
      productCode === null
        ? null
        : (letter?.product_codes.includes(productCode) ?? false) || new RegExp(`\\b${productCode}\\b`).test(text),
  };
}
