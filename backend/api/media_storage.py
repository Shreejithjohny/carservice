"""
Uploaded photos and videos show people's cars, number plates and homes, so their links are signed
and stop working after about 12 hours. The API only hands a link to someone allowed to see the file.
(<img> and <video> tags can't send the sign-in token, so the link itself carries the permission.)
"""
import time
from urllib.parse import urlencode

from django.conf import settings
from django.core import signing
from django.core.files.storage import FileSystemStorage
from django.http import Http404
from django.utils.crypto import constant_time_compare
from django.views.decorators.http import require_safe
from django.views.static import serve

HOUR = 3600
VALID_HOURS = 12


def _signature(name: str, expires: int) -> str:
    return signing.Signer(salt="media-link").signature(f"{expires}:{name}")


class SignedMediaStorage(FileSystemStorage):
    def url(self, name):
        name = str(name).replace("\\", "/")
        # Rounded to the hour, so a page that reloads its data gets the same, browser-cached link
        expires = (int(time.time()) // HOUR + 1 + VALID_HOURS) * HOUR
        return f"{super().url(name)}?{urlencode({'e': expires, 's': _signature(name, expires)})}"


@require_safe
def media_file(request, path):
    expires = request.GET.get("e", "")
    valid = (
        expires.isascii() and expires.isdigit() and len(expires) <= 12
        and constant_time_compare(request.GET.get("s", ""), _signature(path, int(expires)))
        and int(expires) > time.time()
    )
    if not valid:
        raise Http404("Not found")
    response = serve(request, path, document_root=settings.MEDIA_ROOT)
    response["Cache-Control"] = "private, max-age=3600"
    response["X-Content-Type-Options"] = "nosniff"
    return response
