# 🐕 Rescue Dog

Report a dog that needs help (photos, a pin on the map, and a description) so that nearby rescuers can find it, claim it, and post updates until the dog is safe.

- **Backend:** Django 6.1 + Django REST Framework, JWT auth (httpOnly refresh cookie), SQLite or PostgreSQL in development, PostgreSQL in production
- **Frontend:** React 19 + Vite + TypeScript, Tailwind CSS, Leaflet/OpenStreetMap, TanStack Query
- Full design: [PLAN.md](PLAN.md)

## Quick start (Windows / PowerShell)

Requires Python 3.12+ and Node 20+.

### 1. Backend (http://127.0.0.1:8000)

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\pip install -r requirements-dev.txt
Copy-Item .env.example .env     # then set SECRET_KEY (command to generate one is in the file)
.\.venv\Scripts\python manage.py migrate
.\.venv\Scripts\python manage.py seed_demo     # demo users + 6 sample reports around Manila
.\.venv\Scripts\python manage.py runserver
```

### 2. Frontend (http://localhost:5173)

```powershell
cd frontend
npm install
npm run dev
```

The Vite dev server forwards `/api` and `/media` to Django, so the browser sees a single origin (no CORS setup needed in development).

### Optional: PostgreSQL instead of SQLite

Production should always use PostgreSQL. To run it locally too (requires Docker Desktop):

```powershell
docker compose up -d db
```

Then set this in `backend/.env` and run `migrate` again:

```
DATABASE_URL=postgres://rescuedog:rescuedog-dev-only@localhost:5432/rescuedog
```

### Demo accounts (created by `seed_demo`, development only)

| Email | Role |
|---|---|
| `reporter@demo.local` | Verified reporter |
| `rescuer@demo.local` | Verified rescuer (can claim reports) |
| `admin@demo.local` | Staff, can use `/admin/` |

All three use the password `rescue-demo-123`. The command refuses to run when `DEBUG=False`.

In development, emails (verification and password reset) are printed in the Django terminal. Copy the link from there.

## Useful URLs

| URL | What |
|---|---|
| http://localhost:5173 | The app |
| http://127.0.0.1:8000/api/docs/ | Interactive API docs (Swagger) |
| http://127.0.0.1:8000/admin/ | Django admin: approve rescuers, moderate reports and flags |

## Tests and API checks

```powershell
cd backend
.\.venv\Scripts\python -m pytest
```

There are 530 tests:
- **Auth** (`accounts/tests.py`): cookie refresh and rotation, logout blacklisting, email verification, password reset, no role escalation.
- **Reports** (`reports/tests.py`): photo checks and EXIF removal, location blurring, contact-detail privacy, claim conflicts and limits, the status workflow, rescue proof and admin checks, flag auto-hide.
- **Security** (`tests/test_security.py`): security headers, login lockout, rate limits, every protected endpoint refusing anonymous calls, forged tokens, clients trying to set protected fields, injection-style query strings, oversized or fake uploads, unsafe production settings.
- **Permission matrix** (`tests/test_permissions_matrix.py`): every endpoint called as anonymous, unverified, another reporter, the owner, another rescuer, the handling rescuer and an admin, with the exact status code each must get; who sees exact locations and contact details; and that the permission hints the web app uses to show buttons always match what the API allows.
- **Deploy config** (`tests/test_deploy_config.py`): Vercel Blob photo storage, and how settings resolve on Vercel with the Supabase pooler.
- **API contract** (`tests/test_api_contract.py`): the OpenAPI schema is valid, documents exactly the expected endpoints, has no PUT, and matches real responses.

Other checks (CI runs all of them):

```powershell
.\.venv\Scripts\ruff check .
```

```powershell
.\.venv\Scripts\python manage.py spectacular --validate --fail-on-warn --file openapi.yaml
```

```powershell
.\.venv\Scripts\pip-audit -r requirements.txt
```

In the frontend, `npm run build` type-checks and builds, and `npm audit --omit=dev` checks dependencies.

### Continuous integration

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs on every push to `main` and on every pull request:

| Job | Checks |
|---|---|
| API | ruff lint · migrations up to date · all tests **on PostgreSQL 17** · OpenAPI schema validation · `check --deploy` with production settings (any warning fails) · `pip-audit` |
| Web | `npm ci` · type-check and build · `npm audit` |

Dependabot ([`.github/dependabot.yml`](.github/dependabot.yml)) opens weekly pull requests for outdated or vulnerable dependencies.

## Deployment (Vercel + Supabase)

[`vercel.json`](vercel.json) deploys one Vercel project with two services on one origin:

| Path | Goes to |
|---|---|
| `/api/...` (API, and the admin at the `ADMIN_URL` you choose, which must start with `api/`) | Django (`backend/`, `config.wsgi:application`) |
| `/static/...` (admin and API-docs files) | Django, served by WhiteNoise |
| everything else | the React app (`frontend/`), falling back to `index.html` for app routes |

- **Database:** Supabase Postgres through the transaction pooler (port 6543). The app uses its own role, `rescuedog_app`, and its own schema, `rescuedog`, so its tables are not exposed through Supabase's Data API. On port 6543 the settings turn off persistent connections and server-side cursors.
- **Photos:** a public Vercel Blob store (`config/storage.py`). Connecting the store to the project sets `BLOB_READ_WRITE_TOKEN`, which turns it on. The web app shrinks photos to 1600 px before upload because Vercel refuses request bodies over 4.5 MB.
- **Hosts, CSRF origins, `FRONTEND_URL`, proxy count, rate-limit cache:** worked out from Vercel's own variables (`VERCEL`, `VERCEL_URL`, `VERCEL_PROJECT_PRODUCTION_URL`). Rate-limit counts live in a database cache table, so every serverless instance shares them.

Project environment variables:

| Variable | Value |
|---|---|
| `SECRET_KEY` | a long random string (sensitive) |
| `DATABASE_URL` | `postgres://rescuedog_app.<project-ref>:<password>@aws-1-<region>.pooler.supabase.com:6543/postgres` (sensitive) |
| `DEBUG` | `False` |
| `ADMIN_URL` | e.g. `api/manage-<random>/` |
| `MAIL_BACKEND`, `MAIL_HOST`, `MAIL_PORT`, `MAIL_USER`, `MAIL_PASSWORD`, `MAIL_USE_TLS`, `DEFAULT_FROM_EMAIL` | your SMTP provider. Until they are set, emails only go to the function logs. |

Run migrations whenever models change (session pooler, port 5432):

```powershell
$env:DATABASE_URL = "postgres://rescuedog_app.<project-ref>:<password>@aws-1-<region>.pooler.supabase.com:5432/postgres"; $env:DB_CACHE = "True"; .\.venv\Scripts\python manage.py migrate; .\.venv\Scripts\python manage.py createcachetable
```

## How it works

**Roles:** anyone can browse the map. Signed-in users with a verified email can post reports. **Rescuers** are approved by an admin: the user applies through `POST /api/v1/auth/rescuer-applications/`, and an admin uses the **Approve** action in Django admin.

**Report lifecycle:** `open → claimed → en_route → rescue_pending → rescued → closed`, plus `not_found` (reopen or close), `duplicate`, and `closed`. Only one rescuer can claim a report: the database row is locked during the claim, and a second rescuer gets a 409. Each rescuer can have at most 5 active claims. Every change is written to the report's timeline.

**Checked rescues:** a rescuer can't simply mark a dog rescued. They press **Dog rescued: send proof photo** and upload a photo of the dog safe with them (`POST /reports/{id}/report-rescue/`). The report becomes "Rescued, awaiting check" and stays on the map. Admins see it under **Rescues to check** in the app (or in Django admin) next to the original photo, then either:
- **confirm** it (`confirm-rescue/`): the report becomes `rescued` and leaves the map, or
- **send it back** with a reason (`reject-rescue/`): the report returns to the rescuer as `claimed`, and they can send a better photo.

The map shows only `open`, `claimed`, `en_route` and `rescue_pending` reports.

**Privacy**
- Photos are opened with Pillow, size-checked, and re-encoded as fresh JPEGs with random file names. This removes EXIF metadata (including the phone's GPS position) and neutralizes fake image files.
- Guests and ordinary users see the location snapped to a grid of about 500 m, with no landmark or address. Verified rescuers, the reporter, and admins see the exact spot.
- The reporter's phone and email are shown only to the rescuer who claimed the report, and to admins.
- API responses are sent with `Cache-Control: no-store`, so browsers and proxies never keep per-user data.

**Accounts and login**
- Passwords are hashed with Argon2.
- The access token is kept only in memory (15 minutes). The refresh token is an httpOnly, SameSite cookie that rotates on every use, and old tokens are blacklisted.
- 5 failed logins for the same email from the same IP lock that combination for 1 hour (django-axes). Admin logins are covered too.
- Rate limits: login 5/min, registration 10/hour, new reports 10/hour, flags 30/hour.

**Browser protections**
- A strict Content-Security-Policy on both the API and the built frontend: only the app's own scripts and styles, no inline scripts, and the pages can't be framed. The API docs page alone allows inline styles, because Swagger UI needs them.
- Permissions-Policy, X-Frame-Options: DENY, nosniff, Referrer-Policy, and Cross-Origin-Opener-Policy headers.
- The Swagger UI files are served locally, not from a CDN. In production only staff logged into the admin can open the API docs.

**Production**
- With `DEBUG=False` the app turns on HSTS, SSL redirect, secure cookies, and TLS to the database.
- `python manage.py check --deploy` also warns about this project's own unsafe settings: the default `/admin/` path, SQLite in production, CORS open to every site, or a non-HTTPS frontend URL.
- Set `TRUSTED_PROXY_COUNT` when running behind a load balancer, so rate limits and lockouts see the real client IP.
- Reports can be flagged; three flags from different users hide a report until a moderator reviews it.

## Project layout

```
backend/
  config/        settings (all from env vars), urls, security-header middleware, test_settings
  accounts/      custom User (email login), auth API, rescuer applications, lockout response, deploy checks
  reports/       DogReport, ReportPhoto, ReportUpdate, Flag; images.py (safe uploads),
                 geo.py (nearby search), workflow.py (status rules), seed_demo command
  tests/         cross-cutting security and API-contract tests
frontend/src/
  api/           axios client (token refresh), React Query hooks, types
  lib/           auth context, labels/colours
  components/    Layout, badges, report card, map pins
  pages/         MapHome, NewReport, ReportDetail, MyReports, Auth pages
```

## Progress against the plan

| Milestone | Status |
|---|---|
| M0 Project setup | ✅ Done |
| M1 Auth | ✅ Done: register, verify email, log in/out, refresh, password reset, `/me` |
| M2 Reports API | ✅ Done: create with photos, filters, nearby/bbox search, detail, admin |
| M3 Map + reporting UI | ✅ Done: map home with filters, report form, detail page, my reports |
| M4 Rescuer flow | 🟡 Claim, status, and timeline done in the API and UI. **To do:** rescuer application page, profile page (home base and radius), "nearby" dashboard |
| M5 Notifications + moderation | 🟡 Flagging and auto-hide done. **To do:** email alerts, in-app notifications, releasing stale claims after 24 hours |
| M6 Hardening + deployment | 🟡 PostgreSQL support, CSP and security headers, login lockout, Argon2, CI, Dependabot, a full role-by-endpoint permission matrix, Vercel Blob photo storage, and deployment to Vercel + Supabase are done. **To do:** 2FA for admins |
