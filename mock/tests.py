import json
from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client, TestCase

from . import api
from .models import ContactMessage, InterviewSession, UsedQuestion, UserProfile
from .views import calculate_scores

AJAX = {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}
STRONG_PASSWORD = 'Str0ng!Passw0rd'


def make_user(email='alice@example.com', password=STRONG_PASSWORD):
    user = User.objects.create_user(username=email, email=email, password=password, first_name='Alice')
    UserProfile.objects.create(user=user, full_name='Alice Smith')
    return user


def fake_evaluation(score=80.0):
    return {'feedback': f'Feedback: Good answer. Score: {score}%.', 'score': score,
            'breakdown': {c: score / 10 for c in api.CRITERIA},
            'strengths': ['Clear structure'], 'improvements': ['Add metrics']}


class ScoringTests(TestCase):
    def test_intro_weighs_five_percent_and_questions_share_95(self):
        data = [{'score': 80.0}] + [{'score': 70.0}] * 10
        overall, average = calculate_scores(data)
        self.assertEqual(overall, 70.5)
        self.assertEqual(average, 70.9)

    def test_score_is_read_from_text_when_missing(self):
        data = [{'feedback': 'Feedback: ok. Score: 100%.'}, {'feedback': 'Feedback: ok. Score: 50%.'}]
        overall, _ = calculate_scores(data)
        self.assertEqual(overall, 52.5)

    def test_empty(self):
        self.assertEqual(calculate_scores([]), (0.0, 0.0))


class EvaluationParsingTests(TestCase):
    def test_json_is_parsed_and_clamped(self):
        raw = json.dumps({'feedback': 'Nice', 'score': 150, 'clarity': 12, 'relevance': 8, 'confidence': 7,
                          'conciseness': 6, 'problem_solving': 5, 'strengths': ['a'], 'improvements': ['b']})
        result = api.parse_evaluation(raw)
        self.assertEqual(result['score'], 100.0)
        self.assertEqual(result['breakdown']['clarity'], 10.0)
        self.assertTrue(result['feedback'].endswith('Score: 100.0%.'))
        self.assertEqual(result['strengths'], ['a'])

    def test_plain_text_fallback(self):
        result = api.parse_evaluation('Feedback: decent. Score: 63.5%')
        self.assertEqual(result['score'], 63.5)

    def test_no_score_defaults_to_50(self):
        self.assertEqual(api.parse_evaluation('no score here')['score'], 50.0)

    def test_coherent_check(self):
        self.assertTrue(api.is_incoherent('asdf'))
        self.assertTrue(api.is_incoherent('12345 67890 !!!! ####'))
        self.assertFalse(api.is_incoherent('I use select_related for foreign keys and prefetch_related.'))
        self.assertFalse(api.is_incoherent('Indexes speed up lookups.'))

    def test_incoherent_answers_skip_the_ai(self):
        with patch.object(api, '_get_client') as client:
            result = api.evaluate_response('Q?', 'asdf')
            client.assert_not_called()
        self.assertEqual(result['score'], 0.0)


DISTINCT_QUESTIONS = [
    'What is a REST API and when would you use it?',
    'Explain how database indexes speed up queries.',
    'Describe a time you resolved a conflict within your team.',
    'How would you design a URL shortener service?',
    'What happens when a Django view raises an unhandled exception?',
    'Tell me about a production outage you helped fix.',
    'How do you decide between SQL and NoSQL storage?',
    'Walk me through securing user passwords in a web app.',
    'How would you debug a memory leak in a Python worker?',
    'Which metrics would you monitor for a public API?',
]


def gemini_reply(questions):
    return MagicMock(text=json.dumps([{'style': 'technical', 'question': q} for q in questions]))


class QuestionGenerationTests(TestCase):
    def setUp(self):
        self.client_mock = MagicMock()
        patcher = patch.object(api, '_get_client', return_value=self.client_mock)
        patcher.start()
        self.addCleanup(patcher.stop)

    def generate(self, user=None):
        return api.generate_questions(10, 'Dev', 'Tech', 'Senior', 'Technical', 'APIs', user=user,
                                      company_name='Acme')

    def test_one_call_returns_all_questions_and_records_them(self):
        user = make_user()
        self.client_mock.models.generate_content.return_value = gemini_reply(DISTINCT_QUESTIONS)
        questions, error = self.generate(user)
        self.assertEqual(questions, DISTINCT_QUESTIONS)
        self.assertIsNone(error)
        self.assertEqual(self.client_mock.models.generate_content.call_count, 1)
        self.assertEqual(UsedQuestion.objects.filter(user=user).count(), 10)
        prompt = self.client_mock.models.generate_content.call_args.kwargs['contents']
        self.assertIn('Write 10 interview questions', prompt)
        self.assertIn('Target company: Acme', prompt)

    def test_rejected_questions_are_topped_up_with_a_second_call(self):
        user = make_user()
        UsedQuestion.objects.create(user=user, question=DISTINCT_QUESTIONS[0])
        first_batch = DISTINCT_QUESTIONS[:8] + [
            'Explain how database indexes speed up SQL queries.',    # near-duplicate of #2
            'word ' * 40,                                           # too long
        ]
        self.client_mock.models.generate_content.side_effect = [
            gemini_reply(first_batch),
            gemini_reply(DISTINCT_QUESTIONS[8:] + ['How would you roll out a risky database migration?']),
        ]
        questions, error = self.generate(user)
        self.assertEqual(len(questions), 10)
        self.assertIsNone(error)
        self.assertNotIn(DISTINCT_QUESTIONS[0], questions)  # already asked to this user
        self.assertEqual(self.client_mock.models.generate_content.call_count, 2)
        second_prompt = self.client_mock.models.generate_content.call_args.kwargs['contents']
        self.assertIn('Write 3 interview questions', second_prompt)
        self.assertIn('Do NOT repeat', second_prompt)
        self.assertIn(DISTINCT_QUESTIONS[0], second_prompt)  # recent history is listed

    def test_api_failure_returns_error_after_limited_retries(self):
        self.client_mock.models.generate_content.side_effect = RuntimeError('quota exceeded')
        questions, error = self.generate()
        self.assertEqual(questions, [])
        self.assertIn('quota exceeded', error)
        self.assertEqual(self.client_mock.models.generate_content.call_count, api.MAX_GENERATION_CALLS)

    def test_similarity_check(self):
        self.assertTrue(api._too_similar('What is a REST API?', ['What is a REST API ?']))
        self.assertFalse(api._too_similar('How do you test Django views?', ['What is a REST API?']))


class SignupLoginTests(TestCase):
    def setUp(self):
        cache.clear()

    @patch('mock.forms.dns.resolver.resolve')
    def test_ajax_signup_returns_json_errors(self, resolve):
        response = self.client.post('/signup/', {'full_name': 'Bob', 'email': 'bob@example.com',
                                                 'password': 'weak', 'agree_to_terms': 'on'}, **AJAX)
        self.assertEqual(response.status_code, 400)
        self.assertIn('password', response.json()['errors'])

    @patch('mock.forms.dns.resolver.resolve')
    def test_ajax_signup_creates_user_and_profile(self, resolve):
        response = self.client.post('/signup/', {'full_name': 'Bob Jones', 'email': 'bob@example.com',
                                                 'password': STRONG_PASSWORD, 'agree_to_terms': 'on'}, **AJAX)
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email='bob@example.com')
        self.assertEqual(user.userprofile.full_name, 'Bob Jones')
        self.assertNotEqual(user.password, STRONG_PASSWORD)  # stored hashed

    def test_login_error_does_not_reveal_whether_email_exists(self):
        make_user()
        unknown = self.client.post('/login/', {'email': 'nobody@example.com', 'password': 'x'}, **AJAX)
        wrong = self.client.post('/login/', {'email': 'alice@example.com', 'password': 'x'}, **AJAX)
        self.assertEqual(unknown.json(), wrong.json())

    def test_login_is_rate_limited(self):
        make_user()
        for _ in range(5):
            self.client.post('/login/', {'email': 'alice@example.com', 'password': 'bad'}, **AJAX)
        response = self.client.post('/login/', {'email': 'alice@example.com', 'password': STRONG_PASSWORD}, **AJAX)
        self.assertEqual(response.status_code, 429)

    def test_login_success(self):
        make_user()
        response = self.client.post('/login/', {'email': 'alice@example.com', 'password': STRONG_PASSWORD}, **AJAX)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])


class ProfileTests(TestCase):
    def setUp(self):
        self.user = make_user()

    def test_profile_requires_login(self):
        response = self.client.get('/profile/')
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login/', response['Location'])

    def test_profile_page_and_json(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get('/profile/').status_code, 200)
        data = self.client.get('/profile/', **AJAX).json()
        self.assertEqual(data['email'], 'alice@example.com')

    def test_profile_update_validates_and_saves(self):
        self.client.force_login(self.user)
        bad = self.client.post('/profile/', {'full_name': 'A', 'email': 'nope', 'experience': 'x'}, **AJAX)
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(set(bad.json()), {'full_name', 'email', 'experience'})

        good = self.client.post('/profile/', {'full_name': 'Alice Cooper', 'email': 'alice@example.com',
                                              'phone': '+1 555 123 4567', 'experience': '2-3',
                                              'profession': 'Engineer', 'bio': 'Hi'}, **AJAX)
        self.assertEqual(good.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.last_name, 'Cooper')
        self.assertEqual(self.user.userprofile.experience, '2-3')

    def test_settings_toggle(self):
        self.client.force_login(self.user)
        response = self.client.post('/profile/settings/', json.dumps({'dark-mode': True}),
                                    content_type='application/json', **AJAX)
        self.assertEqual(response.status_code, 200)
        self.user.userprofile.refresh_from_db()
        self.assertTrue(self.user.userprofile.dark_mode)


class ContactTests(TestCase):
    def test_contact_submission_requires_csrf_and_saves(self):
        client = Client(enforce_csrf_checks=True)
        payload = json.dumps({'name': 'A', 'email': 'a@example.com', 'topic': 'support',
                              'message': 'Hello', 'privacy': True})
        self.assertEqual(client.post('/contact/submit/', payload, content_type='application/json').status_code, 403)

        client.get('/contact/')  # sets the csrftoken cookie
        token = client.cookies['csrftoken'].value
        response = client.post('/contact/submit/', payload, content_type='application/json',
                               HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(ContactMessage.objects.count(), 1)


@patch('mock.views.evaluate_response', return_value=fake_evaluation())
@patch('mock.views.generate_questions',
       return_value=([f'Question number {n}?' for n in range(1, 11)], None))
class InterviewFlowTests(TestCase):

    def _setup(self):
        return self.client.post('/interview_form/', {
            'jobRole': 'Developer', 'industry': 'Tech', 'experienceLevel': 'Senior',
            'interviewType': 'Technical', 'specificSkills': 'Python', 'companyName': 'Acme',
            'difficultyLevel': 'Advanced'})

    def test_invalid_setup_is_rejected(self, get_question, evaluate):
        response = self.client.post('/interview_form/', {'jobRole': '', 'industry': 'Hacking'})
        self.assertEqual(response.status_code, 400)
        get_question.assert_not_called()

    def test_full_interview_is_saved_for_logged_in_user(self, get_question, evaluate):
        user = make_user()
        self.client.force_login(user)
        self.assertRedirects(self._setup(), '/interview_start/')
        get_question.assert_called_once()
        self.assertEqual(get_question.call_args.args[0], 10)
        self.assertEqual(get_question.call_args.kwargs['company_name'], 'Acme')

        first = self.client.get('/interview_start/', **AJAX).json()
        self.assertTrue(first['is_greeting'])
        for step in range(11):
            data = self.client.post('/interview_start/', {'textAnswer': 'I have done this many times.'},
                                    **AJAX).json()
            if step < 10:
                self.assertEqual(data['question'], f'Question number {step + 1}?')
            else:
                self.assertEqual(data['redirect'], '/feedback/')

        response = self.client.get('/feedback/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Overall Performance Score: 80.0%')
        self.client.get('/feedback/')  # refreshing must not save twice
        session = InterviewSession.objects.get(user=user)
        self.assertEqual(session.overall_score, 80.0)
        self.assertEqual(len(session.question_data), 11)

    def test_empty_manual_answer_is_rejected(self, get_question, evaluate):
        self._setup()
        response = self.client.post('/interview_start/', {'textAnswer': ''}, **AJAX)
        self.assertEqual(response.status_code, 400)


@patch('mock.views.evaluate_response', return_value=fake_evaluation())
@patch('mock.views.generate_questions', return_value=(['Only one question?'], 'Only 1 of 10'))
class PlaceholderTests(TestCase):
    def test_missing_questions_are_filled_with_placeholders(self, generate, evaluate):
        self.client.post('/interview_form/', {
            'jobRole': 'Developer', 'industry': 'Tech', 'experienceLevel': 'Senior',
            'interviewType': 'Technical'})
        questions = self.client.session['questions']
        self.assertEqual(len(questions), 10)
        self.assertEqual(questions[0], 'Only one question?')
        self.assertTrue(questions[1].startswith('Placeholder question 2'))
