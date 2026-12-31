import logging

from django.contrib import admin
from django.db import DatabaseError, connection
from django.http import FileResponse, JsonResponse
from django.urls import include, path, re_path
from django.conf import settings
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from api.media_storage import media_file

from .errors import handler400, handler403, handler404, handler500  # noqa: F401 - Django looks for these names here

logger = logging.getLogger(__name__)


@require_safe
def api_root(request):
    return JsonResponse({
        "message": "Smart Doorstep API is running.",
        "status": "ok",
        "routes": ["/api/health-check/", "/api/auth/login/", "/api/auth/google/"],
    })


@require_safe
def favicon(request):
    """The logo for browser tabs showing backend pages (the API root, the Django admin, invoice PDFs)."""
    response = FileResponse(open(settings.BASE_DIR / "api" / "assets" / "favicon.ico", "rb"), content_type="image/x-icon")
    response["Cache-Control"] = "public, max-age=86400"
    return response


def website(request):
    """
    Any address that is not the API: the React app, which then shows the right page itself
    (/app/track, /login/driver, ...). Only used when the built website is present.
    """
    response = FileResponse(open(settings.FRONTEND_DIST / "index.html", "rb"), content_type="text/html")
    response["Cache-Control"] = "no-cache"  # always the latest build; the hashed assets are cached instead
    return response


@require_safe
@never_cache
def health(request):
    """
    For uptime monitors: 200 when the server and its database work, 503 when the database doesn't.
    (/api/health-check/ doesn't look at the database: hosts restart the server when that one fails,
    and restarting doesn't help against a database problem.)
    """
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except DatabaseError:
        logger.exception("Health check: the database is not answering")
        return JsonResponse({"status": "error", "database": "unavailable"}, status=503)
    return JsonResponse({"status": "ok", "database": "ok"})


urlpatterns = [
    re_path(r'^health/?$', health, name='health'),
    path('favicon.ico', favicon, name='favicon'),
    # The Django admin site (database tables: users, coupons, service packages). Not at /admin/,
    # because that address belongs to the website's admin area.
    path('django-admin/', admin.site.urls),
    path('api/', include('api.urls')),
    # Uploaded photos and videos (signed links only)
    re_path(r'^media/(?P<path>.*)$', media_file, name='media_file'),
]

if settings.SERVE_FRONTEND:
    urlpatterns += [re_path(r'^(?!api/|django-admin/|media/|static/|health/?$).*$', require_safe(website), name='website')]
else:
    urlpatterns += [path('', api_root, name='api_root')]
