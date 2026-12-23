import json
import re
from pathlib import Path
from unittest.mock import patch

from django.contrib.staticfiles import finders
from django.core import mail
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from mock.models import ContactMessage

from .support import setUpModule  # noqa: F401  (blocks the real Gemini in this file)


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


class PublicPageTests(TestCase):
    """The public pages work and only say things that are true."""
    PAGES = ('landing', 'guide', 'about', 'pricing', 'faq', 'contact', 'blog', 'privacy', 'terms',
             'login', 'signup', 'password_reset', 'interview_form')
    ACCOUNT_PAGES = ('login', 'signup', 'password_reset')      # these have no menu

    def pages(self):
        return {name: self.client.get(reverse(name)).content.decode() for name in self.PAGES}

    def test_every_page_can_show_the_shared_popup(self):
        for name, html in self.pages().items():
            with self.subTest(page=name):
                self.assertEqual((html.count('id="popups"'), html.count('site/popup.js')), (1, 1))

    def test_a_server_message_is_shown_as_a_popup(self):
        self.client.post(reverse('login'), {'email': 'nobody@example.com', 'password': 'wrong-pass-1'})
        html = self.client.get(reverse('google_login'), follow=True).content.decode()   # Google is not set up here
        self.assertIn('<div class="popup error" role="alert"><p>Google sign-in is not set up yet.', html)

    def test_every_page_has_the_shared_menu_footer_and_colours(self):
        for name, html in self.pages().items():
            with self.subTest(page=name):
                self.assertTrue(html.lstrip().lower().startswith('<!doctype html>'))
                self.assertIn('site/theme.css', html)
                self.assertEqual(html.count('<h1'), 1)
                if name in self.ACCOUNT_PAGES:
                    self.assertNotIn('class="navbar"', html)
                    self.assertIn('class="auth-back"', html)
                    self.assertIn('class="auth-legal"', html)
                    continue
                self.assertIn('class="navbar"', html)
                if name != 'interview_form':
                    self.assertIn('class="footer"', html)

    def test_every_picture_and_file_exists(self):
        for name, html in self.pages().items():
            for path in re.findall(r'(?:src|href)="/static/([^"?]+)', html):
                with self.subTest(page=name, file=path):
                    self.assertIsNotNone(finders.find(path))

    def test_no_team_members_or_invented_claims(self):
        for name, html in self.pages().items():
            for text in ('Keshav', 'Aashish', 'Bohara', 'Kishan', 'premium', 'money-back', '@interviewai.com',
                         'href="#"', '50000'):
                with self.subTest(page=name, text=text):
                    self.assertNotIn(text, html)

    def test_about_describes_the_company(self):
        self.assertContains(self.client.get(reverse('about')), 'About Sutradhar')

    def test_old_testimonials_link_goes_home(self):
        self.assertRedirects(self.client.get('/testimonials/'), '/landing/')

    @override_settings(DEBUG=False)
    def test_unknown_page_shows_our_own_message(self):
        response = self.client.get('/no-such-page/')
        self.assertContains(response, "We can't find this page", status_code=404)

    def test_menu_links_sit_between_the_logo_and_the_buttons(self):
        for name, html in self.pages().items():
            if name in self.ACCOUNT_PAGES:
                continue
            with self.subTest(page=name):
                self.assertLess(html.index('class="logo"'), html.index('class="nav_contents"'))
                self.assertLess(html.index('class="nav_contents"'), html.index('class="nav-actions"'))

    def test_report_graph_is_in_the_top_row(self):
        html = Path('mock/templates/interviews/feedback.html').read_text(encoding='utf-8')
        for part in ('id="score-text"', 'id="verdict-badge"', 'id="radarChart"'):
            self.assertLess(html.index(part), html.index('id="round-scores"'))

    def test_interview_page_can_ask_before_leaving(self):
        html = self.client.get('/interview_start/', follow=True).content.decode()
        if 'id="end-dialog"' not in html:       # without an interview the page sends you to the setup form
            html = Path('mock/templates/interviews/start_interview.html').read_text(encoding='utf-8')
        self.assertIn('data-home-url=', html)
        self.assertIn('Continue interview</button>', html)


@override_settings(EMAIL_ENABLED=True, CONTACT_EMAIL='owner@example.com')
class ContactAlertTests(TestCase):
    def send(self, **changes):
        data = {'name': 'Bob', 'email': 'bob@example.com', 'topic': 'support', 'message': 'It is <b>broken</b> & slow',
                'privacy': True, **changes}
        return self.client.post('/contact/submit/', json.dumps(data), content_type='application/json')

    def test_owner_gets_an_email_and_can_reply(self):
        self.assertEqual(self.send(name='Bob\nBcc: x@example.com').status_code, 201)
        sent = mail.outbox[0]
        self.assertEqual((sent.to, sent.reply_to), (['owner@example.com'], ['bob@example.com']))
        self.assertIn('It is <b>broken</b> & slow', sent.body)
        self.assertNotIn('\n', sent.subject)

    def test_message_is_saved_when_the_email_fails(self):
        with patch('mock.pages.contact.EmailMessage.send', side_effect=OSError('down')), self.assertLogs('mock', 'ERROR'):
            self.assertEqual(self.send().status_code, 201)
        with override_settings(EMAIL_ENABLED=False), self.assertLogs('mock', 'WARNING'):
            self.assertEqual(self.send().status_code, 201)
        self.assertEqual(ContactMessage.objects.count(), 2)
        self.assertEqual(mail.outbox, [])

    def test_spam_does_not_use_up_the_emails(self):
        with patch('mock.pages.contact.CONTACT_ALERTS_PER_HOUR', 2), self.assertLogs('mock', 'WARNING'):
            for _ in range(4):
                self.send()
        self.assertEqual((len(mail.outbox), ContactMessage.objects.count()), (2, 4))

    @override_settings(EMAIL_BACKEND='mock.core.email_backend.BrevoEmailBackend', BREVO_API_KEY='key')
    def test_brevo_gets_the_reply_address(self):
        with patch('mock.core.email_backend.requests.post') as post:
            self.send()
        self.assertEqual(post.call_args.kwargs['json']['replyTo'], {'email': 'bob@example.com'})
