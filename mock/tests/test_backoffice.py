from datetime import timedelta

from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Permission, User
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from mock.backoffice.dashboard import CHART_DAYS, build_dashboard
from mock.models import ContactMessage, InterviewSession

from .support import (
    AJAX,
    STRONG_PASSWORD,
    make_user,
    setUpModule,  # noqa: F401  (blocks the real Gemini in this file)
)

# These tests log in often; the normal password hashing is slow on purpose.
fast_passwords = override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])


def make_interview(user, **values):
    return InterviewSession.objects.create(user=user, **{
        'interview_type': 'Technical', 'job_role': 'Python Developer', 'overall_score': 80, 'average_score': 80,
        'feedback_text': 'My private answer <b>', **values})


@fast_passwords
class AdminLoginTests(TestCase):
    def setUp(self):
        cache.clear()
        self.admin = User.objects.create_superuser('boss@example.com', 'boss@example.com', STRONG_PASSWORD)

    def log_in(self, password, name='boss@example.com'):
        return self.client.post(reverse('admin:login'), {'username': name, 'password': password,
                                                       'next': reverse('admin:index')})

    def test_right_password_opens_the_dashboard(self):
        self.assertRedirects(self.log_in(STRONG_PASSWORD), reverse('admin:index'), fetch_redirect_response=False)

    def test_five_wrong_passwords_block_even_the_right_one(self):
        for _ in range(5):
            self.assertNotContains(self.log_in('wrong'), 'Too many')
        self.assertContains(self.log_in(STRONG_PASSWORD, 'BOSS@example.com '), 'Too many failed login attempts')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_the_count_is_shared_with_the_normal_login(self):
        for _ in range(5):
            self.client.post('/login/', {'email': 'boss@example.com', 'password': 'wrong'}, **AJAX)
        self.assertContains(self.log_in(STRONG_PASSWORD), 'Too many failed login attempts')

    def test_a_good_login_starts_the_count_again(self):
        for _ in range(4):
            self.log_in('wrong')
        self.log_in(STRONG_PASSWORD)
        self.client.logout()
        self.log_in('wrong')
        self.assertEqual(self.log_in(STRONG_PASSWORD).status_code, 302)

    def test_normal_users_stay_outside(self):
        make_user()
        self.assertContains(self.log_in(STRONG_PASSWORD, 'alice@example.com'), 'staff account')
        self.client.login(username='alice@example.com', password=STRONG_PASSWORD)
        self.assertEqual(self.client.get(reverse('admin:index')).status_code, 302)


@fast_passwords
class BackofficeTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('boss', 'boss@example.com', STRONG_PASSWORD)
        self.user = make_user()
        self.client.force_login(self.admin)

    def staff(self, *permissions):
        user = User.objects.create_user('helper', password=STRONG_PASSWORD, is_staff=True)
        user.user_permissions.set(Permission.objects.filter(codename__in=permissions))
        return user

    def test_dashboard_counts(self):
        make_interview(self.user, overall_score=60)
        make_interview(self.user, job_role=' python developer', overall_score=80)
        make_interview(self.user, job_role='Tester', overall_score=100)
        old = make_interview(self.user, overall_score=0)
        InterviewSession.objects.filter(pk=old.pk).update(date=timezone.now() - timedelta(days=60))
        ContactMessage.objects.create(name='A', email='a@example.com', topic='support', message='Hi')
        ContactMessage.objects.create(name='B', email='b@example.com', topic='support', message='Hi', status='answered')
        board = build_dashboard()
        self.assertEqual((board['users'], board['interviews'], board['average_score'], board['open_messages']), (2, 3, 80, 1))
        self.assertEqual([(r['name'], r['count'], r['width']) for r in board['roles']],
                         [('Python Developer', 2, 100), ('Tester', 1, 50)])
        days = board['charts'][0]['days']
        self.assertEqual((len(days), days[-1]['count'], days[-1]['height'], days[0]['count']), (CHART_DAYS, 3, 100, 0))

    def test_dashboard_page_with_and_without_data(self):
        self.assertContains(self.client.get(reverse('admin:index')), 'Nothing yet.')
        make_interview(self.user, job_role='<script>x</script>')
        page = self.client.get(reverse('admin:index'))
        self.assertContains(page, 'Interviews per day')
        self.assertContains(page, 'images/logo-warm.svg')
        self.assertNotContains(page, '<script>x', html=False)

    def test_staff_without_permission_see_no_numbers(self):
        self.client.force_login(self.staff('view_contactmessage'))
        self.assertNotContains(self.client.get(reverse('admin:index')), 'Interviews per day')

    def test_every_list_and_detail_page_opens(self):
        message = ContactMessage.objects.create(name='A', email='a@example.com', topic='support', message='Hi')
        rows = {'auth_user': self.user, 'mock_userprofile': self.user.userprofile,
                'mock_contactmessage': message, 'mock_interviewsession': make_interview(self.user)}
        for name, row in rows.items():
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(f'admin:{name}_changelist') + '?q=a').status_code, 200)
                self.assertEqual(self.client.get(reverse(f'admin:{name}_change', args=[row.pk])).status_code, 200)

    def test_answers_are_hidden_until_asked_for_and_that_is_recorded(self):
        url = reverse('admin:mock_interviewsession_change', args=[make_interview(self.user).pk])
        self.assertNotContains(self.client.get(url), 'My private answer')
        self.assertEqual(LogEntry.objects.count(), 0)
        self.assertContains(self.client.get(url + '?answers=1'), 'My private answer &lt;b&gt;')
        self.assertEqual(LogEntry.objects.get().user, self.admin)

    def test_only_superusers_can_open_answers(self):
        url = reverse('admin:mock_interviewsession_change', args=[make_interview(self.user).pk])
        self.client.force_login(self.staff('view_interviewsession'))
        page = self.client.get(url + '?answers=1')
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, 'My private answer')
        self.assertEqual(LogEntry.objects.count(), 0)

    def test_scores_cannot_be_changed(self):
        interview = make_interview(self.user)
        url = reverse('admin:mock_interviewsession_change', args=[interview.pk])
        self.assertEqual(self.client.post(url, {'overall_score': 1}).status_code, 403)
        interview.refresh_from_db()
        self.assertEqual(interview.overall_score, 80)

    def test_message_status_can_be_changed_but_not_the_text(self):
        message = ContactMessage.objects.create(name='A', email='a@example.com', topic='support', message='Hi')
        self.assertEqual(message.status, 'new')
        url = reverse('admin:mock_contactmessage_change', args=[message.pk])
        self.client.post(url, {'status': 'answered', 'message': 'changed'})
        message.refresh_from_db()
        self.assertEqual((message.status, message.message), ('answered', 'Hi'))

    def test_action_marks_messages_as_answered(self):
        message = ContactMessage.objects.create(name='A', email='a@example.com', topic='support', message='Hi')
        self.client.post(reverse('admin:mock_contactmessage_changelist'),
                         {'action': 'mark_answered', '_selected_action': [message.pk]})
        message.refresh_from_db()
        self.assertEqual(message.status, 'answered')

    def test_admin_can_block_and_delete_a_user(self):
        make_interview(self.user)
        visitor = self.client_class()
        visitor.force_login(self.user)
        self.assertEqual(visitor.get('/profile/').status_code, 200)
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        self.assertEqual(visitor.get('/profile/').status_code, 302)
        self.client.post(reverse('admin:auth_user_delete', args=[self.user.pk]), {'post': 'yes'})
        self.assertFalse(User.objects.filter(pk=self.user.pk).exists())
