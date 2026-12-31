"""Who may run lookups and see results: this computer, or a signed-in staff member."""

from collections.abc import Callable
from functools import wraps
from typing import Any

from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponseBase

from fup_consult.models import BatchJob

LOOPBACK = {"127.0.0.1", "::1"}


def local_or_staff(view: Callable[..., HttpResponseBase]) -> Callable[..., HttpResponseBase]:
    @wraps(view)
    def wrapper(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponseBase:
        local = settings.OSCE_ALLOW_LOOPBACK and request.META.get("REMOTE_ADDR") in LOOPBACK
        if local or (request.user.is_active and request.user.is_staff):
            return view(request, *args, **kwargs)
        return redirect_to_login(request.get_full_path(), settings.LOGIN_URL)

    return wrapper


def visible_batches(request: HttpRequest) -> "QuerySet[BatchJob]":
    """Superusers see every job, staff their own, the unsigned local visitor the ownerless."""
    user = request.user
    if user.is_authenticated:
        if user.is_superuser:
            return BatchJob.objects.all()
        if user.is_staff:
            return BatchJob.objects.filter(owner=user)
    return BatchJob.objects.filter(owner__isnull=True)
