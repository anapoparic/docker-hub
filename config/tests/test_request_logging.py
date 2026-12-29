import logging

from django.http import HttpResponse
from django.test import Client, TestCase, override_settings
from django.urls import path

from accounts.models import User
from config.urls import urlpatterns as project_urlpatterns


def broken_view(request):
    raise ValueError('Something broke')


urlpatterns = project_urlpatterns + [
    path('test/broken/', broken_view),
    path('test/ok/', lambda request: HttpResponse('ok')),
]


@override_settings(ROOT_URLCONF=__name__)
class RequestLoggingMiddlewareTests(TestCase):

    def get_logged(self, url, client=None):
        with self.assertLogs('config.middleware', level='INFO') as logs:
            (client or self.client).get(url)
        self.assertEqual(len(logs.records), 1)
        return logs.records[0]

    def test_successful_request_is_logged_as_info(self):
        record = self.get_logged('/test/ok/')

        self.assertEqual(record.levelno, logging.INFO)
        self.assertEqual(record.getMessage(), 'GET /test/ok/ 200')
        self.assertEqual(record.method, 'GET')
        self.assertEqual(record.path, '/test/ok/')
        self.assertEqual(record.status, 200)
        self.assertGreaterEqual(record.duration_ms, 0)
        self.assertEqual(record.user, '')

    def test_logged_in_user_is_logged(self):
        user = User.objects.create_user(username='ana', email='ana@example.com', password='x')
        self.client.force_login(user)

        self.assertEqual(self.get_logged('/test/ok/').user, 'ana')

    def test_client_errors_are_logged_as_warning(self):
        record = self.get_logged('/no-such-page/')

        self.assertEqual(record.levelno, logging.WARNING)
        self.assertEqual(record.status, 404)

    def test_server_errors_are_logged_as_error(self):
        # By default the test client re-raises the view's exception instead of returning a 500
        client = Client(raise_request_exception=False)

        record = self.get_logged('/test/broken/', client)

        self.assertEqual(record.levelno, logging.ERROR)
        self.assertEqual(record.status, 500)

    def test_query_string_is_not_logged(self):
        record = self.get_logged('/test/ok/?token=secret')

        self.assertEqual(record.path, '/test/ok/')
        self.assertNotIn('secret', record.getMessage())

    def test_client_address_from_nginx_is_logged(self):
        with self.assertLogs('config.middleware', level='INFO') as logs:
            self.client.get('/test/ok/', HTTP_X_REAL_IP='203.0.113.5')

        self.assertEqual(logs.records[0].ip, '203.0.113.5')
