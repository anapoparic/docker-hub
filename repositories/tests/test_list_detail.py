from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import Role, User
from repositories.models import Repository, Visibility


class RepositoryListViewTests(TestCase):
    url = reverse('repositories:list')

    @classmethod
    def setUpTestData(cls):
        cls.ana = User.objects.create_user(username='ana', email='ana@example.com', password='x')
        cls.mika = User.objects.create_user(username='mika', email='mika@example.com', password='x')

    def test_anonymous_user_is_sent_to_login(self):
        response = self.client.get(self.url)
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={self.url}")

    def test_shows_only_own_repositories(self):
        Repository.objects.create(owner=self.ana, name='web')
        Repository.objects.create(owner=self.ana, name='api', visibility=Visibility.PRIVATE)
        Repository.objects.create(owner=self.mika, name='mika-app')
        self.client.force_login(self.ana)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'repositories/repository_list.html')
        names = [repo.full_name() for repo in response.context['repositories']]
        self.assertCountEqual(names, ['ana/web', 'ana/api'])
        self.assertNotContains(response, 'mika-app')

    def test_most_recently_updated_repository_is_first(self):
        old = Repository.objects.create(owner=self.ana, name='old')
        Repository.objects.create(owner=self.ana, name='new')
        old.description = 'Updated'
        old.save()
        self.client.force_login(self.ana)

        response = self.client.get(self.url)

        names = [repo.name for repo in response.context['repositories']]
        self.assertEqual(names, ['old', 'new'])

    def test_links_to_repository_details(self):
        Repository.objects.create(owner=self.ana, name='web')
        self.client.force_login(self.ana)
        response = self.client.get(self.url)
        self.assertContains(response, reverse('repositories:detail', args=['ana', 'web']))

    def test_empty_list_shows_message(self):
        self.client.force_login(self.ana)
        response = self.client.get(self.url)
        self.assertContains(response, "You don't have any repositories yet.")

    def test_admin_gets_403(self):
        admin = User.objects.create_user(
            username='boss', email='boss@example.com', password='x', role=Role.ADMIN
        )
        self.client.force_login(admin)
        self.assertEqual(self.client.get(self.url).status_code, 403)


class RepositoryDetailViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ana = User.objects.create_user(username='ana', email='ana@example.com', password='x')
        cls.mika = User.objects.create_user(username='mika', email='mika@example.com', password='x')
        cls.public = Repository.objects.create(owner=cls.ana, name='web', description='My web app')
        cls.private = Repository.objects.create(
            owner=cls.ana, name='secret', visibility=Visibility.PRIVATE
        )

    def detail_url(self, username, name):
        return reverse('repositories:detail', args=[username, name])

    def test_owner_sees_public_repository_details(self):
        self.client.force_login(self.ana)

        response = self.client.get(self.detail_url('ana', 'web'))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'repositories/repository_detail.html')
        self.assertEqual(response.context['repository'], self.public)
        self.assertContains(response, 'ana/web')
        self.assertContains(response, 'My web app')

    def test_owner_sees_private_repository_details(self):
        self.client.force_login(self.ana)
        response = self.client.get(self.detail_url('ana', 'secret'))
        self.assertEqual(response.status_code, 200)

    def test_other_user_sees_public_repository(self):
        self.client.force_login(self.mika)
        response = self.client.get(self.detail_url('ana', 'web'))
        self.assertEqual(response.status_code, 200)

    def test_anonymous_user_sees_public_repository(self):
        response = self.client.get(self.detail_url('ana', 'web'))
        self.assertEqual(response.status_code, 200)

    def test_other_user_gets_404_for_private_repository(self):
        self.client.force_login(self.mika)
        response = self.client.get(self.detail_url('ana', 'secret'))
        self.assertEqual(response.status_code, 404)

    def test_anonymous_user_gets_404_for_private_repository(self):
        response = self.client.get(self.detail_url('ana', 'secret'))
        self.assertEqual(response.status_code, 404)

    def test_unknown_repository_returns_404(self):
        response = self.client.get(self.detail_url('ana', 'nope'))
        self.assertEqual(response.status_code, 404)

    def test_repository_of_another_owner_is_not_found_under_wrong_username(self):
        self.client.force_login(self.mika)
        response = self.client.get(self.detail_url('mika', 'web'))
        self.assertEqual(response.status_code, 404)

    def test_official_repository_is_not_shown_here(self):
        Repository.objects.create(name='nginx', is_official=True)
        response = self.client.get(self.detail_url('_', 'nginx'))
        self.assertEqual(response.status_code, 404)

    def test_get_absolute_url_points_to_details(self):
        self.assertEqual(self.public.get_absolute_url(), '/repositories/ana/web/')

    def test_get_absolute_url_is_not_available_for_official_repositories_yet(self):
        official = Repository.objects.create(name='nginx', is_official=True)
        with self.assertRaises(NotImplementedError):
            official.get_absolute_url()

    @override_settings(REGISTRY_HOST='localhost')
    def test_pull_command_uses_registry_host_not_the_opened_address(self):
        response = self.client.get(self.detail_url('ana', 'web'), HTTP_HOST='127.0.0.1')
        self.assertContains(response, 'docker pull localhost/ana/web')

    @override_settings(REGISTRY_HOST='192.168.1.10')
    def test_pull_command_uses_registry_host_from_settings(self):
        response = self.client.get(self.detail_url('ana', 'web'))
        self.assertContains(response, 'docker pull 192.168.1.10/ana/web')
