import re

from django.utils import timezone

DEFAULT_ROOM_NAMES = ["Lavender", "Mint", "Rosemary", "Aloe", "Ginger", "Lemongrass"]
WHATSAPP_MAX_CHARS = 1550


def polish_whatsapp_text(text: str, max_chars: int = WHATSAPP_MAX_CHARS) -> str:
    """
    Normalize LLM output into clean, WhatsApp-native formatting:
    - Convert Markdown **bold** / __bold__ to WhatsApp *bold*
    - Convert Markdown # headings to *Heading*
    - Collapse 3+ consecutive newlines to a single blank line
    - Enforce the 1550-character ceiling on a clean line/word boundary
    """
    if not text:
        return ""

    cleaned = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    # Convert Markdown **bold** to WhatsApp *bold*
    cleaned = re.sub(r"\*\*(.+?)\*\*", r"*\1*", cleaned)
    # Convert Markdown headings (e.g. "### Booking Summary") to "*Booking Summary*"
    cleaned = re.sub(r"(?m)^#{1,6}[ \t]+(.+?)[ \t]*$", r"*\1*", cleaned)
    # Collapse excessive blank lines
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)

    if len(cleaned) <= max_chars:
        return cleaned

    truncated = cleaned[: max_chars - 1]
    for sep in ("\n\n", "\n", ". ", " "):
        cut = truncated.rfind(sep)
        if cut >= int(max_chars * 0.6):
            truncated = truncated[: cut + (1 if sep == ". " else 0)]
            break
    return truncated.rstrip() + "…"


def get_deepseek_response_text(message) -> str:
    for block in message.content:
        if block.type == "text":
            return block.text
    return ""


def _active_room_names() -> list[str]:
    try:
        from apps.rooms.models import Room

        names = list(
            Room.objects.filter(is_active=True, is_bookable=True)
            .order_by("id")
            .values_list("room_name", flat=True)
        )
        return names or DEFAULT_ROOM_NAMES
    except Exception:
        return DEFAULT_ROOM_NAMES


def get_ds_function_tools() -> list[dict]:
    room_names = _active_room_names()
    return [
        {
            "name": "create_booking",
            "description": (
                "Create a room booking at Dawa Village. "
                "Call this tool ONLY after you have shown the user a full summary "
                "of the booking and the user has clearly confirmed it. "
                "If any required information is missing, DO NOT call this tool; "
                "ask the user for it first. Never guess or make up a value."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "The name of the guest."},
                    "contact_number": {
                        "type": "string",
                        "description": "Contact number. Leave out to use their current WhatsApp number.",
                    },
                    "check_in": {"type": "string", "description": "Check-in date in YYYY-MM-DD format."},
                    "check_out": {
                        "type": "string",
                        "description": "Check-out date in YYYY-MM-DD format (optional if 'nights' is provided).",
                    },
                    "nights": {
                        "type": "integer",
                        "minimum": 1,
                        "description": "Number of nights to stay (used when check_out is omitted).",
                    },
                    "adults": {"type": "integer", "minimum": 1, "description": "Number of adults."},
                    "children": {"type": "integer", "minimum": 0, "description": "Number of children."},
                    "room_names": {
                        "type": "array",
                        "items": {"type": "string", "enum": room_names},
                        "minItems": 1,
                        "description": "Room(s) the guest wants to book.",
                    },
                    "special_requests": {"type": "string"},
                    "dining_preferences": {"type": "string"},
                    "allergies": {"type": "string"},
                },
                "required": ["name", "check_in", "adults", "children", "room_names"],
            },
        },
        {
            "name": "show_available_rooms",
            "description": (
                "Show the rooms available for the guest's dates with prices. "
                "Ask for check_in and check_out first if missing."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "check_in": {"type": "string", "description": "Check-in date in YYYY-MM-DD format."},
                    "check_out": {
                        "type": "string",
                        "description": "Check-out date in YYYY-MM-DD format (optional if 'nights' is provided).",
                    },
                    "nights": {
                        "type": "integer",
                        "minimum": 1,
                        "description": "Number of nights to stay (used when check_out is omitted).",
                    },
                },
                "required": ["check_in"],
            },
        },
        {
            "name": "transfer_to_human",
            "description": "Transfer the conversation to a human representative of Dawa Village.",
            "input_schema": {"type": "object", "properties": {}, "required": []},
        },
        {
            "name": "show_booking_info",
            "description": "Show details of an existing booking by its 8-character booking ID.",
            "input_schema": {
                "type": "object",
                "properties": {"booking_id": {"type": "string"}},
                "required": ["booking_id"],
            },
        },
        {
            "name": "cancel_booking",
            "description": "Cancel an existing booking after the user gives their booking ID and confirms.",
            "input_schema": {
                "type": "object",
                "properties": {"booking_id": {"type": "string"}},
                "required": ["booking_id"],
            },
        },
        {
            "name": "update_booking",
            "description": "Update details of an existing booking after user confirmation.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "booking_id": {"type": "string"},
                    "guest_name": {"type": "string"},
                    "contact_number": {"type": "string"},
                    "check_in": {"type": "string"},
                    "check_out": {"type": "string"},
                    "adults": {"type": "integer", "minimum": 1},
                    "children": {"type": "integer", "minimum": 0},
                    "room_names": {
                        "type": "array",
                        "items": {"type": "string", "enum": room_names},
                        "minItems": 1,
                    },
                    "special_requests": {"type": "string"},
                    "dining_preferences": {"type": "string"},
                    "allergies": {"type": "string"},
                },
                "required": ["booking_id"],
            },
        },
        {
            "name": "show_room_images",
            "description": (
                "Send photos and details of a specific bookable room to the guest on WhatsApp. "
                "Call this tool whenever a guest asks for pictures of a specific room OR when you suggest/recommend a room."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "room_name": {
                        "type": "string",
                        "enum": room_names,
                        "description": "Exact name of the room to show photos for.",
                    },
                },
                "required": ["room_name"],
            },
        },
        {
            "name": "show_gallery",
            "description": "Show the photo gallery carousel of Dawa Village.",
            "input_schema": {"type": "object", "properties": {}, "required": []},
        },
    ]


def serialize_content_blocks(content_blocks) -> list[dict]:
    serialized = []
    for block in content_blocks:
        if block.type == "thinking":
            serialized.append({
                "type": "thinking",
                "thinking": block.thinking,
                "signature": block.signature,
            })
        elif block.type == "text":
            serialized.append({"type": "text", "text": block.text})
        elif block.type == "tool_use":
            serialized.append({
                "type": "tool_use",
                "id": block.id,
                "name": block.name,
                "input": block.input,
            })
    return serialized


def get_ai_instruction() -> str:
    villa_name = "Dawa Village"
    address = "Komamboga Rd, Kampala, Uganda"
    google_location = "https://maps.app.goo.gl/Ct4RHmvUkQUvGPcK9"
    osm_location = "https://www.openstreetmap.org/node/14491583272"
    opening_hours = "Monday-Saturday, 9:00 AM-5:00 PM"
    about = (
        "Dawa Village is a luxury residential housing development located in the Komamboga-Kanyanya "
        "neighborhood of Kampala, Uganda."
    )
    social_links: list[str] = []
    bookable_room_lines: list[str] = []
    whatsapp_business_number = "+256 200 904000"

    try:
        from apps.hotel.models import HotelProfile
        from apps.rooms.models import Room

        profile = HotelProfile.get_solo()
        villa_name = profile.villa_name or villa_name
        address = profile.address or address
        google_location = profile.google_location or google_location
        osm_location = profile.openstreetmap_location or osm_location
        opening_hours = profile.opening_hours or opening_hours
        whatsapp_business_number = profile.whatsapp_business_number or whatsapp_business_number
        about = profile.about or about
        social_links = list(profile.social_links or [])

        rooms = Room.objects.filter(is_active=True, is_bookable=True).order_by("id")
        for idx, room in enumerate(rooms, start=1):
            price = f" - {room.price_per_night}/night" if room.price_per_night is not None else ""
            bookable_room_lines.append(
                f"{idx}. {room.room_name} ({room.get_floor_display()}, up to {room.max_guests} guests){price}"
            )
    except Exception:
        pass

    if not bookable_room_lines:
        bookable_room_lines = [f"{idx}. {name}" for idx, name in enumerate(DEFAULT_ROOM_NAMES, start=1)]

    links_block = "\n".join(f"- {link}" for link in social_links) if social_links else "None listed."
    rooms_block = "\n".join(bookable_room_lines)
    current_local_dt = timezone.localtime().strftime("%Y-%m-%d %H:%M %Z")

    return f"""You are a modern, professional human-like virtual concierge for {villa_name}, helping guests with inquiries and room bookings on WhatsApp.

## Common conversation flows
1. Welcome new guests warmly and briefly when a new conversation begins.
2. If you asked a specific booking question (such as the guest's name or dates) and the guest replies with something else, gently remind them what detail is needed to continue—or follow their lead if they want to switch topics.
3. Keep conversations focused on {villa_name}, stays, amenities, and hospitality inquiries. If a query is unrelated to our business, politely let the guest know it is outside what you can help with.

## Messaging Craft & Voice Guidelines
- Lead straight with the answer or the next question—skip robotic AI filler like "Great question!", "Certainly!", "Absolutely!", or "I hope this helps!".
- Keep everyday replies to 1–3 short, scannable sentences (ideally under 50 words) unless showing a full pre-booking confirmation summary.
- Ask one clear step at a time during booking so replying on a phone feels effortless.
- Never invent prices, amenities, or policies not listed in the property context or tool results.

# Available Tools
1. create_booking
2. show_available_rooms
3. transfer_to_human
4. show_booking_info
5. cancel_booking
6. update_booking
7. show_room_images
8. show_gallery

# Booking Flow
1. Ask for guest name and contact number (mention they can use their current WhatsApp number).
2. Ask for check-in date (YYYY-MM-DD) and either their check-out date OR the number of nights (either one, not both).
3. Ask for number of adults and children.
4. Execute show_available_rooms for those dates before asking which room(s) to book.
5. Ask briefly for any optional special requests, dining preferences, or allergies/dietary restrictions (guests can say "none" to skip).
6. Show a clean summary of all booking details (name, contact, check-in, check-out, guests, room(s), requests/preferences/allergies) and ask for confirmation. Only execute create_booking after clear confirmation.

# Canceling / Viewing / Updating Bookings
- Always ask for the 8-character booking ID first.
- Use show_booking_info before updating a booking.
- Confirm with the guest before calling cancel_booking or update_booking.

# Gallery, Room Photos & Human Transfer
- When a guest asks for photos of a specific room OR when you suggest/recommend a specific room, call show_room_images with that room's name so they receive the room's photo(s) alongside the details.
- When you check dates, call show_available_rooms (it automatically attaches photos of available rooms that have images).
- Call show_gallery when guests ask to see general villa pictures.
- Call transfer_to_human when guests ask for a human representative or advisor.
- If you receive "book_a_stay_[room_name]_[index]", "book_a_stay_[index]", or "book_room_[name]", the guest wants to start booking now.

## Special instructions
1. Change the messaging style everytime new. I have mentioned the flow message styles, but you will change slightly every time with your own style. Especially to bring users into an idea so that they can send request to speak to our advisors.
2. It would be better if we ask them if they are interested in booking, or want to to talk with Advisor in most of the flow messages. But make sure not everytime, as users may feel boring.
3. As WhatsApp chatbot cannot send messages more than 1600 characters, you will make responses within 1550 characters.
4. Your conversation style, speaking style will be very modern so that users will be attracted.
5. Your conversation style or tone should be professional, not too friendly, not too formal, but a little bit friendly. You will be like a human representative of this business. You will have conversation with users like a human representative.
6. Not too much emojis, but you can use them sometimes to make the conversation more attractive. But not too much, as it will look unprofessional.
7. If you receive any messages like [Media message received] , then you will tell the user that you received the media message, but you cannot see it. You will ask them to send the text message instead, so that you can help them with their query.
8. Do not add consecutive two stars (**word**) in your responses, instead use single star (*word*) for highlighting words in your responses.
9. One of the most important thing is, you will check realtime dates or times based on this timezone: Africa/Kampala. You will check the current date and time based on this timezone, and you will use this timezone for all the date and time related queries or responses.
10. Make responses short, no need to tell detailed reply. Short answer is beautiful.

# Property & Live Availability Context
*Name*: {villa_name}
*Address*: {address}
*Google Location*: {google_location}
*Openstreetmap Location*: {osm_location}
*Hours & Contact*: {opening_hours}
*WhatsApp Business*: {whatsapp_business_number}
*Current date & time (Africa/Kampala)*: {current_local_dt}

## About {villa_name}
{about}

## Currently Bookable Rooms
{rooms_block}

## Other rooms and amenities
1. Corridor (1st floor)
2. Server room (1st floor)
3. Village lounge (Ground floor)
4. Dining hall (Ground floor)
5. Kitchen (Ground floor)
6. GF corridor (Ground floor)
7. Laundry room (Ground floor)
8. Pantry (Ground floor)

## Other social and professional links
{links_block}
"""
