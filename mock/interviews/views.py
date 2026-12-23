"""The web pages and requests of an interview."""
import logging

from django.conf import settings
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST

from cv import report as cv_report
from cv.questions import Background
from mock.ai.hints import generate_hint
from mock.ai.plan_generation import generate_interview_plan
from mock.ai.summary import generate_committee_summary
from mock.core.http import is_ajax
from mock.interviews import limits, plans, scoring
from mock.interviews.answers import AnswerError, submit_answer
from mock.interviews.history import save_interview
from mock.interviews.questions import (
    INTERVIEW_SESSION_KEYS,
    active_follow_up,
    coding_problem,
    current_payload,
    length_label,
)
from mock.interviews.setup import setup_form_context, validate_setup

logger = logging.getLogger(__name__)


def _limit_page(request, status=200):
    session = request.session
    return render(request, 'interviews/interview_limit.html', {
        'daily_limit': settings.DAILY_INTERVIEW_LIMIT,
        'unfinished': session.get('current_question_index', 0) < len(session.get('interview_plan') or []),
        'has_report': bool(session.get('feedback_data')),
    }, status=status)


def interview_form(request):
    user = request.user if request.user.is_authenticated else None
    # Checked before anything is cleared, so a running interview or a report is never lost.
    if limits.daily_limit_reached(user) if user else limits.guest_used(request):
        return _limit_page(request, 403 if request.method == 'POST' else 200)

    if request.method == 'POST':
        for key in INTERVIEW_SESSION_KEYS:
            request.session.pop(key, None)

        data, errors = validate_setup(request.POST)
        if errors:
            for error in errors:
                messages.error(request, error)
            return render(request, 'interviews/interview_form.html', setup_form_context(data), status=400)

        rounds, note = plans.plan_rounds(data['interview_type'], data['experience_level'],
                                         data['difficulty'], data['length'], data['role_track'])
        data['plan_note'] = note
        data['interview_type_label'] = plans.INTERVIEW_TYPES['technical' if note else data['interview_type']]

        if user and not limits.count_interview(user):      # two tabs at the same moment
            return _limit_page(request, 403)

        # The CV and the job advert are only used here. The session keeps just the names of the CV topics.
        background = Background(data.pop('cv'), data.pop('job_advert'))
        data['cv_topics'] = background.topics

        # One batched Gemini call for all rounds (plus top-ups only if some questions were rejected).
        plan, generation_error = generate_interview_plan(
            rounds, data['job_role'], plans.ROLE_TRACKS[data['role_track']],
            plans.LEVELS[data['experience_level']], data['interview_type_label'],
            data['specific_skills'], user=user, company_name=data['company_name'],
            industry=data['industry'], difficulty=data['difficulty'],
            additional_notes=data['additional_notes'], track_key=data['role_track'],
            background=background,
        )
        if generation_error:
            logger.error("Interview plan generation: %s", generation_error)

        request.session['interview_data'] = data
        request.session['interview_plan'] = plan
        request.session['interviewer'] = data['interviewer']
        request.session['current_question_index'] = 0
        request.session['feedback_data'] = []
        response = redirect('interview_start')
        if not user:
            limits.mark_guest(response)
        return response
    return render(request, 'interviews/interview_form.html', setup_form_context())


@require_POST
def interview_hint(request):
    """One hint for the current main question. The question comes from the session, never the browser."""
    plan = request.session.get('interview_plan')
    index = request.session.get('current_question_index', 0)
    if not is_ajax(request) or not plan or index >= len(plan):
        return JsonResponse({'error': 'No interview in progress. Please set up a new interview.'}, status=400)
    item = plan[index]
    if active_follow_up(request.session, index) or not plans.hint_allowed(item['round_key']):
        return JsonResponse({'error': 'There are no hints for this question.'}, status=400)

    hint = request.session.get('hints', {}).get(str(index), '')
    problem = coding_problem(item)
    if problem and not hint:        # our own hint, so there is nothing to wait for
        request.session['hints'] = {**request.session.get('hints', {}), str(index): problem.hint}
        hint = problem.hint
    if not hint:
        interview_data = request.session.get('interview_data', {})
        hint = generate_hint(item['question'], interview_data.get('job_role', ''),
                             plans.LEVELS.get(interview_data.get('experience_level'), ''), item['round_name'])
        if not hint:
            return JsonResponse({'error': "Sorry, I couldn't get a hint just now. No points were taken off, "
                                          "so you can try again."}, status=503)
        # The call is slow and saving writes the whole session, so save into a fresh copy: an answer
        # sent meanwhile must not be overwritten with what the session held before the call.
        session = type(request.session)(request.session.session_key)
        if session.get('interview_plan') != plan or session.get('current_question_index', 0) != index \
                or active_follow_up(session, index):
            return JsonResponse({'error': 'This question has already been answered.'}, status=409)
        session['hints'] = {**session.get('hints', {}), str(index): hint}
        session.save()
    return JsonResponse({'hint': hint, 'hint_penalty': scoring.HINT_PENALTY})


@ensure_csrf_cookie
def interview_start(request):
    """The interview page. The page itself asks for the questions (GET) and sends the answers (POST)."""
    if not is_ajax(request):
        return render(request, 'interviews/start_interview.html')
    if request.method == 'POST':
        try:
            return JsonResponse(submit_answer(request.session, request.POST, request.FILES))
        except AnswerError as e:
            return JsonResponse({'error': str(e)}, status=400)
    if not request.session.get('interview_plan') or 'interview_data' not in request.session:
        logger.warning("The interview page was opened without an interview")
        return JsonResponse({'error': 'No interview data or questions available'}, status=400)
    return JsonResponse(current_payload(request.session))


def feedback(request):
    feedback_data = request.session.get('feedback_data', [])
    if not feedback_data:
        return render(request, 'interviews/feedback.html', {'report': None})

    # The report is built once and kept in the session, so refreshing never calls Gemini again.
    # It is rebuilt only if the candidate went back and answered more questions.
    report = request.session.get('report')
    is_new = not report or report.get('answer_count') != len(feedback_data)
    if report:
        report.setdefault('length', plans.LENGTHS[plans.DEFAULT_LENGTH])     # built before lengths existed
    if is_new:
        report = scoring.build_report(feedback_data, request.session.get('interview_plan'))
        report['summary'] = scoring.simple_summary(report, feedback_data)
        report['length'] = length_label(request.session.get('interview_data', {}))
        section = cv_report.build_section(request.session.get('interview_plan'), feedback_data,
                                          request.session.get('interview_data', {}).get('cv_topics'))
        if section:
            report['cv'] = section
        request.session['report'] = report

    saved = bool(request.session.get('saved_interview_id'))
    if request.user.is_authenticated and (is_new or not saved):
        saved = save_interview(request, report, feedback_data)

    if is_new and report['verdict'] != 'not_enough':
        # Store what we have before the slow call: a refresh meanwhile shows the simple summary
        # instead of calling Gemini or saving the interview a second time.
        request.session.save()
        interview_data = request.session.get('interview_data', {})
        summary = generate_committee_summary(report, feedback_data, interview_data.get('job_role', ''),
                                             plans.LEVELS.get(interview_data.get('experience_level'), ''))
        if summary:
            report['summary'] = summary
            request.session['report'] = report
            if saved:
                save_interview(request, report, feedback_data)

    return render(request, 'interviews/feedback.html', {
        'report': report,
        'question_rounds': scoring.question_details(feedback_data),
        'saved': saved,
    })
