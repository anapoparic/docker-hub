import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from accounts.models import Role, User


class SetupSuperadminCommandTests(TestCase):

    def setUp(self):
        # Every test writes the password into its own temporary folder,
        # never into the real secrets/ folder.
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.password_file = Path(self.temp_dir.name) / 'secrets' / 'superadmin_password.txt'
        settings_override = override_settings(
            SUPERADMIN_USERNAME='admin',
            SUPERADMIN_EMAIL='admin@localhost',
            SUPERADMIN_PASSWORD_FILE=self.password_file,
        )
        settings_override.enable()
        self.addCleanup(settings_override.disable)

    def run_command(self):
        output = StringIO()
        call_command('setup_superadmin', stdout=output)
        return output.getvalue()

    def test_creates_superadmin_who_must_change_password(self):
        self.run_command()

        superadmin = User.objects.get(username='admin')
        self.assertEqual(superadmin.role, Role.SUPERADMIN)
        self.assertEqual(superadmin.email, 'admin@localhost')
        self.assertTrue(superadmin.must_change_password)
        self.assertTrue(superadmin.is_staff)
        self.assertTrue(superadmin.is_superuser)

    def test_writes_working_password_to_file(self):
        self.run_command()

        self.assertTrue(self.password_file.exists())
        password = self.password_file.read_text().strip()
        superadmin = User.objects.get(username='admin')
        self.assertTrue(superadmin.check_password(password))

    def test_does_not_print_password(self):
        output = self.run_command()

        password = self.password_file.read_text().strip()
        self.assertNotIn(password, output)

    def test_second_run_does_not_create_another_superadmin(self):
        self.run_command()
        first_password = self.password_file.read_text()

        output = self.run_command()

        self.assertIn('already exists', output)
        self.assertEqual(User.objects.filter(role=Role.SUPERADMIN).count(), 1)
        self.assertEqual(self.password_file.read_text(), first_password)

    def test_fails_with_clear_message_when_username_is_taken(self):
        User.objects.create_user(username='admin', email='other@localhost', password='x')

        with self.assertRaisesMessage(CommandError, 'username "admin" is already taken'):
            self.run_command()

        self.assertFalse(User.objects.filter(role=Role.SUPERADMIN).exists())
        self.assertFalse(self.password_file.exists())

    def test_fails_with_clear_message_when_email_is_taken(self):
        User.objects.create_user(username='someone', email='admin@localhost', password='x')

        with self.assertRaisesMessage(CommandError, 'email "admin@localhost" is already taken'):
            self.run_command()

        self.assertFalse(User.objects.filter(role=Role.SUPERADMIN).exists())
        self.assertFalse(self.password_file.exists())

    def test_creation_is_logged(self):
        with self.assertLogs('accounts', level='INFO') as logs:
            self.run_command()

        self.assertIn('Superadmin admin created', [r.getMessage() for r in logs.records])
        password = self.password_file.read_text().strip()
        for record in logs.records:
            self.assertNotIn(password, str(vars(record)))
