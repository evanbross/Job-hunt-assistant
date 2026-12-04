/*!
 * Copyright (c) 2026 ZombieTech LLC. All rights reserved.
 *
 * SPDX-License-Identifier: PolyForm-Strict-1.0.0
 * See LICENSE in the project root for the full terms.
 */

// ai: claude-sonnet-5 | 2026-12-04
// Scan Gmail for the user's recruiter label (recruiter lead tracking, phase 3):
// apply that label by hand in Gmail, then this reads it into the same suggested
// leads inbox the LinkedIn import feeds. Mirrors ImportMessagesModal.tsx.
import { useState } from "react";
import Modal from "../common/Modal.tsx";
import type { GmailRecruiterScanResponse } from "../../types/leads.ts";
import { responseErrorText } from "../../utils/contactsUtils.ts";

const WINDOW_OPTIONS: { days: number; label: string }[] = [
  { days: 30, label: "the last month" },
  { days: 90, label: "the last 3 months" },
  { days: 180, label: "the last 6 months" },
  { days: 365, label: "the last year" },
  { days: 730, label: "the last 2 years" },
];

const SKIP_LABELS: Record<keyof GmailRecruiterScanResponse["skipped"], string> = {
  started_by_you: "started by you",
  group: "had more than one other person on the thread",
  no_sender: "had no readable sender",
};

interface GmailRecruiterScanModalProps {
  onImported: () => void;
  onClose: () => void;
}

export default function GmailRecruiterScanModal({ onImported, onClose }: GmailRecruiterScanModalProps) {
  const [days, setDays] = useState(365);
  const [useAi, setUseAi] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<GmailRecruiterScanResponse | null>(null);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await fetch("/api/lead-suggestions/gmail-recruiter-label", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ lookback_days: days, use_ai: useAi }),
      });
      if (!res.ok) {
        setError(await responseErrorText(res));
        return;
      }
      setResult((await res.json()) as GmailRecruiterScanResponse);
      onImported();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  if (result) {
    const skipped = (Object.keys(SKIP_LABELS) as (keyof typeof SKIP_LABELS)[])
      .filter((key) => result.skipped[key])
      .map((key) => `${result.skipped[key]} ${SKIP_LABELS[key]}`);
    return (
      <Modal
        title="Gmail scanned"
        onClose={onClose}
        maxWidth="640px"
        footer={<button type="button" className="btn-primary" onClick={onClose}>Done</button>}
      >
        <div className="form-stack">
          <p style={{ margin: 0 }}>
            {result.candidates} of {result.conversations} labeled thread{result.conversations === 1 ? "" : "s"} could be
            someone reaching out, from {result.people} {result.people === 1 ? "person" : "people"} ({result.added} new,{" "}
            {result.refreshed} already imported).
          </p>
          {skipped.length > 0 && <p className="lead-sub" style={{ margin: 0 }}>Left out: {skipped.join(", ")}.</p>}
          {result.messages_logged > 0 && (
            <p style={{ margin: 0 }}>
              {result.messages_logged} newer message{result.messages_logged === 1 ? "" : "s"} logged on contacts you
              already accepted.
            </p>
          )}
          {result.waiting_for_ai > 0 && (
            <p style={{ margin: 0 }}>
              {result.check_started
                ? `The AI is checking messages from ${result.waiting_for_ai} ${result.waiting_for_ai === 1 ? "person" : "people"} now; suggestions appear as it goes.`
                : `${result.waiting_for_ai} ${result.waiting_for_ai === 1 ? "person is" : "people are"} under “Not checked yet”.`}
            </p>
          )}
        </div>
      </Modal>
    );
  }

  return (
    <Modal
      title="Scan Gmail for recruiter emails"
      subtitle="Reads the Gmail label you apply to recruiter emails by hand (set it under Settings > Email)"
      onClose={onClose}
      maxWidth="640px"
      footer={
        <>
          <button type="button" className="btn-secondary" onClick={onClose} disabled={busy}>Cancel</button>
          <button type="button" className="btn-primary" onClick={() => void submit()} disabled={busy}>
            {busy ? "Scanning…" : "Scan"}
          </button>
        </>
      }
    >
      <div className="form-stack">
        <p className="lead-sub" style={{ margin: 0 }}>
          In Gmail, apply your recruiter label to any email a recruiter sent you, then scan. Re-scanning an overlapping
          window only adds what's new.
        </p>
        <label>
          Labeled emails from
          <select value={days} onChange={(e) => setDays(Number(e.target.value))}>
            {WINDOW_OPTIONS.map((option) => (
              <option key={option.days} value={option.days}>{option.label}</option>
            ))}
          </select>
        </label>
        <label style={{ flexDirection: "row", alignItems: "flex-start", gap: 8 }}>
          <input type="checkbox" checked={useAi} onChange={(e) => setUseAi(e.target.checked)} />
          <span>
            Use AI to check conversations Contacts can’t rule on
            <span className="lead-sub">
              Their opening messages are sent to your configured AI provider. Without it, they wait under “Not checked yet”.
            </span>
          </span>
        </label>
        {error && <p role="alert" style={{ color: "var(--red)", margin: 0 }}>{error}</p>}
      </div>
    </Modal>
  );
}
