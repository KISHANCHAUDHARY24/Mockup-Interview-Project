"""How many interviews someone may start: one without an account, then as many as the daily limit allows."""
from django.conf import settings
from django.db.models import F
from django.utils import timezone

from mock.models import UserProfile

GUEST_COOKIE = 'guest_interview'
GUEST_COOKIE_SECONDS = 365 * 24 * 60 * 60


def guest_used(request):
    """Whether this browser already started its one interview without an account."""
    return request.get_signed_cookie(GUEST_COOKIE, default=None) is not None


def mark_guest(response):
    response.set_signed_cookie(GUEST_COOKIE, '1', max_age=GUEST_COOKIE_SECONDS, httponly=True, samesite='Lax',
                               secure=settings.SESSION_COOKIE_SECURE)


def daily_limit_reached(user):
    limit = settings.DAILY_INTERVIEW_LIMIT
    return limit > 0 and UserProfile.objects.filter(
        user=user, interview_day=timezone.localdate(), interview_count__gte=limit).exists()


def count_interview(user):
    """Count one more interview today. Returns False, without counting, if the daily limit is reached.

    It counts even while the limit is off (0), so the limit is right from the moment it is switched on.
    """
    today = timezone.localdate()
    UserProfile.objects.get_or_create(user=user, defaults={'full_name': user.get_full_name() or user.username})
    profile = UserProfile.objects.filter(user=user)
    profile.exclude(interview_day=today).update(interview_day=today, interview_count=0)
    if settings.DAILY_INTERVIEW_LIMIT > 0:
        profile = profile.filter(interview_count__lt=settings.DAILY_INTERVIEW_LIMIT)
    return bool(profile.update(interview_count=F('interview_count') + 1))
