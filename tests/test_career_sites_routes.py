# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-sonnet-5 | 2026-09-29
"""routes/career_sites.py write routes -- create/update career site, create/
update career rejection rule, reject a scan result, and set a scan result's
tracking status. Covers the 2026-09-29 Pydantic validation cleanup, including
the new validate_outbound_url fail-fast check on career-site URLs (previously
only enforced at actual scan/fetch time via safe_urlopen)."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any

import pytest
from flask import Flask

from backend.db import DuplicateCareerSiteUrlError
from backend.rows.career_rejection_rules import CareerRejectionRuleRow
from backend.rows.career_scan_results import CareerScanResultRow
from backend.rows.career_sites import CareerSiteSourceRow
from routes.career_sites import career_sites_bp
from tests.row_factories import career_site_source_row, row_of

_TEST_USER_ID = 1


class FakeConnection:
    def commit(self) -> None:
        pass


# ai: claude-sonnet-5 | 2026-11-29 -- insert() now raises
# DuplicateCareerSiteUrlError on a url already held by this user, mirroring
# the real repository's unique-index-backed check (see
# backend/db/repositories/career_site_sources.py).
class FakeCareerSitesRepo:
    def __init__(self) -> None:
        self.rows: dict[int, dict[str, Any]] = {
            5: {"id": 5, "name": "Acme", "url": "https://acme.example/jobs"}
        }
        self._next_id = 6

    def insert(self, user_id: int, fields: dict[str, Any]) -> int:
        url = fields.get("url")
        if any(row["url"] == url for row in self.rows.values()):
            raise DuplicateCareerSiteUrlError(str(url))
        row_id = self._next_id
        self._next_id += 1
        self.rows[row_id] = {"id": row_id, **fields}
        return row_id

    # ai: claude-opus-5-5 | 2026-12-13 -- reads return CareerSiteSourceRow, like the real repository
    def get_by_id(self, user_id: int, source_id: int) -> CareerSiteSourceRow | None:
        row = self.rows.get(source_id)
        return career_site_source_row(**row) if row else None

    def get_by_url(self, user_id: int, url: str) -> CareerSiteSourceRow | None:
        for row in self.rows.values():
            if row["url"] == url:
                return career_site_source_row(**row)
        return None

    def update(self, user_id: int, source_id: int, fields: dict[str, Any]) -> None:
        self.rows[source_id].update(fields)


class FakeRejectionRulesRepo:
    def __init__(self) -> None:
        self.rows: dict[int, dict[str, Any]] = {}
        self._next_id = 1

    def insert(self, user_id: int, fields: dict[str, Any]) -> int:
        row_id = self._next_id
        self._next_id += 1
        self.rows[row_id] = {"id": row_id, **fields}
        return row_id

    def get_by_id(self, user_id: int, rule_id: int) -> CareerRejectionRuleRow | None:
        row = self.rows.get(rule_id)
        return row_of(CareerRejectionRuleRow, **row) if row else None

    def update(self, user_id: int, rule_id: int, fields: dict[str, Any]) -> None:
        self.rows[rule_id].update(fields)


class FakeScanResultsRepo:
    def __init__(self) -> None:
        self.rows: dict[int, dict[str, Any]] = {9: {"id": 9, "tracking_status": "New"}}

    def get_by_id(self, user_id: int, row_id: int) -> CareerScanResultRow | None:
        row = self.rows.get(row_id)
        return row_of(CareerScanResultRow, **row) if row else None

    def update(self, user_id: int, row_id: int, fields: dict[str, Any]) -> None:
        self.rows[row_id].update(fields)


def _make_app(monkeypatch: pytest.MonkeyPatch, repos: dict[str, Any]) -> Flask:
    app = Flask(__name__)
    app.register_blueprint(career_sites_bp, url_prefix="/api")

    @contextmanager
    def fake_get_repos():
        yield repos

    monkeypatch.setattr("routes.career_sites.current_user_id", lambda: _TEST_USER_ID)
    monkeypatch.setattr("routes.career_sites.get_repos", fake_get_repos)
    monkeypatch.setattr(
        "routes.career_sites.platform_for_site_url", lambda url: "generic"
    )
    return app


# ─── create_career_site ────────────────────────────────────────────────────


def test_create_career_site_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    sites_repo = FakeCareerSitesRepo()
    app = _make_app(monkeypatch, {"career_sites": sites_repo, "conn": FakeConnection()})
    monkeypatch.setattr("backend.utils.url_safety.validate_outbound_url", lambda url: None)
    client = app.test_client()

    response = client.post(
        "/api/career-sites",
        json={"name": "Beta Co", "url": "https://beta.example/careers"},
    )

    assert response.status_code == 201
    data = response.get_json()
    assert data["name"] == "Beta Co"
    assert data["enabled"] == 1
    assert data["collection_mode"] == "automatic"
    assert data["recapture_interval_days"] == 7


# ai: claude-sonnet-5 | 2026-11-29
def test_create_career_site_rejects_a_url_already_added(monkeypatch: pytest.MonkeyPatch) -> None:
    sites_repo = FakeCareerSitesRepo()
    app = _make_app(monkeypatch, {"career_sites": sites_repo, "conn": FakeConnection()})
    monkeypatch.setattr("backend.utils.url_safety.validate_outbound_url", lambda url: None)
    client = app.test_client()

    response = client.post(
        "/api/career-sites",
        json={"name": "Acme Again", "url": "https://acme.example/jobs"},
    )

    assert response.status_code == 409
    body = response.get_json()
    assert body["career_site_id"] == 5
    assert list(sites_repo.rows) == [5]  # no second row was added


def test_create_career_site_rejects_missing_url(monkeypatch: pytest.MonkeyPatch) -> None:
    app = _make_app(
        monkeypatch, {"career_sites": FakeCareerSitesRepo(), "conn": FakeConnection()}
    )
    client = app.test_client()

    response = client.post("/api/career-sites", json={"name": "Beta Co"})

    assert response.status_code == 400
    assert response.get_json()["error"] == "name and url are required"


def test_create_career_site_rejects_unsafe_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """New 2026-09-29 fail-fast check: previously an unsafe url was only
    ever rejected later, at scan time, by CareerSiteScanner's safe_urlopen."""
    app = _make_app(
        monkeypatch, {"career_sites": FakeCareerSitesRepo(), "conn": FakeConnection()}
    )
    client = app.test_client()

    response = client.post(
        "/api/career-sites",
        json={"name": "Internal", "url": "http://127.0.0.1:8000/jobs"},
    )

    assert response.status_code == 400
    assert "url rejected" in response.get_json()["error"]


def test_create_career_site_rejects_invalid_collection_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = _make_app(
        monkeypatch, {"career_sites": FakeCareerSitesRepo(), "conn": FakeConnection()}
    )
    monkeypatch.setattr("backend.utils.url_safety.validate_outbound_url", lambda url: None)
    client = app.test_client()

    response = client.post(
        "/api/career-sites",
        json={
            "name": "Beta Co",
            "url": "https://beta.example/careers",
            "collection_mode": "not_a_mode",
        },
    )

    assert response.status_code == 400
    assert "collection_mode" in response.get_json()["error"]


# ─── dismiss_recapture_reminder ────────────────────────────────────────────


# ai: claude-sonnet-5 | 2026-11-27
def test_dismiss_recapture_reminder_clears_needs_attention(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Dismissing the reminder is also how the user says "I've logged back
    in" after a login-wall flag (backend/db/repositories/career_site_sources.py's
    flag_attention) -- it must resume the normal automatic schedule, not just
    push the recapture clock out."""
    sites_repo = FakeCareerSitesRepo()
    sites_repo.rows[5]["needs_attention"] = 1
    sites_repo.rows[5]["attention_reason"] = "Looks like a login wall"
    app = _make_app(monkeypatch, {"career_sites": sites_repo, "conn": FakeConnection()})
    client = app.test_client()

    response = client.post("/api/career-sites/5/dismiss-recapture")

    assert response.status_code == 200
    assert sites_repo.rows[5]["needs_attention"] == 0
    assert sites_repo.rows[5]["attention_reason"] is None
    assert sites_repo.rows[5]["last_captured_at"]


# ─── update_career_site ────────────────────────────────────────────────────


def test_update_career_site_partial_update(monkeypatch: pytest.MonkeyPatch) -> None:
    sites_repo = FakeCareerSitesRepo()
    app = _make_app(monkeypatch, {"career_sites": sites_repo, "conn": FakeConnection()})
    client = app.test_client()

    response = client.put("/api/career-sites/5", json={"enabled": False})

    assert response.status_code == 200
    data = response.get_json()
    assert data["enabled"] == 0
    assert data["name"] == "Acme"


def test_update_career_site_rejects_unsafe_url(monkeypatch: pytest.MonkeyPatch) -> None:
    sites_repo = FakeCareerSitesRepo()
    app = _make_app(monkeypatch, {"career_sites": sites_repo, "conn": FakeConnection()})
    client = app.test_client()

    response = client.put(
        "/api/career-sites/5", json={"url": "http://169.254.169.254/latest/meta-data/"}
    )

    assert response.status_code == 400
    assert "url rejected" in response.get_json()["error"]


# ai: claude-opus-5-5 | 2026-12-11 -- an edit's own blank rule runs before the shared url check
@pytest.mark.parametrize("url", ["", "   ", None])
def test_update_career_site_rejects_a_blank_url(monkeypatch: pytest.MonkeyPatch, url: str | None) -> None:
    app = _make_app(monkeypatch, {"career_sites": FakeCareerSitesRepo(), "conn": FakeConnection()})

    response = app.test_client().put("/api/career-sites/5", json={"url": url})

    assert response.status_code == 400
    assert response.get_json()["error"] == "url cannot be empty"


def test_update_career_site_404_for_unknown_id(monkeypatch: pytest.MonkeyPatch) -> None:
    sites_repo = FakeCareerSitesRepo()
    app = _make_app(monkeypatch, {"career_sites": sites_repo, "conn": FakeConnection()})
    client = app.test_client()

    response = client.put("/api/career-sites/999", json={"name": "New Name"})

    assert response.status_code == 404


# ─── test_career_site_url ──────────────────────────────────────────────────
# ai: claude-sonnet-5 | 2026-12-03


class _FakeScanner:
    """Stands in for CareerSiteScanner in test_career_site_url -- the route
    only needs scan_site's return/raise shape, not a real network fetch."""

    def __init__(self, outcome: dict[str, Any] | None = None, exc: Exception | None = None) -> None:
        self._outcome = outcome
        self._exc = exc

    def scan_site(self, site_name: str, site_url: str, **kwargs: Any) -> dict[str, Any]:
        if self._exc is not None:
            raise self._exc
        assert self._outcome is not None
        return self._outcome


def test_test_career_site_url_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    app = _make_app(monkeypatch, {})
    monkeypatch.setattr("backend.utils.url_safety.validate_outbound_url", lambda url: None)
    outcome = {
        "jobs": [{"job_title": "Senior Engineer", "confidence_level": "high"}],
        "detected_platform": "greenhouse",
        "next_scan_offset": 0,
    }
    monkeypatch.setattr(
        "routes.career_sites.CareerSiteScanner", lambda: _FakeScanner(outcome=outcome)
    )
    client = app.test_client()

    response = client.post(
        "/api/career-sites/test-url",
        json={"name": "Acme", "url": "https://acme.example/jobs"},
    )

    assert response.status_code == 200
    data = response.get_json()
    assert data["ok"] is True
    assert data["jobs_found"] == 1
    assert data["platform"] == "greenhouse"
    assert "greenhouse" in data["message"]


def test_test_career_site_url_reports_no_jobs_found(monkeypatch: pytest.MonkeyPatch) -> None:
    """A page that fetches fine but yields no parseable listings (e.g. a
    sign-in wall or an unsupported layout) is still a 200 -- ok=False with a
    reason, not an HTTP error."""
    app = _make_app(monkeypatch, {})
    monkeypatch.setattr("backend.utils.url_safety.validate_outbound_url", lambda url: None)
    outcome = {"jobs": [], "detected_platform": "generic", "next_scan_offset": 0}
    monkeypatch.setattr(
        "routes.career_sites.CareerSiteScanner", lambda: _FakeScanner(outcome=outcome)
    )
    client = app.test_client()

    response = client.post(
        "/api/career-sites/test-url",
        json={"name": "Acme", "url": "https://acme.example/careers"},
    )

    assert response.status_code == 200
    data = response.get_json()
    assert data["ok"] is False
    assert "no jobs found" in data["message"]


def test_test_career_site_url_reports_fetch_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    app = _make_app(monkeypatch, {})
    monkeypatch.setattr("backend.utils.url_safety.validate_outbound_url", lambda url: None)
    monkeypatch.setattr(
        "routes.career_sites.CareerSiteScanner",
        lambda: _FakeScanner(exc=ValueError("not a public job board")),
    )
    client = app.test_client()

    response = client.post(
        "/api/career-sites/test-url",
        json={"name": "Acme", "url": "https://acme.example/careers"},
    )

    assert response.status_code == 200
    data = response.get_json()
    assert data["ok"] is False
    assert "not a public job board" in data["message"]


def test_test_career_site_url_rejects_missing_url(monkeypatch: pytest.MonkeyPatch) -> None:
    app = _make_app(monkeypatch, {})
    client = app.test_client()

    response = client.post("/api/career-sites/test-url", json={"name": "Acme"})

    assert response.status_code == 400
    assert response.get_json()["error"] == "url is required"


def test_test_career_site_url_rejects_unsafe_url(monkeypatch: pytest.MonkeyPatch) -> None:
    app = _make_app(monkeypatch, {})
    client = app.test_client()

    response = client.post(
        "/api/career-sites/test-url",
        json={"name": "Internal", "url": "http://169.254.169.254/latest/meta-data/"},
    )

    assert response.status_code == 400
    assert "url rejected" in response.get_json()["error"]


# ai: claude-sonnet-5 | 2026-12-03 -- a LinkedIn career site is configured
# with collection_mode="automatic_browser" because LinkedIn rate-limits/
# blocks a direct server fetch (confirmed live: 429 Too Many Requests); the
# test endpoint must skip the direct fetch for that mode instead of
# reproducing the same block and telling the user their URL is broken.
def test_test_career_site_url_skips_direct_fetch_for_automatic_browser(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = _make_app(monkeypatch, {})
    monkeypatch.setattr("backend.utils.url_safety.validate_outbound_url", lambda url: None)

    def _must_not_be_called() -> _FakeScanner:
        raise AssertionError(
            "direct scan_site() must not be attempted for an automatic_browser URL"
        )

    monkeypatch.setattr("routes.career_sites.CareerSiteScanner", _must_not_be_called)
    client = app.test_client()

    response = client.post(
        "/api/career-sites/test-url",
        json={
            "name": "LinkedIn 1",
            "url": "https://www.linkedin.com/jobs/search/?f_C=12345",
            "collection_mode": "automatic_browser",
        },
    )

    assert response.status_code == 200
    data = response.get_json()
    assert data["ok"] is None
    assert data["skipped"] is True
    assert "browser extension" in data["message"]


def test_test_career_site_url_skips_direct_fetch_for_bot_blocked_host(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The same skip applies via the defensive host fallback even when the
    form still says collection_mode="automatic" -- matches
    run_career_site_scan_task's own _MANUAL_CAPTURE_ONLY_HOSTS check."""
    app = _make_app(monkeypatch, {})
    monkeypatch.setattr("backend.utils.url_safety.validate_outbound_url", lambda url: None)

    def _must_not_be_called() -> _FakeScanner:
        raise AssertionError("direct scan_site() must not be attempted for a bot-blocked host")

    monkeypatch.setattr("routes.career_sites.CareerSiteScanner", _must_not_be_called)
    client = app.test_client()

    response = client.post(
        "/api/career-sites/test-url",
        json={"name": "Wellfound", "url": "https://wellfound.com/jobs"},
    )

    assert response.status_code == 200
    data = response.get_json()
    assert data["ok"] is None
    assert data["skipped"] is True


# ─── career rejection rules ────────────────────────────────────────────────


def test_create_career_rejection_rule_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    rules_repo = FakeRejectionRulesRepo()
    app = _make_app(
        monkeypatch, {"career_rejection_rules": rules_repo, "conn": FakeConnection()}
    )
    client = app.test_client()

    response = client.post(
        "/api/career-rejection-rules", json={"rule_text": "contains 'unpaid'"}
    )

    assert response.status_code == 201
    data = response.get_json()
    assert data["rule_text"] == "contains 'unpaid'"
    assert data["enabled"] == 1


def test_create_career_rejection_rule_rejects_blank_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = _make_app(
        monkeypatch,
        {"career_rejection_rules": FakeRejectionRulesRepo(), "conn": FakeConnection()},
    )
    client = app.test_client()

    response = client.post("/api/career-rejection-rules", json={"rule_text": "   "})

    assert response.status_code == 400
    assert response.get_json()["error"] == "rule_text is required"


def test_update_career_rejection_rule_partial_update(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rules_repo = FakeRejectionRulesRepo()
    rules_repo.rows[1] = {"id": 1, "rule_text": "old", "enabled": 1}
    app = _make_app(
        monkeypatch, {"career_rejection_rules": rules_repo, "conn": FakeConnection()}
    )
    client = app.test_client()

    response = client.put("/api/career-rejection-rules/1", json={"enabled": False})

    assert response.status_code == 200
    assert response.get_json()["enabled"] == 0


# ─── reject_career_scan_result ─────────────────────────────────────────────


def test_reject_career_scan_result_without_rule(monkeypatch: pytest.MonkeyPatch) -> None:
    results_repo = FakeScanResultsRepo()
    app = _make_app(
        monkeypatch,
        {
            "career_scan_results": results_repo,
            "career_rejection_rules": FakeRejectionRulesRepo(),
            "conn": FakeConnection(),
        },
    )
    client = app.test_client()

    response = client.post(
        "/api/career-scan/results/9/reject", json={"reason": "Not a fit"}
    )

    assert response.status_code == 200
    data = response.get_json()
    assert data["row"]["tracking_status"] == "Rejected"
    assert data["created_rule"] is None


def test_reject_career_scan_result_with_rule(monkeypatch: pytest.MonkeyPatch) -> None:
    results_repo = FakeScanResultsRepo()
    rules_repo = FakeRejectionRulesRepo()
    app = _make_app(
        monkeypatch,
        {
            "career_scan_results": results_repo,
            "career_rejection_rules": rules_repo,
            "conn": FakeConnection(),
        },
    )
    client = app.test_client()

    response = client.post(
        "/api/career-scan/results/9/reject",
        json={"reason": "Not a fit", "add_as_rule": True},
    )

    assert response.status_code == 200
    data = response.get_json()
    assert data["created_rule"]["rule_text"] == "Not a fit"


def test_reject_career_scan_result_rejects_missing_reason(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = _make_app(
        monkeypatch,
        {
            "career_scan_results": FakeScanResultsRepo(),
            "career_rejection_rules": FakeRejectionRulesRepo(),
            "conn": FakeConnection(),
        },
    )
    client = app.test_client()

    response = client.post("/api/career-scan/results/9/reject", json={})

    assert response.status_code == 400
    assert response.get_json()["error"] == "reason is required"


# ─── set_career_scan_result_tracking_status ────────────────────────────────


def test_set_tracking_status_applied(monkeypatch: pytest.MonkeyPatch) -> None:
    results_repo = FakeScanResultsRepo()
    app = _make_app(
        monkeypatch, {"career_scan_results": results_repo, "conn": FakeConnection()}
    )
    client = app.test_client()

    response = client.post(
        "/api/career-scan/results/9/tracking-status", json={"status": "Applied"}
    )

    assert response.status_code == 200
    data = response.get_json()
    assert data["tracking_status"] == "Applied"
    assert data["tracking_source"] == "manual_applied"


def test_set_tracking_status_rejects_invalid_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = _make_app(
        monkeypatch,
        {"career_scan_results": FakeScanResultsRepo(), "conn": FakeConnection()},
    )
    client = app.test_client()

    response = client.post(
        "/api/career-scan/results/9/tracking-status", json={"status": "Bogus"}
    )

    assert response.status_code == 400
    assert "status must be one of" in response.get_json()["error"]
