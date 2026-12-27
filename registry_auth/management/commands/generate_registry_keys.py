from django.core.management.base import BaseCommand

from registry_auth.keys import certificate_path, generate_key_pair, private_key_path


class Command(BaseCommand):
    help = 'Creates the key pair for signing registry tokens, unless it already exists.'

    def handle(self, *args, **options):
        if generate_key_pair():
            self.stdout.write(
                self.style.SUCCESS(
                    f'Registry token keys created: {private_key_path()} and {certificate_path()}'
                )
            )
        else:
            self.stdout.write('Registry token keys already exist, nothing to do.')
