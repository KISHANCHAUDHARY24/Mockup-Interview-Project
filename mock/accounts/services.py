"""Account rules shared by the login, signup and Google views."""
import logging

from django.conf import settings
from django.contrib.auth.models import User
from django.db import transaction
from django.utils.http import url_has_allowed_host_and_scheme

from mock.accounts import google_auth
from mock.models import UserProfile

logger = logging.getLogger(__name__)


def get_profile(user):
    """The user's profile. Accounts made on the admin page get one on first use."""
    profile, _ = UserProfile.objects.get_or_create(
        user=user, defaults={'full_name': user.get_full_name() or user.email})
    return profile


def login_rate_key(request, email):
    return f"login-fail:{request.META.get('REMOTE_ADDR', 'unknown')}:{email.strip().lower()}"


def safe_next(request, url):
    """The page to return to after login, or '' unless it is a page of this site."""
    if url and url_has_allowed_host_and_scheme(url, {request.get_host()}, require_https=request.is_secure()):
        return url
    return ''


def auth_context(request):
    """What the login and signup templates need besides their form."""
    return {
        # Shown while developing even without keys, so the page can be worked on.
        'google_enabled': google_auth.is_configured() or settings.DEBUG,
        'google_link_email': request.session.get('google_link', {}).get('email', ''),
        'next_url': safe_next(request, request.POST.get('next') or request.GET.get('next')),
    }


def get_or_create_google_user(identity):
    """The account for this Google identity, created if new; None if the email has an unconnected account."""
    profile = UserProfile.objects.select_related('user').filter(google_id=identity['id']).first()
    if profile:
        return profile.user
    if User.objects.filter(email__iexact=identity['email']).exists():
        return None
    name = identity['name'].strip() or identity['email'].split('@')[0]
    parts = name.split()
    with transaction.atomic():
        user = User.objects.create_user(     # no password: it can be set with "Forgot password?"
            username=identity['email'], email=identity['email'],
            first_name=parts[0][:150], last_name=' '.join(parts[1:])[:150])
        UserProfile.objects.create(user=user, full_name=name[:255], google_id=identity['id'])
    logger.info("User %s signed up with Google.", user.pk)
    return user


def link_google(user, pending):
    """After a password login: connect the Google account that was waiting for this password."""
    if not pending or pending['email'].lower() != user.email.lower():
        return
    profile = get_profile(user)
    profile.google_id = pending['id']
    profile.save(update_fields=['google_id'])
