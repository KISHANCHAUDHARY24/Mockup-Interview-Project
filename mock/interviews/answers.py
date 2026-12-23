"""Takes one answer: checks it, grades it, adds it to the session and says what comes next."""
import logging

from mock.ai.code_review import grade_code, read_test_results
from mock.ai.evaluation import evaluate_response
from mock.ai.results import no_answer_result, ungraded_result
from mock.ai.text import MAX_CODE_LENGTH
from mock.coding import problems
from mock.interviews import plans
from mock.interviews.questions import (
    active_follow_up,
    coding_problem,
    current_payload,
    follow_up_payload,
    is_stale,
    question_payload,
    thread_for,
)

logger = logging.getLogger(__name__)


class AnswerError(ValueError):
    """The answer can't be accepted. The message is shown to the candidate."""


def submit_answer(session, post, files):
    """Grade the answer to the current question. Returns the JSON of the next question."""
    plan = session.get('interview_plan')
    if not plan:
        raise AnswerError('No interview in progress. Please set up a new interview.')
    index = session.get('current_question_index', 0)
    follow_up = active_follow_up(session, index)
    if index >= len(plan) or is_stale(post, index, follow_up['number'] if follow_up else 0):
        return current_payload(session)

    item = plan[index]
    problem = None if follow_up else coding_problem(item)
    text, audio, language = _read_code(post, problem) if problem else _read_words(post, files)
    timer_ran_out = post.get('isTimerTriggered', 'false').lower() == 'true'
    if not timer_ran_out and not text and not audio:
        raise AnswerError('Please provide an answer')

    question = follow_up['question'] if follow_up else item['question']
    context = _grading_context(session, item, index, follow_up)
    if problem:
        result = grade_code(question, text, language, problem,
                            read_test_results(post.get('testResults'), problem), context)
        answered = not problems.is_unchanged(problem, language, text)
    else:
        result = _grade_words(question, text, audio, context)
        answered = bool(text or audio)

    next_question = result.pop('follow_up', '')
    next_reason = result.pop('follow_up_reason', '')
    entry = {
        'question': question,
        'round_key': item['round_key'],
        'round_name': item['round_name'],
        'plan_index': index,
        'is_follow_up': bool(follow_up),
        'follow_up_number': follow_up['number'] if follow_up else 0,
        'response': text,
        'audio': audio.name if audio else None,
        'answered': answered,
        **result,
    }
    if follow_up:
        entry['parent_question'] = item['question']
        entry['follow_up_reason'] = follow_up.get('reason', '')
    elif str(index) in session.get('hints', {}):
        entry['hint_used'] = True
    session['feedback_data'] = [*session.get('feedback_data', []), entry]

    if next_question and context['allow_follow_up']:
        return _ask_follow_up(session, plan, index, entry['follow_up_number'] + 1, next_question, next_reason)
    return _next_question(session, plan, index + 1)


def _read_words(post, files):
    return post.get('textAnswer', '').strip(), files.get('audioAnswer'), None


def _read_code(post, problem):
    """In code, spaces and line breaks matter."""
    code = post.get('code', '').replace('\r\n', '\n').replace('\0', '').rstrip()
    language = post.get('language')
    if language not in problem.languages:
        raise AnswerError('Please choose one of the languages of this task.')
    if len(code) > MAX_CODE_LENGTH:
        raise AnswerError(f'Your code is too long (max {MAX_CODE_LENGTH:,} characters).')
    return code, None, language


def _grading_context(session, item, index, follow_up):
    """What the grader should know besides the question and the answer (see evaluate_response)."""
    interview = session.get('interview_data', {})
    level = interview.get('experience_level', '')
    return {
        'job_role': interview.get('job_role', ''),
        'level': plans.LEVELS.get(level, ''),
        'level_expectation': plans.LEVEL_EXPECTATIONS.get(level, ''),
        'difficulty': item.get('difficulty', ''),
        'check_star': item['round_key'] in plans.STAR_ROUNDS,
        'round_name': item['round_name'],
        'round_purpose': plans.ROUND_PURPOSES.get(item['round_key'], ''),
        'competencies': item.get('competencies', []),
        'allow_follow_up': plans.follow_up_allowed(item['round_key'], follow_up['number'] if follow_up else 0,
                                                   session.get('follow_up_total', 0), interview.get('length')),
        'thread': thread_for(session.get('feedback_data', []), index),
    }


def _grade_words(question, text, audio, context):
    if not text and not audio:
        return no_answer_result('Feedback: No response provided. Please provide an answer next time.',
                                'Answer every question before the timer runs out.', context)
    try:
        return evaluate_response(question, text, audio, context=context)
    except Exception:
        logger.exception("An answer could not be graded")
        return ungraded_result()


def _ask_follow_up(session, plan, index, number, question, reason):
    session['follow_up'] = {'question': question, 'parent_index': index, 'number': number, 'reason': reason}
    session['follow_up_total'] = session.get('follow_up_total', 0) + 1
    return follow_up_payload(plan, session['follow_up'], session.get('interviewer'), session['feedback_data'])


def _next_question(session, plan, index):
    session.pop('follow_up', None)
    session['current_question_index'] = index
    if index < len(plan):
        return question_payload(plan, index, session.get('interviewer'))
    return {'redirect': '/feedback/'}
