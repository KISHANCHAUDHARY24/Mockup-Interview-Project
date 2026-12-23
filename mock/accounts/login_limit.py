"""Stops password guessing. Shared by the login page, the admin login and account deletion."""
from django.core.cache import cache

MAX_FAILURES = 5                # wrong passwords per IP address and name ...
LOCKOUT_SECONDS = 15 * 60       # ... within this time
MESSAGE = 'Too many failed login attempts. Please try again in 15 minutes.'


def _key(request, name):
    return f"login-fail:{request.META.get('REMOTE_ADDR', 'unknown')}:{name.strip().lower()}"


def is_blocked(request, name):
    return cache.get(_key(request, name), 0) >= MAX_FAILURES


def record_failure(request, name):
    key = _key(request, name)
    cache.set(key, cache.get(key, 0) + 1, LOCKOUT_SECONDS)


def reset(request, name):
    cache.delete(_key(request, name))
