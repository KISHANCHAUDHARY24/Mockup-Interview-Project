"""Forgot password, with Django's own views and one-use links."""
import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.core.cache import cache
from django.shortcuts import redirect
from django.urls import reverse_lazy

from mock.accounts.forms import ForgotPasswordForm, NewPasswordForm
from mock.accounts.services import login_rate_key
from mock.models import UserProfile

logger = logging.getLogger(__name__)

RESET_MAX_EMAILS = 3               # reset emails allowed per address ...
RESET_WINDOW_SECONDS = 15 * 60     # ... within this window


class ForgotPasswordView(auth_views.PasswordResetView):
    template_name = 'accounts/forgot_password.html'
    form_class = ForgotPasswordForm
    email_template_name = 'emails/password_reset.txt'
    subject_template_name = 'emails/password_reset_subject.txt'
    success_url = reverse_lazy('password_reset_done')

    def form_valid(self, form):
        if not settings.EMAIL_ENABLED:
            logger.error("Password reset requested, but no email service is configured.")
            form.add_error(None, 'We cannot send emails right now. Please contact us for help.')
            return self.form_invalid(form)
        key = f"reset-email:{form.cleaned_data['email'].lower()}"
        count = cache.get(key, 0)
        if count >= RESET_MAX_EMAILS:
            return redirect(self.success_url)   # same answer, so it says nothing about the account
        cache.set(key, count + 1, RESET_WINDOW_SECONDS)
        return super().form_valid(form)


class ForgotPasswordDoneView(auth_views.PasswordResetDoneView):
    template_name = 'accounts/forgot_password.html'
    extra_context = {'sent': True}


class NewPasswordView(auth_views.PasswordResetConfirmView):
    template_name = 'accounts/new_password.html'
    form_class = NewPasswordForm
    success_url = reverse_lazy('login')

    def form_valid(self, form):
        response = super().form_valid(form)
        # The email owner is in control now: a Google account connected earlier must prove itself again.
        UserProfile.objects.filter(user=self.user).update(google_id=None)
        cache.delete(login_rate_key(self.request, self.user.email))
        messages.success(self.request, 'Password changed. Please log in with your new password.')
        return response
