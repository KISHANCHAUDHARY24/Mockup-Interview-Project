"""Shared by the test files: users, ready-made interviews and Gemini replies."""
import json
import unittest
from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User

from mock.ai import gemini
from mock.interviews import plans, scoring
from mock.models import UserProfile

AJAX = {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}
STRONG_PASSWORD = 'Str0ng!Passw0rd'


def setUpModule():
    """No test may reach the real Gemini API; tests that need a reply patch _get_client themselves."""
    guard = patch.object(gemini, 'get_client', side_effect=RuntimeError('Gemini is blocked in tests'))
    guard.start()
    unittest.addModuleCleanup(guard.stop)


def make_user(email='alice@example.com', password=STRONG_PASSWORD):
    user = User.objects.create_user(username=email, email=email, password=password, first_name='Alice')
    UserProfile.objects.create(user=user, full_name='Alice Smith')
    return user


def fake_evaluation(score=80.0):
    return {'feedback': f'Feedback: Good answer. Score: {score}%.', 'score': score,
            'breakdown': {c: score / 10 for c in scoring.CRITERIA},
            'strengths': ['Clear structure'], 'improvements': ['Add metrics']}


def fake_plan(interview_type='technical', level='senior', role='Developer', length='standard'):
    rounds, _ = plans.plan_rounds(interview_type, level, length=length)
    plan = []
    for r in rounds:
        if r.fixed:
            plan.append(plans.plan_item(r, plans.fixed_question(r, role), 1))
        else:
            plan.extend(plans.plan_item(r, f'{r.name} question {i}?', i) for i in range(1, r.count + 1))
    return plan


SETUP = {'jobRole': 'Developer', 'roleTrack': 'backend', 'industry': 'Tech', 'experienceLevel': 'senior',
         'interviewType': 'technical', 'specificSkills': 'Python', 'companyName': 'Acme',
         'difficultyLevel': 'Advanced', 'interviewer': 'aarav'}


def plan_reply(pairs):
    return MagicMock(text=json.dumps([{'round_key': k, 'question': q} for k, q in pairs]))


def gemini_evaluation(follow_up='', score=70):
    return MagicMock(text=json.dumps({
        'feedback': 'Solid answer.', 'score': score, **{c: 7 for c in scoring.CRITERIA},
        'strengths': ['Clear'], 'improvements': ['More depth'],
        'follow_up': follow_up, 'follow_up_reason': 'Probe the claim' if follow_up else ''}))


ANSWER = 'I would add an index on the short code column and cache popular links in Redis.'


def scripted_evaluation(follow_ups):
    """A fake evaluate_response that returns the given follow-ups in order (then none)."""
    queue = list(follow_ups)

    def fake(question, user_response, audio_file=None, context=None):
        result = fake_evaluation()
        result['follow_up'] = queue.pop(0) if queue else ''
        result['follow_up_reason'] = 'probe' if result['follow_up'] else ''
        return result
    return fake


def entry(round_key, score, follow_up=False, **extra):
    return {'question': f'{round_key}?', 'response': 'An answer', 'audio': None, 'feedback': 'Feedback: ok.',
            'round_key': round_key, 'round_name': round_key.title(), 'is_follow_up': follow_up,
            'follow_up_number': int(follow_up), 'score': score, 'graded': score is not None, **extra}
