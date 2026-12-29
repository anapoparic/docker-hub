import json
import logging
import sys
from unittest import TestCase

from config.log_formatters import JsonFormatter


class JsonFormatterTests(TestCase):

    def setUp(self):
        self.formatter = JsonFormatter()

    def make_record(self, message='Hello', args=(), level=logging.INFO, exc_info=None, **extra):
        record = logging.LogRecord('test.logger', level, __file__, 1, message, args, exc_info)
        record.__dict__.update(extra)
        return record

    def format(self, record):
        output = self.formatter.format(record)
        self.assertNotIn('\n', output, 'Each event must be exactly one line.')
        return json.loads(output)

    def test_basic_fields(self):
        entry = self.format(self.make_record(level=logging.WARNING))

        self.assertEqual(entry['level'], 'WARNING')
        self.assertEqual(entry['logger'], 'test.logger')
        self.assertEqual(entry['message'], 'Hello')

    def test_timestamp_is_iso_8601_in_utc(self):
        record = self.make_record()
        record.created = 0  # 1 January 1970, 00:00 UTC

        self.assertEqual(self.format(record)['timestamp'], '1970-01-01T00:00:00.000Z')

    def test_message_arguments_are_filled_in(self):
        entry = self.format(self.make_record('User %s logged in', args=('ana',)))

        self.assertEqual(entry['message'], 'User ana logged in')

    def test_quotes_and_new_lines_stay_valid_json(self):
        entry = self.format(self.make_record('Name "ana"\nsecond line'))

        self.assertEqual(entry['message'], 'Name "ana"\nsecond line')

    def test_extra_values_become_fields(self):
        entry = self.format(self.make_record(user='ana', status=200))

        self.assertEqual(entry['user'], 'ana')
        self.assertEqual(entry['status'], 200)

    def test_standard_record_attributes_are_left_out(self):
        entry = self.format(self.make_record())

        for attribute in ('lineno', 'pathname', 'process', 'args', 'msg'):
            self.assertNotIn(attribute, entry)

    def test_exception_is_one_field(self):
        try:
            raise ValueError('Something broke')
        except ValueError:
            record = self.make_record(level=logging.ERROR, exc_info=sys.exc_info())

        entry = self.format(record)

        self.assertIn('ValueError: Something broke', entry['exception'])
        self.assertIn('Traceback', entry['exception'])

    def test_values_json_does_not_know_are_written_as_text(self):
        entry = self.format(self.make_record(request=object()))

        self.assertIn('object object at', entry['request'])

    def test_non_ascii_letters_are_kept(self):
        output = self.formatter.format(self.make_record('Poparić'))

        self.assertIn('Poparić', output)
