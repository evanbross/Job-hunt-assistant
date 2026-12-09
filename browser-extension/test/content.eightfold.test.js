/*!
 * Copyright (c) 2026 ZombieTech LLC. All rights reserved.
 *
 * SPDX-License-Identifier: PolyForm-Strict-1.0.0
 * See LICENSE in the project root for the full terms.
 *
 * Licensing inquiries: license@zombietech.biz
 */

// ai: claude-opus-5-5 | 2026-12-08
// Eightfold career-site search pages (found live on lockheedmartin.eightfold.ai,
// 190 "matches"): captured through the page's own /api/pcsx/search and
// /api/pcsx/position_details endpoints instead of clicking "Next jobs", which
// replaces the list in place and left the tab on the last page. Response shapes
// below mirror the live answers.
import { describe, expect, it, vi } from "vitest";
import { htmlResponse, loadContentScript } from "./contentHarness.js";

const PAGE_URL =
  "https://lockheedmartin.eightfold.ai/careers?domain=lockheedmartin.com&start=0&location=Mebane%2C+NC%2C+US" +
  "&pid=1000&sort_by=match&filter_distance=160&filter_include_remote=1";

const PAGE_HTML = `<html><head><title>Careers at Lockheed Martin | Lockheed Martin</title></head><body>
  <a href="/careers/job/1000?domain=lockheedmartin.com">Full Stack Engineer 0</a>
  <a href="/careers/job/1001?domain=lockheedmartin.com">Full Stack Engineer 1</a>
  <button aria-label="Next jobs">Next</button>
</body></html>`;

function position(id) {
  return {
    id,
    displayJobId: `J${id}`,
    name: `Full Stack Engineer ${id - 1000}`,
    locations: ["Virtual Three, MI"],
    workLocationOption: "remote",
    department: "Software",
  };
}

function eightfoldFetchMock({ total = 25, failDetailsFor = [] } = {}) {
  return vi.fn(async (url) => {
    const u = new URL(String(url));
    if (u.pathname === "/api/pcsx/search") {
      const start = Number(u.searchParams.get("start"));
      const ids = [];
      for (let id = 1000 + start; id < 1000 + Math.min(start + 10, total); id++) ids.push(id);
      return htmlResponse(JSON.stringify({ status: 200, data: { count: total, positions: ids.map(position) } }));
    }
    if (u.pathname === "/api/pcsx/position_details") {
      const id = Number(u.searchParams.get("position_id"));
      if (failDetailsFor.includes(id)) return htmlResponse("", { ok: false, status: 500 });
      return htmlResponse(JSON.stringify({
        status: 200,
        data: {
          ...position(id),
          jobDescription: `<p>Basic Qualifications for job ${id}</p>`,
          publicUrl: `https://lockheedmartin.eightfold.ai/careers/job/${id}`,
        },
      }));
    }
    throw new Error(`unexpected fetch: ${u}`);
  });
}

const searchStarts = (fetchMock) =>
  fetchMock.mock.calls
    .map(([url]) => new URL(String(url)))
    .filter((u) => u.pathname === "/api/pcsx/search")
    .map((u) => u.searchParams.get("start"));

describe("Eightfold search page", () => {
  it("reports the search API's total without clicking Next", async () => {
    const page = loadContentScript({ url: PAGE_URL, html: PAGE_HTML, fetchMock: eightfoldFetchMock({ total: 190 }) });
    let nextClicked = false;
    page.window.document.querySelector('[aria-label="Next jobs"]').addEventListener("click", () => { nextClicked = true; });

    const result = await page.detectPage();

    expect(result).toMatchObject({
      site: "Lockheed Martin",
      type: "eightfoldSplit",
      jobCount: 190,
      captureModes: ["list", "detail"],
    });
    expect(nextClicked).toBe(false);
  });

  it("sends the page's own filters to the search API, minus the selected job", async () => {
    const fetchMock = eightfoldFetchMock();
    const page = loadContentScript({ url: PAGE_URL, html: PAGE_HTML, fetchMock });

    await page.detectPage();

    const searchUrl = new URL(String(fetchMock.mock.calls[0][0]));
    expect(searchUrl.searchParams.get("domain")).toBe("lockheedmartin.com");
    expect(searchUrl.searchParams.get("sort_by")).toBe("match");
    expect(searchUrl.searchParams.get("filter_distance")).toBe("160");
    expect(searchUrl.searchParams.has("pid")).toBe(false);
  });

  it("lists only the search pages needed for the first N jobs, in order, with full descriptions", async () => {
    const fetchMock = eightfoldFetchMock({ total: 25 });
    const page = loadContentScript({ url: PAGE_URL, html: PAGE_HTML, fetchMock });

    const { payload, warning } = await page.build({ captureMode: "list", maxJobs: 12 });

    expect(payload.jobs.map((job) => job.job_title)).toEqual(
      Array.from({ length: 12 }, (_, i) => `Full Stack Engineer ${i}`)
    );
    // detectPage's one call, then pages 0 and 10 -- never page 20
    expect(searchStarts(fetchMock)).toEqual(["0", "0", "10"]);
    expect(payload.jobs[0]).toMatchObject({
      url: "https://lockheedmartin.eightfold.ai/careers/job/1000",
      company: "Lockheed Martin",
    });
    expect(payload.jobs[0].listing_text).toContain("Basic Qualifications for job 1000");
    expect(payload.jobs[0].listing_text).toContain("Location: Virtual Three, MI");
    expect(warning).toBeNull();
  });

  it("takes the whole search when there is no limit", async () => {
    const page = loadContentScript({ url: PAGE_URL, html: PAGE_HTML, fetchMock: eightfoldFetchMock({ total: 25 }) });

    const { payload } = await page.build({ captureMode: "list", maxJobs: null });

    expect(payload.jobs).toHaveLength(25);
  });

  it("still sends a job whose description failed to load, and says so", async () => {
    const page = loadContentScript({
      url: PAGE_URL,
      html: PAGE_HTML,
      fetchMock: eightfoldFetchMock({ total: 3, failDetailsFor: [1001] }),
    });

    const { payload, warning } = await page.build({ captureMode: "list", maxJobs: 50 });

    expect(payload.jobs).toHaveLength(3);
    expect(payload.jobs[1]).toMatchObject({
      url: "https://lockheedmartin.eightfold.ai/careers/job/1001",
      job_title: "Full Stack Engineer 1",
    });
    expect(warning).toContain("1 of 3 jobs");
  });

  it("captures just the job open on the right in detail mode", async () => {
    const fetchMock = eightfoldFetchMock();
    const page = loadContentScript({ url: PAGE_URL, html: PAGE_HTML, fetchMock });

    const { payload } = await page.build({ captureMode: "detail" });

    expect(payload.jobs).toHaveLength(1);
    expect(payload.jobs[0].url).toBe("https://lockheedmartin.eightfold.ai/careers/job/1000");
    expect(payload.jobs[0].listing_text).toContain("Basic Qualifications for job 1000");
  });
});
