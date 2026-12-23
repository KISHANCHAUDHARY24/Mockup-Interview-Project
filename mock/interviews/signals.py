"""Reacts to a login. Connected in mock/apps.py."""
from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver

from mock.interviews.history import save_interview


@receiver(user_logged_in, dispatch_uid='save_guest_report')
def save_guest_report(request, user, **kwargs):
    """A report made without an account is kept when its owner logs in, by password or with Google."""
    session = getattr(request, 'session', {})
    report, feedback_data = session.get('report'), session.get('feedback_data')
    if report and feedback_data and not session.get('saved_interview_id'):
        save_interview(request, report, feedback_data, user)
