import base64
import tempfile
from pathlib import Path

import jwt
from cryptography import x509
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import Role, User
from registry_auth.keys import generate_key_pair
from repositories.models import Repository, Visibility


def basic_auth(username, password):
    encoded = base64.b64encode(f'{username}:{password}'.encode()).decode()
    return {'HTTP_AUTHORIZATION': f'Basic {encoded}'}


class TokenViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ana = User.objects.create_user(username='ana', email='ana@example.com', password='pass')
        cls.mika = User.objects.create_user(
            username='mika', email='mika@example.com', password='pass'
        )
        cls.admin = User.objects.create_user(
            username='boss', email='boss@example.com', password='pass', role=Role.ADMIN
        )
        Repository.objects.create(owner=cls.ana, name='web')
        Repository.objects.create(owner=cls.ana, name='secret', visibility=Visibility.PRIVATE)
        Repository.objects.create(name='nginx', is_official=True)

    def setUp(self):
        # Keys go into a temporary folder, never into the real secrets/ folder
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        keys_dir = Path(temp_dir.name)
        self.cert_file = keys_dir / 'registry_token.crt'
        settings_override = override_settings(
            REGISTRY_TOKEN_PRIVATE_KEY_FILE=keys_dir / 'registry_token.key',
            REGISTRY_TOKEN_CERTIFICATE_FILE=self.cert_file,
        )
        settings_override.enable()
        self.addCleanup(settings_override.disable)
        generate_key_pair()
        self.url = reverse('registry_auth:token')

    def get_token(self, scope=None, auth=None, **params):
        if scope is not None:
            params['scope'] = scope
        params.setdefault('service', 'docker-hub-registry')
        return self.client.get(self.url, params, **(auth or {}))

    def claims(self, response):
        self.assertEqual(response.status_code, 200)
        public_key = x509.load_pem_x509_certificate(self.cert_file.read_bytes()).public_key()
        return jwt.decode(
            response.json()['token'],
            public_key,
            algorithms=['RS256'],
            audience='docker-hub-registry',
        )

    def access(self, response):
        return {entry['name']: entry['actions'] for entry in self.claims(response)['access']}

    # docker login

    def test_login_with_correct_password_returns_token(self):
        response = self.get_token(auth=basic_auth('ana', 'pass'), account='ana')
        claims = self.claims(response)
        self.assertEqual(claims['sub'], 'ana')
        self.assertEqual(claims['access'], [])
        self.assertEqual(response.json()['expires_in'], 300)

    def test_login_is_case_insensitive_like_the_website(self):
        self.assertEqual(self.claims(self.get_token(auth=basic_auth('Ana', 'pass')))['sub'], 'ana')

    def test_wrong_password_returns_401(self):
        response = self.get_token(auth=basic_auth('ana', 'wrong'))
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()['errors'][0]['code'], 'UNAUTHORIZED')

    def test_unknown_user_returns_401(self):
        self.assertEqual(self.get_token(auth=basic_auth('nobody', 'pass')).status_code, 401)

    def test_malformed_authorization_header_returns_401(self):
        for header in (
            'Bearer abc',
            'Basic not-base64!',
            'Basic ' + base64.b64encode(b'ana').decode(),
        ):
            with self.subTest(header=header):
                response = self.get_token(auth={'HTTP_AUTHORIZATION': header})
                self.assertEqual(response.status_code, 401)

    def test_inactive_user_returns_401(self):
        User.objects.filter(pk=self.mika.pk).update(is_active=False)
        self.assertEqual(self.get_token(auth=basic_auth('mika', 'pass')).status_code, 401)

    def test_user_who_must_change_password_returns_401(self):
        User.objects.filter(pk=self.mika.pk).update(must_change_password=True)
        self.assertEqual(self.get_token(auth=basic_auth('mika', 'pass')).status_code, 401)

    def test_unknown_service_returns_400(self):
        self.assertEqual(self.get_token(service='other').status_code, 400)

    def test_post_returns_405_not_csrf_403(self):
        # The Docker client falls back to GET on 405, but not on 403
        client = Client(enforce_csrf_checks=True)
        response = client.post(self.url, {'grant_type': 'password', 'username': 'ana'})
        self.assertEqual(response.status_code, 405)

    # push and pull

    def test_owner_gets_push_and_pull_on_own_repository(self):
        response = self.get_token('repository:ana/web:pull,push', basic_auth('ana', 'pass'))
        self.assertEqual(self.access(response), {'ana/web': ['pull', 'push']})

    def test_owner_can_pull_own_private_repository(self):
        response = self.get_token('repository:ana/secret:pull', basic_auth('ana', 'pass'))
        self.assertEqual(self.access(response), {'ana/secret': ['pull']})

    def test_other_user_gets_only_pull_on_public_repository(self):
        response = self.get_token('repository:ana/web:pull,push', basic_auth('mika', 'pass'))
        self.assertEqual(self.access(response), {'ana/web': ['pull']})

    def test_other_user_gets_nothing_on_private_repository(self):
        response = self.get_token('repository:ana/secret:pull,push', basic_auth('mika', 'pass'))
        self.assertEqual(self.access(response), {})

    def test_anonymous_can_pull_public_repository(self):
        response = self.get_token('repository:ana/web:pull,push')
        self.assertEqual(self.claims(response)['sub'], '')
        self.assertEqual(self.access(response), {'ana/web': ['pull']})

    def test_anonymous_gets_nothing_on_private_repository(self):
        self.assertEqual(self.access(self.get_token('repository:ana/secret:pull')), {})

    def test_push_to_repository_that_was_not_created_is_denied(self):
        response = self.get_token('repository:ana/missing:pull,push', basic_auth('ana', 'pass'))
        self.assertEqual(self.access(response), {})

    def test_admin_can_push_official_repository_and_everyone_can_pull(self):
        admin = self.get_token('repository:nginx:pull,push', basic_auth('boss', 'pass'))
        self.assertEqual(self.access(admin), {'nginx': ['pull', 'push']})
        user = self.get_token('repository:nginx:pull,push', basic_auth('ana', 'pass'))
        self.assertEqual(self.access(user), {'nginx': ['pull']})

    def test_other_actions_and_scope_types_are_not_granted(self):
        response = self.get_token(
            ['repository:ana/web:delete,*', 'registry:catalog:*', 'repository:a/b/c:pull', 'bad'],
            basic_auth('ana', 'pass'),
        )
        self.assertEqual(self.access(response), {})

    def test_several_scopes_in_one_request(self):
        # docker push asks for the source repository too when it mounts layers from it
        response = self.get_token(
            ['repository:ana/web:pull,push', 'repository:nginx:pull'], basic_auth('ana', 'pass')
        )
        self.assertEqual(self.access(response), {'ana/web': ['pull', 'push'], 'nginx': ['pull']})
