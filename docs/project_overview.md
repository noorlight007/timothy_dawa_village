# Dawa Village WhatsApp Bot — Project Overview

## Core Features
- Receive and reply to incoming WhatsApp messages (Meta Cloud API)
- AI chatbot responses (DeepSeek via Anthropic SDK)
- Background message processing (Celery + Redis)
- Duplicate message filtering
- Incoming media download and storage
- Send admin text/media messages
- Toggle auto-bot reply On/Off per user
- View and clear chat history
- Manage and send WhatsApp template messages
- Room and booking management (with double-booking prevention)
- Send villa photo carousel gallery

## AI Function Tools (7)
- `create_booking`
- `show_available_rooms`
- `show_booking_info`
- `update_booking`
- `cancel_booking`
- `show_gallery`
- `transfer_to_human`

## Rooms (6)
- Aloe (Ground floor)
- Ginger (Ground floor)
- Lemongrass (Ground floor)
- Lavender (1st floor)
- Mint (1st floor)
- Rosemary (1st floor)

## API Endpoints
- `GET /webhook`
- `POST /webhook`
- `POST /admin/whatsapp/send`
- `GET /get_all_contacts`
- `POST /turn_off_on_auto_bot`
- `GET /check_auto_bot_status`
- `GET /check_last_message_timeframe`
- `GET /get_message_history`
- `POST /clear_message_history`
- `GET /get_all_templates`
- `POST /send_template_message`
- `GET /privacy`
- `GET /terms`

## Files
- `app.py`
- `celery_app.py`
- `tasks.py`
- `deepseek_utils.py`
- `instruction.py`
- `bookings.py`
- `rooms.py`
- `users_db.py`
- `message_ids.py`
- `db_templates.py`
- `wp_carousel_msg.py`
- `utils.py`
- `seeds.py`
- `test_bookings.py`
- `test_tasks.py`
- `test_wp_carousel_msg.py`
- `static/privacy.html`
- `static/terms.html`
- `static/villa_pictures/`

## Remaining Setup Steps
- Add `MONGO_URL` to `.env`
- Install/start MongoDB
- Run `python seeds.py`
- Start Celery worker
- Ensure `PUBLIC_BASE_URL` is publicly reachable
