"""Reject oversized requests before anything, including the CSRF check, reads them."""

from collections.abc import Callable

from django.conf import settings
from django.http import HttpRequest, HttpResponse

MULTIPART_ALLOWANCE = 64 * 1024


class RequestSizeLimitMiddleware:
    """Django spools uploaded files to disk without a size limit of its own."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        declared = request.META.get("CONTENT_LENGTH") or "0"
        limit = settings.BATCH_MAX_UPLOAD_BYTES + MULTIPART_ALLOWANCE
        # Django reads no body at all when the length is missing or not a number.
        if declared.isascii() and declared.isdigit() and int(declared) > limit:
            return HttpResponse(
                "La solicitud es demasiado grande", status=413, content_type="text/plain"
            )
        return self.get_response(request)
