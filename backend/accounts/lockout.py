import logging

from django.http import JsonResponse

logger = logging.getLogger("rescuedog.security")


def lockout_response(request, original_response, credentials):
    """JSON answer for django-axes lockouts (the default is an HTML page)."""
    # The email is left out of the log on purpose (axes logs a masked record of the attempt).
    logger.warning("Login lockout triggered from %s", request.META.get("REMOTE_ADDR"))
    return JsonResponse(
        {
            "detail": "Too many failed login attempts. Try again in an hour, or reset your password.",
            "code": "locked_out",
        },
        status=429,
    )
