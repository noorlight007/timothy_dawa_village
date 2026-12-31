import logging
import mimetypes
import re
from pathlib import Path
from uuid import uuid4

import httpx
from django.conf import settings

logger = logging.getLogger("whatsapp-bot")

ALLOWED_MEDIA = {
    "image": {
        "image/jpeg": [".jpg", ".jpeg"],
        "image/png": [".png"],
    },
    "video": {
        "video/mp4": [".mp4"],
        "video/3gpp": [".3gp"],
    },
    "audio": {
        "audio/aac": [".aac"],
        "audio/mpeg": [".mp3"],
        "audio/mp4": [".m4a"],
        "audio/ogg": [".ogg"],
        "audio/amr": [".amr"],
    },
    "document": {
        "application/pdf": [".pdf"],
        "application/msword": [".doc"],
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": [".docx"],
        "application/vnd.ms-excel": [".xls"],
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": [".xlsx"],
        "application/vnd.ms-powerpoint": [".ppt"],
        "application/vnd.openxmlformats-officedocument.presentationml.presentation": [".pptx"],
        "text/plain": [".txt"],
    },
}


def normalize_whatsapp_number(raw_number: str) -> str:
    """
    Strip spaces, punctuation, and leading '+' and validate E.164 digits (7-15 digits, non-zero start).
    """
    cleaned = re.sub(r"[\s().-]", "", str(raw_number or ""))
    cleaned = cleaned.lstrip("+")
    if not re.fullmatch(r"[1-9][0-9]{1,14}", cleaned):
        raise ValueError(
            "Invalid WhatsApp number format. Provide an international number with country code (e.g. '256700123456')."
        )
    return cleaned


def parse_whatsapp_numbers(raw_numbers: str) -> list[str]:
    """
    Parse a comma-separated list of WhatsApp numbers into unique normalized E.164 digit strings.
    Invalid entries are logged and skipped so one bad number does not block the rest.
    """
    if not raw_numbers:
        return []
    result: list[str] = []
    seen: set[str] = set()
    for part in str(raw_numbers).split(","):
        candidate = part.strip()
        if not candidate:
            continue
        try:
            normalized = normalize_whatsapp_number(candidate)
        except ValueError as exc:
            logger.warning("Skipping invalid admin notification number '%s': %s", candidate, exc)
            continue
        if normalized not in seen:
            seen.add(normalized)
            result.append(normalized)
    return result


def get_admin_notification_numbers(event: str = "booking") -> list[str]:
    """
    Resolve unique normalized WhatsApp numbers to alert for booking or admin-connect events.
    Reads HotelProfile.admin_notification_numbers (configured in Settings / Hotel info) first;
    falls back to env vars only when the DB list is empty.
    """
    try:
        from apps.hotel.models import HotelProfile

        profile = HotelProfile.get_solo()
        db_numbers = profile.admin_notification_numbers or []
        if db_numbers:
            parsed_db = parse_whatsapp_numbers(",".join(str(n) for n in db_numbers))
            if parsed_db:
                return parsed_db
    except Exception as exc:
        logger.warning("Could not load admin_notification_numbers from HotelProfile: %s", exc)

    if event == "connect":
        raw_env = (
            getattr(settings, "ADMIN_CONNECT_NOTIFY_NUMBER", "").strip()
            or getattr(settings, "BOOKING_NOTIFY_NUMBER", "").strip()
        )
    else:
        raw_env = getattr(settings, "BOOKING_NOTIFY_NUMBER", "").strip()
    return parse_whatsapp_numbers(raw_env)


def _is_param_format_error(resp: dict) -> bool:
    if not isinstance(resp, dict) or resp.get("success"):
        return False
    body = str(resp.get("response", ""))
    return any(
        marker in body
        for marker in ('"code":132012', '"code": 132012', '"code":132000', '"code": 132000', "Parameter format", "parameter_name")
    )


def _safe_param_text(value) -> str:
    if value is None:
        return "-"
    text = str(value).strip()
    return text if text else "-"


def send_dawa_booking_notification(
    recipient_whatsapp: str,
    user_name: str,
    user_whatsapp: str,
    check_in_date: str,
    check_out_date: str,
    adults: int,
    children: int,
    rooms: list[str],
    headers: dict | None = None,
    url: str | None = None,
    template_name: str | None = None,
) -> dict:
    """
    Send the WhatsApp booking notification template message to `recipient_whatsapp`.
    Parameters order matches Meta template:
    {{1}} guest name, {{2}} contact number, {{3}} check-in, {{4}} check-out,
    {{5}} adults, {{6}} children, {{7}} rooms.
    """
    normalized_recipient = normalize_whatsapp_number(recipient_whatsapp)
    tpl_name = (
        template_name
        or getattr(settings, "BOOKING_NOTIFY_TEMPLATE_NAME", "")
        or "dawa_booking_notification"
    )
    values = [
        user_name,
        user_whatsapp,
        check_in_date,
        check_out_date,
        adults,
        children,
        ", ".join(rooms),
    ]
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": normalized_recipient,
        "type": "template",
        "template": {
            "name": tpl_name,
            "language": {"code": "en"},
            "components": [
                {
                    "type": "body",
                    "parameters": [{"type": "text", "text": _safe_param_text(value)} for value in values],
                }
            ],
        },
    }
    return send_whatsapp_message(payload, headers, url)


def send_dawa_admin_connect_notification(
    recipient_whatsapp: str,
    profile_name: str,
    whatsapp_number: str,
    headers: dict | None = None,
    url: str | None = None,
    template_name: str | None = None,
    use_named_params: bool = True,
) -> dict:
    """
    Send the WhatsApp 'connect to an admin' notification template to `recipient_whatsapp`.
    Defaults to Meta named parameters (`profile_name`, `whatsapp_number`). If Meta rejects the
    request strictly due to a parameter-format mismatch (132012/132000), retries once using
    positional parameters (`{{1}}`, `{{2}}`) so no duplicate can be delivered.
    """
    normalized_recipient = normalize_whatsapp_number(recipient_whatsapp)
    tpl_name = (
        template_name
        or getattr(settings, "ADMIN_CONNECT_NOTIFY_TEMPLATE_NAME", "")
        or "dawa_admin_connect_notification"
    )
    safe_profile = _safe_param_text(profile_name)
    safe_number = _safe_param_text(whatsapp_number)

    def _build_payload(named: bool) -> dict:
        if named:
            params = [
                {"type": "text", "parameter_name": "profile_name", "text": safe_profile},
                {"type": "text", "parameter_name": "whatsapp_number", "text": safe_number},
            ]
        else:
            params = [
                {"type": "text", "text": safe_profile},
                {"type": "text", "text": safe_number},
            ]
        return {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": normalized_recipient,
            "type": "template",
            "template": {
                "name": tpl_name,
                "language": {"code": "en"},
                "components": [{"type": "body", "parameters": params}],
            },
        }

    resp = send_whatsapp_message(_build_payload(use_named_params), headers, url)
    if use_named_params and _is_param_format_error(resp):
        logger.warning(
            "Template '%s' rejected named parameters; retrying with positional parameters.",
            tpl_name,
        )
        return send_whatsapp_message(_build_payload(False), headers, url)
    return resp


def whatsapp_messages_url(version: str | None = None) -> str:
    graph_version = version or settings.WHATSAPP_GRAPH_VERSION
    return f"https://graph.facebook.com/{graph_version}/{settings.PHONE_NUMBER_ID}/messages"


def whatsapp_auth_headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {settings.ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }


def send_whatsapp_message(payload: dict, headers: dict | None = None, url: str | None = None) -> dict:
    target_url = url or whatsapp_messages_url()
    target_headers = headers or whatsapp_auth_headers()
    with httpx.Client() as client:
        resp = client.post(target_url, headers=target_headers, json=payload, timeout=30)
        if not resp.is_success:
            logger.warning("WhatsApp API error %s: %s", resp.status_code, resp.text)
            return {
                "success": False,
                "status_code": resp.status_code,
                "response": resp.text,
            }
        try:
            data = resp.json()
        except Exception:
            data = {"raw": resp.text}
        if isinstance(data, dict):
            data.setdefault("success", True)
        return data


def validate_media_file(media_type: str, filename: str, content_type: str) -> str:
    if media_type not in ALLOWED_MEDIA:
        raise ValueError(f"Unsupported media type: {media_type}")
    allowed_types = ALLOWED_MEDIA[media_type]
    if content_type not in allowed_types:
        raise ValueError(f"Unsupported file content type: {content_type}")
    extension = Path(filename).suffix.lower()
    if extension not in allowed_types[content_type]:
        raise ValueError(f"File extension {extension} does not match content type {content_type}")
    return extension


def save_whatsapp_media(uploaded_file, media_type: str) -> str:
    extension = validate_media_file(
        media_type=media_type,
        filename=uploaded_file.name,
        content_type=uploaded_file.content_type or "",
    )
    target_dir = Path(settings.MEDIA_ROOT) / "whatsapp_media"
    target_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid4().hex}{extension}"
    with open(target_dir / filename, "wb") as destination:
        for chunk in uploaded_file.chunks():
            destination.write(chunk)
    return filename


def download_whatsapp_media(media_id: str) -> str:
    target_dir = Path(settings.MEDIA_ROOT) / "whatsapp_media"
    target_dir.mkdir(parents=True, exist_ok=True)
    headers = {"Authorization": f"Bearer {settings.ACCESS_TOKEN}"}
    metadata_url = f"https://graph.facebook.com/{settings.WHATSAPP_GRAPH_VERSION}/{media_id}"

    with httpx.Client(timeout=60) as client:
        meta_resp = client.get(metadata_url, headers=headers)
        meta_resp.raise_for_status()
        meta = meta_resp.json()
        media_url = meta["url"]
        mime_type = meta.get("mime_type")
        extension = mimetypes.guess_extension(mime_type or "") or ".bin"
        filename = f"{uuid4().hex}{extension}"
        file_path = target_dir / filename

        with client.stream("GET", media_url, headers=headers, follow_redirects=True) as media_resp:
            media_resp.raise_for_status()
            with open(file_path, "wb") as out:
                for chunk in media_resp.iter_bytes():
                    out.write(chunk)

    return f"{settings.PUBLIC_BASE_URL}{settings.MEDIA_URL}whatsapp_media/{filename}"


def create_media_payload(wp_number: str, media_type: str, media_url: str, caption: str | None = None):
    text_msg_payload = None
    media_payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": wp_number,
        "type": media_type,
        media_type: {"link": media_url},
    }
    if caption and media_type in {"image", "video", "document"}:
        media_payload[media_type]["caption"] = caption
    elif caption:
        text_msg_payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": wp_number,
            "type": "text",
            "text": {"body": caption.strip()},
        }
    return text_msg_payload, media_payload


def is_inbound_message_event(data: dict) -> bool:
    try:
        value = data.get("entry", [{}])[0].get("changes", [{}])[0].get("value", {})
    except (IndexError, AttributeError, TypeError):
        return False
    return "statuses" not in value


def extract_message_fields(msg: dict):
    msg_type = msg.get("type")
    list_msg_id = None
    button_msg_id = None
    text_body = None
    media_id = None
    latitude = None
    longitude = None
    media_mime_type = None

    if msg_type == "text":
        text_body = msg.get("text", {}).get("body")
    elif msg_type == "interactive":
        interactive = msg.get("interactive", {})
        interactive_type = interactive.get("type")
        if interactive_type == "list_reply":
            msg_type = "interactive_list_reply"
            list_reply = interactive.get("list_reply", {})
            list_msg_id = list_reply.get("id")
            text_body = list_reply.get("title")
        elif interactive_type == "button_reply":
            msg_type = "interactive_button_reply"
            button_reply = interactive.get("button_reply", {})
            button_msg_id = button_reply.get("id")
            text_body = button_reply.get("title")
    elif msg_type == "interactive_button_reply":
        button = msg.get("button", {})
        button_msg_id = button.get("payload")
        text_body = button.get("text")
    elif msg_type == "image":
        image = msg.get("image", {})
        media_id = image.get("id")
        text_body = image.get("caption")
        media_mime_type = image.get("mime_type")
    elif msg_type == "video":
        video = msg.get("video", {})
        media_id = video.get("id")
        text_body = video.get("caption")
        media_mime_type = video.get("mime_type")
    elif msg_type == "document":
        document = msg.get("document", {})
        media_id = document.get("id")
        media_mime_type = document.get("mime_type")
        text_body = document.get("caption") or document.get("filename")
    elif msg_type == "audio":
        audio = msg.get("audio", {})
        media_id = audio.get("id")
        media_mime_type = audio.get("mime_type")
    elif msg_type == "sticker":
        sticker = msg.get("sticker", {})
        media_id = sticker.get("id")
        media_mime_type = sticker.get("mime_type")
    elif msg_type == "location":
        location = msg.get("location", {})
        latitude = location.get("latitude")
        longitude = location.get("longitude")
        location_name = location.get("name")
        location_address = location.get("address")
        if location_name and location_address:
            text_body = f"{location_name} - {location_address}"
        elif location_name:
            text_body = location_name
        elif location_address:
            text_body = location_address
    elif msg_type == "contacts":
        contacts = msg.get("contacts", [])
        if contacts:
            text_body = contacts[0].get("name", {}).get("formatted_name")
    elif msg_type == "reaction":
        reaction = msg.get("reaction", {})
        text_body = reaction.get("emoji")
        button_msg_id = reaction.get("message_id")
    elif msg_type == "button":
        button_reply = msg.get("button", {})
        button_msg_id = button_reply.get("payload")
        text_body = button_reply.get("text")

    return (
        msg_type,
        list_msg_id,
        button_msg_id,
        text_body,
        media_id,
        latitude,
        longitude,
        media_mime_type,
    )


def _readable_reason(reason: str) -> str:
    if not reason or reason.startswith("issues"):
        reason = "something went wrong with the booking details."
    reason = reason.replace("check_in", "the check-in date").replace("check_out", "the check-out date")
    return reason[0].upper() + reason[1:]


def get_booking_message(result: dict) -> str:
    if not result["success"]:
        reason = _readable_reason(result.get("reason", "issues"))
        return (
            f"We couldn't complete that booking—{reason[0].lower() + reason[1:]}\n\n"
            "Please check the details or reply *advisor* to speak with our team."
        )

    booking = result["booking_data"]
    guest_summary = f"{booking['adults']} adult(s)" + (
        f", {booking['children']} child(ren)" if booking.get("children") else ""
    )
    lines = [
        "*Booking Confirmed — Dawa Village* ✅",
        "",
        f"*Booking ID:* `{booking['id']}`",
        f"*Guest:* {booking['guest_name']} ({booking['contact_number']})",
        f"*Dates:* {booking['check_in']} → {booking['check_out']}",
        f"*Room(s):* {', '.join(booking['room_names'])} · {guest_summary}",
    ]
    if booking.get("total_price") is not None:
        lines.append(f"*Total:* {booking['total_price']}")
    lines += ["", "Save your *Booking ID* to view, update, or cancel anytime."]
    return "\n".join(lines)


def get_cancellation_message(result: dict) -> str:
    if not result["success"]:
        if result.get("reason") == "issues":
            return "Sorry, we couldn't cancel that booking right now. Please try again or ask for an advisor."
        return "We couldn't find a booking with that ID. Please double-check the 8-character ID."

    booking = result["booking_data"]
    return "\n".join([
        "*Booking Cancelled — Dawa Village*",
        "",
        f"*Booking ID:* `{booking['id']}`",
        f"*Guest:* {booking['guest_name']}",
        f"*Dates:* {booking['check_in']} → {booking['check_out']}",
        f"*Room(s):* {', '.join(booking['room_names'])}",
        "",
        "Need new dates or anything else?",
    ])


def get_booking_info_message(result: dict, heading: str = "*Booking Details — Dawa Village*") -> str:
    if not result["success"]:
        if result.get("reason") == "issues":
            return "Sorry, we couldn't fetch that booking right now. Please try again or ask for an advisor."
        return "We couldn't find a booking with that ID. Please double-check the 8-character ID."

    booking = result["booking_data"]
    guest_summary = f"{booking['adults']} adult(s)" + (
        f", {booking['children']} child(ren)" if booking.get("children") else ""
    )
    lines = [
        heading,
        "",
        f"*Booking ID:* `{booking['id']}` ({booking['status'].capitalize()})",
        f"*Guest:* {booking['guest_name']} ({booking['contact_number']})",
        f"*Dates:* {booking['check_in']} → {booking['check_out']}",
        f"*Room(s):* {', '.join(booking['room_names'])} · {guest_summary}",
    ]
    for label, field in (
        ("Requests", "special_requests"),
        ("Dining", "dining_preferences"),
        ("Allergies", "allergies"),
        ("Total", "total_price"),
    ):
        if booking.get(field):
            lines.append(f"*{label}:* {booking[field]}")

    if booking["status"] == "cancelled":
        lines += ["", "Would you like to book new dates?"]
    else:
        lines += ["", "Need to update anything?"]
    return "\n".join(lines)


def get_update_message(result: dict) -> str:
    if result["success"]:
        return get_booking_info_message(result, "*Booking Updated — Dawa Village* ✅")
    reason = _readable_reason(result.get("reason", "issues"))
    return (
        f"We couldn't update that booking—{reason[0].lower() + reason[1:]}\n\n"
        "Please check the details or reply *advisor* to speak with our team."
    )


def get_available_rooms_message(result: dict) -> str:
    if not result["success"]:
        if result.get("reason") == "issues":
            return "Sorry, we couldn't check availability right now. Please try again or ask for an advisor."
        return f"We couldn't check those dates. {_readable_reason(result.get('reason', 'issues'))}"

    dates = f"{result['check_in']} → {result['check_out']}"
    if not result["rooms"]:
        return f"No rooms are open for *{dates}*. Want to check different dates?"

    lines = [f"*Available Rooms ({dates})*"]
    for room in result["rooms"]:
        floor_txt = room["floor"].replace("_", " ").title()
        meta = [floor_txt]
        if room.get("max_guests"):
            meta.append(f"up to {room['max_guests']} guests")
        if room.get("price_per_night") is not None:
            meta.append(f"{room['price_per_night']}/night")
        lines.append(f"• *{room['room_name']}* — {' · '.join(meta)}")
    lines += ["", "Which room would you like to book?"]
    return "\n".join(lines)
