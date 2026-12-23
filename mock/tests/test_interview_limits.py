from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone

from mock.interviews import limits
from mock.models import InterviewSession, UserProfile

from .support import (
    AJAX,
    SETUP,
    STRONG_PASSWORD,
    fake_evaluation,
    fake_plan,
    make_user,
    setUpModule,  # noqa: F401  (blocks the real Gemini in this file)
)


@patch('mock.interviews.answers.evaluate_response', side_effect=lambda *a, **k: fake_evaluation())
@patch('mock.interviews.views.generate_interview_plan', side_effect=lambda *a, **k: (fake_plan(), None))
class InterviewLimitTests(TestCase):
    """One interview without an account, then unlimited, or DAILY_INTERVIEW_LIMIT a day."""
    def start(self):
        return self.client.post('/interview_form/', SETUP)

    def answer(self):
        return self.client.post('/interview_start/', {'textAnswer': 'I build Django APIs.'}, **AJAX)

    def test_guest_gets_one_interview(self, generate, evaluate):
        self.assertRedirects(self.start(), '/interview_start/')
        self.answer()
        plan = self.client.session['interview_plan']
        blocked = self.start()
        self.assertEqual(blocked.status_code, 403)
        self.assertContains(blocked, '/signup/?next=/interview_form/', status_code=403)
        self.assertEqual(generate.call_count, 1)
        # The first interview is untouched and can go on.
        self.assertEqual(self.client.session['interview_plan'], plan)
        self.assertEqual(len(self.client.session['feedback_data']), 1)
        page = self.client.get('/interview_form/')
        self.assertTemplateUsed(page, 'interviews/interview_limit.html')
        self.assertContains(page, 'Continue your interview')
        self.assertEqual(self.client.get('/interview_start/', **AJAX).json()['current'], 2)

    def test_mistake_in_the_form_does_not_use_up_the_interview(self, generate, evaluate):
        self.assertEqual(self.client.post('/interview_form/', {**SETUP, 'jobRole': ''}).status_code, 400)
        self.assertRedirects(self.start(), '/interview_start/')

    def test_a_changed_cookie_is_ignored(self, generate, evaluate):
        self.client.cookies[limits.GUEST_COOKIE] = 'made-up'
        self.assertRedirects(self.start(), '/interview_start/')

    def test_account_has_no_limit_for_now(self, generate, evaluate):
        self.start()        # as a guest first
        self.client.force_login(make_user())
        for _ in range(5):
            self.assertRedirects(self.start(), '/interview_start/')
        self.assertEqual(generate.call_count, 6)

    @override_settings(DAILY_INTERVIEW_LIMIT=3)
    def test_daily_limit_when_switched_on(self, generate, evaluate):
        user = make_user()
        self.client.force_login(user)
        for _ in range(3):
            self.assertRedirects(self.start(), '/interview_start/')
        self.assertContains(self.start(), 'started 3 interviews today', status_code=403)
        self.assertTemplateUsed(self.client.get('/interview_form/'), 'interviews/interview_limit.html')
        self.assertEqual(generate.call_count, 3)
        self.assertFalse(limits.count_interview(user))
        yesterday = timezone.localdate() - timedelta(days=1)
        UserProfile.objects.filter(user=user).update(interview_day=yesterday)
        self.assertRedirects(self.start(), '/interview_start/')
        self.assertEqual(UserProfile.objects.get(user=user).interview_count, 1)
        # Another account has its own count.
        self.client.force_login(make_user('bob@example.com'))
        self.assertRedirects(self.start(), '/interview_start/')

    @override_settings(DAILY_INTERVIEW_LIMIT=1)
    def test_account_without_a_profile_is_counted(self, generate, evaluate):
        user = User.objects.create_user('admin', password=STRONG_PASSWORD)
        self.assertTrue(limits.count_interview(user))
        self.assertFalse(limits.count_interview(user))

    def test_guest_report_is_saved_once_at_login(self, generate, evaluate):
        user = make_user()
        self.start()
        self.answer()
        with patch('mock.interviews.views.generate_committee_summary', return_value=None):
            self.assertContains(self.client.get('/feedback/'), '/signup/?next=/feedback/')
            self.assertFalse(InterviewSession.objects.exists())
            data = self.client.post('/login/?next=/feedback/', {'email': user.email, 'password': STRONG_PASSWORD,
                                                                'next': '/feedback/'}, **AJAX).json()
            self.assertEqual(data['redirect'], '/feedback/')
            self.assertEqual(InterviewSession.objects.get().user, user)
            self.client.get('/feedback/')
        self.assertEqual(InterviewSession.objects.count(), 1)

    @patch('mock.accounts.forms.dns.resolver.resolve', return_value=True)
    def test_signup_keeps_the_page_to_return_to(self, resolve, generate, evaluate):
        form = {'full_name': 'Alice Smith', 'email': 'new@example.com', 'password': STRONG_PASSWORD,
                'agree_to_terms': 'on', 'next': '/feedback/'}
        response = self.client.post('/signup/', form, **AJAX)
        self.assertEqual(response.json()['redirect'], '/login/?next=%2Ffeedback%2F')
        other = self.client.post('/signup/', {**form, 'email': 'b@example.com', 'next': 'https://evil.example/'}, **AJAX)
        self.assertEqual(other.json()['redirect'], '/login/')
