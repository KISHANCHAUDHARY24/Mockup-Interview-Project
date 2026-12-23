"""Sign in with Google."""
import logging
import secrets
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth import login
from django.shortcuts import redirect
from django.urls import reverse

from mock.accounts import google_auth
from mock.accounts.services import get_or_create_google_user, safe_next

logger = logging.getLogger(__name__)


def _google_redirect_uri(request):
    return request.build_absolute_uri(reverse('google_callback'))


def google_login(request):
    if request.user.is_authenticated:
        return redirect('landing')
    if not google_auth.is_configured():
        messages.error(request, 'Google sign-in is not set up yet. Please use your email and password.')
        return redirect('login')
    flow = google_auth.new_flow()
    request.session.pop('google_link', None)
    request.session['google_flow'] = {**flow, 'next': safe_next(request, request.GET.get('next'))}
    return redirect(google_auth.authorization_url(flow, _google_redirect_uri(request)))


def google_callback(request):
    flow = request.session.pop('google_flow', None)
    if request.user.is_authenticated:
        return redirect('landing')
    if not flow or not secrets.compare_digest(request.GET.get('state', '').encode(), flow['state'].encode()):
        messages.error(request, 'Google sign-in expired. Please try again.')
        return redirect('login')
    if 'code' not in request.GET:
        messages.error(request, 'Google sign-in was cancelled.')
        return redirect('login')

    try:
        identity = google_auth.fetch_identity(request.GET['code'], flow, _google_redirect_uri(request))
        user = get_or_create_google_user(identity)
    except Exception as e:
        logger.error("Google sign-in failed: %s", e)
        messages.error(request, 'Google sign-in did not work. Please try again.')
        return redirect('login')

    if user is None:
        # Signup does not verify emails, so this account may have been made by someone else.
        # Its password is needed once before Google may open it (see link_google).
        request.session['google_link'] = {'id': identity['id'], 'email': identity['email']}
        query = f"?{urlencode({'next': flow['next']})}" if flow['next'] else ''
        return redirect(reverse('login') + query)
    if not user.is_active:
        messages.error(request, 'This account is disabled. Please contact us.')
        return redirect('login')

    login(request, user, backend='django.contrib.auth.backends.ModelBackend')
    messages.success(request, 'Login successful!')
    return redirect(flow['next'] or 'landing')
