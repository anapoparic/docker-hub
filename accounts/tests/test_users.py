from django.test import TestCase
from django.urls import reverse

from accounts.models import Badge, Role, User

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
        self.assertContains(response, 'Verified Publisher', count=1)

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
        self.assertContains(response, 'js/user_search.js')

    def test_admins_are_not_found(self):
        self.assertEqual(self.usernames('boss'), [])

    # Menu

    def test_users_link_is_shown_only_to_admins(self):
        self.assertContains(self.client.get(reverse('home')), LIST_URL)

        self.client.force_login(self.ana)
        self.assertNotContains(self.client.get(reverse('home')), LIST_URL)

        self.client.logout()
        self.assertNotContains(self.client.get(reverse('home')), LIST_URL)
