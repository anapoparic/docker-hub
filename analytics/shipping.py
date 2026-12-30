"""Sends new lines of app.log to Elasticsearch.

How far the log has been sent (a byte offset) is kept in a small state file next to
the log, so each run reads only new lines. The offset moves only after Elasticsearch
has accepted the lines, so nothing is lost while Elasticsearch is down.
"""

import hashlib
import json
import os
from datetime import datetime, timezone

# Read at most this much of the log per request, so a large backlog doesn't fill memory
MAX_BATCH_BYTES = 1024 * 1024

INDEX_SETTINGS = {'number_of_replicas': 0}  # one node, so a replica could never be placed
INDEX_MAPPINGS = {
    # Only these fields are searchable. The rest are stored as they are, so a field
    # with a different type in some log line can't get the line rejected.
    'dynamic': False,
    'properties': {
        'timestamp': {'type': 'date'},
        'level': {'type': 'keyword'},
        'logger': {'type': 'keyword'},
        'message': {'type': 'text'},
    },
}


class ElasticsearchUnavailable(Exception):
    """Elasticsearch didn't accept the batch for now; it will be sent again."""


def ensure_index(es, index):
    if not es.indices.exists(index=index):
        es.indices.create(index=index, settings=INDEX_SETTINGS, mappings=INDEX_MAPPINGS)


def load_state(path):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, ValueError):
        return {'inode': None, 'offset': 0}


def save_state(path, state):
    # Write a temporary file and swap it in, so a crash can't leave half a state file
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(state))
    os.replace(temporary, path)


def read_batch(log_path, state):
    """Returns (offset of the first line, complete new lines, state after them)."""
    try:
        with open(log_path, 'rb') as log:
            stat = os.fstat(log.fileno())
            offset = state['offset']
            # A different or shorter file means the log was replaced: start from the beginning
            if stat.st_ino != state['inode'] or stat.st_size < offset:
                offset = 0
            log.seek(offset)
            data = log.read(MAX_BATCH_BYTES)
    except FileNotFoundError:
        return 0, [], state

    # Only complete lines; a line that is still being written is sent next time
    end = data.rfind(b'\n') + 1
    if end == 0 and len(data) == MAX_BATCH_BYTES:
        end = len(data)  # a single line longer than a batch would otherwise block the log
    lines = data[:end].split(b'\n')  # the empty piece after the last \n is skipped later
    return offset, lines, {'inode': stat.st_ino, 'offset': offset + end}


def to_document(line):
    # removesuffix: on Windows (local development) lines end with \r\n
    text = line.decode('utf-8', errors='replace').removesuffix('\r')
    try:
        document = json.loads(text)
    except ValueError:
        document = None
    if isinstance(document, dict):
        return document
    # Not one of our JSON lines (e.g. cut off): keep it searchable as plain text
    now = datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')
    return {'timestamp': now, 'level': 'UNKNOWN', 'message': text}


def bulk_operations(lines, first_offset, index):
    offset = first_offset
    for line in lines:
        if line.strip():
            # The same line at the same place always gets the same id,
            # so sending it again replaces the document instead of adding a copy
            doc_id = hashlib.sha1(b'%d:%s' % (offset, line)).hexdigest()
            yield {'index': {'_index': index, '_id': doc_id}}
            yield to_document(line)
        offset += len(line) + 1


def send(es, operations):
    """Sends one bulk request and returns the documents Elasticsearch rejected for good."""
    response = es.bulk(operations=operations)
    if not response['errors']:
        return []
    rejected = []
    for item in response['items']:
        result = item['index']
        if result['status'] < 300:
            continue
        if result['status'] != 400:
            # Overloaded, read-only (disk full) or a server error: try again later
            raise ElasticsearchUnavailable(result.get('error'))
        rejected.append(result)  # the document itself is invalid; sending it again won't help
    return rejected


def ship(es, log_path, state_path, index):
    """Sends all new lines. Returns (number of lines sent, rejected documents)."""
    ensure_index(es, index)
    sent, rejected = 0, []
    state = load_state(state_path)
    while True:
        first_offset, lines, new_state = read_batch(log_path, state)
        if new_state == state:
            return sent, rejected
        operations = list(bulk_operations(lines, first_offset, index))
        if operations:
            rejected += send(es, operations)
            sent += len(operations) // 2
        save_state(state_path, new_state)
        state = new_state
