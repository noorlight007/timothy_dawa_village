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


