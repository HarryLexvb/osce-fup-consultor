"""HTTP client for the two public JSON endpoints used by the application."""

import logging
import re
import threading
import time
from collections.abc import Callable
from typing import Any

import httpx
from django.conf import settings

logger = logging.getLogger(__name__)

RETRY_STATUSES = {429, 500, 502, 503, 504}


class OSCEAPIException(Exception):
    """The service did not return a usable record. The message holds no personal data."""


def _list(value: object) -> list[Any]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise OSCEAPIException("The response has an unexpected shape")
    return value


def _scalar(value: object) -> object:
    if value is None or isinstance(value, (str, int, float)):
        return value
    raise OSCEAPIException("The response has an unexpected shape")


class Throttle:
    """Spaces request starts evenly, shared by the threads of one process."""

    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.clock, self.sleep = clock, sleep
        self.lock = threading.Lock()
        self.next_start = 0.0

    def wait(self, per_second: int) -> None:
        if not per_second:
            return
        with self.lock:
            now = self.clock()
            start = max(now, self.next_start)
            self.next_start = start + 1 / per_second
        if start > now:
            self.sleep(start - now)


throttle = Throttle()


class OSCEClient:
    def __init__(
        self,
        perfilprov_base: str | None = None,
        fup_base: str | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.perfilprov_base = perfilprov_base or settings.OSCE_PERFILPROV_BASE
        self.fup_base = fup_base or settings.OSCE_FUP_BASE
        self.timeout = timeout or settings.OSCE_API_TIMEOUT
        self.max_retries = settings.OSCE_API_MAX_RETRIES if max_retries is None else max_retries
        self.sleep = sleep

    def _get_json(self, url: str) -> dict[str, Any]:
        """GET with retries for timeouts, connection errors, 429 and 5xx."""
        for attempt in range(self.max_retries + 1):
            throttle.wait(settings.OSCE_MAX_REQUESTS_PER_SECOND)
            try:
                response = httpx.get(url, timeout=self.timeout)
            except httpx.TimeoutException:
                problem = "Request timeout"
            except httpx.RequestError as error:
                problem = f"Request error ({type(error).__name__})"
            else:
                if response.status_code not in RETRY_STATUSES:
                    return self._parse(response)
                problem = f"HTTP error {response.status_code}"
            if attempt < self.max_retries:
                self.sleep(2.0**attempt)
        raise OSCEAPIException(problem)

    @staticmethod
    def _parse(response: httpx.Response) -> dict[str, Any]:
        if response.status_code != 200:
            raise OSCEAPIException(f"HTTP error {response.status_code}")
        try:
            data = response.json()
        except ValueError:
            raise OSCEAPIException("The response is not JSON") from None
        if not isinstance(data, dict) or not isinstance(data.get("resultadoT01"), dict):
            raise OSCEAPIException("The response has an unexpected shape")
        result = data["resultadoT01"]
        if result.get("codigo") != "00":
            # The provider's free text is never kept: it can hold personal data or newlines.
            code = re.sub(r"[^0-9A-Za-z_-]", "", str(result.get("codigo")))[:10]
            raise OSCEAPIException(f"API returned error code {code}")
        return data

    def get_provider_general_data(self, ruc: str) -> dict[str, Any]:
        """Main record plus, when available, phones and emails.

        ``contacto_disponible`` is False when the second request failed, so that a
        missing answer is never reported as "this supplier has no phone numbers".
        """
        data = self._get_json(f"{self.fup_base}/ficha/{ruc}/resumen")
        datos = data.get("datosSunat")
        if not isinstance(datos, dict) or not datos:
            raise OSCEAPIException("No data found for this RUC")
        conformacion = data.get("conformacion") or {}
        if not isinstance(conformacion, dict):
            raise OSCEAPIException("The response has an unexpected shape")

        telefonos: list[str] = []
        emails: list[str] = []
        contact_available = True
        try:
            profile = (
                self._get_json(f"{self.perfilprov_base}/ficha/{ruc}").get("proveedorT01") or {}
            )
            if not isinstance(profile, dict):
                raise OSCEAPIException("The response has an unexpected shape")
            telefonos = [str(item) for item in _list(profile.get("telefonos")) if item]
            emails = [str(item) for item in _list(profile.get("emails")) if item]
        except OSCEAPIException as error:
            contact_available = False
            logger.warning("Contact data unavailable: %s", error)

        def text(source: dict[str, Any], key: str) -> str:
            return str(source.get(key) or "").strip()

        def people(key: str) -> list[dict[str, Any]]:
            return [item for item in _list(conformacion.get(key)) if isinstance(item, dict)]

        place = [text(datos, key) for key in ("distrito", "provincia", "departamento")]
        return {
            "ruc": text(datos, "ruc") or ruc,
            "razon_social": text(datos, "razon"),
            "estado": text(datos, "estado"),
            "condicion": text(datos, "condicion"),
            "tipo_contribuyente": text(datos, "tipoEmpresa"),
            "domicilio": ", ".join(place) if place[0] else "",
            "distrito": place[0],
            "provincia": place[1],
            "departamento": place[2],
            "personeria": text(datos, "personeria"),
            "telefonos": telefonos,
            "emails": emails,
            "contacto_disponible": contact_available,
            "socios": [
                {
                    "nombre_completo": text(item, "razonSocial"),
                    "tipo_documento": text(item, "siglaDocIde"),
                    "numero_documento": text(item, "nroDocumento"),
                    "porcentaje_participacion": _scalar(item.get("porcentajeAcciones")),
                    "numero_acciones": _scalar(item.get("numeroAcciones")),
                    "desc_tipo_documento": text(item, "descDocIde"),
                    "fecha_ingreso": text(item, "fechaIngreso"),
                }
                for item in people("socios")
            ],
            "representantes": [
                {
                    "nombre_completo": text(item, "razonSocial"),
                    "tipo_documento": text(item, "siglaDocIde"),
                    "numero_documento": text(item, "nroDocumento"),
                    "cargo": "REPRESENTANTE LEGAL",
                    "desc_tipo_documento": text(item, "descDocIde"),
                    "fecha_desde": text(item, "fechaIngreso"),
                }
                for item in people("representantes")
            ],
            "organos": [
                {
                    "nombre_completo": text(item, "apellidosNomb"),
                    "tipo_documento": text(item, "siglaDocIde"),
                    "numero_documento": text(item, "nroDocumento"),
                    "cargo": text(item, "descCargo"),
                    "desc_tipo_documento": text(item, "descDocIde"),
                    "tipo_organo": text(item, "descTipoOrgano"),
                    "fecha_desde": text(item, "fechaIngreso"),
                }
                for item in people("organosAdm")
            ],
        }
