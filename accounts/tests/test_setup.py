import pytest
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import User


class ProjectSetupTests(TestCase):

    def test_custom_user_model_is_used(self):
        self.assertIs(get_user_model(), User)

    def test_create_user(self):
        user = User.objects.create_user(username='ana', password='Ana123!')
        self.assertEqual(user.username, 'ana')
        self.assertTrue(user.check_password('Ana123!'))


@pytest.mark.integration
class HomePageTests(TestCase):

    def test_home_page_loads(self):
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'home.html')
