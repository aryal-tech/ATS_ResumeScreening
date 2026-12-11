"""Small cache-based rate limiter (fixed window)."""
from django.core.cache import cache


def client_ip(request) -> str:
    # Caddy sets X-Forwarded-For; take the left-most (original client) address.
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "unknown")


def hit_limit(key: str, *, limit: int, window: int) -> bool:
    """Record one hit; return True if the key is over its limit for this window."""
    full = f"rl:{key}"
    added = cache.add(full, 1, timeout=window)
    if added:
        return False
    try:
        count = cache.incr(full)
    except ValueError:
        cache.set(full, 1, timeout=window)
        return False
    return count > limit
