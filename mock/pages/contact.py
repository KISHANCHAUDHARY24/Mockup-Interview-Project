"""Saves messages from the contact form and tells the owner by email."""
import json
import logging
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.mail import EmailMessage
from django.core.validators import validate_email as django_validate_email
from django.http import JsonResponse
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.http import require_POST

from mock.models import ContactMessage

logger = logging.getLogger(__name__)

CONTACT_ALERTS_PER_HOUR = 20        # keeps spam from using up the email quota
CONTACT_TOPICS_MAX = 100


def _send_contact_alert(contact):
    """Email the site owner. The message is already saved, so a problem here must never reach the visitor."""
    if not settings.EMAIL_ENABLED:
        logger.warning("New contact message %s, but no email service is configured.", contact.pk)
        return
    recent = ContactMessage.objects.filter(created_at__gte=timezone.now() - timedelta(hours=1)).count()
    if recent > CONTACT_ALERTS_PER_HOUR:
        logger.warning("Contact message %s: no email, too many messages this hour.", contact.pk)
        return
    try:
        EmailMessage(
            subject=' '.join(f'InterviewAI contact: {contact.topic} from {contact.name}'.split())[:150],
            body=render_to_string('emails/contact_alert.txt', {'contact': contact}),
            to=[settings.CONTACT_EMAIL], reply_to=[contact.email],
        ).send()
    except Exception as e:
        logger.error("Contact message %s: the email failed: %s", contact.pk, type(e).__name__)


@require_POST
def contact_form_submission(request):
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Invalid data format'}, status=400)
    if not isinstance(data, dict):
        return JsonResponse({'success': False, 'error': 'Invalid data format'}, status=400)

    name = str(data.get('name', '')).strip()
    email = str(data.get('email', '')).strip()
    topic = str(data.get('topic', '')).strip()
    message = str(data.get('message', '')).strip()
    privacy = data.get('privacy') is True

    if not all([name, email, topic, message]):
        return JsonResponse({'success': False, 'error': 'All fields are required'}, status=400)
    if not privacy:
        return JsonResponse({'success': False, 'error': 'You must agree to the Privacy Policy'}, status=400)
    try:
        django_validate_email(email)
    except ValidationError:
        return JsonResponse({'success': False, 'error': 'Please enter a valid email'}, status=400)
    if len(name) > 255 or len(topic) > CONTACT_TOPICS_MAX or len(message) > 5000:
        return JsonResponse({'success': False, 'error': 'One of the fields is too long'}, status=400)

    try:
        contact = ContactMessage.objects.create(
            name=name, email=email, topic=topic, message=message, privacy_agreed=privacy,
            user=request.user if request.user.is_authenticated else None,
        )
    except Exception as e:
        logger.error("Failed to save contact message: %s", e)
        return JsonResponse({'success': False, 'error': 'Could not send your message. Please try again.'},
                            status=500)
    _send_contact_alert(contact)
    return JsonResponse({'success': True, 'message': "Message sent successfully! We'll get back to you soon."},
                        status=201)
