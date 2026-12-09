/*!
 * Copyright (c) 2026 ZombieTech LLC. All rights reserved.
 *
 * SPDX-License-Identifier: PolyForm-Strict-1.0.0
 * See LICENSE in the project root for the full terms.
 *
 * Licensing inquiries: license@zombietech.biz
 */

// ai: claude-opus-5-5 | 2026-12-08
// The popup's "Capture the first N" limit (build options.maxJobs) on a generic
// paginated job board -- the case found live on Lockheed Martin's Eightfold board,
// which suggested 190 matches across ~19 "Next jobs" pages. buildPayload trims every
// builder's output to N, and the generic paginator stops fetching pages once it has
// N, so a small limit doesn't still walk the whole board.
import { describe, expect, it, vi } from "vitest";
import { htmlResponse, loadContentScript } from "./contentHarness.js";

const URL = "https://jobs.example.com/search?q=engineer";

function card(path, title) {
  return `<div class="job-card"><a href="${path}">${title}</a><span>Remote - USA</span></div>`;
}

const PAGE_1 = `<html><body>
  ${card("/job/100-senior-engineer", "Senior Engineer")}
  ${card("/job/101-staff-engineer", "Staff Engineer")}
  <a href="/search?q=engineer&page=2" aria-label="Go to Next Page">2</a>
</body></html>`;

const PAGE_2 = `<html><body>
  ${card("/job/102-principal-engineer", "Principal Engineer")}
  <a href="/search?q=engineer&page=3" aria-label="Go to Next Page">3</a>
</body></html>`;

const PAGE_3 = `<html><body>
  ${card("/job/103-lead-engineer", "Lead Engineer")}
</body></html>`;

function pagedFetchMock() {
  return vi.fn(async (url) => {
    const target = String(url);
    if (target.includes("page=2")) return htmlResponse(PAGE_2);
    if (target.includes("page=3")) return htmlResponse(PAGE_3);
    throw new Error(`unexpected fetch: ${target}`);
  });
}

const titles = (payload) => payload.jobs.map((job) => job.job_title);

describe("build options.maxJobs on a paginated generic board", () => {
  it("takes every page when there is no limit", async () => {
    const fetchMock = pagedFetchMock();
    const page = loadContentScript({ url: URL, html: PAGE_1, fetchMock });

    const { payload } = await page.build({ maxJobs: null });

    expect(payload.jobs).toHaveLength(4);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("stops paging once it has the first N, in the site's order", async () => {
    const fetchMock = pagedFetchMock();
    const page = loadContentScript({ url: URL, html: PAGE_1, fetchMock });

    const { payload } = await page.build({ maxJobs: 3 });

    expect(titles(payload)).toEqual(["Senior Engineer", "Staff Engineer", "Principal Engineer"]);
    expect(fetchMock).toHaveBeenCalledTimes(1); // page 3 never fetched
  });

  it("trims a page that already holds more than N, without fetching further", async () => {
    const fetchMock = pagedFetchMock();
    const page = loadContentScript({ url: URL, html: PAGE_1, fetchMock });

    const { payload } = await page.build({ maxJobs: 1 });

    expect(titles(payload)).toEqual(["Senior Engineer"]);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
