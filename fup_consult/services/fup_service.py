"""Turns the client's dictionary into the domain objects used by views and exports."""

import logging

from fup_consult.models import (
    GeneralData,
    OrganoAdministracion,
    ProviderData,
    Representante,
    Socio,
)
from fup_consult.services.osce_client import OSCEAPIException, OSCEClient

logger = logging.getLogger(__name__)


class FUPService:
    def __init__(self, client: OSCEClient | None = None) -> None:
        self.client = client or OSCEClient()

    def get_provider_data(self, ruc: str) -> ProviderData:
        """Returns the record, or an empty one with ``error_message`` set."""
        try:
            raw = self.client.get_provider_general_data(ruc)
        except OSCEAPIException as error:
            logger.warning("Lookup failed: %s", error)
            return ProviderData(
                general=GeneralData(
                    ruc=ruc,
                    razon_social="",
                    estado="",
                    condicion="",
                    tipo_contribuyente="",
                ),
                socios=[],
                representantes=[],
                organos_administracion=[],
                experiencia=[],
                error_message=str(error),
            )

        general = GeneralData(
            ruc=raw["ruc"],
            razon_social=raw["razon_social"],
            estado=raw["estado"],
            condicion=raw["condicion"],
            tipo_contribuyente=raw["tipo_contribuyente"],
            domicilio=raw["domicilio"],
            departamento=raw["departamento"],
            provincia=raw["provincia"],
            distrito=raw["distrito"],
            personeria=raw["personeria"],
            telefonos=raw["telefonos"],
            emails=raw["emails"],
            contacto_disponible=raw["contacto_disponible"],
        )
        socios = [
            Socio(
                **{**item, "porcentaje_participacion": _optional(item, "porcentaje_participacion")}
            )
            for item in raw["socios"]
        ]
        return ProviderData(
            general=general,
            socios=socios,
            representantes=[Representante(**item) for item in raw["representantes"]],
            organos_administracion=[OrganoAdministracion(**item) for item in raw["organos"]],
            experiencia=[],  # contract history is not retrieved
        )


def _optional(item: dict[str, object], key: str) -> str | None:
    value = item.get(key)
    return None if value in (None, "") else str(value)
