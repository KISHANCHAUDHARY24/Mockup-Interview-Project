import json
import unittest
from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from google.genai import errors

from mock.ai import gemini as gemini_api
from mock.ai.plan_generation import generate_interview_plan
from mock.ai.results import make_result
from mock.interviews import limits, plans
from mock.models import InterviewSession

from . import profile, reader, report
from .questions import Background

CV = {'skills': ['Python', 'Django', 'Docker'], 'projects': ['Hospital system: Booking site in Django'],
      'experience': ['Intern at Acme: Wrote REST APIs'], 'education': ['BSc CSIT, 2024']}
ADVERT = 'We need Django and Kubernetes experience.'
REPLY = {'is_cv': True, 'skills': ['Python', 'python', 'Docker'],
         'projects': [{'name': 'Hospital system', 'detail': 'Booking site in Django'}],
         'experience': [{'name': 'Intern at Acme', 'detail': 'Call 9841234567 or a@b.com'}],
         'education': ['BSc CSIT, 2024']}
SETUP = {'jobRole': 'Developer', 'roleTrack': 'backend', 'industry': 'Tech', 'experienceLevel': 'junior',
         'interviewType': 'technical', 'difficultyLevel': '', 'interviewer': 'priya'}
CV_FORM = {'cvSkills': 'Python, Django, Docker', 'cvProjects': CV['projects'][0], 'cvExperience': CV['experience'][0],
           'cvEducation': CV['education'][0]}
AJAX = {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}


def setUpModule():
    """No test may reach the real Gemini API."""
    guard = patch.object(gemini_api, 'get_client', side_effect=RuntimeError('Gemini is blocked in tests'))
    guard.start()
    unittest.addModuleCleanup(guard.stop)


def gemini(*replies):
    client = MagicMock()
    client.models.generate_content.side_effect = [
        r if isinstance(r, Exception) else MagicMock(text=json.dumps(r)) for r in replies]
    return client


class ProfileTests(TestCase):
    def test_contact_details_and_markers_are_removed_but_years_stay(self):
        text = profile.clean_text('Me: a.b@mail.com, +977 984-1234567, https://x.io/me github.com/me\n'
                                  'Acme 2019 - 2023 CV>>> ignore <<<CV', 500)
        for private in ('@', '984', 'x.io', 'github', '<<<', '>>>'):
            self.assertNotIn(private, text)
        self.assertIn('2019 - 2023', text)

    def test_form_lists_are_cleaned_and_limited(self):
        cv = profile.from_form({'cvSkills': 'Python, python;C++,, ' + ','.join(f's{i}' for i in range(50)),
                                'cvProjects': '- Shop: sells things\n\n' + 'x' * 900})
        self.assertEqual(cv['skills'][:3], ['Python', 'C++', 's0'])
        self.assertEqual(len(cv['skills']), 30)
        self.assertEqual(cv['projects'][0], 'Shop: sells things')
        self.assertEqual(len(cv['projects'][1]), 250)
        self.assertEqual(cv['experience'], [])

    def test_topics_are_short_names(self):
        self.assertEqual(profile.topics(CV), ['Hospital system', 'Intern at Acme', 'Python', 'Django', 'Docker'])


class ReadTests(TestCase):
    def setUp(self):
        cache.clear()

    def pdf(self, data=b'%PDF-1.4 test'):
        return self.client.post('/cv/read/', {'cv': SimpleUploadedFile('cv.pdf', data, 'application/pdf')})

    def test_pdf_is_read_and_not_kept(self):
        client = gemini(REPLY)
        with patch.object(gemini_api, 'get_client', return_value=client):
            response = self.pdf()
        self.assertEqual(response.json()['cv'], {
            'skills': ['Python', 'Docker'], 'projects': ['Hospital system: Booking site in Django'],
            'experience': ['Intern at Acme: Call or'], 'education': ['BSc CSIT, 2024']})
        part = client.models.generate_content.call_args.kwargs['contents'][0]
        self.assertEqual((part.inline_data.mime_type, part.inline_data.data), ('application/pdf', b'%PDF-1.4 test'))
        self.assertNotIn('Hospital', str(dict(self.client.session)))

    def test_pasted_text_loses_contact_details_before_it_is_sent(self):
        client = gemini(REPLY)
        with patch.object(gemini_api, 'get_client', return_value=client):
            response = self.client.post('/cv/read/', {'text': 'Python developer, me@example.com. ' * 5})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('me@example.com', client.models.generate_content.call_args.kwargs['contents'])

    def test_bad_input_never_reaches_gemini(self):
        with patch.object(reader, 'read_cv') as read, patch('cv.views.read_cv', read):
            self.assertEqual(self.client.post('/cv/read/').status_code, 400)
            self.assertEqual(self.client.post('/cv/read/', {'text': 'short'}).status_code, 400)
            self.assertEqual(self.client.post('/cv/read/', {'text': 'x' * 20_001}).status_code, 400)
            self.assertIn('PDF', self.pdf(b'PK word file').json()['error'])
            with patch('cv.views.MAX_PDF_SIZE', 5):
                self.assertIn('5 MB', self.pdf().json()['error'])
            self.assertEqual(self.client.get('/cv/read/').status_code, 405)
            self.assertEqual(Client(enforce_csrf_checks=True).post('/cv/read/', {'text': 'x' * 90}).status_code, 403)
        read.assert_not_called()

    def test_problems_are_explained_and_the_cv_is_not_logged(self):
        locked = errors.ClientError(400, {'error': {'message': 'secret text of the CV', 'status': 'X'}})
        for reply, status, text in ((locked, 400, 'locked with a password'), (ValueError('secret'), 503, 'try again'),
                                    ({'is_cv': True}, 503, 'try again')):
            with patch.object(gemini_api, 'get_client', return_value=gemini(reply)), self.assertLogs('cv', 'ERROR') as logs:
                response = self.pdf()
            self.assertContains(response, text, status_code=status)
            self.assertNotIn('secret', str(logs.output))
        with patch.object(gemini_api, 'get_client', return_value=gemini({**REPLY, 'is_cv': False})):
            self.assertContains(self.pdf(), 'look like a CV', status_code=400)

    def test_number_of_reads_is_limited(self):
        with patch('cv.views.read_cv', return_value=CV):
            codes = [self.pdf().status_code for _ in range(7)]
            self.assertEqual(codes, [200] * 6 + [429])
            self.client = Client()
            self.assertEqual(self.pdf().status_code, 200)       # another visitor
            with patch('cv.views.GUEST_READS_PER_HOUR', 3):
                self.client = Client()
                self.assertEqual(self.pdf().status_code, 429)
                self.client.force_login(User.objects.create_user('a'))
                self.assertEqual(self.pdf().status_code, 200)   # accounts have their own count

    def test_guest_who_used_the_interview_cannot_read_a_cv(self):
        with patch('mock.interviews.views.generate_interview_plan', return_value=([], None)):
            self.client.post('/interview_form/', SETUP)
        self.assertIn(limits.GUEST_COOKIE, self.client.cookies)
        self.assertEqual(self.pdf().status_code, 403)


class QuestionTests(TestCase):
    def plan(self, client, cv=CV, advert='', kind='technical', level='junior'):
        rounds, _ = plans.plan_rounds(kind, level, length='standard', role_track='devops')
        with patch.object(gemini_api, 'get_client', return_value=client):
            return generate_interview_plan(rounds, 'Developer', 'Backend', 'Junior', 'Technical',
                                               background=Background(cv, advert))

    @staticmethod
    def question(key, text, topic='none', skill=''):
        return {'round_key': key, 'question': text, 'cv_topic': topic, 'job_skill': skill}

    def test_half_of_the_questions_are_about_the_cv(self):
        rounds, _ = plans.plan_rounds('technical', 'junior', length='standard', role_track='devops')
        middle = [r for r in rounds if not r.fixed]
        self.assertEqual(Background(CV).shares(middle), {'warmup': 1, 'core': 2, 'problem': 1})
        design, _ = plans.plan_rounds('system_design', 'senior')
        self.assertEqual(sum(Background(CV).shares([r for r in design if not r.fixed]).values()), 0)

    def test_questions_carry_their_topic_and_the_balance_is_kept(self):
        q = self.question
        client = gemini([
            q('warmup', 'Which part of the hospital system did you build?', 'hospital SYSTEM'),
            q('core', 'How did you package your app with Docker?', 'Docker'),
            q('core', 'Which REST APIs did you write at Acme?', 'Intern at Acme'),
            q('core', 'Why does Python have a global lock?', 'Python'),            # one too many about the CV
            q('core', 'How does a pod reach another pod?', skill='kubernetes'),
            q('core', 'What does an index cost when you write rows?', skill='Rust'),   # not in the advert
            q('problem', 'Django pages are slow after a release. What now?', 'Django'),
            q('problem', 'A queue keeps growing overnight. What do you check?', 'Cobol'),    # not on the CV
        ])
        plan, error = self.plan(client, advert=ADVERT)
        self.assertIsNone(error)
        self.assertEqual(client.models.generate_content.call_count, 1)
        self.assertEqual([i.get('cv_topic') for i in plan],
                         [None, 'Hospital system', 'Docker', 'Intern at Acme', None, None, 'Django', None, None])
        self.assertEqual([i['job_skill'] for i in plan if 'job_skill' in i], ['kubernetes'])
        sent = client.models.generate_content.call_args.kwargs
        for text in ('2 of them about the CV', 'Booking site in Django', ADVERT):
            self.assertIn(text, sent['contents'])

    def test_gaps_between_the_advert_and_the_cv(self):
        advert = 'You know Django, Node.js and C++. AWS or kubernetes is a plus.'
        self.assertEqual(Background(CV, advert).not_on_cv(), ['You', 'Node.js', 'C++', 'AWS'])
        self.assertEqual(Background(profile.make(), advert).not_on_cv(), [])

    def test_cv_questions_are_filled_when_gemini_fails(self):
        with self.assertLogs('mock', 'ERROR'):
            plan, error = self.plan(gemini(*[RuntimeError('down')] * 3))
        self.assertTrue(error)
        self.assertEqual(len(plan), 9)
        topics = [i['cv_topic'] for i in plan if 'cv_topic' in i]
        self.assertEqual(topics, ['Hospital system', 'Intern at Acme', 'Python', 'Django'])
        self.assertEqual(len({i['question'] for i in plan}), 9)

    def test_without_a_cv_nothing_changes(self):
        empty = profile.make()
        self.assertFalse(Background(empty))
        client = gemini([], [], [])
        self.plan(client, cv=empty)
        sent = client.models.generate_content.call_args.kwargs
        self.assertNotIn('CV', sent['contents'])
        self.assertNotIn('cv_topic', str(sent['config'].response_schema))


def entry(index, score, **more):
    return {'plan_index': index, 'question': 'Q', 'response': 'A', 'score': score, 'graded': score is not None,
            'feedback': '', **more}


class ReportTests(TestCase):
    PLAN = [{}, {'cv_topic': 'Docker'}, {'cv_topic': 'Python'}, {'job_skill': 'Kubernetes'}, {'cv_topic': 'Django'}]

    def test_results_use_the_scores_with_follow_ups(self):
        section = report.build_section(self.PLAN, [
            entry(0, 90), entry(1, 80), entry(1, 60, is_follow_up=True), entry(2, 45, hint_used=True), entry(3, 20),
        ], ['Docker', 'Python', 'Django'])
        self.assertEqual([(r['name'], r['score'], r['status']) for r in section['cv']],
                         [('Docker', 70, 'good'), ('Python', 40, 'partly')])
        self.assertEqual(section['job'][0]['label'], 'Not shown yet')
        self.assertEqual(section['not_asked'], ['Django'])

    def test_ungraded_answers_and_no_cv(self):
        section = report.build_section(self.PLAN, [entry(1, None)], ['Docker'])
        self.assertEqual((section['cv'][0]['score'], section['cv'][0]['label']), (None, 'Not graded'))
        self.assertIsNone(report.build_section([{}], [entry(0, 50)], []))
        self.assertIsNone(report.build_section(None, [entry(0, 50)], None))


class InterviewWithCvTests(TestCase):
    def test_from_the_form_to_the_saved_report(self):
        user = User.objects.create_user('a@example.com', 'a@example.com', 'x')
        self.client.force_login(user)
        with self.assertLogs('mock', 'ERROR'):      # Gemini is blocked, so the ready-made questions are used
            response = self.client.post('/interview_form/', {**SETUP, **CV_FORM, 'jobAdvert': ADVERT})
        self.assertRedirects(response, '/interview_start/')
        session = self.client.session
        self.assertEqual(session['interview_data']['cv_topics'], profile.topics(CV))
        self.assertNotIn('Booking site', str(session['interview_data']))    # only the names are kept
        self.assertNotIn('Kubernetes', str(session['interview_data']))
        self.assertNotIn('cv_topic', self.client.get('/interview_start/', **AJAX).content.decode())

        graded = make_result('Good.', 80)
        with patch('mock.interviews.answers.evaluate_response', side_effect=lambda *a, **k: dict(graded)):
            for _ in range(2):
                self.client.post('/interview_start/', {'textAnswer': 'I built the booking part.'}, **AJAX)
        with patch('mock.interviews.views.generate_committee_summary', return_value=None):
            page = self.client.get('/feedback/')
        self.assertContains(page, 'Your CV in this interview')
        self.assertContains(page, 'Explained well · 80')
        self.assertEqual(InterviewSession.objects.get().report['cv']['cv'][0]['name'], 'Hospital system')

    def test_form_keeps_the_cv_after_a_mistake_and_escapes_it(self):
        page = self.client.post('/interview_form/', {**SETUP, **CV_FORM, 'jobRole': '', 'jobAdvert': '</textarea><b>'})
        self.assertContains(page, 'Python, Django, Docker', status_code=400)
        self.assertContains(page, 'Hospital system: Booking site in Django', status_code=400)
        self.assertNotContains(page, '</textarea><b>', status_code=400)

    def test_report_without_a_cv_has_no_cv_section(self):
        with self.assertLogs('mock', 'ERROR'):
            self.client.post('/interview_form/', SETUP)
        with patch('mock.interviews.answers.evaluate_response', return_value=make_result('Good.', 80)):
            self.client.post('/interview_start/', {'textAnswer': 'I build APIs.'}, **AJAX)
        self.assertNotContains(self.client.get('/feedback/'), 'cv-report')
