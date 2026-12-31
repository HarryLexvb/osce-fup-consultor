"""
Data models for OSCE API responses.

This module defines the data structures used to represent provider information
from the OSCE public APIs, as well as Django models for batch processing.
"""

import logging
import shutil
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from django.conf import settings
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone


@dataclass
class GeneralData:
    """General provider information."""

    ruc: str
    razon_social: str
    estado: str
    condicion: str
    tipo_contribuyente: str
    domicilio: str | None = None  # Complete address e.g., "LIMA / LIMA / SAN ISIDRO"
    departamento: str | None = None
    provincia: str | None = None
    distrito: str | None = None
    personeria: str | None = None  # Código de personería
    telefonos: list[str] = field(default_factory=list)
    emails: list[str] = field(default_factory=list)
    fecha_inscripcion: str | None = None
    sistema_emision: str | None = None
    actividad_economica: str | None = None
    contacto_disponible: bool = True


@dataclass
class Socio:
    """Shareholder or partner information."""

    nombre_completo: str
    tipo_documento: str
    numero_documento: str
    porcentaje_participacion: str | None = None
    numero_acciones: float | None = None
    desc_tipo_documento: str | None = None
    fecha_ingreso: str | None = None


@dataclass
class Representante:
    """Legal representative information."""

    nombre_completo: str
    tipo_documento: str
    numero_documento: str
    cargo: str | None = None
    desc_tipo_documento: str | None = None
    fecha_desde: str | None = None


@dataclass
class OrganoAdministracion:
    """Administrative body member information."""

    nombre_completo: str
    tipo_documento: str
    numero_documento: str
    cargo: str
    desc_tipo_documento: str | None = None
    tipo_organo: str | None = None  # GERENCIA, DIRECTORIO, etc.
    fecha_desde: str | None = None


@dataclass
class ContratoExperiencia:
    """Contract experience information."""

    numero_contrato: str
    entidad: str
    objeto_contractual: str
    monto: float | None = None
    fecha_suscripcion: str | None = None
    estado: str | None = None


@dataclass
class ProviderData:
    """Complete provider information aggregated from multiple APIs."""

    general: GeneralData
    socios: list[Socio]
    representantes: list[Representante]
    organos_administracion: list[OrganoAdministracion]
    experiencia: list[ContratoExperiencia]
    error_message: str | None = None


# ============================================================================
# Django Models for Batch Processing
# ============================================================================


class BatchJobStatus(models.TextChoices):
    """Status choices for batch jobs."""

    PENDING = "pending", "Pendiente"
    PROCESSING = "processing", "Procesando"
    COMPLETED = "completed", "Completado"
    FAILED = "failed", "Fallido"
    CANCELLED = "cancelled", "Cancelado"


class BatchItemStatus(models.TextChoices):
    """Status choices for individual batch items."""

    PENDING = "pending", "Pendiente"
    PROCESSING = "processing", "Procesando"
    COMPLETED = "completed", "Completado"
    FAILED = "failed", "Fallido"
    RETRYING = "retrying", "Reintentando"


class BatchJob(models.Model):
    """
    Represents a batch processing job for multiple RUCs.

    Tracks the overall progress, status, and metadata for a batch upload.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # Empty for jobs uploaded without signing in from the same computer.
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="batch_jobs",
    )
    filename = models.CharField(max_length=255, help_text="Original filename")
    status = models.CharField(
        max_length=20, choices=BatchJobStatus.choices, default=BatchJobStatus.PENDING, db_index=True
    )

    # Statistics
    total_items = models.IntegerField(default=0)
    completed_items = models.IntegerField(default=0)
    failed_items = models.IntegerField(default=0)

    # Timestamps
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    # Results
    result_file = models.FileField(upload_to="batch_results/", null=True, blank=True)
    error_message = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["-created_at", "status"]),
        ]

    def __str__(self) -> str:
        return f"BatchJob {self.id} - {self.filename} ({self.status})"

    @property
    def progress_percentage(self) -> int:
        """Calculate progress percentage."""
        if self.total_items == 0:
            return 0
        return int((self.completed_items + self.failed_items) / self.total_items * 100)

    @property
    def pending_items_count(self) -> int:
        """Calculate number of pending items."""
        return self.total_items - self.completed_items - self.failed_items


class BatchItem(models.Model):
    """
    Represents a single RUC within a batch job.

    Tracks the processing status, retries, and results for each RUC.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    batch_job = models.ForeignKey(BatchJob, on_delete=models.CASCADE, related_name="items")
    ruc = models.CharField(max_length=11, db_index=True)
    status = models.CharField(
        max_length=20,
        choices=BatchItemStatus.choices,
        default=BatchItemStatus.PENDING,
        db_index=True,
    )

    # Processing details
    retry_count = models.IntegerField(default=0)
    max_retries = models.IntegerField(default=3)
    error_message = models.TextField(blank=True)

    # Results (stored as JSON)
    result_data = models.JSONField(null=True, blank=True)

    # Timestamps
    created_at = models.DateTimeField(default=timezone.now)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]
        unique_together = [["batch_job", "ruc"]]
        indexes = [
            models.Index(fields=["batch_job", "status"]),
            models.Index(fields=["ruc"]),
        ]

    def __str__(self) -> str:
        return f"BatchItem {self.ruc} - {self.status}"


@receiver(post_delete, sender=BatchJob)
def delete_batch_files(sender: type[BatchJob], instance: BatchJob, **kwargs: object) -> None:
    """Deleting a job (retention, admin, or removing its owner) removes its files."""
    try:
        if instance.result_file:
            instance.result_file.delete(save=False)
        partial = Path(settings.MEDIA_ROOT) / "save" / str(instance.pk)
        if partial.exists():
            shutil.rmtree(partial)
    except OSError as error:  # for example, a file that is being downloaded on Windows
        logging.getLogger(__name__).error("Could not delete batch files (%s)", type(error).__name__)
