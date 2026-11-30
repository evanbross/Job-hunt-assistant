/*!
 * Copyright (c) 2026 ZombieTech LLC. All rights reserved.
 *
 * SPDX-License-Identifier: PolyForm-Strict-1.0.0
 * See LICENSE in the project root for the full terms.
 *
 * Licensing inquiries: license@zombietech.biz
 */

// ai: claude-sonnet-5 | 2026-11-30
// 2026-11-28 full review, Medium finding: connectQueueSocket() used to check
// _queueSocketConnecting, then await chrome.storage.session.get() before
// setting it true. Two overlapping callers (the fallback alarm and a pending
// reconnect timer, say) both run their synchronous prefix -- including that
// check -- before either one's await resumes, so both could see the guard
// still false and both proceed to fetch a ticket and open a socket. The fix
// claims the guard synchronously, before the first await.
import { describe, expect, it } from "vitest";
import { MockChromeEnvironment, flushAsync } from "./chromeMock.js";

function wsTicketCalls(fetchMock) {
  return fetchMock.mock.calls.filter(([url]) => String(url).includes("/ws-ticket"));
}

function withToken(env) {
  env.syncStore.set("token", "tok123");
  env.syncStore.set("listenerUrl", "http://jha-listener.localhost");
}

describe("connectQueueSocket overlapping-caller guard", () => {
  it("only lets one of two overlapping calls fetch a ticket", async () => {
    const env = new MockChromeEnvironment();
    withToken(env);
    const ctx = await env.loadBackgroundScript();
    const callsAfterLoad = wsTicketCalls(env.fetchMock).length;
    // The load's own connectQueueSocket() attempt failed (fetchMock defaults
    // to a 503) and recorded a backoff -- clear it so this test exercises only
    // the overlapping-caller guard, not that unrelated backoff window.
    env.sessionStore.clear();

    // Two callers racing before either one's first await (the storage.session
    // read) resumes -- exactly what a fallback alarm tick firing alongside a
    // pending reconnect timer looks like.
    const first = ctx.globals.connectQueueSocket();
    const second = ctx.globals.connectQueueSocket();
    await Promise.all([first, second]);
    await flushAsync();

    expect(wsTicketCalls(env.fetchMock).length).toBe(callsAfterLoad + 1);
  });
});
