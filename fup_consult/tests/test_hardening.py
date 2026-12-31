import io
import zipfile
from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from fup_consult.models import BatchJob
from fup_consult.services import batch_service
from fup_consult.services.batch_service import BatchProcessor
from fup_consult.services.osce_client import OSCEAPIException, OSCEClient
from fup_consult.services.uploads import UploadError, read_rucs
from fup_consult.tests.helpers import FUP, PERFIL, RUCS, provider, resumen, workbook

pytestmark = pytest.mark.django_db
ROOT = Path(__file__).resolve().parents[2]
RUC = RUCS[0]


def with_sheet(change, values: list[object]) -> bytes:
    output = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(workbook(values))) as source,
        zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as target,
    ):
        for item in source.infolist():
            data = source.read(item)
            if item.filename == "xl/worksheets/sheet1.xml":
                data = change(data)
            target.writestr(item.filename, data)
    return output.getvalue()


@pytest.mark.parametrize(
    "change",
    [
        lambda data: data[: len(data) // 2],
        lambda data: b'<!DOCTYPE x [<!ENTITY a "b">]><worksheet>&a;</worksheet>',
    ],
    ids=["damaged-mid-sheet", "xml-entities"],
)
def test_hostile_sheets_are_rejected_not_crashed_on(change) -> None:
    with pytest.raises(UploadError):
        read_rucs(io.BytesIO(with_sheet(change, RUCS * 3000)), "a.xlsx")


def test_oversized_request_is_refused_before_it_is_read(settings) -> None:
    settings.BATCH_MAX_UPLOAD_BYTES = 1024
    stranger = Client(enforce_csrf_checks=True)
    stranger.cookies["csrftoken"] = "a" * 32
    file = SimpleUploadedFile("a.xlsx", b"0" * 200_000)
    response = stranger.post("/batch/upload/", {"file": file}, REMOTE_ADDR="192.0.2.1")
    assert response.status_code == 413


def test_provider_free_text_is_not_kept(httpx_mock) -> None:
    body = {"resultadoT01": {"codigo": "01\nX", "mensaje": "NOMBRE PERSONA\nLINEA FALSA"}}
    httpx_mock.add_response(url=FUP.format(RUC), json=body)
    with pytest.raises(OSCEAPIException) as error:
        OSCEClient(max_retries=0).get_provider_general_data(RUC)
    assert str(error.value) == "API returned error code 01X"


@pytest.mark.parametrize(
    "conformacion",
    [{"socios": 5}, {"organosAdm": "x"}, {"socios": [{"numeroAcciones": {"a": 1}}]}],
)
def test_wrongly_typed_answers_are_errors(httpx_mock, conformacion: dict) -> None:
    httpx_mock.add_response(url=FUP.format(RUC), json=resumen(RUC) | {"conformacion": conformacion})
    httpx_mock.add_response(url=PERFIL.format(RUC), status_code=404, is_optional=True)
    with pytest.raises(OSCEAPIException, match="shape"):
        OSCEClient(max_retries=0).get_provider_general_data(RUC)


def test_job_deleted_while_running_leaves_no_files(settings, tmp_path: Path) -> None:
    settings.MEDIA_ROOT = tmp_path
    batch_service.create_batch("a.xlsx", RUCS[:4])
    job = batch_service.claim_next()
    assert job is not None
    asked: list[str] = []

    def stop_and_delete() -> bool:
        if asked:
            BatchJob.objects.all().delete()
        return False

    def fetch(ruc: str):
        asked.append(ruc)
        return provider(ruc)

    BatchProcessor(fetch, concurrency=2, save_interval=1, should_stop=stop_and_delete).process(job)
    assert [path for path in tmp_path.rglob("*") if path.is_file()] == []


def test_admin_cannot_add_jobs_by_hand(admin_client: Client) -> None:
    for model in ("batchjob", "batchitem"):
        assert admin_client.get(f"/admin/fup_consult/{model}/add/").status_code == 403


def test_proxy_settings_come_from_the_environment(monkeypatch) -> None:
    import importlib.util

    for name, value in {
        "DJANGO_CSRF_TRUSTED_ORIGINS": "https://a.invalid, https://b.invalid",
        "DJANGO_TRUST_X_FORWARDED_PROTO": "True",
        "DJANGO_HTTPS": "True",
        "DJANGO_HSTS_SECONDS": "60",
    }.items():
        monkeypatch.setenv(name, value)
    spec = importlib.util.spec_from_file_location("probe", ROOT / "osce_fup_portal/settings.py")
    assert spec and spec.loader
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)
    assert probe.CSRF_TRUSTED_ORIGINS == ["https://a.invalid", "https://b.invalid"]
    assert probe.SECURE_PROXY_SSL_HEADER == ("HTTP_X_FORWARDED_PROTO", "https")
    assert probe.SECURE_HSTS_SECONDS == 60 and probe.SECURE_SSL_REDIRECT


def test_server_commands_keep_the_dirty_arbiter_off() -> None:
    """CVE-2026-157163 has no fixed release; the affected feature must stay unused."""
    command = (ROOT / "Dockerfile").read_text().split("CMD ", 1)[1]
    assert '"--dirty-workers", "0"' in command and '"--no-control-socket"' in command
    assert "gunicorn" not in (ROOT / "docker-compose.yml").read_text()
    assert not (ROOT / "gunicorn.conf.py").exists()
    for path in (ROOT / "fup_consult").rglob("*.py"):
        if "tests" not in path.parts:
            assert "gunicorn" not in path.read_text(encoding="utf-8"), path
