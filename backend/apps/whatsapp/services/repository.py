import logging
from datetime import timedelta

import redis
from django.conf import settings
from django.db import transaction
from django.db.models import Count, F, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.whatsapp.models import ProcessedMessageId, WhatsAppMessage, WhatsAppTemplate, WhatsAppUser
from config.cache_utils import build_cache_key, bump_cache_version, cached_get, cached_set

logger = logging.getLogger("whatsapp-bot")


def clear_redis_conversation(wp_number: str) -> bool:
    """Clear the AI bot's Redis conversation memory (`dawa_wa:data:<wp_number>`) if Redis is reachable."""
    try:
        client = redis.Redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=1.5,
            socket_timeout=1.5,
        )
        client.delete(f"dawa_wa:data:{wp_number}")
        return True
    except Exception as exc:
        logger.debug("Redis conversation memory clear skipped for %s: %s", wp_number, exc)
        return False


def add_message_id(msg_id: str) -> bool:
    _, created = ProcessedMessageId.objects.get_or_create(msg_id=str(msg_id))
    return created


def store_user(wp_name: str | None, wp_number: str) -> WhatsAppUser:
    clean_number = str(wp_number).strip()
    clean_name = (wp_name or "").strip()
    user, created = WhatsAppUser.objects.get_or_create(
        wp_number=clean_number,
        defaults={"wp_name": clean_name},
    )
    if created:
        bump_cache_version("whatsapp")
    elif clean_name and not user.wp_name:
        user.wp_name = clean_name
        user.save(update_fields=["wp_name", "updated_at"])
        bump_cache_version("whatsapp")
    return user


def store_message(
    wp_number: str,
    role: str,
    content: str | None,
    auto_create_user: bool = False,
    wp_name: str | None = None,
) -> WhatsAppUser | None:
    if role not in {"user", "bot", "admin"}:
        raise ValueError("Invalid role. Role must be 'user', 'bot', or 'admin'.")

    clean_number = str(wp_number).strip()
    with transaction.atomic():
        if auto_create_user:
            user = store_user(wp_name=wp_name, wp_number=clean_number)
        else:
            user = WhatsAppUser.objects.filter(wp_number=clean_number).first()
            if not user:
                return None

        now = timezone.now()
        WhatsAppMessage.objects.create(user=user, role=role, content=content or "")

        updates: dict = {"updated_at": now}
        if role == "admin":
            # Admin took over the conversation and read incoming messages
            updates["auto_bot_reply"] = False
            updates["unread_message_count"] = 0
        elif role == "user":
            updates["last_user_message_datetime"] = now
            updates["unread_message_count"] = F("unread_message_count") + 1

        WhatsAppUser.objects.filter(pk=user.pk).update(**updates)
        user.refresh_from_db()

    bump_cache_version("whatsapp")
    return user


AUTO_BOT_REACTIVATE_SECONDS = 3600


def turn_on_auto_bot(wp_number: str) -> WhatsAppUser | None:
    user = WhatsAppUser.objects.filter(wp_number=str(wp_number)).first()
    if not user:
        return None
    user.auto_bot_reply = True
    user.save(update_fields=["auto_bot_reply", "updated_at"])
    bump_cache_version("whatsapp")
    return user


def maybe_reactivate_auto_bot(
    user: WhatsAppUser,
    timeout_seconds: int = AUTO_BOT_REACTIVATE_SECONDS,
) -> WhatsAppUser:
    """
    On an inbound message, automatically turn `auto_bot_reply` back ON (without
    any Celery task) if it is currently OFF and the latest admin message was sent
    at least `timeout_seconds` (3600s / 1 hour) ago.
    """
    if user.auto_bot_reply:
        return user

    last_admin_at = (
        WhatsAppMessage.objects.filter(user=user, role="admin")
        .order_by("-created_at", "-id")
        .values_list("created_at", flat=True)
        .first()
    )
    if not last_admin_at:
        return user

    if (timezone.now() - last_admin_at) >= timedelta(seconds=timeout_seconds):
        user.auto_bot_reply = True
        user.save(update_fields=["auto_bot_reply", "updated_at"])
        bump_cache_version("whatsapp")
    return user


def turn_off_auto_bot(wp_number: str) -> WhatsAppUser | None:
    user = WhatsAppUser.objects.filter(wp_number=str(wp_number)).first()
    if not user:
        return None
    user.auto_bot_reply = False
    user.save(update_fields=["auto_bot_reply", "updated_at"])
    bump_cache_version("whatsapp")
    return user


def check_if_last_message_within_timeframe(wp_number: str, timeframe_minutes: int) -> bool | None:
    user = WhatsAppUser.objects.filter(wp_number=str(wp_number)).first()
    if not user:
        return None
    if not user.last_user_message_datetime:
        return False
    return (timezone.now() - user.last_user_message_datetime) <= timedelta(minutes=timeframe_minutes)


def mark_contact_read(wp_number: str) -> WhatsAppUser | None:
    user = WhatsAppUser.objects.filter(wp_number=str(wp_number)).first()
    if not user:
        return None
    if user.unread_message_count != 0:
        WhatsAppUser.objects.filter(pk=user.pk).update(
            unread_message_count=0,
            updated_at=timezone.now(),
        )
        user.refresh_from_db()
        bump_cache_version("whatsapp")
    return user


def mark_all_contacts_read() -> int:
    updated_rows = WhatsAppUser.objects.filter(unread_message_count__gt=0).update(
        unread_message_count=0,
        updated_at=timezone.now(),
    )
    if updated_rows:
        bump_cache_version("whatsapp")
    return updated_rows


def get_total_unread_messages() -> dict[str, int]:
    cache_key = build_cache_key(("whatsapp",), "wa_total_unread")
    cached = cached_get(cache_key)
    if cached is not None:
        return cached

    agg = WhatsAppUser.objects.aggregate(
        total_unread_messages=Coalesce(Sum("unread_message_count"), 0),
        contacts_with_unread=Count("id", filter=Q(unread_message_count__gt=0)),
    )
    data = {
        "total_unread_messages": int(agg["total_unread_messages"] or 0),
        "contacts_with_unread": int(agg["contacts_with_unread"] or 0),
    }
    cached_set(cache_key, data, timeout=60)
    return data


def get_total_unread_message_count() -> int:
    return get_total_unread_messages()["total_unread_messages"]


def get_message_history(wp_number: str, mark_read: bool = True) -> list[dict] | None:
    user = WhatsAppUser.objects.filter(wp_number=str(wp_number)).first()
    if not user:
        return None
    if mark_read and user.unread_message_count:
        WhatsAppUser.objects.filter(pk=user.pk).update(
            unread_message_count=0,
            updated_at=timezone.now(),
        )
        bump_cache_version("whatsapp")

    messages = user.messages.only("id", "role", "content", "created_at").order_by("created_at", "id")
    return [
        {
            "id": msg.id,
            "role": msg.role,
            "content": msg.content,
            "created_at": msg.created_at.isoformat(),
        }
        for msg in messages
    ]


def clear_message_history(wp_number: str) -> bool:
    user = WhatsAppUser.objects.filter(wp_number=str(wp_number)).first()
    if not user:
        return False
    user.messages.all().delete()
    if user.unread_message_count:
        WhatsAppUser.objects.filter(pk=user.pk).update(
            unread_message_count=0,
            updated_at=timezone.now(),
        )
    clear_redis_conversation(user.wp_number)
    bump_cache_version("whatsapp")
    return True


def reset_contact_conversation(
    wp_number: str,
    *,
    clear_messages: bool = True,
    reset_auto_bot: bool = True,
) -> dict | None:
    """
    Full conversation reset for a WhatsApp contact:
    - Clears Redis AI memory (`dawa_wa:data:<wp_number>`)
    - Resets `unread_message_count = 0`
    - Optionally deletes stored message history (`clear_messages=True`)
    - Optionally restores `auto_bot_reply = True` (`reset_auto_bot=True`)
    """
    user = WhatsAppUser.objects.filter(wp_number=str(wp_number)).first()
    if not user:
        return None

    deleted_messages = 0
    with transaction.atomic():
        if clear_messages:
            deleted_messages, _ = user.messages.all().delete()

        updates: dict = {
            "unread_message_count": 0,
            "updated_at": timezone.now(),
        }
        if reset_auto_bot:
            updates["auto_bot_reply"] = True
        WhatsAppUser.objects.filter(pk=user.pk).update(**updates)
        user.refresh_from_db()

    redis_cleared = clear_redis_conversation(user.wp_number)
    bump_cache_version("whatsapp")
    return {
        "wp_number": user.wp_number,
        "unread_message_count": user.unread_message_count,
        "auto_bot_reply": user.auto_bot_reply,
        "messages_deleted": deleted_messages,
        "ai_context_cleared": redis_cleared,
    }


def store_template(template_name: str, template_language: str, template_parameters: list | None = None):
    obj, _ = WhatsAppTemplate.objects.get_or_create(
        template_name=template_name,
        template_language=template_language,
        defaults={"template_parameters": template_parameters or []},
    )
    return obj
