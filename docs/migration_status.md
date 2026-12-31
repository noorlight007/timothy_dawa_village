# Dawa Village — Migration & Backend Upgrade Status Report

**Last Updated:** 30 December 2026  
**Branch:** `feat/drf-postgres-migration` (`main` branch and production Meta webhook `https://dawa.manygym.com/webhook` remain completely untouched)  
**Project Path:** `/Users/roni/Desktop/timothy_dawa_village`  
**Live Cloud Demo (Vercel + Supabase PostgreSQL):**
- **Frontend Dashboard:** `https://dawa-village-dashboard.vercel.app`
- **Backend API:** `https://dawa-village-api.vercel.app`
- **Swagger UI:** `https://dawa-village-api.vercel.app/api/docs/`
- **ReDoc UI:** `https://dawa-village-api.vercel.app/api/redoc/`

---

## 1. Completed Work

### A. Git, Architecture & Database Setup
- Created a dedicated branch `feat/drf-postgres-migration` off `main` and migrated the entire system from FastAPI + MongoDB to **Django 5.2 + Django REST Framework + PostgreSQL + Celery + Redis + React 19 (TypeScript + Vite + Tailwind CSS v4) + Docker**.
- Applied engineering best practices across Django ORM, DRF architecture, PostgreSQL schema/indexing, TDD, Celery background workers, security/RBAC, Supabase connection pooling, and React performance.
- Applied all migrations (including `whatsapp.0002` and `bookings.0002`) and seeded initial data (`seed_dawa`) on both local PostgreSQL (`dawa_village`) and live **Supabase PostgreSQL (`vskhckntrhffunsjtcjw`)**.

### B. Core Backend Modules (`backend/`)
- **`apps/accounts` (Auth & Single-Owner RBAC):**
  - Custom email-based `AdminUser` model (`owner` / `admin` roles) enforced by a PostgreSQL partial unique constraint (`unique_single_owner`) guaranteeing strictly **one** owner.
  - SimpleJWT authentication (access/refresh rotation + logout refresh-token blacklisting).
  - `GET/PATCH /api/v1/auth/me/` for self-service name, email, and password updates (requires `current_password` verification).
  - Only the **Owner** can delete `admin` accounts (cannot delete the owner); no user can edit another admin's account (`405 Method Not Allowed`).
- **`apps/hotel` (Basic Hotel Info):**
  - Cached singleton `HotelProfile` (`id=1`) with instant cache invalidation: `villa_name`, `address`, `google_location`, `openstreetmap_location`, `opening_hours`, `whatsapp_business_number` (`+256 200 904000`), `about`, and multiple `social_links`.
  - `seed_dawa` management command seeds the default Owner (`owner@dawavillage.com` / `Owner@12345`), villa info with 17 social links, and all 6 suites (`Aloe`, `Ginger`, `Lemongrass`, `Lavender`, `Mint`, `Rosemary`) with room photos.
- **`apps/rooms` (Rooms, Multi-Photo Gallery & Live Stay / Free-Date Timeline):**
  - Full CRUD via `RoomViewSet`, `open`/`paused` availability toggle (`PATCH /api/v1/rooms/<id>/availability/`), and `409 Conflict` protection when attempting to delete a room with active bookings.
  - Multi-image upload (`POST /api/v1/rooms/<id>/upload-image/`, `.jpg/.jpeg/.png/.webp`, max 5 MB per file) and safe local image removal (`POST /api/v1/rooms/<id>/remove-image/`).
  - **Complete Live Room Availability & Stay Timeline (Zero N+1):** `RoomQuerySet.with_availability_schedule()` and `GET /api/v1/rooms/availability/` (also embedded in Home `GET /api/v1/dashboard/stats/` as `room_availability`) return for every room:
    - `live_status` (`available` | `occupied` | `pending_occupied` | `paused`), `is_occupied_today`, `is_free_today`
    - Exact booking date (`booked_at`, `booked_date`), stay start (`check_in`), departure date (`check_out`), stay duration (`total_nights`, `nights_stayed`, `stay_day_number`, `nights_remaining`) on `current_stay`, `checking_out_today`, `next_booking`, and `upcoming_bookings`
    - Contiguous-chain free window calculation (`available_from`, `next_unoccupied_date`, `free_until`, `free_nights_window`) plus requested-range conflict evaluation (`?check_in=&check_out=&nights=`) and SQL filters (`?live_status=`, `?is_occupied_today=`, `?available_on=YYYY-MM-DD`).
- **`apps/bookings` (Bookings, Calendar View, Active Stays & Notifications):**
  - **Atomic Double-Booking Prevention:** `BookingRoomNight` (`UniqueConstraint(fields=["room", "night"])`) inside `@transaction.atomic` blocks race-condition double bookings at the database level while allowing back-to-back check-out/check-in on the same date.
  - **Calendar Occupancy API (`GET /api/v1/bookings/calendar/`):** Generates a full room-by-date timeline and daily summary in **2 SQL queries** (cached), distinguishing `booked` (confirmed), `pending` (`open`), `available`, and `paused` room-nights alongside check-in/check-out markers.
  - **Active Stays API (`GET /api/v1/bookings/active-stays/`):** Returns live `in_house_stays`, `checking_in_today`, `checking_out_today`, `upcoming_count`, and `pending_stays` relative to `Africa/Kampala` today.
  - **Booking Notifications (`BookingNotification` model & endpoints):** Automatically records `booking_created`, `booking_updated`, `booking_confirmed`, and `booking_cancelled` events with:
    - `GET /api/v1/bookings/notifications/` (`?is_read=`, `?event_type=`, `?booking_id=`)
    - `GET /api/v1/bookings/notifications/unread-count/`
    - `POST /api/v1/bookings/notifications/<id>/mark-read/`
    - `POST /api/v1/bookings/notifications/mark-all-read/`
  - **Dashboard KPIs & Financial Reports:** `GET /api/v1/dashboard/stats/`, `GET /api/v1/dashboard/reports/?days=30|90|365|all`, and CSV financial export (`GET /api/v1/dashboard/reports/export/`).

### C. `main` Branch (`727dfd7`) Feature Parity & WhatsApp AI Concierge Upgrades
- **`POST /send_template_message` (plus `/api/v1/whatsapp/templates/send/` & `/api/v1/whatsapp/send-template-message/`):**
  - Normalizes phone numbers and validates E.164 digits (fixing the `UnboundLocalError` present in `main` on invalid phone inputs by returning `400 Bad Request`).
  - Supports both 0-parameter templates (omitting empty `components`) and multi-parameter templates, auto-creates missing `WhatsAppUser` rows, stores outbound messages in chat history (`role="admin"`), resets `unread_message_count = 0`, and disables `auto_bot_reply`.
- **`GET /total_unread_messages` (plus `/api/v1/whatsapp/total-unread-messages/` & `/api/v1/whatsapp/unread-count/`):**
  - Returns cached `total_unread_messages`, `contacts_with_unread`, and `unread_booking_notifications`.
- **Incoming Messages Feed (`GET /api/v1/whatsapp/incoming-messages/`):**
  - Paginated feed of inbound guest messages (`role="user"`) with `?unread_only=true&wp_number=` filters and `select_related("user")`.
  - Batched Meta webhook payload loop + atomic `F("unread_message_count") + 1` increments + `ProcessedMessageId` deduplication.
- **Full Conversation & AI Memory Reset (`POST /api/v1/whatsapp/contacts/<wp_number>/reset/` & `DELETE .../messages/`):**
  - Clears PostgreSQL chat history, wipes Redis AI conversation state (`dawa_wa:data:<wp_number>`), resets `unread_message_count = 0`, and optionally re-enables `auto_bot_reply = true`.
  - Added `?mark_read=false` non-destructive polling on `GET .../messages/`, `POST .../mark-read/`, and `POST /api/v1/whatsapp/contacts/mark-all-read/`.
- **WhatsApp Admin Booking Alert (`BOOKING_NOTIFY_NUMBER`):**
  - Automatically sends Meta template `BOOKING_NOTIFY_TEMPLATE_NAME` (default `dawa_booking_notification`) with all 7 booking parameters to `BOOKING_NOTIFY_NUMBER` whenever a WhatsApp AI booking is created.
- **AI `check_out` OR `nights` + Room Photo Support:**
  - Guests can book by providing either an explicit `check_out` date or `nights` (`>= 1`), and the bot returns room images/carousels when suggesting rooms or showing the gallery.

### D. ORM N+1 Elimination, Indexing & Caching (`backend/config/cache_utils.py`)
- **Zero N+1 Queries:** `Booking.objects.with_related()` combines `select_related("booked_by_user", "created_by_admin")` with `Prefetch("rooms", queryset=Room.objects.with_active_stats())`, verified via `CaptureQueriesContext` tests.
- **Single-Query Aggregations:** Consolidated `DashboardStatsView`, `DashboardReportsView`, and `resolve_rooms()` into single batch/aggregate SQL queries.
- **PostgreSQL B-tree Indexes:** Added composite indexes for booking date ranges/statuses, unread notifications (`is_read, -created_at`), room bookability, and WhatsApp unread counts & message roles.
- **Fault-Tolerant O(1) Namespace Caching:** `RedisCache` (with `LocMemCache` fallback) using versioned namespaces (`rooms`, `bookings`, `whatsapp`, `hotel`) that invalidate immediately on every write.

### E. Documentation & Automated Verification
- **Interactive OpenAPI 3 Docs:** Swagger UI (`/api/docs/`), **ReDoc (`/api/redoc/`)**, and raw schema (`/api/schema/`).
- **Markdown Reference Docs:** [api_reference.md](file:///Users/roni/Desktop/timothy_dawa_village/docs/api_reference.md), [project_overview.md](file:///Users/roni/Desktop/timothy_dawa_village/docs/project_overview.md), and [README.md](file:///Users/roni/Desktop/timothy_dawa_village/README.md).
- **Test & Check Results:**
  - `manage.py check` → **0 issues**
  - `manage.py spectacular --validate --fail-on-warn` → **0 warnings, 0 errors**
  - `manage.py test -v 2` → **30/30 tests PASSED** (covering RBAC, multithreaded double-booking locks, room stay duration & back-to-back `available_from`/`free_until` timelines, calendar occupancy, active stays, notifications, template messages, unread counters, conversation/Redis reset, N+1 constant-query assertions, `0-query` cache hits, and ReDoc schema).

---

## 2. Next / Optional Steps

1. **Push Latest Commit & Redeploy Vercel Backend:**
   - Live Supabase PostgreSQL (`vskhckntrhffunsjtcjw`) is already migrated. Pushing `feat/drf-postgres-migration` allows redeploying `dawa-village-api.vercel.app` so all new endpoints and `/api/redoc/` updates are live in the cloud demo.
2. **Frontend UI Integration for New Backend Endpoints (When Requested):**
   - Per instruction, frontend files were left untouched during the backend upgrade. Whenever requested, we can wire up:
     - **Calendar View Page/Tab** (`/api/v1/bookings/calendar/`)
     - **Booking Notification Bell & Drawer** (`/api/v1/bookings/notifications/`)
     - **Active Stays Summary Cards** (`/api/v1/bookings/active-stays/`)
     - **WhatsApp Global Unread Badge, Reset AI/Chat Button & Send Template Modal** (`/total_unread_messages`, `/reset/`, `/send_template_message`)
3. **Final Production Cutover (After Approval):**
   - Rotate default Owner credentials (`Owner@12345`), verify production `.env` secrets (`DJANGO_DEBUG=false`), and point the Meta WhatsApp Webhook URL to the new production stack when ready.
