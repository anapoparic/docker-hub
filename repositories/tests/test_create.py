from django.test import TestCase
from django.urls import reverse

from accounts.models import Role, User
from repositories.models import Repository, Visibility


class RepositoryCreateViewTests(TestCase):
    url = reverse('repositories:create')

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username='ana', email='ana@example.com', password='x')
        cls.other = User.objects.create_user(
            username='mika', email='mika@example.com', password='x'
        )
        cls.admin = User.objects.create_user(
            username='boss', email='boss@example.com', password='x', role=Role.ADMIN
        )

    def setUp(self):
        self.client.force_login(self.user)

    def post(self, **data):
        data.setdefault('name', 'web')
        data.setdefault('visibility', Visibility.PUBLIC)
        return self.client.post(self.url, data)

    # Access

    def test_anonymous_user_is_sent_to_login(self):
        self.client.logout()
        response = self.client.get(self.url)
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={self.url}")

    def test_admin_cannot_create_user_repository(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.post().status_code, 403)
        self.assertFalse(Repository.objects.exists())

    def test_page_renders_form(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'repositories/repository_form.html')

    def test_header_link_is_shown_only_to_regular_users(self):
        self.assertContains(self.client.get(reverse('home')), self.url)
        self.client.force_login(self.admin)
        self.assertNotContains(self.client.get(reverse('home')), self.url)

    # Creating

    def test_user_creates_repository(self):
        response = self.client.post(
            self.url,
            {'name': 'web', 'description': 'My web app', 'visibility': Visibility.PRIVATE},
            follow=True,
        )
        self.assertRedirects(response, reverse('repositories:detail', args=['ana', 'web']))
        self.assertContains(response, 'Repository ana/web was created.')
        repo = Repository.objects.get()
        self.assertEqual(repo.owner, self.user)
        self.assertEqual(repo.name, 'web')
        self.assertEqual(repo.description, 'My web app')
        self.assertEqual(repo.visibility, Visibility.PRIVATE)
        self.assertFalse(repo.is_official)

    def test_owner_and_official_flag_cannot_be_set_from_the_form(self):
        self.post(owner=self.other.pk, is_official='on')
        repo = Repository.objects.get()
        self.assertEqual(repo.owner, self.user)
        self.assertFalse(repo.is_official)

    def test_description_is_optional(self):
        self.post(description='')
        self.assertEqual(Repository.objects.get().description, '')

    def test_same_name_as_another_users_repository_is_allowed(self):
        Repository.objects.create(owner=self.other, name='web')
        self.post()
        self.assertEqual(Repository.objects.filter(name='web').count(), 2)

    # Validation

    def test_duplicate_name_is_rejected(self):
        Repository.objects.create(owner=self.user, name='web')
        response = self.post()
        self.assertContains(response, 'You already have a repository with this name.')
        self.assertEqual(Repository.objects.count(), 1)

    def test_invalid_name_is_rejected(self):
        response = self.post(name='My Repo')
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Repository.objects.exists())

    def test_description_longer_than_100_characters_is_rejected(self):
        response = self.post(description='x' * 101)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Repository.objects.exists())

    def test_visibility_is_required(self):
        response = self.client.post(self.url, {'name': 'web'})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Repository.objects.exists())

    def test_name_is_saved_in_lowercase(self):
        self.post(name='Web')
        self.assertEqual(Repository.objects.get().name, 'web')

    def test_created_repository_is_logged(self):
        with self.assertLogs('repositories', level='INFO') as logs:
            self.post(visibility=Visibility.PRIVATE)

        record = logs.records[0]
        self.assertEqual(record.getMessage(), 'Repository ana/web created')
        self.assertEqual(record.repository, 'ana/web')
        self.assertEqual(record.visibility, Visibility.PRIVATE)
