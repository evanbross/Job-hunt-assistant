# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

"""POST /api/lead-suggestions/gmail-recruiter-label (recruiter lead tracking,
phase 3), end to end against the real schema: a faked GmailClient (no network) ->
scan -> Contacts rules -> lead_suggestions rows -> accept into contacts,
interactions and leads. Mirrors test_lead_suggestions_routes.py's LinkedIn
coverage; only how the messages arrive differs."""

from __future__ import annotations

import base64
from typing import Any
from unittest.mock import MagicMock

import pytest
from googleapiclient.errors import HttpError

from backend.email.gmail_client import NotAuthenticatedError
from tests.lead_suggestion_fixtures import inbox_tab, suggestions_client

OWNER = "pat@example.com"


def _raw_message(message_id: str, thread_id: str, internal_date_ms: int, sender: str, subject: str, body: str) -> dict:
    encoded = base64.urlsafe_b64encode(body.encode("utf-8")).decode("ascii").rstrip("=")
    return {
        "id": message_id,
        "threadId": thread_id,
        "internalDate": str(internal_date_ms),
        "payload": {
            "headers": [
                {"name": "Subject", "value": subject},
                {"name": "From", "value": sender},
            ],
            "mimeType": "text/plain",
            "body": {"data": encoded},
        },
    }


class _FakeGmailClient:
    """Stands in for GmailClient: no network, but real extract_text() parsing
    (called on the actual class by scan_gmail_recruiter_label) still runs
    against these raw dicts."""

    raw_messages: dict[str, dict] = {}
    profile_email: str = OWNER
    auth_error: Exception | None = None
    get_errors: dict[str, int] = {}  # message id -> HTTP status get_message() fails with

    def __init__(self, user_id: int) -> None:
        if self.auth_error is not None:
            raise self.auth_error

    def list_messages_by_label(self, label_name: str, lookback_days: int) -> list[dict]:
        return [{"id": message_id, "threadId": raw["threadId"]} for message_id, raw in self.raw_messages.items()]

    def get_profile_email(self) -> str:
        return self.profile_email

    def get_message(self, message_id: str) -> dict:
        if message_id in self.get_errors:
            raise HttpError(resp=MagicMock(status=self.get_errors[message_id]), content=b"{}")
        return self.raw_messages[message_id]


@pytest.fixture
def client_and_user(pg_dsn: str, monkeypatch: pytest.MonkeyPatch) -> tuple[Any, int]:
    monkeypatch.setattr("routes.lead_suggestions.GmailClient", _FakeGmailClient)
    _FakeGmailClient.raw_messages = {}
    _FakeGmailClient.profile_email = OWNER
    _FakeGmailClient.auth_error = None
    _FakeGmailClient.get_errors = {}
    return suggestions_client(pg_dsn, monkeypatch)


def _add_contact(client: Any, *, recruiter_type: str | None = None, **fields: Any) -> int:
    response = client.post("/api/contacts", json=fields)
    assert response.status_code == 201, response.get_json()
    contact_id = int(response.get_json()["id"])
    if recruiter_type is not None:
        patched = client.patch(f"/api/contacts/{contact_id}", json={"recruiter_type": recruiter_type})
        assert patched.status_code == 200, patched.get_json()
    return contact_id


def test_recruiter_label_scan_matches_an_existing_contact_by_email(client_and_user: tuple[Any, int]) -> None:
    client, _user_id = client_and_user
    _add_contact(
        client, recruiter_type="high_reliability", full_name="Rita Recruiter",
        emails=[{"address": "rita@agency.example", "email_type": "work"}],
    )
    _FakeGmailClient.raw_messages = {
        "m1": _raw_message("m1", "t1", 1764590400000, "Rita Recruiter <rita@agency.example>", "Staff role?", "Open to a chat?"),
    }

    response = client.post("/api/lead-suggestions/gmail-recruiter-label", json={"use_ai": False})

    assert response.status_code == 201, response.get_json()
    body = response.get_json()
    assert (body["people"], body["added"], body["waiting_for_ai"]) == (1, 1, 0)
    suggestions = inbox_tab(client, "suggested")["suggestions"]
    assert [s["counterpart_name"] for s in suggestions] == ["Rita Recruiter"]


def test_recruiter_label_scan_waits_for_ai_when_contacts_cannot_rule(client_and_user: tuple[Any, int]) -> None:
    client, _user_id = client_and_user
    _FakeGmailClient.raw_messages = {
        "m1": _raw_message("m1", "t1", 1764590400000, "Sam Stranger <sam@agency.example>", "We're hiring", "We're hiring a Principal"),
    }

    response = client.post("/api/lead-suggestions/gmail-recruiter-label", json={"use_ai": False})

    assert response.status_code == 201, response.get_json()
    assert response.get_json()["waiting_for_ai"] == 1
    assert inbox_tab(client, "unclassified")["suggestions"][0]["counterpart_name"] == "Sam Stranger"


def test_recruiter_label_scan_skips_a_thread_the_owner_started(client_and_user: tuple[Any, int]) -> None:
    client, _user_id = client_and_user
    _FakeGmailClient.raw_messages = {
        "m1": _raw_message("m1", "t1", 1764590400000, OWNER, "Checking in", "Any update on your opening?"),
    }

    response = client.post("/api/lead-suggestions/gmail-recruiter-label", json={"use_ai": False})

    assert response.status_code == 201, response.get_json()
    body = response.get_json()
    assert body["people"] == 0
    assert body["skipped"]["started_by_you"] == 1


def test_rescanning_an_overlapping_window_does_not_duplicate(client_and_user: tuple[Any, int]) -> None:
    client, _user_id = client_and_user
    _FakeGmailClient.raw_messages = {
        "m1": _raw_message("m1", "t1", 1764590400000, "Rita Recruiter <rita@agency.example>", "Staff role?", "Open to a chat?"),
    }

    first = client.post("/api/lead-suggestions/gmail-recruiter-label", json={"use_ai": False})
    second = client.post("/api/lead-suggestions/gmail-recruiter-label", json={"use_ai": False})

    assert (first.get_json()["added"], first.get_json()["refreshed"]) == (1, 0)
    assert (second.get_json()["added"], second.get_json()["refreshed"]) == (0, 1)
    assert len(inbox_tab(client, "unclassified")["suggestions"]) == 1


def test_recruiter_label_scan_rejects_an_unauthenticated_google_account(client_and_user: tuple[Any, int]) -> None:
    client, _user_id = client_and_user
    _FakeGmailClient.auth_error = NotAuthenticatedError("Google is not connected for this account.")

    response = client.post("/api/lead-suggestions/gmail-recruiter-label", json={})

    assert response.status_code == 401
    assert "Google" in response.get_json()["error"]


# ai: claude-sonnet-5-5 | 2026-12-18
def test_recruiter_label_scan_skips_a_message_trashed_mid_scan(client_and_user: tuple[Any, int]) -> None:
    client, _user_id = client_and_user
    _FakeGmailClient.raw_messages = {
        "m1": _raw_message("m1", "t1", 1764590400000, "Rita Recruiter <rita@agency.example>", "Staff role?", "Open to a chat?"),
        "m2": _raw_message("m2", "t2", 1764590500000, "Sam Stranger <sam@agency.example>", "We're hiring", "Principal role"),
    }
    _FakeGmailClient.get_errors = {"m1": 404}  # trashed between the list call and the fetch

    response = client.post("/api/lead-suggestions/gmail-recruiter-label", json={"use_ai": False})

    assert response.status_code == 201, response.get_json()
    assert [s["counterpart_name"] for s in inbox_tab(client, "unclassified")["suggestions"]] == ["Sam Stranger"]


def test_recruiter_label_scan_still_fails_on_a_rate_limit(client_and_user: tuple[Any, int]) -> None:
    client, _user_id = client_and_user
    _FakeGmailClient.raw_messages = {
        "m1": _raw_message("m1", "t1", 1764590400000, "Rita Recruiter <rita@agency.example>", "Staff role?", "Open to a chat?"),
    }
    _FakeGmailClient.get_errors = {"m1": 429}

    response = client.post("/api/lead-suggestions/gmail-recruiter-label", json={"use_ai": False})

    assert response.status_code == 502  # a partial scan on a rate limit would hide the shortfall
    assert inbox_tab(client, "unclassified")["suggestions"] == []


def test_recruiter_label_scan_rejects_an_invalid_lookback(client_and_user: tuple[Any, int]) -> None:
    client, _user_id = client_and_user

    response = client.post("/api/lead-suggestions/gmail-recruiter-label", json={"lookback_days": 0})

    assert response.status_code == 400
