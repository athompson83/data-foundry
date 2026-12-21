import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import {
  ClassificationIndex,
  DeviceParseError,
  PARSER_VERSION,
  deviceNumber,
  isoDate,
  pmaNumberKind,
  structure510k,
  structureAoStatement,
  structureClassification,
  structurePma,
  summaryPdfUrl,
} from "../src/index.js";

// Real records from the openFDA device 510(k), PMA and classification partitions archived on 2026-11-29
// (research/pipeline/snapshots/fda-device-510k-pma-clearances/2026-11-29/snapshot.tar.gz, SHA-256 9e98ae7e…), keyed by
// K/DEN number, PMA number/supplement and product code, each with its index in the partition. They are verbatim except
// that personal-data fields (contact, address_1, address_2, street_1, street_2) and openFDA's registration, FEI and
// K-number enrichment lists are left out, as the rights record excludes the former and the parser drops the latter.
type Entry = { label: string; index: number; record: Record<string, unknown> };
const golden = JSON.parse(readFileSync(new URL("./openfda-golden-records.json", import.meta.url), "utf8")) as {
  k510: Record<string, Entry>;
  pma: Record<string, Entry>;
  classification: Record<string, Entry>;
};
const index = new ClassificationIndex(Object.values(golden.classification).map((e) => structureClassification(e.record)));
const k510 = (k: string) => structure510k(golden.k510[k]!.record, index);
const pma = (id: string) => structurePma(golden.pma[id]!.record, index);
const cls = (code: string) => structureClassification(golden.classification[code]!.record);

describe("identifiers", () => {
  it("parses K and DEN numbers with their fiscal year", () => {
    expect(deviceNumber("K150140")).toEqual({ prefix: "K", year: 2015, sequence: "0140" });
    expect(deviceNumber("K761206")).toEqual({ prefix: "K", year: 1976, sequence: "1206" });
    expect(deviceNumber("DEN070014")).toEqual({ prefix: "DEN", year: 2007, sequence: "0014" });
    expect(deviceNumber("k212769")?.prefix).toBe("K");
    expect(deviceNumber("K15014")).toBeNull();
    expect(deviceNumber("P010041")).toBeNull();
  });

  it("parses PMA numbers: PMA, HDE and transitional", () => {
    expect(pmaNumberKind("P010041")).toBe("pma");
    expect(pmaNumberKind("H990014")).toBe("hde");
    expect(pmaNumberKind("N16837")).toBe("transitional");
    expect(pmaNumberKind("N9876")).toBe("transitional");
    expect(pmaNumberKind("P01004")).toBeNull();
  });

  it("derives the summary PDF location only for K numbers from 2002", () => {
    expect(summaryPdfUrl("K141237")).toBe("https://www.accessdata.fda.gov/cdrh_docs/pdf14/K141237.pdf");
    expect(summaryPdfUrl("K022221")).toBe("https://www.accessdata.fda.gov/cdrh_docs/pdf2/K022221.pdf");
    expect(summaryPdfUrl("K991642")).toBeNull();
    expect(summaryPdfUrl("DEN210033")).toBeNull();
  });

  it("accepts only calendar dates", () => {
    expect(isoDate("2024-02-29", "t")).toBe("2024-02-29");
    expect(() => isoDate("2023-02-29", "t")).toThrow(DeviceParseError);
    expect(() => isoDate("02/29/2024", "t")).toThrow(DeviceParseError);
  });
});

describe("classification", () => {
  it("validates every golden classification row", () => {
    for (const [code, e] of Object.entries(golden.classification)) {
      const c = structureClassification(e.record);
      expect(c.parser_version).toBe(PARSER_VERSION);
      expect(c.product_code).toBe(code);
    }
  });

  it("types class, regulation, specialty, panel and flags", () => {
    expect(cls("DYE")).toMatchObject({
      device_class: "3",
      regulation: { number: "870.3925", part: 870, citation: "21 CFR 870.3925" },
      medical_specialty: { code: "CV", name: "Cardiovascular" },
      review_panel: { code: "CV", name: "Cardiovascular" },
      implant: true,
      submission_type_id: "2",
    });
    expect(cls("KGN").device_class).toBe("unclassified");
    expect(cls("KGN").regulation).toBeNull();
    expect(cls("NAZ").device_class).toBe("hde");
    expect(cls("QHR").regulation?.citation).toBe("21 CFR 660.20");
    expect(cls("REW")).toMatchObject({ device_class: "not_classified", review_panel: null, implant: null, third_party_review_eligible: null });
  });

  it("rejects malformed rows and duplicate codes", () => {
    const row = golden.classification["DYE"]!.record;
    expect(() => structureClassification({ ...row, device_class: "4" })).toThrow(/device_class/);
    expect(() => structureClassification({ ...row, product_code: "dye" })).toThrow(DeviceParseError);
    expect(() => structureClassification({ ...row, regulation_number: "870" })).toThrow(/regulation/);
    expect(() => structureClassification({ ...row, medical_specialty_description: "Cardiology" })).toThrow(/panel/);
    expect(() => structureClassification({ ...row, extra: "x" })).toThrow(/unexpected field/);
    expect(() => new ClassificationIndex([cls("DYE"), cls("DYE")])).toThrow(/duplicate/);
  });
});

describe("510(k) and De Novo", () => {
  it("validates every golden record, keeps source fields verbatim and drops personal data", () => {
    for (const [k, e] of Object.entries(golden.k510)) {
      const r = k510(k);
      expect(r.k_number).toBe(k);
      expect(r.raw["device_name"]).toBe(e.record["device_name"]);
      expect(r.raw).not.toHaveProperty("contact");
      expect(r.raw).not.toHaveProperty("address_1");
    }
    const withContact = { ...golden.k510["K150140"]!.record, contact: "A Person", address_1: "1 Street" };
    const r = structure510k(withContact, index);
    expect(r.personal_fields_dropped).toEqual(["contact", "address_1"]);
    expect(JSON.stringify(r)).not.toContain("A Person");
  });

  it("structures a traditional clearance with a summary and resolves its product code", () => {
    expect(k510("K150140")).toMatchObject({
      submission: "510k",
      review_type: "traditional",
      decision: { code: "SESE", family: "substantially_equivalent", qualifier: "Substantially Equivalent" },
      decision_date: "2015-06-05",
      date_received: "2015-01-22",
      review_days: 134,
      product_code: "GEX",
      classification: { device_class: "2", regulation: { number: "878.4810" }, medical_specialty: { code: "SU" } },
      advisory_committee: { code: "SU", name: "General, Plastic Surgery" },
      summary_type: "summary",
      summary_pdf_url: "https://www.accessdata.fda.gov/cdrh_docs/pdf15/K150140.pdf",
      third_party_review: false,
      expedited_review: false,
    });
  });

  it("reads the review pathway", () => {
    expect(k510("K210883").review_type).toBe("special");
    expect(k510("K991642").review_type).toBe("abbreviated");
    expect(k510("K221349").review_type).toBe("dual_track");
    expect(k510("DEN210033")).toMatchObject({ submission: "de_novo", review_type: "de_novo_direct", decision: { code: "DENG", family: "de_novo_granted", qualifier: null } });
    expect(k510("DEN070014")).toMatchObject({ review_type: "de_novo_post_nse", review_days: 1380 });
  });

  it("keeps openFDA's own decision descriptions and leaves 'Unknown' unqualified", () => {
    expect(k510("K940235").decision).toEqual({ code: "SN", family: "substantially_equivalent", qualifier: "Substantially Equivalent for Some Indications" });
    expect(k510("K984535").decision.qualifier).toBe("Substantially Equivalent - Subject to Tracking Reg.");
    expect(k510("K022221").decision).toEqual({ code: "SESK", family: "substantially_equivalent", qualifier: null });
  });

  it("reads the flags and the statement or summary", () => {
    expect(k510("K190242").third_party_review).toBe(true);
    expect(k510("K032587").expedited_review).toBe(true);
    expect(k510("K914574")).toMatchObject({ summary_type: "statement", summary_pdf_url: null });
    expect(k510("K761206")).toMatchObject({ summary_type: null, review_days: 6, classification: { device_class: "1" } });
  });

  it("handles missing, unresolved and unclassified product codes", () => {
    expect(k510("K760072")).toMatchObject({ product_code: null, classification: null, advisory_committee: null });
    expect(k510("K851276")).toMatchObject({ product_code: "LDQ", classification: null });
    expect(k510("K192346").classification).toMatchObject({ device_class: "unclassified", regulation: null });
    expect(k510("K192346").openfda_device_class).toBe("U");
  });

  it("agrees with openFDA's own enrichment of the record", () => {
    for (const k of Object.keys(golden.k510)) {
      const r = k510(k);
      if (r.classification?.regulation && r.openfda_regulation_number) expect(r.classification.regulation.number).toBe(r.openfda_regulation_number);
    }
  });

  it("flags a number whose year differs from the received year", () => {
    expect(k510("K230036")).toMatchObject({ number_year_matches_received: false, date_received: "2022-12-27" });
    expect(k510("K150140").number_year_matches_received).toBe(true);
  });

  it("rejects malformed records", () => {
    const row = golden.k510["K150140"]!.record;
    expect(() => structure510k({ ...row, k_number: "K15014" }, index)).toThrow(DeviceParseError);
    expect(() => structure510k({ ...row, clearance_type: "Direct" }, index)).toThrow(/does not belong/);
    expect(() => structure510k({ ...row, decision_code: "DENG" }, index)).toThrow(/does not belong/);
    expect(() => structure510k({ ...row, decision_code: "SEXX" }, index)).toThrow(/unknown decision_code/);
    expect(() => structure510k({ ...row, decision_date: "2015-01-01" }, index)).toThrow(/before/);
    expect(() => structure510k({ ...row, third_party_flag: "maybe" }, index)).toThrow(/third_party_flag/);
    expect(() => structure510k({ ...row, advisory_committee_description: "Surgery" }, index)).toThrow(/panel/);
    expect(() => structure510k({ ...row, applicant_phone: "1" }, index)).toThrow(/unexpected field/);
    expect(() => structure510k("K150140", index)).toThrow(DeviceParseError);
  });
});

describe("PMA", () => {
  it("validates every golden record and drops street addresses", () => {
    for (const [id, e] of Object.entries(golden.pma)) {
      const r = pma(id);
      expect(`${r.pma_number}/${r.supplement_number ?? ""}`).toBe(id);
      expect(r.raw["ao_statement"]).toBe(e.record["ao_statement"]);
      expect(r.raw).not.toHaveProperty("street_1");
    }
  });

  it("separates originals from supplements", () => {
    expect(pma("P230038/")).toMatchObject({ record_id: "P230038", is_supplement: false, supplement_number: null, supplement_type: null, decision: { family: "approved" } });
    expect(pma("P010041/S040")).toMatchObject({
      record_id: "P010041/S040",
      is_supplement: true,
      supplement_sequence: 40,
      supplement_type: "normal_180_day",
      supplement_reason: "design_change",
      classification: { device_class: "3", regulation: { number: "870.3925" } },
    });
    expect(pma("N16837/")).toMatchObject({ application_kind: "transitional", approval_order: null });
  });

  it("normalizes supplement types, reasons and decisions", () => {
    expect(pma("P990071/S057")).toMatchObject({ supplement_type: "thirty_day_notice", supplement_reason: "process_change", decision: { code: "OK30", family: "thirty_day_notice" } });
    expect(pma("P000046/S027")).toMatchObject({ supplement_type: "real_time", supplement_reason: "labeling_change" });
    expect(pma("P060008/S034")).toMatchObject({ supplement_type: "normal_180_day_no_user_fee", supplement_reason: "location_change" });
    expect(pma("P190014/S005").supplement_type).toBe("special_immediate");
    expect(pma("P840062/S063").supplement_type).toBe("thirty_day_notice_135_day_review");
    expect(pma("P120010/S046").supplement_type).toBe("panel_track");
    expect(pma("P830033/").decision).toEqual({ code: "APWD", family: "other" });
    expect(pma("P800055/S002")).toMatchObject({ supplement_type: null, supplement_reason: null, approval_order: null });
  });

  it("keeps the docket and Federal Register notice date", () => {
    expect(pma("P160012/")).toMatchObject({ docket_number: "17M-6983", fed_reg_notice_date: "2018-03-20" });
  });

  it("reads change categories from the approval order", () => {
    expect(pma("P990071/S057").approval_order?.categories).toEqual(["manufacturing_site", "sterilization"]);
    expect(pma("P000046/S027").approval_order?.categories).toEqual(["shelf_life"]);
    // "manufacturing site" is a site, not a process change.
    expect(pma("P060008/S034").approval_order?.categories).toEqual(["manufacturing_site"]);
    expect(pma("P190014/S005").approval_order?.categories).toEqual(["software"]);
    expect(pma("P840062/S063").approval_order?.categories).toEqual(["manufacturing_site", "manufacturing_process", "sterilization"]);
    expect(pma("P170019/S052").approval_order?.categories).toEqual(["indication"]);
    expect(pma("P010041/S040").approval_order?.categories).toEqual(["design"]);
    expect(pma("P060017/S003").approval_order).toMatchObject({ categories: ["design", "manufacturing_site"], list_items: 3 });
  });

  it("does not read categories from the indication clause of an original approval", () => {
    const ao = pma("P230038/").approval_order!;
    expect(ao.categories).toEqual([]);
    expect(ao.indication).toMatch(/^This device is indicated for use in percutaneous closure of femoral arterial access sites/);
    expect(pma("P160012/").approval_order?.indication).toMatch(/^The LIFEPAK CR Plus and LIFEPAK EXPRESS {2}defibrillators are indicated/);
  });

  it("does not count parenthesized numbers as list items", () => {
    expect(pma("P040046/S013").approval_order?.list_items).toBe(0);
  });

  it("extracts cited 510(k) and PMA numbers", () => {
    expect(pma("P100025/").approval_order?.cited_k_numbers).toEqual(["K014225"]);
    expect(pma("P170019/S052").approval_order?.cited_pma_numbers).toEqual(["P170019", "P190032"]);
    expect(structureAoStatement("Approval for the change cleared under k123456 and P990001/S002.")).toMatchObject({
      cited_k_numbers: ["K123456"],
      cited_pma_numbers: ["P990001"],
    });
  });

  it("rejects malformed records", () => {
    const row = golden.pma["P010041/S040"]!.record;
    expect(() => structurePma({ ...row, pma_number: "X010041" }, index)).toThrow(DeviceParseError);
    expect(() => structurePma({ ...row, supplement_number: "40" }, index)).toThrow(/supplement_number/);
    expect(() => structurePma({ ...row, supplement_type: "Fast Track" }, index)).toThrow(/supplement_type/);
    expect(() => structurePma({ ...row, supplement_reason: "Something" }, index)).toThrow(/supplement_reason/);
    expect(() => structurePma({ ...row, decision_code: "NOPE" }, index)).toThrow(/decision_code/);
    expect(() => structurePma({ ...row, fed_reg_notice_date: "2013-02-30" }, index)).toThrow(/calendar/);
  });
});
