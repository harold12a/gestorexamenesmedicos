"""Pruebas de los controles de seguridad del módulo de preguntas (sin llamar a Gemini)."""
import sqlite3

import pytest

from src import consulta_ia, db


@pytest.fixture
def base_temporal(tmp_path):
    ruta = tmp_path / "prueba.db"
    con = db.conectar(ruta)
    db.insertar(con, {"nombre": "PERSONA FICTICIA", "ciudad": "PALMIRA", "estado": "AGENDADO"})
    return con, ruta


def test_limpiar_sql_acepta_select_y_quita_formato():
    assert consulta_ia.limpiar_sql("```sql\nSELECT * FROM asignaciones;\n```") == "SELECT * FROM asignaciones"


@pytest.mark.parametrize("sql_peligroso", [
    "DELETE FROM asignaciones",
    "SELECT 1; DROP TABLE asignaciones",
    "WITH x AS (SELECT 1) UPDATE asignaciones SET estado='X'",
])
def test_limpiar_sql_rechaza_instrucciones_peligrosas(sql_peligroso):
    with pytest.raises(ValueError):
        consulta_ia.limpiar_sql(sql_peligroso)


def test_conexion_de_solo_lectura_no_puede_modificar(base_temporal):
    _, ruta = base_temporal
    con_ro = db.conectar(ruta, solo_lectura=True)
    with pytest.raises(sqlite3.OperationalError):
        con_ro.execute("DELETE FROM asignaciones")


def test_preguntar_con_ia_simulada(base_temporal):
    """Simula a Gemini: no usa internet ni la clave."""
    con, ruta = base_temporal

    class Respuesta:
        text = "SELECT ciudad, COUNT(*) AS total FROM asignaciones GROUP BY ciudad"

    class ClienteFalso:
        class models:
            @staticmethod
            def generate_content(**kwargs):
                return Respuesta()

    sql, resultado = consulta_ia.preguntar(con, "¿cuántos por ciudad?", ruta=ruta, cliente=ClienteFalso())
    assert resultado.to_dict("records") == [{"ciudad": "PALMIRA", "total": 1}]


def test_el_prompt_no_contiene_datos_de_personas(base_temporal):
    con, _ = base_temporal
    assert "PERSONA FICTICIA" not in consulta_ia.construir_prompt(con, "¿cuántos hay?")
