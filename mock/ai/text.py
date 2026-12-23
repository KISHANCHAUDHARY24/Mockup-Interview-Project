"""Cleans text from users before it goes into a prompt."""
import re

MAX_FIELD_LENGTH = 200      # setup-form fields put into prompts
MAX_ANSWER_LENGTH = 5000    # answer text put into prompts
MAX_CODE_LENGTH = 10_000    # code of one coding answer


def clean(value, limit=MAX_FIELD_LENGTH):
    """Trim user text before it goes into a prompt: collapse whitespace and cut to a maximum length."""
    value = re.sub(r'\s+', ' ', str(value or '')).strip()
    return value[:limit]


def clean_code(value, limit=MAX_CODE_LENGTH):
    """Like clean, but keeps line breaks and indentation, and the code can't close its data block."""
    return re.sub(r'<<<|(?:ANSWER|EARLIER)>>>', '', str(value or '').replace('\r\n', '\n').replace('\0', ''))[:limit]
