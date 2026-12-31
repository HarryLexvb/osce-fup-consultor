"""Validates an uploaded workbook and extracts RUC numbers. Nothing is written to disk."""

import io
import re
import zipfile
from dataclasses import dataclass
from typing import IO

import openpyxl
from django.conf import settings

MAX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
_RUC = re.compile(r"[0-9]{11}")


class UploadError(ValueError):
    """A message that is safe to show to the person who uploaded the file."""


@dataclass(frozen=True)
class ParsedUpload:
    rucs: list[str]
    invalid: int
    duplicates: int


def _cell_text(value: object) -> str:
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def read_rucs(stream: IO[bytes], filename: str) -> ParsedUpload:
    """First column of the first sheet, skipping the header row."""
    if not filename.lower().endswith(".xlsx"):
        raise UploadError("Solo se admiten archivos .xlsx")
    data = stream.read(settings.BATCH_MAX_UPLOAD_BYTES + 1)
    if len(data) > settings.BATCH_MAX_UPLOAD_BYTES:
        raise UploadError(
            f"El archivo supera el límite de {settings.BATCH_MAX_UPLOAD_BYTES // 1024} KB"
        )
    rucs: dict[str, None] = {}
    invalid = duplicates = rows = 0
    # openpyxl reads sheets lazily, so a damaged or hostile file can fail at any point,
    # with many exception types. All of them mean the same thing to the person uploading.
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if "[Content_Types].xml" not in archive.namelist():
                raise UploadError("El archivo no es un libro de Excel válido")
            if sum(item.file_size for item in archive.infolist()) > MAX_UNCOMPRESSED_BYTES:
                raise UploadError("El contenido del archivo es demasiado grande")
        workbook = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        try:
            sheet = workbook.worksheets[0]
            for row in sheet.iter_rows(min_row=2, max_col=1, values_only=True):
                rows += 1
                if rows > settings.BATCH_MAX_ROWS:
                    raise UploadError(
                        f"El archivo supera el límite de {settings.BATCH_MAX_ROWS} filas"
                    )
                if not row or row[0] is None or not _cell_text(row[0]):
                    continue
                value = _cell_text(row[0])
                if not _RUC.fullmatch(value):
                    invalid += 1
                elif value in rucs:
                    duplicates += 1
                else:
                    rucs[value] = None
        finally:
            workbook.close()
    except UploadError:
        raise
    except Exception:  # noqa: BLE001
        raise UploadError("El archivo no es un libro de Excel válido") from None
    if not rucs:
        raise UploadError("No se encontraron RUC válidos en la primera columna")
    return ParsedUpload(list(rucs), invalid, duplicates)
