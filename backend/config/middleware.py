import logging
import secrets
import time

from django.http import HttpResponseBadRequest
from django.middleware.gzip import GZipMiddleware

from .logs import request_id

access_log = logging.getLogger("access")

PERMISSIONS_POLICY = (
    'geolocation=(self), camera=(self), microphone=(), usb=(), '
    'payment=(self "https://api.razorpay.com" "https://checkout.razorpay.com")'
)
LOGGED_PATHS = ("/api/", "/django-admin/", "/media/", "/health")


class RequestLogMiddleware:
    """
    One log line per request. It has the address pattern (e.g. api/bookings/<str:pk>/), not the real
    address, because addresses can hold tokens, search text and map positions. The X-Request-ID in
    the response, also shown in error messages, finds the matching lines.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        reset = request_id.set(secrets.token_hex(8))
        started = time.monotonic()
        try:
            response = self.get_response(request)
            response.headers["X-Request-ID"] = request_id.get()
            if request.path.startswith(LOGGED_PATHS):
                self.log(request, response, started)
            return response
        finally:
            request_id.reset(reset)

    @staticmethod
    def log(request, response, started):
        from api.models import User

        user = getattr(request, "user", None)
        level = logging.ERROR if response.status_code >= 500 else logging.INFO
        access_log.log(level, "request", extra={"data": {
            "method": request.method,
            "route": request.resolver_match.route if request.resolver_match else "(unknown)",
            "status": response.status_code,
            "ms": round((time.monotonic() - started) * 1000),
            # Only when already known; looking at a not yet loaded session user would query the database
            "user_id": user.pk if type(user) is User else None,
        }})


class SecurityHeadersMiddleware:
    """
    Headers Django doesn't set itself. Early in MIDDLEWARE, so they also cover the website files
    that WhiteNoise serves before the other middleware run.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if "\x00" in request.path:  # PostgreSQL refuses this character, which would be a server error
            return HttpResponseBadRequest("Bad request")
        response = self.get_response(request)
        response.headers.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        if request.path.startswith("/api/"):
            # Personal data must not stay in the cache of a shared computer
            response.headers.setdefault("Cache-Control", "no-store")
        return response


class CompressApiMiddleware(GZipMiddleware):
    """Compresses JSON (about 10 times smaller). Website files are compressed when they are built."""

    def process_response(self, request, response):
        if response.headers.get("Content-Type", "").startswith("application/json"):
            return super().process_response(request, response)
        return response
