from django.test import TestCase
from django.urls import reverse

from accounts.models import User


class LoginLogoutTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.password = 'Ana-pass-123'
        cls.user = User.objects.create_user(
            username='ana', email='ana@example.com', password=cls.password
        )
        cls.inactive_user = User.objects.create_user(
            username='blocked', email='blocked@example.com', password=cls.password, is_active=False
        )

    def setUp(self):
        self.login_url = reverse('accounts:login')
        self.logout_url = reverse('accounts:logout')

    def login(self, username, password, **extra):
        return self.client.post(
            self.login_url, {'username': username, 'password': password}, **extra
        )

    def assert_logged_in_as(self, user):
        self.assertEqual(self.client.session.get('_auth_user_id'), str(user.pk))

    def assert_not_logged_in(self):
        self.assertNotIn('_auth_user_id', self.client.session)

    # Login

    def test_login_page_renders_form_with_sign_up_link(self):
        response = self.client.get(self.login_url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'registration/login.html')
        self.assertContains(response, reverse('accounts:register'))

    def test_successful_login_redirects_home(self):
        response = self.login('ana', self.password)

        self.assertRedirects(response, reverse('home'))
        self.assert_logged_in_as(self.user)

    def test_login_ignores_username_letter_case(self):
        for username in ('Ana', 'ANA', 'aNa'):
            with self.subTest(username=username):
                self.client.logout()

                response = self.login(username, self.password)

                self.assertRedirects(response, reverse('home'))
                self.assert_logged_in_as(self.user)

    def test_login_with_two_users_differing_only_in_case(self):
        # Registration blocks this, but e.g. renaming a user in /admin/ does not.
        upper_user = User.objects.create_user(
            username='Ana', email='ana2@example.com', password='Other-pass-456'
        )

        response = self.login('Ana', 'Other-pass-456')
        self.assertRedirects(response, reverse('home'))
        self.assert_logged_in_as(upper_user)

        self.client.logout()
        response = self.login('ana', self.password)
        self.assertRedirects(response, reverse('home'))
        self.assert_logged_in_as(self.user)

        self.client.logout()
        response = self.login('ANA', self.password)
        self.assertEqual(response.status_code, 200)
        self.assert_not_logged_in()

    def test_wrong_password_is_rejected(self):
        response = self.login('ana', 'Wrong-pass-123')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Please enter a correct username and password')
        self.assert_not_logged_in()

    def test_unknown_user_is_rejected(self):
        response = self.login('nobody', self.password)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Please enter a correct username and password')
        self.assert_not_logged_in()

    def test_inactive_user_cannot_log_in(self):
        response = self.login('blocked', self.password)

        self.assertEqual(response.status_code, 200)
        self.assert_not_logged_in()

    def test_login_redirects_to_next(self):
        next_url = reverse('accounts:password_change')

        response = self.client.post(
            f'{self.login_url}?next={next_url}',
            {'username': 'ana', 'password': self.password, 'next': next_url},
        )

        self.assertRedirects(response, next_url)

    def test_login_ignores_next_to_other_site(self):
        response = self.client.post(
            self.login_url,
            {'username': 'ana', 'password': self.password, 'next': 'https://evil.example.com/'},
        )

        self.assertRedirects(response, reverse('home'))

    def test_logged_in_user_is_redirected_away_from_login_page(self):
        self.client.force_login(self.user)

        response = self.client.get(self.login_url)

        self.assertRedirects(response, reverse('home'))

    def test_anonymous_user_is_sent_to_login_from_protected_page(self):
        protected_url = reverse('accounts:password_change')

        response = self.client.get(protected_url)

        self.assertRedirects(response, f'{self.login_url}?next={protected_url}')

    # Logout

    def test_logout_logs_user_out_and_redirects_home(self):
        self.client.force_login(self.user)

        response = self.client.post(self.logout_url)

        self.assertRedirects(response, reverse('home'))
        self.assert_not_logged_in()

    def test_logout_with_get_is_not_allowed(self):
        self.client.force_login(self.user)

        response = self.client.get(self.logout_url)

        self.assertEqual(response.status_code, 405)
        self.assert_logged_in_as(self.user)

    def test_header_shows_log_out_only_when_logged_in(self):
        response = self.client.get(reverse('home'))
        self.assertContains(response, 'Log in')
        self.assertNotContains(response, 'Log out')

        self.client.force_login(self.user)
        response = self.client.get(reverse('home'))
        self.assertContains(response, 'Log out')
        self.assertContains(response, 'ana')
