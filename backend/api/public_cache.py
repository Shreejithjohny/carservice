"""
Caches the lists every visitor loads (car catalogue, service packages, service centers).

The lists are kept in each web worker's memory. A version number in the shared cache is part of
their key; saving or deleting any record behind them changes that number (see `connect`), so every
worker drops its old copy at once. Changes made around Django's save() show after 5 minutes.
"""
import logging
import secrets

from django.conf import settings
from django.core.cache import cache, caches
from django.db import transaction
from django.db.models.signals import post_delete, post_save
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)

VERSION_KEY = "public-lists:version"


def _version() -> str:
    return cache.get_or_set(VERSION_KEY, lambda: secrets.token_hex(8), None)


def _changed(**kwargs) -> None:
    # After the commit: before it, another request could still read and store the old data
    transaction.on_commit(_set_new_version, robust=True)


def _set_new_version() -> None:
    cache.set(VERSION_KEY, secrets.token_hex(8), None)


def cached_public(name: str, build):
    if not settings.PUBLIC_LIST_CACHE_SECONDS:
        return build()
    try:
        key = f"public-lists:{_version()}:{name}"  # read first: a change while building must win
    except RedisError:
        logger.exception("Redis is not answering; reading %s from the database", name)
        return build()
    data = caches["local"].get(key)
    if data is None:
        data = build()
        caches["local"].set(key, data, settings.PUBLIC_LIST_CACHE_SECONDS)
    return data


def connect() -> None:
    from . import models

    for model in (
        models.CarBrand, models.CarModel, models.CarVariant, models.ServiceType, models.ServiceCenter, models.ServiceReview,
    ):
        post_save.connect(_changed, sender=model, dispatch_uid=f"public-lists-save-{model.__name__}")
        post_delete.connect(_changed, sender=model, dispatch_uid=f"public-lists-delete-{model.__name__}")
