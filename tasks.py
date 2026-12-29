from celery_app import celery
# Utils import
from utils import (send_whatsapp_message, extract_message_fields, get_booking_message, get_cancellation_message,
                   get_booking_info_message, get_update_message, get_available_rooms_message,
                   send_dawa_booking_notification)
from bookings import create_booking, cancel_booking, get_booking, update_booking, get_available_rooms
from wp_carousel_msg import villa_pictures_carousel_payload
from deepseek_utils import (get_ds_function_tools, get_ai_instruction, serialize_content_blocks, get_deepseek_response_text)
from users_db import (store_user, store_message, get_all_users, turn_on_auto_bot, turn_off_auto_bot, check_auto_bot_status,
                      check_if_last_message_within_timeframe, get_message_history, clear_message_history)

import os, json
from dotenv import load_dotenv
load_dotenv()

PHONE_NUMBER_ID=os.getenv("PHONE_NUMBER_ID")
ACCESS_TOKEN = os.getenv("ACCESS_TOKEN")
VERIFY_TOKEN = os.getenv("VERIFY_TOKEN")
# WhatsApp number that is notified of every new booking
BOOKING_NOTIFY_NUMBER = os.getenv("BOOKING_NOTIFY_NUMBER")
ANTHROPIC_BASE_URL = os.getenv("ANTHROPIC_BASE_URL")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")

import redis
r = redis.Redis(host="localhost", port=6379, decode_responses=True)

import anthropic
deepseek_client = anthropic.Anthropic(
    api_key= ANTHROPIC_API_KEY,
    base_url= ANTHROPIC_BASE_URL
)

# Redis Data related
###############################
def data_key(sender):
    return f"dawa_wa:data:{sender}"

def get_data(sender) -> dict:
    """Get stored conversation data for a user"""
    data = r.get(data_key(sender))
    if data:
        return json.loads(data)
    return {}

def set_data(sender, data: dict):
    """Store conversation data for a user"""
    r.setex(data_key(sender), 60*60, json.dumps(data))  # 60 minutes TTL

def update_data(sender, key: str, value: any):
    """Update a specific field in user's conversation data"""
    data = get_data(sender)
    data[key] = value
    set_data(sender, data)

def clear_data(sender) -> bool:
    """Clear all stored data for a user"""
    return r.delete(data_key(sender)) == 1
###############################

# Conversation history
###############################

def get_history(sender) -> list:
    """Get conversation history for a WhatsApp user."""

    data = get_data(sender)

    return data.get("messages", [])


def add_message(sender, role: str, text_content: str):
    """Add a message to the user's conversation history."""

    data = get_data(sender)

    messages = data.get("messages", [])

    messages.append({
        "role": role,
        "content": [
            {
                "type": "text",
                "text": text_content
            }
        ]
    })

    data["messages"] = messages

    set_data(sender, data)


def clear_history(sender) -> bool:
    """Clear only the conversation history."""

    data = get_data(sender)

    if "messages" not in data:
        return False

    del data["messages"]

    set_data(sender, data)

    return True

###############################

# More data related
def add_message_raw(sender, role, content):
    data = get_data(sender)
    messages = data.get("messages", [])

    messages.append({
        "role": role,
        "content": content
    })

    data["messages"] = messages
    set_data(sender, data)



def add_tool_results(sender, tool_results):
    data = get_data(sender)

    messages = data.get("messages", [])

    messages.append({
        "role": "user",
        "content": tool_results
    })

    data["messages"] = messages

    set_data(sender, data)

#######################################################################

@celery.task(bind=True, max_retries=3, default_retry_delay=10)
def process_webhook(self, payload: dict):
    
    
    data = payload
    # print(data)

    url = f"https://graph.facebook.com/v27.0/{PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }

    for entry in data.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})

            # Profile name (if present)
            profile_name = None
            sender = None
            try:
                profile_name = value["contacts"][0]["profile"]["name"]
                print(f"Profile name = {profile_name}")
            except Exception:
                pass

            messages = value.get("messages")
            if not messages:
                continue  # could be a status/event update

            msg = messages[0]
            print(msg)
            msg_id = msg.get("id")    

            # Sender WhatsApp ID (phone number in international format without +)
            sender = msg.get("from")
            print(f"👤 Sender = {sender}")
            if not sender:
                sender = msg.get("from_user_id")

            # clear_data(sender)

            msg_type, list_msg_id, button_msg_id, text_body, media_id, latitude, longitude, media_mime_type = extract_message_fields(msg)
            
            if button_msg_id:
                text_body = button_msg_id
            
            if media_id:
                text_body = "[Media message received]"

            add_message(sender, "user", text_body)

            message = deepseek_client.messages.create(
                model="deepseek-flash",
                max_tokens=1000,
                system= get_ai_instruction(),
                tools = get_ds_function_tools(),
                messages= get_history(sender)
            )

            tool_results = []

            # Convert SDK objects -> JSON-compatible dictionaries
            assistant_content = serialize_content_blocks(message.content)

            # Store DeepSeek's complete response:
            # thinking + text + tool_use
            add_message_raw(
                sender,
                "assistant",
                assistant_content
            )

            message_sent_already = False
            for block in message.content:
                if block.type != "tool_use":
                    continue

                result = {"sent": "okay"}

                # For create_booking function tool
                if block.name == "create_booking":
                    try:
                        result = create_booking(
                            booked_by_user_id=store_user(profile_name, sender).id,
                            guest_name=block.input.get("name"),
                            contact_number=block.input.get("contact_number") or sender,
                            check_in=block.input.get("check_in"),
                            check_out=block.input.get("check_out"),
                            adults=block.input.get("adults"),
                            children=block.input.get("children"),
                            room_names=block.input.get("room_names"),
                            special_requests=block.input.get("special_requests"),
                            dining_preferences=block.input.get("dining_preferences"),
                            allergies=block.input.get("allergies"),
                        )
                    except Exception as e:
                        print(f"create_booking failed: {e!r}")
                        result = {"success": False, "reason": "issues"}

                    msg_body = get_booking_message(result)
                    user_payload = {
                        "messaging_product": "whatsapp",
                        "recipient_type": "individual",
                        "to": sender,
                        "type": "text",
                        "text": {
                            "body": msg_body
                        }
                    }

                    # send_whatsapp_message(user_payload, headers, url)

                    # A failed send must not stop the tool result below from being saved: DeepSeek rejects a history without it
                    try:
                        send_whatsapp_message(user_payload, headers, url)
                        process_ai_message.delay({"to": sender, "role": "bot", "content": msg_body})
                    except Exception as e:
                        print(f"Sending the booking message failed: {e!r}")

                    if result["success"] and not BOOKING_NOTIFY_NUMBER:
                        print("BOOKING_NOTIFY_NUMBER is not set, booking notification not sent")
                    elif result["success"]:
                        booking = result["booking_data"]
                        try:
                            send_dawa_booking_notification(
                                BOOKING_NOTIFY_NUMBER, booking["guest_name"], booking["contact_number"],
                                booking["check_in"], booking["check_out"], booking["adults"], booking["children"],
                                booking["room_names"], headers, url
                            )
                        except Exception as e:
                            print(f"Sending the booking notification failed: {e!r}")

                    # marking that a message has already been sent to the user, so we don't send DeepSeek's text response again.
                    message_sent_already = True

                if block.name == "cancel_booking":
                    try:
                        booking = cancel_booking(block.input.get("booking_id"))
                        if booking:
                            result = {"success": True, "booking_data": booking}
                        else:
                            result = {"success": False, "reason": "Booking not found."}
                    except Exception as e:
                        print(f"cancel_booking failed: {e!r}")
                        result = {"success": False, "reason": "issues"}

                    msg_body = get_cancellation_message(result)
                    user_payload = {
                        "messaging_product": "whatsapp",
                        "recipient_type": "individual",
                        "to": sender,
                        "type": "text",
                        "text": {
                            "body": msg_body
                        }
                    }

                    # send_whatsapp_message(user_payload, headers, url)

                    # A failed send must not stop the tool result below from being saved: DeepSeek rejects a history without it
                    try:
                        send_whatsapp_message(user_payload, headers, url)
                        process_ai_message.delay({"to": sender, "role": "bot", "content": msg_body})
                    except Exception as e:
                        print(f"Sending the cancellation message failed: {e!r}")

                    # marking that a message has already been sent to the user, so we don't send DeepSeek's text response again.
                    message_sent_already = True
                
                if block.name == "show_booking_info":
                    try:
                        booking = get_booking(block.input.get("booking_id"))
                        if booking:
                            result = {"success": True, "booking_data": booking}
                        else:
                            result = {"success": False, "reason": "Booking not found."}
                    except Exception as e:
                        print(f"show_booking_info failed: {e!r}")
                        result = {"success": False, "reason": "issues"}

                    msg_body = get_booking_info_message(result)
                    user_payload = {
                        "messaging_product": "whatsapp",
                        "recipient_type": "individual",
                        "to": sender,
                        "type": "text",
                        "text": {
                            "body": msg_body
                        }
                    }


                    # A failed send must not stop the tool result below from being saved: DeepSeek rejects a history without it
                    try:
                        send_whatsapp_message(user_payload, headers, url)
                        process_ai_message.delay({"to": sender, "role": "bot", "content": msg_body})
                    except Exception as e:
                        print(f"Sending the booking info message failed: {e!r}")

                    # marking that a message has already been sent to the user, so we don't send DeepSeek's text response again.
                    message_sent_already = True

                if block.name == "update_booking":
                    try:
                        # A null means "not changed", like a field that was left out
                        changes = {k: v for k, v in block.input.items() if k != "booking_id" and v is not None}
                        booking = update_booking(block.input.get("booking_id"), **changes)
                        if not booking:
                            result = {"success": False, "reason": "Booking not found."}
                        elif booking.get("success") is False:
                            result = booking
                        else:
                            result = {"success": True, "booking_data": booking}
                    except ValueError as e:
                        # Invalid dates or rooms, or rooms already booked: the guest can fix these
                        result = {"success": False, "reason": str(e)}
                    except Exception as e:
                        print(f"update_booking failed: {e!r}")
                        result = {"success": False, "reason": "issues"}

                    msg_body = get_update_message(result)
                    user_payload = {
                        "messaging_product": "whatsapp",
                        "recipient_type": "individual",
                        "to": sender,
                        "type": "text",
                        "text": {
                            "body": msg_body
                        }
                    }

                    # A failed send must not stop the tool result below from being saved: DeepSeek rejects a history without it
                    try:
                        send_whatsapp_message(user_payload, headers, url)
                        process_ai_message.delay({"to": sender, "role": "bot", "content": msg_body})
                    except Exception as e:
                        print(f"Sending the update message failed: {e!r}")

                    # marking that a message has already been sent to the user, so we don't send DeepSeek's text response again.
                    message_sent_already = True

                if block.name == "show_available_rooms":
                    check_in, check_out = block.input.get("check_in"), block.input.get("check_out")
                    try:
                        result = {
                            "success": True,
                            "check_in": check_in,
                            "check_out": check_out,
                            "rooms": get_available_rooms(check_in, check_out)
                        }
                    except ValueError as e:
                        # Invalid dates: the guest can fix these
                        result = {"success": False, "reason": str(e)}
                    except Exception as e:
                        print(f"show_available_rooms failed: {e!r}")
                        result = {"success": False, "reason": "issues"}

                    msg_body = get_available_rooms_message(result)
                    user_payload = {
                        "messaging_product": "whatsapp",
                        "recipient_type": "individual",
                        "to": sender,
                        "type": "text",
                        "text": {
                            "body": msg_body
                        }
                    }

                    # A failed send must not stop the tool result below from being saved: DeepSeek rejects a history without it
                    try:
                        send_whatsapp_message(user_payload, headers, url)
                        process_ai_message.delay({"to": sender, "role": "bot", "content": msg_body})
                    except Exception as e:
                        print(f"Sending the available rooms message failed: {e!r}")

                    # marking that a message has already been sent to the user, so we don't send DeepSeek's text response again.
                    message_sent_already = True

                if block.name == "transfer_to_human":
                    try:
                        if turn_off_auto_bot(sender):
                            result = {"success": True}
                        else:
                            result = {"success": False, "reason": "User not found."}
                    except Exception as e:
                        print(f"transfer_to_human failed: {e!r}")
                        result = {"success": False, "reason": "issues"}

                    if result["success"]:
                        msg_body = "Thank you! We are transferring you to our team. A representative of Dawa Village will reply to you here soon."
                    else:
                        msg_body = "Sorry, something went wrong and we could not transfer you to our team. Please try again."
                    user_payload = {
                        "messaging_product": "whatsapp",
                        "recipient_type": "individual",
                        "to": sender,
                        "type": "text",
                        "text": {
                            "body": msg_body
                        }
                    }

                    # A failed send must not stop the tool result below from being saved: DeepSeek rejects a history without it
                    try:
                        send_whatsapp_message(user_payload, headers, url)
                        process_ai_message.delay({"to": sender, "role": "bot", "content": msg_body})
                    except Exception as e:
                        print(f"Sending the transfer message failed: {e!r}")

                    # marking that a message has already been sent to the user, so we don't send DeepSeek's text response again.
                    message_sent_already = True

                if block.name == "show_gallery":
                    try:
                        user_payload = villa_pictures_carousel_payload(sender)
                        msg_body = "[Villa pictures carousel]"
                        result = {"success": True}
                    except Exception as e:
                        print(f"show_gallery failed: {e!r}")
                        result = {"success": False, "reason": "issues"}
                        msg_body = "Sorry, we could not show the pictures right now. Please try again later, or ask to speak with our team."
                        user_payload = {
                            "messaging_product": "whatsapp",
                            "recipient_type": "individual",
                            "to": sender,
                            "type": "text",
                            "text": {
                                "body": msg_body
                            }
                        }

                    # A failed send must not stop the tool result below from being saved: DeepSeek rejects a history without it
                    try:
                        send_whatsapp_message(user_payload, headers, url)
                        process_ai_message.delay({"to": sender, "role": "bot", "content": msg_body})
                    except Exception as e:
                        print(f"Sending the gallery message failed: {e!r}")

                    # marking that a message has already been sent to the user, so we don't send DeepSeek's text response again.
                    message_sent_already = True

                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": json.dumps(result, ensure_ascii=False)
                })

            

            if tool_results:

                # IMPORTANT:
                # Save DeepSeek's complete response containing tool_use
                add_message_raw(
                    sender,
                    "user",
                    tool_results
                )

            if message_sent_already:
                # If a message was already sent to the user (e.g., a carousel),
                # we don't need to send DeepSeek's text response again.
                return "okay"
            deepseek_resposne = message
            final_response = get_deepseek_response_text(deepseek_resposne)
            print(final_response)

            payload = {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": sender,
                "type": "text",
                "text": {
                    "body": final_response
                }
            }

            storing_payload = {"to": sender, "role": "bot", "content": final_response}

            
            send_whatsapp_message(payload, headers, url)

            process_ai_message.delay(storing_payload)

            # add_message(sender, "assistant", final_response)

            return "okay"


@celery.task(bind=True, max_retries=3, default_retry_delay=10)
def process_ai_message(self, payload: dict):
    print("Processing AI message...")

    store_message( 
        wp_number=payload.get("to"),
        role=payload.get("role"),
        content=payload.get("content")
    )

    ## We will store  the message history here
    
    return "okay"