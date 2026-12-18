# TODO

Working backlog for JobHuntAssistant. Mirrored in Claude's session memory
(`project_planned_extension_pagination.md`, `project_planned_env_to_db_config.md`,
`project_last_code_review.md`) — update both when items are added, finished,
or reprioritized.

## Features

- [x] **Recruiter lead tracking, phase 4 (optional live LinkedIn inbox sync)** —
      Phase 1 (Leads tab, call/message/note log, people on a lead, rich-text notes)
      and Phase 2 (call-notes import with confirm-first AI extraction; LinkedIn
      `messages.csv` import into a "Suggested leads" inbox, one suggestion per
      person) built 2026-11-11, used live 2026-11-16. Phase 3 follow-up reminders
      built 2026-11-18: a "needs attention" badge on the Leads tab (follow-up date
      reached or gone quiet, judged on the account's own date from Your Timezone)
      and an opt-in daily email at a chosen local time (Settings > Leads), sent once
      a day by Celery beat. One-thread capture built 2026-11-18 (extension 1.38.0):
      on a LinkedIn conversation the popup's "Capture this conversation" sends the
      messages LinkedIn's page already loaded (MAIN-world recorder, no extra
      requests) into the Suggested inbox, merging with messages.csv imports either
      way round (message refs no longer hash the sender's URL; captured people are
      matched by conversation). Gmail "Recruiter" label import built 2026-12-04:
      a user-applied Gmail label (Settings > Email > "Recruiter Email Label") read
      alongside LinkedIn's import into the same inbox -- "Scan Gmail" on the Leads
      tab groups the label's messages by thread, skips threads the user started or
      with more than one other party, matches senders to Contacts by email address
      (`contact_emails.find_contact_id`), and logs under channel "email" / source
      "gmail" instead of "linkedin" / "linkedin_import". Phase 4 built 2026-12-16
      (extension 1.45.0, branch `evan-recruiter-leads-phase4`, passive only): the
      popup's "Capture recent conversations" on any LinkedIn messaging page sends
      every thread the inbox page already loaded (50 per capture, newest first) to
      the existing capture route -- no request of its own to LinkedIn. Verified live
      2026-12-16 (extension 1.45.2: names and links come from the listed participants
      when a list message's sender has none). Merged to main (found already merged
      2026-12-18).
      Plan and as-built notes: https://claude.ai/artifact/9nzqbq1K8oiRNx3sHgnoEa
- [x] **Typed contact emails (home / work / LinkedIn / other / custom)** — done
      2026-11-22. Replaced `contacts.personal_email` / `email_address` with a
      `contact_email_addresses` table (migrated existing values, then dropped both
      columns), so a contact can hold several typed addresses, including a custom
      label. UI: `ContactEmailsEditor.tsx` / `ContactFields.tsx`.
- [x] **Generic-site pagination in the browser extension** — done 2026-09-29
      (extension v1.25.0). `buildSmartGenericPayload` now clicks through a
      detected "Next page" control (`rel="next"`, then an aria-label match,
      then an exact-text fallback — deliberately not a substring match, so a
      per-card "Read more" toggle can't misfire it) after collecting each
      page, stopping on a stall (no new jobs), no control found, or a
      20-page cap. Scoped to AJAX-paginated sites only, same limitation
      `buildGreenhouseSearchPayload`'s scroll loop already has — a real page
      navigation would tear down the content-script context mid-loop.
- [x] **Semi-automated LinkedIn workforce lookup in the Companies report** —
      done 2026-09-30 (commit `6d5a2e9`). "Open next unclassified on
      LinkedIn (N)" button opens a plain LinkedIn company search in a new
      tab for the user to read and judge themselves, instead of automated
      scraping — avoids the account-restriction and data-reliability risks
      discussed for `docs/contacts-recruiter-classification-plan.md`'s
      Tier 3 idea. A company drops out of the queue on its own as soon as
      its workforce dropdown is set to anything other than "Unknown."
      Tested end-to-end in the browser against the real Contacts/Companies
      data.
- [x] **LinkedIn auto-send outreach batches** — done 2026-12-02. Walks a
      pre-ordered contact queue one profile at a time, staging each contact's
      draft the same way a one-off "Open in LinkedIn" click does, so the
      existing extension claim/paste pipeline needed no batch-specific logic
      of its own. The extension still never clicks LinkedIn's own Send
      button — it only observes whether the user sent or cancelled the
      message and reports that back via `/linkedin-outreach/batch/advance`,
      which personalizes (optionally with AI) and stages the next contact.
      Closed a pre-await race in `reportLinkedInOutreachOutcome` (the content
      script's send/cancel report and the tab closing could both read
      `chrome.storage.session` as still-pending before either cleared it) with
      an in-memory Set claimed before the first `await`. Follow-up same day:
      when the advance call can't reach the app at all (network error or a
      non-2xx reply), notify the user to reopen the app and resume from the
      Contacts tab, instead of silently stranding the batch server-side
      (extension bumped to 1.43.1).
- [x] **Career-site URL testing + real-employer attribution fix** — done
      2026-12-03. A "Test URL" button on the career-site Add/Edit form
      validates a site's URL without a full scan (skips the direct-fetch test
      for `automatic_browser` sources and known bot-blocked hosts like
      LinkedIn, matching what the real scanner already does to avoid 429s).
      Also fixed VC-portfolio/staffing-firm aggregator boards (e.g. Insight
      Partners) silently overwriting the real employer with the board's own
      name: promotion, AI fit-scoring, and dedup matching now prefer the
      per-job employer the scanner already extracts via JSON-LD;
      `career_scan_results` gained its own `company` column so the
      pre-promotion panel shows the same distinction, and job cards now show
      "via &lt;board&gt;" when the board differs from the real employer.
- [x] **Company History follows duplicate chains across name variants** — done
      2026-12-08 (`89ed82a`). A job flagged as a possible duplicate of a job
      filed under another spelling of the company (9538 → 8702 → 8460) now
      shows the whole chain. Missing same-employer spellings go into
      `company_aliases` as they turn up (Fanatics added the same day).
- [x] **"Capture the first N jobs" limit + Eightfold capture** — done
      2026-12-08 (`e8bf883`, extension 1.44.0). One popup setting caps every
      multi-job capture so a 200-role board can't swamp the queue or the AI
      budget; Eightfold boards (Lockheed Martin) are captured through their
      `/api/pcsx` search API.
- [x] **Jobs store when they were found, not just the date** — done 2026-12-08
      (`4b1b453`). `jobs.date_found` (date-only text) replaced by `found_at`
      TIMESTAMPTZ + `found_at_has_time`; "Newest first" sorts by the exact
      time and cards show the local date. Older jobs were converted to noon
      UTC of their date; `scripts/backfill_found_at_times.py` restored real
      times for 5,247 of 7,864 on 2026-12-09 from capture files and email scan
      times. The other 2,617 (hand-entered sheet rows, recruiter leads, jobs
      with no surviving evidence) stay date-only. Backup taken first (R2
      `jha-20261209T135621Z`).
- [x] **"Review Fit with AI" on possible-duplicate cards** — done 2026-12-08
      (`4b1b453`). Fit chat is one `useFitChat` hook shared by the Job Queue,
      Triage and possible-duplicate cards (job 9600 had no button).

## Configuration — eliminate `.env`

Long-term goal: no `.env` file at all, all config in the DB via
`backend/settings_service.py` (`get_setting`/`set_setting`, already backed by
`system_settings`/`user_settings`, optionally scoped per-user). Values that
must stay in `.env` are only the ones needed to *reach* the DB in the first
place (`DATABASE_URL`/`POSTGRES_*`, `SETTINGS_ENCRYPTION_KEY`,
`FLASK_SECRET_KEY`) — everything else is a migration candidate.

**Note (2026-08-25): that three-value bootstrap set is a fixed floor, not
part of the migration scope.** You can't look up a DB-backed setting in a
database you don't yet know how to connect to, or decrypt an encrypted
setting with a key that itself lived in the encrypted table — so
`DATABASE_URL`/`POSTGRES_*`, `SETTINGS_ENCRYPTION_KEY`, and
`FLASK_SECRET_KEY` will always need to come from outside the DB. There is
currently no deployment target beyond the dev machine talking to a hosted
Neon Postgres — no Dockerfile/compose/Procfile/k8s manifest exists for the
app itself (`../infra` is dev-only: Caddy/Redis/MailHog/MinIO). When a real
"live" deployment exists, the fix isn't to keep shipping a committed `.env`
file — it's to have whatever launches the process in production (systemd
`EnvironmentFile=`, a PaaS's config-vars store, a Docker/K8s `Secret` mounted
as env vars) inject those same three variables directly into the
environment; `load_dotenv()` is already a no-op when the vars are already
set, so no code change is needed to support this. A cloud secrets manager
(AWS Secrets Manager, Key Vault, Vault) fetched via an ambient identity is
the more correct answer if this ever grows into multiple hosted
instances/customers, but is more infra than a single-user, single-host,
Neon-backed install currently needs.

- [x] **Finish decoupling SMTP from `.env`.** Done 2026-09-29:
      `smtp_host`/`smtp_port`/`smtp_user`/`smtp_password`/`smtp_use_tls`/
      `smtp_from_address` in `backend/settings_registry.py` now use literal
      defaults (`"localhost"`, `"1025"`, etc.) instead of `config.SMTP_*` —
      `config.py`'s `SMTP_*` constants removed entirely, so `.env`/os.environ
      is no longer read for SMTP at all.
- [x] **Audit remaining `.env` keys** for DB-migration candidates vs.
      bootstrap-only values. Done 2026-09-29. Findings:
      - Already fully migrated to `settings_service` (stale TODO claims to
        the contrary — `data/runtime_config.json` is a one-time legacy
        migration bridge now, not a live config layer): `EMAIL_LOOKBACK_DAYS`,
        `SCANNED_EMAIL_LABEL`, `MOVE_SUCCESSFULLY_PROCESSED_EMAILS`,
        `CANDIDATE_TIMEZONE`, `JOB_IMPORT_LISTENER_*`, `JD_HEALTH_CHECK_*`,
        `ai_provider`/`anthropic_model`/`openai_model`/`ollama_base_url`/
        `ollama_model`.
      - Newly migrated this session: `JOBANNI_SEARCH_URL`/`JOBANNI_MAX_JOBS`
        → `jobanni_search_url`/`jobanni_max_jobs`, and `GREENHOUSE_SEARCH_URL`
        → `greenhouse_search_url` (all per-user, `Job Board Credentials`
        group). `config.py` constants removed; `routes/jobanni.py` and
        `routes/greenhouse.py` read the setting when the request omits
        `search_url`.
      - Dead, removed from `.env.example`: `GOOGLE_SHEETS_ID` (config.py
        never read it).
      - Genuinely still `.env`-sourced but dead-in-practice:
        `CAREER_SITE_SCAN_INTERVAL_MINUTES` — only used for status display
        (`routes/career_sites.py`); the scheduler that would consume it for
        actual scan timing (`start_career_site_scheduler()`) is never called
        anywhere in the app (career-site scans are manual, from the UI
        banner). Left as-is with a clarifying comment in `.env.example`
        rather than removed, since the scheduler code itself is still
        present and could be wired up later.
      - Intentionally still file/env-based bootstrap config, not migration
        candidates: `CANDIDATE_PROFILE_PATH` (legacy one-time migration
        source only, already renamed to make that explicit),
        `COVER_LETTER_PROMPT_PATH`/`FIT_SCORER_PROMPT_PATH` (editable
        template files, not simple values).

## Code review backlog

- [x] Last full review was through `b7eda8b` (2026-08-19). A fresh full
      review ran 2026-09-28 covering everything since
      (`docs/code-review-2026-09-28-full.md`) — all findings fixed and
      committed same day, including a Critical bug (`AIProviderClient` never
      set the row-level-security identity, silently breaking every
      AI-backed feature) found while writing regression tests for the
      review's other fixes.
- [x] A fresh full review ran 2026-10-18 covering `9650e3e..54f2511` plus the
      `../infra` sibling project (`docs/code-review-2026-10-18-full.md`). Two
      High, five Medium, and one Low finding; all fixed (`ea176cf`,
      `38616e0`, plus the extension-harness follow-up below):
      - Fixed: pooled-connection RLS identity fail-open, extension queue
        misclassification after an MV3 worker restart, nullable PATCH 500 on
        `contact_employment_history`, the operator backfill script's
        hardcoded `user_id=1`, the connection pool's fixed size/no-wait
        exhaustion (now configurable + bounded wait, ahead of going
        multi-tenant), the two ruff import-order findings, and the
        lazy-job-detail frontend's missing test coverage (also added vitest +
        React Testing Library as the frontend's test infrastructure, since
        none existed).
      - Follow-up (same review, built after the first pass): a real test
        harness for `browser-extension/background.js` — Node's `vm` module
        running the extension's classic (non-module) scripts in a mocked
        `chrome.*` environment, with a fresh vm context per
        `loadBackgroundScript()` call to simulate an MV3 service-worker
        restart while `chrome.storage.session` persists across it (see
        `browser-extension/test/chromeMock.js`). Added the regression test
        the High finding above was missing — verified it actually fails
        against the pre-fix `_pendingCaptureTabs.has(tabId)` logic, not just
        that it passes against the fix.
      - Deliberately not fixed: the GitLab self-hosted-runner finding — CI
        stays disabled, not spending more GitLab credits on it right now.
      - Next full pass should scope from `38616e0` forward.
- [x] Full reviews on 2026-11-02 (`docs/code-review-2026-11-02-full.md`) and
      2026-11-18 (`docs/code-review-2026-11-18-full.md`, through `5a88f6f`) —
      all findings fixed. 2026-11-18 fixes (`63d0c0a`..`2885779`): sessions end on
      password change/reset (`session_version`), account tokens stored hashed,
      autofill AI gets per-question fact allowlists, setup wizard OpenAI test,
      cached health probes, Tk cleanup; plus "Log out other sessions" and
      extension tokens revoked on password change/reset.
      Next full pass should scope from `2885779` forward.
- [x] **Inconsistent Pydantic validation across route modules.** Done
      2026-09-29: converted every hand-parsed `request.get_json()` route
      across `jobs.py`, `fit.py`, `career_sites.py`, `jd_health_check.py`,
      `cover_letter.py`, `applications.py`, `emails.py`, `settings.py`,
      `setup.py`, `import_.py`, `toptal.py`, `voice.py`, `browser_capture.py`
      to a Pydantic model, using a new shared `invalid_request_response()`
      helper (`backend/utils/utils.py`) for the 400 response — surfaces a
      single hand-written validator's own message directly, falls back to a
      sanitized field-list for everything else. Found and fixed along the way:
      - **Dead route**: `routes/jobs.py::update_job_description` and
        `routes/fit.py::save_job_description` both registered
        `POST /jobs/<id>/description` — Flask/Werkzeug always dispatched to
        `fit.py`'s (registered first in `app.py`), so `jobs.py`'s was
        unreachable (and would have written to the wrong column,
        `raw_jd_snippet` instead of `job_description`, even if it ran).
        Deleted; `fit.py`'s version is now Pydantic-validated and tested
        (it previously had zero test coverage despite being the live route).
      - **SSRF fail-fast gap**: `routes/career_sites.py` and
        `routes/jd_health_check.py` accepted a career-site/canary `url` with
        no `validate_outbound_url` check — not an open vulnerability
        (`CareerSiteScanner` already SSRF-checks via `safe_urlopen` at actual
        fetch time), but an unsafe URL was only ever rejected on the next
        scan instead of immediately at save time. Added the same
        `validate_outbound_url` check `routes/jobanni.py` already used.
      - **Crash-to-400**: `routes/settings.py`'s `create_penalty`/
        `update_penalty` called `int(penalty_points)` with no try/except —
        a non-numeric value raised an uncaught `ValueError`/`TypeError` (500)
        instead of a clean validation error. Fixed as part of the conversion.
      - Deliberately **not** converted, with reasons left in-code:
        `routes/import_.py::import_and_queue_all_jobs` (forwards its body to
        `queue_import_capture()`, also called from a non-Flask listener
        thread with a raw dict — the browser extension's live capture
        payload shape isn't fully enumerable, so strict validation risks
        silently breaking a legitimate capture); `routes/settings.py`'s
        `update_system_settings` (already validates against the live
        `SYSTEM_SETTING_KEYS` set from `settings_registry.py` — a
        `RootModel` wrapper would just re-implement the same check with no
        real benefit).
      - `routes/settings.py::update_config`'s `ollama_base_url` handling
        (SSRF check via a raw `session.get("user_id")` peek so it still runs
        with no logged-in session, matching `routes/jobanni.py`'s pattern
        from the earlier config-migration session) was deliberately left
        hand-parsed rather than folded into the Pydantic model — verified
        via `tests/test_ssrf_protection.py`, unchanged and still passing.
- [ ] Still open (carried over, not re-checked since the 2026-09-28 pass):
      - ~~No frontend automated tests~~ — partially addressed 2026-10-18:
        vitest + RTL added as real test infra (see
        `frontend/src/test/setup.ts`), with coverage for
        `useLazyJobDetail`/`JobCard`/`TriagePanel`'s lazy-detail fetch. Most
        of the frontend (`LoginPage.jsx` and everything else) still has zero
        test coverage — only verified via production build + manual smoke
        test.
      - ~~No extension test harness~~ — addressed 2026-10-18: vitest +
        a Node `vm`-based chrome mock (`browser-extension/test/chromeMock.js`)
        now covers `background.js`'s queued-capture/payloadReady handling.
        Since 2026-10-23 `content.js` parsers are covered too, through a
        per-test JSDOM loader (`browser-extension/test/contentHarness.js`):
        Amazon, Clera, Elastic, Greenhouse, iCIMS, Phenom, Work at a Startup.
        RobertHalf, Oracle Fusion and the other site parsers still aren't.
      - ~~Shallow generated Swagger docs~~ — fixed 2026-10-18: request-body
        schemas are now read from each route's real Pydantic model (`$ref`
        into a generated `definitions` section) instead of a generic
        optional object, and a route's docstring (where present) becomes its
        `description`. See `app.py`'s `_extract_request_model` and
        `tests/test_swagger_docs.py`.
      - ~~No test coverage for `GET /api/jobs/company-counts` /
        `get_company_counts()`~~ — resolved 2026-10-24: both are gone; each
        Job Queue page now carries its cards' company summaries
        (`backend/job_queue_company_summary.py`, `count_by_company()`),
        covered by `tests/test_job_queue_listing.py`.

## Typed row classes (repositories return dataclasses, not dicts)

Rows live in `backend/rows/`; the `Repositories` TypedDict in `backend/db/__init__.py`
types each converted key and pyright checks every field read. Recipe, gotchas and
history: memory `project_row_classes.md`. Each table: branch `evan-<table>-row`, row
class + Protocol + consumers + contract test, full gate (`scripts/check.py --all`),
then commit, push and merge.

- [x] pyright gate; `jobs` (JobRow, DuplicateCandidate and the nine narrowed queries);
      `application_stages`; `user_accounts`; `career_site_sources`; `email_sources`
      `browser_capture_queue` (all 2026-12-13); `lead_suggestions`, `contacts` and `outreach_templates` (2026-12-14).
- [x] 2026-12-15: `contact_employment_history`, `relevance_feedback`, `penalty_rules`,
      `outreach_batches`, `leads`, `job_contacts`, `jd_health_check_targets`,
      `interactions`, `extension_tokens`, `email_subject_rules`, `career_rejection_rules`,
      `career_scan_results`, `career_scan_failures`, `cover_letter_phrases`,
      `import_repair_history`, `jd_health_check_results`, `audit_log`; then
      `registration_invites`, `application_profile`, `company_aliases`,
      `job_status_history`, `contact_emails`, `job_sightings`, `google_tokens`,
      `candidate_profiles`; then `task_failures`, `backup_runs`, `application_answers`,
      `resumes`, `scanned_emails`.
- [x] 2026-12-15, last batch: `stage_statuses`, `companies.report`, `title_rules.titles_report`.
      Every repository now returns typed rows (the `jobs` repository's remaining
      `_row_to_dict` calls feed its row classes). Left as is: `settings`/`system_settings`
      (return strings) and the two digest logs (return bools).

## Performance

- [x] **Browser-extension job import is slow during de-dupe/matching.** Noted
      2026-12-07, fixed 2026-12-08 (branch `evan-faster-import-dedup`). Profiled
      read-only on the live account (7,800 jobs): every saved job re-read the
      whole jobs table with `SELECT *` (~60 MB, ~4 s), appended it to the batch's
      own snapshot, and ran the duplicate check and same-posting scan over both
      copies -- ~7 s per job, all under the per-user duplicate-check lock, so
      concurrent batches queued behind each other. The check itself spent two
      thirds of its time re-normalizing company names (~450k regex calls) and the
      rest in `urlparse`. Now: `JobsRepository.get_duplicate_candidates()` reads
      only `JobColumns.duplicate_candidate()` (~0.2-0.5 s), `save()` reads it live
      once, `run_import_task` takes the duplicate original from `duplicate_of_id`
      instead of a per-batch snapshot, and `_company_core` / `posting_identity` /
      `is_non_posting_url` are cached. ~0.6 s per job (≈1.3 s for the first after
      a worker restart). The 9 other duplicate-check callers (email scan,
      career-site scans, board search, re-evaluate, job edit, rescan, post-repair
      recheck) use the narrow read too.

## Data quality / known issues

- [x] **Possible duplicates overwrote the job they fuzzy-matched.** Present
      since 2026-06-22 (`26fec22`); removed 2026-12-08 (`1f7d684`). An import
      whose listing fuzzy-matched an existing job and had a longer description
      wrote that description (and a fresh score) over the existing job instead
      of saving a possible_duplicate row. Found via applied job 8083 (Lockheed
      Martin Sr. Software Engineer), which took an unrelated posting's JD;
      restored 2026-12-09 from its Eightfold URL (the user's hand-edited
      Nov 19 JD is lost). Audit 2026-12-09: 210 jobs whose JD names a
      different URL; 148 same role (link only), 62 a different role. Re-fetched
      35 applied/active/junk ones from their own URLs; #8910's junk title set
      from its JD; #147 linked to CVS req R0829340 (410 Gone). 17 skipped
      jobs left as-is.
      - [ ] Check the ~30 jobs queued for browser capture by that re-fetch
        (#4525, #8053, Cisco 1684-1721, Insight Global 3456-4034, #7328,
        #2814, #8940, #9049, #1325, #4408, #5269, Wellfound #342/#1771/#1772)
        got real JDs once the extension worked through the queue.
      - [ ] #1972 (applied, Imagine Pediatrics) and #7324 (CVS) are closed
        postings whose JD is now the closed page -- run "Scan closed reqs".
      - [ ] Unfixable without a source: #145 (applied CVS, no URL at all);
        #9359/#9360 (Clera digest tracker links that land on a Clera promo
        page, not a posting).
- [x] **Re-fetch from URL saved non-posting pages as the JD.** Fixed
      2026-12-09 (`9ec7688`). `scan_single_job_url` now raises on a redirect
      to a sign-in page (Wellfound), a closed Greenhouse job landing on its
      board, and a Phenom "job has been filled" page, so Re-fetch falls back to
      a browser capture instead of scoring the page.
      - [x] A closed posting (Greenhouse job off its board, Phenom "filled" notice)
        used to be queued for browser capture, which opened a tab for nothing. Done
        2026-12-18: the scanner raises `PostingClosedError`, Re-fetch answers 409
        and records the job as req_closed (`record_closed_req_if_active`, same rules
        as the closed-req scan: a resolved sheet job or an already-skipped queue
        job is left alone). Sign-in walls still fall back to a browser capture.

- [x] **Repeat captures are sightings, not second job rows.** Done 2026-11-15
      (branch `evan-job-sightings`). A capture naming a posting already tracked
      (same URL or site job ID) now records a `job_sightings` row on that job
      (email scan/rescan, manual paste, extension capture) instead of inserting
      an auto-skipped/possible-duplicate copy; cards and the lead drawer show
      "Seen N more times". Sign-in/search-page URLs are dropped at capture
      (`non_posting_url` warning). `jobs.insert()` now rolls back to a savepoint
      on a lost race instead of discarding the caller's transaction.
      One-time migration (`backend/db/same_posting_merge.py`, runs on the next
      migrate while `JOBS_URL_UNIQUE_INDEX` is missing): dry run against the live
      DB on 2026-11-15 found 671 copies to fold into sightings, 36 stale
      `company_normalized='unitedstatesremote'` values to repair, 14 sign-in/
      shared-search URLs and 4 other-company URLs to drop. Take a backup first.
      - [x] Reviewed the 3 pairs it left alone (same LinkedIn posting on the
        sheet twice, both applied) on 2026-11-17. Cresta 791/1425 kept as two
        real applications (re-applied 4 months later, duplicate flag dismissed).
        Orkes 1632 → 1528 and ByteHire 1453 → 925 merged with
        `scripts/merge_worked_on_pair.py` (both application timelines kept on
        one row); Orkes's auto "ghosted 08-04" stage on 1632 dropped so the
        07-06 rejection stays current, plus a misattributed history row (328).
        Backup taken first (R2 `jha-20261117T164146Z`).
      - [x] Live DB schema drift fixed in the same branch: `application_stages.job_id`
        was `bigint` with no FK to `jobs`, so deleting a job orphaned its stages
        (2 rows, jobs 19/32). `_align_application_stages_job_id` (schema.py) deletes
        orphans, retypes to `INTEGER` (dropping/recreating `latest_application_stage`
        around it), adds the `ON DELETE CASCADE` FK, and drops the redundant
        `fk_stage_status` that lacked `ON UPDATE CASCADE`.
- [x] **Duplicate `(user_id, url)` job rows cleaned up.** Done 2026-09-30.
      217 of 221 duplicate-URL groups merged (445 rows deleted), reassigning
      `application_stages`/`job_status_history`/`browser_capture_queue` rows
      and repointing `duplicate_of_id` references to the survivor before
      deleting losers. 4 groups deliberately left unmerged:
      - A Greenhouse search-results URL and a Glassdoor "recruiter matches"
        redirect URL — each shared by genuinely *different* jobs, not
        duplicates; the capture step grabbed a generic/search link instead
        of the specific job page. `JOBS_URL_UNIQUE_INDEX`
        (`backend/db/schema.py`) can't be created while these exist, and
        likely never can as a plain per-URL constraint without a fix to stop
        the scraper from saving a generic link as a job's URL in the first
        place.
      - A LinkedIn "saved job reminder" URL and a second LinkedIn job URL
        (`.../jobs/view/4472284063/`) — see the JYMBII mis-pairing bug below;
        these are a symptom of it, not independent duplicates, so merging
        them would have wrongly conflated distinct real jobs.
- [x] **Fixed: digest email parser reused one fallback URL across distinct
      jobs.** Done 2026-09-30 (commit `e2c4626`). `fallback_job_url()` in
      `backend/email/email_parser.py` scanned the whole email body for the
      first job-board-shaped URL whenever the LLM left a job's `url` empty —
      called once per job, so every URL-less job in one digest email
      collided on the same salvaged URL. Fixed by tracking URLs already
      handed out within a single `parse()` call (`used_urls`) and skipping
      them; a later job is left with an empty URL (low certainty) rather
      than a wrong, confident duplicate. Regression tests added in
      `tests/test_email_parser_normalization.py`.
- [ ] **Unresolved: LinkedIn JYMBII digest parser occasionally mis-pairs a
      job's title/company text with a *different* job's URL.** Found
      2026-09-30 while investigating two leftover duplicate-URL rows (jobs
      5297/5310, `.../jobs/view/4472284063/`). Both came through
      `_parse_linkedin_jymbii_jobs()` (confirmed via its hardcoded
      `certainty_reason` string) with title "Backend Software Engineer
      (Java, API)" / company "Wiraa" — consistent with the LinkedIn page's
      own chrome at that URL ("No longer accepting applications," "Report
      this job," "Referrals... at Wiraa by 2x"), so likely correct — but the
      `job_description`/`raw_jd_snippet` body contains an unrelated Coinbase
      "Staff Software Engineer / Agentic AI" JD paragraph, and each row's
      `capture_label` (= its originating email's subject) names a third,
      also-unrelated company ("Radar", "Thyme Care"). Root cause suspected
      in `_HTMLTextExtractor` (`backend/email/gmail_client.py`) — a
      stack-based href/anchor-text pairing that's vulnerable to
      malformed/overlapping `<a>` tags in LinkedIn's auto-generated email
      HTML — but not reproducible or fixable with confidence since raw email
      bodies aren't retained (`scanned_emails.raw_body`). Affects ~2 rows out
      of ~4400; the fit scorer's own reasoning already catches the resulting
      title/description mismatch and triages both low, so practical impact
      is cosmetic only. Deliberately left unfixed (both the extractor and
      the 2 affected rows) — not reproducible, too rare to justify a
      speculative change to shared HTML-parsing code every email source
      depends on. Revisit only if it recurs with retained raw content to
      test a fix against.

## Cloud deployment

- [ ] **Make the app deployable as a hosted multi-user service.** Full plan in
      `docs/cloud-deployment-readiness-plan.md` (2026-11-05): production runtime
      (app factory, gunicorn, Celery beat, Redis-backed task state, migrate as a
      release step), remaining single-machine assumptions, Google restricted-scope
      verification, email/DNS/extension store, backups/monitoring, legal.
      Done so far (2026-11-06): 1.1 app factory, 1.2 gunicorn, 1.3 standalone
      listener, 1.4 Celery beat, 1.5 per-process state into Redis, 1.6 migrate
      step + two DB roles, 1.7 Dockerfile + read-only containers + health probes,
      2.1 read-only role password, 2.2 disk writes + APP_MODE, 2.3 profile file sync
      off when hosted, 2.4 Ollama SSRF, 2.5 (2026-11-07) no browser on the server:
      hosted Wellfound to the extension, server Greenhouse/Jobanni scans retired,
      Chromium out of the image, 2.6 (2026-11-07) voice query can't switch the RLS
      identity (guard verified + real-Postgres contract tests), 2.7 (2026-11-07)
      one public URL (APP_BASE_URL from APP_DOMAIN) for links/OAuth/listener, hosted
      startup fails on localhost or a missing frontend build. Phase 2 complete.
      Phase 3 (Google OAuth verification, transactional email, DNS, extension
      store) is mostly external accounts and approvals. 4.6 (2026-11-07) invite-only
      registration done (on by default; Settings > System > Invites). 4.1/4.2
      (2026-11-07) off-site backups: nightly pg_dump encrypted with age to an S3
      bucket from the maintenance worker, restore + verify commands, key custody
      documented. Restore drill PASSED 2026-11-16: the live Neon project's R2
      backup (jha-20261116T215243Z) restored into an empty Postgres 18, migrated
      with current code, `backup verify` clean (RLS armed, every secret decrypts),
      all 43 tables present with counts matching live less post-backup activity.
      4.2 (2026-11-08) every secret can come from a file (`NAME_FILE`, Docker/K8s
      secrets; backend/secret_files.py). R2 bucket `jha-backups` set up 2026-11-07.
      4.3 (2026-11-08) one stdout log format, Sentry-protocol error tracking with PII
      scrubbing (off without SENTRY_DSN), cron monitors on beat tasks, queue-depth alert.
      4.4 (2026-11-08) scripts/release.py: `build` tests + builds a pushed commit in its
      own worktree and pushes an immutable tag; `deploy` runs deploy/host-deploy.sh over
      ssh (backup, migrate, up --wait). Registry and server still to choose.
      4.5 (2026-11-09) Settings > System > Accounts: list, disable/enable (sessions end at
      once, tokens + scheduled work stop), resend registration link, per-account failed
      tasks (task_failures via the Celery task_failure signal). Phase 4 code is done;
      what's left is external (Phase 3) and by-hand setup.
