import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import { classificationRegulations, letterDate, structureSummaryText } from "../src/index.js";

// Excerpts (the cited `pdftotext -layout` line ranges, verbatim) of ten 510(k) summary PDFs kept privately in the
// 2026-12-03 round archive (research/pipeline/snapshots/fda-device-510k-pma-clearances/2026-12-03/round-inputs.tar.gz).
// Only the decision-letter header, the Indications for Use enclosure and the predicate passages are kept; the PDFs
// themselves are never republished (rights record, condition 4).
const excerpts = JSON.parse(readFileSync(new URL("./summary-text-excerpts.json", import.meta.url), "utf8")) as Record<
  string,
  { pdf_sha256: string; lines: string[]; text: string }
>;
const PRODUCT_CODES: Record<string, string> = {
  K242390: "FRN",
  K261869: "MBI",
  K162800: "KWS",
  K151681: "DSI",
  K151456: "HSB",
  K181467: "CCK",
  K240966: "DZE",
  K180056: "OVE",
  K212769: "OPL",
  K202966: "LNH",
};
const summary = (k: string) => structureSummaryText(excerpts[k]!.text, k, PRODUCT_CODES[k] ?? null);

describe("decision letter", () => {
  it("reads the Re: header of every excerpt and finds the clearance's own number", () => {
    for (const k of Object.keys(excerpts)) {
      const s = summary(k);
      expect(s.own_number_found).toBe(true);
      expect(s.letter?.product_codes.length).toBeGreaterThan(0);
      expect(s.letter?.regulation_numbers.length).toBe(1);
      expect(s.product_code_found).toBe(true);
    }
  });

  it("types the header fields", () => {
    expect(summary("K242390").letter).toEqual({
      trade_device_name: "Novum IQ Syringe Pump (40800BAXUS)",
      regulation_numbers: ["880.5725"],
      regulation_name: "Infusion pump",
      regulatory_class: "Class II",
      product_codes: ["FRN"],
      dated: "2024-08-07",
      received: "2024-08-12",
    });
    // A product-code list that wraps onto the next line.
    const codes = summary("K151681").letter!.product_codes;
    expect(codes.slice(0, 3)).toEqual(["MHX", "DSI", "MLD"]);
    expect(codes).toHaveLength(39);
    expect(summary("K202966").letter?.product_codes).toEqual(["LNH", "LNI", "MOS"]);
  });

  it("parses letter dates", () => {
    expect(letterDate("August 7, 2024")).toBe("2024-08-07");
    expect(letterDate("Sept 30, 2016")).toBe("2016-09-30");
    expect(letterDate("February 30, 2024")).toBeNull();
    expect(letterDate("2024-08-07")).toBeNull();
  });
});

describe("indications for use", () => {
  it("reads the Form 3881 box", () => {
    const s = summary("K212769").indications_for_use!;
    expect(s.source).toBe("form_3881");
    expect(s.text).toMatch(/^The DYNEX SmartPLEX MMRV IgG Assay Kit is a multiplex immunoassay/);
    expect(s.text).toMatch(/or for use at point of care facilities\.$/);
    expect(summary("K202966").indications_for_use?.text).toMatch(/^The SIGNA Architect system .* may assist in diagnosis\.$/);
  });

  it("reads the older Form 3881 layout after the device name", () => {
    const s = summary("K151681").indications_for_use!;
    expect(s.source).toBe("form_3881");
    expect(s.text).toMatch(/^The monitors are indicated for use by health care professionals/);
    expect(s.text).toMatch(/restricted to neonatal patients only\.$/);
  });

  it("reads the 2025 Form 3881 without its help-text column", () => {
    expect(summary("K261869").indications_for_use).toEqual({
      source: "form_3881_2025",
      text: "The Integrity Bone Staple Fixation System is indicated for the fixation of soft tissue grafts or reinforcement meshes to bone during rotator cuff repairs.",
    });
  });

  it("falls back to the summary's own section, including split labels and letter-spaced headings", () => {
    expect(summary("K151456").indications_for_use).toEqual({
      source: "summary_section",
      text: "The Tapered Small Bone Nail Implant (SBNI) is indicated for use in fractures and osteotomies of the fibula, radius, and ulna.",
    });
    const s = summary("K180056").indications_for_use!;
    expect(s.source).toBe("summary_section");
    expect(s.text).toMatch(/^The Genesys Spine AIS-C .* six weeks of non-operative treatment\.$/);
  });

  it("finds nothing in a PDF that holds only the decision letter", () => {
    expect(summary("K242390").indications_for_use).toBeNull();
    expect(summary("K242390").predicate_numbers).toEqual([]);
  });
});

describe("predicate and reference numbers", () => {
  it("reads predicate lists and the primary predicate", () => {
    expect(summary("K180056")).toMatchObject({
      predicate_numbers: ["K152099", "K091088", "K113559", "K132582", "K141314", "K103034"],
      primary_predicate: "K152099",
    });
    expect(summary("K151456").predicate_numbers).toEqual(["K031438", "K071944", "K982953", "K854338", "K973812", "K052614"]);
    expect(summary("K261869").predicate_numbers).toEqual(["K223860"]);
  });

  it("normalizes lowercase numbers", () => {
    expect(summary("K212769").predicate_numbers).toEqual(["K091616"]);
  });

  it("reads 'marketed pursuant to' lists across a page break as predicates", () => {
    const s = summary("K151681");
    expect(s.predicate_numbers).toHaveLength(26);
    expect(s.predicate_numbers).toContain("K110474");
    expect(s.other_numbers).toEqual([]);
  });

  it("separates reference devices from predicates", () => {
    expect(summary("K202966")).toMatchObject({ predicate_numbers: ["K163331"], reference_numbers: ["K162722", "K142085"] });
    expect(summary("K240966")).toMatchObject({ predicate_numbers: ["K223814"], reference_numbers: ["K220200", "K163194", "K180536"] });
    // "(reference device)" on the number's own line beats a later listing under "PREDICATE DEVICE:".
    expect(summary("K181467")).toMatchObject({ predicate_numbers: ["K980324"], reference_numbers: ["K980327"] });
  });

  it("reads table rows labelled on the line below and keeps later prose from relabelling them", () => {
    expect(summary("K162800")).toMatchObject({
      predicate_numbers: ["K160555"],
      primary_predicate: "K160555",
      reference_numbers: ["K153602", "K160001", "K132636", "K101342"],
      other_numbers: ["K111902", "K160975", "K151293"],
    });
  });
});

describe("regulation numbers", () => {
  it("keeps device classification parts and drops general-controls boilerplate", () => {
    expect(classificationRegulations("21 CFR 880.5725; 21 CFR 820.30; 21 CFR 807.97; 21 CFR 801.20; 830.300; 868.1400")).toEqual([
      "880.5725",
      "868.1400",
    ]);
    expect(summary("K151681").regulation_numbers).toEqual(["870.1025", "880.2910"]);
  });
});
