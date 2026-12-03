# Rescue Dog — System Plan

A web app where anyone can report a dog that needs help (photo, location on a map, description), and rescuers can see nearby reports, claim one, and update it until the dog is safe.

---

## 1. Goals and scope

**MVP (first release)**
- A reporter posts a dog report with 1–5 photos, a map pin (from GPS or placed by hand), a description, the dog's condition and how urgent it is.
- A rescuer sees open reports on a map and in a list sorted by distance, opens one, gets directions, claims it, and posts status updates.
- The reporter can follow their report's status.
- Admins check that rescuers are real, moderate reports, and handle flagged ones.

**Later**
- Push and SMS alerts for urgent reports near a rescuer
- Merging duplicate reports
- Shelter and organization accounts with teams
- Adoption listings after a rescue
- A mobile app (the API is built so one can be added)

---

## 2. Users and roles

| Role | Can do |
|---|---|
| **Guest** | See the public map of open reports (exact location blurred), read about the project |
| **Reporter** (any signed-in user) | Create reports, add photos and updates to their own reports, edit or delete their own report while it is still `open`, flag reports |
| **Rescuer** (verified by an admin) | Everything a reporter can do, plus see exact locations and the reporter's contact details, claim and unclaim reports, change a report's status, post rescue updates |
| **Admin / Moderator** | Verify rescuers, hide or delete reports, resolve flags, see the audit log (through Django admin) |

New accounts start as reporters. To become a rescuer, a user applies (organization name, ID or proof, service area) and an admin approves them.

---

## 3. Tech stack

| Layer | Choice | Why |
|---|---|---|
| Backend | **Django 5 + Django REST Framework (DRF)** | Built-in admin, ORM, and auth; DRF gives serializers, permissions, throttling, and paging |
| Auth | **djangorestframework-simplejwt** (short-lived access token plus a refresh token that rotates and can be blacklisted) | Works for the web app now and a mobile app later |
| Database | SQLite in development, **PostgreSQL** in production | Postgres handles many users at once; it can add PostGIS later if location queries outgrow simple math |
| Images | **Pillow** (checking and resizing), **django-storages + Cloudinary or S3** in production | Images are not stored on the app server |
| Frontend | **React + Vite** (TypeScript) | A fast, mobile-friendly single-page app |
| Map | **Leaflet + react-leaflet** with OpenStreetMap tiles | Free and needs no API key to start |
| Frontend libraries | React Router, TanStack Query (getting and caching data), react-hook-form + zod (forms), Tailwind CSS, browser-image-compression | |
| Background jobs (later) | Celery + Redis, or django-q2 | Emails, thumbnails, alerts |
| Deployment | Backend on Render or Railway (gunicorn), frontend on Vercel or Netlify, media on Cloudinary | All have free or cheap tiers |

> **Other option:** if you would rather not run two apps, the frontend can use Django templates + HTMX + Leaflet instead of React. The models, security, and API design below stay almost the same. React is recommended because people report from their phones and the map-heavy screens are easier to build in it.

---

## 4. Architecture

```
 ┌─────────────────────────┐        HTTPS/JSON         ┌──────────────────────────────┐
 │  React (Vite) SPA        │ ───────────────────────▶ │  Django + DRF  (/api/...)     │
 │  - Leaflet map           │ ◀─────────────────────── │  - accounts app               │
 │  - Report wizard         │    JWT in Authorization  │  - reports app                │
 │  - Rescuer dashboard     │                          │  - notifications app          │
 └──────────┬──────────────┘                           └──────┬──────────────┬────────┘
            │ map tiles                                         │              │
            ▼                                                   ▼              ▼
   OpenStreetMap / MapTiler                              PostgreSQL     Cloudinary / S3
   Browser Geolocation API                                               (photos)
                                                                  │
                                                     Nominatim (reverse geocoding,
                                                     server-side, cached)  ·  SMTP email
```

### Repository layout

```
rescue-dog/
├── backend/
│   ├── manage.py
│   ├── config/              # settings (base/dev/prod), urls, wsgi/asgi
│   ├── accounts/            # custom User, rescuer applications, auth endpoints
│   ├── reports/             # DogReport, ReportPhoto, ReportUpdate, Flag
│   ├── notifications/       # email and in-app notifications
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── api/             # axios client, endpoint hooks
│   │   ├── components/      # MapView, ReportCard, PhotoUploader, StatusBadge...
│   │   ├── pages/
│   │   └── lib/             # auth context, geo helpers
│   └── .env.example
├── docker-compose.yml       # optional: postgres + redis for local development
├── PLAN.md
└── README.md
```

---

## 5. Data model (Django)

```python
# accounts
class User(AbstractUser):                      # custom user from day one
    email = EmailField(unique=True)            # log in with email
    phone = CharField(blank=True)
    role = CharField(choices=[reporter, rescuer, admin], default=reporter)
    is_verified_rescuer = BooleanField(default=False)
    organization = CharField(blank=True)
    base_latitude / base_longitude = DecimalField(null=True)   # rescuer home base
    service_radius_km = PositiveIntegerField(default=10)

class RescuerApplication(Model):
    user, organization, proof_document (file), message,
    status = pending|approved|rejected, reviewed_by, reviewed_at

# reports
class DogReport(Model):
    id = UUIDField(primary_key=True)           # IDs can't be guessed
    reporter = FK(User)
    description = TextField(max_length=2000)
    condition = CharField(choices=[injured, sick, trapped, abandoned,
                                   stray, puppy_litter, aggressive, other])
    urgency = CharField(choices=[low, medium, high, critical])
    dog_size = CharField(choices=[small, medium, large], blank=True)
    color_markings = CharField(blank=True)
    latitude = DecimalField(max_digits=9, decimal_places=6)
    longitude = DecimalField(max_digits=9, decimal_places=6)
    location_accuracy_m = PositiveIntegerField(null=True)   # from GPS
    address_text = CharField(blank=True)       # reverse-geocoded
    landmark = CharField(blank=True)           # "behind the 7-Eleven, near blue gate"
    status = CharField(choices=STATUS, default="open", db_index=True)
    claimed_by = FK(User, null=True, related_name="claimed_reports")
    claimed_at, rescued_at = DateTimeField(null=True)
    is_hidden = BooleanField(default=False)    # moderation
    created_at, updated_at
    class Meta: indexes on (status, urgency), (latitude, longitude), created_at

class ReportPhoto(Model):
    report = FK(DogReport, related_name="photos")
    image = ImageField(upload_to=random_uuid_path)
    thumbnail = ImageField()
    uploaded_by = FK(User); created_at

class ReportUpdate(Model):                     # timeline and audit trail
    report = FK(DogReport, related_name="updates")
    author = FK(User)
    note = TextField(blank=True)
    status_from, status_to = CharField(blank=True)
    photo = ImageField(null=True)
    created_at

class Flag(Model):
    report, user, reason = spam|fake|duplicate|inappropriate|other,
    details, resolved = BooleanField, unique_together(report, user)

# notifications
class Notification(Model):
    recipient, report, kind, message, is_read, created_at
```

### Report status lifecycle

```
open ──claim──▶ claimed ──▶ en_route ──▶ rescued ──▶ closed
  │                │  ▲         │
  │             unclaim         └──▶ not_found ──▶ open (reopen) / closed
  └──▶ duplicate / closed (reporter or admin)
```
- Only one rescuer can claim a report at a time. Claiming uses `select_for_update()` inside a transaction so two rescuers can't claim it at the same moment.
- A claim with no update for 24 hours goes back to `open` automatically (scheduled job), so dogs don't get stuck.
- Every status change writes a `ReportUpdate` row.

---

## 6. REST API (`/api/v1/`)

### Auth (`accounts`)
| Method | Endpoint | Who | Notes |
|---|---|---|---|
| POST | `/auth/register/` | public | email, password, name |
| POST | `/auth/token/` | public | returns access token (15 min) + refresh token (7 days) |
| POST | `/auth/token/refresh/` | public | the refresh token rotates and the old one is blacklisted |
| POST | `/auth/logout/` | user | blacklists the refresh token |
| GET/PATCH | `/auth/me/` | user | profile, rescuer base location and radius |
| POST | `/auth/password-reset/` + `/confirm/` | public | emailed token |
| POST | `/rescuer-applications/` | user | apply to be a rescuer |

### Reports (`reports`)
| Method | Endpoint | Who | Notes |
|---|---|---|---|
| GET | `/reports/` | public* | filters: `status`, `urgency`, `condition`, `near=lat,lng&radius_km=`, `bbox=minLng,minLat,maxLng,maxLat`; paged. *Guests get locations rounded to about 500 m |
| POST | `/reports/` | user | `multipart/form-data`: fields + `photos[]` (1–5) |
| GET | `/reports/{id}/` | public* | full details; the reporter's contact info is shown only to the claiming rescuer and admins |
| PATCH | `/reports/{id}/` | owner (while `open`) / admin | |
| DELETE | `/reports/{id}/` | owner (while `open`) / admin | soft delete |
| POST | `/reports/{id}/photos/` | owner / claiming rescuer | |
| POST | `/reports/{id}/claim/` | verified rescuer | 409 if already claimed |
| POST | `/reports/{id}/unclaim/` | the claiming rescuer / admin | |
| POST | `/reports/{id}/status/` | claiming rescuer / admin / owner (limited) | `{status, note}`, checked against the allowed transitions |
| GET/POST | `/reports/{id}/updates/` | public read / participants write | timeline |
| POST | `/reports/{id}/flag/` | user | |
| GET | `/reports/mine/` | user | reports I made |
| GET | `/reports/assigned/` | rescuer | reports I claimed |

### Other
| GET | `/notifications/` · POST `/notifications/{id}/read/` | user |
| GET | `/geo/reverse/?lat=&lng=` | user | server-side call to Nominatim, cached, rate-limited |

**Finding nearby reports (MVP, no PostGIS):** filter by a bounding box built from the radius (uses the lat/lng index), then sort by the Haversine distance computed in the database (or in Python for small result sets). Switch to GeoDjango + PostGIS `PointField` once there are thousands of reports.

API docs are generated with **drf-spectacular** (OpenAPI + Swagger UI at `/api/docs/`).

---

## 7. Frontend

### Pages and routes
| Route | Page | Main parts |
|---|---|---|
| `/` | **Map home** | Full-screen Leaflet map, markers colored by urgency, marker clustering, filter chips, "Report a dog" button |
| `/report/new` | **Report wizard** (4 steps, mobile-first) | ① Photos (camera or gallery, compressed in the browser to about 1600px / 1 MB, preview) → ② Location ("Use my location" via the Geolocation API, draggable pin, landmark text, address filled in automatically) → ③ Details (condition, urgency, size, color, description) → ④ Review and submit |
| `/reports/:id` | **Report detail** | Photo gallery, small map, status badge and timeline, "Get directions" (opens Google or Apple Maps with the coordinates, no API key needed), Claim / Update status buttons for rescuers, Flag |
| `/my-reports` | My reports | Status of everything I posted |
| `/rescuer` | **Rescuer dashboard** | Nearby open reports (list + map, sorted by distance and urgency), my claimed reports, quick status update |
| `/rescuer/apply` | Rescuer application | |
| `/login`, `/register`, `/forgot-password` | Auth | |
| `/profile` | Profile | Base location, radius, notification settings |

### Frontend details
- **Auth tokens:** keep the access token in memory only; keep the refresh token in an **httpOnly, Secure, SameSite cookie** that the backend sets on the refresh endpoint, so JavaScript can never read it if an XSS bug slips through. An axios interceptor refreshes the access token on a 401 and retries the request once.
- **Mobile first:** the photo input uses `accept="image/*" capture="environment"`. Large tap targets. Works on slow 3G (compressed images, small JSON).
- **Offline-friendly (later):** a PWA service worker keeps a report saved as a draft if the connection drops and sends it when back online.
- **Accessibility:** form labels, alt text from the description, color plus an icon for urgency (not color alone).

---

## 8. Security

### Authentication and access
- Passwords hashed with Django's PBKDF2 (or Argon2 via `argon2-cffi`) and checked with Django's password validators.
- JWT: 15-minute access tokens, rotating refresh tokens with blacklisting, logout revokes the token.
- **Object-level DRF permissions**: `IsOwnerOrReadOnly`, `IsVerifiedRescuer`, `IsClaimingRescuer`. Every write endpoint checks both the user's role and ownership.
- Rescuer verification is done by a person (an admin), so fake "rescuers" can't get reporters' contact details.
- Email verification required before posting (cuts down spam accounts).

### Privacy
- **Remove EXIF data** from every uploaded photo (it can contain the phone's GPS position, device, and time). The server re-saves each image with Pillow, which also neutralizes images built to attack image parsers.
- The reporter's phone and email are shown **only** to the rescuer who claimed the report and to admins.
- Guests see locations rounded to about 500 m; signed-in rescuers see the exact location.
- UUID primary keys so reports can't be found by counting up IDs.

### Input and file upload
- Serializer validation on everything: lat in [-90, 90], lng in [-180, 180], length limits on text, enum checks.
- Images: allowed types JPEG, PNG, and WebP, checked by actually opening the file with Pillow (not trusting the extension or Content-Type); at most 8 MB per file and 5 files per report; `DATA_UPLOAD_MAX_MEMORY_SIZE` and `FILE_UPLOAD_MAX_MEMORY_SIZE` set; random file names; served from a separate media domain or bucket, never run as code.
- React escapes text by default; never use `dangerouslySetInnerHTML` on user text.
- The ORM only, no raw SQL built from user input.

### Abuse and rate limiting
- DRF throttles: e.g. anonymous users 60/min, signed-in users 120/min, **creating reports 10/hour per user**, login 5/min per IP (plus `django-axes` to lock out repeated failed logins).
- Flagging, with automatic hiding once a report gets N flags from different users, until a moderator reviews it.
- Optional CAPTCHA (hCaptcha or Cloudflare Turnstile) on sign-up if bots show up.

### Platform hardening (production settings)
- `DEBUG=False`, a strict `ALLOWED_HOSTS`, `SECRET_KEY` and database credentials from environment variables (`django-environ`), **never committed**; `.env` in `.gitignore`, `.env.example` committed.
- HTTPS only: `SECURE_SSL_REDIRECT`, `SECURE_HSTS_SECONDS`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`.
- `django-cors-headers` with an **allowlist** containing only the frontend's domain (no `*`).
- Security headers: `X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options: DENY`, and a Content-Security-Policy (`django-csp`) that only allows map tile and Cloudinary domains for images.
- Django admin at a non-default URL, open only to staff accounts, with 2FA (`django-otp`) for admins.
- Dependency scanning: `pip-audit`, `npm audit`, GitHub Dependabot.
- Run `python manage.py check --deploy` in CI.
- Logging for audits (`ReportUpdate`, admin actions), and error tracking with Sentry (with personal data scrubbed).

---

## 9. Outside services

| Service | Used for | Key needed? | Notes |
|---|---|---|---|
| Browser Geolocation API | Reporter's current position | No | Needs HTTPS (localhost is fine in development) |
| OpenStreetMap tiles via Leaflet | Map display | No | Fine for development. For production, use MapTiler, Stadia, or Thunderforest (free tiers) to follow OSM's tile usage policy |
| Nominatim | Reverse geocoding (lat/lng → address) | No | **At most 1 request per second, and it needs an identifying User-Agent.** Call it from the backend only, and cache results |
| Google or Apple Maps deep links | "Get directions" for rescuers | No | `https://www.google.com/maps/dir/?api=1&destination=LAT,LNG` |
| Cloudinary or AWS S3 | Photo storage and thumbnails | Yes | Through `django-storages` |
| SMTP (Gmail app password in development; SendGrid, Mailgun, or Brevo in production) | Verification, password reset, report alerts | Yes | |
| Web Push (VAPID) / Firebase Cloud Messaging | Urgent-report alerts (later) | Yes | |
| Sentry | Error tracking | Yes | Optional |

---

## 10. Notifications

- **Reporter:** email and in-app when their report is claimed, changes status, or the dog is rescued.
- **Rescuers:** when a `high` or `critical` report is created within a rescuer's `service_radius_km` of their base, send an email (in the MVP) or a push notification (later).
- Sent from a background task (`transaction.on_commit` → Celery or django-q2) so the request that creates a report isn't slowed down.

---

## 11. Testing and quality

- **Backend:** pytest + pytest-django, factory_boy; tests for permissions (who can claim, edit, or see contact details), status transitions, two rescuers claiming at once, file upload checks (fake image, too big, EXIF removed), throttling.
- **Frontend:** Vitest + React Testing Library for forms; Playwright for one end-to-end path (report → claim → rescued).
- **CI (GitHub Actions):** ruff + black, eslint + prettier, the tests, `manage.py check --deploy`, `pip-audit`.

---

## 12. Milestones

| # | Milestone | What's done at the end |
|---|---|---|
| **M0** | Project setup | Django project + DRF + custom User + settings split + `.env`; Vite React app; CORS working; README run instructions |
| **M1** | Auth | Register, log in, refresh, log out, `/me`, email verification, password reset |
| **M2** | Reports API | DogReport, ReportPhoto, and ReportUpdate models; create with photos (checked, EXIF removed, thumbnails); list with filters and nearby search; detail; Django admin |
| **M3** | Map + reporting UI | Map home with markers and filters; 4-step report wizard; report detail page; my reports |
| **M4** | Rescuer flow | Rescuer application + admin approval; claim, unclaim, status update with a locking transaction; timeline; rescuer dashboard; directions links; contact details shown only to the claiming rescuer |
| **M5** | Notifications + moderation | Email alerts; in-app notifications; flagging + automatic hiding; old claims released after 24 hours |
| **M6** | Hardening + deployment | Throttles, CSP and security headers, django-axes, tests and CI, Postgres + Cloudinary, deploy backend and frontend, `check --deploy` passes |
| Later | Push alerts, PWA offline drafts, PostGIS, duplicate merging, organizations, adoption listings, mobile app |

---

## 13. Open decisions

1. **Frontend:** React SPA (recommended) or Django templates + HTMX?
2. **Photo storage in production:** Cloudinary (simplest, has a free tier) or S3?
3. **Can guests post reports** without an account (more reports, more spam), or do reporters need an account? The plan assumes **an account with a verified email**.
4. **Who verifies rescuers:** you as admin, or partner shelters and organizations?
5. **Main region:** if it's one country or city, the map can open there and phone numbers can be checked in that country's format.
