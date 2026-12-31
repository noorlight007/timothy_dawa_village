# Dawa Village — Django REST Framework, PostgreSQL & React Dashboard

Full-stack villa operations dashboard and AI-powered WhatsApp booking concierge for **Dawa Village** (Kampala, Uganda).

## Architecture
- **`backend/`** — Django 5.2, Django REST Framework, SimpleJWT (with token blacklist rotation), `drf-spectacular` (OpenAPI 3 / Swagger / ReDoc), Celery + Redis, PostgreSQL (`psycopg` 3), Anthropic SDK targeting DeepSeek, Meta WhatsApp Cloud API.
- **`frontend/`** — React 19, TypeScript, Vite, Tailwind CSS v4, TanStack Query, React Router v7.
- **`compose.yaml`** — Production multi-service stack (`db`, `redis`, `backend`, `celery`, `frontend`).

## Default Seeded Owner Credentials
- **Email:** `owner@dawavillage.com` (override with `OWNER_EMAIL`)
- **Password:** `Owner@12345` (override with `OWNER_PASSWORD`)

> Change these credentials in `.env` and from the **Account** page before deploying to production.

## Quick Start with Docker Compose
```bash
cp .env.example .env   # then fill in WhatsApp, DeepSeek, and DB secrets
docker compose up --build
```
- **Dashboard:** http://localhost:3000
- **API Swagger Docs:** http://localhost:3000/api/docs/ (or http://localhost:8000/api/docs/)
- **ReDoc:** http://localhost:3000/api/redoc/
- **OpenAPI Schema:** http://localhost:3000/api/schema/
- **Meta Webhook:** `https://<your-public-domain>/webhook`
- **Privacy / Terms:** `/privacy` and `/terms`

## Local Development
### Backend
```bash
cd backend
.venv/bin/python manage.py migrate
.venv/bin/python manage.py seed_dawa
.venv/bin/python manage.py runserver 0.0.0.0:8000
# In a second terminal (for WhatsApp webhook async jobs):
.venv/bin/celery -A config worker --loglevel=info
```

### Frontend
```bash
cd frontend
npm install
npm run dev   # http://localhost:5173 (proxies /api to the hosted API)
```
The dev server uses the live API at https://api.dawavillage.com, so changes and WhatsApp messages are real.
To use a local backend, set `API_PROXY_TARGET=http://127.0.0.1:8000` in `frontend/.env.local`.

## Deploy the Dashboard to a Server
Create `deploy.env` in the repo root with `HOST=<server ip>`, then run `./deploy.sh`. It builds the frontend and serves it on port 4000, using the hosted API.
Optional settings: `SSH_USER` (root), `PORT` (4000), `API_HOST`. The server needs Docker or nginx. Do not put passwords in this file.

## Key Features & Role Rules
- **Single Owner RBAC:** PostgreSQL partial unique constraint (`unique_single_owner`) guarantees exactly one `owner`.
  - Both **Owner** and **Admins** can manage rooms, bookings, hotel info, and add new admins.
  - Only the **Owner** can delete admin accounts (and cannot delete the owner account).
  - Nobody can edit another admin's account; each user edits their own name, email, and password via `PATCH /api/v1/auth/me/`.
- **Double-Booking Prevention:** `BookingRoomNight` enforces a PostgreSQL unique constraint on `(room, night)` inside atomic transactions.
- **Calendar, Active Stays & Booking Notifications:** Room-by-date occupancy matrix (`/api/v1/bookings/calendar/`), live in-house/arrival/departure tracker (`/api/v1/bookings/active-stays/`), and in-app + WhatsApp admin booking notifications (`/api/v1/bookings/notifications/`, `BOOKING_NOTIFY_NUMBER`).
- **WhatsApp Inbox, Templates, Unread Counters & Reset:** Full Meta Cloud API integration including `/send_template_message` (`/api/v1/whatsapp/templates/send/`), `/total_unread_messages` (`/api/v1/whatsapp/total-unread-messages/`), `/api/v1/whatsapp/incoming-messages/`, and full conversation + Redis AI memory reset (`/api/v1/whatsapp/contacts/<wp_number>/reset/`).
- **Dynamic AI Concierge:** Updating hotel profile info or toggling rooms between `open` and `paused` immediately reflects in the WhatsApp chatbot system prompt and available-rooms tool (`check_out` or `nights`, multi-image room galleries).
- **ORM & Cache Optimized:** Zero N+1 queries (`select_related` + `Prefetch` with annotated room stats), composite PostgreSQL B-tree indexes, and namespace-versioned Redis/LocMem caching.

## Documentation & Tests
- **Full API & Edge-Case Reference:** `docs/api_reference.md`
- **Migration & Feature Status Report:** `docs/migration_status.md`
- **Run Backend Checks & Tests:**
  ```bash
  cd backend
  .venv/bin/python manage.py check
  .venv/bin/python manage.py spectacular --validate --fail-on-warn
  .venv/bin/python manage.py test -v 2
  ```
