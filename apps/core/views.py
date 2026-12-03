"""JSON versions of Django's 404/500 pages, so even non-API URLs keep the error format."""

from django.http import JsonResponse


def not_found(request, exception=None):
    return JsonResponse({"error": "not_found", "detail": "Not found."}, status=404)


def server_error(request):
    return JsonResponse({"error": "server_error", "detail": "Internal server error."}, status=500)
