from django.test import TestCase
from django.urls import reverse

from accounts.models import Badge, Role, User


class RegistrationViewTests(TestCase):
    url = reverse('accounts:register')

    def valid_data(self, **overrides):
        data = {
            'username': 'ana',
            'email': 'ana@example.com',
            'password1': 'Strong-Pass-123',
            'password2': 'Strong-Pass-123',
        }
        data.update(overrides)
        return data

    def test_page_renders_form(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'accounts/register.html')

    def test_successful_registration_creates_user_and_logs_in(self):
        response = self.client.post(self.url, self.valid_data())
        self.assertRedirects(response, reverse('home'))
        user = User.objects.get(username='ana')
        self.assertTrue(user.check_password('Strong-Pass-123'))
        self.assertEqual(self.client.session['_auth_user_id'], str(user.pk))

    def test_new_user_is_regular_user_even_if_role_is_posted(self):
        self.client.post(self.url, self.valid_data(role=Role.ADMIN, badge=Badge.SPONSORED_OSS))
        user = User.objects.get(username='ana')
        self.assertEqual(user.role, Role.USER)
        self.assertEqual(user.badge, Badge.NONE)
        self.assertFalse(user.must_change_password)

    def test_duplicate_username_is_rejected(self):
        User.objects.create_user(username='ana', email='other@example.com', password='x')
        response = self.client.post(self.url, self.valid_data())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.count(), 1)

    def test_duplicate_email_is_rejected_case_insensitive(self):
        User.objects.create_user(username='other', email='ana@example.com', password='x')
        response = self.client.post(self.url, self.valid_data(email='ANA@Example.com'))
        self.assertContains(response, 'A user with that email already exists.')
        self.assertEqual(User.objects.count(), 1)

    def test_weak_password_is_rejected(self):
        response = self.client.post(
            self.url, self.valid_data(password1='12345678', password2='12345678')
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='ana').exists())

    def test_password_mismatch_is_rejected(self):
        response = self.client.post(self.url, self.valid_data(password2='Different-Pass-123'))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='ana').exists())

    def test_email_is_required(self):
        response = self.client.post(self.url, self.valid_data(email=''))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='ana').exists())

    def test_first_and_last_name_are_saved(self):
        response = self.client.post(self.url, self.valid_data(first_name='Ana', last_name='Anić'))
        self.assertRedirects(response, reverse('home'))
        user = User.objects.get(username='ana')
        self.assertEqual(user.first_name, 'Ana')
        self.assertEqual(user.last_name, 'Anić')

    def test_first_and_last_name_are_optional(self):
        response = self.client.post(self.url, self.valid_data(first_name='', last_name=''))
        self.assertRedirects(response, reverse('home'))
        user = User.objects.get(username='ana')
        self.assertEqual(user.first_name, '')
        self.assertEqual(user.last_name, '')

    def test_logged_in_user_is_redirected_home(self):
        user = User.objects.create_user(username='ana', email='ana@example.com', password='x')
        self.client.force_login(user)
        response = self.client.get(self.url)
        self.assertRedirects(response, reverse('home'))

    def test_email_is_saved_in_lowercase(self):
        self.client.post(self.url, self.valid_data(email='Ana@Example.COM'))
        user = User.objects.get(username='ana')
        self.assertEqual(user.email, 'ana@example.com')

    def test_duplicate_username_is_rejected_case_insensitive(self):
        User.objects.create_user(username='ana', email='other@example.com', password='x')
        response = self.client.post(self.url, self.valid_data(username='ANA'))
        self.assertContains(response, 'A user with that username already exists.')
        self.assertEqual(User.objects.count(), 1)

    def test_username_is_saved_in_lowercase(self):
        response = self.client.post(self.url, self.valid_data(username='AnaP'))
        self.assertRedirects(response, reverse('home'))
        self.assertTrue(User.objects.filter(username='anap').exists())

    def test_usernames_valid_in_docker_names_are_accepted(self):
        for i, username in enumerate(('ana.p', 'ana_p', 'ana-p', 'ana2')):
            with self.subTest(username=username):
                self.client.logout()
                self.client.post(
                    self.url, self.valid_data(username=username, email=f'user{i}@example.com')
                )
                self.assertTrue(User.objects.filter(username=username).exists())

    def test_usernames_invalid_in_docker_names_are_rejected(self):
        for username in ('ana@x', 'ana+1', 'ana p', 'ana_č', '-ana', 'ana-', 'ana..p'):
            with self.subTest(username=username):
                response = self.client.post(self.url, self.valid_data(username=username))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'Use lower case letters')
                self.assertFalse(User.objects.exists())
