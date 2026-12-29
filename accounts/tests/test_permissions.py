from django.http import HttpResponse
from django.test import TestCase, override_settings
from django.urls import path, reverse
from django.views import View

from accounts.models import Role, User
from accounts.permissions import (
    AdminRequiredMixin,
    RegularUserRequiredMixin,
    SuperAdminRequiredMixin,
)
from config.urls import urlpatterns as project_urlpatterns


class OkView(View):
    def get(self, request):
        return HttpResponse('ok')


class RegularUserView(RegularUserRequiredMixin, OkView):
    pass


class AdminView(AdminRequiredMixin, OkView):
    pass


class SuperAdminView(SuperAdminRequiredMixin, OkView):
    pass


# The project URLs plus three test pages, so login and base.html still work.
urlpatterns = project_urlpatterns + [
    path('test/regular-user/', RegularUserView.as_view(), name='test_regular_user'),
    path('test/admin/', AdminView.as_view(), name='test_admin'),
    path('test/superadmin/', SuperAdminView.as_view(), name='test_superadmin'),
]

# Expected status code for each page and role.
EXPECTED = {
    'test_regular_user': {'user': 200, 'admin': 403, 'superadmin': 403},
    'test_admin': {'user': 403, 'admin': 200, 'superadmin': 200},
    'test_superadmin': {'user': 403, 'admin': 403, 'superadmin': 200},
}


@override_settings(ROOT_URLCONF=__name__)
class RoleRequiredMixinTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.users = {
            'user': User.objects.create_user(username='ana', email='ana@example.com', password='x'),
            'admin': User.objects.create_user(
                username='boss', email='boss@example.com', password='x', role=Role.ADMIN
            ),
            'superadmin': User.objects.create_user(
                username='root', email='root@example.com', password='x', role=Role.SUPERADMIN
            ),
        }

    def test_anonymous_user_is_sent_to_login(self):
        for url_name in EXPECTED:
            with self.subTest(page=url_name):
                url = reverse(url_name)
                response = self.client.get(url)
                self.assertRedirects(response, f"{reverse('accounts:login')}?next={url}")

    def test_access_by_role(self):
        for url_name, expected in EXPECTED.items():
            for role, status in expected.items():
                with self.subTest(page=url_name, role=role):
                    self.client.force_login(self.users[role])
                    response = self.client.get(reverse(url_name))
                    self.assertEqual(response.status_code, status)

    def test_access_denied_page_is_shown(self):
        self.client.force_login(self.users['user'])

        response = self.client.get(reverse('test_admin'))

        self.assertTemplateUsed(response, '403.html')
        self.assertContains(response, 'Access denied', status_code=403)
