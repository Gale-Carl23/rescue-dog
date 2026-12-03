from django.conf import settings


class SecurityHeadersMiddleware:
    """Extra headers Django doesn't set on its own.

    - Permissions-Policy: turns off browser features the API never uses.
    - Cache-Control: no-store on API responses. They can differ per user (exact locations,
      reporter contact details), so neither the browser nor a shared proxy may keep a copy.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.headers.setdefault("Permissions-Policy", settings.PERMISSIONS_POLICY)
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response
