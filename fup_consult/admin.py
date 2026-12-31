"""
Django admin configuration for fup_consult app.
"""

from typing import Any

from django.contrib import admin
from django.db.models import QuerySet
from django.http import HttpRequest

from fup_consult.models import BatchItem, BatchJob


class OwnedAdmin(admin.ModelAdmin):
    """Staff who are not superusers only reach their own jobs here too."""

    owner_lookup = "owner"

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False  # jobs are only created by uploading a file

    def get_queryset(self, request: HttpRequest) -> QuerySet[Any]:
        queryset = super().get_queryset(request)
        if request.user.is_superuser:
            return queryset
        return queryset.filter(**{self.owner_lookup: request.user})


@admin.register(BatchJob)
class BatchJobAdmin(OwnedAdmin):
    """Admin interface for BatchJob model."""

    list_display = [
        "id",
        "owner",
        "filename",
        "status",
        "total_items",
        "completed_items",
        "failed_items",
        "progress_percentage",
        "created_at",
    ]
    list_filter = ["status", "created_at"]
    search_fields = ["id", "filename"]
    readonly_fields = [
        "id",
        "owner",
        "result_file",
        "created_at",
        "started_at",
        "completed_at",
        "progress_percentage",
        "pending_items_count",
    ]

    fieldsets = (
        ("Información General", {"fields": ("id", "owner", "filename", "status")}),
        (
            "Estadísticas",
            {
                "fields": (
                    "total_items",
                    "completed_items",
                    "failed_items",
                    "pending_items_count",
                    "progress_percentage",
                )
            },
        ),
        ("Fechas", {"fields": ("created_at", "started_at", "completed_at")}),
        ("Resultados", {"fields": ("result_file", "error_message")}),
    )


@admin.register(BatchItem)
class BatchItemAdmin(OwnedAdmin):
    owner_lookup = "batch_job__owner"

    """Admin interface for BatchItem model."""

    list_display = [
        "id",
        "batch_job",
        "ruc",
        "status",
        "retry_count",
        "max_retries",
        "processed_at",
    ]
    list_filter = ["status", "processed_at"]
    search_fields = ["id", "ruc", "batch_job__filename"]
    readonly_fields = ["id", "batch_job", "created_at", "processed_at"]

    fieldsets = (
        ("Información General", {"fields": ("id", "batch_job", "ruc", "status")}),
        ("Reintentos", {"fields": ("retry_count", "max_retries", "error_message")}),
        ("Fechas", {"fields": ("created_at", "processed_at")}),
        ("Resultados", {"fields": ("result_data",)}),
    )
