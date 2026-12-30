from io import StringIO
from pathlib import Path
from unittest import mock

from django.core.management import call_command
from django.test import SimpleTestCase, override_settings
from elasticsearch import ConnectionError

from analytics import shipping

SHIP = 'analytics.management.commands.ship_logs.shipping.ship'


@override_settings(LOG_DIR=Path('/logs'), LOG_INDEX='test-logs', ELASTICSEARCH_URL='http://es:9200')
@mock.patch('analytics.management.commands.ship_logs.Elasticsearch')
class ShipLogsCommandTests(SimpleTestCase):
    def run_once(self):
        stdout, stderr = StringIO(), StringIO()
        call_command('ship_logs', '--once', stdout=stdout, stderr=stderr)
        return stdout.getvalue(), stderr.getvalue()

    def test_sends_app_log_with_the_settings(self, elasticsearch):
        with mock.patch(SHIP, return_value=(3, [])) as ship:
            stdout, stderr = self.run_once()

        elasticsearch.assert_called_once_with('http://es:9200', max_retries=0)
        ship.assert_called_once_with(
            elasticsearch.return_value,
            Path('/logs/app.log'),
            Path('/logs/.ship_state.json'),
            'test-logs',
        )
        self.assertEqual(stdout, 'Sent 3 lines\n')
        self.assertEqual(stderr, '')

    def test_prints_nothing_when_there_is_nothing_new(self, elasticsearch):
        with mock.patch(SHIP, return_value=(0, [])):
            self.assertEqual(self.run_once(), ('', ''))

    def test_unavailable_elasticsearch_is_reported_and_does_not_stop_the_command(
        self, elasticsearch
    ):
        for error in (shipping.ElasticsearchUnavailable('busy'), ConnectionError('refused')):
            with self.subTest(error=error), mock.patch(SHIP, side_effect=error):
                stdout, stderr = self.run_once()

                self.assertEqual(stdout, '')
                self.assertIn('Elasticsearch is not available, will try again', stderr)

    def test_rejected_lines_are_reported(self, elasticsearch):
        rejected = [{'status': 400, 'error': {'type': 'mapper_parsing_exception'}}]
        with mock.patch(SHIP, return_value=(2, rejected)):
            stdout, stderr = self.run_once()

        self.assertEqual(stdout, 'Sent 2 lines\n')
        self.assertIn('mapper_parsing_exception', stderr)

    @override_settings(LOG_SHIP_INTERVAL=7)
    def test_without_once_it_repeats_after_the_interval(self, elasticsearch):
        with (
            mock.patch(SHIP, return_value=(0, [])) as ship,
            mock.patch('time.sleep', side_effect=[None, KeyboardInterrupt]) as sleep,
        ):
            with self.assertRaises(KeyboardInterrupt):
                call_command('ship_logs', stdout=StringIO())

        self.assertEqual(ship.call_count, 2)
        sleep.assert_called_with(7)

    def test_does_not_write_to_the_application_log(self, elasticsearch):
        with mock.patch(SHIP, side_effect=ConnectionError('refused')), self.assertNoLogs():
            self.run_once()
