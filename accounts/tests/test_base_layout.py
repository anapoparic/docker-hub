import json
import tempfile
from pathlib import Path

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from repositories.models import Repository

BOOTSTRAP_CSS = 'vendor/bootstrap/bootstrap.min.css'
BOOTSTRAP_JS = 'vendor/bootstrap/bootstrap.bundle.min.js'


class BaseLayoutTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ana = User.objects.create_user(username='ana', email='ana@example.com', password='x')
        Repository.objects.create(owner=cls.ana, name='web')

    def test_every_page_loads_bootstrap(self):
        public_pages = [reverse('home'), reverse('accounts:login'), reverse('accounts:register')]
        user_pages = [
            reverse('accounts:password_change'),
            reverse('repositories:list'),
            reverse('repositories:create'),
            reverse('repositories:detail', args=['ana', 'web']),
        ]
        for url in public_pages:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, BOOTSTRAP_CSS)
                self.assertContains(response, BOOTSTRAP_JS)

        self.client.force_login(self.ana)
        for url in user_pages:
            with self.subTest(url=url):
                self.assertContains(self.client.get(url), BOOTSTRAP_CSS)

    def test_messages_are_bootstrap_alerts(self):
        self.client.force_login(self.ana)

        response = self.client.post(
            reverse('repositories:create'),
            {'name': 'api', 'description': '', 'visibility': 'PUBLIC'},
            follow=True,
        )

        self.assertContains(response, 'alert-success')
        self.assertContains(response, 'Repository ana/api was created.')

    def test_invalid_field_is_marked(self):
        response = self.client.post(
            reverse('accounts:register'),
            {'username': 'Ana!', 'email': 'x', 'password1': 'a', 'password2': 'b'},
        )

        self.assertContains(response, 'is-invalid')

    def test_wrong_login_is_shown_as_danger_alert(self):
        response = self.client.post(
            reverse('accounts:login'), {'username': 'ana', 'password': 'wrong'}
        )

        self.assertContains(response, 'alert-danger')
        self.assertContains(response, 'Please enter a correct username and password')
        self.assertNotContains(response, 'is-valid')


class CollectStaticTests(SimpleTestCase):
    def test_collectstatic_adds_content_hash_to_file_names(self):
        # Fails e.g. when a .map file referenced by Bootstrap is missing
        with tempfile.TemporaryDirectory() as static_root:
            storages = {
                'staticfiles': {
                    'BACKEND': 'django.contrib.staticfiles.storage.ManifestStaticFilesStorage'
                }
            }
            with override_settings(STATIC_ROOT=static_root, STORAGES=storages):
                call_command('collectstatic', interactive=False, verbosity=0)

            manifest = json.loads((Path(static_root) / 'staticfiles.json').read_text())
            for name in ('css/style.css', BOOTSTRAP_CSS, BOOTSTRAP_JS):
                with self.subTest(file=name):
                    hashed_name = manifest['paths'][name]
                    self.assertNotEqual(hashed_name, name)
                    self.assertTrue((Path(static_root) / hashed_name).exists())
