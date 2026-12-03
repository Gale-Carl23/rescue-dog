# 🐕 Rescue Dog

Report a dog that needs help (photos, a pin on the map, and a description) so that nearby rescuers can find it, claim it, and post updates until the dog is safe.

- **Backend:** Django 6.1 + Django REST Framework, JWT auth (httpOnly refresh cookie), SQLite in development, PostgreSQL in production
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

## Tests

```powershell
cd backend
.\.venv\Scripts\python -m pytest
```

There are 33 tests covering auth (cookie refresh and rotation, logout blacklisting, email verification, password reset, throttling, no role escalation) and reports (photo checks and EXIF removal, location blurring, contact-detail privacy, claim conflicts and limits, the status workflow, permissions, flag auto-hide).

```powershell
cd frontend
npm run build
```

`npm run build` type-checks and builds the frontend.

## How it works

**Roles:** anyone can browse the map. Signed-in users with a verified email can post reports. **Rescuers** are approved by an admin: the user applies through `POST /api/v1/auth/rescuer-applications/`, and an admin uses the **Approve** action in Django admin.

**Report lifecycle:** `open → claimed → en_route → rescued → closed`, plus `not_found` (reopen or close), `duplicate`, and `closed`. Only one rescuer can claim a report: the database row is locked during the claim, and a second rescuer gets a 409. Each rescuer can have at most 5 active claims. Every change is written to the report's timeline.

**Privacy and security highlights**
- Photos are opened with Pillow, size-checked, and re-encoded as fresh JPEGs with random file names. This removes EXIF metadata (including the phone's GPS position) and neutralizes fake image files.
- Guests and ordinary users see the location snapped to a grid of about 500 m, with no landmark or address. Verified rescuers, the reporter, and admins see the exact spot.
- The reporter's phone and email are shown only to the rescuer who claimed the report, and to admins.
- Report IDs are UUIDs. The access token is kept only in memory (15 minutes). The refresh token is an httpOnly cookie that rotates on every use, and old tokens are blacklisted.
- Rate limits: login 5/min, registration 10/hour, new reports 10/hour, flags 30/hour.
- Three flags from different users hide a report until a moderator reviews it.
- With `DEBUG=False` the app turns on HSTS, SSL redirect, and secure cookies. Run `python manage.py check --deploy` before going live.

## Project layout

```
backend/
  config/        settings (all from env vars), urls, test_settings
  accounts/      custom User (email login), auth API, rescuer applications
  reports/       DogReport, ReportPhoto, ReportUpdate, Flag; images.py (safe uploads),
                 geo.py (nearby search), workflow.py (status rules), seed_demo command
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
| M6 Hardening + deployment | 🟡 Throttles and secure settings done. **To do:** CSP header, django-axes, CI, Postgres and Cloudinary, deployment |
