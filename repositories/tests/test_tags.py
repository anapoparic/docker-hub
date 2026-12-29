import json
from datetime import timedelta

from django.db import IntegrityError
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from repositories.models import Repository, Tag, Visibility

DIGEST = 'sha256:' + 'a' * 64
NEW_DIGEST = 'sha256:' + 'b' * 64


class TagModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ana = User.objects.create_user(username='ana', email='ana@example.com', password='x')
        cls.repo = Repository.objects.create(owner=cls.ana, name='web')

    def create_tag(self, name='v1', **kwargs):
        defaults = {'digest': DIGEST, 'pushed_at': timezone.now(), 'pushed_by': self.ana}
        return Tag.objects.create(repository=self.repo, name=name, **(defaults | kwargs))

    def test_str_is_full_name_with_tag(self):
        self.assertEqual(str(self.create_tag()), 'ana/web:v1')

    def test_tag_name_is_unique_per_repository(self):
        self.create_tag()
        with self.assertRaises(IntegrityError):
            self.create_tag()

    def test_same_tag_name_is_allowed_in_another_repository(self):
        self.create_tag()
        api = Repository.objects.create(owner=self.ana, name='api')
        Tag.objects.create(repository=api, name='v1', digest=DIGEST, pushed_at=timezone.now())
        self.assertEqual(Tag.objects.filter(name='v1').count(), 2)

    def test_newest_tag_is_first(self):
        old = self.create_tag('old', pushed_at=timezone.now() - timedelta(days=1))
        new = self.create_tag('new')
        self.assertEqual(list(self.repo.tags.all()), [new, old])

    def test_deleting_repository_deletes_its_tags(self):
        self.create_tag()
        self.repo.delete()
        self.assertFalse(Tag.objects.exists())

    def test_deleting_user_who_pushed_keeps_the_tag(self):
        mika = User.objects.create_user(username='mika', email='mika@example.com', password='x')
        tag = self.create_tag(pushed_by=mika)
        mika.delete()
        tag.refresh_from_db()
        self.assertIsNone(tag.pushed_by)


class RegistryNotificationTests(TestCase):
    url = reverse('registry_notifications')

    @classmethod
    def setUpTestData(cls):
        cls.ana = User.objects.create_user(username='ana', email='ana@example.com', password='x')
        cls.repo = Repository.objects.create(owner=cls.ana, name='web')

    def event(self, action='push', repository='ana/web', tag='v1', digest=DIGEST, actor='ana'):
        target = {'repository': repository, 'digest': digest}
        if tag:
            target['tag'] = tag
        return {
            'action': action,
            'timestamp': '2026-12-28T22:47:44.299155123Z',
            'target': target,
            'actor': {'name': actor},
        }

    def send(self, *events):
        return self.client.post(
            self.url,
            json.dumps({'events': list(events)}),
            content_type='application/vnd.docker.distribution.events.v1+json',
        )

    def test_push_saves_the_tag(self):
        response = self.send(self.event())

        self.assertEqual(response.status_code, 200)
        tag = Tag.objects.get()
        self.assertEqual(tag.repository, self.repo)
        self.assertEqual(tag.name, 'v1')
        self.assertEqual(tag.digest, DIGEST)
        self.assertEqual(tag.pushed_by, self.ana)
        self.assertEqual(tag.pushed_at.isoformat(), '2026-12-28T22:47:44.299155+00:00')

    def test_pushing_the_same_tag_again_updates_it(self):
        self.send(self.event())
        self.send(self.event(digest=NEW_DIGEST))

        tag = Tag.objects.get()
        self.assertEqual(tag.digest, NEW_DIGEST)

    def test_push_moves_repository_to_the_top(self):
        before = self.repo.updated_at
        self.send(self.event())
        self.repo.refresh_from_db()
        self.assertGreater(self.repo.updated_at, before)

    def test_several_events_in_one_request(self):
        self.send(self.event(tag='v1'), self.event(tag='v2'))
        self.assertCountEqual(Tag.objects.values_list('name', flat=True), ['v1', 'v2'])

    def test_pull_is_ignored(self):
        response = self.send(self.event(action='pull'))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Tag.objects.exists())

    def test_push_without_tag_is_ignored(self):
        # Layers and manifests pushed by digest only
        self.send(self.event(tag=None))
        self.assertFalse(Tag.objects.exists())

    def test_unknown_repository_is_ignored(self):
        response = self.send(self.event(repository='ana/missing'))
        # 200, otherwise the registry would send the event again and again
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Tag.objects.exists())

    def test_push_to_official_repository(self):
        nginx = Repository.objects.create(name='nginx', is_official=True)
        self.send(self.event(repository='nginx', tag='latest'))
        self.assertEqual(Tag.objects.get().repository, nginx)

    def test_unknown_user_leaves_pushed_by_empty(self):
        self.send(self.event(actor=''))
        self.assertIsNone(Tag.objects.get().pushed_by)

    def test_invalid_body_is_rejected(self):
        response = self.client.post(self.url, 'not json', content_type='application/json')
        self.assertEqual(response.status_code, 400)

    def test_get_is_not_allowed(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)

    def test_works_without_csrf_token(self):
        self.client = Client(enforce_csrf_checks=True)
        self.assertEqual(self.send(self.event()).status_code, 200)


class TagsOnDetailPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ana = User.objects.create_user(username='ana', email='ana@example.com', password='x')
        cls.repo = Repository.objects.create(
            owner=cls.ana, name='web', visibility=Visibility.PUBLIC
        )
        cls.url = cls.repo.get_absolute_url()

    def test_shows_message_when_there_are_no_tags(self):
        response = self.client.get(self.url)
        self.assertContains(response, 'No tags yet')

    def test_shows_pushed_tags(self):
        Tag.objects.create(
            repository=self.repo,
            name='v1',
            digest=DIGEST,
            pushed_at=timezone.now(),
            pushed_by=self.ana,
        )

        response = self.client.get(self.url)

        self.assertNotContains(response, 'No tags yet')
        self.assertContains(response, '<code>v1</code>', html=True)
        self.assertContains(response, 'sha256:aaaaaaaaaaaa<')
        self.assertContains(response, 'by ana')
