"""ETL — Paso C (Load): guarda los resultados en la base de datos, de forma IDEMPOTENTE.

Guarda TODO lo que pasó (válidos, duplicados y rechazados, con sus hallazgos) y en la tabla
'documentos' solo la versión vigente de cada documento válido.

REGLA DE CAMBIOS (identidad = nombre del archivo; versión = huella del archivo):
  1. Archivo nuevo y válido                       → se INSERTA como versión 1.
  2. Mismo archivo, misma huella                  → SIN CAMBIOS (ejecutar dos veces no duplica).
  3. Mismo archivo, otra huella pero mismo texto  → SIN CAMBIOS (solo se volvió a guardar el PDF).
  4. Mismo archivo con texto nuevo y válido       → se ACTUALIZA y la versión sube (v1 → v2).
  5. Nueva versión inválida o duplicada           → se OMITE; se conserva la versión vigente.
  6. Otro archivo con el mismo texto de uno ya cargado → se OMITE como duplicado.

Entrada: salida/validados/*.json     Destino: documentos, ejecuciones_etl, procesamientos, hallazgos_validacion
Uso desde la terminal:  python -m pipeline.cargar
"""
import json
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import func, select

from .modelos import Documento, EjecucionETL, HallazgoValidacion, Procesamiento, Sesion, crear_tablas
from .validar import CARPETA_VALIDADOS

# Campos derivados que, si cambian sin que cambie el archivo (ej. nuevas reglas de clasificación), se refrescan.
CAMPOS_DERIVADOS = ["category", "title", "author", "document_date", "dates_found", "word_count"]


def _ahora():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _valores(d: dict) -> dict:
    """Convierte un documento validado en valores para la tabla documentos."""
    return {
        "source_key": d["source_key"], "file_hash": d["document_id"], "content_hash": d["content_hash"],
        "filename": d["filename"], "document_type": d["document_type"], "category": d["category"],
        "title": d.get("title"), "author": d.get("author"), "content": d["content"],
        "document_date": date.fromisoformat(d["document_date"]) if d.get("document_date") else None,
        "dates_found": d.get("dates_found", []), "word_count": d.get("word_count", 0),
    }


def cargar_documento(sesion, d: dict, validacion: dict) -> tuple:
    """Aplica la regla de cambios a UN documento. Devuelve (acción, documento o None, mensaje, hallazgos extra)."""
    if validacion["estado"] != "valido":
        motivos = [h["mensaje"] for h in validacion["hallazgos"] if h["severidad"] != "aviso"]
        return "omitido", None, " ".join(motivos) or f"Documento {validacion['estado']}.", []

    existente = sesion.scalar(select(Documento).where(Documento.source_key == d["source_key"]))
    nuevos = _valores(d)

    if existente is None:                                                         # regla 1 o 6
        otro = sesion.scalar(select(Documento).where(Documento.content_hash == d["content_hash"]))
        if otro:
            mensaje = f"Mismo contenido que '{otro.filename}', cargado antes."
            return "omitido", None, mensaje, [("duplicado_en_base", "duplicado", mensaje)]
        doc = Documento(**nuevos, version=1, primera_carga=_ahora(), ultima_actualizacion=_ahora())
        sesion.add(doc)
        return "insertado", doc, "Versión 1.", []

    if existente.file_hash == d["document_id"] or existente.content_hash == d["content_hash"]:   # reglas 2 y 3
        mensaje = "Mismo archivo." if existente.file_hash == d["document_id"] else "Archivo re-guardado, mismo texto."
        existente.file_hash = d["document_id"]
        cambiados = [c for c in CAMPOS_DERIVADOS if getattr(existente, c) != nuevos[c]]
        if cambiados:                                         # mismo texto, pero cambió una regla de transformación
            for c in cambiados:
                setattr(existente, c, nuevos[c])
            existente.ultima_actualizacion = _ahora()
            return "actualizado", existente, "Reprocesado, cambió: " + ", ".join(cambiados), []
        return "sin_cambios", existente, mensaje, []

    otro = sesion.scalar(select(Documento).where(Documento.content_hash == d["content_hash"],   # regla 6
                                                 Documento.id != existente.id))
    if otro:
        mensaje = f"La nueva versión tiene el mismo contenido que '{otro.filename}'; se conserva la versión vigente."
        return "omitido", None, mensaje, [("duplicado_en_base", "duplicado", mensaje)]

    for campo, valor in nuevos.items():                                           # regla 4
        setattr(existente, campo, valor)
    existente.version += 1
    existente.ultima_actualizacion = _ahora()
    return "actualizado", existente, f"Nueva versión v{existente.version}: el contenido cambió.", []


def cargar_lote(carpeta: Path = CARPETA_VALIDADOS) -> EjecucionETL:
    """Carga todos los documentos validados. Un documento con error no detiene a los demás."""
    crear_tablas()
    with Sesion() as sesion:
        ejecucion = EjecucionETL(inicio=_ahora(), estado="en_curso")
        sesion.add(ejecucion)
        sesion.commit()                       # queda registrado que la carga empezó, aunque luego falle

        conteo = {k: 0 for k in ["valido", "duplicado", "rechazado",
                                 "insertado", "actualizado", "sin_cambios", "omitido", "error"]}
        for ruta in sorted(Path(carpeta).glob("DOC-*.json")):
            try:
                item = json.loads(ruta.read_text(encoding="utf-8"))
                d, validacion = item["documento"], item["validacion"]
                accion, doc, mensaje, extra = cargar_documento(sesion, d, validacion)
                sesion.flush()                # asigna el id del documento nuevo
                estado = "duplicado" if extra else validacion["estado"]
                proc = Procesamiento(ejecucion_id=ejecucion.id, documento_id=doc.id if doc else None,
                                     file_hash=d["document_id"], filename=d["filename"], estado_validacion=estado,
                                     accion=accion, version=doc.version if doc else None, mensaje=mensaje)
                proc.hallazgos = [HallazgoValidacion(regla=h["regla"], severidad=h["severidad"], mensaje=h["mensaje"])
                                  for h in validacion["hallazgos"]]
                proc.hallazgos += [HallazgoValidacion(regla=r, severidad=s, mensaje=m) for r, s, m in extra]
                sesion.add(proc)
                sesion.commit()               # una transacción por documento
            except Exception as e:
                sesion.rollback()             # deshace solo este documento
                estado, accion = "rechazado", "error"
                sesion.add(Procesamiento(ejecucion_id=ejecucion.id, file_hash=ruta.stem, filename=ruta.name,
                                         estado_validacion=estado, accion=accion, mensaje=f"Error al cargar: {e}"))
                sesion.commit()
            conteo[estado] += 1
            conteo[accion] += 1

        ejecucion.fin = _ahora()
        ejecucion.total = conteo["valido"] + conteo["duplicado"] + conteo["rechazado"]
        ejecucion.validos, ejecucion.duplicados, ejecucion.rechazados = conteo["valido"], conteo["duplicado"], conteo["rechazado"]
        ejecucion.insertados, ejecucion.actualizados = conteo["insertado"], conteo["actualizado"]
        ejecucion.sin_cambios, ejecucion.errores = conteo["sin_cambios"], conteo["error"]
        ejecucion.estado = "con_errores" if conteo["error"] else "ok"
        sesion.commit()
        sesion.refresh(ejecucion)
        sesion.expunge(ejecucion)             # para poder leerla después de cerrar la sesión
        return ejecucion


def resumen_base() -> dict:
    """Cuántos documentos vigentes hay en la base por categoría."""
    with Sesion() as sesion:
        return dict(sesion.execute(select(Documento.category, func.count()).group_by(Documento.category)).all())


if __name__ == "__main__":
    e = cargar_lote()
    with Sesion() as s:
        for p in s.scalars(select(Procesamiento).where(Procesamiento.ejecucion_id == e.id)):
            print(f"{p.accion:<12} {p.estado_validacion:<10} {p.filename:<34} {p.mensaje or ''}")
    print(f"\nEjecución #{e.id} ({e.estado}): {e.validos} válidos, {e.duplicados} duplicados, {e.rechazados} rechazados "
          f"→ {e.insertados} insertados, {e.actualizados} actualizados, {e.sin_cambios} sin cambios, {e.errores} errores")
    print("Documentos vigentes por categoría:", resumen_base())
