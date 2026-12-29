from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from accounts.models import User
from repositories.models import Repository, Visibility


class RepositoryModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ana = User.objects.create_user(username='ana', email='ana@example.com', password='x')
        cls.mika = User.objects.create_user(username='mika', email='mika@example.com', password='x')

    # full_name() and defaults

    def test_full_name_of_user_repository_has_owner_prefix(self):
        repo = Repository.objects.create(owner=self.ana, name='web')
        self.assertEqual(repo.full_name(), 'ana/web')
        self.assertEqual(str(repo), 'ana/web')

    def test_full_name_of_official_repository_is_just_the_name(self):
        repo = Repository.objects.create(name='nginx', is_official=True)
        self.assertEqual(repo.full_name(), 'nginx')

    def test_new_repository_is_public_and_not_official(self):
        repo = Repository.objects.create(owner=self.ana, name='web')
        self.assertEqual(repo.visibility, Visibility.PUBLIC)
        self.assertFalse(repo.is_official)
        self.assertIsNotNone(repo.created_at)
        self.assertIsNotNone(repo.updated_at)

    # is_visible_to()

    def test_public_repository_is_visible_to_everyone(self):
        repo = Repository.objects.create(owner=self.ana, name='web')
        self.assertTrue(repo.is_visible_to(self.ana))
        self.assertTrue(repo.is_visible_to(self.mika))
        self.assertTrue(repo.is_visible_to(AnonymousUser()))

    def test_private_repository_is_visible_only_to_owner(self):
        repo = Repository.objects.create(owner=self.ana, name='web', visibility=Visibility.PRIVATE)
        self.assertTrue(repo.is_visible_to(self.ana))
        self.assertFalse(repo.is_visible_to(self.mika))
        self.assertFalse(repo.is_visible_to(AnonymousUser()))

    # Name rules

    def test_valid_names_are_accepted(self):
        for name in ('web', 'my-app', 'my_app', 'app.v2', 'a1'):
            with self.subTest(name=name):
                Repository(owner=self.ana, name=name).full_clean()

    def test_invalid_names_are_rejected(self):
        for name in ('Web', 'my app', '-web', 'web-', 'my--app', 'app!', ''):
            with self.subTest(name=name):
                with self.assertRaises(ValidationError):
                    Repository(owner=self.ana, name=name).full_clean()

    # Database constraints

    def test_same_user_cannot_have_two_repositories_with_same_name(self):
        Repository.objects.create(owner=self.ana, name='web')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Repository.objects.create(owner=self.ana, name='web')

    def test_different_users_can_use_the_same_name(self):
        Repository.objects.create(owner=self.ana, name='web')
        Repository.objects.create(owner=self.mika, name='web')
        self.assertEqual(Repository.objects.filter(name='web').count(), 2)

    def test_official_repository_names_are_unique(self):
        Repository.objects.create(name='nginx', is_official=True)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Repository.objects.create(name='nginx', is_official=True)

    def test_official_repository_cannot_have_owner(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Repository.objects.create(owner=self.ana, name='nginx', is_official=True)

    def test_user_repository_must_have_owner(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Repository.objects.create(name='web')

    def test_deleting_owner_deletes_their_repositories(self):
        Repository.objects.create(owner=self.ana, name='web')
        Repository.objects.create(owner=self.mika, name='api')
        self.ana.delete()
        self.assertEqual(list(Repository.objects.values_list('name', flat=True)), ['api'])

    def test_official_repository_must_be_public(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Repository.objects.create(name='nginx', is_official=True, visibility=Visibility.PRIVATE)


class RepositoryByFullNameTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ana = User.objects.create_user(username='ana', email='ana@example.com', password='x')
        cls.user_repo = Repository.objects.create(owner=cls.ana, name='nginx')
        cls.official = Repository.objects.create(name='nginx', is_official=True)

    def test_user_repository_by_username_and_name(self):
        self.assertEqual(Repository.objects.by_full_name('ana/nginx'), self.user_repo)

    def test_name_without_username_is_official(self):
        self.assertEqual(Repository.objects.by_full_name('nginx'), self.official)

    def test_unknown_repository_is_none(self):
        self.assertIsNone(Repository.objects.by_full_name('ana/missing'))
        self.assertIsNone(Repository.objects.by_full_name('mika/nginx'))
        self.assertIsNone(Repository.objects.by_full_name('redis'))

    def test_more_than_one_slash_is_none(self):
        self.assertIsNone(Repository.objects.by_full_name('library/ana/nginx'))
