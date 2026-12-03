"""One error format for the whole API: {"error": "<code>", "detail": ...}."""

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from rest_framework import exceptions
from rest_framework.views import exception_handler
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError

ERROR_CODES = [
    (exceptions.ValidationError, "validation_error"),
    (InvalidToken, "token_not_valid"),
    (exceptions.NotAuthenticated, "not_authenticated"),
    (exceptions.AuthenticationFailed, "authentication_failed"),
    (exceptions.PermissionDenied, "permission_denied"),
    (exceptions.NotFound, "not_found"),
    (exceptions.MethodNotAllowed, "method_not_allowed"),
    (exceptions.NotAcceptable, "not_acceptable"),
    (exceptions.UnsupportedMediaType, "unsupported_media_type"),
    (exceptions.ParseError, "parse_error"),
    (exceptions.Throttled, "throttled"),
]


def _error_code(exc: Exception) -> str:
    for exc_class, code in ERROR_CODES:
        if isinstance(exc, exc_class):
            return code
    return getattr(exc, "default_code", "error")


def _detail(exc: exceptions.APIException):
    detail = exc.detail
    if isinstance(exc, exceptions.ValidationError):
        # Serializer errors are already a dict; a bare ValidationError("msg") becomes a list.
        if isinstance(detail, list):
            return {"non_field_errors": detail}
        return detail
    # simplejwt wraps its message in {"detail": ..., "code": ..., "messages": [...]}.
    if isinstance(detail, dict) and "detail" in detail:
        return str(detail["detail"])
    return str(detail) if not isinstance(detail, (list, dict)) else detail


def api_exception_handler(exc, context):
    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, DjangoPermissionDenied):
        exc = exceptions.PermissionDenied()
    elif isinstance(exc, TokenError):
        exc = InvalidToken(str(exc))

    response = exception_handler(exc, context)
    if response is None:
        return None  # unhandled -> Django's 500 handler

    response.data = {"error": _error_code(exc), "detail": _detail(exc)}
    return response
