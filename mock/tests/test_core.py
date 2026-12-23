import logging
from unittest.mock import patch

from django.conf import settings
from django.test import Client, TestCase, override_settings

from mock.core import request_id


class HealthTests(TestCase):
    def test_ok_when_the_database_answers(self):
        response = self.client.get('/healthz/')
        self.assertEqual((response.status_code, response.json()), (200, {'status': 'ok'}))
        self.assertIn('no-store', response['Cache-Control'])

    def test_unavailable_without_the_database_and_without_details(self):
        with patch('mock.core.health.connection.cursor', side_effect=OSError('secret-host is down')), \
                self.assertLogs('mock', 'ERROR'):
            response = self.client.get('/healthz/')
        self.assertEqual((response.status_code, response.json()), (503, {'status': 'unavailable'}))

    @override_settings(SECURE_SSL_REDIRECT=True, SECURE_REDIRECT_EXEMPT=[r'^healthz/$'])
    def test_the_host_may_ask_without_https(self):
        self.assertEqual(self.client.get('/healthz/').status_code, 200)
        self.assertEqual(self.client.get('/faq/').status_code, 301)


class RequestIDTests(TestCase):
    def test_every_request_has_its_own_id(self):
        first, second = (self.client.get('/faq/', headers={'x-request-id': 'fake\nline'}) for _ in range(2))
        self.assertRegex(first['X-Request-ID'], r'^[0-9a-f]{12}$')
        self.assertNotEqual(first['X-Request-ID'], second['X-Request-ID'])

    def test_the_id_is_in_the_log_of_a_crash(self):
        """A crash must reach the console also when DEBUG is off, where Django itself would drop it."""
        self.assertIn('console', settings.LOGGING['loggers']['django']['handlers'])
        seen = []
        handler = logging.Handler()
        handler.addFilter(request_id.RequestIDFilter())
        handler.emit = lambda record: seen.append((record.request_id, record.exc_info[0]))
        logger = logging.getLogger('django.request')
        logger.addHandler(handler)
        self.addCleanup(logger.removeHandler, handler)
        with patch('mock.core.health.connection.cursor', return_value=None), patch('mock.core.health.logger.exception', side_effect=ZeroDivisionError):
            response = Client(raise_request_exception=False).get('/healthz/')
        self.assertEqual(response.status_code, 500)
        self.assertEqual(seen, [(response['X-Request-ID'], ZeroDivisionError)])


class SecurityHeaderTests(TestCase):
    def test_only_our_pages_may_use_camera_and_microphone(self):
        policy = self.client.get('/faq/')['Permissions-Policy']
        self.assertIn('camera=(self), microphone=(self)', policy)
        self.assertIn('geolocation=()', policy)


class PrivateLogTests(TestCase):
    def test_a_failed_login_does_not_log_the_email_address(self):
        with self.assertLogs('mock', 'WARNING') as logs:
            self.client.post('/login/', {'email': 'alice@example.com', 'password': 'wrong'})
        self.assertNotIn('alice', ''.join(logs.output))
