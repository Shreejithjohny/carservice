"""
"Do this once", for buttons that must not act twice. The website sends a random Idempotency-Key with
the request. If the answer gets lost and the request is sent again with the same key, the person gets
the first answer again and nothing happens a second time.
"""
import hashlib
from datetime import timedelta
from functools import wraps

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.utils import json

from .models import IdempotencyKey

KEEP = timedelta(hours=24)
# A request still running after this long died with its server; its key may be used again
ABANDONED = timedelta(minutes=2)


def _claim(user, key, fingerprint):
    """(row, None) when this request should run, or (None, response) when it must not."""
    now = timezone.now()
    IdempotencyKey.objects.filter(user=user, created_at__lt=now - KEEP).delete()
    IdempotencyKey.objects.filter(user=user, key=key, status_code=None, created_at__lt=now - ABANDONED).delete()
    try:
        with transaction.atomic():
            return IdempotencyKey.objects.create(user=user, key=key, fingerprint=fingerprint), None
    except IntegrityError:
        row = IdempotencyKey.objects.filter(user=user, key=key).first()
    if row and row.fingerprint != fingerprint:
        return None, Response({"error": "This Idempotency-Key was already used for a different request."}, status=422)
    if row is None or row.status_code is None:
        return None, Response(
            {"error": "This request is already being processed. Please wait a moment."}, status=409, headers={"Retry-After": "2"}
        )
    return None, Response(row.response, status=row.status_code, headers={"Idempotent-Replay": "true"})


def idempotent(view):
    """Goes directly above the view function, below the permission decorators."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        key = request.headers.get("Idempotency-Key", "").strip()
        if request.method != "POST" or not key:
            return view(request, *args, **kwargs)
        if len(key) > 64:
            return Response({"error": "Idempotency-Key is too long."}, status=400)
        body = JSONRenderer().render(request.data)
        row, answer = _claim(request.user, key, hashlib.sha256(request.path.encode() + b"\n" + body).hexdigest())
        if answer is not None:
            return answer
        try:
            # The change and the stored answer are saved together, or not at all
            with transaction.atomic():
                response = view(request, *args, **kwargs)
                if 200 <= response.status_code < 300:
                    row.status_code = response.status_code
                    row.response = json.loads(JSONRenderer().render(response.data))
                    row.save(update_fields=["status_code", "response"])
        except Exception:
            row.delete()
            raise
        if row.status_code is None:  # refused, e.g. a full time slot: the person may correct it and try again
            row.delete()
        return response

    return wrapper
