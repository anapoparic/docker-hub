from django.test import TestCase
from django.urls import reverse

from accounts.models import Badge, Role, User


class AdminRegistrationTests(TestCase):
    list_url = reverse('accounts:admin_list')
    create_url = reverse('accounts:admin_create')

    @classmethod
    def setUpTestData(cls):
        cls.superadmin = User.objects.create_user(
            username='root', email='root@example.com', password='x', role=Role.SUPERADMIN
        )
        cls.admin = User.objects.create_user(
            username='boss', email='boss@example.com', password='x', role=Role.ADMIN
        )
        cls.user = User.objects.create_user(username='ana', email='ana@example.com', password='x')

    def setUp(self):
        self.client.force_login(self.superadmin)

    def valid_data(self, **overrides):
        data = {
            'username': 'mika',
            'email': 'mika@example.com',
            'password1': 'Temp-Pass-123',
            'password2': 'Temp-Pass-123',
        }
        data.update(overrides)
        return data

    # Access

    def test_logged_out_user_is_sent_to_login(self):
        self.client.logout()
        for url in (self.list_url, self.create_url):
            response = self.client.get(url)
            self.assertRedirects(response, f"{reverse('accounts:login')}?next={url}")

    def test_admin_and_regular_user_get_403(self):
        for someone in (self.admin, self.user):
            self.client.force_login(someone)
            self.assertEqual(self.client.get(self.list_url).status_code, 403)
            self.assertEqual(self.client.get(self.create_url).status_code, 403)
            self.assertEqual(self.client.post(self.create_url, self.valid_data()).status_code, 403)
        self.assertFalse(User.objects.filter(username='mika').exists())

    def test_superadmin_who_must_change_password_is_sent_to_password_change(self):
        self.superadmin.must_change_password = True
        self.superadmin.save()
        response = self.client.get(self.create_url)
        self.assertRedirects(response, reverse('accounts:password_change'))

    # Adding

    def test_superadmin_adds_admin_with_temporary_password(self):
        response = self.client.post(self.create_url, self.valid_data())
        self.assertRedirects(response, self.list_url)
        admin = User.objects.get(username='mika')
        self.assertEqual(admin.role, Role.ADMIN)
        self.assertTrue(admin.must_change_password)
        self.assertTrue(admin.check_password('Temp-Pass-123'))

    def test_superadmin_stays_logged_in_as_themselves(self):
        self.client.post(self.create_url, self.valid_data())
        self.assertEqual(self.client.session['_auth_user_id'], str(self.superadmin.pk))

    def test_posted_role_and_badge_are_ignored(self):
        self.client.post(
            self.create_url,
            self.valid_data(role=Role.SUPERADMIN, badge=Badge.VERIFIED_PUBLISHER),
        )
        admin = User.objects.get(username='mika')
        self.assertEqual(admin.role, Role.ADMIN)
        self.assertEqual(admin.badge, Badge.NONE)

    def test_duplicate_username_and_email_are_rejected(self):
        response = self.client.post(
            self.create_url, self.valid_data(username='ANA', email='BOSS@example.com')
        )
        self.assertContains(response, 'A user with that username already exists.')
        self.assertContains(response, 'A user with that email already exists.')
        self.assertEqual(User.objects.count(), 3)

    def test_weak_password_is_rejected(self):
        response = self.client.post(
            self.create_url, self.valid_data(password1='12345678', password2='12345678')
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='mika').exists())

    def test_success_message_is_shown(self):
        response = self.client.post(self.create_url, self.valid_data(), follow=True)
        self.assertContains(response, 'Administrator mika was added.')

    def test_adding_admin_is_logged(self):
        with self.assertLogs('accounts', level='INFO') as logs:
            self.client.post(self.create_url, self.valid_data())
        self.assertIn('Admin mika added by root', [r.getMessage() for r in logs.records])

    # New admin

    def test_new_admin_must_change_password_after_login(self):
        self.client.post(self.create_url, self.valid_data())
        self.client.logout()
        self.client.post(
            reverse('accounts:login'), {'username': 'mika', 'password': 'Temp-Pass-123'}
        )
        response = self.client.get(reverse('home'))
        self.assertRedirects(response, reverse('accounts:password_change'))

    # List and menu

    def test_list_shows_only_admins(self):
        User.objects.create_user(
            username='mika', email='mika@example.com', password='x', role=Role.ADMIN
        )
        response = self.client.get(self.list_url)
        self.assertEqual([admin.username for admin in response.context['admins']], ['boss', 'mika'])
        self.assertNotContains(response, 'ana@example.com')

    def test_list_marks_admins_with_temporary_password(self):
        self.client.post(self.create_url, self.valid_data())
        response = self.client.get(self.list_url)
        self.assertContains(response, 'Temporary password')

    def test_menu_link_is_shown_only_to_superadmin(self):
        self.assertContains(self.client.get(reverse('home')), self.list_url)
        for someone in (self.admin, self.user):
            self.client.force_login(someone)
            self.assertNotContains(self.client.get(reverse('home')), self.list_url)
        self.client.logout()
        self.assertNotContains(self.client.get(reverse('home')), self.list_url)
