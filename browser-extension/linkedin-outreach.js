/*!
 * Copyright (c) 2026 ZombieTech LLC. All rights reserved.
 *
 * SPDX-License-Identifier: PolyForm-Strict-1.0.0
 * See LICENSE in the project root for the full terms.
 *
 * Licensing inquiries: license@zombietech.biz
 */

// ai: claude-opus-5-5 | 2026-10-14
// ai: claude-sonnet-5 | 2026-12-01 -- adds batch send/cancel detection, below
// LinkedIn outreach helper, injected by background.js (see its
// "LinkedIn outreach" section) into a contact's profile page and then into the
// messaging page LinkedIn's Message link leads to. It only ever finds the
// Message link and fills the compose box -- it never clicks Send; the user
// reviews the message and sends it themselves. For a batch paste (see
// insertLinkedInOutreachDraft's `batch` flag) it additionally watches for
// whether the user sent or cancelled, and reports that back to background.js
// -- still never clicking Send itself.
//
// LinkedIn's class names are obfuscated and change between deploys, so every
// lookup here keys off URLs, ARIA roles, and contenteditable instead.
(() => {
  if (window.__jhaLinkedInOutreachLoaded) return;
  window.__jhaLinkedInOutreachLoaded = true;

  const WAIT_TIMEOUT_MS = 15000;
  const POLL_INTERVAL_MS = 250;
  const PASTE_SETTLE_MS = 400;
  // How long the compose box must stay empty before an appearing message
  // bubble counts as "sent" -- long enough that LinkedIn's own paste-handling
  // settle delay (PASTE_SETTLE_MS) can't itself look like a user-cleared box.
  const SENT_EMPTY_SETTLE_MS = 600;
  // How long after the box empties a new bubble is still credited to this
  // send, so an unrelated later message doesn't retroactively confirm it.
  const SENT_BUBBLE_WINDOW_MS = 3000;

  function isVisible(el) {
    return !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length);
  }

  async function waitFor(find) {
    const deadline = Date.now() + WAIT_TIMEOUT_MS;
    while (Date.now() < deadline) {
      const found = find();
      if (found) return found;
      await new Promise((resolve) => setTimeout(resolve, POLL_INTERVAL_MS));
    }
    return null;
  }

  // The profile's own Message link (top card), not one from a "People also
  // viewed" sidebar: prefer a visible link inside <main>. On 2026's LinkedIn
  // this is an <a href="/messaging/compose/?profileUrn=...&recipient=...">
  // that navigates the whole tab to /messaging/thread/new/.
  function findComposeLink() {
    const links = [...document.querySelectorAll('a[href*="/messaging/compose/"]')].filter(isVisible);
    return links.find((link) => link.closest('main')) || null;
  }

  function findComposeBox() {
    const candidates = [
      ...document.querySelectorAll('main [contenteditable="true"][role="textbox"]'),
      ...document.querySelectorAll('.msg-form__contenteditable[contenteditable="true"]'),
      ...document.querySelectorAll('main form [contenteditable="true"]'),
    ];
    return candidates.find(isVisible) || null;
  }

  function boxText(box) {
    return (box.innerText || box.textContent || '').replace(/\s+/g, ' ').trim();
  }

  // The conversation's message list, not the compose box itself -- best-effort,
  // same spirit as findComposeBox's fallback chain: LinkedIn's own semantic
  // role for a live-updating list of messages, since class names aren't stable.
  function findThreadPane() {
    const candidates = [
      ...document.querySelectorAll('main [role="log"]'),
      ...document.querySelectorAll('main [role="list"]'),
    ];
    return candidates.find(isVisible) || null;
  }

  function bubbleCount(pane) {
    return pane ? pane.querySelectorAll('time').length : 0;
  }

  // ai: claude-sonnet-5 | 2026-12-01
  // A small fixed button, not a framework component -- this script only ever
  // injects plain DOM. Removed by finish() once an outcome is reported.
  function injectCancelOverlay(onCancel) {
    if (document.getElementById('jha-outreach-cancel')) return;
    const el = document.createElement('button');
    el.id = 'jha-outreach-cancel';
    el.type = 'button';
    el.textContent = 'Cancel this message (Job Hunt Assistant)';
    el.style.cssText =
      'position:fixed;bottom:20px;right:20px;z-index:2147483647;' +
      'background:#b42318;color:#fff;border:none;border-radius:8px;' +
      'padding:10px 16px;font:600 13px/1.2 -apple-system,Segoe UI,Arial,sans-serif;' +
      'box-shadow:0 2px 10px rgba(0,0,0,.35);cursor:pointer;';
    el.addEventListener('click', () => {
      el.disabled = true;
      el.textContent = 'Cancelling…';
      onCancel();
    });
    document.body.appendChild(el);
  }

  // ai: claude-sonnet-5 | 2026-12-01
  // Watches for either outcome of a batch step and reports whichever happens
  // first via report(outcome). Never clicks Send -- it only observes. "Sent"
  // requires both the compose box emptying and staying empty past
  // SENT_EMPTY_SETTLE_MS (so the paste's own settle delay, or the user
  // briefly selecting-and-retyping, can't look like a send) AND a new
  // message bubble appearing in the thread pane within SENT_BUBBLE_WINDOW_MS
  // after that -- box-emptying alone would also fire if the user abandoned
  // the draft by clearing it without clicking Cancel. Leaving the tab open
  // with neither condition met, and without clicking Cancel, is deliberately
  // left unresolved: guessing "sent" without real evidence is exactly what
  // the Cancel button exists to make unnecessary.
  function watchForBatchOutcome(box, report) {
    const pane = findThreadPane();
    const baseline = bubbleCount(pane);
    let reported = false;
    let emptiedAt = null;
    let settleTimer = null;

    const finish = (outcome) => {
      if (reported) return;
      reported = true;
      clearTimeout(settleTimer);
      boxObserver.disconnect();
      paneObserver?.disconnect();
      document.getElementById('jha-outreach-cancel')?.remove();
      report(outcome);
    };

    // Checked both as mutations happen (the bubble can appear well after the
    // settle window if the DOM updates in two steps) and once on a timer
    // after the window elapses (a bubble that appeared *before* the window
    // was up, in the same tick as the box clearing, would otherwise never be
    // re-checked, since nothing else guarantees a later mutation event).
    const checkForSentBubble = () => {
      if (emptiedAt === null || reported) return;
      const elapsedSinceEmpty = Date.now() - emptiedAt;
      if (elapsedSinceEmpty < SENT_EMPTY_SETTLE_MS) return;
      if (elapsedSinceEmpty > SENT_EMPTY_SETTLE_MS + SENT_BUBBLE_WINDOW_MS) return;
      if (bubbleCount(pane) > baseline) finish('sent');
    };

    const boxObserver = new MutationObserver(() => {
      const empty = boxText(box) === '';
      clearTimeout(settleTimer);
      if (empty) {
        if (emptiedAt === null) emptiedAt = Date.now();
        settleTimer = setTimeout(checkForSentBubble, SENT_EMPTY_SETTLE_MS);
      } else {
        emptiedAt = null;
      }
      checkForSentBubble();
    });
    boxObserver.observe(box, { childList: true, characterData: true, subtree: true });

    const paneObserver = pane ? new MutationObserver(checkForSentBubble) : null;
    paneObserver?.observe(pane, { childList: true, subtree: true });

    injectCancelOverlay(() => finish('cancelled'));
  }

  // A synthetic paste is what a person pasting would produce, and rich-text
  // editors handle multi-line plain text from it well; execCommand insertText
  // is the fallback for an editor that ignores untrusted paste events. The
  // settle wait keeps an editor that applies the paste asynchronously from
  // looking like it ignored it -- which would insert the message twice.
  async function insertMessage(box, message) {
    box.focus();
    const probe = message.replace(/\s+/g, ' ').trim().slice(0, 40);
    try {
      const data = new DataTransfer();
      data.setData('text/plain', message);
      box.dispatchEvent(new ClipboardEvent('paste', { clipboardData: data, bubbles: true, cancelable: true }));
    } catch {
      // ClipboardEvent construction unsupported; fall through to execCommand.
    }
    await new Promise((resolve) => setTimeout(resolve, PASTE_SETTLE_MS));
    if (boxText(box).includes(probe)) return true;
    document.execCommand('insertText', false, message);
    return boxText(box).includes(probe);
  }

  chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
    if (message.action === 'findLinkedInComposeUrl') {
      waitFor(findComposeLink).then((link) =>
        sendResponse(link ? { ok: true, url: link.href } : { ok: false, error: 'no Message button on this profile' })
      );
      return true; // keep channel open for the async response
    }
    if (message.action === 'insertLinkedInOutreachDraft') {
      waitFor(findComposeBox).then(async (box) => {
        if (!box) {
          sendResponse({ ok: false, error: 'message box not found' });
          return;
        }
        if (boxText(box)) {
          // Never clobber something already typed (e.g. an earlier draft).
          sendResponse({ ok: false, error: 'the message box already has text in it' });
          return;
        }
        const inserted = await insertMessage(box, message.message);
        sendResponse(inserted ? { ok: true } : { ok: false, error: 'paste was not accepted' });
        if (inserted && message.batch) {
          watchForBatchOutcome(box, (outcome) => {
            chrome.runtime.sendMessage({ action: 'linkedInOutreachOutcome', outcome });
          });
        }
      });
      return true;
    }
    return false;
  });
})();
