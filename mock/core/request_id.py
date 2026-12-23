"""Gives every request an ID that is in all its log lines and in the X-Request-ID header of the reply.

With it, one user's problem can be found among the log lines of many requests that run at the same time."""
import logging
import uuid
from contextvars import ContextVar

current_id = ContextVar('request_id', default='-')


class RequestIDMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Always our own ID: one from the browser could put false lines into the logs.
        current_id.set(uuid.uuid4().hex[:12])
        response = self.get_response(request)
        response['X-Request-ID'] = current_id.get()
        return response


class RequestIDFilter(logging.Filter):
    """Adds `request_id` to every log record, for the format in settings.LOGGING."""

    def filter(self, record):
        record.request_id = current_id.get()
        return True
