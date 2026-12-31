"""Invented data only. Hosts end in .invalid, so nothing can reach a real service."""

import io
from typing import Any

import openpyxl

from fup_consult.models import GeneralData, ProviderData, Representante

RUCS = [f"2000000000{n}" for n in range(1, 8)]
FUP = "https://fup.invalid/ficha/{}/resumen"
PERFIL = "https://perfil.invalid/ficha/{}"


def resumen(ruc: str, name: str = "EMPRESA FICTICIA SAC") -> dict[str, Any]:
    return {
        "resultadoT01": {"codigo": "00"},
        "datosSunat": {"ruc": ruc, "razon": name, "estado": "ACTIVO", "distrito": "DISTRITO"},
        "conformacion": {
            "socios": [{"razonSocial": "PERSONA FICTICIA", "nroDocumento": "00000000"}],
            "representantes": [],
            "organosAdm": [],
        },
    }


def perfil() -> dict[str, Any]:
    return {
        "resultadoT01": {"codigo": "00"},
        "proveedorT01": {"telefonos": ["900000000"], "emails": ["a@example.invalid"]},
    }


def provider(
    ruc: str, name: str = "EMPRESA FICTICIA SAC", error: str | None = None
) -> ProviderData:
    return ProviderData(
        general=GeneralData(ruc, name, "ACTIVO", "HABIDO", "SAC", telefonos=["900000000"]),
        socios=[],
        representantes=[Representante("PERSONA FICTICIA", "DNI", "00000000")],
        organos_administracion=[],
        experiencia=[],
        error_message=error,
    )


def workbook(values: list[object], header: str = "RUC") -> bytes:
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.append([header])
    for value in values:
        sheet.append([value])
    output = io.BytesIO()
    book.save(output)
    return output.getvalue()
