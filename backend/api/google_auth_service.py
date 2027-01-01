"""
"Sign in with Google": checks the ID token (the `credential`) that Google's sign-in button gives
the browser. The token is verified with Google's public keys by the official google-auth library:
signature, expiry, issuer, and that it was issued for this app's client ID (GOOGLE_CLIENT_ID).
"""
import re
import threading
import time

from google.auth import exceptions as google_exceptions
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

from . import external


class GoogleSignInError(Exception):
    """The credential is invalid, expired, for another app, or has no verified email."""


class GoogleUnavailableError(Exception):
    """Google's keys could not be fetched (network problem); worth retrying."""


_keys_lock = threading.Lock()
_keys: dict = {}  # address -> (good until, response)


def _download(url, method="GET", body=None, headers=None, **kwargs):
    """
    How google-auth fetches Google's public keys. By default it downloads them for every sign-in and
    waits up to two minutes; here they are kept for as long as Google allows, at most an hour.
    """
    with _keys_lock:
        until, response = _keys.get(url, (0, None))
    if response is not None and time.monotonic() < until:
        return response

    def get():
        try:
            answer = google_requests.Request()(url, method=method, body=body, headers=headers, timeout=5)
        except google_exceptions.TransportError as exc:
            raise external.TransientError(type(exc).__name__) from None
        if answer.status >= 500:
            raise external.TransientError(f"HTTP {answer.status}")
        return answer

    try:
        response = external.call("google-keys", get, attempts=2)
    except external.ExternalServiceError as exc:
        raise google_exceptions.TransportError(str(exc)) from exc
    max_age = re.search(r"max-age=(\d+)", response.headers.get("Cache-Control", ""))
    if response.status == 200 and max_age:
        with _keys_lock:
            _keys[url] = (time.monotonic() + min(int(max_age[1]), 3600), response)
    return response


def verify_google_credential(credential: str, client_id: str) -> dict:
    """Returns the token's claims (email, given_name, family_name, ...) or raises."""
    try:
        claims = id_token.verify_oauth2_token(credential, _download, client_id, clock_skew_in_seconds=10)
    except google_exceptions.TransportError as exc:
        raise GoogleUnavailableError(str(exc)) from exc
    except ValueError as exc:  # bad signature, expired, wrong audience or issuer, malformed
        raise GoogleSignInError(str(exc)) from exc
    if not claims.get("email") or claims.get("email_verified") is not True:
        raise GoogleSignInError("Google account has no verified email address")
    return claims
