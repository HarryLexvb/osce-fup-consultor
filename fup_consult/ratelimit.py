"""Fixed one-minute request limits per user or address, counted in each web process."""

from collections.abc import Callable
from functools import wraps
from typing import Any

from django.conf import settings
from django.core.cache import cache
from django.http import HttpRequest, HttpResponse, HttpResponseBase, JsonResponse

View = Callable[..., HttpResponseBase]
MESSAGE = "Demasiadas solicitudes. Espere un minuto e intente nuevamente."


def rate_limit(scope: str, setting: str, *, json: bool = False) -> Callable[[View], View]:
    """Limit POSTs and data lookups; ``setting`` names the per-minute allowance (0 = off)."""

    def decorator(view: View) -> View:
        @wraps(view)
        def wrapper(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponseBase:
            limit = getattr(settings, setting)
            if limit and (request.method == "POST" or scope == "lookup"):
                user = getattr(request, "user", None)
                who = user.pk if user and user.is_authenticated else None
                key = f"rate:{scope}:{who or request.META.get('REMOTE_ADDR')}"
                cache.add(key, 0, 60)
                if cache.incr(key) > limit:
                    response: HttpResponse = (
                        JsonResponse({"success": False, "error": MESSAGE}, status=429)
                        if json
                        else HttpResponse(MESSAGE, status=429, content_type="text/plain")
                    )
                    response["Retry-After"] = "60"
                    return response
            return view(request, *args, **kwargs)

        return wrapper

    return decorator
