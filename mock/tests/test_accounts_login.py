import re
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings

from mock.accounts import google_auth
from mock.models import UserProfile

from .support import (
    AJAX,
    STRONG_PASSWORD,
    make_user,
    setUpModule,  # noqa: F401  (blocks the real Gemini in this file)
)


class SignupLoginTests(TestCase):
    def setUp(self):
        cache.clear()

    @patch('mock.accounts.forms.dns.resolver.resolve')
    def test_ajax_signup_returns_json_errors(self, resolve):
        response = self.client.post('/signup/', {'full_name': 'Bob', 'email': 'bob@example.com',
                                                 'password': 'weak', 'agree_to_terms': 'on'}, **AJAX)
        self.assertEqual(response.status_code, 400)
        self.assertIn('password', response.json()['errors'])

    @patch('mock.accounts.forms.dns.resolver.resolve')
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


    def test_remember_me_sets_how_long_the_login_lasts(self):
        make_user()
        data = {'email': 'ALICE@example.com', 'password': STRONG_PASSWORD}   # upper case must not matter
        self.client.post('/login/', data, **AJAX)
        self.assertTrue(self.client.session.get_expire_at_browser_close())
        self.client.post('/logout/')
        self.client.post('/login/', {**data, 'remember_me': 'on'}, **AJAX)
        self.assertFalse(self.client.session.get_expire_at_browser_close())
        self.assertAlmostEqual(self.client.session.get_expiry_age(), 30 * 24 * 60 * 60, delta=60)

    def test_login_returns_to_the_requested_page_but_never_to_another_site(self):
        make_user()
        for wanted, target in (('/profile/', '/profile/'), ('https://evil.example/', '/landing/'),
                               ('//evil.example', '/landing/')):
            self.client.post('/logout/')
            response = self.client.post('/login/', {'email': 'alice@example.com', 'password': STRONG_PASSWORD,
                                                    'next': wanted}, **AJAX)
            self.assertEqual(response.json()['redirect'], target)

    def test_pages_have_the_new_controls(self):
        with override_settings(GOOGLE_CLIENT_ID='id', GOOGLE_CLIENT_SECRET='secret'):
            for url in ('/login/', '/signup/'):
                response = self.client.get(url)
                self.assertContains(response, 'Continue with Google')
                self.assertContains(response, 'aria-label="Show password"')
            self.assertContains(self.client.get('/login/'), '/forgot-password/')
        with override_settings(GOOGLE_CLIENT_ID='', GOOGLE_CLIENT_SECRET='', DEBUG=False):
            self.assertNotContains(self.client.get('/login/'), 'Continue with Google')


@override_settings(EMAIL_ENABLED=True)
class PasswordResetTests(TestCase):
    NEW_PASSWORD = 'N3w!Secret-Word'

    def setUp(self):
        cache.clear()
        self.user = make_user()

    def ask(self, email='alice@example.com'):
        return self.client.post('/forgot-password/', {'email': email})

    def open_link(self):
        link = re.search(r'http://testserver(/reset-password/\S+)', mail.outbox[-1].body).group(1)
        return link, self.client.get(link, follow=True)

    def save(self, page, password, repeat=None):
        return self.client.post(page.request['PATH_INFO'], {'new_password1': password,
                                                            'new_password2': repeat or password})

    def test_reset_changes_the_password_once(self):
        for _ in range(5):   # locked out; the reset must also end the lock
            self.client.post('/login/', {'email': 'alice@example.com', 'password': 'bad'}, **AJAX)
        self.user.userprofile.google_id = 'old-google'
        self.user.userprofile.save()
        self.assertRedirects(self.ask(), '/forgot-password/sent/')
        self.assertEqual(mail.outbox[0].to, ['alice@example.com'])
        link, page = self.open_link()
        self.assertContains(page, 'Choose a new password')
        self.assertRedirects(self.save(page, self.NEW_PASSWORD), '/login/')
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.NEW_PASSWORD))
        self.assertIsNone(UserProfile.objects.get(user=self.user).google_id)
        self.assertContains(self.client.get(link, follow=True), 'This link does not work')
        login = self.client.post('/login/', {'email': 'alice@example.com', 'password': self.NEW_PASSWORD}, **AJAX)
        self.assertEqual(login.status_code, 200)

    def test_weak_and_different_passwords_are_refused(self):
        self.ask()
        _, page = self.open_link()
        self.assertContains(self.save(page, 'nocapital1!'), 'uppercase letter')
        self.assertContains(self.save(page, self.NEW_PASSWORD, 'Different1!'), 'match')
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(STRONG_PASSWORD))

    def test_unknown_email_gets_the_same_answer_and_no_mail(self):
        self.assertRedirects(self.ask('nobody@example.com'), '/forgot-password/sent/')
        self.assertEqual(mail.outbox, [])

    def test_only_three_mails_per_address(self):
        for _ in range(5):
            self.assertRedirects(self.ask(), '/forgot-password/sent/')
        self.assertEqual(len(mail.outbox), 3)

    def test_google_user_without_a_password_can_set_one(self):
        self.user.set_unusable_password()
        self.user.save()
        self.ask()
        self.assertEqual(len(mail.outbox), 1)

    def test_says_so_when_email_is_not_configured(self):
        with override_settings(EMAIL_ENABLED=False), self.assertLogs('mock', 'ERROR'):
            self.assertContains(self.ask(), 'cannot send emails right now')
        self.assertEqual(mail.outbox, [])

    @override_settings(EMAIL_BACKEND='mock.core.email_backend.BrevoEmailBackend', BREVO_API_KEY='key',
                       DEFAULT_FROM_EMAIL='InterviewAI <me@example.com>')
    def test_brevo_backend_sends_the_mail_over_https(self):
        with patch('mock.core.email_backend.requests.post') as post:
            self.assertEqual(mail.send_mail('Hi', 'Body', None, ['alice@example.com']), 1)
        sent = post.call_args.kwargs
        self.assertEqual(sent['headers'], {'api-key': 'key'})
        self.assertEqual(sent['json'], {'sender': {'name': 'InterviewAI', 'email': 'me@example.com'},
                                        'to': [{'email': 'alice@example.com'}],
                                        'subject': 'Hi', 'textContent': 'Body'})


@override_settings(GOOGLE_CLIENT_ID='client-id', GOOGLE_CLIENT_SECRET='client-secret')
class GoogleLoginTests(TestCase):
    def setUp(self):
        cache.clear()

    def begin(self, url='/accounts/google/'):
        response = self.client.get(url)
        return {k: v[0] for k, v in parse_qs(urlparse(response['Location']).query).items()}

    def finish(self, email='gina@example.com', google_id='g-1', state=None, url='/accounts/google/', **claims):
        """Go through the whole sign-in; only Google's two network answers are faked."""
        sent = self.begin(url)
        claims = {'sub': google_id, 'email': email, 'email_verified': True, 'name': 'Gina Green',
                  'nonce': sent['nonce'], **claims}
        with patch.object(google_auth.requests, 'post') as self.token_call, \
                patch.object(google_auth.id_token, 'verify_oauth2_token', return_value=claims):
            self.token_call.return_value.json.return_value = {'id_token': 'token'}
            return self.client.get('/accounts/google/callback/', {'code': 'abc', 'state': state or sent['state']})

    def logged_in(self):
        return '_auth_user_id' in self.client.session

    def test_start_sends_the_user_to_google(self):
        response = self.client.get('/accounts/google/')
        self.assertTrue(response['Location'].startswith('https://accounts.google.com/'))
        sent = self.begin()
        self.assertEqual(sent['redirect_uri'], 'http://testserver/accounts/google/callback/')
        self.assertEqual(sent['code_challenge_method'], 'S256')
        self.assertNotIn('client-secret', response['Location'])

    def test_new_user_gets_an_account_and_comes_back_to_the_same_one(self):
        self.assertRedirects(self.finish(url='/accounts/google/?next=/profile/'), '/profile/')
        self.assertEqual(self.token_call.call_args.kwargs['data']['code'], 'abc')
        user = User.objects.get(email='gina@example.com')
        self.assertFalse(user.has_usable_password())
        self.assertEqual(user.userprofile.full_name, 'Gina Green')
        self.client.post('/logout/')
        self.finish(email='new-address@example.com')   # the Google ID decides, not the email
        self.assertEqual(self.client.session['_auth_user_id'], str(user.pk))
        self.assertEqual(User.objects.count(), 1)

    def test_existing_account_needs_its_password_once(self):
        user = make_user()
        self.assertRedirects(self.finish(email='Alice@example.com'), '/login/')
        self.assertFalse(self.logged_in())
        self.assertContains(self.client.get('/login/'), 'You already have an account')
        self.client.post('/login/', {'email': 'alice@example.com', 'password': 'wrong'}, **AJAX)
        self.assertIsNone(UserProfile.objects.get(user=user).google_id)
        self.client.post('/login/', {'email': 'alice@example.com', 'password': STRONG_PASSWORD}, **AJAX)
        self.assertEqual(UserProfile.objects.get(user=user).google_id, 'g-1')
        self.client.post('/logout/')
        self.assertRedirects(self.finish(email='alice@example.com'), '/landing/')
        self.assertEqual(self.client.session['_auth_user_id'], str(user.pk))

    def test_connecting_survives_an_old_session_of_a_deleted_user(self):
        old = make_user('old@example.com')
        self.client.force_login(old)
        old.delete()
        user = make_user()
        self.finish(email='alice@example.com')
        self.client.post('/login/', {'email': 'alice@example.com', 'password': STRONG_PASSWORD}, **AJAX)
        self.assertEqual(UserProfile.objects.get(user=user).google_id, 'g-1')

    def test_another_account_is_never_connected(self):
        make_user()
        other = make_user('bob@example.com')
        self.finish(email='alice@example.com')
        self.client.post('/login/', {'email': 'bob@example.com', 'password': STRONG_PASSWORD}, **AJAX)
        self.assertIsNone(UserProfile.objects.get(user=other).google_id)

    def test_untrusted_answers_are_refused(self):
        self.finish(state='forged')
        self.assertFalse(self.logged_in())
        for claims in ({'nonce': 'other'}, {'email_verified': False}):
            with self.assertLogs('mock', 'ERROR'):
                self.finish(**claims)
            self.assertFalse(self.logged_in())
        self.begin()
        self.client.get('/accounts/google/callback/', {'error': 'access_denied', 'state': self.client.session['google_flow']['state']})
        self.client.get('/accounts/google/callback/', {'code': 'abc'})   # no sign-in was started
        self.assertFalse(self.logged_in())
        self.assertEqual(User.objects.count(), 0)

    def test_disabled_user_cannot_log_in(self):
        self.finish()
        self.client.post('/logout/')
        User.objects.update(is_active=False)
        self.finish()
        self.assertFalse(self.logged_in())

    def test_without_keys_it_says_so(self):
        with override_settings(GOOGLE_CLIENT_ID=''):
            self.assertRedirects(self.client.get('/accounts/google/'), '/login/')
