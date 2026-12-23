import io
import json
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from PIL import Image

from mock.models import ContactMessage, InterviewSession, ProfilePhoto, UserProfile

from .support import (
    AJAX,
    STRONG_PASSWORD,
    make_user,
    setUpModule,  # noqa: F401  (blocks the real Gemini in this file)
)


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


def picture(size=(900, 600), kind='JPEG', **options):
    data = io.BytesIO()
    Image.new('RGB', size, 'red').save(data, kind, **options)
    return SimpleUploadedFile('me.jpg', data.getvalue(), content_type='image/jpeg')


class ProfilePhotoTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.client.force_login(self.user)

    def upload(self, file):
        return self.client.post('/profile/', {'profile_picture': file}, **AJAX)

    def test_photo_is_kept_small_in_the_database(self):
        exif = Image.Exif()
        exif[0x010F] = 'SecretCamera'
        url = self.upload(picture(exif=exif)).json()['profile_picture']
        self.assertContains(self.client.get('/profile/'), url)
        response = self.client.get(url)
        self.assertEqual(response['Content-Type'], 'image/webp')
        self.assertIn('private', response['Cache-Control'])
        saved = Image.open(io.BytesIO(response.content))
        self.assertEqual((saved.format, saved.size), ('WEBP', (400, 400)))
        self.assertNotIn(b'SecretCamera', response.content)
        self.assertEqual(self.upload(picture((50, 50), 'PNG')).status_code, 200)
        self.assertEqual(ProfilePhoto.objects.count(), 1)

    def test_bad_pictures_are_refused(self):
        good = picture().read()
        self.assertEqual(self.upload(SimpleUploadedFile('a.jpg', b'not a picture')).status_code, 400)
        self.assertEqual(self.upload(SimpleUploadedFile('a.jpg', good[:len(good) // 2])).status_code, 400)
        with patch('mock.accounts.photos.MAX_PICTURE_PIXELS', 1000):
            self.assertIn('too many pixels', self.upload(picture()).json()['error'])
        self.assertFalse(ProfilePhoto.objects.exists())

    def test_nobody_else_sees_the_photo(self):
        self.upload(picture())
        self.client.force_login(make_user('bob@example.com'))
        self.assertEqual(self.client.get('/profile/photo/').status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get('/profile/photo/').status_code, 302)


class DeleteAccountTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = make_user()
        self.other = make_user('bob@example.com')
        for user in (self.user, self.other):
            InterviewSession.objects.create(user=user, interview_type='technical', overall_score=80, average_score=80)
            ProfilePhoto.objects.create(user=user, image=b'x')
        self.client.force_login(self.user)

    def delete(self, **data):
        return self.client.post('/profile/delete/', data, **AJAX)

    def test_deletes_only_this_account_and_logs_out(self):
        ContactMessage.objects.create(name='A', email='a@example.com', topic='x', message='x', user=self.user)
        other_device = Client()
        other_device.force_login(self.user)
        self.assertEqual(self.delete(password=STRONG_PASSWORD).json()['redirect'], '/landing/')
        self.assertEqual(list(User.objects.all()), [self.other])
        for model in (UserProfile, InterviewSession, ProfilePhoto):
            self.assertEqual(model.objects.get().user, self.other)
        self.assertIsNone(ContactMessage.objects.get().user)
        self.assertContains(self.client.get('/landing/'), 'have been deleted')
        for client in (self.client, other_device):
            self.assertEqual(client.get('/profile/').status_code, 302)

    def test_needs_the_right_password(self):
        self.assertEqual(self.delete().status_code, 400)
        self.assertEqual(self.delete(password='wrong', confirm='DELETE').status_code, 400)
        for _ in range(10):
            last = self.delete(password='wrong')
        self.assertEqual(last.status_code, 429)
        self.assertEqual(self.delete(password=STRONG_PASSWORD).status_code, 429)
        self.assertEqual(User.objects.count(), 2)

    def test_google_account_types_delete(self):
        self.user.set_unusable_password()
        self.user.save()
        self.client.force_login(self.user)
        self.assertContains(self.client.get('/profile/'), 'Type DELETE to confirm')
        self.assertEqual(self.delete(confirm='yes').status_code, 400)
        self.assertEqual(self.delete(confirm='delete').status_code, 200)
        self.assertFalse(User.objects.filter(pk=self.user.pk).exists())

    def test_get_guests_admins_and_missing_csrf_are_refused(self):
        self.assertEqual(self.client.get('/profile/delete/').status_code, 405)
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.user)
        self.assertEqual(strict.post('/profile/delete/', {'password': STRONG_PASSWORD}).status_code, 403)
        User.objects.filter(pk=self.user.pk).update(is_staff=True)
        self.assertEqual(self.delete(password=STRONG_PASSWORD).status_code, 403)
        self.client.logout()
        self.assertEqual(self.delete(password=STRONG_PASSWORD).status_code, 302)
        self.assertEqual(User.objects.count(), 2)
