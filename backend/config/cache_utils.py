import hashlib
import logging
from collections.abc import Iterable
from typing import Any

from django.core.cache import cache

logger = logging.getLogger(__name__)

CACHE_NAMESPACES = ("rooms", "bookings", "whatsapp", "hotel")


def _version_key(namespace: str) -> str:
    return f"dawa:ns_ver:{namespace}"


def get_namespace_version(namespace: str) -> int:
    key = _version_key(namespace)
    try:
        val = cache.get(key)
        if val is None:
            cache.set(key, 1, timeout=None)
            return 1
        return int(val)
    except Exception as exc:
        logger.debug("Cache version read skipped (%s): %s", namespace, exc)
        return 1


def bump_cache_version(*namespaces: str) -> None:
    """Atomically invalidate one or more logical cache namespaces in O(1)."""
    targets = namespaces or CACHE_NAMESPACES
    for ns in targets:
        key = _version_key(ns)
        try:
            try:
                cache.incr(key)
            except ValueError:
                cache.set(key, 2, timeout=None)
        except Exception as exc:
            logger.debug("Cache version bump skipped (%s): %s", ns, exc)


def build_cache_key(namespaces: Iterable[str], prefix: str, *parts: Any) -> str:
    versions = ":".join(f"{ns}=v{get_namespace_version(ns)}" for ns in namespaces)
    raw_tail = "|".join(str(p) for p in parts)
    digest = hashlib.sha256(f"{versions}|{raw_tail}".encode("utf-8")).hexdigest()[:20]
    return f"dawa:{prefix}:{digest}"


def cached_get(key: str) -> Any:
    try:
        return cache.get(key)
    except Exception as exc:
        logger.debug("Cache get skipped (%s): %s", key, exc)
        return None


def cached_set(key: str, value: Any, timeout: int = 60) -> None:
    try:
        cache.set(key, value, timeout=timeout)
    except Exception as exc:
        logger.debug("Cache set skipped (%s): %s", key, exc)
