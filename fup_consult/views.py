"""HTTP views. Lookups are synchronous; batch work is only queued here."""

import logging
import re
import uuid

from django.conf import settings
from django.core.exceptions import RequestDataTooBig
from django.http import (
    FileResponse,
    HttpRequest,
    HttpResponse,
    HttpResponseBase,
    JsonResponse,
)
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from fup_consult.access import local_or_staff, visible_batches
from fup_consult.exporters.excel_exporter import ExcelExporter
from fup_consult.forms import RUCSearchForm
from fup_consult.models import BatchItemStatus, ProviderData
from fup_consult.ratelimit import rate_limit
from fup_consult.services import batch_service
from fup_consult.services.fup_service import FUPService
from fup_consult.services.uploads import UploadError, read_rucs

logger = logging.getLogger(__name__)

XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
LOOKUP_FAILED = (
    "No se pudo obtener la información del proveedor. "
    "Por favor, verifique el RUC e intente nuevamente."
)


def _error(request: HttpRequest, message: str, status: int) -> HttpResponse:
    return render(request, "fup_consult/error.html", {"error_message": message}, status=status)


def _json_error(message: str, status: int) -> JsonResponse:
    return JsonResponse({"success": False, "error": message}, status=status)


def _valid_ruc(ruc: str) -> bool:
    return re.fullmatch(r"[0-9]{11}", ruc) is not None


def _lookup(ruc: str) -> ProviderData:
    return FUPService().get_provider_data(ruc)


@local_or_staff
def search_view(request: HttpRequest) -> HttpResponse:
    if request.method == "POST":
        form = RUCSearchForm(request.POST)
        if form.is_valid():
            return redirect("fup_consult:results", ruc=form.cleaned_data["ruc"])
    else:
        form = RUCSearchForm()
    return render(request, "fup_consult/search.html", {"form": form})


@local_or_staff
@never_cache
@require_GET
@rate_limit("lookup", "LOOKUP_RATE_PER_MINUTE")
def results_view(request: HttpRequest, ruc: str) -> HttpResponse:
    if not _valid_ruc(ruc):
        return _error(request, "RUC inválido. Debe contener exactamente 11 dígitos numéricos.", 400)
    data = _lookup(ruc)
    if data.error_message:
        return _error(request, LOOKUP_FAILED, 502)
    return render(request, "fup_consult/results.html", {"provider_data": data, "ruc": ruc})


@local_or_staff
@never_cache
@require_GET
@rate_limit("lookup", "LOOKUP_RATE_PER_MINUTE")
def download_excel_view(request: HttpRequest, ruc: str) -> HttpResponse:
    if not _valid_ruc(ruc):
        return _error(request, "RUC inválido.", 400)
    data = _lookup(ruc)
    if data.error_message:
        return _error(request, "No se pudo generar el archivo Excel.", 502)
    response = HttpResponse(ExcelExporter().generate_excel(data), content_type=XLSX_TYPE)
    response["Content-Disposition"] = f'attachment; filename="ficha_fup_{ruc}.xlsx"'
    return response


@local_or_staff
@require_POST
@rate_limit("upload", "UPLOAD_RATE_PER_MINUTE", json=True)
def batch_upload_view(request: HttpRequest) -> HttpResponseBase:
    try:
        uploaded = request.FILES.get("file")
    except RequestDataTooBig:
        return _json_error("La solicitud es demasiado grande", 413)
    if uploaded is None or not uploaded.name:
        return _json_error("No se proporcionó ningún archivo", 400)
    try:
        parsed = read_rucs(uploaded, uploaded.name)
    except UploadError as error:
        return _json_error(str(error), 400)
    owner = request.user if request.user.is_authenticated else None
    if batch_service.active_count(owner) >= settings.MAX_ACTIVE_BATCHES:
        return _json_error("Ya tiene demasiados lotes en curso. Espere a que terminen.", 429)
    job = batch_service.create_batch(uploaded.name, parsed.rucs, owner)
    return JsonResponse(
        {
            "success": True,
            "batch_id": str(job.pk),
            "total_items": job.total_items,
            "invalid_rows": parsed.invalid,
            "duplicates": parsed.duplicates,
        },
        status=202,
    )


@local_or_staff
@never_cache
@require_GET
def batch_status_view(request: HttpRequest, batch_id: uuid.UUID) -> HttpResponseBase:
    job = visible_batches(request).filter(pk=batch_id).first()
    if job is None:
        return _json_error("Batch no encontrado", 404)
    status = batch_service.get_batch_status(job)
    latest = job.items.filter(status=BatchItemStatus.COMPLETED).order_by("-processed_at")[:10]
    keys = ("ruc", "razon_social", "estado", "num_socios", "num_representantes", "num_organos")
    status["sample_results"] = [
        {key: item.result_data.get(key, "") for key in keys} for item in latest if item.result_data
    ]
    return JsonResponse({"success": True, "status": status})


@local_or_staff
@never_cache
@require_GET
def batch_download_view(request: HttpRequest, batch_id: uuid.UUID) -> HttpResponseBase:
    job = visible_batches(request).filter(pk=batch_id).first()
    if job is None:
        return _json_error("Batch no encontrado", 404)
    if not job.result_file:
        return _json_error("El resultado aún no está disponible", 404)
    extension = "csv" if job.result_file.name.endswith(".csv") else "xlsx"
    try:
        handle = job.result_file.open("rb")
    except FileNotFoundError:
        return _json_error("El archivo de resultados ya no existe", 410)
    return FileResponse(
        handle,
        as_attachment=True,
        filename=f"batch_result_{job.pk}.{extension}",
        content_type="text/csv; charset=utf-8" if extension == "csv" else XLSX_TYPE,
    )


@local_or_staff
@require_POST
def batch_cancel_view(request: HttpRequest, batch_id: uuid.UUID) -> HttpResponseBase:
    job = visible_batches(request).filter(pk=batch_id).first()
    if job is None:
        return _json_error("Batch no encontrado", 404)
    if not batch_service.cancel_batch(job):
        return _json_error("El procesamiento ya había terminado", 409)
    return JsonResponse({"success": True, "message": "Procesamiento cancelado"})


@local_or_staff
@never_cache
@require_GET
def batch_list_view(request: HttpRequest) -> HttpResponse:
    batches = visible_batches(request).order_by("-created_at")[:50]
    return render(request, "fup_consult/batch_list.html", {"batches": batches})
