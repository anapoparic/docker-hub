"""JSON log format, one event per line, for Elasticsearch."""

import json
import logging
from datetime import datetime, timezone

# Attributes that every log record has. Anything else was passed with `extra=`
# and becomes its own JSON field (e.g. user, path, status).
STANDARD_ATTRIBUTES = set(vars(logging.makeLogRecord({}))) | {'message', 'asctime'}


class JsonFormatter(logging.Formatter):
    def format(self, record):
        entry = {
            'timestamp': datetime.fromtimestamp(record.created, tz=timezone.utc)
            .isoformat(timespec='milliseconds')
            .replace('+00:00', 'Z'),
            'level': record.levelname,
            'logger': record.name,
            'message': record.getMessage(),
        }
        for key, value in vars(record).items():
            if key not in STANDARD_ATTRIBUTES and not key.startswith('_'):
                entry[key] = value
        if record.exc_info:
            entry['exception'] = self.formatException(record.exc_info)
        # default=str: values that JSON doesn't know (e.g. a request object) are written as text
        return json.dumps(entry, ensure_ascii=False, default=str)
