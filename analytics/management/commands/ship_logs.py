import time

from django.conf import settings
from django.core.management.base import BaseCommand
from elasticsearch import ApiError, Elasticsearch, TransportError

from analytics import shipping


class Command(BaseCommand):
    help = 'Sends new lines of app.log to Elasticsearch every LOG_SHIP_INTERVAL seconds.'

    def add_arguments(self, parser):
        parser.add_argument('--once', action='store_true', help='Send the new lines once and stop.')

    def handle(self, *args, once=False, **options):
        # No retries inside the client: the next round is the retry, and the client's own
        # retries would wait about 15 seconds and print a traceback for each attempt
        es = Elasticsearch(settings.ELASTICSEARCH_URL, max_retries=0)
        while True:
            self.ship(es)
            if once:
                return
            time.sleep(settings.LOG_SHIP_INTERVAL)

    def ship(self, es):
        # Written to the console, not logged: app.log is what we're sending,
        # so lines about sending it would be sent too, again and again
        try:
            sent, rejected = shipping.ship(
                es,
                settings.LOG_DIR / 'app.log',
                settings.LOG_DIR / '.ship_state.json',
                settings.LOG_INDEX,
            )
        except (shipping.ElasticsearchUnavailable, ApiError, TransportError) as error:
            self.stderr.write(f'Elasticsearch is not available, will try again: {error}')
            return
        for document in rejected:
            self.stderr.write(f'Elasticsearch rejected a line: {document.get("error")}')
        if sent:
            self.stdout.write(f'Sent {sent} lines')
