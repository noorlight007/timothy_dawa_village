import json
from typing import Any, Dict
import logging
import os
import secrets
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv

load_dotenv()

from fastapi import APIRouter, BackgroundTasks, Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles

logging.basicConfig(level=logging.INFO)
REQUIRED = ["ACCESS_TOKEN", "PHONE_NUMBER_ID", "VERIFY_TOKEN", "ANTHROPIC_BASE_URL", "ANTHROPIC_API_KEY",
            "PUBLIC_BASE_URL", "MONGO_URL"]

VERIFY_TOKEN = os.getenv("VERIFY_TOKEN")

missing = [k for k in REQUIRED if not os.getenv(k)]
if missing:
    raise RuntimeError(f"Missing settings in .env: {', '.join(missing)}")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("whatsapp-bot")

app = FastAPI(title="Dawa Village WhatsApp bot")
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")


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
    print("POST /webhook hit. headers=%s", dict(request.headers))
    logger.info("POST /webhook hit. headers=%s", dict(request.headers))

    try:
        data: Dict[str, Any] = await request.json()
    except Exception:
        data = {}

    logger.info("Received data: %s", data)
    return PlainTextResponse(content="EVENT_RECEIVED", status_code=200)