# Job Hunt Assistant

A full-stack, multi-tenant web app that runs a job search end to end. It pulls postings
from email alerts, company career sites, job boards and the browser; uses an LLM to
extract, de-duplicate and score each one against your profile and resume; and helps with
what comes after: cover letters, application answers, contacts and recruiter follow-up.

It's in daily use for my own search, and it's built to be hosted for other users as well.

**Stack:** React + TypeScript (Vite) · Python / Flask · PostgreSQL with row-level
security · Celery + Redis · Claude API (OpenAI and Ollama supported) · Playwright ·
Chrome extension · Docker + Caddy

---

## What it does

### Collects postings from everywhere
- **Gmail job alerts.** Scans alert and digest emails from configured senders, and has
  an LLM pull out each posting's company, title and link.
- **Career sites.** Scans company job pages on Greenhouse, Lever, Ashby and Workday on a
  schedule (Playwright for JavaScript-rendered sites), and expands board URLs to every
  matching posting.
- **Job boards.** Runs board searches, including a Wellfound scraper.
- **Browser extension.** Captures a posting from any page, which covers sites with no
  public API. It also records LinkedIn messages for outreach tracking and autofills
  application forms from a saved answer bank.

### Turns raw postings into a ranked queue
- **One schema, no duplicates.** Every source is normalized into a single job record.
  Duplicates are merged by posting identity and fuzzy company matching, so a job seen
  in three places shows up once.
- **Validation.** Checks for closed requisitions, workplace type (remote, hybrid,
  on-site) and citizenship requirements. Configurable auto-reject rules drop jobs that
  can never fit.
- **Fit scoring.** An LLM scores each job 0–100 against your candidate profile and
  resume. Penalty rules deduct points for unwanted terms ("hybrid" −25, for example),
  and low-certainty scores are re-judged.
- **Triage that learns.** Emails the parser isn't sure about go to a review panel.
  Marking a sender as a job source or as noise is remembered for future scans.

### Helps with the application
- **Cover letters.** Generated from the job description and your resume, with a phrase
  book and learning from your edits, and exported as Word documents.
- **Resume tailoring and application answers.** Tailors your resume to a posting and
  keeps a bank of reusable answers to common application questions.
- **Contacts and leads.** Imports contacts and scores recruiters for outreach. Tracks
  leads, call notes and follow-ups, and sends a follow-up digest email.
- **Voice and natural-language questions.** Answers questions like "how many
  applications did I send last week?" The LLM only classifies intent and writes SQL.
  The SQL is validated by a parser-based guard (sqlglot) and run on a read-only role,
  and the answer sentence is built deterministically, so the model never makes up
  numbers.

---

## How it's built

```
 Gmail ─┐                                    ┌─> Job queue (React UI, live via WebSocket)
 Career sites ─┼─> ingest ─> LLM extract ─> dedupe/validate ─> LLM fit score ─┤
 Job boards ─┤      (Celery workers on Redis)                    └─> cover letters, leads, outreach
 Extension ─┘
```

- **Front end.** React 18 + TypeScript SPA built with Vite, with Vitest and React
  Testing Library tests.
- **API.** Flask app factory with one blueprint per feature area and Swagger docs
  (flasgger).
- **Data.** PostgreSQL behind a repository layer. The app connects as its own role, never
  as the table owner, so **row-level security isolates every user's data on every
  query**. Migrations run at startup, and backups and data export are built in.
- **Background work.** Celery workers and beat schedules run scans, scoring and digests.
  A WebSocket pushes queue changes to the UI.
- **AI providers.** A single client wraps Anthropic (the default), OpenAI and local
  Ollama models. Each account brings its own API keys, stored encrypted.
- **Security.** Session and extension-token auth, registration invites, rate limiting,
  an audit log, encryption-key rotation, and SSRF-safe URL fetching.
- **Deployment.** Docker images behind Caddy. The production compose file keeps Redis
  and the workers on an internal network with no route to the internet (see
  [deploy/README.md](deploy/README.md)).

### Built with AI coding agents
The whole app was developed with Claude Code and Codex, under a shared, multi-file
standards system (the sibling **Dev-Standards** repo, loaded through
[CLAUDE.md](CLAUDE.md) and [AGENTS.md](AGENTS.md)) that covers Python, Flask,
React/TypeScript, database, testing and infrastructure practices. Code quality comes
from:

- **AI-to-AI review.** Recurring full-codebase reviews and triage plans are kept in
  [docs/](docs/).
- **About 2,000 pytest tests** run against a real PostgreSQL database (no mocked DB),
  plus Vitest suites for the front end and the extension.
- **A pre-push quality gate** that runs ruff, ESLint, the TypeScript type-check, Vitest,
  the build and pytest, choosing the checks each push's changes need.

---

## Getting started

### Prerequisites
- Python 3.14+ and [uv](https://docs.astral.sh/uv/)
- Node.js 18+
- PostgreSQL (local, or managed such as Neon)
- The sibling `infra` repo for Redis and the dev Caddy (see Backend below)

### Google Cloud setup (for Gmail scanning)

1. In [Google Cloud Console](https://console.cloud.google.com), create a project (or use
   an existing one) and enable the **Gmail API** under **APIs & Services → Library**.
2. Under **APIs & Services → Credentials**, create an **OAuth 2.0 Client ID** of type
   **Desktop app**. Download the JSON, rename it `google_credentials.json`, and put it in
   `credentials/`.
3. Under **OAuth consent screen**, set the user type to **External**, fill in the
   required fields, and add your Gmail address as a **Test user**. Add the
   `https://www.googleapis.com/auth/gmail.modify` scope. The desktop app also uses
   `gmail.send` to send mail from your own account; a hosted deployment uses its SMTP
   relay instead (see `backend/email/gmail_scopes.py`).

### Backend

`uv sync` below resolves `zt-common` (shared Caddy-registration/SMTP code) as an
editable path dependency at `../infra/zt-common` — i.e. a sibling checkout of
[shared-infra](https://gitlab.com/EvanRoss/shared-infra), not a package `uv` can fetch on
its own. Clone it next to this repo first:

```bash
git clone https://gitlab.com/EvanRoss/shared-infra.git ../infra
```

For local dev, whatever commit that checkout is on is what you run against. A release
build pins it instead: `ZT_COMMON_REVISION` at the repo root names the exact shared-infra
commit `scripts/release.py build` checks out and ships (CI's pytest/pip-audit jobs check
out the same commit), so the same app commit is always tested and released against the
same zt-common code. Bump it when shared-infra changes something this app depends on.

```bash
cd job-hunt-assistant

# Install Python dependencies
uv sync

# Copy and fill in environment variables
cp .env.example .env

# Generate the two required secrets and paste them into .env
python scripts/manage_secrets.py generate
```

Edit `.env` and set at least:
```
FLASK_SECRET_KEY=<from the generate command>
SETTINGS_ENCRYPTION_KEY=<from the generate command>
POSTGRES_HOST / POSTGRES_PORT / POSTGRES_DB / POSTGRES_SSLMODE
POSTGRES_USER / POSTGRES_PASSWORD          # the role that owns the tables
POSTGRES_APP_USER / POSTGRES_APP_PASSWORD  # a separate role the app serves as
```

The app serves requests as `POSTGRES_APP_USER`, never as the table owner, so
Postgres row-level security applies to every request. Pick any new user name and a
long random password; the app creates that role itself when it migrates at startup.
It refuses to start if the two are the same role (see `deploy/README.md`,
"Database roles and migrations").

The app **refuses to start** without strong values for those two (a missing,
example, or short value is an error). Everything else is optional. AI provider
keys are entered per account in the app (Settings), not in `.env`. For local
development you can set `APP_ENV=development` to have a missing
`FLASK_SECRET_KEY` generated for you. See
[docs/secrets-and-key-rotation.md](docs/secrets-and-key-rotation.md) for
rotating either secret.

### App login

The whole app sits behind a login screen backed by the database (an
`user_accounts` table, not an env var). Registration is open — the first time
you load the app, use the "Create account" link on the login page to set
your email and password; there's nothing to configure in `.env` for this.

On a brand-new database the app also creates a bootstrap admin
(`admin@localhost`) so you can sign in before email is configured. Its
password is **random and shown once in the server log at first start** (look
for "ONE-TIME password"); it is never a fixed value. A deployment that
provisions the account can set `BOOTSTRAP_ADMIN_PASSWORD` (12+ characters)
instead. You are required to replace both the email and the password before
anything else works.

If you're locked out (forgot a password and can't reach "Change password"
because you can't log in), run:

```bash
uv run python scripts/reset_login_account.py <email>
```

This deletes that one account so you can register again with the same
email. It doesn't touch any other accounts on the instance.

### Frontend

```bash
cd frontend
npm install
```

### Quality gate (pre-push hook)

The GitLab CI workflow is disabled to save shared-runner minutes, so the same checks run
locally on every push instead. Enable the hook once per clone (and run `npm install` in
`browser-extension/` too, for its tests):

```bash
git config core.hooksPath .githooks
```

Each push then runs `scripts/check.py`, which picks the checks the push's changes need
(ruff, frontend lint/type-check/Vitest/build, extension Vitest, pytest) using the CI
jobs' own `rules: changes:` paths from `.gitlab-ci.yml`. A failure blocks the push;
`git push --no-verify` overrides it for that one push. pytest needs the local test
Postgres running, as it does for any test run.

Run it by hand any time:

```bash
uv run python scripts/check.py         # what differs from upstream
uv run python scripts/check.py --all   # everything
```

---

### Running the app

#### Development

Terminal 1 — Flask backend:
```bash
cd job-hunt-assistant
uv run python app.py
```

Terminal 2 — Vite dev server:
```bash
cd job-hunt-assistant/frontend
npm run dev
```

Open [http://localhost:5174](http://localhost:5174). API calls are proxied to Flask on port 5004.

#### Production (single server)

Build the frontend once:
```bash
cd job-hunt-assistant/frontend
npm run build
```

Then run only Flask — it serves the built frontend:
```bash
cd job-hunt-assistant
uv run python app.py
```

Open [http://localhost:5004](http://localhost:5004).

### Connecting Gmail (first run)

1. Start the app and open it at **`http://localhost:5004`** (not `jha.localhost` or `127.0.0.1` — see below)
2. You'll see a **"Connect Google Account"** banner at the top
3. Click the button — it generates an OAuth URL and redirects you to Google
4. Grant access to Gmail
5. Google redirects back to `http://localhost:5004/api/auth/google/callback`
6. Your token is saved, encrypted, to your account in the database (`google_oauth_tokens`)
7. The banner disappears — you're ready to scan

Google can only redirect back to the registered `localhost` callback, and your app login
cookie belongs to whichever hostname you signed in on. Connecting from any other hostname
is refused up front with a link to the `localhost` URL. Once connected, you can use the
app from any hostname again.

The token is long-lived (refreshed automatically). You only need to do this once.

---

## Project layout

```
job-hunt-assistant/
├── app.py               # Desktop launcher: dev server, Vite, Celery, schedulers
├── wsgi.py              # Production entry point (gunicorn)
├── config.py            # Configuration constants
├── web/                 # Flask app factory, request guards, serving, Swagger
├── routes/              # One Flask blueprint per feature area
├── backend/
│   ├── db/              # Repositories, migrations, row-level security, backups
│   ├── email/           # Gmail client, LLM email parsing, classification
│   ├── scanning/        # Career-site and board scanners, imports, schedulers
│   ├── scoring/         # Fit scoring, de-duplication, validation, auto-reject rules
│   ├── cover_letter/    # Cover letter generation, phrase book, resume tailoring
│   ├── contacts/        # Contacts import and outreach scoring
│   ├── leads/           # Leads, call notes, follow-up digest
│   ├── voice/           # Natural-language / voice queries
│   ├── security/        # Auth tokens, rate limiting, audit log, key rotation
│   ├── ai_provider.py   # Anthropic / OpenAI / Ollama client
│   ├── celery_app.py    # Celery configuration
│   └── tasks.py         # Background tasks
├── frontend/            # React + TypeScript SPA (Vite)
├── browser-extension/   # Chrome extension: capture, autofill, LinkedIn recording
├── deploy/              # Production compose file, Caddyfile, deploy scripts
├── scripts/             # Quality gate, secrets, account maintenance
├── tests/               # pytest suite (real PostgreSQL)
└── docs/                # Architecture notes, plans, code reviews
```

---

## License

Source-available under the [PolyForm Strict License 1.0.0](LICENSE). You may read and
run it for noncommercial purposes; it may not be modified, redistributed or used
commercially without permission. Copyright © 2026 ZombieTech LLC.
