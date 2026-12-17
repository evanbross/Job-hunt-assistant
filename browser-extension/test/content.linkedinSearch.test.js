/*!
 * Copyright (c) 2026 ZombieTech LLC. All rights reserved.
 *
 * SPDX-License-Identifier: PolyForm-Strict-1.0.0
 * See LICENSE in the project root for the full terms.
 *
 * Licensing inquiries: license@zombietech.biz
 */
// ai: claude-sonnet-5-5 | 2026-12-17
import { describe, expect, it } from "vitest";
import { loadContentScript } from "./contentHarness.js";

const URL_ = "https://www.linkedin.com/jobs/search-results/?keywords=staff+software+engineer";

// Job 10168's capture (2026-12-17): an automatic capture runs in a background tab that
// is never painted, so Chrome's innerText returns plain textContent -- no line breaks
// between a card's pieces. The harness's innerText stand-in behaves the same way, so
// cards written as adjacent inline spans reproduce it exactly.
const card = (id, pieces) => `<div componentkey="job-card-component-ref-${id}" role="button">${pieces
  .map((piece) => `<span>${piece}</span>`)
  .join("")}</div>`;

const build = (html) => loadContentScript({ url: URL_, html: `<html><body>${html}</body></html>` }).build();

describe("LinkedIn search card capture", () => {
  it("reads title and company from separate text nodes when innerText has no line breaks", async () => {
    const { payload } = await build(
      card(4503484670, [
        "Software Engineer, Backend - Remote Work ", "Torentify", "United States (Remote)", "4 benefits",
        "Posted 6 hours ago", "6 hours ago", " · ", "Be an early applicant",
      ]),
    );

    const [job] = payload.jobs;
    expect(job.job_title).toBe("Software Engineer, Backend - Remote Work");
    expect(job.company).toBe("Torentify");
    expect(job.listing_text).toContain("Snippet:\nSoftware Engineer, Backend - Remote Work\nTorentify\nUnited States (Remote)");
  });

  it("skips the hidden accessibility label LinkedIn puts before a verified job's title", async () => {
    const { payload } = await build(
      card(4503265523, ["Selected, Buyer (Verified job)", "Buyer", "Rang Technologies Inc", "Greensboro, NC (On-site)"]),
    );

    const [job] = payload.jobs;
    expect(job.job_title).toBe("Buyer");
    expect(job.company).toBe("Rang Technologies Inc");
  });

  it("collapses a repeated title line before reading the company", async () => {
    const { payload } = await build(card(4407130909, ["Staff Engineer", "Staff Engineer", "UpSmith", "Remote"]));

    const [job] = payload.jobs;
    expect(job.job_title).toBe("Staff Engineer");
    expect(job.company).toBe("UpSmith");
  });

  it("still prefers a dedicated title element's own text when the card has one", async () => {
    const { payload } = await build(
      `<div data-job-id="4400000001"><a class="job-card-list__title">Principal Engineer</a><span>Acme</span><span>Remote</span></div>`,
    );

    const [job] = payload.jobs;
    expect(job.job_title).toBe("Principal Engineer");
    expect(job.company).toBe("Acme");
  });
});
