/*!
 * Copyright (c) 2026 ZombieTech LLC. All rights reserved.
 *
 * SPDX-License-Identifier: PolyForm-Strict-1.0.0
 * See LICENSE in the project root for the full terms.
 *
 * Licensing inquiries: license@zombietech.biz
 */

// ai: claude-opus-5-5 | 2026-11-18
// ai: claude-sonnet-5-5 | 2026-12-16 -- also keeps the inbox list's conversations
// (messengerConversations.* -- the query name was seen live 2026-12-16, the
// response shape was NOT: the conversation type, conversationParticipants and
// messages nested in a conversation are assumed to match the thread queries),
// so the popup's "Capture recent conversations" can send every thread the page
// has loaded. Still no request of its own.
// Runs in LinkedIn's own JS world (manifest "world": "MAIN") from
// document_start, and only watches: it keeps the messages LinkedIn's messaging
// page itself fetches (GET /voyager/api/voyagerMessagingGraphQL/graphql with a
// messengerMessages.* queryId -- checked live 2026-11-18) so the popup's
// "Capture this conversation" can send the open thread to the app. No request
// of its own is ever made; every call passes straight through to the real fetch.
// background.js reads a thread back with window.__jhaLinkedInThread(id) (a
// world:'MAIN' executeScript), only when the user clicks Capture.
//
// From each com.linkedin.messenger.Message: deliveredAt (epoch ms), body.text,
// subject, sender.hostIdentityUrn (urn:li:fsd_profile:<member id>) and the
// sender's name and linkedin.com/in/<member id> link; the conversation's
// entityUrn, urn:li:msg_conversation:(urn:li:fsd_profile:<owner>,<thread id>),
// names the thread (the /messaging/thread/<id>/ in the URL) and its owner -- the
// signed-in user, so a message is theirs when its sender is the owner.
(() => {
  if (window.__jhaLinkedInThread) return;

  const GRAPHQL_PATH = '/voyager/api/voyagerMessagingGraphQL/graphql';
  // The thread view's messages and the inbox list's conversations.
  const QUERY_PREFIXES = ['messengerMessages.', 'messengerConversations.'];
  const MESSAGE_TYPE = 'com.linkedin.messenger.Message';
  const CONVERSATION_TYPE = 'com.linkedin.messenger.Conversation';
  const CONVERSATION_URN_RE = /^urn:li:msg_conversation:\(urn:li:fsd_profile:([^,]+),(.+)\)$/;
  // Threads kept, least recently seen dropped first: a few scrolled pages of the
  // inbox list, bounded for a long browsing session.
  const MAX_CONVERSATIONS = 100;
  const MAX_DEPTH = 12;

  // thread id -> { owner, messages: Map(message urn -> message),
  //                participants: Set(member id) -- everyone LinkedIn lists in it,
  //                people: Map(member id -> { name, profileUrl }) -- whatever either
  //                  a sender or a listed participant gave, the list's nested
  //                  messages often carrying less than a thread load does }
  const conversations = new Map();

  function isMessagesRequest(url) {
    try {
      const parsed = new URL(url, location.href);
      return parsed.pathname === GRAPHQL_PATH
        && QUERY_PREFIXES.some((prefix) => (parsed.searchParams.get('queryId') || '').startsWith(prefix));
    } catch {
      return false;
    }
  }

  function conversationFor(conversationId, owner) {
    const convo = conversations.get(conversationId)
      || { owner, messages: new Map(), participants: new Set(), people: new Map() };
    conversations.delete(conversationId);
    conversations.set(conversationId, convo);
    while (conversations.size > MAX_CONVERSATIONS) conversations.delete(conversations.keys().next().value);
    return convo;
  }

  function fullName(member) {
    return [member?.firstName?.text, member?.lastName?.text].filter(Boolean).join(' ').trim();
  }

  // Keeps the first non-blank name and profile link seen for a member.
  function rememberPerson(convo, memberId, member) {
    const known = convo.people.get(memberId) || { name: '', profileUrl: '' };
    convo.people.set(memberId, {
      name: known.name || fullName(member),
      profileUrl: known.profileUrl || member?.profileUrl || '',
    });
  }

  // conversationUrn: the conversation this message sits in when the response
  // nests it there instead of naming it on the message.
  function remember(message, conversationUrn) {
    const match = CONVERSATION_URN_RE.exec(message.conversation?.entityUrn || conversationUrn || '');
    const senderId = String(message.sender?.hostIdentityUrn || '').split(':').pop();
    if (!match || !senderId || typeof message.deliveredAt !== 'number') return;
    const [, owner, conversationId] = match;
    const member = message.sender?.participantType?.member;
    const convo = conversationFor(conversationId, owner);
    rememberPerson(convo, senderId, member);
    convo.messages.set(
      message.entityUrn || message.backendUrn || `${message.deliveredAt}:${senderId}`,
      {
        sentAtMs: message.deliveredAt,
        senderId,
        fromOwner: senderId === owner,
        senderName: fullName(member),
        senderProfileUrl: member?.profileUrl || '',
        subject: message.subject || '',
        text: message.body?.text || '',
      }
    );
  }

  // A listed conversation names everyone in it, which tells a group thread from a
  // one-to-one one even when only one of them has written yet.
  function noteParticipants(conversation) {
    const match = CONVERSATION_URN_RE.exec(conversation.entityUrn || '');
    const listed = conversation.conversationParticipants;
    if (!match || !Array.isArray(listed) || listed.length === 0) return;
    const convo = conversationFor(match[2], match[1]);
    for (const participant of listed) {
      const id = String(participant?.hostIdentityUrn || '').split(':').pop();
      if (!id) continue;
      convo.participants.add(id);
      rememberPerson(convo, id, participant.participantType?.member);
    }
  }

  function forget(urns) {
    for (const convo of conversations.values()) {
      for (const urn of urns) convo.messages.delete(urn);
    }
  }

  function walk(value, depth, conversationUrn = null) {
    if (!value || typeof value !== 'object' || depth > MAX_DEPTH) return;
    if (Array.isArray(value)) {
      for (const item of value) walk(item, depth + 1, conversationUrn);
      return;
    }
    if (value._type === MESSAGE_TYPE || value.$type === MESSAGE_TYPE) {
      remember(value, conversationUrn);
      return;
    }
    let enclosing = conversationUrn;
    if (value._type === CONVERSATION_TYPE || value.$type === CONVERSATION_TYPE) {
      noteParticipants(value);
      if (CONVERSATION_URN_RE.test(value.entityUrn || '')) enclosing = value.entityUrn;
    }
    // A sync response's metadata lists messages deleted since the last sync.
    if (Array.isArray(value.deletedUrns)) forget(value.deletedUrns);
    for (const key of Object.keys(value)) walk(value[key], depth + 1, enclosing);
  }

  // What a capture sends (backend/scanning/import_listener.py's
  // CaptureConversationRequest), or { error } when this thread can't be sent.
  function captureFor(conversationId) {
    const convo = conversations.get(conversationId);
    if (!convo || convo.messages.size === 0) return { error: 'not_seen' };
    const messages = [...convo.messages.values()].sort((a, b) => a.sentAtMs - b.sentAtMs);
    const others = new Map(); // sender id -> their latest message
    for (const message of messages) if (!message.fromOwner) others.set(message.senderId, message);
    const listedOthers = [...convo.participants].filter((id) => id !== convo.owner);
    if (others.size > 1 || listedOthers.length > 1) return { error: 'group' };
    if (others.size === 0) return { error: 'no_reply' };
    const [them] = others.values();
    const person = convo.people.get(them.senderId);
    const counterpartName = them.senderName || person?.name || '';
    const counterpartProfileUrl = them.senderProfileUrl || person?.profileUrl || '';
    // The app can't match a person it has no name or profile link for.
    if (!counterpartName || !counterpartProfileUrl) return { error: 'unidentified' };
    return {
      conversation_id: conversationId,
      counterpart_name: counterpartName,
      counterpart_profile_url: counterpartProfileUrl,
      messages: messages.map((m) => ({
        sent_at_ms: m.sentAtMs,
        from_owner: m.fromOwner,
        sender_name: m.senderName || convo.people.get(m.senderId)?.name || '',
        subject: m.subject,
        text: m.text,
      })),
    };
  }

  window.__jhaLinkedInThread = captureFor;

  // Every conversation seen so far that can be captured, most recently active
  // first, plus how many were left out: group threads, ones with nothing from the
  // other person, and ones with no name or profile link for them.
  window.__jhaLinkedInInbox = () => {
    const threads = [];
    const skipped = { group: 0, no_reply: 0, unidentified: 0 };
    for (const conversationId of conversations.keys()) {
      const capture = captureFor(conversationId);
      if (capture.error === 'not_seen') continue;
      if (capture.error) skipped[capture.error] += 1;
      else threads.push(capture);
    }
    const latest = (thread) => thread.messages[thread.messages.length - 1].sent_at_ms;
    threads.sort((a, b) => latest(b) - latest(a));
    return { threads, skipped };
  };

  const realFetch = window.fetch;
  window.fetch = function (input, init) {
    const response = realFetch.apply(this, arguments);
    const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input?.url;
    if (url && isMessagesRequest(url)) {
      // Attached before the page sees the promise, so the clone is taken
      // before the page reads the body.
      response
        .then((res) => (res.ok ? res.clone().json() : null))
        .then((json) => walk(json, 0))
        .catch(() => {});
    }
    return response;
  };
})();
