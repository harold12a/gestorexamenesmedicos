"""Pruebas del módulo de validación (Entregable 4): válidos, duplicados y rechazados, con su motivo."""
from dataclasses import asdict

from pipeline.transformar import transformar
from pipeline.validar import marcar_duplicados, validar

TEXTO = ("PROCEDIMIENTO DE AGENDAMIENTO\nVigente desde: 2026-09-01\n"
         "Paso 1. Recibir la solicitud con nombre, cédula y tipo de examen.")


def doc(document_id="DOC-1", content=TEXTO, filename="proc.pdf", ingreso="2026-12-01T08:00:00-05:00",
        status="extracted", errors=None):
    """Documento transformado de prueba (como dict, igual que en el staging)."""
    return asdict(transformar({"document_id": document_id, "filename": filename, "document_type": "pdf",
                               "ingested_at": ingreso, "content": content, "metadata": {},
                               "extraction_status": status, "errors": errors or []}))


def reglas(resultado):
    return {h.regla for h in resultado.hallazgos}


def test_documento_correcto_es_valido_sin_hallazgos():
    r = validar(doc())
    assert r.estado == "valido"
    assert r.hallazgos == []


def test_extraccion_fallida_se_rechaza_con_motivo():
    r = validar(doc(content="", status="empty", errors=["sin texto"]))
    assert r.estado == "rechazado"
    assert {"extraccion_exitosa", "contenido_minimo"} <= reglas(r)
    assert any("sin texto" in h.mensaje for h in r.hallazgos)


def test_texto_corto_se_rechaza():
    r = validar(doc(content="Hola"))
    assert r.estado == "rechazado" and "contenido_minimo" in reglas(r)


def test_faltan_campos_obligatorios():
    d = doc()
    d["content_hash"] = ""
    assert validar(d).estado == "rechazado"


def test_avisos_no_rechazan():
    r = validar(doc(content="Manual de uso del sistema de agendamiento de exámenes, sin fecha ni categoría clara."))
    assert r.estado == "valido"
    assert {"tiene_fecha"} <= reglas(r)
    assert all(h.severidad == "aviso" for h in r.hallazgos)


def test_fecha_improbable_genera_aviso():
    r = validar(doc(content=TEXTO.replace("2026-09-01", "1985-09-01")))
    assert r.estado == "valido" and "fecha_razonable" in reglas(r)


def test_mismo_texto_en_otro_archivo_es_duplicado():
    docs = [doc("DOC-2", filename="copia.pdf", ingreso="2026-12-01T09:00:00-05:00"),
            doc("DOC-1", filename="proc.pdf", ingreso="2026-12-01T08:00:00-05:00")]
    resultados = [validar(d) for d in docs]
    marcar_duplicados(docs, resultados)
    copia, original = resultados
    assert original.estado == "valido"
    assert copia.estado == "duplicado" and copia.duplicado_de == "DOC-1"
    assert "contenido_unico_en_lote" in reglas(copia)


def test_dos_versiones_del_mismo_archivo_se_usa_la_mas_reciente():
    vieja = doc("DOC-V1", filename="proc.pdf", ingreso="2026-12-01T08:00:00-05:00")
    nueva = doc("DOC-V2", content=TEXTO + "\nPaso 2. Nuevo.", filename="proc.pdf", ingreso="2026-12-02T08:00:00-05:00")
    resultados = [validar(vieja), validar(nueva)]
    marcar_duplicados([vieja, nueva], resultados)
    assert resultados[0].estado == "duplicado" and "version_mas_reciente" in reglas(resultados[0])
    assert resultados[1].estado == "valido"


def test_rechazados_no_cuentan_para_duplicados():
    vacio1, vacio2 = doc("DOC-A", content="", status="empty"), doc("DOC-B", content="", status="empty", filename="b.pdf")
    resultados = [validar(vacio1), validar(vacio2)]
    marcar_duplicados([vacio1, vacio2], resultados)
    assert [r.estado for r in resultados] == ["rechazado", "rechazado"]
