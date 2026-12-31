import httpx
import pytest

from fup_consult.services.fup_service import FUPService
from fup_consult.services.osce_client import OSCEAPIException, OSCEClient
from fup_consult.tests.helpers import FUP, PERFIL, RUCS, perfil, resumen

RUC = RUCS[0]


def client(retries: int = 0, pauses: list[float] | None = None) -> OSCEClient:
    return OSCEClient(max_retries=retries, sleep=(pauses if pauses is not None else []).append)


def test_complete_record(httpx_mock) -> None:
    httpx_mock.add_response(url=FUP.format(RUC), json=resumen(RUC))
    httpx_mock.add_response(url=PERFIL.format(RUC), json=perfil())
    data = FUPService(client()).get_provider_data(RUC)
    assert data.error_message is None
    assert data.general.telefonos == ["900000000"]
    assert data.general.contacto_disponible
    assert [s.nombre_completo for s in data.socios] == ["PERSONA FICTICIA"]


def test_failed_contact_request_is_not_reported_as_no_contacts(httpx_mock) -> None:
    httpx_mock.add_response(url=FUP.format(RUC), json=resumen(RUC))
    httpx_mock.add_response(url=PERFIL.format(RUC), status_code=404)
    data = FUPService(client()).get_provider_data(RUC)
    assert data.error_message is None and data.general.contacto_disponible is False


@pytest.mark.parametrize(
    "response",
    [
        {"status_code": 404},
        {"content": b"<html>"},
        {"json": []},
        {"json": {}},
        {"json": {"resultadoT01": {"codigo": "01", "mensaje": "no existe"}}},
        {"json": {"resultadoT01": {"codigo": "00"}}},
        {"json": resumen(RUC) | {"conformacion": "x"}},
    ],
)
def test_unusable_answers_are_errors(httpx_mock, response: dict) -> None:
    httpx_mock.add_response(url=FUP.format(RUC), **response)
    with pytest.raises(OSCEAPIException) as error:
        client().get_provider_general_data(RUC)
    assert RUC not in str(error.value)


def test_transient_errors_are_retried_with_backoff(httpx_mock) -> None:
    httpx_mock.add_exception(httpx.ReadTimeout("slow"), url=FUP.format(RUC))
    httpx_mock.add_response(url=FUP.format(RUC), status_code=503)
    httpx_mock.add_response(url=FUP.format(RUC), json=resumen(RUC))
    httpx_mock.add_response(url=PERFIL.format(RUC), json=perfil())
    pauses: list[float] = []
    assert client(2, pauses).get_provider_general_data(RUC)["ruc"] == RUC
    assert pauses == [1.0, 2.0]


def test_retries_are_limited(httpx_mock) -> None:
    for _ in range(2):
        httpx_mock.add_response(url=FUP.format(RUC), status_code=500)
    with pytest.raises(OSCEAPIException, match="500"):
        client(1).get_provider_general_data(RUC)
