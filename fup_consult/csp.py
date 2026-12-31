"""Content Security Policy. Django 5.2 has no built-in support for it."""

import secrets
from collections.abc import Callable

from django.http import HttpRequest, HttpResponse

_CDN = "https://cdn.jsdelivr.net/npm"
_ASSETS = f"{_CDN}/bootstrap@5.3.0/ {_CDN}/bootstrap-icons@1.10.0/"
# Exceptions: the pinned CDN packages, data: images used by Bootstrap's CSS, and
# style="" attributes in the templates. Inline <script> and <style> need the nonce.
POLICY = (
    "default-src 'self'; "
    "script-src 'self' " + _ASSETS + " 'nonce-{nonce}'; "
    "style-src 'self' " + _ASSETS + " 'nonce-{nonce}'; "
    "style-src-attr 'unsafe-inline'; "
    "font-src 'self' " + _ASSETS + "; "
    "img-src 'self' data:; connect-src 'self'; object-src 'none'; "
    "base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)


class ContentSecurityPolicyMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        nonce = secrets.token_urlsafe(16)
        request.csp_nonce = nonce  # type: ignore[attr-defined]
        response = self.get_response(request)
        response.headers.setdefault("Content-Security-Policy", POLICY.format(nonce=nonce))
        return response
