"""Pruebas de la importación del Excel (limpieza de datos de la app)."""
from datetime import datetime

import pytest

from src import config, db, demo
from src.importar_excel import a_fecha, a_hora, a_texto_numero, importar, normalizar_ciudad


@pytest.mark.parametrize("valor, anio, mes, esperado", [
    (datetime(2026, 7, 24, 7, 0), None, None, ("2026-07-24", "07:00", True)),
    ("21/072026", None, None, ("2026-07-21", None, True)),          # error de digitación real del Excel
    ("JUEVES 17 SEPT", 2026, None, ("2026-09-17", None, True)),
    ("VIERNES 21", 2026, 9, ("2026-09-21", None, True)),             # sin mes: usa el de la columna NOTAS
    ("SE REALIZO", None, None, (None, None, False)),
    (None, None, None, (None, None, True)),                          # vacío no es error
])
def test_a_fecha(valor, anio, mes, esperado):
    assert a_fecha(valor, anio, mes) == esperado


@pytest.mark.parametrize("valor, esperado", [("7:30 a. m.", "07:30"), ("2 PM", "14:00"), ("1 :00 p.m.", "13:00")])
def test_a_hora(valor, esperado):
    assert a_hora(valor) == esperado


def test_documentos_y_celulares_quedan_solo_con_digitos():
    assert a_texto_numero(7178225.0) == "7178225"
    assert a_texto_numero("318 285 37 97") == "3182853797"


def test_ciudades_se_normalizan():
    assert normalizar_ciudad("PALIMRA") == "PALMIRA"
    assert normalizar_ciudad("Tuluá") == "TULUA"


def test_demo_y_config_estan_de_acuerdo(tmp_path):
    """Protege la dependencia oculta entre demo.py, config.py e importar_excel.py:
    si los colores o los encabezados dejan de coincidir, esta prueba falla."""
    ruta_excel = demo.generar(40, tmp_path / "demo.xlsx")
    con = db.conectar(tmp_path / "prueba.db")
    reporte = importar(con, ruta_excel)
    datos = db.todas(con)
    assert reporte["conteo"]["importados"] == 40
    assert "POR REVISAR" not in set(datos.estado)          # todos los colores se reconocieron
    assert set(datos.estado) <= set(config.ESTADOS)
    assert datos.nombre.notna().all() and datos.tipo_examen.notna().all()
