from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from accounts.models import Badge, Role, User


class UserConstraintTests(TestCase):

    def test_only_one_superadmin_allowed(self):
        User.objects.create_user(username='first', email='first@localhost', role=Role.SUPERADMIN)

        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user(
                username='second', email='second@localhost', role=Role.SUPERADMIN
            )

    def test_many_admins_allowed(self):
        User.objects.create_user(username='a1', email='a1@localhost', role=Role.ADMIN)
        User.objects.create_user(username='a2', email='a2@localhost', role=Role.ADMIN)

        self.assertEqual(User.objects.filter(role=Role.ADMIN).count(), 2)

    def test_regular_user_can_have_badge(self):
        user = User.objects.create_user(
            username='publisher', email='p@localhost', badge=Badge.VERIFIED_PUBLISHER
        )

        self.assertEqual(user.badge, Badge.VERIFIED_PUBLISHER)

    def test_admin_cannot_have_badge(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user(
                username='admin', email='a@localhost', role=Role.ADMIN, badge=Badge.SPONSORED_OSS
            )

    def test_superadmin_cannot_have_badge(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user(
                username='root',
                email='r@localhost',
                role=Role.SUPERADMIN,
                badge=Badge.VERIFIED_PUBLISHER,
            )

    def test_email_must_be_unique(self):
        User.objects.create_user(username='u1', email='same@localhost')

        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user(username='u2', email='same@localhost')


class UserRoleMethodTests(TestCase):

    def test_regular_user(self):
        user = User(role=Role.USER)
        self.assertFalse(user.is_admin())
        self.assertFalse(user.is_super_admin())

    def test_admin(self):
        user = User(role=Role.ADMIN)
        self.assertTrue(user.is_admin())
        self.assertFalse(user.is_super_admin())

    def test_superadmin_is_also_admin(self):
        user = User(role=Role.SUPERADMIN)
        self.assertTrue(user.is_admin())
        self.assertTrue(user.is_super_admin())


class ChangePasswordMethodTests(TestCase):

    def test_sets_new_password_and_clears_flag(self):
        user = User.objects.create_user(
            username='u', email='u@localhost', password='Old123!', must_change_password=True
        )

        user.change_password('NewPassword123!')

        user.refresh_from_db()
        self.assertTrue(user.check_password('NewPassword123!'))
        self.assertFalse(user.check_password('Old123!'))
        self.assertFalse(user.must_change_password)


class UsernameRuleTests(TestCase):
    def test_username_must_be_valid_docker_name(self):
        user = User(username='AnaP', email='anap@example.com')
        user.set_unusable_password()
        with self.assertRaises(ValidationError):
            user.full_clean()
