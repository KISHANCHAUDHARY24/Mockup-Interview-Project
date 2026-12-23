"""The Gemini connection: one shared client, the model name, and one retry for temporary errors."""
import logging
import os
import re
import time

import httpx
from django.conf import settings
from google import genai
from google.genai import errors

logger = logging.getLogger(__name__)

_client = None


def get_client():
    """Create the Gemini client on first use, so importing this module never needs the key."""
    global _client
    if _client is None:
        api_key = os.getenv('GEMINI_API_KEY')
        if not api_key:
            raise RuntimeError('GEMINI_API_KEY is not configured.')
        _client = genai.Client(api_key=api_key)
    return _client


def model_name():
    return getattr(settings, 'GEMINI_MODEL', 'gemini-3.5-flash-lite')


RETRY_WAIT_SECONDS = 2          # before the second try
RETRY_MAX_WAIT_SECONDS = 8      # if Gemini asks for a longer wait, a second try is pointless


def _retry_wait(error):
    """Seconds to wait before trying a failed Gemini call again, or None if that would not help."""
    if isinstance(error, httpx.TransportError):
        return RETRY_WAIT_SECONDS
    if not isinstance(error, errors.APIError) or error.code not in (429, 500, 502, 503, 504):
        return None
    details = str(error.details)
    if 'PerDay' in details:     # the daily quota is used up
        return None
    asked = re.search(r"'retryDelay': '(\d+(?:\.\d+)?)s'", details)
    wait = max(RETRY_WAIT_SECONDS, float(asked.group(1)) if asked else 0)
    return wait if wait <= RETRY_MAX_WAIT_SECONDS else None


def generate_with_retry(**request):
    """One Gemini call, tried once more after a short wait if the problem looks temporary."""
    try:
        return get_client().models.generate_content(**request)
    except Exception as e:
        wait = _retry_wait(e)
        if wait is None:
            raise
        logger.warning("Gemini call failed, trying once more in %s s: %s", wait, e)
    time.sleep(wait)
    return get_client().models.generate_content(**request)
