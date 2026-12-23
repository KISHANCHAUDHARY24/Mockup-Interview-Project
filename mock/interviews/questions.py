"""What the interview page gets for each question. The running interview is kept in the session."""
import time

from mock.ai.text import MAX_CODE_LENGTH
from mock.coding import problems
from mock.interviews import plans, scoring

INTERVIEW_SESSION_KEYS = (
    'interview_plan', 'interviewer', 'follow_up', 'follow_up_total', 'questions', 'current_question_index',
    'hints', 'feedback_data', 'interview_data', 'report', 'saved_interview_id',
)


def length_label(interview_data):
    return plans.LENGTHS.get(interview_data.get('length'), plans.LENGTHS[plans.DEFAULT_LENGTH])


def _greeting_word():
    hour = time.localtime().tm_hour
    if 5 <= hour < 12:
        return "Good morning"
    if 12 <= hour < 17:
        return "Good afternoon"
    return "Good evening"


def _round_names(plan):
    names = []
    for item in plan:
        if not names or names[-1] != item['round_name']:
            names.append(item['round_name'])
    return names


def coding_problem(item):
    """The problem of a coding question, or None for every other question."""
    return problems.PROBLEMS.get((item.get('coding') or {}).get('problem'))


def question_payload(plan, index, interviewer):
    """JSON for the question at `index`: the text plus round and progress information."""
    item = plan[index]
    names = _round_names(plan)
    text = item['question']
    if index == 0:
        name = plans.interviewer_info(interviewer)['name']
        text = f"{_greeting_word()}! I'm {name}, and I'll be your interviewer today. {text}"
    payload = {
        'question': text,
        'current': index + 1,
        'total': len(plan),
        'round_key': item['round_key'],
        'round_name': item['round_name'],
        'round_number': names.index(item['round_name']) + 1,
        'total_rounds': len(names),
        'round_names': names,
        'question_in_round': item['index_in_round'],
        'round_size': item['round_size'],
        'time_limit': item['time_limit'],
        'is_greeting': index == 0,
        'question_type': 'main',
        'follow_up_number': 0,
        'interviewer': plans.interviewer_info(interviewer),
        'hint_allowed': plans.hint_allowed(item['round_key']),
        'hint_penalty': scoring.HINT_PENALTY,
        'hint': '',
    }
    problem = coding_problem(item)
    if problem:
        payload['coding'] = {**problems.public_problem(problem, item['coding'].get('track')),
                             'draft': item['coding'].get('draft', ''), 'max_length': MAX_CODE_LENGTH}
    return payload


def follow_up_payload(plan, follow_up, interviewer, feedback_data=()):
    """JSON for an active follow-up: same round and progress as its main question. After a coding
    question it is a normal question to answer in words, shown together with the submitted code."""
    payload = question_payload(plan, follow_up['parent_index'], interviewer)
    parent = plan[follow_up['parent_index']]
    problem = coding_problem(parent)
    if payload.pop('coding', None):
        payload['submitted_code'] = next((e['response'] for e in feedback_data
                                          if e.get('plan_index') == follow_up['parent_index']), '')
    payload.update({
        'question': follow_up['question'],
        'is_greeting': False,
        'question_type': 'follow_up',
        'follow_up_number': follow_up['number'],
        'parent_question': f'Coding exercise "{problem.title}"' if problem else parent['question'],
        'hint_allowed': False,
        'time_limit': plans.follow_up_time_limit(parent['time_limit']),
    })
    return payload


def thread_for(feedback_data, plan_index):
    """Earlier question/answer pairs for one main question (the main answer and its follow-ups)."""
    return [{'question': e['question'], 'answer': e.get('transcript') or e.get('response', ''),
             'is_code': bool(e.get('coding'))}
            for e in feedback_data if e.get('plan_index') == plan_index]


def active_follow_up(session, index):
    follow_up = session.get('follow_up')
    return follow_up if follow_up and follow_up.get('parent_index') == index else None


def current_payload(session):
    """JSON for whatever the candidate should answer now, or a redirect when the interview is over."""
    plan = session['interview_plan']
    index = session.get('current_question_index', 0)
    if index >= len(plan):
        return {'redirect': '/feedback/'}
    interviewer = session.get('interviewer')
    follow_up = active_follow_up(session, index)
    if follow_up:   # e.g. the page was reloaded
        return follow_up_payload(plan, follow_up, interviewer, session.get('feedback_data', []))
    payload = question_payload(plan, index, interviewer)
    payload['hint'] = session.get('hints', {}).get(str(index), '')
    if index == 0:      # shown on the setup check before the interview
        interview_data = session.get('interview_data', {})
        payload['note'] = interview_data.get('plan_note', '')
        payload['interview_type'] = interview_data.get('interview_type_label', '')
        payload['length'] = length_label(interview_data)
        payload['has_coding'] = any(item.get('coding') for item in plan)
        payload['max_minutes'] = plans.max_minutes(item['time_limit'] for item in plan)
    return payload


def is_stale(post, index, follow_up_number):
    """True when the answer belongs to another question than the current one: the page is sending an
    answer again because the reply to its first try got lost."""
    sent = (post.get('questionNumber'), post.get('followUpNumber'))
    return None not in sent and sent != (str(index + 1), str(follow_up_number))
