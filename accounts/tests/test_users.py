from django.test import TestCase
from django.urls import reverse

from accounts.models import Badge, Role, User
from repositories.models import Repository

LIST_URL = reverse('accounts:user_list')


class UserListTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username='boss', email='boss@example.com', password='x', role=Role.ADMIN
        )
        cls.ana = User.objects.create_user(
            username='ana',
            email='ana@example.com',
            password='x',
            first_name='Ana',
            last_name='Poparic',
        )
        cls.mika = User.objects.create_user(
            username='mika', email='mika@test.org', password='x', first_name='Mika'
        )

    def setUp(self):
        self.client.force_login(self.admin)

    def usernames(self, query=None):
        response = self.client.get(LIST_URL, {'q': query} if query is not None else {})
        return [account.username for account in response.context['regular_users']]

    # Access

    def test_logged_out_user_is_sent_to_login(self):
        self.client.logout()
        response = self.client.get(LIST_URL)
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={LIST_URL}")

    def test_regular_user_gets_403(self):
        self.client.force_login(self.ana)
        self.assertEqual(self.client.get(LIST_URL).status_code, 403)

    def test_superadmin_can_open_the_list(self):
        superadmin = User.objects.create_user(
            username='root', email='root@example.com', password='x', role=Role.SUPERADMIN
        )
        self.client.force_login(superadmin)
        self.assertEqual(self.client.get(LIST_URL).status_code, 200)

    # List

    def test_lists_only_regular_users_sorted_by_username(self):
        self.assertEqual(self.usernames(), ['ana', 'mika'])

    def test_shows_email_name_and_badge(self):
        self.ana.badge = Badge.VERIFIED_PUBLISHER
        self.ana.save()

        response = self.client.get(LIST_URL)

        self.assertContains(response, 'ana@example.com')
        self.assertContains(response, 'Ana Poparic')
        self.assertContains(response, 'text-bg-info">Verified Publisher</span>', count=1)
        # The list in ana's row starts at her badge
        self.assertContains(response, '<option value="VERIFIED_PUBLISHER" selected>')

    def test_list_is_split_into_pages(self):
        for number in range(21):
            User.objects.create_user(username=f'user{number:02}', email=f'u{number}@x.com')

        response = self.client.get(LIST_URL, {'q': 'user', 'page': 2})

        self.assertEqual([a.username for a in response.context['regular_users']], ['user20'])
        # The links to other pages keep the search
        self.assertContains(response, '?q=user&page=1')

    # Search

    def test_search_by_each_field_ignores_case(self):
        cases = {'MIK': ['mika'], 'test.org': ['mika'], 'popar': ['ana'], 'ANA': ['ana']}
        for query, expected in cases.items():
            with self.subTest(query=query):
                self.assertEqual(self.usernames(query), expected)

    def test_every_word_has_to_match(self):
        self.assertEqual(self.usernames('ana pop'), ['ana'])
        self.assertEqual(self.usernames('ana mika'), [])

    def test_blank_search_lists_everyone(self):
        self.assertEqual(self.usernames('   '), ['ana', 'mika'])

    def test_search_without_results_shows_message(self):
        response = self.client.get(LIST_URL, {'q': 'nobody'})
        self.assertContains(response, 'No users match')

    def test_clear_link_is_hidden_until_there_is_a_search(self):
        # The script shows it while typing; the page decides only how it starts
        self.assertContains(self.client.get(LIST_URL), 'id="user-search-clear"', count=1)
        self.assertContains(self.client.get(LIST_URL), 'hidden>Clear</a>')
        self.assertNotContains(self.client.get(LIST_URL, {'q': 'ana'}), 'hidden>Clear</a>')

    def test_page_has_what_the_search_script_needs(self):
        response = self.client.get(LIST_URL)
        self.assertContains(response, 'id="user-search"')
        self.assertContains(response, 'id="user-results"')
        self.assertContains(response, 'js/user_list.js')
        # The Save button is only for browsers without JavaScript
        self.assertContains(response, '<noscript><button type="submit"')

    def test_admins_are_not_found(self):
        self.assertEqual(self.usernames('boss'), [])

    # Menu

    def test_users_link_is_shown_only_to_admins(self):
        self.assertContains(self.client.get(reverse('home')), LIST_URL)

        self.client.force_login(self.ana)
        self.assertNotContains(self.client.get(reverse('home')), LIST_URL)

        self.client.logout()
        self.assertNotContains(self.client.get(reverse('home')), LIST_URL)


class UserBadgeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username='boss', email='boss@example.com', password='x', role=Role.ADMIN
        )
        cls.ana = User.objects.create_user(username='ana', email='ana@example.com', password='x')

    def setUp(self):
        self.client.force_login(self.admin)

    def post(self, username='ana', badge=Badge.VERIFIED_PUBLISHER, query='', **data):
        url = reverse('accounts:user_badge', args=[username]) + query
        return self.client.post(url, {'badge': badge, **data})

    def badge(self, user=None):
        return User.objects.get(pk=(user or self.ana).pk).badge

    # Access

    def test_logged_out_user_is_sent_to_login(self):
        self.client.logout()
        self.assertRedirects(
            self.post(), f"{reverse('accounts:login')}?next=/accounts/users/ana/badge/"
        )
        self.assertEqual(self.badge(), Badge.NONE)

    def test_regular_user_gets_403(self):
        self.client.force_login(self.ana)
        self.assertEqual(self.post().status_code, 403)
        self.assertEqual(self.badge(), Badge.NONE)

    def test_superadmin_can_give_a_badge(self):
        superadmin = User.objects.create_user(
            username='root', email='root@example.com', password='x', role=Role.SUPERADMIN
        )
        self.client.force_login(superadmin)
        self.post()
        self.assertEqual(self.badge(), Badge.VERIFIED_PUBLISHER)

    def test_get_is_not_allowed(self):
        response = self.client.get(reverse('accounts:user_badge', args=['ana']))
        self.assertEqual(response.status_code, 405)

    # Saving

    def test_admin_gives_and_removes_a_badge(self):
        self.assertRedirects(self.post(badge=Badge.SPONSORED_OSS), reverse('accounts:user_list'))
        self.assertEqual(self.badge(), Badge.SPONSORED_OSS)

        self.post(badge=Badge.NONE)
        self.assertEqual(self.badge(), Badge.NONE)

    def test_returns_to_the_same_search_and_page(self):
        response = self.post(query='?q=an&page=2')
        self.assertRedirects(
            response, reverse('accounts:user_list') + '?q=an&page=2', fetch_redirect_response=False
        )

    def test_success_message_is_shown(self):
        response = self.client.post(
            reverse('accounts:user_badge', args=['ana']),
            {'badge': Badge.VERIFIED_PUBLISHER},
            follow=True,
        )
        self.assertContains(response, 'Badge of ana set to Verified Publisher.')

    def test_admin_cannot_get_a_badge(self):
        other_admin = User.objects.create_user(
            username='admin2', email='a2@example.com', password='x', role=Role.ADMIN
        )
        self.assertEqual(self.post(username='admin2').status_code, 404)
        self.assertEqual(self.badge(other_admin), Badge.NONE)

    def test_unknown_user_is_404(self):
        self.assertEqual(self.post(username='nobody').status_code, 404)

    def test_unknown_badge_is_rejected(self):
        self.assertEqual(self.post(badge='GOLD').status_code, 400)
        self.assertEqual(self.badge(), Badge.NONE)

    def test_only_the_badge_can_be_changed(self):
        self.post(role=Role.ADMIN, username_field='hacker')
        ana = User.objects.get(pk=self.ana.pk)
        self.assertEqual((ana.role, ana.username), (Role.USER, 'ana'))

    # Logging

    def test_changed_badge_is_logged(self):
        with self.assertLogs('accounts', level='INFO') as logs:
            self.post()
        self.assertIn(
            'Badge of ana set to Verified Publisher by boss', [r.getMessage() for r in logs.records]
        )
        record = logs.records[-1]
        self.assertEqual(
            (record.user, record.target, record.badge), ('boss', 'ana', 'VERIFIED_PUBLISHER')
        )

    def test_saving_the_same_badge_is_not_logged(self):
        with self.assertNoLogs('accounts', level='INFO'):
            self.post(badge=Badge.NONE)


class BadgeOnRepositoryDetailsTests(TestCase):
    BADGE = 'text-bg-info">Sponsored OSS</span>'

    def test_owner_badge_is_shown_on_repository_details(self):
        ana = User.objects.create_user(
            username='ana', email='ana@example.com', password='x', badge=Badge.SPONSORED_OSS
        )
        Repository.objects.create(owner=ana, name='web')

        response = self.client.get(reverse('repositories:detail', args=['ana', 'web']))

        self.assertContains(response, self.BADGE, count=1)

    def test_owner_without_badge_shows_none(self):
        ana = User.objects.create_user(username='ana', email='ana@example.com', password='x')
        Repository.objects.create(owner=ana, name='web')

        response = self.client.get(reverse('repositories:detail', args=['ana', 'web']))

        self.assertNotContains(response, 'text-bg-info')

    def test_official_repository_has_no_owner_badge(self):
        Repository.objects.create(name='nginx', is_official=True)

        response = self.client.get(reverse('repositories:official_detail', args=['nginx']))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'text-bg-info')
