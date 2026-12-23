"""Signup, login with a password, and logout."""
import logging

import dns.resolver
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import validate_email as django_validate_email
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import urlencode

from mock.accounts.forms import LoginForm, SignupForm
from mock.accounts.services import auth_context, link_google, login_rate_key
from mock.core.http import is_ajax
from mock.models import UserProfile

logger = logging.getLogger(__name__)

LOGIN_MAX_FAILURES = 5        # failed logins allowed per IP + email ...
LOGIN_LOCKOUT_SECONDS = 15 * 60   # ... within this window
REMEMBER_ME_SECONDS = 30 * 24 * 60 * 60


def signup_view(request):
    if request.user.is_authenticated:
        if is_ajax(request):
            return JsonResponse({'errors': {'__all__': ['You are already logged in.']}}, status=400)
        messages.info(request, 'You are already logged in.')
        return redirect('landing')

    form = SignupForm(request.POST or None)
    if request.method == 'POST':
        if form.is_valid():
            email = form.cleaned_data['email']
            full_name = form.cleaned_data['full_name']
            parts = full_name.split()
            try:
                with transaction.atomic():
                    user = User.objects.create_user(
                        username=email,
                        email=email,
                        password=form.cleaned_data['password'],
                        first_name=parts[0],
                        last_name=' '.join(parts[1:]),
                    )
                    UserProfile.objects.create(user=user, full_name=full_name)
            except Exception:
                logger.exception("Signup failed")
                if is_ajax(request):
                    return JsonResponse({'errors': {'__all__': ['An error occurred during signup. Please try again.']}},
                                        status=500)
                messages.error(request, 'An error occurred during signup. Please try again.')
            else:
                logger.info("User %s signed up.", user.pk)
                messages.success(request, 'Signup successful! Please log in.')
                next_url = auth_context(request)['next_url']
                login_url = reverse('login') + (f"?{urlencode({'next': next_url})}" if next_url else '')
                if is_ajax(request):
                    return JsonResponse({'success': True, 'redirect': login_url}, status=201)
                return redirect(login_url)
        else:
            if is_ajax(request):
                errors = {field: [str(e) for e in errs] for field, errs in form.errors.items()}
                return JsonResponse({'errors': errors}, status=400)
            for errors in form.errors.values():
                for error in errors:
                    messages.error(request, error)
    return render(request, 'accounts/signup.html', {'form': form, **auth_context(request)})


def login_view(request):
    if request.user.is_authenticated:
        messages.info(request, 'You are already logged in.')
        return redirect('landing')

    if request.method == 'POST':
        form = LoginForm(request.POST)
        rate_key = login_rate_key(request, request.POST.get('email', ''))

        if cache.get(rate_key, 0) >= LOGIN_MAX_FAILURES:
            error_message = 'Too many failed login attempts. Please try again in 15 minutes.'
            if is_ajax(request):
                return JsonResponse({'error': error_message}, status=429)
            messages.error(request, error_message)
            return render(request, 'accounts/login.html', {'form': form, **auth_context(request)}, status=429)

        if form.is_valid():
            email = form.cleaned_data['email']
            # The username is the email exactly as typed at signup; here upper and lower case must not matter.
            account = User.objects.filter(email__iexact=email).first()
            user = authenticate(request, username=account.username if account else email,
                                password=form.cleaned_data['password'])
            if user is not None:
                cache.delete(rate_key)
                google_link = request.session.get('google_link')   # login() may empty an old session
                login(request, user)
                # Not remembered: the login ends when the browser closes.
                request.session.set_expiry(REMEMBER_ME_SECONDS if form.cleaned_data['remember_me'] else 0)
                request.session.pop('google_link', None)
                link_google(user, google_link)
                next_url = auth_context(request)['next_url']
                logger.info("User %s logged in.", user.pk)
                if is_ajax(request):
                    return JsonResponse({'success': True, 'redirect': next_url or '/landing/'})
                messages.success(request, 'Login successful!')
                return redirect(next_url or 'landing')

            cache.set(rate_key, cache.get(rate_key, 0) + 1, LOGIN_LOCKOUT_SECONDS)
            logger.warning("Failed login")
            # Same message whether the email exists or not, so accounts can't be discovered.
            error_message = 'Invalid email or password.'
            if is_ajax(request):
                return JsonResponse({'error': error_message}, status=400)
            messages.error(request, error_message)
        else:
            if is_ajax(request):
                errors = {field: errs[0] for field, errs in form.errors.items()}
                return JsonResponse({'error': errors}, status=400)
            for errors in form.errors.values():
                for error in errors:
                    messages.error(request, error)
    else:
        form = LoginForm(initial={'email': request.session.get('google_link', {}).get('email', '')})

    return render(request, 'accounts/login.html', {'form': form, **auth_context(request)})


def logout_view(request):
    logout(request)
    if request.method == 'POST' and is_ajax(request):
        return JsonResponse({'success': True, 'redirect': '/landing/'})
    messages.success(request, 'Logged out successfully!')
    return redirect('landing')


def validate_email(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Invalid request'}, status=400)
    email = request.POST.get('email', '').strip()
    try:
        django_validate_email(email)
    except ValidationError:
        return JsonResponse({'valid': False, 'error': 'Please enter a valid email address.'})
    if User.objects.filter(email__iexact=email).exists():
        return JsonResponse({'valid': False, 'error': 'This email has already been used.'})
    try:
        dns.resolver.resolve(email.split('@')[1], 'MX')
        return JsonResponse({'valid': True})
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer, dns.resolver.NoNameservers):
        return JsonResponse({'valid': False, 'error': 'This email domain does not exist.'})
    except Exception as e:
        logger.error("Email domain check failed: %s", type(e).__name__)
        return JsonResponse({'valid': False, 'error': 'Unable to verify email right now. Please try again.'})
