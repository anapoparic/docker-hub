from django.test import TestCase
from django.urls import reverse

from accounts.models import User


class AccountEventLoggingTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username='ana', email='ana@example.com', password='Ana-pass-123'
        )

    def messages(self, logs):
        return [record.getMessage() for record in logs.records]

    def test_successful_login_is_logged(self):
        with self.assertLogs('accounts', level='INFO') as logs:
            self.client.post(
                reverse('accounts:login'), {'username': 'ana', 'password': 'Ana-pass-123'}
            )

        self.assertIn('User ana logged in', self.messages(logs))

    def test_failed_login_is_logged_without_the_password(self):
        with self.assertLogs('accounts', level='WARNING') as logs:
            self.client.post(
                reverse('accounts:login'), {'username': 'ana', 'password': 'Wrong-pass-123'}
            )

        self.assertIn('Failed login for ana', self.messages(logs))
        for record in logs.records:
            self.assertNotIn('Wrong-pass-123', str(vars(record)))

    def test_logout_is_logged(self):
        self.client.force_login(self.user)

        with self.assertLogs('accounts', level='INFO') as logs:
            self.client.post(reverse('accounts:logout'))

        self.assertIn('User ana logged out', self.messages(logs))

    def test_sign_up_is_logged(self):
        with self.assertLogs('accounts', level='INFO') as logs:
            self.client.post(
                reverse('accounts:register'),
                {
                    'username': 'mika',
                    'email': 'mika@example.com',
                    'password1': 'Strong-Pass-123',
                    'password2': 'Strong-Pass-123',
                },
            )

        self.assertIn('User mika signed up', self.messages(logs))

    def test_password_change_is_logged(self):
        self.client.force_login(self.user)

        with self.assertLogs('accounts', level='INFO') as logs:
            self.client.post(
                reverse('accounts:password_change'),
                {
                    'old_password': 'Ana-pass-123',
                    'new_password1': 'Brand-new-pass-456',
                    'new_password2': 'Brand-new-pass-456',
                },
            )

        self.assertIn('User ana changed their password', self.messages(logs))
