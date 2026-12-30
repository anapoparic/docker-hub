import io
import json
import urllib.error
from unittest import mock

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Role, User
from repositories import registry
from repositories.models import Repository, Tag, Visibility

DIGEST = 'sha256:' + 'a' * 64


class EditDeleteTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ana = User.objects.create_user(username='ana', email='ana@example.com', password='x')
        cls.mika = User.objects.create_user(username='mika', email='mika@example.com', password='x')
        cls.admin = User.objects.create_user(
            username='boss', email='boss@example.com', password='x', role=Role.ADMIN
        )
        cls.repo = Repository.objects.create(owner=cls.ana, name='web', description='Old')
        cls.official = Repository.objects.create(name='nginx', is_official=True)


class RepositorySettingsTests(EditDeleteTestCase):
    def setUp(self):
        self.client.force_login(self.ana)
        self.url = self.repo.get_settings_url()

    def test_url(self):
        self.assertEqual(self.url, '/repositories/ana/web/settings/')
        self.assertEqual(self.official.get_settings_url(), '/repositories/_/nginx/settings/')

    def test_owner_sees_settings(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Old')
        self.assertContains(response, self.repo.get_delete_url())

    def test_logged_out_user_is_sent_to_login(self):
        self.client.logout()
        response = self.client.get(self.url)
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={self.url}")

    def test_other_user_and_admin_get_404(self):
        for someone in (self.mika, self.admin):
            self.client.force_login(someone)
            self.assertEqual(self.client.get(self.url).status_code, 404)
            response = self.client.post(self.url, {'description': 'Hacked', 'visibility': 'PUBLIC'})
            self.assertEqual(response.status_code, 404)
        self.repo.refresh_from_db()
        self.assertEqual(self.repo.description, 'Old')

    def test_404_page(self):
        self.client.force_login(self.mika)
        response = self.client.get(self.url)
        self.assertTemplateUsed(response, '404.html')
        self.assertContains(response, 'Page not found', status_code=404)

    def test_owner_changes_description_and_visibility(self):
        response = self.client.post(
            self.url, {'description': 'New', 'visibility': Visibility.PRIVATE}
        )
        self.assertRedirects(response, self.repo.get_absolute_url())
        self.repo.refresh_from_db()
        self.assertEqual(self.repo.description, 'New')
        self.assertEqual(self.repo.visibility, Visibility.PRIVATE)

    def test_name_and_owner_cannot_be_changed(self):
        self.client.post(
            self.url,
            {'description': 'New', 'visibility': 'PUBLIC', 'name': 'api', 'owner': self.mika.pk},
        )
        self.repo.refresh_from_db()
        self.assertEqual(self.repo.full_name(), 'ana/web')

    def test_change_is_logged(self):
        with self.assertLogs('repositories', level='INFO') as logs:
            self.client.post(self.url, {'description': 'New', 'visibility': 'PUBLIC'})
        self.assertIn('Repository ana/web updated', [r.getMessage() for r in logs.records])

    def test_saving_without_changes_is_not_logged(self):
        with self.assertNoLogs('repositories', level='INFO'):
            self.client.post(self.url, {'description': 'Old', 'visibility': 'PUBLIC'})

    def test_admin_changes_description_of_official_repository(self):
        self.client.force_login(self.admin)
        url = self.official.get_settings_url()
        response = self.client.get(url)
        self.assertNotContains(response, 'name="visibility"')
        self.client.post(url, {'description': 'Web server', 'visibility': 'PRIVATE'})
        self.official.refresh_from_db()
        self.assertEqual(self.official.description, 'Web server')
        self.assertEqual(self.official.visibility, Visibility.PUBLIC)

    def test_regular_user_gets_404_for_official_repository(self):
        self.assertEqual(self.client.get(self.official.get_settings_url()).status_code, 404)

    def test_settings_link_on_details_only_for_who_can_manage(self):
        detail = self.repo.get_absolute_url()
        self.assertContains(self.client.get(detail), self.url)
        for someone in (self.mika, self.admin):
            self.client.force_login(someone)
            self.assertNotContains(self.client.get(detail), self.url)
        self.assertContains(
            self.client.get(self.official.get_absolute_url()), self.official.get_settings_url()
        )


@mock.patch('repositories.views.registry.delete_images', return_value=1)
class RepositoryDeleteTests(EditDeleteTestCase):
    def setUp(self):
        self.client.force_login(self.ana)
        self.url = self.repo.get_delete_url()
        Tag.objects.create(repository=self.repo, name='v1', digest=DIGEST, pushed_at=timezone.now())

    def test_url(self, delete_images):
        self.assertEqual(self.url, '/repositories/ana/web/delete/')
        self.assertEqual(self.official.get_delete_url(), '/repositories/_/nginx/delete/')

    def test_page_asks_for_the_name(self, delete_images):
        response = self.client.get(self.url)
        self.assertContains(response, 'Type ana/web to confirm.')
        self.assertContains(response, '1 tag ')

    def test_wrong_name_keeps_the_repository(self, delete_images):
        response = self.client.post(self.url, {'full_name': 'web'})
        self.assertContains(response, "The name doesn&#x27;t match.")
        self.assertTrue(Repository.objects.filter(pk=self.repo.pk).exists())
        delete_images.assert_not_called()

    def test_owner_deletes_repository_with_tags_and_images(self, delete_images):
        response = self.client.post(self.url, {'full_name': 'ana/web'})
        self.assertRedirects(response, reverse('repositories:list'))
        self.assertFalse(Repository.objects.filter(pk=self.repo.pk).exists())
        self.assertFalse(Tag.objects.exists())
        delete_images.assert_called_once_with('ana/web', 'ana')

    def test_success_message(self, delete_images):
        response = self.client.post(self.url, {'full_name': 'ana/web'}, follow=True)
        self.assertContains(response, 'Repository ana/web was deleted.')

    def test_get_does_not_delete(self, delete_images):
        self.client.get(self.url)
        self.assertTrue(Repository.objects.filter(pk=self.repo.pk).exists())

    def test_other_user_and_admin_get_404(self, delete_images):
        for someone in (self.mika, self.admin):
            self.client.force_login(someone)
            response = self.client.post(self.url, {'full_name': 'ana/web'})
            self.assertEqual(response.status_code, 404)
        self.assertTrue(Repository.objects.filter(pk=self.repo.pk).exists())
        delete_images.assert_not_called()

    def test_registry_error_keeps_the_repository(self, delete_images):
        delete_images.side_effect = registry.RegistryUnavailable('connection refused')
        with self.assertLogs('repositories', level='ERROR'):
            response = self.client.post(self.url, {'full_name': 'ana/web'}, follow=True)
        self.assertRedirects(response, self.url)
        self.assertContains(response, "couldn&#x27;t be deleted from the registry")
        self.assertTrue(Repository.objects.filter(pk=self.repo.pk).exists())
        self.assertTrue(Tag.objects.exists())

    def test_deletion_is_logged(self, delete_images):
        with self.assertLogs('repositories', level='INFO') as logs:
            self.client.post(self.url, {'full_name': 'ana/web'})
        self.assertIn('Repository ana/web deleted', [r.getMessage() for r in logs.records])

    def test_admin_deletes_official_repository(self, delete_images):
        self.client.force_login(self.admin)
        response = self.client.post(self.official.get_delete_url(), {'full_name': 'nginx'})
        self.assertRedirects(response, reverse('repositories:official_list'))
        self.assertFalse(Repository.objects.filter(pk=self.official.pk).exists())
        delete_images.assert_called_once_with('nginx', 'boss')

    def test_regular_user_cannot_delete_official_repository(self, delete_images):
        response = self.client.post(self.official.get_delete_url(), {'full_name': 'nginx'})
        self.assertEqual(response.status_code, 404)
        self.assertTrue(Repository.objects.filter(pk=self.official.pk).exists())


def http_error(code):
    return urllib.error.HTTPError('url', code, 'error', {}, io.BytesIO(b''))


class FakeResponse(io.BytesIO):
    def __init__(self, body=b'', headers=None):
        super().__init__(body)
        self.headers = headers or {}


@override_settings(REGISTRY_URL='http://registry:5000')
@mock.patch('repositories.registry.issue_token', return_value='TOKEN')
class DeleteImagesTests(TestCase):
    def requests(self, urlopen):
        return [
            (call.args[0].get_method(), call.args[0].full_url)
            for call in urlopen.mock_calls
            if call.args
        ]

    def test_deletes_each_image_once(self, issue_token):
        tags = FakeResponse(
            json.dumps({'name': 'ana/web', 'tags': ['v1', 'latest', 'v2']}).encode()
        )
        digests = {'v1': 'sha256:1', 'latest': 'sha256:1', 'v2': 'sha256:2'}

        def urlopen(request, timeout):
            if request.get_method() == 'HEAD':
                tag = request.full_url.rsplit('/', 1)[1]
                return FakeResponse(headers={'Docker-Content-Digest': digests[tag]})
            if request.get_method() == 'DELETE':
                return FakeResponse()
            return tags

        with mock.patch('urllib.request.urlopen', side_effect=urlopen) as fake:
            self.assertEqual(registry.delete_images('ana/web', 'ana'), 2)

        deleted = sorted(url for method, url in self.requests(fake) if method == 'DELETE')
        self.assertEqual(
            deleted,
            [
                'http://registry:5000/v2/ana/web/manifests/sha256:1',
                'http://registry:5000/v2/ana/web/manifests/sha256:2',
            ],
        )
        request = fake.mock_calls[0].args[0]
        self.assertEqual(request.get_header('Authorization'), 'Bearer TOKEN')

    def test_token_allows_delete_only_for_this_repository(self, issue_token):
        with mock.patch('urllib.request.urlopen', side_effect=http_error(404)):
            registry.delete_images('ana/web', 'ana')
        issue_token.assert_called_once_with(
            'ana', [{'type': 'repository', 'name': 'ana/web', 'actions': ['pull', 'delete']}]
        )

    def test_repository_without_pushed_images(self, issue_token):
        with mock.patch('urllib.request.urlopen', side_effect=http_error(404)) as fake:
            self.assertEqual(registry.delete_images('ana/web', 'ana'), 0)
        self.assertEqual(fake.call_count, 1)

    def test_registry_down(self, issue_token):
        error = urllib.error.URLError('connection refused')
        with mock.patch('urllib.request.urlopen', side_effect=error):
            with self.assertRaises(registry.RegistryUnavailable):
                registry.delete_images('ana/web', 'ana')

    def test_registry_error(self, issue_token):
        with mock.patch('urllib.request.urlopen', side_effect=http_error(500)):
            with self.assertRaises(registry.RegistryUnavailable):
                registry.delete_images('ana/web', 'ana')

    @override_settings(REGISTRY_URL='')
    def test_without_registry_nothing_is_called(self, issue_token):
        with mock.patch('urllib.request.urlopen') as fake:
            self.assertEqual(registry.delete_images('ana/web', 'ana'), 0)
        fake.assert_not_called()
        issue_token.assert_not_called()
