"""Delete finished batches and their files on demand."""

from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from fup_consult.services.batch_service import purge_finished


class Command(BaseCommand):
    help = "Delete finished batches older than --days (default BATCH_RETENTION_DAYS)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--days", type=int, help="0 deletes every finished batch")

    def handle(self, *args: Any, **options: Any) -> None:
        days = options["days"]
        if days is None:
            days = settings.BATCH_RETENTION_DAYS
            if not days:
                raise CommandError("Retention is off; pass --days")
        if days < 0:
            raise CommandError("--days cannot be negative")
        self.stdout.write(f"Deleted {purge_finished(days)} batch(es)")
