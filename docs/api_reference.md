# Dawa Village — Complete API, Request/Response & Edge-Case Reference

**Base URL (Docker Proxy):** `http://localhost:3000` (proxies `/api`, `/media`, `/static`, `/webhook`, `/privacy`, `/terms` to Django `:8000`)  
**Direct Backend URL:** `http://localhost:8000`  
**Live Cloud Dashboard (Vercel):** `https://dawa-village-dashboard.vercel.app`  
**Live Cloud Backend API (Vercel):** `https://dawa-village-api.vercel.app`  
**Interactive Swagger UI:** `/api/docs/` (`https://dawa-village-api.vercel.app/api/docs/`)  
**ReDoc Documentation:** `/api/redoc/` (`https://dawa-village-api.vercel.app/api/redoc/`)  
**Raw OpenAPI 3 Schema:** `/api/schema/`

---

## Global Conventions

### 1. Authentication
All `/api/v1/*` endpoints (plus `/send_template_message` and `/total_unread_messages`) require a JWT Bearer token, **except**:
- `POST /api/v1/auth/login/`
- `POST /api/v1/auth/refresh/`
- `GET /webhook` & `POST /webhook` (and `/api/v1/whatsapp/webhook/`)
- `GET /privacy`, `GET /terms`, `/api/docs/`, `/api/redoc/`, `/api/schema/`

**Required Header for Protected Endpoints:**
```http
Authorization: Bearer <access_token>
Content-Type: application/json
```

### 2. Pagination Envelope
Paginated list endpoints (`PAGE_SIZE = 50`, queryable with `?page=1`, `?page=2`, etc.) return:
```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": []
}
```

### 3. Standard Error Payload Formats
- **Single message error (`400`, `401`, `403`, `404`, `405`, `409`, `502`):**
  ```json
  {
    "detail": "Human-readable explanation of the error."
  }
  ```
- **Field validation error (`400 Bad Request`):**
  ```json
  {
    "email": ["An account with this email already exists."],
    "check_out": ["check_out must be after check_in."]
  }
  ```

---

## 1. Auth API (`/api/v1/auth/`)

### 1.1 `POST /api/v1/auth/login/`
Authenticates an `owner` or `admin` account and returns JWT `access` + `refresh` tokens along with the user profile.
- **Auth Required:** No
- **Request Fields:**
  - `email` (`string`, required): Account email (trimmed and matched case-insensitively).
  - `password` (`string`, required): Account password.
- **Request Example:**
  ```json
  {
    "email": "owner@dawavillage.com",
    "password": "Owner@12345"
  }
  ```
- **Response (`200 OK`):**
  - `access` (`string`): Short-lived JWT access token (lifetime: 2 hours).
  - `refresh` (`string`): JWT refresh token (lifetime: 7 days, rotated on refresh).
  - `user` (`object`):
    - `id` (`integer`): Unique user ID.
    - `name` (`string`): Display name.
    - `email` (`string`): Normalized lowercase email.
    - `role` (`"owner" | "admin"`): Account role.
    - `is_active` (`boolean`): Whether the account is active.
    - `created_at` (`datetime` ISO-8601): Account creation timestamp.
    - `updated_at` (`datetime` ISO-8601): Last update timestamp.
- **Response Example (`200 OK`):**
  ```json
  {
    "refresh": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.refresh...",
    "access": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.access...",
    "user": {
      "id": 1,
      "name": "Dawa Owner",
      "email": "owner@dawavillage.com",
      "role": "owner",
      "is_active": true,
      "created_at": "2026-12-29T12:00:00+03:00",
      "updated_at": "2026-12-29T12:00:00+03:00"
    }
  }
  ```
- **Errors:** `401 Unauthorized` if credentials are invalid or user is inactive.

---

### 1.2 `POST /api/v1/auth/refresh/`
Rotates a valid refresh token, blacklists the old refresh token, and issues a fresh `access` + `refresh` pair.
- **Auth Required:** No
- **Request Fields:**
  - `refresh` (`string`, required): Active refresh token.
- **Request Example:**
  ```json
  {
    "refresh": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.refresh..."
  }
  ```
- **Response Example (`200 OK`):**
  ```json
  {
    "access": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.new_access...",
    "refresh": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.new_refresh..."
  }
  ```
- **Errors:** `401 Unauthorized` if the refresh token is expired, malformed, or blacklisted.

---

### 1.3 `POST /api/v1/auth/logout/`
Blacklists the supplied refresh token so it can never be used again.
- **Auth Required:** Yes (`Bearer`)
- **Request Fields:**
  - `refresh` (`string`, required): Refresh token to revoke.
- **Request Example:**
  ```json
  {
    "refresh": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.refresh..."
  }
  ```
- **Response Example (`200 OK`):**
  ```json
  {
    "detail": "Logged out successfully."
  }
  ```
- **Errors:** `400 Bad Request` (`{"detail": "Invalid or expired refresh token."}`), `401 Unauthorized`.

---

### 1.4 `GET /api/v1/auth/me/` & `PATCH /api/v1/auth/me/`
Reads or updates **only the currently authenticated user's own profile** (`name`, `email`, `password`). Nobody can edit another admin's account.
- **Auth Required:** Yes (`Bearer`)
- **`GET` Response Example (`200 OK`):**
  ```json
  {
    "id": 1,
    "name": "Dawa Owner",
    "email": "owner@dawavillage.com",
    "role": "owner",
    "is_active": true,
    "created_at": "2026-12-29T12:00:00+03:00",
    "updated_at": "2026-12-29T12:00:00+03:00"
  }
  ```
- **`PATCH` Request Fields (all optional):**
  - `name` (`string`, max 150): New display name.
  - `email` (`string`): New unique email (checked case-insensitively).
  - `current_password` (`string`, **required when `password` is provided**): Current password verified before changing password.
  - `password` (`string`, min 8 chars): New password validated by Django password validators.
- **`PATCH` Request Example:**
  ```json
  {
    "name": "Timothy Owner",
    "email": "owner@dawavillage.com",
    "current_password": "Owner@12345",
    "password": "NewStrongPassword@2027"
  }
  ```
- **`PATCH` Response (`200 OK`):** Updated user object (same shape as `GET /api/v1/auth/me/`; password is never returned).
- **Errors:** `400 Bad Request` on missing/wrong `current_password`, weak `password`, or duplicate `email`.

---

## 2. Admins API (`/api/v1/admins/`)

> **Single-Owner RBAC Rules:**
> - PostgreSQL partial unique constraint (`unique_single_owner`) enforces **strictly one** `owner` account.
> - Both `owner` and `admin` can list, retrieve, and create new `admin` accounts.
> - **Only `owner`** can delete an `admin` account (`DELETE`); `owner` cannot delete themselves (`400`).
> - `PUT` / `PATCH` on `/api/v1/admins/<id>/` is intentionally disabled (`405 Method Not Allowed`).

### 2.1 `GET /api/v1/admins/`
Lists all owner and admin accounts (paginated).
- **Auth Required:** Yes (`Bearer`)
- **Query Parameters:**
  - `search` (`string`, optional): Case-insensitive match on `name` or `email`.
  - `ordering` (`string`, optional): `created_at`, `-created_at`, `name`, `-name`, `email`, `-email`.
  - `page` (`integer`, optional): Page number (`50` items per page).
- **Response Example (`200 OK`):**
  ```json
  {
    "count": 2,
    "next": null,
    "previous": null,
    "results": [
      {
        "id": 1,
        "name": "Dawa Owner",
        "email": "owner@dawavillage.com",
        "role": "owner",
        "is_active": true,
        "created_at": "2026-12-29T12:00:00+03:00",
        "updated_at": "2026-12-29T12:00:00+03:00"
      },
      {
        "id": 2,
        "name": "Front Desk Manager",
        "email": "desk@dawavillage.com",
        "role": "admin",
        "is_active": true,
        "created_at": "2026-12-30T09:15:00+03:00",
        "updated_at": "2026-12-30T09:15:00+03:00"
      }
    ]
  }
  ```

---

### 2.2 `POST /api/v1/admins/`
Creates a new `admin` account (`role` is always forced to `"admin"`).
- **Auth Required:** Yes (`Bearer` — Owner or Admin)
- **Request Fields:**
  - `name` (`string`, required): Full name.
  - `email` (`string`, required): Unique email (case-insensitive).
  - `password` (`string`, required, min 8 chars): Strong password.
- **Request Example:**
  ```json
  {
    "name": "Front Desk Manager",
    "email": "desk@dawavillage.com",
    "password": "AdminPassword@2027"
  }
  ```
- **Response Example (`201 Created`):**
  ```json
  {
    "id": 2,
    "name": "Front Desk Manager",
    "email": "desk@dawavillage.com",
    "role": "admin",
    "created_at": "2026-12-30T09:15:00+03:00"
  }
  ```
- **Errors:** `400 Bad Request` if email already exists or password fails validation.

---

### 2.3 `GET /api/v1/admins/<id>/`
Returns details of a single owner/admin account.
- **Response (`200 OK`):** Single `AdminUser` object (`id`, `name`, `email`, `role`, `is_active`, `created_at`, `updated_at`).
- **Errors:** `404 Not Found`.

---

### 2.4 `DELETE /api/v1/admins/<id>/`
Permanently deletes an `admin` account (**Owner only**).
- **Auth Required:** Yes (`Bearer` — **Owner only**)
- **Request Body:** None
- **Response:** `204 No Content` (empty body).
- **Errors:**
  - `403 Forbidden` if called by an `admin`.
  - `400 Bad Request` (`{"detail": "The owner account cannot be deleted."}`) if targeting the `owner`.
  - `404 Not Found` if `<id>` does not exist.

---

## 3. Hotel Profile API (`/api/v1/hotel/`)

Singleton villa profile (`id=1`). Cached in Redis/LocMem and **immediately invalidated on write**, automatically syncing changes into the WhatsApp AI concierge system prompt.

### 3.1 `GET /api/v1/hotel/`, `PUT /api/v1/hotel/`, & `PATCH /api/v1/hotel/`
- **Auth Required:** Yes (`Bearer`)
- **Fields:**
  - `villa_name` (`string`, required on `PUT`, max 200): Property name.
  - `address` (`string`, optional, max 300): Physical street address.
  - `google_location` (`string`, optional, max 500): Google Maps URL/location string.
  - `openstreetmap_location` (`string`, optional, max 500): OpenStreetMap URL/location string.
  - `opening_hours` (`string`, optional, max 200): Reception/operating hours text.
  - `whatsapp_business_number` (`string`, optional, max 40): Official WhatsApp Business phone number (default `"+256 200 904000"`).
  - `about` (`string`, optional): Detailed villa description injected into the AI concierge prompt.
  - `social_links` (`string[]`, optional): List of non-empty website/social media URLs (`""` entries return `400`).
  - `updated_at` (`datetime`, read-only): Last update timestamp.
- **`PATCH` Request Example:**
  ```json
  {
    "villa_name": "Dawa Village",
    "opening_hours": "Open 24 hours · Check-in 14:00 · Check-out 11:00",
    "whatsapp_business_number": "+256 200 904000",
    "social_links": [
      "https://dawavillage.com",
      "https://instagram.com/dawavillage"
    ]
  }
  ```
- **`GET` / `PUT` / `PATCH` Response Example (`200 OK`):**
  ```json
  {
    "villa_name": "Dawa Village",
    "address": "Kampala, Uganda",
    "google_location": "https://maps.google.com/?q=Dawa+Village+Kampala",
    "openstreetmap_location": "https://www.openstreetmap.org/?query=Kampala",
    "opening_hours": "Open 24 hours · Check-in 14:00 · Check-out 11:00",
    "whatsapp_business_number": "+256 200 904000",
    "about": "Boutique garden sanctuary in Kampala with 6 tranquil herb-named suites.",
    "social_links": [
      "https://dawavillage.com",
      "https://instagram.com/dawavillage"
    ],
    "updated_at": "2026-12-30T10:05:12+03:00"
  }
  ```

---

## 4. Rooms & Live Availability API (`/api/v1/rooms/`)

Manages suites, multi-photo galleries, `open`/`paused` availability toggles, and **live stay timelines + contiguous next-free-date windows** in **2 SQL queries** (zero N+1).

### 4.1 `Room` Object & `RoomStaySummary` Schema Reference
Every room returned by `/api/v1/rooms/`, `/api/v1/rooms/<id>/`, `/api/v1/rooms/availability/`, `/api/v1/bookings/available-rooms/`, and `/api/v1/dashboard/stats/` (`room_availability[]`) contains:

- **Core & Editable Fields:**
  - `id` (`integer`, read-only): Room ID.
  - `room_name` (`string`, required, unique case-insensitive): Suite name (e.g., `"Lavender"`).
  - `floor` (`"ground_floor" | "first_floor"`, required): Suite floor.
  - `description` (`string`, optional): Amenities and description.
  - `images` (`string[]`, optional): List of image URLs attached to the room.
  - `price_per_night` (`string | null`, decimal `"150.00"`): Nightly rate (`>= 0`).
  - `max_guests` (`integer`, required, `>= 1`): Maximum guest capacity.
  - `is_bookable` (`boolean`, optional, default `true`): Whether new bookings are accepted.
  - `availability_status` (`"open" | "paused"`, optional): Synced alias for `is_bookable` (`"open"` = `true`, `"paused"` = `false`).
  - `is_active` (`boolean`, optional, default `true`): Visibility flag.
- **Read-Only Live Stay & Free-Date Timeline Fields (`Africa/Kampala` timezone):**
  - `live_status` (`"available" | "occupied" | "pending_occupied" | "paused"`):
    - `"available"` — room is `open` and free tonight.
    - `"occupied"` — `confirmed` guest staying tonight.
    - `"pending_occupied"` — `open` (pending confirmation) booking covering tonight.
    - `"paused"` — manually paused by staff (`is_bookable=false`).
  - `active_bookings_count` (`integer`): Distinct non-cancelled bookings locking nights `>= today`.
  - `is_occupied_today` (`boolean`): `true` if occupied tonight (`check_in <= today < check_out`).
  - `is_free_today` (`boolean`): `true` if `is_bookable=true` and `is_occupied_today=false`.
  - `available_from` (`"YYYY-MM-DD" | null`): Exact date from which the room is next free for check-in (`today` if free tonight; walks back-to-back contiguous stays automatically; `null` if `paused`).
  - `next_unoccupied_date` (`"YYYY-MM-DD"`): Exact date when contiguous occupied nights finish (even if `paused`).
  - `free_until` (`"YYYY-MM-DD" | null`): `check_in` date of the next booking after `available_from` (`null` if free indefinitely or `paused`).
  - `free_nights_window` (`integer | null`): Number of consecutive free nights between `available_from` and `free_until` (`null` if open-ended or `paused`).
  - `current_stay` (`RoomStaySummary | null`): Guest currently occupying the room tonight (`null` if free tonight).
  - `checking_out_today` (`RoomStaySummary | null`): Guest whose `check_out == today` (`null` if none).
  - `next_booking` (`RoomStaySummary | null`): First upcoming booking with `check_in > today` (`null` if none).
  - `upcoming_bookings` (`RoomStaySummary[]`): Up to 6 chronological active/upcoming stays (`check_out > today`).
  - `created_at` & `updated_at` (`datetime` ISO-8601).

**`RoomStaySummary` Object Fields:**
- `booking_id` (`string`): 8-character booking code (e.g., `"8F3A12C9"`).
- `guest_name` (`string`): Guest full name.
- `contact_number` (`string`): Guest phone/WhatsApp number.
- `status` (`"open" | "confirmed"`): Booking status.
- `is_pending` (`boolean`): `true` when `status == "open"`.
- `source` (`"whatsapp" | "manual"`): Booking channel.
- `booked_at` (`datetime` ISO-8601 `| null`): Exact local timestamp when the booking was created.
- `booked_date` (`"YYYY-MM-DD" | null`): Local date when the booking was created.
- `check_in` (`"YYYY-MM-DD"`): Stay start date.
- `check_out` (`"YYYY-MM-DD"`): Departure date.
- `total_nights` (`integer`): Total stay length in nights.
- `nights_stayed` (`integer`): Nights completed so far (`0` on check-in day or future stay).
- `stay_day_number` (`integer`): Current day index of stay (`1` on check-in day, `3` after 2 nights; `0` if future).
- `nights_remaining` (`integer`): Nights remaining until `check_out`.
- `starts_in_days` (`integer`): `0` if in-house/departing today; `(check_in - today).days` if upcoming.
- `adults` (`integer`): Adult count.
- `children` (`integer`): Children count.

---

### 4.2 `GET /api/v1/rooms/`
Lists rooms (paginated) with full live availability timelines.
- **Auth Required:** Yes (`Bearer`)
- **Query Parameters:**
  - `availability_status` (`"open" | "paused"`, optional)
  - `live_status` (`"available" | "occupied" | "pending_occupied" | "paused"`, optional)
  - `is_occupied_today` (`true | false`, optional)
  - `available_on` (`YYYY-MM-DD`, optional): Returns open, active rooms free on that date.
  - `floor` (`"ground_floor" | "first_floor"`, optional)
  - `is_bookable` (`true | false`, optional)
  - `is_active` (`true | false`, optional)
  - `search` (`string`, optional): Matches `room_name` or `description`.
  - `ordering` (`string`, optional): `id`, `room_name`, `price_per_night`, `max_guests`, `created_at` (prefix `-` for descending).
  - `page` (`integer`, optional)
- **Response Example (`200 OK`):**
  ```json
  {
    "count": 1,
    "next": null,
    "previous": null,
    "results": [
      {
        "id": 4,
        "room_name": "Lavender",
        "floor": "first_floor",
        "description": "Quiet first-floor suite overlooking the courtyard.",
        "images": [
          "/static/villa_pictures/a4.webp",
          "/static/villa_pictures/a5.webp"
        ],
        "price_per_night": "150.00",
        "max_guests": 3,
        "is_bookable": true,
        "availability_status": "open",
        "live_status": "occupied",
        "is_active": true,
        "active_bookings_count": 2,
        "is_occupied_today": true,
        "is_free_today": false,
        "available_from": "2027-01-04",
        "next_unoccupied_date": "2027-01-04",
        "free_until": "2027-01-08",
        "free_nights_window": 4,
        "current_stay": {
          "booking_id": "8F3A12C9",
          "guest_name": "Sarah Namukasa",
          "contact_number": "256700123456",
          "status": "confirmed",
          "is_pending": false,
          "source": "whatsapp",
          "booked_at": "2026-12-27T16:40:12+03:00",
          "booked_date": "2026-12-27",
          "check_in": "2026-12-28",
          "check_out": "2027-01-01",
          "total_nights": 4,
          "nights_stayed": 2,
          "stay_day_number": 3,
          "nights_remaining": 2,
          "starts_in_days": 0,
          "adults": 2,
          "children": 0
        },
        "checking_out_today": null,
        "next_booking": {
          "booking_id": "91BC44E0",
          "guest_name": "David Kato",
          "contact_number": "256701555666",
          "status": "open",
          "is_pending": true,
          "source": "manual",
          "booked_at": "2026-12-29T11:20:00+03:00",
          "booked_date": "2026-12-29",
          "check_in": "2027-01-01",
          "check_out": "2027-01-04",
          "total_nights": 3,
          "nights_stayed": 0,
          "stay_day_number": 0,
          "nights_remaining": 3,
          "starts_in_days": 2,
          "adults": 2,
          "children": 1
        },
        "upcoming_bookings": [
          {
            "booking_id": "8F3A12C9",
            "guest_name": "Sarah Namukasa",
            "contact_number": "256700123456",
            "status": "confirmed",
            "is_pending": false,
            "source": "whatsapp",
            "booked_at": "2026-12-27T16:40:12+03:00",
            "booked_date": "2026-12-27",
            "check_in": "2026-12-28",
            "check_out": "2027-01-01",
            "total_nights": 4,
            "nights_stayed": 2,
            "stay_day_number": 3,
            "nights_remaining": 2,
            "starts_in_days": 0,
            "adults": 2,
            "children": 0
          },
          {
            "booking_id": "91BC44E0",
            "guest_name": "David Kato",
            "contact_number": "256701555666",
            "status": "open",
            "is_pending": true,
            "source": "manual",
            "booked_at": "2026-12-29T11:20:00+03:00",
            "booked_date": "2026-12-29",
            "check_in": "2027-01-01",
            "check_out": "2027-01-04",
            "total_nights": 3,
            "nights_stayed": 0,
            "stay_day_number": 0,
            "nights_remaining": 3,
            "starts_in_days": 2,
            "adults": 2,
            "children": 1
          }
        ],
        "created_at": "2026-12-29T12:00:00+03:00",
        "updated_at": "2026-12-30T08:00:00+03:00"
      }
    ]
  }
  ```

---

### 4.3 `GET /api/v1/rooms/availability/`
Dedicated cached **Room Availability Board** for Home/Front-Desk views. Evaluates today's live stay status **and** optional requested `[check_in, check_out)` or `check_in + nights` date conflicts for every room.
- **Auth Required:** Yes (`Bearer`)
- **Query Parameters (all optional):**
  - `check_in` (`YYYY-MM-DD`): Requested check-in date.
  - `check_out` (`YYYY-MM-DD`): Requested check-out date (must be `> check_in`).
  - `nights` (`integer >= 1`): Alternative to `check_out` when `check_in` is provided (`check_out = check_in + nights`; defaults to `1` night if only `check_in` is passed).
  - `floor` (`"ground_floor" | "first_floor"`)
  - `live_status` (`"available" | "occupied" | "pending_occupied" | "paused"`)
- **Response Example (`200 OK`):**
  ```json
  {
    "today": "2026-12-30",
    "requested_check_in": "2026-12-31",
    "requested_check_out": "2027-01-02",
    "requested_nights": 2,
    "summary": {
      "rooms_total": 6,
      "rooms_open": 5,
      "rooms_paused": 1,
      "rooms_occupied_today": 1,
      "rooms_confirmed_today": 1,
      "rooms_pending_today": 0,
      "rooms_available_today": 4,
      "rooms_checking_in_today": 0,
      "rooms_checking_out_today": 1,
      "rooms_available_for_requested_dates": 4
    },
    "rooms": [
      {
        "id": 4,
        "room_name": "Lavender",
        "floor": "first_floor",
        "description": "Quiet first-floor suite overlooking the courtyard.",
        "images": ["/static/villa_pictures/a4.webp"],
        "price_per_night": "150.00",
        "max_guests": 3,
        "is_bookable": true,
        "availability_status": "open",
        "live_status": "occupied",
        "is_active": true,
        "active_bookings_count": 2,
        "is_occupied_today": true,
        "is_free_today": false,
        "available_from": "2027-01-04",
        "next_unoccupied_date": "2027-01-04",
        "free_until": "2027-01-08",
        "free_nights_window": 4,
        "current_stay": { "...": "RoomStaySummary" },
        "checking_out_today": null,
        "next_booking": { "...": "RoomStaySummary" },
        "upcoming_bookings": [ { "...": "RoomStaySummary" } ],
        "created_at": "2026-12-29T12:00:00+03:00",
        "updated_at": "2026-12-30T08:00:00+03:00",
        "is_available_for_requested_dates": false,
        "unavailable_reason": "date_conflict",
        "conflicting_bookings": [
          {
            "booking_id": "8F3A12C9",
            "guest_name": "Sarah Namukasa",
            "contact_number": "256700123456",
            "status": "confirmed",
            "is_pending": false,
            "source": "whatsapp",
            "booked_at": "2026-12-27T16:40:12+03:00",
            "booked_date": "2026-12-27",
            "check_in": "2026-12-28",
            "check_out": "2027-01-01",
            "total_nights": 4,
            "nights_stayed": 2,
            "stay_day_number": 3,
            "nights_remaining": 2,
            "starts_in_days": 0,
            "adults": 2,
            "children": 0
          }
        ]
      }
    ]
  }
  ```
- **Errors:** `400 Bad Request` on invalid dates, `check_out <= check_in`, `nights < 1`, or invalid `live_status`.

---

### 4.4 `POST /api/v1/rooms/`, `GET /api/v1/rooms/<id>/`, `PUT/PATCH /api/v1/rooms/<id>/`
- **`POST` Request Example:**
  ```json
  {
    "room_name": "Basil",
    "floor": "ground_floor",
    "description": "Garden-facing suite with private terrace.",
    "price_per_night": "140.00",
    "max_guests": 3,
    "availability_status": "open",
    "images": []
  }
  ```
- **`POST` Response (`201 Created`) / `GET` & `PATCH` Response (`200 OK`):** Full `Room` object (Section 4.1).
- **Errors:** `400 Bad Request` on duplicate `room_name` (case-insensitive), negative `price_per_night`, or `max_guests < 1`.

---

### 4.5 `PATCH /api/v1/rooms/<id>/availability/`
Toggles a room between `"open"` and `"paused"`.
- **Request Fields:** Provide `availability_status` (`"open" | "paused"`) OR `is_bookable` (`boolean`).
- **Request Example:**
  ```json
  {
    "availability_status": "paused"
  }
  ```
- **Response (`200 OK`):** Updated full `Room` object (`availability_status: "paused"`, `is_bookable: false`, `live_status: "paused"`, `available_from: null`).

---

### 4.6 `POST /api/v1/rooms/<id>/upload-image/`
Uploads one or multiple room photos (`Content-Type: multipart/form-data`).
- **Form Fields:**
  - `images`: One or multiple image files (`.jpg`, `.jpeg`, `.png`, `.webp`, max **5 MB** per file), OR
  - `image`: Single image file (backwards-compatible).
- **Response (`200 OK`):** Updated full `Room` object with newly uploaded `/media/room_images/<uuid>.<ext>` URLs appended to `images[]`.
- **Errors:** `400 Bad Request` if no file is sent, format is unsupported, or any file exceeds 5 MB (all files are validated before writing any to disk).

---

### 4.7 `POST /api/v1/rooms/<id>/remove-image/`
Removes an image URL from `room.images` and deletes the local file from disk if stored under `MEDIA_ROOT/room_images/` (path-traversal safe).
- **Request Example:**
  ```json
  {
    "image_url": "/media/room_images/4a8b9c1d2e3f.webp"
  }
  ```
- **Response (`200 OK`):** Updated full `Room` object.
- **Errors:** `404 Not Found` (`{"detail": "Image not found on this room."}`).

---

### 4.8 `DELETE /api/v1/rooms/<id>/`
Deletes a room if it has no active `BookingRoomNight` locks.
- **Response:** `204 No Content`.
- **Errors:** `409 Conflict` (`{"detail": "Cannot delete this room because it has active (non-cancelled) bookings. Pause or cancel those bookings first."}`).

---

## 5. Bookings, Calendar, Active Stays & Notifications API (`/api/v1/bookings/`)

Double-booking prevention is enforced atomically in PostgreSQL via `BookingRoomNight` (`UniqueConstraint(fields=["room", "night"])`). Back-to-back stays (`Guest A check_out == Guest B check_in`) are allowed.

### 5.1 `GET /api/v1/bookings/`
Lists bookings (paginated), using `Booking.objects.with_related()` (constant 3 SQL queries, zero N+1).
- **Auth Required:** Yes (`Bearer`)
- **Query Parameters:**
  - `status` (`"open" | "confirmed" | "cancelled"`, optional)
  - `source` (`"whatsapp" | "manual"`, optional)
  - `room_id` (`integer`, optional)
  - `check_in`, `check_in_from`, `check_in_to` (`YYYY-MM-DD`, optional)
  - `check_out`, `check_out_from`, `check_out_to` (`YYYY-MM-DD`, optional)
  - `search` (`string`, optional): Matches booking `id`, `guest_name`, `contact_number`, or `rooms__room_name`.
  - `ordering` (`string`, optional): `created_at`, `check_in`, `check_out`, `total_price`, `status` (default `-created_at`).
  - `page` (`integer`, optional)
- **Response Example (`200 OK`):**
  ```json
  {
    "count": 1,
    "next": null,
    "previous": null,
    "results": [
      {
        "id": "8F3A12C9",
        "booked_by_user_id": 5,
        "whatsapp_number": "256700123456",
        "created_by_admin_id": null,
        "created_by_admin_name": null,
        "source": "whatsapp",
        "guest_name": "Sarah Namukasa",
        "contact_number": "256700123456",
        "check_in": "2026-12-28",
        "check_out": "2027-01-01",
        "nights": 4,
        "adults": 2,
        "children": 0,
        "room_ids": [4],
        "room_names": ["Lavender"],
        "rooms": [ { "...": "Full Room object (Section 4.1)" } ],
        "special_requests": "Airport pickup inquiry",
        "dining_preferences": "Vegetarian breakfast",
        "allergies": "None",
        "total_price": "600.00",
        "status": "confirmed",
        "is_pending": false,
        "created_at": "2026-12-27T16:40:12+03:00",
        "updated_at": "2026-12-28T10:00:00+03:00"
      }
    ]
  }
  ```

---

### 5.2 `POST /api/v1/bookings/`
Creates a manual booking (`source` is automatically `"manual"` and `created_by_admin` is recorded).
- **Auth Required:** Yes (`Bearer`)
- **Request Fields:**
  - `guest_name` (`string`, required, max 150)
  - `contact_number` (`string`, required, max 50)
  - `check_in` (`"YYYY-MM-DD"`, required): Must be `>= today` (`Africa/Kampala`).
  - `check_out` (`"YYYY-MM-DD"`, required): Must be strictly `> check_in`.
  - `adults` (`integer`, required, `>= 1`)
  - `children` (`integer`, optional, default `0`, `>= 0`): `adults + children` must not exceed combined `max_guests` of selected rooms.
  - `room_ids` (`int[]`, required unless `room_names` is provided): Open room IDs (deduplicated automatically).
  - `room_names` (`string[]`, optional alternative to `room_ids`): Case-insensitive open room names.
  - `special_requests` (`string`, optional, default `""`)
  - `dining_preferences` (`string`, optional, default `""`)
  - `allergies` (`string`, optional, default `""`)
  - `status` (`"open" | "confirmed" | "cancelled"`, optional, default `"open"`)
- **Request Example:**
  ```json
  {
    "guest_name": "John Mukasa",
    "contact_number": "256700999888",
    "check_in": "2027-01-10",
    "check_out": "2027-01-13",
    "adults": 2,
    "children": 1,
    "room_ids": [4],
    "special_requests": "Late evening arrival",
    "dining_preferences": "Halal",
    "allergies": "Peanuts",
    "status": "confirmed"
  }
  ```
- **Response (`201 Created`):** Full `BookingRead` object (same shape as an item in `results[]` of Section 5.1, with `source: "manual"` and `total_price: "450.00"`).
- **Errors:**
  - `409 Conflict` if any selected room is already booked for any night in `[check_in, check_out)`.
  - `400 Bad Request` on past `check_in`, `check_out <= check_in`, guest capacity exceeded, or paused/missing room.

---

### 5.3 `GET /api/v1/bookings/<id>/`, `PUT/PATCH /api/v1/bookings/<id>/`, & `DELETE /api/v1/bookings/<id>/`
- **`<id>` Lookup:** Case-insensitive 8-char booking ID (e.g., `8F3A12C9` or `8f3a12c9`).
- **`PATCH` Request Example:**
  ```json
  {
    "status": "confirmed",
    "check_out": "2027-01-14"
  }
  ```
- **`GET` / `PUT` / `PATCH` Response (`200 OK`):** Full `BookingRead` object (`total_price` and `BookingRoomNight` locks are recalculated atomically; conflicts return `409 Conflict` and roll back cleanly).
- **`DELETE` Response:** `204 No Content` (permanently deletes booking and releases all locked room-nights).

---

### 5.4 `POST /api/v1/bookings/<id>/cancel/`
Idempotently sets `status = "cancelled"`, deletes all `BookingRoomNight` locks so the rooms become immediately bookable again, and records a `booking_cancelled` notification (only once).
- **Request Body:** None
- **Response (`200 OK`):** Updated full `BookingRead` object with `"status": "cancelled"`.

---

### 5.5 `GET /api/v1/bookings/available-rooms/`
Returns an unpaginated list of `open`, `active` rooms that have zero conflicts across `[check_in, check_out)`.
- **Query Parameters:**
  - `check_in` (`YYYY-MM-DD`, **required**): Must be `>= today`.
  - `check_out` (`YYYY-MM-DD`, **required**): Must be `> check_in`.
  - `exclude_booking_id` (`string`, optional): Excludes a specific booking's locks when editing that booking.
- **Response (`200 OK`):** `Room[]` array (each element is a full `Room` object from Section 4.1).
- **Errors:** `400 Bad Request` if dates are missing, in the past, or `check_out <= check_in`.

---

### 5.6 `GET /api/v1/bookings/calendar/`
Returns a complete room-by-date occupancy matrix and day-by-day summary in **2 SQL queries** (cached with instant invalidation).
- **Query Parameters (all optional):**
  - `start_date` (`YYYY-MM-DD`): Defaults to 1st day of current month (`Africa/Kampala`).
  - `end_date` (`YYYY-MM-DD`): Inclusive end date; defaults to `start_date + 30 days` (maximum window: `366` days).
  - `room_id` (`integer`): Filter to one room.
  - `floor` (`"ground_floor" | "first_floor"`): Filter rooms by floor.
  - `status` (`"open" | "pending" | "confirmed" | "cancelled"`): `"pending"` is accepted as an alias for `"open"`.
  - `include_cancelled` (`boolean`, default `false`): Include cancelled bookings in `summary` counts.
- **Response Example (`200 OK`):**
  ```json
  {
    "start_date": "2027-01-01",
    "end_date": "2027-01-03",
    "today": "2026-12-30",
    "total_days": 3,
    "summary": {
      "total_rooms": 3,
      "open_rooms": 2,
      "paused_rooms": 1,
      "overlapping_bookings_total": 2,
      "confirmed_bookings": 1,
      "pending_bookings": 1,
      "cancelled_bookings": 0,
      "occupied_room_nights": 3,
      "confirmed_room_nights": 2,
      "pending_room_nights": 1,
      "available_room_nights": 3,
      "paused_room_nights": 3,
      "occupancy_rate": 33.3
    },
    "rooms": [
      {
        "room_id": 4,
        "room_name": "Lavender",
        "floor": "first_floor",
        "price_per_night": "150.00",
        "max_guests": 3,
        "is_bookable": true,
        "availability_status": "open",
        "active_bookings_count": 2,
        "is_occupied_today": false,
        "images": ["/static/villa_pictures/a4.webp"],
        "bookings": [
          {
            "booking_id": "A1B2C3D4",
            "guest_name": "Confirmed Guest",
            "contact_number": "256700111000",
            "check_in": "2027-01-01",
            "check_out": "2027-01-03",
            "nights": 2,
            "adults": 2,
            "children": 0,
            "status": "confirmed",
            "is_pending": false,
            "source": "manual",
            "total_price": "300.00"
          }
        ],
        "days": [
          {
            "date": "2027-01-01",
            "state": "booked",
            "booking_id": "A1B2C3D4",
            "guest_name": "Confirmed Guest",
            "booking_status": "confirmed",
            "is_check_in": true,
            "is_check_out": false,
            "check_out_booking_id": null
          },
          {
            "date": "2027-01-02",
            "state": "booked",
            "booking_id": "A1B2C3D4",
            "guest_name": "Confirmed Guest",
            "booking_status": "confirmed",
            "is_check_in": false,
            "is_check_out": false,
            "check_out_booking_id": null
          },
          {
            "date": "2027-01-03",
            "state": "pending",
            "booking_id": "E5F60718",
            "guest_name": "Pending Guest",
            "booking_status": "open",
            "is_check_in": true,
            "is_check_out": true,
            "check_out_booking_id": "A1B2C3D4"
          }
        ]
      }
    ],
    "days": [
      {
        "date": "2027-01-01",
        "booked_rooms_count": 1,
        "pending_rooms_count": 0,
        "available_rooms_count": 1,
        "paused_rooms_count": 1,
        "check_ins_count": 1,
        "check_outs_count": 0,
        "entries": [
          {
            "room_id": 4,
            "room_name": "Lavender",
            "booking_id": "A1B2C3D4",
            "guest_name": "Confirmed Guest",
            "status": "confirmed",
            "state": "booked",
            "is_check_in": true
          }
        ]
      }
    ]
  }
  ```

---

### 5.7 `GET /api/v1/bookings/active-stays/`
Returns today's operational stay breakdown (`Africa/Kampala` local date, cached).
- **Response Example (`200 OK`):**
  ```json
  {
    "today": "2026-12-30",
    "in_house_count": 1,
    "checking_in_today_count": 0,
    "checking_out_today_count": 1,
    "upcoming_count": 2,
    "pending_confirmation_count": 1,
    "in_house_stays": [ { "...": "BookingRead object" } ],
    "checking_in_today": [],
    "checking_out_today": [ { "...": "BookingRead object" } ],
    "pending_stays": [ { "...": "BookingRead object" } ]
  }
  ```

---

### 5.8 Booking Notifications API (`/api/v1/bookings/notifications/`)
Automatically records `booking_created`, `booking_updated`, `booking_confirmed`, and `booking_cancelled` events.

#### `GET /api/v1/bookings/notifications/`
- **Query Parameters:**
  - `is_read` (`true | false`, optional)
  - `event_type` (`"booking_created" | "booking_updated" | "booking_confirmed" | "booking_cancelled"`, optional)
  - `booking_id` (`string`, optional, case-insensitive)
  - `search` (`string`, optional): Matches `title`, `message`, `booking__id`, `booking__guest_name`.
  - `ordering` (`string`, optional): `created_at`, `-created_at`, `is_read` (default `-created_at`).
- **Response Example (`200 OK`):**
  ```json
  {
    "count": 1,
    "next": null,
    "previous": null,
    "results": [
      {
        "id": 12,
        "booking_id": "8F3A12C9",
        "event_type": "booking_created",
        "title": "New WhatsApp Booking #8F3A12C9",
        "message": "Sarah Namukasa booked Lavender from 2026-12-28 to 2027-01-01 (4 nights).",
        "is_read": false,
        "read_at": null,
        "metadata": {
          "guest_name": "Sarah Namukasa",
          "contact_number": "256700123456",
          "check_in": "2026-12-28",
          "check_out": "2027-01-01",
          "nights": 4,
          "rooms": ["Lavender"],
          "status": "open",
          "source": "whatsapp",
          "total_price": "600.00"
        },
        "created_at": "2026-12-27T16:40:12+03:00"
      }
    ]
  }
  ```

#### `GET /api/v1/bookings/notifications/<id>/`
Returns a single `BookingNotification` object (`200 OK`).

#### `GET /api/v1/bookings/notifications/unread-count/`
- **Response Example (`200 OK`):**
  ```json
  {
    "unread_count": 3
  }
  ```

#### `POST /api/v1/bookings/notifications/<id>/mark-read/`
- **Request Body:** None
- **Response (`200 OK`):** Updated `BookingNotification` object with `"is_read": true` and `"read_at": "2026-12-30T11:00:00+03:00"`.

#### `POST /api/v1/bookings/notifications/mark-all-read/`
- **Request Body:** None
- **Response Example (`200 OK`):**
  ```json
  {
    "success": true,
    "marked_read": 3
  }
  ```

---

## 6. Dashboard & Financial Reports API (`/api/v1/dashboard/`)

### 6.1 `GET /api/v1/dashboard/stats/`
Home overview endpoint returning live KPIs, unread badges, **full per-room live availability board (`room_availability[]`)**, upcoming check-ins, and recent bookings (cached).
- **Auth Required:** Yes (`Bearer`)
- **Response Example (`200 OK`):**
  ```json
  {
    "rooms_total": 6,
    "rooms_open": 5,
    "rooms_paused": 1,
    "rooms_occupied_today": 1,
    "rooms_available_today": 4,
    "bookings_total": 14,
    "bookings_open": 2,
    "bookings_confirmed": 10,
    "bookings_cancelled": 2,
    "in_house_stays": 1,
    "checking_in_today_count": 0,
    "checking_out_today_count": 1,
    "unread_booking_notifications": 2,
    "total_revenue": "4850.00",
    "whatsapp_contacts": 19,
    "unread_messages": 4,
    "room_availability": [
      { "...": "Full Room object with live_status, available_from, free_until, current_stay, next_booking (Section 4.1)" }
    ],
    "upcoming_check_ins": [
      { "...": "BookingRead object (up to 6)" }
    ],
    "recent_bookings": [
      { "...": "BookingRead object (up to 8)" }
    ]
  }
  ```

---

### 6.2 `GET /api/v1/dashboard/reports/`
Financial, source, trend, and per-room performance analytics for a selected lookback window.
- **Query Parameters:**
  - `days` (`"30" | "90" | "365" | "all"`, optional, default `"30"`): Any integer `1..3650` or `"all"`.
- **Response Example (`200 OK`):**
  ```json
  {
    "range_label": "Last 30 days",
    "start_date": "2026-12-01",
    "end_date": "2026-12-30",
    "total_revenue": "4850.00",
    "confirmed_revenue": "4250.00",
    "open_revenue": "600.00",
    "bookings_total": 14,
    "bookings_confirmed": 10,
    "bookings_open": 2,
    "bookings_cancelled": 2,
    "cancellation_rate": 14.3,
    "average_booking_value": "404.17",
    "average_nights": 2.8,
    "total_room_nights": 34,
    "occupancy_rate": 18.9,
    "trend": [
      {
        "period": "Dec 27",
        "revenue": "600.00",
        "bookings": 1,
        "cancelled": 0
      }
    ],
    "by_source": [
      {
        "source": "whatsapp",
        "count": 9,
        "revenue": "3100.00"
      },
      {
        "source": "manual",
        "count": 5,
        "revenue": "1750.00"
      }
    ],
    "room_performance": [
      {
        "room_id": 4,
        "room_name": "Lavender",
        "floor": "first_floor",
        "availability_status": "open",
        "bookings_count": 4,
        "nights_booked": 11,
        "revenue": "1650.00"
      }
    ]
  }
  ```

---

### 6.3 `GET /api/v1/dashboard/reports/export/`
Downloads a CSV spreadsheet (`Content-Type: text/csv; charset=utf-8`) of bookings plus a summary active-revenue footer row.
- **Query Parameters (all optional):**
  - `days` (`"30" | "90" | "365" | "all"`, default `"all"`)
  - `status` (`"open" | "confirmed" | "cancelled"`)
  - `source` (`"whatsapp" | "manual"`)
- **CSV Columns:** `Booking ID, Guest Name, Contact Number, Check-in, Check-out, Nights, Adults, Children, Rooms, Source, Status, Total Price (USD), Created At`.

---

## 7. WhatsApp Inbox, Templates, Unread, Reset & AI Chatbot API

### 7.1 `GET /webhook` & `POST /webhook` (alias: `/api/v1/whatsapp/webhook/`)
Public Meta WhatsApp Cloud API webhook (no JWT required).
- **`GET` Query Parameters:** `hub.mode=subscribe`, `hub.verify_token=<VERIFY_TOKEN>`, `hub.challenge=<string>`.
  - **Response:** `200 OK` (`text/plain` echoing `hub.challenge`) or `403 Forbidden`.
- **`POST` Request Body:** Standard Meta `whatsapp_business_account` webhook JSON payload (supports multiple batched messages per payload).
  - **Behavior:** Deduplicates `msg.id` via `ProcessedMessageId`, downloads media attachments if present, creates/updates `WhatsAppUser`, stores `WhatsAppMessage(role="user")`, atomically increments `unread_message_count`, and dispatches `process_webhook.delay(...)` to Celery when `auto_bot_reply == true`.
  - **Response:** `200 OK` (`text/plain`: `"okay"` or `"ok"`).

---

### 7.2 `GET /api/v1/whatsapp/config/`
Returns safe, non-secret integration status flags for the dashboard UI.
- **Response Example (`200 OK`):**
  ```json
  {
    "business_number": "+256 200 904000",
    "booking_notify_number_configured": true,
    "booking_notify_template_name": "dawa_booking_notification",
    "graph_version": "v27.0",
    "webhook_url": "https://dawa.manygym.com/webhook",
    "credentials_configured": true,
    "deepseek_configured": true,
    "verify_token_configured": true
  }
  ```

---

### 7.3 `GET /api/v1/whatsapp/contacts/`
Lists guest WhatsApp conversation threads ordered by most recent activity (paginated).
- **Query Parameters:**
  - `unread_only` (`true | false`, optional): Only contacts with `unread_message_count > 0`.
  - `search` (`string`, optional): Matches `wp_name` or `wp_number`.
  - `ordering` (`string`, optional): `last_user_message_datetime`, `created_at`, `unread_message_count`.
  - `page` (`integer`, optional)
- **Response Example (`200 OK`):**
  ```json
  {
    "count": 1,
    "next": null,
    "previous": null,
    "results": [
      {
        "id": 5,
        "wp_name": "Sarah Namukasa",
        "wp_number": "256700123456",
        "unread_message_count": 2,
        "auto_bot_reply": true,
        "last_user_message_datetime": "2026-12-30T11:10:00+03:00",
        "last_message_preview": "Do you have Lavender free next week?",
        "last_message_role": "user",
        "last_message_at": "2026-12-30T11:10:00+03:00",
        "messages_count": 8,
        "created_at": "2026-12-27T16:35:00+03:00",
        "updated_at": "2026-12-30T11:10:00+03:00"
      }
    ]
  }
  ```

---

### 7.4 `GET /api/v1/whatsapp/contacts/<wp_number>/messages/` & `DELETE /api/v1/whatsapp/contacts/<wp_number>/messages/`
Reads or clears a contact's full chronological chat history.
- **`GET` Query Parameters:**
  - `mark_read` (`boolean`, optional, default `true`): Resets `unread_message_count = 0`. Pass `?mark_read=false` for background polling without clearing unread counts.
- **`GET` Response Example (`200 OK` — unpaginated array):**
  ```json
  [
    {
      "id": 41,
      "role": "user",
      "content": "Hi, can I see photos of Lavender?",
      "created_at": "2026-12-30T11:08:00+03:00"
    },
    {
      "id": 42,
      "role": "bot",
      "content": "Here are photos and details for our Lavender suite!",
      "created_at": "2026-12-30T11:08:04+03:00"
    },
    {
      "id": 43,
      "role": "admin",
      "content": "Welcome! Let us know if you need airport pickup.",
      "created_at": "2026-12-30T11:09:30+03:00"
    }
  ]
  ```
- **`DELETE` Response Example (`200 OK`):** Deletes stored PostgreSQL messages, wipes Redis AI memory (`dawa_wa:data:<wp_number>`), and resets `unread_message_count = 0`:
  ```json
  {
    "success": true,
    "message": "Message history and AI session cleared."
  }
  ```
- **Errors:** `404 Not Found` (`{"detail": "Contact not found."}`).

---

### 7.5 `GET /api/v1/whatsapp/incoming-messages/`
Paginated feed of inbound guest messages (`role == "user"`) across all contacts, optimized with `select_related("user")` (zero N+1).
- **Query Parameters:**
  - `unread_only` (`true | false`, optional): Filters to contacts currently having unread messages.
  - `wp_number` (`string`, optional): Filter to a single WhatsApp number.
  - `search` (`string`, optional): Matches `content`, `user__wp_name`, `user__wp_number`.
  - `ordering` (`string`, optional): `created_at`, `-created_at`, `id` (default `-created_at`).
- **Response Example (`200 OK`):**
  ```json
  {
    "count": 1,
    "next": null,
    "previous": null,
    "results": [
      {
        "id": 41,
        "wp_number": "256700123456",
        "wp_name": "Sarah Namukasa",
        "unread_message_count": 2,
        "auto_bot_reply": true,
        "role": "user",
        "content": "Hi, can I see photos of Lavender?",
        "created_at": "2026-12-30T11:08:00+03:00"
      }
    ]
  }
  ```

---

### 7.6 `GET /api/v1/whatsapp/total-unread-messages/`
**Aliases:** `GET /api/v1/whatsapp/unread-count/` and `GET /total_unread_messages` (100% compatible with `main` branch).
- **Auth Required:** Yes (`Bearer`)
- **Response Example (`200 OK`):**
  ```json
  {
    "total_unread_messages": 4,
    "contacts_with_unread": 2,
    "unread_booking_notifications": 1
  }
  ```

---

### 7.7 `POST /api/v1/whatsapp/contacts/<wp_number>/mark-read/` & `POST /api/v1/whatsapp/contacts/mark-all-read/`
- **Single Contact (`POST .../contacts/<wp_number>/mark-read/`) Response (`200 OK`):**
  ```json
  {
    "success": true,
    "wp_number": "256700123456",
    "unread_message_count": 0
  }
  ```
- **All Contacts (`POST .../contacts/mark-all-read/`) Response (`200 OK`):**
  ```json
  {
    "success": true,
    "contacts_marked_read": 5
  }
  ```

---

### 7.8 `POST /api/v1/whatsapp/contacts/<wp_number>/reset/`
Resets a contact's Redis AI conversation context (`dawa_wa:data:<wp_number>`), resets `unread_message_count = 0`, and optionally clears stored messages and re-enables `auto_bot_reply`.
- **Request Fields (both optional):**
  - `clear_messages` (`boolean`, default `true`): Delete stored PostgreSQL message history.
  - `reset_auto_bot` (`boolean`, default `true`): Restore `auto_bot_reply = true`.
- **Request Example:**
  ```json
  {
    "clear_messages": true,
    "reset_auto_bot": true
  }
  ```
- **Response Example (`200 OK`):**
  ```json
  {
    "success": true,
    "wp_number": "256700123456",
    "unread_message_count": 0,
    "auto_bot_reply": true,
    "messages_deleted": 8,
    "ai_context_cleared": true
  }
  ```
- **Errors:** `404 Not Found` if contact does not exist.

---

### 7.9 `GET` & `POST /api/v1/whatsapp/contacts/<wp_number>/auto-bot/`
Reads or toggles AI concierge auto-reply for a contact.
- **`POST` Request Example:**
  ```json
  {
    "action": "off"
  }
  ```
  *(Allowed `action` values: `"on"` | `"off"`.)*
- **`GET` / `POST` Response Example (`200 OK`):**
  ```json
  {
    "wp_number": "256700123456",
    "auto_bot_reply": false
  }
  ```

---

### 7.10 `GET /api/v1/whatsapp/contacts/<wp_number>/last-message-timeframe/`
Checks whether the guest's last inbound message arrived within `timeframe_minutes` (default `5`).
- **Query Parameters:** `timeframe_minutes` (`integer`, optional, default `5`).
- **Response Example (`200 OK`):**
  ```json
  {
    "wp_number": "256700123456",
    "timeframe_minutes": 1440,
    "is_within_timeframe": true
  }
  ```

---

### 7.11 `POST /api/v1/whatsapp/send/`
Sends a manual staff reply (`text` via JSON/form or `media` via `multipart/form-data`). Automatically records `role="admin"`, resets `unread_message_count = 0`, and sets `auto_bot_reply = false` so the AI bot does not interrupt human staff.
- **Request Fields:**
  - `wp_number` (`string`, required): Recipient phone number (normalized & validated as 7–15 digits).
  - `message_type` (`"text" | "media"`, required)
  - `message` (`string`, required when `message_type="text"`, optional caption when `message_type="media"`)
  - `media_type` (`"image" | "video" | "audio" | "document"`, required when `message_type="media"`)
  - `media` (`file`, required when `message_type="media"`)
- **Text Request Example (`application/json`):**
  ```json
  {
    "wp_number": "+256 700 123456",
    "message_type": "text",
    "message": "Hello Sarah! Your Lavender suite is confirmed and ready."
  }
  ```
- **Text Response Example (`200 OK`):**
  ```json
  {
    "success": true,
    "message": "Text message sent successfully."
  }
  ```
- **Media Response Example (`200 OK`):**
  ```json
  {
    "success": true,
    "message": "Media message sent successfully.",
    "media_url": "https://dawa.manygym.com/media/whatsapp_media/9c12f8a0.webp"
  }
  ```
- **Errors:** `400 Bad Request` on invalid phone/missing fields; `502 Bad Gateway` (or upstream Graph status) if Meta API rejects sending (no fake message is saved on failure).

---

### 7.12 `GET /api/v1/whatsapp/templates/` & `POST /api/v1/whatsapp/templates/`
Lists (paginated) or stores approved WhatsApp template definitions in PostgreSQL.
- **`POST` Request Example:**
  ```json
  {
    "template_name": "dawa_booking_notification",
    "template_language": "en",
    "template_parameters": [
      "guest_name",
      "contact_number",
      "check_in",
      "check_out",
      "adults",
      "children",
      "rooms"
    ]
  }
  ```
- **`POST` Response Example (`201 Created`):**
  ```json
  {
    "id": 1,
    "template_name": "dawa_booking_notification",
    "template_language": "en",
    "template_parameters": [
      "guest_name",
      "contact_number",
      "check_in",
      "check_out",
      "adults",
      "children",
      "rooms"
    ],
    "created_at": "2026-12-30T10:00:00+03:00"
  }
  ```

---

### 7.13 `POST /api/v1/whatsapp/templates/send/`
**Aliases:** `POST /api/v1/whatsapp/send-template-message/` and `POST /send_template_message` (100% compatible with `main` branch).
Sends an approved Meta WhatsApp template message (works outside Meta's 24-hour customer-care window).
- **Auth Required:** Yes (`Bearer`)
- **Request Fields:**
  - `wp_number` (`string`, required): Recipient phone number (`+`, spaces, parentheses, dashes are stripped and validated as 7–15 E.164 digits; returns `400 Bad Request` if invalid).
  - `template_name` (`string`, required): Meta-approved template name (e.g., `"hello_world"`, `"dawa_booking_notification"`).
  - `template_language` (`string`, required): Meta template language code (e.g., `"en"`, `"en_US"`).
  - `template_parameters` (`string[]`, optional, default `[]`): Ordered body variable values. If empty (`[]`), the `"components"` key is omitted cleanly for 0-parameter templates.
- **Request Example:**
  ```json
  {
    "wp_number": "+256 700 123456",
    "template_name": "intro_mark",
    "template_language": "en",
    "template_parameters": ["Sarah"]
  }
  ```
- **Response Example (`200 OK`):**
  ```json
  {
    "success": true,
    "message": "Template message sent successfully.",
    "wp_number": "256700123456",
    "response": {
      "messaging_product": "whatsapp",
      "contacts": [{ "input": "256700123456", "wa_id": "256700123456" }],
      "messages": [{ "id": "wamid.HBgMMjU2NzAwMTIzNDU2FQIAERgS..." }]
    }
  }
  ```
- **Side Effects on Success:** Auto-creates `WhatsAppUser` if not yet in DB, logs `"Template: <name>, Parameters: [...]"` in chat history (`role="admin"`), resets `unread_message_count = 0`, and sets `auto_bot_reply = false`.

---

### 7.14 AI Concierge Tools & Static Legal Routes
- **AI Function Tools (`apps/whatsapp/services/ai_agent.py` & `tasks.py`):**
  1. `create_booking` — Accepts either explicit `check_out` (`YYYY-MM-DD`) **or** `nights` (`integer >= 1`), validates capacity & locks, creates an in-app `BookingNotification`, and when `BOOKING_NOTIFY_NUMBER` is set, sends Meta template `BOOKING_NOTIFY_TEMPLATE_NAME` (default `"dawa_booking_notification"`) with all 7 booking parameters.
  2. `show_available_rooms` — Checks open rooms for dates and sends room photos/cards.
  3. `show_booking_info` — Retrieves booking details by booking ID.
  4. `update_booking` — Atomically updates dates, rooms, or guest counts.
  5. `cancel_booking` — Cancels a booking and frees room-night locks.
  6. `show_gallery` — Sends multi-image villa/room carousel cards.
  7. `transfer_to_human` — Turns off `auto_bot_reply` for human staff takeover.
- **`GET /privacy` & `GET /terms`:** Public `text/html` legal pages required by Meta App Review.

---

## 8. Edge-Case & Performance Optimization Summary

| Area | Edge Case / Optimization | Status |
|---|---|---|
| Auth / RBAC | Strictly 1 owner enforced at DB level (`unique_single_owner`) | Enforced & Tested |
| Auth / RBAC | Owner cannot edit other admins (`405`) or delete owner (`400`) | Enforced & Tested |
| Auth / RBAC | Admin cannot delete any admin (`403`) | Enforced & Tested |
| Auth / RBAC | Password change requires `current_password`; duplicate email rejected | Enforced & Tested |
| Auth / RBAC | Logout blacklists refresh token; invalid token returns `400`/`401` | Enforced & Tested |
| Rooms | Case-insensitive duplicate name, negative price & `max_guests < 1` rejected | Enforced & Tested |
| Rooms | Multi-image upload (`images`) with 5 MB & format check + safe local removal | Enforced & Tested |
| Rooms | Delete room with active bookings blocked (`409 Conflict`) | Enforced & Tested |
| Rooms / Home | Live `booked_date`, `nights_stayed`, `nights_remaining`, `check_out`, and contiguous back-to-back `available_from` / `free_until` window on Rooms & Home Dashboard | Enforced & Tested |
| Bookings | Multithreaded race-condition double booking blocked by PostgreSQL `UniqueConstraint` | Enforced & Tested |
| Bookings | Past `check_in`, `check_out <= check_in`, `adults < 1`, `children < 0`, and capacity overflow rejected | Enforced & Tested |
| Bookings | Paused rooms rejected for new bookings & hidden from AI tool enum | Enforced & Tested |
| Bookings | Back-to-back bookings allowed; cancel is idempotent & frees room nights | Enforced & Tested |
| Calendar | `calendar` matrix distinguishes `booked`, `pending` (`open`), `available`, `paused`, check-in/out in 2 SQL queries | Enforced & Tested |
| Notifications | In-app `BookingNotification` + `BOOKING_NOTIFY_NUMBER` WhatsApp admin template alert | Enforced & Tested |
| WhatsApp | Duplicate & batched webhook `msg_id` handled safely via `ProcessedMessageId` + atomic `F("unread_message_count") + 1` | Enforced & Tested |
| WhatsApp | Invalid verify token returns `403`; `config` never exposes secret tokens/keys | Enforced & Tested |
| WhatsApp | `send_template_message` normalizes phone digits, rejects invalid phones (`400`), supports 0-param & multi-param templates | Enforced & Tested |
| WhatsApp | `total_unread_messages` returns total unread messages, contacts with unread, and unread booking notifications | Enforced & Tested |
| WhatsApp | `reset` & `DELETE .../messages/` wipe both PostgreSQL messages and Redis AI memory (`dawa_wa:data:<wp_number>`) | Enforced & Tested |
| WhatsApp AI | AI `create_booking` accepts either `check_out` OR `nights` | Enforced & Tested |
| ORM / Caching | Zero N+1 (`Booking.objects.with_related()` + `Room.objects.with_availability_schedule()`), composite B-tree indexes, and O(1) namespace-versioned Redis/LocMem cache invalidation | Enforced & Tested |
