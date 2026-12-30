import logging
import time

logger = logging.getLogger(__name__)


class RequestLoggingMiddleware:
    """Logs every request: method, path, status, duration, user and IP address."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start = time.monotonic()
        response = self.get_response(request)
        duration_ms = round((time.monotonic() - start) * 1000)

        status = response.status_code
        if status >= 500:
            level = logging.ERROR
        elif status >= 400:
            level = logging.WARNING
        else:
            level = logging.INFO

        user = getattr(request, 'user', None)
        logger.log(
            level,
            '%s %s %s',
            request.method,
            request.path,
            status,
            extra={
                'method': request.method,
                # Only the path, without the query string, so nothing sensitive gets logged
                'path': request.path,
                'status': status,
                'duration_ms': duration_ms,
                'user': user.username if user and user.is_authenticated else '',
                # nginx passes the client's address in X-Real-IP
                'ip': request.META.get('HTTP_X_REAL_IP', request.META.get('REMOTE_ADDR', '')),
            },
        )
        return response
