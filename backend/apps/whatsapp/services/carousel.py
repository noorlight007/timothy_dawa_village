from pathlib import Path

from django.conf import settings

PICTURES_DIR = Path(settings.BASE_DIR) / "static" / "villa_pictures"
IMAGE_TYPES = {".jpg", ".jpeg", ".png", ".webp"}


def resolve_public_image_url(raw_url: str) -> str:
    """Convert relative /media/... or /static/... URLs to absolute URLs Meta can fetch."""
    url = (raw_url or "").strip()
    if not url:
        return ""
    if url.startswith("http://") or url.startswith("https://"):
        return url
    base_url = settings.PUBLIC_BASE_URL.rstrip("/")
    return f"{base_url}{url if url.startswith('/') else '/' + url}"


def _room_caption(room_name: str, floor_label: str = "", max_guests: int | None = None, price=None, description: str = "") -> str:
    parts = [f"*{room_name}*"]
    meta = []
    if floor_label:
        meta.append(floor_label)
    if max_guests:
        meta.append(f"up to {max_guests} guests")
    if price is not None:
        meta.append(f"${price}/night")
    if meta:
        parts.append(" · ".join(meta))
    if description:
        parts.append(description[:400])
    return "\n".join(parts)[:1000]


def room_images_payloads(sender: str, room) -> list[dict]:
    """
    Build WhatsApp payload(s) for a specific Room's uploaded images.
    - 2+ images: interactive carousel (up to 10 cards)
    - 1 image: standard image message with caption
    - 0 images: empty list (caller sends text summary)
    """
    urls = [resolve_public_image_url(u) for u in (room.images or [])]
    urls = [u for u in urls if u]
    if not urls:
        return []

    floor_label = room.get_floor_display() if hasattr(room, "get_floor_display") else str(room.floor or "")
    caption = _room_caption(
        room_name=room.room_name,
        floor_label=floor_label,
        max_guests=getattr(room, "max_guests", None),
        price=getattr(room, "price_per_night", None),
        description=getattr(room, "description", "") or "",
    )

    if len(urls) == 1:
        return [
            {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": sender,
                "type": "image",
                "image": {
                    "link": urls[0],
                    "caption": caption,
                },
            }
        ]

    cards = [
        {
            "card_index": index,
            "type": "cta_url",
            "header": {
                "type": "image",
                "image": {"link": img_url},
            },
            "action": {
                "buttons": [
                    {
                        "type": "quick_reply",
                        "quick_reply": {
                            "id": f"book_a_stay_{room.room_name.lower().replace(' ', '_')}_{index}",
                            "title": "Book a stay",
                        },
                    }
                ]
            },
        }
        for index, img_url in enumerate(urls[:10])
    ]
    return [
        {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": sender,
            "type": "interactive",
            "interactive": {
                "type": "carousel",
                "body": {"text": caption},
                "action": {"cards": cards},
            },
        }
    ]


def available_rooms_image_payload(sender: str, rooms: list[dict], check_in: str = "", check_out: str = "") -> dict | None:
    """
    Build a WhatsApp image or carousel showcasing available rooms that have photos.
    Returns None if no available room has an image.
    """
    with_images = []
    for room in rooms:
        imgs = [resolve_public_image_url(u) for u in (room.get("images") or [])]
        imgs = [u for u in imgs if u]
        if imgs:
            with_images.append((room, imgs[0]))

    if not with_images:
        return None

    date_line = f"\nDates: {check_in} to {check_out}" if check_in and check_out else ""

    if len(with_images) == 1:
        room, img_url = with_images[0]
        floor_label = str(room.get("floor", "")).replace("_", " ").title()
        caption = _room_caption(
            room_name=room.get("room_name", "Room"),
            floor_label=floor_label,
            max_guests=room.get("max_guests"),
            price=room.get("price_per_night"),
            description=room.get("description", "") or "",
        )
        return {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": sender,
            "type": "image",
            "image": {"link": img_url, "caption": f"{caption}{date_line}"[:1000]},
        }

    cards = [
        {
            "card_index": index,
            "type": "cta_url",
            "header": {
                "type": "image",
                "image": {"link": img_url},
            },
            "action": {
                "buttons": [
                    {
                        "type": "quick_reply",
                        "quick_reply": {
                            "id": f"book_a_stay_{room.get('room_name', 'room').lower().replace(' ', '_')}_{index}",
                            "title": f"Book {room.get('room_name', 'room')}"[:20],
                        },
                    }
                ]
            },
        }
        for index, (room, img_url) in enumerate(with_images[:10])
    ]
    return {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": sender,
        "type": "interactive",
        "interactive": {
            "type": "carousel",
            "body": {"text": f"🛏️ *Available suites at Dawa Village*{date_line}\n\nSwipe to preview each room."},
            "action": {"cards": cards},
        },
    }


def villa_pictures_carousel_payload(sender: str) -> dict:
    """
    Build a WhatsApp interactive media carousel using pictures in static/villa_pictures,
    ordered by file name. Meta fetches images from PUBLIC_BASE_URL.
    """
    pictures = sorted(
        p.name for p in PICTURES_DIR.iterdir()
        if p.is_file() and p.suffix.lower() in IMAGE_TYPES
    )
    if len(pictures) < 2:
        raise ValueError("Carousel requires at least 2 pictures.")

    base_url = settings.PUBLIC_BASE_URL.rstrip("/")
    cards = [
        {
            "card_index": index,
            "type": "cta_url",
            "header": {
                "type": "image",
                "image": {"link": f"{base_url}/static/villa_pictures/{picture}"},
            },
            "action": {
                "buttons": [
                    {
                        "type": "quick_reply",
                        "quick_reply": {
                            "id": f"book_a_stay_{index}",
                            "title": "Book a stay",
                        },
                    }
                ]
            },
        }
        for index, picture in enumerate(pictures[:10])
    ]

    return {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": sender,
        "type": "interactive",
        "interactive": {
            "type": "carousel",
            "body": {"text": "🏡 *Dawa Village*\n\nSwipe to see pictures of our villa."},
            "action": {"cards": cards},
        },
    }
