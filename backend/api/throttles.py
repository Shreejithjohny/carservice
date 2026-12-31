"""Request limits. The rates are in settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]."""
from django.core.cache import caches
from rest_framework.throttling import AnonRateThrottle, SimpleRateThrottle, UserRateThrottle


class GeneralAnonThrottle(AnonRateThrottle):
    """
    The high general limits are counted in each worker's memory. Counting them in the shared cache
    would add database work to every request; the strict limits below do use the shared cache.
    """

    cache = caches["local"]


class GeneralUserThrottle(UserRateThrottle):
    cache = caches["local"]


class SignInThrottle(SimpleRateThrottle):
    """Per IP address: slows down trying one password on many accounts, which the lockout can't see."""

    scope = "sign_in"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class RegisterThrottle(SignInThrottle):
    scope = "register"


class PerUserThrottle(SimpleRateThrottle):
    def get_cache_key(self, request, view):
        ident = request.user.pk if request.user and request.user.is_authenticated else self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}


class HandoverCodeThrottle(PerUserThrottle):
    """A new code resets its five tries, so the number of new codes must be limited as well."""

    scope = "handover_code"


class HeavyThrottle(PerUserThrottle):
    """Uploads, PDFs and reports: each one costs the server far more than a normal request."""

    scope = "heavy"


class TrainThrottle(PerUserThrottle):
    scope = "train"


class LocationThrottle(PerUserThrottle):
    """Each uncached lookup can hold a server worker for a second or more."""

    scope = "location"
