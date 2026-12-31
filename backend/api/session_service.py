"""
Sign-in sessions. The short-lived access token goes to the page, which keeps it in memory. The
week-long refresh token goes only into an HttpOnly cookie, so no script on the page can read it.
A session ends on sign-out (its id is stored in RevokedSession) or when the password changes (every
token carries a fingerprint of the password hash; see CHECK_REVOKE_TOKEN in settings).
"""
from datetime import datetime, timezone as dt_timezone

from django.conf import settings
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.utils import get_md5_hash_password

from .models import RevokedSession, User

COOKIE_NAME = "doorstep_refresh"
COOKIE_PATH = "/api/auth/"


def set_refresh_cookie(response, refresh) -> None:
    response.set_cookie(
        COOKIE_NAME,
        str(refresh),
        max_age=int(api_settings.REFRESH_TOKEN_LIFETIME.total_seconds()),
        path=COOKIE_PATH,
        httponly=True,
        secure=not settings.DEBUG,  # local development runs on plain http
        samesite="Strict",  # never sent by requests other sites start, so it needs no CSRF token
    )


def clear_refresh_cookie(response) -> None:
    response.delete_cookie(COOKIE_NAME, path=COOKIE_PATH, samesite="Strict")


def session_from_request(request):
    """The valid refresh token in the request's cookie, or None."""
    try:
        refresh = RefreshToken(request.COOKIES.get(COOKIE_NAME, ""))
    except TokenError:  # missing, expired or tampered with
        return None
    if RevokedSession.objects.filter(jti=refresh["jti"]).exists():
        return None
    user = User.objects.filter(pk=refresh.get(api_settings.USER_ID_CLAIM), is_active=True).first()
    fingerprint = str(refresh.get(api_settings.REVOKE_TOKEN_CLAIM) or "")
    if not user or not constant_time_compare(fingerprint, get_md5_hash_password(user.password)):
        return None
    return refresh


def end_session(request) -> None:
    refresh = session_from_request(request)
    RevokedSession.objects.filter(expires_at__lt=timezone.now()).delete()  # expired by themselves
    if refresh:
        expires_at = datetime.fromtimestamp(refresh["exp"], tz=dt_timezone.utc)
        RevokedSession.objects.get_or_create(jti=refresh["jti"], defaults={"expires_at": expires_at})
