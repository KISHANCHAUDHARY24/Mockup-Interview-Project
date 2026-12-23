import logging

from django.core.cache import cache
from django.http import JsonResponse
from django.views.decorators.http import require_POST

from mock.interviews import limits

from . import profile
from .reader import ReadError, read_cv

logger = logging.getLogger(__name__)

MAX_PDF_SIZE = 5 * 1024 * 1024
MIN_TEXT = 80
HOUR = 60 * 60
READS_PER_HOUR = 6              # per account, or per browser without an account
GUEST_READS_PER_HOUR = 60       # all visitors without an account together, to protect the Gemini quota


def _count(key):
    cache.add(key, 0, HOUR)
    try:
        return cache.incr(key)
    except ValueError:          # it ran out between the two calls
        return 1


def _too_many(request):
    if request.user.is_authenticated:
        return _count(f'cv-read:user:{request.user.pk}') > READS_PER_HOUR
    if not request.session.session_key:
        request.session['cv_reader'] = True     # gives this browser a session to count on
        request.session.save()
    return (_count(f'cv-read:guest:{request.session.session_key}') > READS_PER_HOUR
            or _count('cv-read:guests') > GUEST_READS_PER_HOUR)


@require_POST
def read(request):
    """Read a CV (a PDF file or pasted text) and return its summary. Nothing is saved."""
    def error(message, status=400):
        return JsonResponse({'error': message}, status=status)

    user = request.user
    if limits.daily_limit_reached(user) if user.is_authenticated else limits.guest_used(request):
        return error('You cannot start another interview right now.', 403)
    upload, pdf = request.FILES.get('cv'), None
    text = request.POST.get('text', '').strip()
    if upload:
        if upload.size > MAX_PDF_SIZE:
            return error('Your CV must be smaller than 5 MB.')
        pdf = upload.read()
        if b'%PDF-' not in pdf[:1024]:
            return error('Please choose a PDF file. In Word, use "Save as PDF".')
    elif not text:
        return error('Please choose a PDF file or paste the text of your CV.')
    elif len(text) < MIN_TEXT:
        return error('This text is too short. Please paste your whole CV.')
    elif len(text) > profile.MAX_CV_TEXT:
        return error(f'This text is too long (max {profile.MAX_CV_TEXT:,} characters).')
    if _too_many(request):
        return error('Too many CVs were read in the last hour. Please try again later.', 429)
    try:
        return JsonResponse({'cv': read_cv(pdf, text)})
    except ReadError as e:
        return error(str(e), e.status)
