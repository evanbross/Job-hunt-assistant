# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-12-13
"""Row objects for tests that don't touch the database: a JobRow, StageRow, UserAccountRow or
DuplicateCandidate with every column filled with a neutral default, so a test
names only the fields it is about. Fake repositories that keep their jobs as
dicts return them through these, as the real repository returns rows."""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime
from typing import Any, cast

from backend.rows.browser_capture_queue import CaptureQueueRow
from backend.rows.career_sites import CareerSiteSourceRow
from backend.rows.contact_employment_history import ContactEmploymentHistoryRow
from backend.rows.contacts import ContactRow, OutreachContact
from backend.rows.email_sources import EmailSourceRow
from backend.rows.extension_tokens import ExtensionTokenRow
from backend.rows.interactions import InteractionRow
from backend.rows.jd_health_check_targets import JdHealthCheckTargetRow
from backend.rows.jobs import CompanyHistoryRow, DuplicateCandidate, JobRow
from backend.rows.lead_suggestions import UnclassifiedSuggestion
from backend.rows.outreach_batches import OutreachBatchRow
from backend.rows.penalty_rules import PenaltyRuleRow
from backend.rows.relevance_feedback import RelevanceFeedbackRow
from backend.rows.stages import StageRow
from backend.rows.user_accounts import UserAccountRow
from backend.scoring.duplicate_matching import candidate_from_job_row

_FOUND_AT = datetime(2026, 1, 15, 12, 0, tzinfo=UTC)

_JOB_DEFAULTS: dict[str, Any] = {
    "id": 1,
    "user_id": 1,
    "dedup_key": None,
    "company": None,
    "company_normalized": "",
    "job_title": None,
    "url": None,
    "source": None,
    "origin": "manual",
    "raw_jd_snippet": None,
    "job_description": None,
    "summary_html": None,
    "industry_summary": None,
    "linkedin_ai_insight": None,
    "fit_score": None,
    "fit_reasoning": None,
    "job_queue_status": "triage",
    "certainty_level": None,
    "certainty_score": None,
    "certainty_reason": None,
    "on_sheet": 0,
    "duplicate_hint": None,
    "duplicate_of_id": None,
    "dismissed_duplicate_ids": None,
    "sender_email": None,
    "capture_label": None,
    "skip_reason": None,
    "skip_feedback": None,
    "skip_mismatch_reasons": None,
    "import_warnings": None,
    "snoozed_until": None,
    "notes": None,
    "salary_min": None,
    "salary_max": None,
    "unreachable_since": None,
    "next_follow_up": None,
    "detail_revision": 0,
    "date_posted": None,
    "found_at": _FOUND_AT,
    "found_at_has_time": True,
}


def job_row(**fields: Any) -> JobRow:
    """A JobRow with *fields* over the defaults. An unknown field raises TypeError."""
    return JobRow(**{**_JOB_DEFAULTS, **fields})


# ai: claude-sonnet-5-5 | 2026-12-13
def company_history_row(**fields: Any) -> CompanyHistoryRow:
    """A CompanyHistoryRow with *fields* over the jobs defaults. A field the class
    doesn't have raises TypeError, as for job_row."""
    names = {field.name for field in dataclasses.fields(CompanyHistoryRow)}
    if unknown := fields.keys() - names:
        raise TypeError(f"CompanyHistoryRow has no field {sorted(unknown)}")
    merged = {**_JOB_DEFAULTS, **fields}
    return CompanyHistoryRow(**{name: merged[name] for name in names})


def duplicate_candidate(**fields: Any) -> DuplicateCandidate:
    """A DuplicateCandidate with *fields* over the defaults. is_req_closed, unless
    given, is the row's own req-closed mark, as get_duplicate_candidates computes it."""
    if "is_req_closed" in fields:
        is_req_closed = fields.pop("is_req_closed")
        return DuplicateCandidate.from_job_row(job_row(**fields), is_req_closed=is_req_closed)
    return candidate_from_job_row(job_row(**fields))


# ai: claude-opus-5-5 | 2026-12-13
def stage_row(**fields: Any) -> StageRow:
    """A StageRow (an 'applied' stage of job 1) with *fields* over the defaults."""
    defaults: dict[str, Any] = {
        "id": 1,
        "user_id": 1,
        "job_id": 1,
        "status": "applied",
        "date": "2026-01-15",
        "notes": None,
        "created_at": _FOUND_AT,
    }
    return StageRow(**{**defaults, **fields})


# ai: claude-opus-5-5 | 2026-12-13
def user_account_row(**fields: Any) -> UserAccountRow:
    """A registered, active UserAccountRow with *fields* over the defaults."""
    defaults: dict[str, Any] = {
        "id": 1,
        "email": "owner@example.com",
        "password_hash": "hash",
        "updated_at": _FOUND_AT,
        "name": None,
        "pending_email": None,
        "verification_token_hash": None,
        "verification_purpose": None,
        "verification_expires_at": None,
        "must_complete_setup": False,
        "bootstrap_password_pending": False,
        "deletion_requested_at": None,
        "role": "user",
        "disabled_at": None,
        "created_at": _FOUND_AT,
        "last_login_at": None,
        "terms_accepted_version": None,
        "terms_accepted_at": None,
        "session_version": 1,
    }
    return UserAccountRow(**{**defaults, **fields})


# ai: claude-opus-5-5 | 2026-12-13
def career_site_source_row(**fields: Any) -> CareerSiteSourceRow:
    """An enabled, automatic CareerSiteSourceRow with *fields* over the defaults."""
    defaults: dict[str, Any] = {
        "id": 1,
        "user_id": 1,
        "name": "Acme careers",
        "url": "https://acme.example/careers",
        "enabled": 1,
        "collection_mode": "automatic",
        "detected_platform": None,
        "last_captured_at": None,
        "recapture_interval_days": 7,
        "created_at": None,
        "next_scan_offset": 0,
        "needs_attention": 0,
        "attention_reason": None,
    }
    return CareerSiteSourceRow(**{**defaults, **fields})


# ai: claude-sonnet-5-5 | 2026-12-13
def email_source_row(**fields: Any) -> EmailSourceRow:
    """An enabled sender_email EmailSourceRow with *fields* over the defaults."""
    defaults: dict[str, Any] = {
        "id": 1,
        "user_id": 1,
        "name": "Greenhouse",
        "match_type": "sender_email",
        "match_value": "jobs@greenhouse.io",
        "subject_filter_mode": None,
        "subject_filter_value": None,
        "subject_filter_match_mode": "text",
        "enabled": 1,
    }
    return EmailSourceRow(**{**defaults, **fields})


# ai: claude-sonnet-5-5 | 2026-12-13
def capture_queue_row(**fields: Any) -> CaptureQueueRow:
    defaults: dict[str, Any] = {
        "id": 1,
        "user_id": 1,
        "url": "https://example.com/jobs/1",
        "site_name": "Example",
        "status": "pending",
        "purpose": "import",
        "job_id": None,
        "source_id": None,
        "origin": "manual",
        "origin_detail": "",
        "retry_count": 0,
        "created_at": "2026-01-15T12:00:00+00:00",
        "updated_at": "2026-01-15T12:00:00+00:00",
        "error_msg": "",
    }
    return CaptureQueueRow(**{**defaults, **fields})


# ai: claude-sonnet-5-5 | 2026-12-14
def unclassified_suggestion(**fields: Any) -> UnclassifiedSuggestion:
    defaults: dict[str, Any] = {
        "id": 1,
        "source": "linkedin_messages",
        "external_ref": "person:sam-s",
        "status": "unclassified",
        "detection": None,
        "reason": None,
        "counterpart_name": "Sam Stranger",
        "counterpart_profile_url": None,
        "contact_id": None,
        "job_id": None,
        "conversation_title": None,
        "role_guess": None,
        "hiring_company_guess": None,
        "recruiter_company_guess": None,
        "first_message_at": "2026-01-15T12:00:00+00:00",
        "last_message_at": "2026-01-15T12:00:00+00:00",
        "message_count": 1,
        "messages": [],
        "imported_at": "2026-01-15T12:00:00+00:00",
        "decided_at": None,
        "contact_position": None,
        "contact_company": None,
    }
    return UnclassifiedSuggestion(**{**defaults, **fields})


# ai: claude-sonnet-5-5 | 2026-12-14
_CONTACT_DEFAULTS: dict[str, Any] = {
    "id": 1,
    "full_name": "Jane Doe",
    "profile_url": None,
    "position": "",
    "connected_on": None,
    "company_normalized": "",
    "company_raw": "",
    "normalized_title": "",
    "interested": None,
    "recruiter_type": None,
    "decided_by": None,
    "notes": None,
    "outreach_draft": None,
    "phone": None,
    "keep_informed": False,
    "source": "linkedin_import",
}


def contact_row(**fields: Any) -> ContactRow:
    defaults: dict[str, Any] = {
        **_CONTACT_DEFAULTS,
        "user_id": 1,
        "dedup_key": "jane doe",
        "imported_at": "2026-01-15T12:00:00+00:00",
        "outreach_draft_staged_at": None,
    }
    return ContactRow(**{**defaults, **fields})


def outreach_contact(**fields: Any) -> OutreachContact:
    defaults: dict[str, Any] = {**_CONTACT_DEFAULTS, "emails": [], "outreach": [], "last_outbound_at": None}
    return OutreachContact(**{**defaults, **fields})


# ai: claude-sonnet-5-5 | 2026-12-15
def employment_history_row(**fields: Any) -> ContactEmploymentHistoryRow:
    defaults: dict[str, Any] = {
        "id": 1,
        "contact_id": 1,
        "company": "Watchfire",
        "title": "Engineer",
        "start_date": None,
        "end_date": None,
        "source": "manual",
        "captured_at": "2026-01-01T00:00:00+00:00",
    }
    return ContactEmploymentHistoryRow(**{**defaults, **fields})


# ai: claude-sonnet-5-5 | 2026-12-15
def penalty_rule_row(**fields: Any) -> PenaltyRuleRow:
    defaults: dict[str, Any] = {
        "id": 1, "rule_text": "on-site", "penalty_points": 5, "enabled": 1, "scope": "any",
    }
    return PenaltyRuleRow(**{**defaults, **fields})


# ai: claude-sonnet-5-5 | 2026-12-15
def relevance_feedback_row(**fields: Any) -> RelevanceFeedbackRow:
    defaults: dict[str, Any] = {
        "id": 1, "sender_email": "jobs@example.com", "subject_pattern": "", "is_relevant": 1,
        "source_name": "Example", "created_at": "2026-01-01T00:00:00+00:00",
    }
    return RelevanceFeedbackRow(**{**defaults, **fields})


# ai: claude-sonnet-5-5 | 2026-12-15
def jd_health_target_row(**fields: Any) -> JdHealthCheckTargetRow:
    defaults: dict[str, Any] = {
        "id": 1, "platform": "greenhouse", "label": "Example", "url": "https://example.com/jobs",
        "enabled": 1, "created_at": "2026-01-01T00:00:00+00:00",
    }
    return JdHealthCheckTargetRow(**{**defaults, **fields})


# ai: claude-sonnet-5-5 | 2026-12-15
def extension_token_row(**fields: Any) -> ExtensionTokenRow:
    defaults: dict[str, Any] = {
        "id": 1, "user_id": 1, "token_prefix": "jha_abcd", "label": "Laptop",
        "created_at": "2026-01-01T00:00:00+00:00", "last_used_at": None, "expires_at": None,
        "revoked_at": None,
    }
    return ExtensionTokenRow(**{**defaults, **fields})


# ai: claude-sonnet-5-5 | 2026-12-15
def outreach_batch_row(**fields: Any) -> OutreachBatchRow:
    defaults: dict[str, Any] = {
        "id": 1, "user_id": 1, "template_id": 1, "use_ai": False, "current_contact_id": 1,
        "remaining_contact_ids": [], "obt_claimed_contact_id": None, "total_count": 1,
        "completed_count": 0, "started_at": "2026-01-01T00:00:00+00:00",
        "updated_at": "2026-01-01T00:00:00+00:00",
    }
    return OutreachBatchRow(**{**defaults, **fields})


# ai: claude-sonnet-5-5 | 2026-12-15
def interaction_row(**fields: Any) -> InteractionRow:
    defaults: dict[str, Any] = {
        "id": 1, "contact_id": 1, "job_id": None, "occurred_at": "2026-01-01T00:00:00+00:00",
        "channel": "email", "direction": "outbound", "kind": "message", "summary": None,
        "body_html": None, "source": "manual", "external_ref": None, "response_received_at": None,
        "created_at": "2026-01-01T00:00:00+00:00",
    }
    return InteractionRow(**{**defaults, **fields})


# ai: claude-sonnet-5-5 | 2026-12-15
_DEFAULTS_BY_ANNOTATION: dict[str, Any] = {"int": 0, "str": "", "bool": False, "float": 0.0}


def row_of[RowT](row_class: type[RowT], **fields: Any) -> RowT:
    """A *row_class* row built from *fields*, every other field filled with a
    neutral default (None where the field admits it) -- for test fakes that keep
    their rows as small dicts and hand the class back."""
    values: dict[str, Any] = {}
    for field in dataclasses.fields(cast("Any", row_class)):
        annotation = str(field.type)
        if "None" in annotation.split(" | "):
            values[field.name] = None
        elif annotation.startswith("list["):
            values[field.name] = []
        elif annotation == "datetime":
            values[field.name] = datetime(2026, 1, 1, tzinfo=UTC)
        else:
            values[field.name] = _DEFAULTS_BY_ANNOTATION[annotation]
    return row_class(**{**values, **fields})
