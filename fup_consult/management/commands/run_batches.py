"""The batch worker: one process that executes the queued jobs, one job at a time."""

import logging
import signal
import sys
import time
from pathlib import Path
from typing import IO, Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from fup_consult.services.batch_service import (
    BatchProcessor,
    claim_next,
    purge_finished,
    recover_interrupted,
)

logger = logging.getLogger(__name__)


def acquire_lock(path: Path) -> IO[bytes]:
    """An operating system lock, released automatically if the process dies."""
    handle = path.open("a+b")
    try:
        handle.seek(0)
        if sys.platform == "win32":
            import msvcrt

            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        raise CommandError("Another batch worker is already running") from None
    return handle


class Command(BaseCommand):
    help = "Process queued batch jobs. Ctrl+C stops after the lookups in progress."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--once", action="store_true", help="exit when the queue is empty")

    def handle(self, *args: Any, **options: Any) -> None:
        stop = False

        def request_stop(*_: object) -> None:
            nonlocal stop
            stop = True

        media = Path(settings.MEDIA_ROOT)
        media.mkdir(parents=True, exist_ok=True)
        with acquire_lock(media / "worker.lock"):
            previous = {s: signal.signal(s, request_stop) for s in (signal.SIGINT, signal.SIGTERM)}
            try:
                recovered = recover_interrupted()
                if recovered:
                    logger.info("Requeued %d interrupted batch(es)", recovered)
                processor = BatchProcessor(should_stop=lambda: stop)
                self.stdout.write("Batch worker ready")
                next_purge = 0.0
                while not stop:
                    if settings.BATCH_RETENTION_DAYS and time.monotonic() >= next_purge:
                        purge_finished(settings.BATCH_RETENTION_DAYS)
                        next_purge = time.monotonic() + 3600
                    job = claim_next()
                    if job is not None:
                        processor.process(job)
                    elif options["once"]:
                        break
                    else:
                        time.sleep(1)
            finally:
                for signum, handler in previous.items():
                    signal.signal(signum, handler)
