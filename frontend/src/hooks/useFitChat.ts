/*!
 * Copyright (c) 2026 ZombieTech LLC. All rights reserved.
 *
 * SPDX-License-Identifier: PolyForm-Strict-1.0.0
 * See LICENSE in the project root for the full terms.
 *
 * Licensing inquiries: license@zombietech.biz
 */

// ai: claude-opus-5-5 | 2026-12-08
// The "Review Fit with AI" chat shared by JobCard, TriagePanel's triage card and its
// possible-duplicate card. It used to be written out separately in the first two and
// missing from the third, so a possible_duplicate job (e.g. 9600) had no way to
// discuss its fit at all. Talks to POST /api/jobs/<id>/fit-chat and applies a
// suggested reclassification through POST /api/jobs/<id>/fit-classification.
import { useEffect, useRef, useState } from "react";
import { describeFetchError } from "../utils/fetchErrorUtils.ts";
import type { ApiErrorBody } from "../types/common.ts";
import type { FitChatMessage, FitChatResponse, FitReclassification, Job } from "../types/jobs.ts";

interface UseFitChatOptions {
  /** Receives the job as saved after a suggested reclassification is applied. */
  onApplied: (updated: Job) => void;
  /** Close the chat and clear its history once a reclassification is applied. */
  closeOnApply?: boolean;
}

interface SendOptions {
  /** What to send as the user's turn instead of the typed text. */
  content?: string;
  /** Runs before the chat request (e.g. saving the typed text as the description). */
  before?: () => Promise<void>;
}

export function useFitChat(jobId: number, { onApplied, closeOnApply = false }: UseFitChatOptions) {
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState<FitChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [reclassification, setReclassification] = useState<FitReclassification | null>(null);
  const [accepting, setAccepting] = useState(false);
  const messagesRef = useRef<HTMLDivElement>(null);
  // Bumped whenever the conversation is reset, so a reply still in flight from the
  // previous one is dropped instead of landing in the new one (REACT_STANDARDS.md,
  // "Guard Async Completions By Request Identity").
  const conversationRef = useRef(0);

  useEffect(() => {
    if (open && messagesRef.current) {
      messagesRef.current.scrollTop = messagesRef.current.scrollHeight;
    }
  }, [messages, open]);

  const reset = () => {
    conversationRef.current += 1;
    setMessages([]);
    setReclassification(null);
    setSending(false);
  };

  const toggle = () => {
    setOpen((wasOpen) => !wasOpen);
    reset();
  };

  /** Adds an assistant-side note without calling the AI (e.g. a validation message). */
  const say = (content: string) => setMessages((prev) => [...prev, { role: "assistant", content }]);

  const send = async ({ content, before }: SendOptions = {}) => {
    const text = input.trim();
    if (!text || sending) return;
    const conversation = conversationRef.current;
    const outgoing: FitChatMessage[] = [...messages, { role: "user", content: content ?? text }];
    setMessages(outgoing);
    setInput("");
    setSending(true);
    try {
      await before?.();
      const res = await fetch(`/api/jobs/${jobId}/fit-chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ messages: outgoing }),
      });
      if (!res.ok) {
        const errorBody: ApiErrorBody = await res.json().catch(() => ({}));
        throw new Error(errorBody.error ? `${errorBody.error} (${res.status})` : `Fit chat failed (${res.status})`);
      }
      const data: FitChatResponse = await res.json();
      if (conversationRef.current !== conversation) return;
      setMessages((prev) => [...prev, { role: "assistant", content: data.reply }]);
      setReclassification(data.reclassification || null);
    } catch (err) {
      if (conversationRef.current !== conversation) return;
      say(`Error: ${describeFetchError(err)}`);
    } finally {
      if (conversationRef.current === conversation) setSending(false);
    }
  };

  const accept = async () => {
    if (!reclassification) return;
    setAccepting(true);
    try {
      const res = await fetch(`/api/jobs/${jobId}/fit-classification`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(reclassification),
      });
      if (!res.ok) {
        const errorBody: ApiErrorBody = await res.json().catch(() => ({}));
        window.alert(`Failed to apply: ${errorBody.error || res.status}`);
        return;
      }
      const updated: Job = await res.json();
      setReclassification(null);
      if (closeOnApply) {
        setOpen(false);
        reset();
      }
      onApplied(updated);
    } catch (err) {
      window.alert(`Failed to apply: ${describeFetchError(err)}`);
    } finally {
      setAccepting(false);
    }
  };

  return {
    open,
    toggle,
    messages,
    input,
    setInput,
    sending,
    reclassification,
    dismissReclassification: () => setReclassification(null),
    accepting,
    messagesRef,
    send,
    say,
    accept,
  };
}
