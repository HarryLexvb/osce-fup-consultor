import csv
import io
import re
from datetime import timedelta
from pathlib import Path

import pytest
from django.contrib.auth.models import Permission, User
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.test import Client
from django.utils import timezone

from fup_consult.models import BatchJob, BatchJobStatus
from fup_consult.services import batch_service
from fup_consult.services.batch_service import BatchProcessor
from fup_consult.services.osce_client import Throttle
from fup_consult.tests.helpers import RUCS, provider, workbook

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def empty_counters() -> None:
    cache.clear()


def staff(name: str) -> Client:
    client = Client()
    client.force_login(User.objects.create_user(name, is_staff=True))
    return client


def upload(client: Client):
    file = SimpleUploadedFile("lista.xlsx", workbook(RUCS[:2]))
    return client.post("/batch/upload/", {"file": file})


def test_batches_are_private_to_their_owner(admin_client: Client) -> None:
    one, two, anonymous = staff("one"), staff("two"), Client()
    batch_id = upload(one).json()["batch_id"]
    for other in (two, anonymous):
        assert other.get(f"/batch/{batch_id}/status/").status_code == 404
        assert other.get(f"/batch/{batch_id}/download/").status_code == 404
        assert other.post(f"/batch/{batch_id}/cancel/").status_code == 404
        assert batch_id not in other.get("/batch/").content.decode()
    for allowed in (one, admin_client):
        assert allowed.get(f"/batch/{batch_id}/status/").status_code == 200
        assert batch_id in allowed.get("/batch/").content.decode()
    assert BatchJob.objects.get().status == BatchJobStatus.PENDING

    local_id = upload(anonymous).json()["batch_id"]
    assert anonymous.get(f"/batch/{local_id}/status/").status_code == 200
    assert one.get(f"/batch/{local_id}/status/").status_code == 404


def test_admin_shows_staff_only_their_own_jobs() -> None:
    one, two = staff("one"), staff("two")
    for user in User.objects.all():
        user.user_permissions.set(Permission.objects.filter(content_type__app_label="fup_consult"))
    batch_id = upload(one).json()["batch_id"]
    assert batch_id in one.get("/admin/fup_consult/batchjob/").content.decode()
    assert batch_id not in two.get("/admin/fup_consult/batchjob/").content.decode()
    assert two.get(f"/admin/fup_consult/batchjob/{batch_id}/change/").status_code == 302


def test_active_batches_are_capped(client: Client, settings) -> None:
    settings.MAX_ACTIVE_BATCHES = 2
    assert [upload(client).status_code for _ in range(3)] == [202, 202, 429]
    BatchJob.objects.update(status=BatchJobStatus.COMPLETED)
    assert upload(client).status_code == 202


@pytest.mark.parametrize(
    ("setting", "method", "path"),
    [
        ("LOOKUP_RATE_PER_MINUTE", "get", "/resultados/123/"),
        ("LOOKUP_RATE_PER_MINUTE", "get", "/descargar-excel/123/"),
        ("UPLOAD_RATE_PER_MINUTE", "post", "/batch/upload/"),
        ("LOGIN_RATE_PER_MINUTE", "post", "/admin/login/"),
    ],
)
def test_requests_are_rate_limited(client: Client, settings, setting, method, path) -> None:
    setattr(settings, setting, 2)
    codes = [getattr(client, method)(path).status_code for _ in range(3)]
    assert codes[2] == 429 and 429 not in codes[:2]


def test_provider_requests_are_spaced() -> None:
    pauses: list[float] = []
    throttle = Throttle(clock=lambda: 100.0, sleep=pauses.append)
    for _ in range(3):
        throttle.wait(4)
    throttle.wait(0)
    assert pauses == [0.25, 0.5]


def test_pages_carry_a_policy_and_matching_nonce(client: Client) -> None:
    response = client.get("/")
    policy = response["Content-Security-Policy"]
    nonce = policy.split("'nonce-")[1].split("'")[0]
    page = response.content.decode()
    assert page.count(f'nonce="{nonce}"') == 2
    assert "<script>" not in page and "<style>" not in page
    assert "frame-ancestors 'none'" in policy and "'unsafe-eval'" not in policy
    assert client.get("/")["Content-Security-Policy"] != policy


def test_unicode_digits_and_padding_are_not_a_ruc(client: Client) -> None:
    for value in ("2000000000\u00b2", " 20000000001"):
        assert client.get(f"/resultados/{value}/").status_code == 400


def test_parts_skip_nothing_after_an_interruption(settings, tmp_path: Path) -> None:
    settings.MEDIA_ROOT = tmp_path
    batch_service.create_batch("a.xlsx", RUCS)
    job = batch_service.claim_next()
    assert job is not None
    asked: list[str] = []

    def fetch(ruc: str):
        asked.append(ruc)
        return provider(ruc)

    # Stops with one full part written and one result not yet in any part.
    BatchProcessor(
        fetch, concurrency=2, save_interval=3, should_stop=lambda: len(asked) >= 4
    ).process(job)
    resumed = batch_service.claim_next()
    assert resumed is not None
    BatchProcessor(fetch, concurrency=2, save_interval=3).process(resumed)

    found: list[str] = []
    for path in sorted((tmp_path / "save" / str(job.pk)).iterdir()):
        rows = list(csv.reader(io.StringIO(path.read_text(encoding="utf-8-sig"))))
        start = rows.index(["## DATOS CONSOLIDADOS"]) + 2
        found += [row[0] for row in rows[start : rows.index([], start)]]
    assert sorted(found) == RUCS


def finished_job(age_days: int, status: str = BatchJobStatus.COMPLETED) -> BatchJob:
    job = batch_service.create_batch("a.xlsx", RUCS[:1])
    job.result_file.save(f"{job.pk}.xlsx", ContentFile(b"x"), save=False)
    job.status = status
    job.completed_at = timezone.now() - timedelta(days=age_days)
    job.save()
    return job


def test_retention_removes_old_jobs_and_their_files(settings, tmp_path: Path) -> None:
    settings.MEDIA_ROOT = tmp_path
    old, recent = finished_job(40), finished_job(1)
    running = finished_job(40, BatchJobStatus.PROCESSING)
    partial = tmp_path / "save" / str(old.pk)
    partial.mkdir(parents=True)
    (partial / "parte1.csv").write_text("x")
    old_file = Path(old.result_file.path)

    call_command("purge_batches")

    assert set(BatchJob.objects.values_list("pk", flat=True)) == {recent.pk, running.pk}
    assert not old_file.exists() and not partial.exists()
    assert Path(recent.result_file.path).exists()
    call_command("purge_batches", "--days", "0")
    assert list(BatchJob.objects.values_list("pk", flat=True)) == [running.pk]
    settings.BATCH_RETENTION_DAYS = 0
    with pytest.raises(CommandError):
        call_command("purge_batches")


def test_worker_applies_retention(settings, tmp_path: Path) -> None:
    settings.MEDIA_ROOT = tmp_path
    finished_job(40)
    call_command("run_batches", "--once")
    assert not BatchJob.objects.exists()


def test_admin_pages_have_no_inline_code_the_policy_would_block(admin_client: Client) -> None:
    batch_service.create_batch("a.xlsx", RUCS[:1])
    for path in ("/admin/", "/admin/fup_consult/batchjob/", "/admin/fup_consult/batchitem/"):
        page = admin_client.get(path).content.decode()
        inline = re.findall(
            r"<script(?![^>]*(?:src=|application/json))[^>]*>|<style\b|\son\w+=", page
        )
        assert inline == [], path
