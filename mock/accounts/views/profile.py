"""The profile page, its photo and settings, and deleting the account."""
import json
import logging

from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import transaction
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods, require_POST

from mock.accounts.photos import photo_url, save_photo, validate_picture
from mock.accounts.profile_form import clean_profile
from mock.accounts.services import get_profile, login_rate_key
from mock.accounts.views.login import LOGIN_LOCKOUT_SECONDS, LOGIN_MAX_FAILURES
from mock.core.http import is_ajax
from mock.interviews import plans, scoring
from mock.models import InterviewSession, ProfilePhoto

logger = logging.getLogger(__name__)

INTERVIEWS_SHOWN = 50
BAD_PICTURE = 'The uploaded file is not a valid image.'


@login_required
def profile_photo(request):
    """Everyone can see only their own photo."""
    photo = ProfilePhoto.objects.filter(user=request.user).first()
    if not photo:
        raise Http404
    return HttpResponse(bytes(photo.image), content_type='image/webp',
                        headers={'Cache-Control': 'private, max-age=86400'})


def _profile_json(request, profile):
    return {
        'first_name': request.user.first_name,
        'last_name': request.user.last_name,
        'email': request.user.email,
        'phone': profile.phone or '',
        'location': profile.location or '',
        'profession': profile.profession or '',
        'experience': profile.experience or '0-1',
        'bio': profile.bio or '',
        'profile_picture': photo_url(request.user),
    }


def _interview_summary(interview):
    return {
        'interview_type': interview.interview_type,
        'job_role': interview.job_role,
        'date': interview.date.strftime('%Y-%m-%d'),
        'overall_score': interview.overall_score,
        'average_score': interview.average_score,
        'verdict': interview.verdict,
        'verdict_label': scoring.VERDICTS.get(interview.verdict, ''),
        'length': (interview.report or {}).get('length') or plans.LENGTHS[plans.DEFAULT_LENGTH],
        'coding': [{**entry['coding'], 'code': entry.get('response', ''), 'score': scoring.entry_score(entry)}
                   for entry in interview.question_data or [] if entry.get('coding')],
    }


def _profile_page(request, profile):
    interviews = InterviewSession.objects.filter(user=request.user)
    shown = [_interview_summary(interview) for interview in interviews[:INTERVIEWS_SHOWN]]
    return render(request, 'accounts/profile.html', {
        'profile': profile,
        'photo_url': photo_url(request.user),
        'sessions': shown,
        'total_interviews': interviews.count(),
        'avg_score': round(sum(i['average_score'] for i in shown) / len(shown)) if shown else 0,
    })


def _change_photo(request, picture):
    error = validate_picture(picture)
    if not error and not save_photo(request.user, picture):
        error = BAD_PICTURE
    if error:
        return JsonResponse({'error': error}, status=400)
    return JsonResponse({'success': True, 'profile_picture': photo_url(request.user)})


def _save_profile(request, profile, picture):
    data, errors = clean_profile(request.POST, request.user)
    picture_error = validate_picture(picture) if picture else None
    if picture_error:
        errors['profile_picture'] = [picture_error]
    if errors:
        return JsonResponse(errors, status=400)

    user, names = request.user, data['full_name'].split()
    with transaction.atomic():
        user.email = user.username = data['email']
        user.first_name, user.last_name = names[0], ' '.join(names[1:])
        user.save()
        for field in ('full_name', 'location', 'profession', 'experience', 'bio'):
            setattr(profile, field, data[field])
        profile.phone = data['phone'] or None
        profile.save()
    if picture and not save_photo(user, picture):
        return JsonResponse({'profile_picture': [BAD_PICTURE]}, status=400)
    return JsonResponse({'success': True})


@login_required
@ensure_csrf_cookie
@require_http_methods(['GET', 'HEAD', 'POST'])
def profile_view(request):
    """GET shows the page, or its data as JSON. POST saves the form, or only a new photo."""
    profile = get_profile(request.user)
    if request.method != 'POST':
        return JsonResponse(_profile_json(request, profile)) if is_ajax(request) else _profile_page(request, profile)
    picture = request.FILES.get('profile_picture')
    if picture and 'full_name' not in request.POST:     # the "Change photo" button
        return _change_photo(request, picture)
    return _save_profile(request, profile, picture)


@login_required
@require_POST
def delete_account(request):
    """Delete the account for good, with its profile, photo and interviews. Contact messages stay."""
    user = request.user
    if user.is_staff:
        return JsonResponse({'error': 'Admin accounts can only be deleted on the admin page.'}, status=403)
    if user.has_usable_password():
        rate_key = login_rate_key(request, user.email)      # shared with login, so neither can be used to guess
        if cache.get(rate_key, 0) >= LOGIN_MAX_FAILURES:
            return JsonResponse({'error': 'Too many wrong passwords. Please try again in 15 minutes.'}, status=429)
        if not user.check_password(request.POST.get('password', '')):
            cache.set(rate_key, cache.get(rate_key, 0) + 1, LOGIN_LOCKOUT_SECONDS)
            return JsonResponse({'error': 'This password is not correct.'}, status=400)
    elif request.POST.get('confirm', '').strip().upper() != 'DELETE':      # Google accounts have no password
        return JsonResponse({'error': 'Please type DELETE to confirm.'}, status=400)
    user_id = user.pk
    User.objects.get(pk=user_id).delete()
    logout(request)
    logger.info("Account %s was deleted by its owner.", user_id)
    messages.success(request, 'Your account and its data have been deleted.')
    return JsonResponse({'success': True, 'redirect': reverse('landing')})


@login_required
@require_POST
def settings_view(request):
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid data format'}, status=400)
    if not isinstance(data, dict):
        return JsonResponse({'error': 'Invalid data format'}, status=400)

    profile = get_profile(request.user)
    fields = {
        'notifications': 'email_notifications',
        'reminders': 'practice_reminders',
        'score-updates': 'score_updates',
        'dark-mode': 'dark_mode',
    }
    for key, field in fields.items():
        if key in data:
            if not isinstance(data[key], bool):
                return JsonResponse({'error': f'{key} must be true or false'}, status=400)
            setattr(profile, field, data[key])
    profile.save()
    return JsonResponse({'success': True})
