from datetime import date
from io import BytesIO

import pytest
from openpyxl import load_workbook
from pydantic import ValidationError

from app.modules.reportes import format_export
from app.modules.reservas import QuoteRequest


def quote(**overrides):
    return QuoteRequest.model_validate({
        "ci":"00000001", "placa":"1234bol", "rfid":"abcd001f", "id_manguera":1,
        "litros":"1.25", "evidencia":"ALTERNATIVA_SIMULADA", **overrides,
    })


def test_identificadores_academicos():
    valid = quote()
    assert (valid.ci, valid.placa, valid.rfid) == ("00000001","1234BOL","ABCD001F")


@pytest.mark.parametrize("field,value", [
    ("ci","1234567"), ("ci","1234A678"), ("placa","1234-BO"), ("placa","１２３４BOL"),
    ("rfid","0000G000"), ("rfid","000000001"),
])
def test_rechaza_formato(field, value):
    with pytest.raises(ValidationError):
        quote(**{field:value})


def test_exportaciones_con_tildes():
    text = "áéíóúñü ÁÉÍÓÚÑÜ"
    args = ("Estaciones",["nombre"],[{"nombre":text}],date.today(),date.today())
    csv, _ = format_export("csv", *args)
    assert text in csv.decode("utf-8-sig")
    excel, _ = format_export("xlsx", *args)
    assert load_workbook(BytesIO(excel)).active["A4"].value == text


def test_hora_boliviana_y_fecha_civil():
    from datetime import datetime
    from app.modules.reportes import printable

    assert printable(datetime(2025, 1, 7, 2, 3, 4)) == "06/01/2025 22:03:04"
    assert printable(date(2025, 1, 7)) == "07/01/2025"
