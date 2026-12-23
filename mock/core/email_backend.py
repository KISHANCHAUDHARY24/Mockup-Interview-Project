"""Sends email through Brevo's HTTPS API. Some hosts (Render's free plan) block the SMTP ports."""
from email.utils import parseaddr

import requests
from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

API_URL = 'https://api.brevo.com/v3/smtp/email'


class BrevoEmailBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        sent = 0
        for message in email_messages:
            name, address = parseaddr(message.from_email)
            try:
                response = requests.post(API_URL, timeout=settings.EMAIL_TIMEOUT, headers={
                    'api-key': settings.BREVO_API_KEY,
                }, json={
                    'sender': {'name': name or address, 'email': address},
                    'to': [{'email': to} for to in message.to],
                    'subject': message.subject,
                    'textContent': message.body,
                    **({'replyTo': {'email': message.reply_to[0]}} if message.reply_to else {}),
                })
                response.raise_for_status()
                sent += 1
            except requests.RequestException:
                if not self.fail_silently:
                    raise
        return sent
