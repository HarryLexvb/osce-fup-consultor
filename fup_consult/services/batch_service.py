"""Batch jobs: stored in the database by the web process, executed by ``run_batches``.

Only the HTTP lookups run in worker threads. Every database write happens in the
thread that calls ``process``, one item at a time, so SQLite sees a single writer
here and counters cannot be lost.
"""

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from datetime import timedelta
from pathlib import Path
from typing import Any

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Count
from django.utils import timezone

from fup_consult.exporters.batch import generate_csv, generate_result
from fup_consult.models import (
    BatchItem,
    BatchItemStatus,
    BatchJob,
    BatchJobStatus,
    ProviderData,
)
from fup_consult.services.fup_service import FUPService

logger = logging.getLogger(__name__)

INCREMENTAL_SAVE_INTERVAL = 1000
ACTIVE = (BatchJobStatus.PENDING, BatchJobStatus.PROCESSING)
Fetch = Callable[[str], ProviderData]


def create_batch(filename: str, rucs: list[str], owner: User | None = None) -> BatchJob:
    with transaction.atomic():
        job = BatchJob.objects.create(owner=owner, filename=filename[:255], total_items=len(rucs))
        BatchItem.objects.bulk_create([BatchItem(batch_job=job, ruc=ruc) for ruc in rucs])
    logger.info("Created batch %s with %d item(s)", job.pk.hex[:6], len(rucs))
    return job


def cancel_batch(job: BatchJob) -> bool:
    """True if the job was pending or running. A running job stops after its current round."""
    return bool(
        BatchJob.objects.filter(pk=job.pk, status__in=ACTIVE).update(
            status=BatchJobStatus.CANCELLED, completed_at=timezone.now()
        )
    )


def active_count(owner: User | None) -> int:
    return BatchJob.objects.filter(owner=owner, status__in=ACTIVE).count()


def purge_finished(days: int) -> int:
    """Delete finished jobs older than ``days``; their files go with them."""
    old = BatchJob.objects.exclude(status__in=ACTIVE).filter(
        completed_at__lte=timezone.now() - timedelta(days=days)
    )
    count = 0
    for job in old:
        job.delete()
        count += 1
    if count:
        logger.info("Deleted %d expired batch(es)", count)
    return count


def recover_interrupted() -> int:
    """Requeue work left half done. Only call while holding the worker lock."""
    BatchItem.objects.filter(
        status__in=(BatchItemStatus.PROCESSING, BatchItemStatus.RETRYING)
    ).update(status=BatchItemStatus.PENDING)
    return BatchJob.objects.filter(status=BatchJobStatus.PROCESSING).update(
        status=BatchJobStatus.PENDING
    )


def claim_next() -> BatchJob | None:
    job = BatchJob.objects.filter(status=BatchJobStatus.PENDING).order_by("created_at").first()
    if job is None:
        return None
    claimed = BatchJob.objects.filter(pk=job.pk, status=BatchJobStatus.PENDING).update(
        status=BatchJobStatus.PROCESSING, started_at=timezone.now()
    )
    if not claimed:
        return None
    job.refresh_from_db()
    return job


def get_batch_status(job: BatchJob) -> dict[str, Any]:
    by_status = {status: 0 for status in BatchItemStatus.values}
    for row in job.items.values("status").annotate(total=Count("pk")):
        by_status[row["status"]] = row["total"]
    return {
        "id": str(job.pk),
        "filename": job.filename,
        "status": job.status,
        "total_items": job.total_items,
        "completed_items": job.completed_items,
        "failed_items": job.failed_items,
        "pending_items": job.pending_items_count,
        "progress_percentage": job.progress_percentage,
        "items_by_status": by_status,
        "created_at": job.created_at.isoformat(),
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
        "has_result_file": bool(job.result_file),
        "error_message": job.error_message,
    }


def result_record(ruc: str, data: ProviderData) -> dict[str, Any]:
    """The JSON stored per item; also the row source of every batch export."""
    record = asdict(data.general)
    record.update(
        ruc=ruc,
        num_socios=len(data.socios),
        num_representantes=len(data.representantes),
        num_organos=len(data.organos_administracion),
        socios=[asdict(item) for item in data.socios],
        representantes=[asdict(item) for item in data.representantes],
        organos_administracion=[asdict(item) for item in data.organos_administracion],
    )
    return record


class BatchProcessor:
    def __init__(
        self,
        fetch: Fetch | None = None,
        concurrency: int | None = None,
        save_interval: int = INCREMENTAL_SAVE_INTERVAL,
        should_stop: Callable[[], bool] = lambda: False,
    ) -> None:
        self.fetch = fetch or FUPService().get_provider_data
        self.concurrency = concurrency or settings.BATCH_CONCURRENCY
        self.save_interval = save_interval
        self.should_stop = should_stop

    def process(self, job: BatchJob) -> None:
        """Run a claimed job until it finishes, is cancelled, or the worker is stopping."""
        try:
            self._process(job)
        except Exception as error:  # noqa: BLE001 - one broken job must not stop the worker
            logger.error("Batch %s failed (%s)", job.pk.hex[:6], type(error).__name__)
            BatchJob.objects.filter(pk=job.pk, status=BatchJobStatus.PROCESSING).update(
                status=BatchJobStatus.FAILED,
                completed_at=timezone.now(),
                error_message=f"Error interno ({type(error).__name__}). Revise el registro.",
            )

    def _process(self, job: BatchJob) -> None:
        self._update_counts(job)
        pending = list(job.items.filter(status=BatchItemStatus.PENDING).order_by("created_at"))
        interrupted = False
        with ThreadPoolExecutor(max_workers=self.concurrency) as pool:
            for start in range(0, len(pending), self.concurrency):
                if self.should_stop() or self._status(job) != BatchJobStatus.PROCESSING:
                    interrupted = True
                    break
                round_items = pending[start : start + self.concurrency]
                futures = {pool.submit(self.fetch, item.ruc): item for item in round_items}
                for future in as_completed(futures):
                    self._store(futures[future], future.result)
                if not BatchJob.objects.filter(pk=job.pk).exists():
                    return
                self._update_counts(job)
                self._save_parts(job, final=False)

        if not BatchJob.objects.filter(pk=job.pk).exists():
            return  # deleted while running: write nothing back to disk
        status = self._status(job)
        if status == BatchJobStatus.PROCESSING and interrupted:
            BatchJob.objects.filter(pk=job.pk).update(status=BatchJobStatus.PENDING)
            return
        self._save_parts(job, final=True)
        self._save_result(job)
        BatchJob.objects.filter(pk=job.pk, status=BatchJobStatus.PROCESSING).update(
            status=BatchJobStatus.COMPLETED, completed_at=timezone.now()
        )

    def _store(self, item: BatchItem, result: Callable[[], ProviderData]) -> None:
        item.processed_at = timezone.now()
        item.retry_count = 0
        try:
            data = result()
            error = data.error_message or ""
            record = None if error else result_record(item.ruc, data)
        except Exception as failure:  # noqa: BLE001 - record it and go on with the others
            error, record = f"Unexpected error ({type(failure).__name__})", None
        item.status = BatchItemStatus.FAILED if record is None else BatchItemStatus.COMPLETED
        item.result_data = record
        item.error_message = error
        item.save(
            update_fields=["status", "result_data", "error_message", "processed_at", "retry_count"]
        )

    @staticmethod
    def _status(job: BatchJob) -> str:
        return BatchJob.objects.values_list("status", flat=True).get(pk=job.pk)

    @staticmethod
    def _update_counts(job: BatchJob) -> None:
        BatchJob.objects.filter(pk=job.pk).update(
            completed_items=job.items.filter(status=BatchItemStatus.COMPLETED).count(),
            failed_items=job.items.filter(status=BatchItemStatus.FAILED).count(),
        )

    def _save_parts(self, job: BatchJob, final: bool) -> None:
        """Part k is always results (k-1)*N..k*N in processing order.

        The content comes from the database, not from memory, so a part that was not
        written because the worker stopped is written by the next run.
        """
        done = job.items.filter(status=BatchItemStatus.COMPLETED).order_by("processed_at", "pk")
        total = done.count()
        size = self.save_interval
        parts = total // size
        if final and parts and total % size:
            parts += 1
        directory = Path(settings.MEDIA_ROOT) / "save" / str(job.pk)
        for number in range(1, parts + 1):
            # Named after the job, never after the uploaded file.
            target = directory / f"parte{number}.csv"
            if target.exists() and number * size <= total:
                continue
            records = [
                record
                for record in done.values_list("result_data", flat=True)[
                    (number - 1) * size : number * size
                ]
                if record
            ]
            directory.mkdir(parents=True, exist_ok=True)
            temporary = target.with_suffix(".tmp")
            temporary.write_bytes(generate_csv(records, job.filename))
            temporary.replace(target)

    def _save_result(self, job: BatchJob) -> None:
        records = [
            record
            for record in job.items.filter(status=BatchItemStatus.COMPLETED)
            .order_by("created_at")
            .values_list("result_data", flat=True)
            if record
        ]
        if not records:
            return
        content, extension = generate_result(records, job.filename)
        job.result_file.save(f"batch_result_{job.pk}.{extension}", ContentFile(content), save=False)
        BatchJob.objects.filter(pk=job.pk).update(result_file=job.result_file.name)
