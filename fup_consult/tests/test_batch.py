import csv
import io
from pathlib import Path

import openpyxl
import pytest
from django.core.management import CommandError, call_command

from fup_consult.exporters.batch import generate_csv, generate_xlsx
from fup_consult.management.commands.run_batches import acquire_lock
from fup_consult.models import BatchItemStatus, BatchJob, BatchJobStatus
from fup_consult.services import batch_service
from fup_consult.services.batch_service import BatchProcessor
from fup_consult.services.uploads import UploadError, read_rucs
from fup_consult.tests.helpers import RUCS, provider, workbook

pytestmark = pytest.mark.django_db


def queued(count: int = 7) -> BatchJob:
    batch_service.create_batch("entrada.xlsx", RUCS[:count])
    job = batch_service.claim_next()
    assert job is not None
    return job


def parts_of(job: BatchJob, media: Path) -> list[str]:
    return sorted(path.name for path in (media / "save" / str(job.pk)).glob("*.csv"))


def test_counts_results_and_failures(settings, tmp_path) -> None:
    settings.MEDIA_ROOT = tmp_path

    def fetch(ruc: str):
        if ruc == RUCS[1]:
            raise RuntimeError(f"secret detail {ruc}")
        return provider(ruc, error="API returned error code 01" if ruc == RUCS[2] else None)

    job = queued()
    BatchProcessor(fetch, concurrency=3).process(job)
    job.refresh_from_db()
    assert (job.status, job.completed_items, job.failed_items) == ("completed", 5, 2)
    assert job.progress_percentage == 100
    assert job.items.get(ruc=RUCS[1]).error_message == "Unexpected error (RuntimeError)"
    book = openpyxl.load_workbook(job.result_file.open("rb"))
    assert book["Datos Consolidados"].max_row == 6


def test_incremental_parts_hold_every_result_exactly_once(settings, tmp_path) -> None:
    settings.MEDIA_ROOT = tmp_path
    job = queued()
    BatchProcessor(provider, concurrency=3, save_interval=2).process(job)
    names = parts_of(job, tmp_path)
    assert names == ["parte1.csv", "parte2.csv", "parte3.csv", "parte4.csv"]
    seen = []
    for name in names:
        text = (tmp_path / "save" / str(job.pk) / name).read_text(encoding="utf-8-sig")
        rows = list(csv.reader(io.StringIO(text)))
        start = rows.index(["## DATOS CONSOLIDADOS"]) + 2
        end = rows.index([], start)
        seen += [row[0] for row in rows[start:end]]
    assert sorted(seen) == RUCS


def test_cancel_during_processing_stays_cancelled(settings, tmp_path) -> None:
    settings.MEDIA_ROOT = tmp_path
    job = queued()
    asked: list[str] = []

    def fetch(ruc: str):
        asked.append(ruc)
        return provider(ruc)

    def cancel_after_first_round() -> bool:
        if len(asked) >= 2:
            batch_service.cancel_batch(job)
        return False

    BatchProcessor(fetch, concurrency=2, should_stop=cancel_after_first_round).process(job)
    job.refresh_from_db()
    assert job.status == BatchJobStatus.CANCELLED
    assert len(asked) == 2 and job.completed_items == 2
    assert batch_service.cancel_batch(job) is False


def test_stop_and_recovery_resume_without_repeating(settings, tmp_path) -> None:
    settings.MEDIA_ROOT = tmp_path
    job = queued()
    asked: list[str] = []

    def fetch(ruc: str):
        asked.append(ruc)
        return provider(ruc)

    BatchProcessor(fetch, concurrency=2, should_stop=lambda: len(asked) >= 2).process(job)
    job.refresh_from_db()
    assert job.status == BatchJobStatus.PENDING

    # A killed worker leaves "processing" behind.
    BatchJob.objects.update(status=BatchJobStatus.PROCESSING)
    job.items.filter(status=BatchItemStatus.PENDING).update(status=BatchItemStatus.PROCESSING)
    assert batch_service.recover_interrupted() == 1
    resumed = batch_service.claim_next()
    assert resumed is not None
    BatchProcessor(fetch, concurrency=2).process(resumed)
    assert sorted(asked) == RUCS
    resumed.refresh_from_db()
    assert resumed.status == BatchJobStatus.COMPLETED


def test_storage_failure_marks_the_job_failed(monkeypatch) -> None:
    job = queued(1)

    def broken(*_: object) -> None:
        raise OSError("disk full")

    processor = BatchProcessor(provider)
    monkeypatch.setattr(processor, "_save_result", broken)
    processor.process(job)
    job.refresh_from_db()
    assert job.status == BatchJobStatus.FAILED and "OSError" in job.error_message


def test_worker_command_runs_the_queue(settings, tmp_path, monkeypatch) -> None:
    settings.MEDIA_ROOT = tmp_path
    monkeypatch.setattr(
        "fup_consult.services.fup_service.FUPService.get_provider_data",
        lambda self, ruc: provider(ruc),
    )
    batch_service.create_batch("a.xlsx", RUCS[:2])
    call_command("run_batches", "--once")
    assert BatchJob.objects.get().status == BatchJobStatus.COMPLETED


def test_only_one_worker_at_a_time(settings, tmp_path) -> None:
    settings.MEDIA_ROOT = tmp_path
    with acquire_lock(tmp_path / "worker.lock"), pytest.raises(CommandError, match="already"):
        call_command("run_batches", "--once")


def record(**values: object) -> dict:
    return batch_service.result_record(RUCS[0], provider(RUCS[0])) | values


@pytest.mark.parametrize("text", ["=1+1", "+1|x", "-2+3", "@x", "\t=1", "\uff1d1"])
def test_provider_text_cannot_become_a_formula(text: str) -> None:
    rows = [record(razon_social=text)]
    sheet = openpyxl.load_workbook(io.BytesIO(generate_xlsx(rows, "=x.xlsx")))
    cell = sheet["Datos Consolidados"]["B2"]
    assert cell.data_type == "s" and cell.value == "'" + text
    assert sheet["Resumen"]["B3"].value == "'=x.xlsx"
    assert f"'{text}" in generate_csv(rows, "a.xlsx").decode("utf-8-sig")


def test_unavailable_contacts_are_labelled() -> None:
    content = generate_xlsx([record(contacto_disponible=False, telefonos=[])], "a.xlsx")
    assert openpyxl.load_workbook(io.BytesIO(content))["Datos Consolidados"]["J2"].value == (
        "No disponible"
    )


def test_upload_reader_counts_invalid_and_repeated_rows() -> None:
    content = workbook([RUCS[0], int(RUCS[1]), float(RUCS[2]), "abc", RUCS[0], None])
    parsed = read_rucs(io.BytesIO(content), "a.xlsx")
    assert (parsed.rucs, parsed.invalid, parsed.duplicates) == (RUCS[:3], 1, 1)


@pytest.mark.parametrize(
    ("content", "name"),
    [
        (workbook([RUCS[0]]), "a.xls"),
        (b"not a zip", "a.xlsx"),
        (b"PK\x03\x04broken", "a.xlsx"),
        (workbook([]), "a.xlsx"),
        (workbook(["123"]), "a.xlsx"),
    ],
)
def test_bad_uploads_are_rejected(content: bytes, name: str) -> None:
    with pytest.raises(UploadError):
        read_rucs(io.BytesIO(content), name)


def test_upload_limits(settings) -> None:
    content = workbook(RUCS)
    settings.BATCH_MAX_ROWS = 3
    with pytest.raises(UploadError, match="filas"):
        read_rucs(io.BytesIO(content), "a.xlsx")
    settings.BATCH_MAX_UPLOAD_BYTES = 100
    with pytest.raises(UploadError, match="límite"):
        read_rucs(io.BytesIO(content), "a.xlsx")
