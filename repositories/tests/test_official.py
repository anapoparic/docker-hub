from django.test import TestCase
from django.urls import reverse

from accounts.models import Role, User
from repositories.forms import OfficialRepositoryForm
from repositories.models import Repository, Visibility

OFFICIAL_BADGE = 'Docker Official Image'


class OfficialRepositoryFormTests(TestCase):
    def test_creates_public_official_repository_without_owner(self):
        form = OfficialRepositoryForm(data={'name': 'Nginx', 'description': 'Web server'})

        self.assertTrue(form.is_valid(), form.errors)
        repo = form.save()
        self.assertTrue(repo.is_official)
        self.assertIsNone(repo.owner)
        self.assertEqual(repo.visibility, Visibility.PUBLIC)
        self.assertEqual(repo.name, 'nginx')

    def test_has_no_visibility_field(self):
        self.assertNotIn('visibility', OfficialRepositoryForm().fields)

    def test_rejects_existing_official_name_in_any_case(self):
        Repository.objects.create(name='nginx', is_official=True)

        form = OfficialRepositoryForm(data={'name': 'NGINX'})

        self.assertFalse(form.is_valid())
        self.assertIn('An official repository with this name already exists.', form.errors['name'])

    def test_allows_name_of_a_user_repository(self):
        ana = User.objects.create_user(username='ana', email='ana@example.com', password='x')
        Repository.objects.create(owner=ana, name='nginx')

        self.assertTrue(OfficialRepositoryForm(data={'name': 'nginx'}).is_valid())


class OfficialRepositoryCreateViewTests(TestCase):
    url = reverse('repositories:official_create')

    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username='boss', email='boss@example.com', password='x', role=Role.ADMIN
        )
        cls.superadmin = User.objects.create_user(
            username='root', email='root@example.com', password='x', role=Role.SUPERADMIN
        )
        cls.ana = User.objects.create_user(username='ana', email='ana@example.com', password='x')

    def post(self, **data):
        data.setdefault('name', 'nginx')
        data.setdefault('description', '')
        return self.client.post(self.url, data)

    def test_anonymous_user_is_sent_to_login(self):
        response = self.client.get(self.url)
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={self.url}")

    def test_regular_user_gets_403(self):
        self.client.force_login(self.ana)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.post().status_code, 403)
        self.assertFalse(Repository.objects.exists())

    def test_admin_gets_official_form(self):
        self.client.force_login(self.admin)

        response = self.client.get(self.url)

        self.assertTemplateUsed(response, 'repositories/official_form.html')
        self.assertIsInstance(response.context['form'], OfficialRepositoryForm)

    def test_admin_creates_official_repository(self):
        self.client.force_login(self.admin)

        response = self.client.post(self.url, {'name': 'nginx', 'description': ''}, follow=True)

        self.assertRedirects(response, '/repositories/_/nginx/')
        self.assertContains(response, 'Repository nginx was created.')
        repo = Repository.objects.get()
        self.assertTrue(repo.is_official)
        self.assertIsNone(repo.owner)

    def test_superadmin_creates_official_repository(self):
        self.client.force_login(self.superadmin)
        self.post()
        self.assertTrue(Repository.objects.get(name='nginx').is_official)

    def test_admin_cannot_make_official_repository_private(self):
        self.client.force_login(self.admin)
        self.post(visibility=Visibility.PRIVATE)
        self.assertEqual(Repository.objects.get().visibility, Visibility.PUBLIC)


class OfficialImagesPageTests(TestCase):
    url = reverse('repositories:official_list')

    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username='boss', email='boss@example.com', password='x', role=Role.ADMIN
        )
        cls.ana = User.objects.create_user(username='ana', email='ana@example.com', password='x')

    def test_anyone_sees_official_repositories(self):
        Repository.objects.create(name='redis', is_official=True)
        Repository.objects.create(name='nginx', is_official=True, description='Web server')
        Repository.objects.create(owner=self.ana, name='web')

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'repositories/official_list.html')
        # Sorted by name, without user repositories
        names = [repo.name for repo in response.context['repositories']]
        self.assertEqual(names, ['nginx', 'redis'])
        self.assertContains(response, 'Web server')
        self.assertContains(response, OFFICIAL_BADGE)
        self.assertContains(response, 'href="/repositories/_/nginx/"')

    def test_shows_message_when_there_are_no_official_repositories(self):
        response = self.client.get(self.url)
        self.assertContains(response, 'There are no official images yet.')

    def test_create_button_is_shown_only_to_admins(self):
        create_url = reverse('repositories:official_create')
        self.assertNotContains(self.client.get(self.url), create_url)

        self.client.force_login(self.ana)
        self.assertNotContains(self.client.get(self.url), create_url)

        self.client.force_login(self.admin)
        self.assertContains(self.client.get(self.url), create_url)

    def test_official_images_link_is_shown_to_everyone(self):
        self.assertContains(self.client.get(reverse('home')), self.url)
        for user in (self.ana, self.admin):
            self.client.force_login(user)
            self.assertContains(self.client.get(reverse('home')), self.url)


class OfficialRepositoryDetailTests(TestCase):
    def test_anyone_sees_official_repository_details(self):
        Repository.objects.create(name='nginx', is_official=True, description='Web server')

        response = self.client.get('/repositories/_/nginx/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Web server')
        self.assertContains(response, OFFICIAL_BADGE)
        self.assertContains(response, '/nginx</code>')

    def test_unknown_official_repository_is_404(self):
        self.assertEqual(self.client.get('/repositories/_/nginx/').status_code, 404)

    def test_user_repository_is_not_shown_as_official(self):
        ana = User.objects.create_user(username='ana', email='ana@example.com', password='x')
        Repository.objects.create(owner=ana, name='nginx')
        self.assertEqual(self.client.get('/repositories/_/nginx/').status_code, 404)
