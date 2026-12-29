from pathlib import Path

import httpx
import json

def send_whatsapp_message(payload: dict, headers: dict, url: str):
    """Helper function to send WhatsApp messages"""
    with httpx.Client() as client:
        resp = client.post(
            url,
            headers=headers,
            json=payload,
            timeout=30
        )

        print("\n========== WHATSAPP DEBUG ==========")
        print("URL:")
        print(url)

        print("\nSTATUS:")
        print(resp.status_code)

        print("\nREQUEST PAYLOAD:")
        print(json.dumps(payload, indent=2))

        print("\nMETA RESPONSE BODY:")
        print(resp.text)

        try:
            print("\nMETA RESPONSE JSON:")
            print(json.dumps(resp.json(), indent=2))
        except Exception:
            pass

        print("====================================\n")

        if not resp.is_success:
            return {
                "success": False,
                "status_code": resp.status_code,
                "response": resp.text
            }

        return resp.json()


def is_inbound_message_event(data: dict) -> bool:
    """
    Same logic as your Flask version:
    if payload has 'statuses' under entry[0].changes[0].value -> not inbound message
    """
    value = data.get("entry", [{}])[0].get("changes", [{}])[0].get("value", {})
    if "statuses" in value:
        return False
    return True


def extract_message_fields(msg: dict):
    """
    Extract commonly used fields from a WhatsApp Cloud API message.

    Returns:
        (
            msg_type,
            list_msg_id,
            button_msg_id,
            text_body,
            media_id,
            latitude,
            longitude,
        )
    """

    msg_type = msg.get("type")

    list_msg_id = None
    button_msg_id = None
    text_body = None
    media_id = None
    latitude = None
    longitude = None
    media_mime_type = None

    # --------------------------------------------------
    # TEXT MESSAGE
    # --------------------------------------------------
    if msg_type == "text":
        text_body = msg.get("text", {}).get("body")

    # --------------------------------------------------
    # INTERACTIVE MESSAGE
    # List reply / Reply button
    # --------------------------------------------------
    elif msg_type == "interactive":
        interactive = msg.get("interactive", {})
        interactive_type = interactive.get("type")

        # User clicked a list item
        if interactive_type == "list_reply":
            msg_type = "interactive_list_reply"
            list_reply = interactive.get("list_reply", {})

            list_msg_id = list_reply.get("id")

            # Optional: useful if you want the visible title too
            text_body = list_reply.get("title")

        # User clicked an interactive reply button
        elif interactive_type == "button_reply":
            msg_type = "interactive_button_reply"
            button_reply = interactive.get("button_reply", {})

            button_msg_id = button_reply.get("id")

            # Visible button text
            text_body = button_reply.get("title")

    # --------------------------------------------------
    # OLD / TEMPLATE BUTTON MESSAGE
    # --------------------------------------------------
    elif msg_type == "interactive_button_reply":
        button = msg.get("button", {})

        # Button payload is normally what you should use
        button_msg_id = button.get("payload")

        # Visible button text
        text_body = button.get("text")

    # --------------------------------------------------
    # IMAGE
    # --------------------------------------------------
    elif msg_type == "image":
        image = msg.get("image", {})

        media_id = image.get("id")
        text_body = image.get("caption")
        media_mime_type = image.get("mime_type")

    # --------------------------------------------------
    # VIDEO
    # --------------------------------------------------
    elif msg_type == "video":
        video = msg.get("video", {})

        media_id = video.get("id")
        text_body = video.get("caption")
        media_mime_type = video.get("mime_type")

    # --------------------------------------------------
    # DOCUMENT
    # --------------------------------------------------
    elif msg_type == "document":
        document = msg.get("document", {})

        media_id = document.get("id")
        media_mime_type = document.get("mime_type")

        # Prefer caption, otherwise filename
        text_body = (
            document.get("caption")
            or document.get("filename")
        )

    # --------------------------------------------------
    # AUDIO
    # --------------------------------------------------
    elif msg_type == "audio":
        audio = msg.get("audio", {})
        media_id = audio.get("id")
        media_mime_type = audio.get("mime_type")
    # --------------------------------------------------
    # STICKER
    # --------------------------------------------------
    elif msg_type == "sticker":
        sticker = msg.get("sticker", {})
        media_id = sticker.get("id")
        media_mime_type = sticker.get("mime_type")

    # --------------------------------------------------
    # LOCATION
    # --------------------------------------------------
    elif msg_type == "location":
        location = msg.get("location", {})

        latitude = location.get("latitude")
        longitude = location.get("longitude")

        # Optional descriptive location information
        location_name = location.get("name")
        location_address = location.get("address")

        if location_name and location_address:
            text_body = f"{location_name} - {location_address}"
        elif location_name:
            text_body = location_name
        elif location_address:
            text_body = location_address

    # --------------------------------------------------
    # CONTACT MESSAGE
    # --------------------------------------------------
    elif msg_type == "contacts":
        contacts = msg.get("contacts", [])

        if contacts:
            contact = contacts[0]

            name = contact.get("name", {})
            text_body = name.get("formatted_name")

    # --------------------------------------------------
    # REACTION
    # --------------------------------------------------
    elif msg_type == "reaction":
        reaction = msg.get("reaction", {})

        # Emoji itself
        text_body = reaction.get("emoji")

        # Message being reacted to
        button_msg_id = reaction.get("message_id")

    elif msg_type == "button":
        button_reply = msg.get("button", {})
        button_msg_id = button_reply["payload"]
        text_body = button_reply["text"]


    # --------------------------------------------------
    # UNKNOWN / UNSUPPORTED
    # --------------------------------------------------
    else:
        print(f"⚠️ Unsupported message type: {msg_type}")

    return (
        msg_type,
        list_msg_id,
        button_msg_id,
        text_body,
        media_id,
        latitude,
        longitude,
        media_mime_type
    )


def get_booking_message(result: dict) -> str:
    """WhatsApp text for the result of bookings.create_booking"""
    if not result["success"]:
        reason = result["reason"]
        print(f"Booking failed: {reason}")
        if reason == "issues":
            reason = "Something went wrong with the booking details."
        reason = reason.replace("check_in", "The check-in date")
        return (
            f"Sorry, we could not complete your booking. {reason}\n\n"
            "Please check your details and try again, or ask to speak with our team."
        )

    booking = result["booking_data"]
    lines = [
        "Your booking at Dawa Village is confirmed! ✅",
        "",
        f"*Booking ID:* {booking['id']}",
        f"*Name:* {booking['guest_name']}",
        f"*Contact:* {booking['contact_number']}",
        f"*Check-in:* {booking['check_in']}",
        f"*Check-out:* {booking['check_out']}",
        f"*Guests:* {booking['adults']} adult(s), {booking['children']} child(ren)",
        f"*Room(s):* {', '.join(booking['room_names'])}",
    ]
    if booking["total_price"] is not None:
        lines.append(f"*Total price:* {booking['total_price']}")
    lines += ["", "Please keep your booking ID. You will need it to view, change or cancel your booking."]
    return "\n".join(lines)


def get_cancellation_message(result: dict) -> str:
    """WhatsApp text for the result of the cancel_booking tool"""
    if not result["success"]:
        if result["reason"] == "issues":
            return "Sorry, something went wrong and we could not cancel your booking. Please try again, or ask to speak with our team."
        return "Sorry, we could not find a booking with that ID. Please check your booking ID and try again."

    booking = result["booking_data"]
    return "\n".join([
        "Your booking at Dawa Village has been cancelled.",
        "",
        f"*Booking ID:* {booking['id']}",
        f"*Name:* {booking['guest_name']}",
        f"*Check-in:* {booking['check_in']}",
        f"*Check-out:* {booking['check_out']}",
        f"*Room(s):* {', '.join(booking['room_names'])}",
        "",
        "Would you like to make a new booking, or is there anything else we can help you with?",
    ])


def get_booking_info_message(result: dict, heading="Here are your booking details at Dawa Village:") -> str:
    """WhatsApp text for the result of the show_booking_info tool"""
    if not result["success"]:
        if result["reason"] == "issues":
            return "Sorry, something went wrong and we could not get your booking. Please try again, or ask to speak with our team."
        return "Sorry, we could not find a booking with that ID. Please check your booking ID and try again."

    booking = result["booking_data"]
    lines = [
        heading,
        "",
        f"*Booking ID:* {booking['id']}",
        f"*Status:* {booking['status'].capitalize()}",
        f"*Name:* {booking['guest_name']}",
        f"*Contact:* {booking['contact_number']}",
        f"*Check-in:* {booking['check_in']}",
        f"*Check-out:* {booking['check_out']}",
        f"*Guests:* {booking['adults']} adult(s), {booking['children']} child(ren)",
        f"*Room(s):* {', '.join(booking['room_names'])}",
    ]
    for label, field in (
        ("Special requests", "special_requests"),
        ("Dining preferences", "dining_preferences"),
        ("Allergies", "allergies"),
        ("Total price", "total_price"),
    ):
        if booking[field]:
            lines.append(f"*{label}:* {booking[field]}")

    if booking["status"] == "cancelled":
        lines += ["", "Would you like to make a new booking, or is there anything else we can help you with?"]
    else:
        lines += ["", "Would you like to change anything in your booking, or is there anything else we can help you with?"]
    return "\n".join(lines)


def _readable_reason(reason: str) -> str:
    """Turn a reason from bookings.py into a sentence for the guest"""
    if reason.startswith("issues"):
        reason = "something went wrong with the booking details."
    reason = reason.replace("check_in", "the check-in date").replace("check_out", "the check-out date")
    return reason[0].upper() + reason[1:]


def get_update_message(result: dict) -> str:
    """WhatsApp text for the result of the update_booking tool"""
    if result["success"]:
        return get_booking_info_message(result, "Your booking at Dawa Village has been updated! ✅")

    return (
        f"Sorry, we could not update your booking. {_readable_reason(result['reason'])}\n\n"
        "Please check your details and try again, or ask to speak with our team."
    )


def get_available_rooms_message(result: dict) -> str:
    """WhatsApp text for the result of the show_available_rooms tool"""
    if not result["success"]:
        if result["reason"] == "issues":
            return "Sorry, something went wrong and we could not check the available rooms. Please try again, or ask to speak with our team."
        return f"Sorry, we could not check the available rooms. {_readable_reason(result['reason'])}"

    dates = f"from {result['check_in']} to {result['check_out']}"
    if not result["rooms"]:
        return f"Sorry, no rooms are available {dates}. Would you like to try other dates?"

    lines = [f"Available rooms at Dawa Village {dates}:"]
    for room in result["rooms"]:
        lines += ["", f"*{room['room_name']}* ({room['floor'].replace('_', ' ')})"]
        if room["description"]:
            lines.append(room["description"])
        if room["max_guests"]:
            lines.append(f"Sleeps up to {room['max_guests']}")
        if room["price_per_night"] is not None:
            lines.append(f"Price per night: {room['price_per_night']}")
    lines += ["", "Which room(s) would you like to book?"]
    return "\n".join(lines)


def send_dawa_booking_notification(recipient_whatsapp, user_name, user_whatsapp, check_in_date, check_out_date,
                                   adults, children, rooms: list, headers: dict, url: str):
    """Send the dawa_new_room_booking template message to recipient_whatsapp"""
    # Order matches the template: {{1}} guest name, {{2}} contact number, {{3}} check-in, {{4}} check-out,
    # {{5}} adults, {{6}} children, {{7}} rooms
    values = [user_name, user_whatsapp, check_in_date, check_out_date, adults, children, ", ".join(rooms)]
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": recipient_whatsapp,
        "type": "template",
        "template": {
            "name": "dawa_booking_notification",
            "language": {"code": "en"},
            "components": [{
                "type": "body",
                "parameters": [{"type": "text", "text": str(value)} for value in values]
            }]
        }
    }
    return send_whatsapp_message(payload, headers, url)
