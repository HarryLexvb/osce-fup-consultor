import logging
import uuid

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import reverse

from fup_consult.models import BatchJob
from fup_consult.redaction import RedactingFilter, redact
from fup_consult.services import batch_service
from fup_consult.services.batch_service import BatchProcessor
from fup_consult.tests.helpers import FUP, PERFIL, RUCS, perfil, provider, resumen, workbook

pytestmark = pytest.mark.django_db
RUC = RUCS[0]


def upload(client: Client, content: bytes | None = None):
    file = SimpleUploadedFile("lista.xlsx", content or workbook(RUCS[:2]))
    return client.post(reverse("fup_consult:batch_upload"), {"file": file})


def mock_lookup(httpx_mock, name: str = "EMPRESA FICTICIA SAC") -> None:
    httpx_mock.add_response(url=FUP.format(RUC), json=resumen(RUC, name))
    httpx_mock.add_response(url=PERFIL.format(RUC), json=perfil())


def test_search_results_and_escaping(client: Client, httpx_mock) -> None:
    assert "Consultar Ficha del Proveedor" in client.get("/").content.decode()
    assert client.post("/", {"ruc": RUC}).status_code == 302
    mock_lookup(httpx_mock, "<script>x</script>")
    response = client.get(f"/resultados/{RUC}/")
    assert response.status_code == 200
    assert b"<script>x</script>" not in response.content
    assert b"&lt;script&gt;" in response.content
    assert "no-store" in response["Cache-Control"]


def test_individual_excel_download(client: Client, httpx_mock) -> None:
    mock_lookup(httpx_mock)
    response = client.get(f"/descargar-excel/{RUC}/")
    assert response.status_code == 200 and response.content[:2] == b"PK"


def test_bad_ruc_and_provider_failure(client: Client, httpx_mock, settings) -> None:
    settings.OSCE_API_MAX_RETRIES = 0
    assert client.get("/resultados/123/").status_code == 400
    assert client.get("/descargar-excel/abc/").status_code == 400
    httpx_mock.add_response(url=FUP.format(RUC), status_code=500)
    assert client.get(f"/resultados/{RUC}/").status_code == 502


def test_batch_flow(client: Client, settings, tmp_path) -> None:
    settings.MEDIA_ROOT = tmp_path
    created = upload(client)
    assert created.status_code == 202
    batch_id = created.json()["batch_id"]
    status_url = f"/batch/{batch_id}/status/"
    assert client.get(status_url).json()["status"]["status"] == "pending"
    assert client.get(f"/batch/{batch_id}/download/").status_code == 404

    job = batch_service.claim_next()
    assert job is not None
    BatchProcessor(provider).process(job)
    status = client.get(status_url).json()["status"]
    assert status["status"] == "completed" and len(status["sample_results"]) == 2
    download = client.get(f"/batch/{batch_id}/download/")
    assert download.status_code == 200
    assert download["Content-Disposition"].endswith(f'batch_result_{batch_id}.xlsx"')
    assert client.post(f"/batch/{batch_id}/cancel/").status_code == 409
    assert batch_id in client.get("/batch/").content.decode()


def test_cancel_and_unknown_batches(client: Client) -> None:
    batch_id = upload(client).json()["batch_id"]
    assert client.post(f"/batch/{batch_id}/cancel/").status_code == 200
    assert BatchJob.objects.get().status == "cancelled"
    unknown = uuid.uuid4()
    assert client.get(f"/batch/{unknown}/status/").status_code == 404
    assert client.post(f"/batch/{unknown}/cancel/").status_code == 404
    assert client.get("/batch/not-a-uuid/status/").status_code == 404
    assert client.get(f"/batch/{batch_id}/cancel/").status_code == 405


def test_rejected_upload(client: Client) -> None:
    response = upload(client, b"nope")
    assert response.status_code == 400 and not BatchJob.objects.exists()


@pytest.mark.parametrize("path", ["upload", f"{uuid.uuid4()}/cancel"])
def test_changes_require_the_csrf_token(path: str) -> None:
    strict = Client(enforce_csrf_checks=True)
    assert strict.post(f"/batch/{path}/").status_code == 403


def test_page_script_sends_the_csrf_token(client: Client) -> None:
    page = client.get("/").content.decode()
    assert "X-CSRFToken" in page and "csrfmiddlewaretoken" in page
    assert "innerHTML" not in page


@pytest.mark.parametrize(
    "path",
    ["/", "/batch/", f"/resultados/{RUC}/", f"/descargar-excel/{RUC}/"],
)
def test_remote_visitors_must_be_staff(client: Client, path: str) -> None:
    response = client.get(path, REMOTE_ADDR="192.0.2.10")
    assert response.status_code == 302 and "/admin/login/" in response["Location"]


def test_remote_upload_is_refused_and_staff_is_allowed(client: Client, admin_client) -> None:
    client.defaults["REMOTE_ADDR"] = "192.0.2.10"
    assert upload(client).status_code == 302 and not BatchJob.objects.exists()
    assert admin_client.get("/", REMOTE_ADDR="192.0.2.10").status_code == 200


def test_loopback_exception_can_be_turned_off(client: Client, settings) -> None:
    settings.OSCE_ALLOW_LOOPBACK = False
    assert client.get("/").status_code == 302


def test_logs_are_redacted() -> None:
    text = f"GET /resultados/{RUC}/ mail a@example.invalid tel +51 900 000 000"
    assert redact(text) == "GET /resultados/[number]/ mail [email] tel [number]"
    record = logging.LogRecord("x", 40, "", 0, "path %s", (RUC,), None)
    try:
        raise ValueError(RUC)
    except ValueError:
        import sys

        record.exc_info = sys.exc_info()
    RedactingFilter().filter(record)
    assert record.getMessage() == "path [number] (ValueError)" and record.exc_info is None
