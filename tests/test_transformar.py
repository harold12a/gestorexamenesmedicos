"""Pruebas del Paso B (Transform)."""
import pytest

from pipeline.transformar import (clasificar, encontrar_fechas, huella_contenido, limpiar_texto,
                                  transformar, unificar_metadatos)


def extraido(document_id="DOC-AAA", content="", status="extracted", **extra):
    """Crea un documento 'extraído' falso para probar la transformación."""
    return {"document_id": document_id, "filename": extra.get("filename", "doc.pdf"), "document_type": "pdf",
            "ingested_at": extra.get("ingested_at", "2026-12-01T08:00:00-05:00"), "content": content,
            "metadata": extra.get("metadata", {}), "extraction_status": status, "errors": extra.get("errors", [])}


TEXTO_VALIDO = ("PROCEDIMIENTO DE AGENDAMIENTO\nVigente desde: 2026-09-01\n"
                "Paso 1. Recibir la solicitud con nombre, cédula y tipo de examen.")


def test_limpiar_texto_quita_espacios_y_lineas_vacias_de_mas():
    assert limpiar_texto("Fecha:   03\xa0\xa0de\n\n\n\n  Nombre:  ANA  ") == "Fecha: 03 de\n\nNombre: ANA"


@pytest.mark.parametrize("texto, esperado", [
    ("Fecha del examen: 03 de noviembre de 2026", ["2026-11-03"]),
    ("Actualizado el 15/10/2026", ["2026-10-15"]),
    ("Vigente desde: 2026-09-01", ["2026-09-01"]),
    ("31 de febrero de 2026 y 13/13/2026", []),                       # fechas imposibles se ignoran
    ("2026-01-05, luego 03 de marzo de 2026", ["2026-01-05", "2026-03-03"]),  # orden de aparición
])
def test_encontrar_fechas(texto, esperado):
    assert encontrar_fechas(texto) == esperado


def test_unificar_metadatos_acepta_sinonimos():
    assert unificar_metadatos({"Titulo": "X", "Autor": "Y"}) == {"title": "X", "author": "Y", "subject": None}


def test_clasificar_por_asunto_y_por_palabras_clave():
    assert clasificar("certificados", None, "x.pdf", "") == "certificados"
    assert clasificar(None, None, "portafolio.pdf", "Sedes y horarios") == "servicios"
    assert clasificar(None, None, "x.pdf", "Un texto cualquiera") == "otros"


def test_huella_ignora_mayusculas_tildes_y_espacios():
    assert huella_contenido("Examen  Médico\nde INGRESO") == huella_contenido("examen medico de ingreso")


def test_transformar_produce_el_esquema_comun():
    doc = transformar(extraido(content=TEXTO_VALIDO, filename="Procedimiento.PDF"))
    assert doc.category == "procedimientos"
    assert doc.document_date == "2026-09-01"
    assert doc.source_key == "procedimiento.pdf"          # identidad: nombre en minúsculas
    assert doc.extraction_status == "extracted"           # se conserva para la validación
