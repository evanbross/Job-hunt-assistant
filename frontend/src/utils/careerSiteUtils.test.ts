/*!
 * Copyright (c) 2026 ZombieTech LLC. All rights reserved.
 *
 * SPDX-License-Identifier: PolyForm-Strict-1.0.0
 * See LICENSE in the project root for the full terms.
 *
 * Licensing inquiries: license@zombietech.biz
 */

// ai: claude-opus-5-5 | 2026-12-11
// differingSourceLabel(): the shared "does the source add anything beyond the
// employer?" rule behind JobCard's "posted via" and the career-site results
// detail's "via" line (review finding #9).
import { describe, expect, it } from "vitest";
import { differingSourceLabel } from "./careerSiteUtils.ts";

describe("differingSourceLabel", () => {
  it.each([
    [null, "Insight Partners"],
    ["Conga", null],
    ["", "Insight Partners"],
    ["Conga", "   "],
    ["---", "Insight Partners"], // nothing left once normalized
  ])("is null when either label is blank (%j, %j)", (employer, source) => {
    expect(differingSourceLabel(employer, source)).toBeNull();
  });

  it.each([
    ["Acme", "Acme"],
    ["Acme", "Acme Careers"],
    ["Acme Corporation", "ACME"],
    ["Insight Partners", "insight-partners"],
  ])("is null when the source is the employer's own name (%j via %j)", (employer, source) => {
    expect(differingSourceLabel(employer, source)).toBeNull();
  });

  it("names a portfolio board presenting another employer's posting, trimmed", () => {
    // job 9021: Insight Partners' portfolio board listing a Conga role
    expect(differingSourceLabel("Conga", "  Insight Partners ")).toBe("Insight Partners");
  });
});
