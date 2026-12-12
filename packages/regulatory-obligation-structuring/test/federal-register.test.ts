import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import {
  ObligationParseError,
  PARSER_VERSION,
  frCitation,
  frDate,
  frRuleRow,
  sentences,
  structureFrRule,
} from "../src/index.js";

// 28 Federal Register rules copied verbatim from the 2026-11-29 archive (SHA-256 2bd19b54…), keyed by document number.
const golden = JSON.parse(
  readFileSync(new URL("./fr-golden-rows.json", import.meta.url), "utf8"),
) as Record<
  string,
  { file: string; index: number; row: Record<string, unknown> }
>;
const rule = (documentNumber: string) => {
  const entry = golden[documentNumber];
  if (!entry) throw new Error(`no golden row ${documentNumber}`);
  return structureFrRule(frRuleRow(entry.row));
};
const roles = (documentNumber: string) =>
  rule(documentNumber)
    .dated_clauses.filter((c) => c.source === "dates")
    .map((c) => `${c.date}:${c.role}`);

describe("rows", () => {
  it("validates every golden row and keeps the source fields verbatim", () => {
    for (const [documentNumber, entry] of Object.entries(golden)) {
      const r = rule(documentNumber);
      expect(r.parser_version).toBe(PARSER_VERSION);
      expect(r.document_number).toBe(documentNumber);
      expect(r.raw.dates).toBe(entry.row["dates"]);
      expect(r.raw.abstract).toBe(entry.row["abstract"]);
    }
  });

  it("rejects malformed rows", () => {
    const row = { ...golden["2016-16364"]!.row };
    expect(() => frRuleRow({ ...row, publication_date: "07/12/2016" })).toThrow(
      ObligationParseError,
    );
    expect(() => frRuleRow({ ...row, document_number: "" })).toThrow(
      ObligationParseError,
    );
    expect(() => frRuleRow({ ...row, effective_on: "soon" })).toThrow(
      ObligationParseError,
    );
    expect(() => frRuleRow({ ...row, agency_names: "Coast Guard" })).toThrow(
      ObligationParseError,
    );
    expect(() => frRuleRow({ ...row, body_html_url: "x" })).toThrow(
      /unexpected field/,
    );
    expect(() => frRuleRow([])).toThrow(ObligationParseError);
  });

  it("reads identifiers: citation, CFR parts, RINs and dockets", () => {
    const r = rule("2016-16364");
    expect(r.citation).toEqual({
      volume: 81,
      page: 45022,
      text: "81 FR 45022",
    });
    expect(r.cfr_parts).toEqual(["33 CFR 165"]);
    expect(r.regulation_id_numbers).toEqual(["1625-AA00"]);
    expect(r.docket_ids).toEqual(["Docket Number USCG-2016-0462"]);
    expect(rule("2015-05184").raw.dates).toBeNull();
  });
});

describe("dates and citations", () => {
  it("parses month names and abbreviations, rejecting impossible dates", () => {
    expect(frDate("March", "9", "2021")).toBe("2021-03-09");
    expect(frDate("Sept.", "30", "2004")).toBe("2004-09-30");
    expect(frDate("February", "30", "2004")).toBeNull();
    expect(frDate("June", "31", "2010")).toBeNull();
  });

  it("parses FR citations", () => {
    expect(frCitation("89 FR 104318")).toEqual({
      volume: 89,
      page: 104318,
      text: "89 FR 104318",
    });
    expect(frCitation("89FR79429")).toBeNull();
    expect(frCitation(null)).toBeNull();
  });

  it("splits sentences, not at abbreviations or inside parentheses", () => {
    expect(
      sentences(
        "Effective March 29, 2011, Sec. 87.195 is stayed until further notice.",
      ),
    ).toHaveLength(1);
    expect(
      sentences(
        "Effective August 31, 2004. The incorporation was approved as of August 16, 2004 (69 FR 45562; July 30, 2004).",
      ),
    ).toHaveLength(2);
    expect(
      sentences(
        "Effective Date: November 7, 2005. SFAR Expiration Date: February 7, 2007. Compliance Date: February 7, 2007.",
      ),
    ).toHaveLength(3);
  });
});

describe("effective dates", () => {
  it("reads plain, FAA UTC and date-only DATES texts", () => {
    expect(rule("04-2185").effective_date).toBe("2004-04-15"); // "0901 UTC, April 15, 2004."
    expect(rule("01-23599").effective_date).toBe("2001-09-25"); // "September 25, 2001."
    expect(rule("98-3971").effective_date).toBe("1998-04-23");
    expect(rule("2021-04821").effective_date).toBe("2021-02-18"); // "took effect"
  });

  it("reads temporary rules as an effective window", () => {
    expect([
      rule("2014-20676").effective_date,
      rule("2014-20676").effective_until,
    ]).toEqual(["2014-09-06", "2014-09-14"]); // "from ... to ..."
    expect([
      rule("2012-14847").effective_date,
      rule("2012-14847").effective_until,
    ]).toEqual(["2012-06-23", "2012-07-21"]);
    expect([
      rule("2018-02752").effective_date,
      rule("2018-02752").effective_until,
    ]).toEqual(["2017-09-15", "2017-12-31"]); // "applicable from ... until"
    expect(roles("2016-16364")).toEqual([
      "2016-07-12:effective",
      "2018-12-31:effective_until",
      "2016-06-22:effective",
      "2016-07-12:effective_until",
      "2016-08-11:comment_deadline",
    ]);
  });

  it("does not take a referenced publication as the effective date", () => {
    expect(roles("04-18635")).toEqual([
      "2004-08-31:effective",
      "2004-08-16:referenced_publication",
      "2004-07-30:referenced_publication",
    ]);
    expect(rule("2025-02582").effective_date).toBeNull();
    expect(rule("01-25960").effective_date).toBeNull();
  });

  it("reads incorporation-by-reference and judicial-review dates as their own roles", () => {
    expect(roles("2026-03629")).toEqual([
      "2026-02-24:effective",
      "2026-02-24:incorporation_by_reference",
    ]);
    expect(roles("96-25650")).toContain("1996-10-21:judicial_review");
  });
});

describe("compliance dates", () => {
  it("reads labelled compliance dates and SFAR expirations", () => {
    const r = rule("05-19659");
    expect([r.effective_date, r.effective_until, r.compliance_dates]).toEqual([
      "2005-11-07",
      "2007-02-07",
      ["2007-02-07"],
    ]);
  });

  it("reads compliance dates that are extended or delayed", () => {
    expect(rule("2012-13214").compliance_dates).toEqual([
      "2012-10-01",
      "2012-12-31",
    ]);
    expect(rule("2019-04652").compliance_dates).toEqual([
      "2024-01-26",
      "2023-01-26",
      "2022-01-26",
    ]);
    expect(rule("E9-17078").compliance_dates).toEqual(["2010-09-01"]); // from the abstract; the DATES text has none
  });

  it("flags compliance dates stated elsewhere, and does not read a compliance window as a deadline", () => {
    expect(rule("05-23614").compliance_date_elsewhere).toBe(true); // "the same as in Release No. 33-8518"
    expect(rule("05-23614").compliance_dates).toEqual([]);
    expect(rule("96-25650").compliance_dates).toEqual([]);
  });
});

describe("comment deadlines", () => {
  it('reads direct-final-rule comment deadlines, before or after the word "comments"', () => {
    expect([
      rule("04-20132").comment_deadline,
      rule("04-20132").direct_final,
    ]).toEqual(["2004-10-12", true]);
    expect([
      rule("98-3971").comment_deadline,
      rule("98-3971").direct_final,
    ]).toEqual([null, false]); // confirmation, not conditional
    expect(rule("03-24371").comment_deadline).toBe("2003-11-25"); // objections and hearing requests
    expect(rule("E9-17078").comment_deadline).toBe("2009-09-03"); // petitions for reconsideration "not later than"
  });
});

describe("delay, stay and extension actions", () => {
  it("links a delay to the FR citation it amends, with from and to dates", () => {
    expect(rule("2014-19958").action).toMatchObject({
      kind: "delay",
      found_in: "dates",
      amends: [{ text: "78 FR 73928" }],
      from_date: "2014-09-01",
      to_date: "2014-12-01",
    });
    expect(rule("2011-28917").action).toMatchObject({
      kind: "extension",
      amends: [{ text: "76 FR 31874" }],
      from_date: "2011-11-30",
      to_date: "2012-06-02",
    });
    expect(rule("2025-02582").action).toMatchObject({
      kind: "delay",
      amends: [{ text: "89 FR 104318" }],
      to_date: "2025-03-20",
    });
    expect(rule("01-25960").action).toMatchObject({
      kind: "delay",
      found_in: "title",
      amends: [{ text: "66 FR 48957" }],
      to_date: "2001-12-17",
    });
  });

  it("reads a delayed date through section numbers", () => {
    expect(rule("00-2406").action).toMatchObject({
      kind: "delay",
      found_in: "dates",
      from_date: "2000-01-31",
      to_date: "2001-01-31",
    });
  });

  it("takes the last new date of an abstract that tells the history first", () => {
    expect(rule("2024-24780").action).toMatchObject({
      kind: "delay",
      found_in: "title",
      to_date: "2029-05-08",
    });
  });

  it("reads stays, indefinite stays and lifted stays", () => {
    expect(rule("2011-4007").action).toMatchObject({
      kind: "stay",
      indefinite: true,
      to_date: null,
    });
    expect(rule("98-10034").action).toMatchObject({
      kind: "stay_lifted",
      found_in: "title",
    });
  });

  it("does not read conditional or historical delay language as an action", () => {
    expect(rule("04-20132").action).toBeNull(); // "If EPA receives such comments, it will publish a timely withdrawal"
    expect(rule("99-27660").action).toBeNull(); // "not in the public interest to continue delaying their effective date"
    expect(rule("2012-14847").action).toBeNull();
  });
});
