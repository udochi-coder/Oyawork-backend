import logging

from django.db import InterfaceError, OperationalError
from django.http import JsonResponse

logger = logging.getLogger("oyawork.db")


class DatabaseUnavailableMiddleware:
    """Answer API calls with 503 + a clear message when the database can't be reached,
    instead of a generic 500, and log why the connection failed."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        if not request.path.startswith("/api/"):
            return None
        if isinstance(exception, (OperationalError, InterfaceError)) and _is_connection_error(exception):
            logger.error("Database unavailable on %s %s: %s", request.method, request.path, exception)
            return JsonResponse(
                {"error": "The service is temporarily unavailable. Please try again in a minute."},
                status=503,
            )
        return None


def _is_connection_error(exc):
    # OperationalError also covers things like lock timeouts on a working connection;
    # only treat connection failures as an outage.
    text = str(exc).lower()
    markers = ("connection", "could not translate host", "timeout expired", "ssl", "password authentication",
               "tenant or user not found", "server closed", "no such host", "network is unreachable")
    return isinstance(exc, InterfaceError) or any(m in text for m in markers)
