/*!
 * Copyright (c) 2026 ZombieTech LLC. All rights reserved.
 *
 * SPDX-License-Identifier: PolyForm-Strict-1.0.0
 * See LICENSE in the project root for the full terms.
 *
 * Licensing inquiries: license@zombietech.biz
 */

// ai: claude-opus-5-5 | 2026-12-08
// selectCompanyHistoryRows(): which rows the Company History dialog shows, including
// duplicate_of_id chains that cross company-name variants.
import { describe, expect, it, vi } from "vitest";
import { applicationRowUpdateBody, selectCompanyHistoryRows } from "./sheetUtils.ts";
import type { ApplicationHistoryRow } from "../types/jobs.ts";

function row(id: number, companyNormalized: string, duplicateOfId: number | null = null): ApplicationHistoryRow {
  return {
    id,
    company: companyNormalized,
    company_normalized: companyNormalized,
    job_queue_status: duplicateOfId ? "skipped" : "new",
    source: "",
    date: "",
    title: "Senior Software Engineer",
    url: "",
    notes: "",
    stages: [],
    duplicate_of_id: duplicateOfId,
    skip_reason: duplicateOfId ? "duplicate" : null,
  };
}

function fetcherFor(rows: ApplicationHistoryRow[]) {
  const byId = new Map(rows.map((r) => [r.id, r]));
  return vi.fn(async (id: number) => byId.get(id) ?? null);
}

const ids = (rows: ApplicationHistoryRow[]) => rows.map((r) => r.id).sort((a, b) => (a ?? 0) - (b ?? 0));

describe("selectCompanyHistoryRows", () => {
  it("follows a duplicate chain that sits under another company-name variant (job 9538)", async () => {
    // 9538 "ASG Technologies" -> 8702 "ASG" -> 8460 "ASG" -> 8455 "ASG"
    const fetchRow = fetcherFor([row(8702, "asg", 8460), row(8460, "asg", 8455), row(8455, "asg")]);
    const result = await selectCompanyHistoryRows(
      "asgtechnologies",
      [row(9538, "asgtechnologies", 8702)],
      new Set([8702]),
      fetchRow,
    );
    expect(ids(result)).toEqual([8455, 8460, 8702, 9538]);
  });

  it("still drops a stale cross-company duplicate link (job 5606 -> 5555)", async () => {
    const fetchRow = fetcherFor([row(5555, "gametime")]);
    const result = await selectCompanyHistoryRows(
      "penninteractive",
      [row(5600, "penninteractive"), row(5606, "penninteractive", 5555)],
      new Set(),
      fetchRow,
    );
    expect(ids(result)).toEqual([5600, 5606]);
  });

  it("includes a sibling row's duplicate target missing from the company query (job 5505/5776)", async () => {
    const fetchRow = fetcherFor([row(5500, "acme")]);
    const result = await selectCompanyHistoryRows(
      "acme",
      [row(5505, "acme"), row(5776, "acme", 5500)],
      new Set(),
      fetchRow,
    );
    expect(ids(result)).toEqual([5500, 5505, 5776]);
  });

  it("keeps the opened job's own duplicate hint even when its company differs", async () => {
    const fetchRow = fetcherFor([row(20, "othername")]);
    const result = await selectCompanyHistoryRows("acme", [row(10, "acme", 20)], new Set([20]), fetchRow);
    expect(ids(result)).toEqual([10, 20]);
  });

  it("drops non-matching company-query rows and stops on a duplicate cycle", async () => {
    const fetchRow = fetcherFor([row(2, "acme", 1)]);
    const result = await selectCompanyHistoryRows(
      "acme",
      [row(1, "acme", 2), row(99, "unrelated")],
      new Set(),
      fetchRow,
    );
    expect(ids(result)).toEqual([1, 2]);
    expect(fetchRow).toHaveBeenCalledTimes(1);
  });

  it("skips a reference whose fetch fails", async () => {
    const fetchRow = fetcherFor([]);
    const result = await selectCompanyHistoryRows("acme", [row(1, "acme", 404)], new Set(), fetchRow);
    expect(ids(result)).toEqual([1]);
  });
});

// ai: claude-opus-5-5 | 2026-12-10
// applicationRowUpdateBody(): the Edit Row form's PUT body. found_date goes only when
// the user changed it; sending it back unchanged would replace a real capture time
// with noon UTC of that day on every save.
describe("applicationRowUpdateBody", () => {
  const form = {
    company: "Acme",
    job_title: "Engineer",
    source: "LinkedIn",
    url: "https://example.com/jobs/1",
    notes: "Recruiter called back",
    found_date: "2026-12-01",
  };

  it("leaves found_date out when it is unchanged", () => {
    expect(applicationRowUpdateBody(form, "2026-12-01")).toEqual({
      company: "Acme",
      job_title: "Engineer",
      source: "LinkedIn",
      url: "https://example.com/jobs/1",
      notes: "Recruiter called back",
    });
  });

  it("sends found_date when the user changed it", () => {
    expect(applicationRowUpdateBody({ ...form, found_date: "2026-11-28" }, "2026-12-01").found_date).toBe("2026-11-28");
  });

  it("never sends a cleared found date", () => {
    expect(applicationRowUpdateBody({ ...form, found_date: "" }, "2026-12-01")).not.toHaveProperty("found_date");
  });

  it("never carries a status", () => {
    expect(applicationRowUpdateBody(form, "2026-12-01")).not.toHaveProperty("status");
  });
});
