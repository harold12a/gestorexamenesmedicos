"""Pruebas del Paso A (Extract)."""
import pytest

from pipeline.extraer import extraer


def test_pdf_con_texto_se_extrae_completo(crear_pdf):
    ruta = crear_pdf("servicios.pdf", ["Portafolio de servicios", "Sedes y horarios"],
                     {"title": "Portafolio", "subject": "servicios"})
    doc = extraer(ruta)
    assert doc.extraction_status == "extracted"
    assert doc.document_id.startswith("DOC-") and len(doc.document_id) == 16
    assert doc.filename == "servicios.pdf"
    assert doc.document_type == "pdf"
    assert doc.pages == 2
    assert "Portafolio de servicios" in doc.content
    assert doc.metadata["title"] == "Portafolio"
    assert doc.errors == []


def test_mismo_archivo_produce_mismo_id(crear_pdf):
    ruta = crear_pdf("a.pdf", ["Texto de prueba"])
    assert extraer(ruta).document_id == extraer(ruta).document_id


def test_pdf_sin_texto_queda_empty(crear_pdf):
    doc = extraer(crear_pdf("escaneado.pdf", [""]))
    assert doc.extraction_status == "empty"
    assert "OCR" in doc.errors[0]


def test_tipo_no_soportado_no_lanza_error(tmp_path):
    ruta = tmp_path / "notas.docx"
    ruta.write_bytes(b"no es un pdf")
    doc = extraer(ruta)
    assert doc.extraction_status == "error"
    assert "no soportado" in doc.errors[0]


def test_pdf_danado_queda_como_error(tmp_path):
    ruta = tmp_path / "danado.pdf"
    ruta.write_bytes(b"%PDF-1.4 esto no es un pdf real")
    doc = extraer(ruta)
    assert doc.extraction_status == "error"


def test_archivo_inexistente_lanza_error():
    with pytest.raises(FileNotFoundError):
        extraer("no_existe.pdf")
