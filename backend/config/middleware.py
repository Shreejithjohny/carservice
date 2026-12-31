from django.http import HttpResponseBadRequest

PERMISSIONS_POLICY = (
    'geolocation=(self), camera=(self), microphone=(), usb=(), '
    'payment=(self "https://api.razorpay.com" "https://checkout.razorpay.com")'
)


class SecurityHeadersMiddleware:
    """
    Headers Django doesn't set itself. First in MIDDLEWARE, so they also cover the website files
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
