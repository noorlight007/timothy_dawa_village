import json
import mimetypes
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
                      check_if_last_message_within_timeframe, get_message_history, clear_message_history)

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
            f"https://graph.facebook.com/v26.0/{media_id}",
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
                    # process_webhook.delay(data)
                    send_whatsapp_message(
                        payload={
                            "messaging_product": "whatsapp",
                            "to": sender,
                            "type": "text",
                            "text": {
                                "body": "Thank you for your message. We will get back to you shortly."
                            }
                        },
                        headers={
                            "Authorization": f"Bearer {ACCESS_TOKEN}"
                        },
                        url=f"https://graph.facebook.com/v27.0/{PHONE_NUMBER_ID}/messages"
                    )
                    print("sent")
                # print(data)

                return PlainTextResponse(content="okay", status_code=200)

    except Exception as e:
        logger.exception("Error processing webhook: %s", str(e))
        return PlainTextResponse(content="okay", status_code=500)