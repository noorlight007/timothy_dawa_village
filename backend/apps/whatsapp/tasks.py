import json
import logging
from datetime import date, timedelta

import anthropic
import redis
from celery import shared_task
from django.conf import settings

from apps.bookings.services import (
    cancel_booking,
    create_booking,
    get_available_rooms,
    get_booking,
    update_booking,
)
from apps.whatsapp.services.ai_agent import (
    get_ai_instruction,
    get_deepseek_response_text,
    get_ds_function_tools,
    polish_whatsapp_text,
    serialize_content_blocks,
)
from apps.rooms.models import Room
from apps.whatsapp.models import WhatsAppUser
from apps.whatsapp.services.carousel import (
    available_rooms_image_payload,
    room_images_payloads,
    villa_pictures_carousel_payload,
)
from apps.whatsapp.services.repository import store_message, store_user, turn_off_auto_bot
from apps.whatsapp.services.whatsapp_api import (
    extract_message_fields,
    get_available_rooms_message,
    get_booking_info_message,
    get_booking_message,
    get_cancellation_message,
    get_update_message,
    parse_whatsapp_numbers,
    send_dawa_admin_connect_notification,
    send_dawa_booking_notification,
    send_whatsapp_message,
    whatsapp_auth_headers,
    whatsapp_messages_url,
)

logger = logging.getLogger("whatsapp-bot")

_redis_client = None
_deepseek_client = None


def get_redis_client():
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.Redis.from_url(settings.REDIS_URL, decode_responses=True)
    return _redis_client


def get_deepseek_client():
    global _deepseek_client
    if _deepseek_client is None:
        _deepseek_client = anthropic.Anthropic(
            api_key=settings.ANTHROPIC_API_KEY,
            base_url=settings.ANTHROPIC_BASE_URL,
        )
    return _deepseek_client


def data_key(sender: str) -> str:
    return f"dawa_wa:data:{sender}"


def get_data(sender: str) -> dict:
    raw = get_redis_client().get(data_key(sender))
    return json.loads(raw) if raw else {}


def set_data(sender: str, data: dict):
    get_redis_client().setex(data_key(sender), 60 * 60, json.dumps(data))


def get_history(sender: str) -> list:
    return get_data(sender).get("messages", [])


def add_message(sender: str, role: str, text_content: str):
    data = get_data(sender)
    messages = data.get("messages", [])
    messages.append({"role": role, "content": [{"type": "text", "text": text_content or ""}]})
    data["messages"] = messages
    set_data(sender, data)


def add_message_raw(sender: str, role: str, content):
    data = get_data(sender)
    messages = data.get("messages", [])
    messages.append({"role": role, "content": content})
    data["messages"] = messages
    set_data(sender, data)


def _resolve_checkout_date(check_in_raw, check_out_raw, nights_raw) -> str | None:
    if check_out_raw:
        return str(check_out_raw).strip()
    if check_in_raw and nights_raw is not None:
        ci = date.fromisoformat(str(check_in_raw).strip())
        nights_int = int(nights_raw)
        if nights_int < 1:
            raise ValueError("nights must be at least 1.")
        return (ci + timedelta(days=nights_int)).isoformat()
    return None


def _send_text_and_record(sender: str, msg_body: str, headers: dict, url: str):
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": sender,
        "type": "text",
        "text": {"body": msg_body},
    }
    try:
        send_whatsapp_message(payload, headers, url)
        process_ai_message.delay({"to": sender, "role": "bot", "content": msg_body})
    except Exception as exc:
        logger.exception("Failed sending WhatsApp message to %s: %s", sender, exc)


@shared_task(bind=True, max_retries=3, default_retry_delay=10)
def process_webhook(self, payload: dict):
    url = whatsapp_messages_url()
    headers = whatsapp_auth_headers()
    client = get_deepseek_client()

    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})

            profile_name = None
            try:
                profile_name = value["contacts"][0]["profile"]["name"]
            except Exception:
                pass

            messages = value.get("messages")
            if not messages:
                continue

            msg = messages[0]
            sender = msg.get("from") or msg.get("from_user_id")
            if not sender:
                continue

            _, _, button_msg_id, text_body, media_id, _, _, _ = extract_message_fields(msg)
            if button_msg_id:
                text_body = button_msg_id
            if media_id:
                text_body = "[Media message received]"

            add_message(sender, "user", text_body or "")

            message = client.messages.create(
                model=settings.DEEPSEEK_MODEL,
                max_tokens=1000,
                system=get_ai_instruction(),
                tools=get_ds_function_tools(),
                messages=get_history(sender),
            )

            assistant_content = serialize_content_blocks(message.content)
            add_message_raw(sender, "assistant", assistant_content)

            tool_results = []
            message_sent_already = False

            for block in message.content:
                if block.type != "tool_use":
                    continue

                result = {"success": False, "reason": "issues"}

                if block.name == "create_booking":
                    try:
                        wp_user = store_user(profile_name, sender)
                        resolved_check_out = _resolve_checkout_date(
                            block.input.get("check_in"),
                            block.input.get("check_out"),
                            block.input.get("nights"),
                        )
                        created = create_booking(
                            booked_by_user=wp_user,
                            guest_name=block.input.get("name"),
                            contact_number=block.input.get("contact_number") or sender,
                            check_in=block.input.get("check_in"),
                            check_out=resolved_check_out,
                            adults=block.input.get("adults"),
                            children=block.input.get("children", 0),
                            room_names=block.input.get("room_names"),
                            special_requests=block.input.get("special_requests", ""),
                            dining_preferences=block.input.get("dining_preferences", ""),
                            allergies=block.input.get("allergies", ""),
                        )
                        if created["success"]:
                            result = {"success": True, "booking_data": created["booking_data"]}
                        else:
                            result = created
                    except Exception as exc:
                        logger.exception("create_booking tool failed: %s", exc)
                        result = {"success": False, "reason": "issues"}

                    _send_text_and_record(sender, get_booking_message(result), headers, url)

                    notify_numbers = parse_whatsapp_numbers(getattr(settings, "BOOKING_NOTIFY_NUMBER", ""))
                    if result.get("success") and notify_numbers:
                        booking = result["booking_data"]
                        for notify_num in notify_numbers:
                            try:
                                send_dawa_booking_notification(
                                    notify_num,
                                    booking["guest_name"],
                                    booking["contact_number"],
                                    booking["check_in"],
                                    booking["check_out"],
                                    booking["adults"],
                                    booking["children"],
                                    booking["room_names"],
                                    headers,
                                    url,
                                )
                            except Exception as exc:
                                logger.exception(
                                    "Sending WhatsApp booking notification to %s failed: %s",
                                    notify_num,
                                    exc,
                                )
                    elif result.get("success"):
                        logger.info("BOOKING_NOTIFY_NUMBER is not set; skipping WhatsApp booking notification.")

                    message_sent_already = True

                elif block.name == "cancel_booking":
                    try:
                        booking = cancel_booking(block.input.get("booking_id"))
                        result = (
                            {"success": True, "booking_data": booking}
                            if booking
                            else {"success": False, "reason": "Booking not found."}
                        )
                    except Exception as exc:
                        logger.exception("cancel_booking tool failed: %s", exc)
                        result = {"success": False, "reason": "issues"}

                    _send_text_and_record(sender, get_cancellation_message(result), headers, url)
                    message_sent_already = True

                elif block.name == "show_booking_info":
                    try:
                        booking = get_booking(block.input.get("booking_id"))
                        result = (
                            {"success": True, "booking_data": booking}
                            if booking
                            else {"success": False, "reason": "Booking not found."}
                        )
                    except Exception as exc:
                        logger.exception("show_booking_info tool failed: %s", exc)
                        result = {"success": False, "reason": "issues"}

                    _send_text_and_record(sender, get_booking_info_message(result), headers, url)
                    message_sent_already = True

                elif block.name == "update_booking":
                    try:
                        changes = {k: v for k, v in block.input.items() if k != "booking_id" and v is not None}
                        updated = update_booking(block.input.get("booking_id"), **changes)
                        if updated is None:
                            result = {"success": False, "reason": "Booking not found."}
                        elif updated.get("success") is False:
                            result = updated
                        elif "booking_data" in updated:
                            result = {"success": True, "booking_data": updated["booking_data"]}
                        else:
                            result = {"success": True, "booking_data": updated}
                    except ValueError as exc:
                        result = {"success": False, "reason": str(exc)}
                    except Exception as exc:
                        logger.exception("update_booking tool failed: %s", exc)
                        result = {"success": False, "reason": "issues"}

                    _send_text_and_record(sender, get_update_message(result), headers, url)
                    message_sent_already = True

                elif block.name == "show_available_rooms":
                    check_in = block.input.get("check_in")
                    check_out = block.input.get("check_out")
                    try:
                        check_out = _resolve_checkout_date(check_in, check_out, block.input.get("nights"))
                        rooms_list = get_available_rooms(check_in, check_out)
                        result = {
                            "success": True,
                            "check_in": check_in,
                            "check_out": check_out,
                            "rooms": rooms_list,
                        }
                    except ValueError as exc:
                        rooms_list = []
                        result = {"success": False, "reason": str(exc)}
                    except Exception as exc:
                        logger.exception("show_available_rooms tool failed: %s", exc)
                        rooms_list = []
                        result = {"success": False, "reason": "issues"}

                    _send_text_and_record(sender, get_available_rooms_message(result), headers, url)

                    if rooms_list:
                        try:
                            img_payload = available_rooms_image_payload(sender, rooms_list, check_in or "", check_out or "")
                            if img_payload:
                                send_whatsapp_message(img_payload, headers, url)
                                process_ai_message.delay({
                                    "to": sender,
                                    "role": "bot",
                                    "content": "[Available rooms photo preview]",
                                })
                        except Exception as exc:
                            logger.exception("Failed sending available room images to %s: %s", sender, exc)
                    message_sent_already = True

                elif block.name == "show_room_images":
                    room_name = (block.input.get("room_name") or "").strip()
                    try:
                        room = Room.objects.filter(
                            room_name__iexact=room_name,
                            is_active=True,
                        ).first()
                        if not room:
                            result = {"success": False, "reason": f"Room '{room_name}' not found."}
                            _send_text_and_record(
                                sender,
                                f"Sorry, I could not find a room named *{room_name}*.",
                                headers,
                                url,
                            )
                        else:
                            payloads = room_images_payloads(sender, room)
                            price_txt = f" — ${room.price_per_night}/night" if room.price_per_night is not None else ""
                            summary = (
                                f"*{room.room_name}* ({room.get_floor_display()}, up to {room.max_guests} guests){price_txt}"
                            )
                            if room.description:
                                summary = f"{summary}\n{room.description}"
                            if payloads:
                                result = {"success": True, "room_name": room.room_name, "images_sent": len(room.images or [])}
                                for p in payloads:
                                    send_whatsapp_message(p, headers, url)
                                process_ai_message.delay({
                                    "to": sender,
                                    "role": "bot",
                                    "content": f"[Room photos: {room.room_name}]\n{summary}",
                                })
                            else:
                                result = {"success": True, "room_name": room.room_name, "images_sent": 0}
                                _send_text_and_record(
                                    sender,
                                    f"{summary}\n\nNo custom photos are uploaded for this room yet. Ask for *gallery* to see villa photos!",
                                    headers,
                                    url,
                                )
                    except Exception as exc:
                        logger.exception("show_room_images tool failed: %s", exc)
                        result = {"success": False, "reason": "issues"}
                        _send_text_and_record(
                            sender,
                            "Sorry, I could not send the room photos right now. Please try again shortly.",
                            headers,
                            url,
                        )
                    message_sent_already = True

                elif block.name == "transfer_to_human":
                    try:
                        result = {"success": bool(turn_off_auto_bot(sender))}
                        if not result["success"]:
                            result["reason"] = "User not found."
                    except Exception as exc:
                        logger.exception("transfer_to_human tool failed: %s", exc)
                        result = {"success": False, "reason": "issues"}

                    if result["success"]:
                        msg_body = (
                            "Connecting you with a Dawa Village advisor now. "
                            "Someone from our team will reply here shortly."
                        )
                    else:
                        msg_body = "Sorry, we couldn't connect you right now. Please try again in a moment."
                    _send_text_and_record(sender, msg_body, headers, url)

                    if result["success"]:
                        notify_raw = (
                            getattr(settings, "ADMIN_CONNECT_NOTIFY_NUMBER", "").strip()
                            or getattr(settings, "BOOKING_NOTIFY_NUMBER", "").strip()
                        )
                        notify_numbers = parse_whatsapp_numbers(notify_raw)
                        if notify_numbers:
                            display_name = (profile_name or "").strip()
                            if not display_name:
                                try:
                                    wp_user = WhatsAppUser.objects.filter(wp_number=sender).only("wp_name").first()
                                    display_name = (wp_user.wp_name or "").strip() if wp_user else ""
                                except Exception:
                                    display_name = ""
                            display_name = display_name or sender
                            for notify_num in notify_numbers:
                                try:
                                    send_dawa_admin_connect_notification(
                                        notify_num,
                                        display_name,
                                        sender,
                                        headers,
                                        url,
                                    )
                                except Exception as exc:
                                    logger.exception(
                                        "Sending WhatsApp admin connect notification to %s failed: %s",
                                        notify_num,
                                        exc,
                                    )
                        else:
                            logger.info(
                                "ADMIN_CONNECT_NOTIFY_NUMBER/BOOKING_NOTIFY_NUMBER is not set; "
                                "skipping admin connect notification."
                            )

                    message_sent_already = True

                elif block.name == "show_gallery":
                    try:
                        carousel_payload = villa_pictures_carousel_payload(sender)
                        msg_body = "[Villa pictures carousel]"
                        result = {"success": True}
                        try:
                            send_whatsapp_message(carousel_payload, headers, url)
                            process_ai_message.delay({"to": sender, "role": "bot", "content": msg_body})
                        except Exception as exc:
                            logger.exception("Failed sending gallery carousel to %s: %s", sender, exc)
                    except Exception as exc:
                        logger.exception("show_gallery tool failed: %s", exc)
                        result = {"success": False, "reason": "issues"}
                        _send_text_and_record(
                            sender,
                            "Sorry, we could not show the pictures right now. Please try again later, or ask to speak with our team.",
                            headers,
                            url,
                        )
                    message_sent_already = True

                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": json.dumps(result, ensure_ascii=False),
                })

            if tool_results:
                add_message_raw(sender, "user", tool_results)

            if message_sent_already:
                return "okay"

            final_response = polish_whatsapp_text(get_deepseek_response_text(message))
            if final_response:
                _send_text_and_record(sender, final_response, headers, url)

    return "okay"


@shared_task(bind=True, max_retries=3, default_retry_delay=10)
def process_ai_message(self, payload: dict):
    store_message(
        wp_number=payload.get("to"),
        role=payload.get("role"),
        content=payload.get("content"),
    )
    return "okay"
