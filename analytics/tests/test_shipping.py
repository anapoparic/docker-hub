import json
import os
import shutil
import tempfile
from pathlib import Path
from unittest import TestCase, mock

from analytics import shipping

INDEX = 'test-logs'


class FakeElasticsearch:
    """Records bulk requests and answers with the given status for every document."""

    def __init__(self, status=201):
        self.status = status
        self.requests = []
        self.indices = mock.Mock()
        self.indices.exists.return_value = True

    def bulk(self, operations):
        self.requests.append(operations)
        statuses = (
            self.status if isinstance(self.status, list) else [self.status] * (len(operations) // 2)
        )
        return {
            'errors': any(status >= 300 for status in statuses),
            'items': [{'index': {'status': status, 'error': 'x'}} for status in statuses],
        }

    def documents(self):
        return [op for request in self.requests for op in request[1::2]]

    def ids(self):
        return [op['index']['_id'] for request in self.requests for op in request[::2]]


def line(message, level='INFO'):
    return json.dumps({'timestamp': '2026-12-30T10:00:00.000Z', 'level': level, 'message': message})


class ShipTests(TestCase):
    def setUp(self):
        directory = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, directory)
        self.log = Path(directory) / 'app.log'
        self.state = Path(directory) / '.ship_state.json'

    def write(self, text, mode='a'):
        with open(self.log, mode, encoding='utf-8') as log:
            log.write(text)

    def ship(self, es):
        return shipping.ship(es, self.log, self.state, INDEX)

    def messages(self, es):
        return [document['message'] for document in es.documents()]

    def test_sends_each_line_as_a_document(self):
        self.write(line('first') + '\n' + line('second', 'WARNING') + '\n')
        es = FakeElasticsearch()

        self.assertEqual(self.ship(es), (2, []))
        self.assertEqual(self.messages(es), ['first', 'second'])
        self.assertEqual(es.documents()[1]['level'], 'WARNING')
        self.assertEqual(es.requests[0][0]['index']['_index'], INDEX)

    def test_next_run_sends_only_new_lines(self):
        self.write(line('first') + '\n')
        self.ship(FakeElasticsearch())
        self.write(line('second') + '\n')
        es = FakeElasticsearch()

        self.ship(es)

        self.assertEqual(self.messages(es), ['second'])

    def test_nothing_new_sends_nothing(self):
        self.write(line('first') + '\n')
        self.ship(FakeElasticsearch())
        es = FakeElasticsearch()

        self.assertEqual(self.ship(es), (0, []))
        self.assertEqual(es.requests, [])

    def test_line_still_being_written_waits_for_the_next_run(self):
        self.write(line('first') + '\n' + '{"level": "INFO", "mess')
        es = FakeElasticsearch()
        self.ship(es)
        self.assertEqual(self.messages(es), ['first'])

        self.write('age": "second"}\n')
        es = FakeElasticsearch()
        self.ship(es)
        self.assertEqual(self.messages(es), ['second'])

    def test_missing_log_sends_nothing(self):
        es = FakeElasticsearch()
        self.assertEqual(self.ship(es), (0, []))
        self.assertFalse(self.state.exists())

    def test_creates_index_with_mapping_when_missing(self):
        es = FakeElasticsearch()
        es.indices.exists.return_value = False

        self.ship(es)

        es.indices.create.assert_called_once_with(
            index=INDEX, settings=shipping.INDEX_SETTINGS, mappings=shipping.INDEX_MAPPINGS
        )

    def test_unavailable_elasticsearch_keeps_the_offset(self):
        self.write(line('first') + '\n')
        with self.assertRaises(shipping.ElasticsearchUnavailable):
            self.ship(FakeElasticsearch(status=429))
        self.assertFalse(self.state.exists())

        es = FakeElasticsearch()
        self.ship(es)
        self.assertEqual(self.messages(es), ['first'])

    def test_connection_error_keeps_the_offset(self):
        self.write(line('first') + '\n')
        es = FakeElasticsearch()
        es.bulk = mock.Mock(side_effect=ConnectionError)

        with self.assertRaises(ConnectionError):
            self.ship(es)

        self.assertFalse(self.state.exists())

    def test_server_error_for_one_document_retries_the_whole_batch(self):
        self.write(line('first') + '\n' + line('second') + '\n')
        with self.assertRaises(shipping.ElasticsearchUnavailable):
            self.ship(FakeElasticsearch(status=[201, 503]))

        es = FakeElasticsearch()
        self.ship(es)
        self.assertEqual(self.messages(es), ['first', 'second'])

    def test_invalid_document_is_skipped(self):
        self.write(line('bad') + '\n' + line('good') + '\n')

        sent, rejected = self.ship(FakeElasticsearch(status=[400, 201]))

        self.assertEqual((sent, len(rejected)), (2, 1))
        es = FakeElasticsearch()
        self.assertEqual(self.ship(es), (0, []))

    def test_sending_again_uses_the_same_ids(self):
        self.write(line('first') + '\n' + line('first') + '\n')
        first = FakeElasticsearch()
        self.ship(first)
        self.state.unlink()  # e.g. a crash after sending, before the offset was saved

        again = FakeElasticsearch()
        self.ship(again)

        self.assertEqual(first.ids(), again.ids())
        # Two identical lines are still two documents, because they are at different places
        self.assertEqual(len(set(first.ids())), 2)

    def test_replaced_log_is_read_from_the_beginning(self):
        self.write(line('old one') + '\n' + line('old two') + '\n')
        self.ship(FakeElasticsearch())
        os.remove(self.log)
        self.write(line('new') + '\n')
        es = FakeElasticsearch()

        self.ship(es)

        self.assertEqual(self.messages(es), ['new'])

    def test_emptied_log_is_read_from_the_beginning(self):
        self.write(line('old one') + '\n' + line('old two') + '\n')
        self.ship(FakeElasticsearch())
        self.write(line('new') + '\n', mode='w')
        es = FakeElasticsearch()

        self.ship(es)

        self.assertEqual(self.messages(es), ['new'])

    def test_line_that_is_not_json_is_sent_as_text(self):
        self.write('not json at all\n')
        es = FakeElasticsearch()

        self.ship(es)

        document = es.documents()[0]
        self.assertEqual(document['level'], 'UNKNOWN')
        self.assertEqual(document['message'], 'not json at all')
        self.assertTrue(document['timestamp'].endswith('Z'))

    def test_carriage_return_inside_a_line_does_not_split_it(self):
        self.write('broken\rline\n' + line('next') + '\n')
        es = FakeElasticsearch()

        self.assertEqual(self.ship(es), (2, []))
        self.assertEqual(self.messages(es), ['broken\rline', 'next'])

    def test_blank_lines_are_skipped(self):
        self.write('\n' + line('first') + '\n\n')
        es = FakeElasticsearch()
        self.assertEqual(self.ship(es), (1, []))

    def test_large_backlog_is_sent_in_several_requests(self):
        self.write((line('x' * 100) + '\n') * 30)
        es = FakeElasticsearch()

        with mock.patch.object(shipping, 'MAX_BATCH_BYTES', 1000):
            sent, _ = self.ship(es)

        self.assertEqual(sent, 30)
        self.assertGreater(len(es.requests), 1)
        self.assertEqual(len(set(es.ids())), 30)

    def test_line_longer_than_a_batch_does_not_block_the_log(self):
        self.write('y' * 250 + '\n' + line('after') + '\n')
        es = FakeElasticsearch()

        with mock.patch.object(shipping, 'MAX_BATCH_BYTES', 100):
            self.ship(es)

        # The long line arrives in pieces as plain text, and the log goes on after it
        self.assertEqual(''.join(self.messages(es)[:-1]), 'y' * 250)
        self.assertEqual(self.messages(es)[-1], 'after')
