"""Consolidated batch exports: one definition of the tables, written as XLSX or CSV."""

import csv
import io
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Font, PatternFill

from fup_consult.exporters.cells import safe_cell

CSV_THRESHOLD = 10_000  # above this many suppliers the result is a CSV file
UNAVAILABLE = "No disponible"
Record = dict[str, Any]


@dataclass(frozen=True)
class Table:
    title: str
    headers: tuple[str, ...]
    widths: tuple[int, ...]
    rows: Iterator[list[object]]


def _contact(record: Record, key: str) -> str:
    if record.get("contacto_disponible") is False:
        return UNAVAILABLE
    return ", ".join(str(item) for item in record.get(key) or [] if item)


def _consolidated(records: Sequence[Record]) -> Iterator[list[object]]:
    keys = (
        "ruc",
        "razon_social",
        "estado",
        "condicion",
        "tipo_contribuyente",
        "domicilio",
        "departamento",
        "provincia",
        "distrito",
    )
    for record in records:
        yield [
            *(record.get(key) for key in keys),
            _contact(record, "telefonos"),
            _contact(record, "emails"),
            record.get("num_socios", 0),
            record.get("num_representantes", 0),
            record.get("num_organos", 0),
        ]


def _people(
    records: Sequence[Record], key: str, fields: tuple[str, ...], empty: str
) -> Iterator[list[object]]:
    for record in records:
        company = [record.get("ruc"), record.get("razon_social")]
        people = record.get(key) or []
        if not people:
            yield [*company, empty, *[""] * (len(fields) - 1)]
        for person in people:
            yield [*company, *(person.get(field) for field in fields)]


def tables(records: Sequence[Record]) -> list[Table]:
    company = ("RUC Empresa", "Razón Social Empresa")
    document = ("Tipo Doc", "Descripción Documento", "Número Documento")
    base = ("nombre_completo", "tipo_documento", "desc_tipo_documento", "numero_documento")
    return [
        Table(
            "Datos Consolidados",
            (
                "RUC",
                "Razón Social",
                "Estado",
                "Condición",
                "Tipo de Contribuyente",
                "Domicilio",
                "Departamento",
                "Provincia",
                "Distrito",
                "Teléfonos",
                "Emails",
                "N° Socios",
                "N° Representantes",
                "N° Órganos Administración",
            ),
            (15, 40, 15, 15, 30, 40, 15, 15, 15, 25, 30, 12, 18, 25),
            _consolidated(records),
        ),
        Table(
            "Socios Detallados",
            (
                *company,
                "Nombre Completo Socio",
                *document,
                "Participación %",
                "Número de Acciones",
                "Fecha Ingreso",
            ),
            (15, 35, 40, 12, 25, 18, 15, 18, 15),
            _people(
                records,
                "socios",
                (*base, "porcentaje_participacion", "numero_acciones", "fecha_ingreso"),
                "Sin socios registrados",
            ),
        ),
        Table(
            "Representantes Detallados",
            (*company, "Nombre Completo", *document, "Cargo", "Fecha Desde"),
            (15, 35, 40, 12, 25, 18, 30, 15),
            _people(
                records,
                "representantes",
                (*base, "cargo", "fecha_desde"),
                "Sin representantes registrados",
            ),
        ),
        Table(
            "Organos Administracion",
            (*company, "Nombre Completo", *document, "Tipo de Órgano", "Cargo", "Fecha Desde"),
            (15, 35, 40, 12, 25, 18, 25, 30, 15),
            _people(
                records,
                "organos_administracion",
                (*base, "tipo_organo", "cargo", "fecha_desde"),
                "Sin órganos de administración registrados",
            ),
        ),
    ]


def _summary(records: Sequence[Record], filename: str) -> list[list[object]]:
    rows: list[list[object]] = [
        ["RESUMEN DE PROCESAMIENTO BATCH"],
        [],
        ["Archivo Original", filename],
        ["Fecha de Procesamiento", datetime.now().strftime("%d/%m/%Y %H:%M:%S")],
        ["Total de RUCs Procesados", len(records)],
    ]
    for title, key, limit in (("Estado", "estado", None), ("Tipo", "tipo_contribuyente", 15)):
        counts = Counter(record.get(key) or "DESCONOCIDO" for record in records)
        rows += [[], [title, "Cantidad"]]
        rows += [[name, total] for name, total in counts.most_common(limit)]
    return rows


def generate_xlsx(records: Sequence[Record], filename: str) -> bytes:
    workbook = Workbook(write_only=True)
    summary = workbook.create_sheet("Resumen")
    summary.column_dimensions["A"].width = 35
    summary.column_dimensions["B"].width = 30
    for row in _summary(records, filename):
        summary.append([safe_cell(value) for value in row])

    fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    font = Font(color="FFFFFF", bold=True)
    for table in tables(records):
        sheet = workbook.create_sheet(table.title)
        sheet.freeze_panes = "A2"
        for index, width in enumerate(table.widths):
            sheet.column_dimensions[chr(ord("A") + index)].width = width
        header = []
        for title in table.headers:
            cell = WriteOnlyCell(sheet, value=title)
            cell.fill, cell.font = fill, font
            header.append(cell)
        sheet.append(header)
        for row in table.rows:
            sheet.append([safe_cell(value) for value in row])
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def generate_csv(records: Sequence[Record], filename: str) -> bytes:
    output = io.StringIO()
    writer = csv.writer(output)
    for row in _summary(records, filename):
        writer.writerow([safe_cell(value) for value in row])
    for table in tables(records):
        writer.writerows([[], [f"## {table.title.upper()}"], table.headers])
        for row in table.rows:
            writer.writerow([safe_cell(value) for value in row])
    return output.getvalue().encode("utf-8-sig")


def generate_result(records: Sequence[Record], filename: str) -> tuple[bytes, str]:
    if len(records) > CSV_THRESHOLD:
        return generate_csv(records, filename), "csv"
    return generate_xlsx(records, filename), "xlsx"
