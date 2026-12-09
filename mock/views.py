import json
import logging
import re
import time

import dns.resolver
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import validate_email as django_validate_email
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST
from PIL import Image

from .api import CRITERIA, evaluate_response, generate_questions
from .forms import LoginForm, SignupForm
from .models import ContactMessage, InterviewSession, UserProfile

logger = logging.getLogger(__name__)

TOTAL_QUESTIONS = 10          # AI questions per interview (plus 1 introduction)
LOGIN_MAX_FAILURES = 5        # failed logins allowed per IP + email ...
LOGIN_LOCKOUT_SECONDS = 15 * 60   # ... within this window
MAX_PICTURE_SIZE = 5 * 1024 * 1024

INDUSTRIES = {'Tech', 'Finance', 'Healthcare', 'Other'}
EXPERIENCE_LEVELS = {'Entry-Level', 'Mid-Level', 'Senior'}
INTERVIEW_TYPES = {'Technical', 'Behavioral', 'Case Study', 'Panel', 'Group'}
DIFFICULTIES = {'', 'Beginner', 'Intermediate', 'Advanced'}
PROFILE_EXPERIENCE = ['0-1', '2-3', '4-5', '6-10', '10+']
CONTACT_TOPICS_MAX = 100


def is_ajax(request):
    return request.headers.get('X-Requested-With') == 'XMLHttpRequest'


# ---------------------------------------------------------------------------
# Static content pages
# ---------------------------------------------------------------------------

def landing(request):
    return render(request, 'landing.html')


def about(request):
    return render(request, 'about.html')


def blog(request):
    return render(request, 'blog.html')


@ensure_csrf_cookie
def contact(request):
    return render(request, 'contact.html')


def faq(request):
    return render(request, 'faq.html')


def guide(request):
    return render(request, 'guide.html')


def pricing(request):
    return render(request, 'pricing.html')


def privacy(request):
    return render(request, 'privacy.html')


def terms(request):
    return render(request, 'terms.html')


def testimonials(request):
    return render(request, 'testimonials.html')


# ---------------------------------------------------------------------------
# Interview flow
# ---------------------------------------------------------------------------

def _validate_interview_setup(post):
    """Server-side validation of the setup form. Returns (data, errors)."""
    data = {
        'job_role': post.get('jobRole', '').strip(),
        'industry': post.get('industry', '').strip(),
        'experience_level': post.get('experienceLevel', '').strip(),
        'interview_type': post.get('interviewType', '').strip(),
        'specific_skills': post.get('specificSkills', '').strip(),
        'company_name': post.get('companyName', '').strip(),
        'difficulty': post.get('difficultyLevel', '').strip(),
        'additional_notes': post.get('additionalNotes', '').strip(),
    }
    errors = []
    if not data['job_role'] or len(data['job_role']) > 100:
        errors.append('Job role is required (max 100 characters).')
    if data['industry'] not in INDUSTRIES:
        errors.append('Please select a valid industry.')
    if data['experience_level'] not in EXPERIENCE_LEVELS:
        errors.append('Please select a valid experience level.')
    if data['interview_type'] not in INTERVIEW_TYPES:
        errors.append('Please select a valid interview type.')
    if data['difficulty'] not in DIFFICULTIES:
        errors.append('Please select a valid difficulty.')
    if len(data['specific_skills']) > 200 or len(data['company_name']) > 100:
        errors.append('Topic (max 200) or company name (max 100) is too long.')
    if len(data['additional_notes']) > 1000:
        errors.append('Additional notes must be under 1000 characters.')
    return data, errors


def interview_form(request):
    if request.method == 'POST':
        for key in ('questions', 'current_question_index', 'feedback_data', 'interview_data', 'saved_interview_id'):
            request.session.pop(key, None)

        data, errors = _validate_interview_setup(request.POST)
        if errors:
            for error in errors:
                messages.error(request, error)
            return render(request, 'interview_form.html', {'form_data': data}, status=400)

        user = request.user if request.user.is_authenticated else None
        request.session['interview_data'] = data

        # One batched Gemini call (plus top-ups only if some questions were rejected).
        questions, generation_error = generate_questions(
            TOTAL_QUESTIONS, data['job_role'], data['industry'], data['experience_level'],
            data['interview_type'], data['specific_skills'], user=user, company_name=data['company_name'],
            difficulty=data['difficulty'], additional_notes=data['additional_notes'],
        )
        if generation_error:
            logger.error("Question generation: %s", generation_error)

        while len(questions) < TOTAL_QUESTIONS:
            logger.error("Added placeholder question due to insufficient unique questions")
            questions.append(
                f"Placeholder question {len(questions) + 1}: Describe a relevant experience for {data['job_role']}.")

        request.session['questions'] = questions
        request.session['current_question_index'] = 0
        request.session['feedback_data'] = []
        return redirect('interview_start')
    return render(request, 'interview_form.html')


def _greeting():
    hour = time.localtime().tm_hour
    if 5 <= hour < 12:
        greeting = "Good morning"
    elif 12 <= hour < 17:
        greeting = "Good afternoon"
    else:
        greeting = "Good evening"
    return (f"{greeting}! Hello, I'm your AI Interviewer. I'll be conducting your interview today. "
            "To get started, please tell me a bit about yourself. Let's begin!")


def interview_start(request):
    if request.method == 'GET' and is_ajax(request):
        if 'interview_data' not in request.session or 'questions' not in request.session:
            logger.error("Missing session data for interview_start")
            return JsonResponse({'error': 'No interview data or questions available'}, status=400)

        current_index = request.session.get('current_question_index', 0)
        questions = request.session['questions']
        if current_index == 0:
            return JsonResponse({'question': _greeting(), 'current': 1, 'is_greeting': True})
        if current_index - 1 < len(questions):
            return JsonResponse({'question': questions[current_index - 1], 'current': current_index + 1,
                                 'is_greeting': False})
        return JsonResponse({'redirect': '/feedback/'})

    if request.method == 'POST' and is_ajax(request):
        if 'questions' not in request.session:
            return JsonResponse({'error': 'No interview in progress. Please set up a new interview.'}, status=400)

        user_response = request.POST.get('textAnswer', '').strip()
        audio_file = request.FILES.get('audioAnswer')
        is_timer_triggered = request.POST.get('isTimerTriggered', 'false').lower() == 'true'

        if not is_timer_triggered and not user_response and not audio_file:
            return JsonResponse({'error': 'Please provide an answer'}, status=400)

        current_index = request.session.get('current_question_index', 0)
        questions = request.session.get('questions', [])
        if current_index >= len(questions) + 1:  # +1 for greeting
            return JsonResponse({'redirect': '/feedback/'})

        question = questions[current_index - 1] if current_index > 0 else "Introduction: tell me about yourself"

        if user_response or audio_file:
            try:
                result = evaluate_response(question, user_response, audio_file)
            except Exception as e:
                logger.error("Exception in evaluate_response: %s", e)
                result = {'feedback': 'Feedback: Error processing response. Score: 0.0%.', 'score': 0.0,
                          'breakdown': {c: 0.0 for c in CRITERIA}, 'strengths': [], 'improvements': []}
        else:
            result = {'feedback': 'Feedback: No response provided. Please provide an answer next time. Score: 0.0%.',
                      'score': 0.0, 'breakdown': {c: 0.0 for c in CRITERIA}, 'strengths': [],
                      'improvements': ['Answer every question before the timer runs out.']}

        feedback_data = request.session.get('feedback_data', [])
        feedback_data.append({
            'question': question,
            'response': user_response,
            'audio': audio_file.name if audio_file else None,
            **result,
        })
        request.session['feedback_data'] = feedback_data
        request.session['current_question_index'] = current_index + 1

        if current_index + 1 <= len(questions):
            return JsonResponse({'question': questions[current_index], 'current': current_index + 2,
                                 'is_greeting': False})
        return JsonResponse({'redirect': '/feedback/'})

    return render(request, 'start_interview.html')


def calculate_scores(feedback_data):
    """Overall score: introduction weighs 5%, the remaining 95% is split across the questions.
    Average score: plain mean of all answers. Returns (overall, average)."""
    if not feedback_data:
        return 0.0, 0.0
    num_questions = len(feedback_data) - 1
    total_weighted = 0.0
    scores = []
    for index, item in enumerate(feedback_data):
        score = item.get('score')
        if score is None:
            match = re.search(r'Score:\s*(\d+\.?\d*)\s*%?', item.get('feedback', ''), re.IGNORECASE)
            if not match:
                continue
            score = float(match.group(1))
        scores.append(score)
        if index == 0:
            total_weighted += (score / 100) * 5
        elif num_questions > 0:
            total_weighted += (score / 100) * (95 / num_questions)
    overall = round(total_weighted, 1)
    average = round(sum(scores) / len(feedback_data), 1)
    return overall, average


def _average_breakdown(feedback_data):
    totals = {c: [] for c in CRITERIA}
    for item in feedback_data:
        for c in CRITERIA:
            value = (item.get('breakdown') or {}).get(c)
            if value is not None:
                totals[c].append(float(value))
    return {c: round(sum(v) / len(v), 1) if v else 0.0 for c, v in totals.items()}


def feedback(request):
    feedback_data = request.session.get('feedback_data', [])
    details = {'breakdown': {c: 0.0 for c in CRITERIA}, 'questions': [], 'saved': False}

    if not feedback_data:
        feedback_text = "No feedback available. It seems there was an issue during your interview."
    else:
        overall_score, avg_score = calculate_scores(feedback_data)
        feedback_text = f"Overall Performance Score: {overall_score}%\nAverage Question Score: {avg_score}%\n"
        for item in feedback_data:
            feedback_text += (f"Question: {item['question']}\nYour Response: {item['response']}\n"
                              f"Feedback: {item['feedback']}\nAudio: {item['audio'] or 'None'}\n\n")

        details = {
            'breakdown': _average_breakdown(feedback_data),
            'questions': [{'strengths': item.get('strengths', []),
                           'improvements': item.get('improvements', []),
                           'breakdown': item.get('breakdown', {})} for item in feedback_data],
            'saved': False,
        }

        # Save the finished interview once for logged-in users.
        if request.user.is_authenticated:
            if request.session.get('saved_interview_id'):
                details['saved'] = True
            else:
                interview_data = request.session.get('interview_data', {})
                try:
                    saved = InterviewSession.objects.create(
                        user=request.user,
                        job_role=interview_data.get('job_role', '')[:100],
                        interview_type=interview_data.get('interview_type', 'Unknown'),
                        overall_score=overall_score,
                        average_score=avg_score,
                        feedback_text=feedback_text,
                        question_data=feedback_data,
                    )
                    request.session['saved_interview_id'] = saved.id
                    details['saved'] = True
                except Exception as e:
                    logger.error("Failed to save InterviewSession: %s", e)

    return render(request, 'feedback.html', {'feedback': feedback_text, 'feedback_details': details})


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------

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
            except Exception as e:
                logger.error("Error during signup for %s: %s", email, e)
                if is_ajax(request):
                    return JsonResponse({'errors': {'__all__': ['An error occurred during signup. Please try again.']}},
                                        status=500)
                messages.error(request, 'An error occurred during signup. Please try again.')
            else:
                logger.info("User %s signed up successfully.", email)
                messages.success(request, 'Signup successful! Please log in.')
                if is_ajax(request):
                    return JsonResponse({'success': True, 'redirect': '/login/'}, status=201)
                return redirect('login')
        else:
            if is_ajax(request):
                errors = {field: [str(e) for e in errs] for field, errs in form.errors.items()}
                return JsonResponse({'errors': errors}, status=400)
            for errors in form.errors.values():
                for error in errors:
                    messages.error(request, error)
    return render(request, 'signup.html', {'form': form})


def _client_ip(request):
    return request.META.get('REMOTE_ADDR', 'unknown')


def login_view(request):
    if request.user.is_authenticated:
        messages.info(request, 'You are already logged in.')
        return redirect('landing')

    if request.method == 'POST':
        form = LoginForm(request.POST)
        email_key = request.POST.get('email', '').strip().lower()
        rate_key = f"login-fail:{_client_ip(request)}:{email_key}"

        if cache.get(rate_key, 0) >= LOGIN_MAX_FAILURES:
            error_message = 'Too many failed login attempts. Please try again in 15 minutes.'
            if is_ajax(request):
                return JsonResponse({'error': error_message}, status=429)
            messages.error(request, error_message)
            return render(request, 'login.html', {'form': form}, status=429)

        if form.is_valid():
            email = form.cleaned_data['email']
            user = authenticate(request, username=email, password=form.cleaned_data['password'])
            if user is not None:
                cache.delete(rate_key)
                login(request, user)
                if not form.cleaned_data['remember_me']:
                    request.session.set_expiry(0)
                logger.info("Successful login for user: %s", email)
                if is_ajax(request):
                    return JsonResponse({'success': True, 'redirect': '/landing/'})
                messages.success(request, 'Login successful!')
                return redirect('landing')

            cache.set(rate_key, cache.get(rate_key, 0) + 1, LOGIN_LOCKOUT_SECONDS)
            logger.warning("Authentication failed for email: %s", email)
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
        form = LoginForm()

    return render(request, 'login.html', {'form': form})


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
        logger.error("Email domain check failed for %s: %s", email, e)
        return JsonResponse({'valid': False, 'error': 'Unable to verify email right now. Please try again.'})


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------

def _validate_picture(upload):
    """Return an error message, or None if the upload is a real image of acceptable size."""
    if upload.size > MAX_PICTURE_SIZE:
        return 'Profile picture must be smaller than 5 MB.'
    try:
        image = Image.open(upload)
        image.verify()
        if image.format not in ('JPEG', 'PNG', 'GIF', 'WEBP'):
            return 'Profile picture must be a JPEG, PNG, GIF or WebP image.'
    except Exception:
        return 'The uploaded file is not a valid image.'
    finally:
        upload.seek(0)
    return None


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
        'profile_picture': profile.profile_picture.url if profile.profile_picture else '',
    }


@login_required
@ensure_csrf_cookie
def profile_view(request):
    profile, _ = UserProfile.objects.get_or_create(
        user=request.user,
        defaults={'full_name': request.user.get_full_name() or request.user.email},
    )

    if request.method == 'GET':
        if is_ajax(request):
            return JsonResponse(_profile_json(request, profile))
        sessions = InterviewSession.objects.filter(user=request.user)
        session_list = [{
            'interview_type': s.interview_type,
            'job_role': s.job_role,
            'date': s.date.strftime('%Y-%m-%d'),
            'overall_score': s.overall_score,
            'average_score': s.average_score,
        } for s in sessions[:50]]
        total = sessions.count()
        avg = round(sum(s['average_score'] for s in session_list) / len(session_list)) if session_list else 0
        return render(request, 'profile.html', {
            'profile': profile,
            'sessions': session_list,
            'total_interviews': total,
            'avg_score': avg,
        })

    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)

    # Picture-only upload from the "Change Photo" button
    picture = request.FILES.get('profile_picture')
    if picture and 'full_name' not in request.POST:
        error = _validate_picture(picture)
        if error:
            return JsonResponse({'error': error}, status=400)
        profile.profile_picture.save(f'{request.user.id}_{picture.name}', picture, save=True)
        return JsonResponse({'success': True, 'profile_picture': profile.profile_picture.url})

    full_name = request.POST.get('full_name', '').strip()
    email = request.POST.get('email', '').strip()
    phone = request.POST.get('phone', '').strip()
    location = request.POST.get('location', '').strip()
    profession = request.POST.get('profession', '').strip()
    experience = request.POST.get('experience', '')
    bio = request.POST.get('bio', '').strip()
    errors = {}

    if len(full_name) < 2 or len(full_name) > 255:
        errors['full_name'] = ['Full name must be between 2 and 255 characters']
    try:
        django_validate_email(email)
        if User.objects.filter(email__iexact=email).exclude(id=request.user.id).exists():
            errors['email'] = ['This email is already in use']
    except ValidationError:
        errors['email'] = ['Please enter a valid email address']
    normalized_phone = re.sub(r'[\s\-()]', '', phone)
    if phone and not re.match(r'^\+?\d{9,15}$', normalized_phone):
        errors['phone'] = ['Please enter a valid phone number']
    if experience not in PROFILE_EXPERIENCE:
        errors['experience'] = ['Invalid experience level']
    if len(location) > 100:
        errors['location'] = ['Location must be under 100 characters']
    if len(profession) > 100:
        errors['profession'] = ['Position must be under 100 characters']
    if len(bio) > 2000:
        errors['bio'] = ['Bio must be under 2000 characters']
    if picture:
        picture_error = _validate_picture(picture)
        if picture_error:
            errors['profile_picture'] = [picture_error]

    if errors:
        return JsonResponse(errors, status=400)

    parts = full_name.split()
    with transaction.atomic():
        request.user.email = email
        request.user.username = email
        request.user.first_name = parts[0]
        request.user.last_name = ' '.join(parts[1:])
        request.user.save()

        profile.full_name = full_name
        profile.phone = normalized_phone or None
        profile.location = location
        profile.profession = profession
        profile.experience = experience
        profile.bio = bio
        if picture:
            profile.profile_picture.save(f'{request.user.id}_{picture.name}', picture, save=False)
        profile.save()

    return JsonResponse({'success': True})


@login_required
@require_POST
def settings_view(request):
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid data format'}, status=400)
    if not isinstance(data, dict):
        return JsonResponse({'error': 'Invalid data format'}, status=400)

    profile, _ = UserProfile.objects.get_or_create(
        user=request.user, defaults={'full_name': request.user.get_full_name() or request.user.email})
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


# ---------------------------------------------------------------------------
# Contact form
# ---------------------------------------------------------------------------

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
        ContactMessage.objects.create(
            name=name, email=email, topic=topic, message=message, privacy_agreed=privacy,
            user=request.user if request.user.is_authenticated else None,
        )
    except Exception as e:
        logger.error("Failed to save contact message: %s", e)
        return JsonResponse({'success': False, 'error': 'Could not send your message. Please try again.'},
                            status=500)
    return JsonResponse({'success': True, 'message': "Message sent successfully! We'll get back to you soon."},
                        status=201)
