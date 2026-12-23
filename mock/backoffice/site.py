"""Our version of Django's admin site: limited login attempts and a dashboard on the first page."""
import logging

from django.contrib.admin import AdminSite
from django.contrib.admin.forms import AdminAuthenticationForm
from django.core.exceptions import ValidationError

from mock.accounts import login_limit

logger = logging.getLogger(__name__)


class LimitedLoginForm(AdminAuthenticationForm):
    def clean(self):
        name = self.cleaned_data.get('username') or ''
        if login_limit.is_blocked(self.request, name):
            raise ValidationError(login_limit.MESSAGE, code='blocked')
        try:
            cleaned = super().clean()
        except ValidationError:
            login_limit.record_failure(self.request, name)
            logger.warning("Failed admin login")
            raise
        if self.get_user():
            login_limit.reset(self.request, name)
        return cleaned


class BackofficeSite(AdminSite):
    site_header = site_title = 'InterviewAI admin'
    index_title = 'Dashboard'
    index_template = 'backoffice/index.html'
    login_form = LimitedLoginForm

    def index(self, request, extra_context=None):
        from .dashboard import build_dashboard  # needs the models, which load after this file
        dashboard = build_dashboard() if request.user.has_perm('mock.view_interviewsession') else None
        return super().index(request, {'dashboard': dashboard, **(extra_context or {})})
