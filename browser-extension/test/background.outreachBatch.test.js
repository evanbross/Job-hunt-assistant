/*!
 * Copyright (c) 2026 ZombieTech LLC. All rights reserved.
 *
 * SPDX-License-Identifier: PolyForm-Strict-1.0.0
 * See LICENSE in the project root for the full terms.
 *
 * Licensing inquiries: license@zombietech.biz
 */

// ai: claude-sonnet-5 | 2026-12-01
// reportLinkedInOutreachOutcome (background.js's "LinkedIn outreach" section):
// called when linkedin-outreach.js reports a batch step's send/cancel
// outcome, or when that tab closes with neither reported. It never clicks
// LinkedIn's own Send button -- see linkedin-outreach.js -- this only covers
// what happens after the user already did (or explicitly cancelled). Every
// name, id and URL here is invented.
import { describe, expect, it } from "vitest";
import { MockChromeEnvironment, flushAsync } from "./chromeMock.js";

function withToken(env) {
  env.syncStore.set("token", "tok123");
  env.syncStore.set("listenerUrl", "http://jha-listener.localhost");
}

function advanceCalls(fetchMock) {
  return fetchMock.mock.calls.filter(([url]) => String(url).endsWith("/linkedin-outreach/batch/advance"));
}

// flushAsync alone settles chained microtask awaits, but reportLinkedInOutreachOutcome's
// pacing wait is a real (if zeroed, via makeDelayInstant) setTimeout -- a timer, not a
// microtask -- so this also waits out one real macrotask turn before flushing again,
// rather than racing setImmediate against setTimeout(fn, 0) ordering.
async function settle() {
  await flushAsync();
  await new Promise((resolve) => setTimeout(resolve, 20));
  await flushAsync();
}

// The pacing delay is only about not opening 15-20 tabs back-to-back -- never
// about the send itself -- so tests make it instant rather than fighting real
// timers; _nextBatchDelayMs is a hoisted top-level function declaration, so
// it's a real, reassignable property of the vm context's global object.
function makeDelayInstant(background) {
  background.globals._nextBatchDelayMs = () => 0;
}

async function withBatchStash(env, background, tabId, contactId, fullName = "Rita Recruiter") {
  env.sessionStore.set(`jhaOutreachBatch:${tabId}`, { contactId, fullName });
  makeDelayInstant(background);
}

describe("reportLinkedInOutreachOutcome", () => {
  it("reports a sent outcome, closes the tab, and opens the next contact", async () => {
    const env = new MockChromeEnvironment();
    withToken(env);
    const background = await env.loadBackgroundScript();
    await withBatchStash(env, background, 7, 42);
    env.fetchMock.mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        accepted: true,
        done: false,
        next_contact_id: 43,
        next_full_name: "Next Person",
        next_profile_url: "https://www.linkedin.com/in/next-person",
      }),
    });

    background.dispatchMessage({ action: "linkedInOutreachOutcome", outcome: "sent" }, { tab: { id: 7 } });
    await settle();

    const [[url, init]] = advanceCalls(env.fetchMock);
    expect(url).toMatch(/\/linkedin-outreach\/batch\/advance$/);
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ contact_id: 42, outcome: "sent" });
    expect(init.headers.Authorization).toBe("Bearer tok123");

    expect(background.chrome.tabs.remove).toHaveBeenCalledWith(7);
    expect(background.chrome.tabs.create).toHaveBeenCalledWith({ url: "https://www.linkedin.com/in/next-person" });
    expect(env.sessionStore.has("jhaOutreachBatch:7")).toBe(false);
  });

  it("reports the batch as finished and does not open another tab", async () => {
    const env = new MockChromeEnvironment();
    withToken(env);
    const background = await env.loadBackgroundScript();
    await withBatchStash(env, background, 7, 42);
    env.fetchMock.mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ accepted: true, done: true }),
    });

    background.dispatchMessage({ action: "linkedInOutreachOutcome", outcome: "sent" }, { tab: { id: 7 } });
    await settle();

    expect(background.chrome.tabs.remove).toHaveBeenCalledWith(7);
    expect(background.chrome.tabs.create).not.toHaveBeenCalled();
    expect(env.notifications.some((n) => n.message === "Auto-send finished.")).toBe(true);
  });

  it("does not open another tab when the server says the report was stale", async () => {
    const env = new MockChromeEnvironment();
    withToken(env);
    const background = await env.loadBackgroundScript();
    await withBatchStash(env, background, 7, 42);
    env.fetchMock.mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ accepted: false, done: false }),
    });

    background.dispatchMessage({ action: "linkedInOutreachOutcome", outcome: "cancelled" }, { tab: { id: 7 } });
    await settle();

    expect(background.chrome.tabs.remove).toHaveBeenCalledWith(7);
    expect(background.chrome.tabs.create).not.toHaveBeenCalled();
  });

  // ai: claude-sonnet-5 | 2026-12-02 -- unlike a stale/duplicate report (above), the app never
  // saw this outcome at all, so the batch is stuck server-side -- the user needs to be told.
  it("notifies the user when the app can't be reached to continue the batch", async () => {
    const env = new MockChromeEnvironment();
    withToken(env);
    const background = await env.loadBackgroundScript();
    await withBatchStash(env, background, 7, 42, "Rita Recruiter");
    env.fetchMock.mockRejectedValue(new Error("network down"));

    background.dispatchMessage({ action: "linkedInOutreachOutcome", outcome: "sent" }, { tab: { id: 7 } });
    await settle();

    expect(background.chrome.tabs.remove).toHaveBeenCalledWith(7);
    expect(background.chrome.tabs.create).not.toHaveBeenCalled();
    expect(
      env.notifications.some((n) => n.message.includes("Could not reach Job Hunt Assistant") && n.message.includes("Rita Recruiter")),
    ).toBe(true);
  });

  it("notifies the user when the app answers with an error status", async () => {
    const env = new MockChromeEnvironment();
    withToken(env);
    const background = await env.loadBackgroundScript();
    await withBatchStash(env, background, 7, 42, "Rita Recruiter");
    env.fetchMock.mockResolvedValue({ ok: false, status: 503, json: async () => ({}) });

    background.dispatchMessage({ action: "linkedInOutreachOutcome", outcome: "sent" }, { tab: { id: 7 } });
    await settle();

    expect(background.chrome.tabs.remove).toHaveBeenCalledWith(7);
    expect(background.chrome.tabs.create).not.toHaveBeenCalled();
    expect(env.notifications.some((n) => n.message.includes("Could not reach Job Hunt Assistant"))).toBe(true);
  });

  it("treats a tab closed with no reported outcome as cancelled", async () => {
    const env = new MockChromeEnvironment();
    withToken(env);
    const background = await env.loadBackgroundScript();
    await withBatchStash(env, background, 9, 55);
    env.fetchMock.mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ accepted: true, done: false, next_contact_id: 56, next_full_name: "Someone Else", next_profile_url: "https://www.linkedin.com/in/someone-else" }),
    });

    background.fireTabsRemoved(9);
    await settle();

    const [[, init]] = advanceCalls(env.fetchMock);
    expect(JSON.parse(init.body)).toEqual({ contact_id: 55, outcome: "cancelled" });
    expect(background.chrome.tabs.create).toHaveBeenCalledWith({ url: "https://www.linkedin.com/in/someone-else" });
  });

  it("does nothing for a tab that was never a batch step", async () => {
    const env = new MockChromeEnvironment();
    withToken(env);
    const background = await env.loadBackgroundScript();

    background.fireTabsRemoved(123);
    await flushAsync();

    expect(advanceCalls(env.fetchMock)).toHaveLength(0);
    expect(background.chrome.tabs.remove).not.toHaveBeenCalledWith(123);
  });

  it("reports nothing twice for the same tab", async () => {
    const env = new MockChromeEnvironment();
    withToken(env);
    const background = await env.loadBackgroundScript();
    await withBatchStash(env, background, 7, 42);
    env.fetchMock.mockResolvedValue({ ok: true, status: 200, json: async () => ({ accepted: true, done: true }) });

    background.dispatchMessage({ action: "linkedInOutreachOutcome", outcome: "sent" }, { tab: { id: 7 } });
    await settle();
    // The tab closing right after the content script's own report (the
    // extension closes it itself) must not file a second, stale report.
    background.fireTabsRemoved(7);
    await settle();

    expect(advanceCalls(env.fetchMock)).toHaveLength(1);
  });

  // ai: claude-sonnet-5 | 2026-12-02 -- the two triggers fired back-to-back,
  // with no await (and so no flush) between them, so both reach
  // reportLinkedInOutreachOutcome's first `await chrome.storage.session.get`
  // before either has cleared the stash -- the actual race the in-memory
  // _reportingBatchTabs guard exists for, not just the sequential case above.
  it("reports only once when the content script's report and the tab closing race each other", async () => {
    const env = new MockChromeEnvironment();
    withToken(env);
    const background = await env.loadBackgroundScript();
    await withBatchStash(env, background, 7, 42);
    env.fetchMock.mockResolvedValue({ ok: true, status: 200, json: async () => ({ accepted: true, done: true }) });

    background.dispatchMessage({ action: "linkedInOutreachOutcome", outcome: "sent" }, { tab: { id: 7 } });
    background.fireTabsRemoved(7);
    await settle();

    expect(advanceCalls(env.fetchMock)).toHaveLength(1);
    expect(JSON.parse(advanceCalls(env.fetchMock)[0][1].body)).toEqual({ contact_id: 42, outcome: "sent" });
  });
});

describe("_nextBatchDelayMs", () => {
  it("picks a pacing delay inside its configured range", async () => {
    const env = new MockChromeEnvironment();
    const background = await env.loadBackgroundScript();
    for (let i = 0; i < 50; i += 1) {
      const delay = background.globals._nextBatchDelayMs();
      expect(delay).toBeGreaterThanOrEqual(8_000);
      expect(delay).toBeLessThan(25_000);
    }
  });
});
