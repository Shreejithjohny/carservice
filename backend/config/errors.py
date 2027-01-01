"""
What a caller sees when something goes wrong: always JSON with an "error" sentence, never a stack
trace, SQL or a file path. The details go to the log under the same request id.
"""
import logging

from django.db import IntegrityError, InterfaceError, OperationalError
from django.http import JsonResponse
from django.views import defaults
from redis.exceptions import RedisError
from rest_framework.response import Response
from rest_framework.views import exception_handler, set_rollback

from .logs import request_id

logger = logging.getLogger("api.errors")

SERVER_ERROR = "Something went wrong on our side. Please try again."
BUSY = "The service is busy right now. Please try again in a moment."


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is not None:
        if isinstance(response.data, dict) and "detail" in response.data:
            response.data.setdefault("error", response.data["detail"])  # one key for every error
        return response

    set_rollback()
    body = {"request_id": request_id.get()}
    if isinstance(exc, IntegrityError):  # e.g. the same record was created twice at the same moment
        logger.warning("Conflicting change", exc_info=exc)
        return Response({"error": "This was changed or created by someone else at the same time. Please reload.", **body}, status=409)
    if isinstance(exc, (OperationalError, InterfaceError, RedisError)):  # unreachable, overloaded or timed out
        logger.error("Database or Redis problem", exc_info=exc)
        return Response({"error": BUSY, **body}, status=503, headers={"Retry-After": "5"})
    logger.error("Unhandled error", exc_info=exc)
    return Response({"error": SERVER_ERROR, **body}, status=500)


def _page(status, message, default):
    def view(request, *args, **kwargs):
        if request.path.startswith("/api/"):
            return JsonResponse({"error": message, "request_id": request_id.get()}, status=status)
        return default(request, *args, **kwargs)

    return view


handler400 = _page(400, "Bad request.", defaults.bad_request)
handler403 = _page(403, "You are not allowed to do this.", defaults.permission_denied)
handler404 = _page(404, "Not found.", defaults.page_not_found)
handler500 = _page(500, SERVER_ERROR, defaults.server_error)
