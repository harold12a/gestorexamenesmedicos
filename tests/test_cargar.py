"""Pruebas de la persistencia (Etapa 3): idempotencia, regla de versiones, duplicados y trazabilidad."""
import json
from dataclasses import asdict

from sqlalchemy import func, select

from pipeline.cargar import cargar_lote
from pipeline.modelos import Documento, EjecucionETL, HallazgoValidacion, Procesamiento, Sesion
from pipeline.transformar import transformar
from pipeline.validar import marcar_duplicados, validar

SERVICIOS = "PORTAFOLIO DE SERVICIOS\nActualizado el 15/10/2026\nExamen de ingreso: optometría y audiometría."
PROCEDIMIENTO = "PROCEDIMIENTO DE AGENDAMIENTO\nVigente desde: 2026-09-01\nPaso 1. Recibir la solicitud del servidor."


def preparar(carpeta, archivos, ingreso="2026-12-01T08:00:00-05:00"):
    """Simula E + T + V: escribe en la carpeta los documentos validados, como los deja validar.py.
    archivos = [(document_id, filename, texto), ...]  (texto vacío = documento sin texto)"""
    carpeta.mkdir(parents=True, exist_ok=True)
    docs = [asdict(transformar({"document_id": i, "filename": f, "document_type": "pdf", "ingested_at": ingreso,
                                "content": t, "metadata": {}, "extraction_status": "extracted" if t else "empty",
                                "errors": [] if t else ["sin texto"]}))
            for i, f, t in archivos]
    resultados = [validar(d) for d in docs]
    marcar_duplicados(docs, resultados)
    for d, r in zip(docs, resultados):
        (carpeta / f"{d['document_id']}.json").write_text(
            json.dumps({"documento": d, "validacion": asdict(r)}, ensure_ascii=False), encoding="utf-8")
    return carpeta


def contar(modelo):
    with Sesion() as s:
        return s.scalar(select(func.count()).select_from(modelo))


def documento(source_key):
    with Sesion() as s:
        return s.scalar(select(Documento).where(Documento.source_key == source_key))


def test_cargar_dos_veces_no_duplica(bd_limpia, tmp_path):
    carpeta = preparar(tmp_path, [("DOC-S1", "servicios.pdf", SERVICIOS), ("DOC-P1", "proc.pdf", PROCEDIMIENTO)])
    primera, segunda = cargar_lote(carpeta), cargar_lote(carpeta)
    assert (primera.insertados, segunda.insertados, segunda.sin_cambios) == (2, 0, 2)
    assert contar(Documento) == 2
    assert contar(EjecucionETL) == 2


def test_se_registran_validos_duplicados_y_rechazados(bd_limpia, tmp_path):
    carpeta = preparar(tmp_path, [("DOC-S1", "servicios.pdf", SERVICIOS),
                                  ("DOC-C1", "copia.pdf", SERVICIOS),
                                  ("DOC-V1", "vacio.pdf", "")])
    e = cargar_lote(carpeta)
    assert (e.validos, e.duplicados, e.rechazados) == (1, 1, 1)
    assert contar(Documento) == 1                       # solo el válido queda vigente
    assert contar(Procesamiento) == 3                   # pero los 3 quedan registrados
    with Sesion() as s:
        reglas = set(s.scalars(select(HallazgoValidacion.regla)))
    assert {"contenido_unico_en_lote", "extraccion_exitosa"} <= reglas


def test_contenido_nuevo_crea_nueva_version(bd_limpia, tmp_path):
    cargar_lote(preparar(tmp_path / "v1", [("DOC-P1", "proc.pdf", PROCEDIMIENTO)]))
    e = cargar_lote(preparar(tmp_path / "v2", [("DOC-P2", "proc.pdf", PROCEDIMIENTO + "\nPaso 2. Nuevo paso.")]))
    assert e.actualizados == 1
    d = documento("proc.pdf")
    assert (d.version, d.file_hash) == (2, "DOC-P2")
    assert contar(Documento) == 1                       # sigue siendo UN documento, ahora en v2


def test_archivo_reguardado_con_mismo_texto_no_cambia_version(bd_limpia, tmp_path):
    cargar_lote(preparar(tmp_path / "a", [("DOC-P1", "proc.pdf", PROCEDIMIENTO)]))
    e = cargar_lote(preparar(tmp_path / "b", [("DOC-P1-BIS", "proc.pdf", PROCEDIMIENTO)]))
    assert e.sin_cambios == 1
    assert documento("proc.pdf").version == 1


def test_version_nueva_invalida_no_reemplaza_la_vigente(bd_limpia, tmp_path):
    cargar_lote(preparar(tmp_path / "a", [("DOC-P1", "proc.pdf", PROCEDIMIENTO)]))
    e = cargar_lote(preparar(tmp_path / "b", [("DOC-P2", "proc.pdf", "")]))
    assert e.rechazados == 1
    d = documento("proc.pdf")
    assert (d.version, d.file_hash) == (1, "DOC-P1")


def test_mismo_contenido_en_otra_carga_se_omite(bd_limpia, tmp_path):
    cargar_lote(preparar(tmp_path / "lunes", [("DOC-S1", "servicios.pdf", SERVICIOS)]))
    e = cargar_lote(preparar(tmp_path / "martes", [("DOC-X1", "reenviado.pdf", SERVICIOS)]))
    assert (e.duplicados, e.insertados) == (1, 0)
    with Sesion() as s:
        assert "duplicado_en_base" in set(s.scalars(select(HallazgoValidacion.regla)))


def test_json_danado_no_detiene_la_carga(bd_limpia, tmp_path):
    carpeta = preparar(tmp_path, [("DOC-S1", "servicios.pdf", SERVICIOS)])
    (carpeta / "DOC-ROTO.json").write_text("{esto no es json", encoding="utf-8")
    e = cargar_lote(carpeta)
    assert (e.errores, e.insertados, e.estado) == (1, 1, "con_errores")
