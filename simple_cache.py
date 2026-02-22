"""Simple in-memory cache for stats and corpus summary. TTL in seconds."""
import time
from typing import Any, Optional

_cache: dict[str, tuple[Any, float]] = {}
_default_ttl = 300  # 5 minutes


def get(key: str) -> Optional[Any]:
    v = _cache.get(key)
    if v is None:
        return None
    val, expires = v
    if time.time() > expires:
        del _cache[key]
        return None
    return val


def set(key: str, value: Any, ttl: int = _default_ttl):
    _cache[key] = (value, time.time() + ttl)


def invalidate(key: str):
    _cache.pop(key, None)


def invalidate_prefix(prefix: str):
    to_remove = [k for k in _cache if k.startswith(prefix)]
    for k in to_remove:
        del _cache[k]
