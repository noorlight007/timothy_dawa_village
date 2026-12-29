import json
import mimetypes
import re
from typing import Any, Dict
import logging
import os
import secrets
from pathlib import Path
from typing import Literal
from uuid import uuid4

from dotenv import load_dotenv
import httpx
load_dotenv()

from fastapi import FastAPI, Request, Query, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles

# Utils import
from utils import (send_whatsapp_message, is_inbound_message_event, extract_message_fields)
from message_ids import add_message_id
from users_db import (store_user, store_message, get_all_users, turn_on_auto_bot, turn_off_auto_bot, check_auto_bot_status,
                      check_if_last_message_within_timeframe, get_message_history, clear_message_history, get_total_unread_message_count)
from db_templates import get_all_templates
from tasks import process_webhook

logging.basicConfig(level=logging.INFO)
REQUIRED = ["ACCESS_TOKEN", "PHONE_NUMBER_ID", "VERIFY_TOKEN", "ANTHROPIC_BASE_URL", "ANTHROPIC_API_KEY",
            "PUBLIC_BASE_URL", "MONGO_URL"]



missing = [k for k in REQUIRED if not os.getenv(k)]
if missing:
    raise RuntimeError(f"Missing settings in .env: {', '.join(missing)}")

ACCESS_TOKEN = os.getenv("ACCESS_TOKEN")
PHONE_NUMBER_ID = os.getenv("PHONE_NUMBER_ID")
VERIFY_TOKEN = os.getenv("VERIFY_TOKEN")
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("whatsapp-bot")

app = FastAPI(title="Dawa Village WhatsApp bot")
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")
STATIC_DIR = Path("static/whatsapp_media")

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

def validate_media_file(
    media_type: str,
    filename: str,
    content_type: str,
):
    if media_type not in ALLOWED_MEDIA:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported media type: {media_type}"
        )

    allowed_types = ALLOWED_MEDIA[media_type]

    if content_type not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type: {content_type}"
        )

    extension = Path(filename).suffix.lower()

    if extension not in allowed_types[content_type]:
        raise HTTPException(
            status_code=400,
            detail="File extension does not match the file MIME type."
        )


def create_media_payload(
    sender: str,
    media_type: str,
    media_url: str,
    caption: str | None = None,
):
    if media_type not in ["image", "video", "audio", "document"]:
        raise ValueError(
            "Invalid media type. "
            "Allowed: image, video, audio, document"
        )

    media_data = {
        "link": media_url
    }
    text_payload = None
    if media_type == "audio":
        if caption:
            # Send text message first, then audio
            # because WhatsApp Cloud API does not support caption for audio
            text_payload = {
                "messaging_product": "whatsapp",
                "to": sender,
                "type": "text",
                "text": {"body": caption.strip()}
            }

    if caption and media_type in ["image", "video", "document"]:
        media_data["caption"] = caption.strip()

    return text_payload,{
        "messaging_product": "whatsapp",
        "to": sender,
        "type": media_type,
        media_type: media_data
    }


def save_whatsapp_media(file: UploadFile, media_type: str):
    validate_media_file(
        media_type=media_type,
        filename=file.filename,
        content_type=file.content_type,
    )

    STATIC_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    extension = Path(file.filename).suffix.lower()

    filename = f"{uuid4().hex}{extension}"

    file_path = STATIC_DIR / filename

    with open(file_path, "wb") as buffer:
        while True:
            chunk = file.file.read(1024 * 1024)

            if not chunk:
                break

            buffer.write(chunk)

    return filename

async def download_whatsapp_media(media_id: str):

    headers = {
        "Authorization": f"Bearer {ACCESS_TOKEN}"
    }

    async with httpx.AsyncClient(timeout=60.0) as client:

        # Get media information
        response = await client.get(
            f"https://graph.facebook.com/v27.0/{media_id}",
            headers=headers
        )
        response.raise_for_status()

        media_info = response.json()
        media_url = media_info.get("url")
        mime_type = media_info.get("mime_type", "application/octet-stream")

        if not media_url:
            return None

        # Generate unique filename
        extension = mimetypes.guess_extension(
            mime_type.split(";")[0]
        ) or ".bin"

        filename = f"{uuid4().hex}{extension}"
        file_path = STATIC_DIR / filename

        # Download and save media
        async with client.stream(
            "GET",
            media_url,
            headers=headers,
            follow_redirects=True
        ) as media_response:

            media_response.raise_for_status()

            with open(file_path, "wb") as file:
                async for chunk in media_response.aiter_bytes():
                    file.write(chunk)

    # Generate public URL
    public_url = (
        f"{PUBLIC_BASE_URL}/static/whatsapp_media/{filename}"
    )

    return public_url

@app.get("/privacy")
async def privacy():
    return FileResponse(Path(__file__).parent / "static" / "privacy.html")


@app.get("/terms")
async def terms():
    return FileResponse(Path(__file__).parent / "static" / "terms.html")

@app.get("/webhook")
async def verify(
    mode: str | None = Query(None, alias="hub.mode"),
    token: str | None = Query(None, alias="hub.verify_token"),
    challenge: str | None = Query(None, alias="hub.challenge"),
):
    token_ok = (token == VERIFY_TOKEN)
    logger.info("VERIFY hit mode=%s token_ok=%s", mode, token_ok)

    if mode == "subscribe" and token_ok:
        # Meta expects the plain challenge string
        return PlainTextResponse(content=challenge or "", status_code=200)

    return PlainTextResponse(content="Forbidden", status_code=403)


@app.post("/webhook")
async def receive(request: Request):
    logger.info("POST /webhookone hit. headers=%s", dict(request.headers))

    try:
        data: Dict[str, Any] = await request.json()
    except Exception:
        data = {}
    
    try:
        if not is_inbound_message_event(data):
            logger.info("Not a valid message event (likely statuses).")
            return PlainTextResponse(content="ok", status_code=200)

        profile_name = None
        sender = None

        text_body = None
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
    
                new_msg_check = add_message_id(msg_id)
                if not new_msg_check:
                    print("🔁 Duplicate message. Skipping.")
                    return "okay", 200     
    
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
                    try:
                        media_link = await download_whatsapp_media(media_id)

                        print(f"Media link: {media_link}")

                    except httpx.HTTPError as e:
                        print(f"Failed to download media: {e}")
                        media_link = None

                    if media_link:
                        if text_body:
                            text_body = f"{text_body}\n{media_link}"
                        else:
                            text_body = media_link


                user = store_user(
                    
                    wp_name=profile_name,
                    wp_number=sender
                )

                store_message(
                    wp_number=sender,
                    role="user",
                    content=text_body
                )

                if user.auto_bot_reply:
                    print("Auto bot reply is enabled. Sending auto reply...")
                    # Keep your Celery async processing
                    process_webhook.delay(data)
                    
                # print(data)

                return PlainTextResponse(content="okay", status_code=200)

    except Exception as e:
        logger.exception("Error processing webhook: %s", str(e))
        return PlainTextResponse(content="okay", status_code=500)


## Other rorutes
## Send Admin message to user
@app.post("/admin/whatsapp/send")
async def admin_send_whatsapp(
    wp_number: str = Form(...),
    message_type: str = Form(...),
    message: str | None = Form(None),
    media_type: str | None = Form(None),
    media: UploadFile | None = File(None),
):
    """
    message_type:
        text
        media
    """

    if message_type == "text":

        if not message:
            raise HTTPException(
                status_code=400,
                detail="Message is required."
            )

        # Send text through WhatsApp Cloud API
        # await send_whatsapp_text(wp_number, message)
        # Send through WhatsApp Cloud API
        url = f"https://graph.facebook.com/v26.0/{PHONE_NUMBER_ID}/messages"
        headers = {
            "Authorization": f"Bearer {ACCESS_TOKEN}",
            "Content-Type": "application/json",
        }
        payload = {
            "messaging_product": "whatsapp",
            "to": wp_number,
            "type": "text",
            "text": {"body": message.strip()}
        }
        send_whatsapp_message(payload, headers, url)

        # Store admin message
        store_message(
            wp_number=wp_number,
            role="admin",
            content=message
        )

        return {
            "success": True,
            "message": "Text message sent successfully."
        }

    elif message_type == "media":

        if not media:
            raise HTTPException(
                status_code=400,
                detail="Media file is required."
            )

        if not media_type:
            raise HTTPException(
                status_code=400,
                detail="media_type is required."
            )

        filename = save_whatsapp_media(
            file=media,
            media_type=media_type
        )

        # Public URL
        base_url = os.getenv("PUBLIC_BASE_URL")

        if not base_url:
            raise HTTPException(
                status_code=500,
                detail="PUBLIC_BASE_URL is not configured."
            )

        media_url = (
            f"{base_url.rstrip('/')}"
            f"/static/whatsapp_media/{filename}"
        )

        # Send through WhatsApp Cloud API
        url = f"https://graph.facebook.com/v26.0/{PHONE_NUMBER_ID}/messages"
        headers = {
            "Authorization": f"Bearer {ACCESS_TOKEN}",
            "Content-Type": "application/json",
        }
        

        text_msg_payload , media_payload = create_media_payload(wp_number, media_type, media_url, caption=message)

        if text_msg_payload:
            # Send text message first
            send_whatsapp_message(text_msg_payload, headers, url)

        if media_payload:
            send_whatsapp_message(media_payload, headers, url)

        history_content = media_url

        if message:
            history_content = f"{message}\n{media_url}"

        store_message(
            wp_number=wp_number,
            role="admin",
            content=history_content
        )

        return {
            "success": True,
            "message": "Media message sent successfully.",
            "media_url": media_url
        }

    else:
        raise HTTPException(
            status_code=400,
            detail="message_type must be 'text' or 'media'."
        )


## Get all whatsapp contacts from the database
@app.get("/get_all_contacts")
async def get_all_contacts(request: Request):
    all_users = get_all_users()
    return all_users


## Turn off or On auto bot reply for a user
@app.post("/turn_off_on_auto_bot")
async def turn_off_on_auto_bot(request: Request):
    data = await request.json()
    wp_number = data.get("wp_number")
    action = data.get("action")  # "on" or "off"

    if action.lower() == "on":
        turn_on_auto_bot(wp_number)
    elif action.lower() == "off":
        turn_off_auto_bot(wp_number)

    return "okay"


## Check auto bot status
@app.get("/check_auto_bot_status")
async def check_auto_bot_status_endpoint(request: Request):
    data = await request.json()
    wp_number = data.get("wp_number")

    status = check_auto_bot_status(wp_number)

    if status is None:
        return {
            "success": False,
            "message": "User not found."
        }

    return {
        "success": True,
        "auto_bot_reply_status": status
    }

## Check if last message was sent within a certain timeframe
@app.get("/check_last_message_timeframe")
async def check_last_message_timeframe_endpoint(request: Request):
    data = await request.json()
    wp_number = data.get("wp_number")
    timeframe_minutes = data.get("timeframe_minutes", 5)  # default to 5 minutes if not provided

    is_within_timeframe = check_if_last_message_within_timeframe(wp_number, timeframe_minutes)

    if is_within_timeframe is None:
        return {
            "success": False,
            "message": "User not found."
        }

    return {
        "success": True,
        "is_within_timeframe": is_within_timeframe
    }


## Get message history of a user
@app.get("/get_message_history")
async def get_message_history_endpoint(request: Request):
    data = await request.json()
    wp_number = data.get("wp_number")

    message_history = get_message_history(wp_number)

    if message_history is None:
        return {
            "success": False,
            "message": "User not found."
        }

    return {
        "success": True,
        "message_history": message_history
    }


## Clear message history of a user
@app.post("/clear_message_history")
async def clear_message_history_endpoint(request: Request):
    data = await request.json()
    wp_number = data.get("wp_number")

    cleared = clear_message_history(wp_number)

    if not cleared:
        return {
            "success": False,
            "message": "User not found."
        }

    return {
        "success": True,
        "message": "Message history cleared."
    }


## Get all WhatsApp templates
@app.get("/get_all_templates")
async def get_all_templates_endpoint(request: Request):
    templates = get_all_templates()
    return templates

## Send template message to a user
@app.post("/send_template_message")
async def send_template_message_endpoint(request: Request):
    data = await request.json()
    wp_number = data.get("wp_number")
    template_name = data.get("template_name")
    template_language = data.get("template_language")
    template_parameters = data.get("template_parameters", [])

    if not wp_number or not template_name or not template_language:
        raise HTTPException(
            status_code=400,
            detail="wp_number, template_name, and template_language are required."
        )

    # Remove common formatting characters.
    wp_number = re.sub(r"[\s().-]", "", wp_number)

    wp_number = wp_number.replace("+","")

    if not re.fullmatch(r"\+?[1-9][0-9]{1,14}", wp_number):
        raise HTTPException(
            status_code=response.get("status_code", 500),
            detail=response.get("response", "Failed to send template message.")
        )

    # Construct the payload for the WhatsApp Cloud API
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": wp_number,
        "type": "template",
        "template": {
            "name": template_name,
            "language": {
                "code": template_language
            },
            "components": [
                {
                    "type": "body",
                    "parameters": [
                        {"type": "text", "text": param} for param in template_parameters
                    ]
                }
            ]
        }
    }

    url = f"https://graph.facebook.com/v27.0/{PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }

    response = send_whatsapp_message(payload, headers, url)

    if not response.get("success", True):
        raise HTTPException(
            status_code=response.get("status_code", 500),
            detail=response.get("response", "Failed to send template message.")
        )

    # Store the sent template message in the database
    store_message(
        wp_number=wp_number,
        role="admin",
        content=f"Template: {template_name}, Parameters: {template_parameters}"
    )

    return {
        "success": True,
        "message": "Template message sent successfully.",
        "response": response
    }

## Get total_unread_messages
@app.get("/total_unread_messages")
async def total_unread_messages_count(request: Request):
    total_counts = get_total_unread_message_count()
    return total_counts