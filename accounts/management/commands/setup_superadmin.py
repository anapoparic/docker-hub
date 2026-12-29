import logging
import secrets
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Role, User

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Creates the superadmin with a random password, unless one already exists.'

    def handle(self, *args, **options):
        if User.objects.filter(role=Role.SUPERADMIN).exists():
            self.stdout.write('Superadmin already exists, nothing to do.')
            return

        username = settings.SUPERADMIN_USERNAME
        email = settings.SUPERADMIN_EMAIL
        # Without this check create_user would crash with an IntegrityError,
        # and set -e in docker-entrypoint.sh would stop the container with a long traceback.
        if User.objects.filter(username=username).exists():
            raise CommandError(
                f'Cannot create superadmin: username "{username}" is already taken. '
                f'Set a different SUPERADMIN_USERNAME in .env.'
            )
        if User.objects.filter(email=email).exists():
            raise CommandError(
                f'Cannot create superadmin: email "{email}" is already taken. '
                f'Set a different SUPERADMIN_EMAIL in .env.'
            )

        password = secrets.token_urlsafe(16)
        password_file = Path(settings.SUPERADMIN_PASSWORD_FILE)

        # If writing the file fails, the user is not created either,
        # so we never end up with a superadmin whose password nobody knows.
        with transaction.atomic():
            User.objects.create_user(
                username=username,
                email=email,
                password=password,
                role=Role.SUPERADMIN,
                must_change_password=True,
                is_staff=True,
                is_superuser=True,
            )
            password_file.parent.mkdir(parents=True, exist_ok=True)
            password_file.write_text(password + '\n')
            password_file.chmod(0o600)

            logger.info('Superadmin %s created', username, extra={'user': username})

        # The password itself is never printed, because output ends up in logs.
        self.stdout.write(
            self.style.SUCCESS(
                f'Superadmin "{username}" created. ' f'Password written to {password_file}'
            )
        )
