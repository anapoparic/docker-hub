from django.test import TestCase
from django.urls import reverse

from accounts.models import Role, User


class ForcePasswordChangeTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.superadmin = User.objects.create_user(
            username='admin',
            email='admin@localhost',
            password='Initial-pass-123',
            role=Role.SUPERADMIN,
            must_change_password=True,
            is_staff=True,
            is_superuser=True,
        )
        cls.regular_user = User.objects.create_user(
            username='ana',
            email='ana@example.com',
            password='Ana-pass-123',
        )

    def setUp(self):
        self.password_change_url = reverse('accounts:password_change')

    def change_password(self):
        return self.client.post(
            self.password_change_url,
            {
                'old_password': 'Initial-pass-123',
                'new_password1': 'Brand-new-pass-456',
                'new_password2': 'Brand-new-pass-456',
            },
        )

    def test_login_page_loads(self):
        response = self.client.get(reverse('accounts:login'))
        self.assertEqual(response.status_code, 200)

    def test_user_who_must_change_password_is_redirected(self):
        self.client.login(username='admin', password='Initial-pass-123')

        for url in (reverse('home'), '/admin/'):
            response = self.client.get(url)
            self.assertRedirects(response, self.password_change_url)

    def test_password_change_page_is_allowed(self):
        self.client.login(username='admin', password='Initial-pass-123')

        response = self.client.get(self.password_change_url)

        self.assertEqual(response.status_code, 200)

    def test_after_password_change_access_is_allowed(self):
        self.client.login(username='admin', password='Initial-pass-123')

        response = self.change_password()

        self.assertRedirects(response, reverse('home'))
        self.superadmin.refresh_from_db()
        self.assertFalse(self.superadmin.must_change_password)
        self.assertTrue(self.superadmin.check_password('Brand-new-pass-456'))
        # The user stays logged in and can open other pages now.
        self.assertEqual(self.client.get(reverse('home')).status_code, 200)

    def test_wrong_old_password_keeps_the_flag(self):
        self.client.login(username='admin', password='Initial-pass-123')

        response = self.client.post(
            self.password_change_url,
            {
                'old_password': 'wrong',
                'new_password1': 'Brand-new-pass-456',
                'new_password2': 'Brand-new-pass-456',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.superadmin.refresh_from_db()
        self.assertTrue(self.superadmin.must_change_password)

    def test_logout_is_allowed(self):
        self.client.login(username='admin', password='Initial-pass-123')

        response = self.client.post(reverse('accounts:logout'))

        self.assertRedirects(response, reverse('home'))

    def test_regular_user_is_not_redirected(self):
        self.client.login(username='ana', password='Ana-pass-123')

        response = self.client.get(reverse('home'))

        self.assertEqual(response.status_code, 200)

    def test_anonymous_user_is_not_redirected(self):
        response = self.client.get(reverse('home'))

        self.assertEqual(response.status_code, 200)
