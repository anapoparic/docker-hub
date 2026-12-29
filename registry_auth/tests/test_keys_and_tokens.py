import re
import tempfile
from io import StringIO
from pathlib import Path

import jwt
from cryptography import x509
from django.core.management import call_command
from django.test import SimpleTestCase, override_settings

from registry_auth.keys import key_id, load_private_key
from registry_auth.tokens import issue_token


class RegistryKeysTests(SimpleTestCase):

    def setUp(self):
        # Keys go into a temporary folder, never into the real secrets/ folder
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        keys_dir = Path(temp_dir.name) / 'registry'
        self.key_file = keys_dir / 'registry_token.key'
        self.cert_file = keys_dir / 'registry_token.crt'
        settings_override = override_settings(
            REGISTRY_TOKEN_PRIVATE_KEY_FILE=self.key_file,
            REGISTRY_TOKEN_CERTIFICATE_FILE=self.cert_file,
        )
        settings_override.enable()
        self.addCleanup(settings_override.disable)

    def generate(self):
        output = StringIO()
        call_command('generate_registry_keys', stdout=output)
        return output.getvalue()

    def certificate(self):
        return x509.load_pem_x509_certificate(self.cert_file.read_bytes())

    def test_creates_private_key_and_matching_certificate(self):
        output = self.generate()

        self.assertIn('created', output)
        self.assertEqual(self.key_file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(
            self.certificate().public_key().public_numbers(),
            load_private_key().public_key().public_numbers(),
        )

    def test_second_run_keeps_existing_keys(self):
        self.generate()
        first_key = self.key_file.read_bytes()

        output = self.generate()

        self.assertIn('already exist', output)
        self.assertEqual(self.key_file.read_bytes(), first_key)

    def test_key_id_has_libtrust_format(self):
        self.generate()

        kid = key_id(load_private_key().public_key())

        # 12 groups of 4 base32 characters, e.g. ABCD:EFGH:...
        self.assertRegex(kid, r'^[A-Z2-7]{4}(:[A-Z2-7]{4}){11}$')

    def test_token_is_signed_for_the_registry(self):
        self.generate()
        access = [{'type': 'repository', 'name': 'ana/web', 'actions': ['pull', 'push']}]

        token = issue_token('ana', access)

        header = jwt.get_unverified_header(token)
        self.assertEqual(header['alg'], 'RS256')
        self.assertEqual(header['kid'], key_id(self.certificate().public_key()))
        claims = jwt.decode(
            token,
            self.certificate().public_key(),
            algorithms=['RS256'],
            audience='docker-hub-registry',
            issuer='docker-hub-token-server',
        )
        self.assertEqual(claims['sub'], 'ana')
        self.assertEqual(claims['access'], access)
        self.assertEqual(claims['exp'] - claims['iat'], 300)
        self.assertTrue(re.fullmatch(r'[0-9a-f]{32}', claims['jti']))
