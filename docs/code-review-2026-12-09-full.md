# Job Hunt Assistant code review — 2026-12-09

Reviewed `2dc0ea97c3fce1d25a7e2434393ea1c0806a3530` using the November 18 review as a baseline. This was a risk-based source review of the Flask API, Postgres repositories and schema, Celery task coordination, React UI, browser extension, and deployment and CI configuration. I focused on changes since November 18 and traced the findings below through the relevant callers and state changes.

## Findings

### 1. High — Stopping LinkedIn outreach can be undone by an in-flight advance

The listener commits the current outcome and releases its DB connection before preparing the next draft. If the user clicks Stop during that interval, Stop empties `remaining_contact_ids` but preserves `current_contact_id` so the open tab can finish. The second transaction checks only `current_contact_id`, which still matches, and writes its earlier copy of the remaining list back. The extension then opens the next contact's tab even though the user stopped the batch. AI personalization widens the interval. [Listener](../web/extension_listener.py#L182), [batch service](../backend/contacts/outreach_batches.py#L166), [repository](../backend/db/repositories/outreach_batches.py#L72), [extension](../browser-extension/background.js#L1510)

Persist an explicit stopped state or revision and check it in the same transaction that advances the cursor and stages the next draft. Add a test that stops the batch between the listener's two transactions and verifies that no next draft or profile URL is produced.

### 2. Medium — Repeated outreach outcomes can create duplicate sent records

The first transaction reads the active batch without claiming the outcome. It inserts the outbound interaction and commits while the cursor still points to the same contact. A second report received before the first advances the cursor also passes the check and inserts an interaction. The later conditional cursor update cannot undo an interaction committed in the first transaction. Phase two also stages the next draft before its conditional update and the listener commits even when that update returns `accepted=False`. [Outcome handling](../backend/contacts/outreach_batches.py#L114), [interaction write](../backend/contacts/outreach_drafts.py#L111), [listener commits](../web/extension_listener.py#L182)

Claim each outcome transactionally using the batch ID and step identity before logging it. Preserve a way to resume a claimed transition after a failure, and commit the next draft only when its cursor update succeeds. Exercise duplicate delivery while the first call is between transactions.

### 3. Medium — Editing Applications Sheet notes can replace the job's original discovery timestamp

The sheet's read route fills the Date cell from the latest application stage when available. The edit form sends that cell back even when the user changes only Notes. The update route compares it with the job's UTC discovery date and treats a mismatch as an intentional discovery-date edit. For a job found on December 1 and applied to on December 8, saving notes can replace the actual discovery timestamp with December 8 at noon UTC and change the job's position in newest-first views. Existing timestamp-preservation tests submit the discovery date directly and miss this read-to-write mismatch. [Sheet response](../routes/applications.py#L256), [edit form](../frontend/src/components/ApplicationSheetPanel.tsx#L199), [save request](../frontend/src/components/ApplicationSheetPanel.tsx#L888), [update route](../routes/applications.py#L378), [route tests](../tests/test_applications_routes.py#L198)

Give stage date and discovery date separate fields and send a discovery-date update only on explicit edit. Cover a round trip through GET and PUT for a timed job with a later stage date.

### 4. Medium — Late browser captures can undo LinkedIn pagination progress

The extension records the queue row ID and attempt number and uses them when reporting failures. Successful capture submissions forward the queue URL and source ID, and empty and nonempty import paths can complete queue rows by URL. An empty result from a stale attempt can reset the source offset to zero. A nonempty capture can also finish processing after a later capture: the import route marks the queue row done on dispatch, and each worker batch later writes an offset computed from the source snapshot taken at dispatch. A full 25-link LinkedIn page produces two batches at the current 20-link batch size. If the later batch finishes after a newer capture has advanced the source, it can write the older offset back, repeating pages. [Extension attempt metadata](../browser-extension/background.js#L522), [listener payload](../backend/scanning/import_listener.py#L466), [dispatch and queue completion](../routes/import_.py#L619), [empty capture](../routes/import_.py#L521), [offset calculation](../backend/tasks.py#L892)

Carry the claimed attempt identity through the capture result and advance the source cursor once per accepted capture using a conditional update tied to the page that was requested. Test worker batches finishing out of order and a stale empty result arriving after a newer attempt.

### 5. Medium — A Celery backlog can admit overlapping runs for the same account

The Redis lock serializes the submission check. The check treats a recorded `PENDING` task as inactive after 30 seconds, even when it is still queued. If the workers are busy for longer than the grace period, a second trigger can enqueue the same kind of run and replace the tracked task ID. The original task can still execute when capacity becomes available. Status then follows the replacement while both tasks can do work. [Submission guard](../backend/active_tasks.py#L145), [pending grace](../backend/utils/utils.py#L244), [scan caller](../routes/scan.py#L123)

Track submission and task ownership explicitly so queue delay alone cannot permit another run. Define recovery for a genuinely lost task and test delayed pickup followed by a second submission.

### 6. Low — Date-only jobs display the wrong calendar day in some time zones

The migration and manual-entry helper represent a date-only value as noon UTC and designate it with `found_at_has_time=false`. The shared frontend formatter ignores that flag and applies the viewer's time zone. In `Pacific/Auckland`, the formatter displays a date-only December 9 job as December 10. Cards, history, and the sheet-prefill helper share the formatter. The Leads drawer uses a separate local-date conversion and should follow the same date-only rule. [Date representation](../backend/utils/job_dates.py#L30), [frontend formatter](../frontend/src/utils/dateTimeUtils.ts#L57), [sheet prefill](../frontend/src/utils/sheetUtils.ts#L94), [Leads drawer](../frontend/src/components/leads/LeadDrawer.tsx#L281)

Use the stored UTC calendar date when `found_at_has_time` is false and apply local time conversion to actual timestamps. Carry the flag through any date display that currently receives only the timestamp. Cover a UTC+13 or UTC+14 time zone in the regression test.

## Follow-up review of near-duplicate functions

I compared tokenized Python function bodies in `backend/`, `routes/`, and `web/` and inspected related frontend helpers. I checked the caller contracts for the candidates below. These are source-review findings.

### 7. Low — Five request models repeat outbound URL validation

Career-site creation, career-site URL testing, and JD health-check target creation use identical validation bodies. Both edit models repeat the same outbound URL check and exception conversion, with their own blank-input handling. Reuse a single request-field validator for the URL check and error conversion. Keep each model's existing required-field and whitespace rules, and verify that create, edit, and test requests continue to return their current validation responses. [Career-site validators](../routes/career_sites.py#L1236), [career-site edit](../routes/career_sites.py#L1292), [career-site URL test](../routes/career_sites.py#L1346), [JD health-check validators](../routes/jd_health_check.py#L144), [JD health-check edit](../routes/jd_health_check.py#L195)

### 8. Low — Job repository methods duplicate the guarded update implementation

`update_if_status_in` and `update_if_status_not_in` repeat column allowlisting, company normalization, SQL update assembly, row conversion, and change notification. Keep the named methods so callers can express which statuses allow a write, and share a private implementation that takes the status collection and match mode. The empty inclusion list currently removes the guard, even though the method is documented to update only when the status is in that list. Define and test empty-list behavior explicitly before consolidating. Also verify that a rejected write does not emit a change event. [Exclusion update](../backend/db/repositories/jobs.py#L779), [inclusion update](../backend/db/repositories/jobs.py#L823), [repair callers](../backend/scanning/import_repair.py#L303)

### 9. Low — Two cards independently decide whether the source differs from the employer

`postedViaLabel` and `viaSiteLabel` both trim their inputs, collapse the labels to lowercase ASCII letters and digits, and suppress the source label when one normalized name contains the other. Extract a shared helper that takes the employer and source labels and returns the source when it adds information. Keep the Job Queue card's manual-source check at its call site. Test blank input, equivalent company and source names, and an employer listed on a separate portfolio board. [Job Queue card](../frontend/src/components/JobCard.tsx#L1656), [career-site results](../frontend/src/components/CareerSiteResultsPanel.tsx#L1119)

## Suggested improvements to the shared standards

1. **`DATABASE_STANDARDS.md` — Revalidate before writing after slow I/O.** When a workflow releases its database connection for external work, make the final write conditional on the same operation or attempt still being current and eligible to finish. Commit dependent writes only when that condition succeeds. Claim or deduplicate outcome reports before committing their effects. Findings 1, 2, and 4 show how an older operation can restore a stopped batch, log a duplicate interaction, or overwrite newer pagination progress. [Database standards](../../Dev-Standards/DATABASE_STANDARDS.md#L46)
2. **`TESTING_STANDARDS.md` — Exercise cancellation, duplicate delivery, and delayed pickup.** Extend the failure-ordering section with tests that pause work between transactions, cancel or supersede it, and then let the older operation finish. Also cover duplicate outcome delivery before the first call advances the cursor, and queued work that exceeds the pickup grace period and then runs. Assert against persisted state and subsequent work dispatch. Findings 1, 2, 4, and 5 illustrate these cases. [Testing standards](../../Dev-Standards/TESTING_STANDARDS.md#L151)
3. **`PYTHON_STANDARDS.md` — Define calendar-date semantics alongside UTC timestamps.** Store instants in UTC and preserve user-entered or source-provided date-only values as calendar dates across storage, APIs, and display. Preserve the distinction in the API contract when the storage format uses a timestamp for both. Include a time zone where converting noon UTC changes the calendar day. This addresses finding 6. [Python standards](../../Dev-Standards/PYTHON_STANDARDS.md#L56)
4. **`CODEX_REVIEW_CHECKLIST.md` — Trace editable values from read to write.** Extend C6 to cover existing workflows under review. Follow the stored value through the read response, form initialization, submitted request, and resulting write. Verify that editing an unrelated field preserves the original value. In finding 3, this check would have caught the sheet returning a stage date and writing it back as the job's discovery date. [Review checklist](../../Dev-Standards/CODEX_REVIEW_CHECKLIST.md#L123)

5. **`COMMON_CODING_STANDARDS.md` — Search for near-duplicate behavior before adding or changing a rule.** Compare callers, defaults, errors, and side effects. Reuse a shared helper when the callers implement the same rule and the differences fit a small set of meaningful inputs. Keep caller-specific decisions at the call site and verify each caller's existing contract. This complements the existing guidance on updating sibling duplicates and applies to findings 7–9. [Common coding standards](../../Dev-Standards/COMMON_CODING_STANDARDS.md#L166)

Start with the database and testing standards, which address four of the original six findings.

## Prior review and verification

- The November findings have corresponding changes in the current tree for session invalidation, hashed account tokens, the OpenAI setup check, autofill data minimization, probe caching, and Tk cleanup. I checked the relevant source paths without rerunning their end-to-end scenarios.
- Ran the actual frontend date formatter under Node with `TZ=Pacific/Auckland` and reproduced finding 6. Findings 1–5 are source-traced. The full test suite, live services, browser automation, and dependency advisory scans were outside this review's verification coverage.
- `git diff --check 5a88f6f..HEAD` flagged an existing extra blank line at the end of `backend/utils/request_fields.py`.
