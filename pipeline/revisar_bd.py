"""Revisa lo que el ETL dejó en la base: documentos, ejecuciones, procesamientos, hallazgos y control de duplicados.
Uso:
    python -m pipeline.revisar_bd                (ver resultados)
    python -m pipeline.revisar_bd --reiniciar    (⚠️ borra SOLO las tablas del ETL para empezar de cero)
"""
import sys

import pandas as pd
from sqlalchemy import func, select

from .modelos import Base, Documento, EjecucionETL, HallazgoValidacion, Procesamiento, Sesion, crear_tablas, engine

pd.set_option("display.width", 220)
pd.set_option("display.max_columns", 20)
pd.set_option("display.max_colwidth", 70)


def _tabla(titulo, df):
    print(f"\n=== {titulo} ({len(df)}) ===")
    print(df.to_string(index=False) if len(df) else "(vacío)")


def revisar():
    """Muestra el estado de la base y verifica que no haya duplicados."""
    crear_tablas()
    with Sesion() as s:
        leer = lambda consulta: pd.read_sql(consulta, s.bind)
        docs = leer(select(Documento.id, Documento.filename, Documento.version, Documento.category,
                           Documento.document_date, Documento.file_hash, Documento.ultima_actualizacion))
        ejec = leer(select(EjecucionETL.id, EjecucionETL.estado, EjecucionETL.total, EjecucionETL.validos,
                           EjecucionETL.duplicados, EjecucionETL.rechazados, EjecucionETL.insertados,
                           EjecucionETL.actualizados, EjecucionETL.sin_cambios, EjecucionETL.errores)
                    .order_by(EjecucionETL.id))
        ultima = int(ejec["id"].max()) if len(ejec) else 0
        procs = leer(select(Procesamiento.filename, Procesamiento.estado_validacion, Procesamiento.accion,
                            Procesamiento.version, Procesamiento.mensaje).where(Procesamiento.ejecucion_id == ultima))
        procs["version"] = procs["version"].astype("Int64")
        hallazgos = leer(select(HallazgoValidacion.severidad, HallazgoValidacion.regla, func.count().label("veces"))
                         .join(Procesamiento).where(Procesamiento.ejecucion_id == ultima)
                         .group_by(HallazgoValidacion.severidad, HallazgoValidacion.regla))
        dup_texto = s.execute(select(Documento.content_hash, func.count())
                              .group_by(Documento.content_hash).having(func.count() > 1)).all()
        dup_archivo = s.execute(select(Documento.source_key, func.count())
                                .group_by(Documento.source_key).having(func.count() > 1)).all()

    _tabla("DOCUMENTOS VIGENTES", docs)
    _tabla("EJECUCIONES DEL ETL", ejec.tail(10))
    _tabla(f"PROCESAMIENTOS DE LA ÚLTIMA EJECUCIÓN (#{ultima})", procs)
    _tabla(f"HALLAZGOS DE VALIDACIÓN DE LA ÚLTIMA EJECUCIÓN (#{ultima})", hallazgos)

    print("\n=== CONTROL DE DUPLICADOS ===")
    print(f"Mismo archivo más de una vez:  {len(dup_archivo)}  " + ("✅" if not dup_archivo else f"❌ {dup_archivo}"))
    print(f"Mismo contenido más de una vez: {len(dup_texto)}  " + ("✅" if not dup_texto else f"❌ {dup_texto}"))


def reiniciar():
    """Borra únicamente las tablas del ETL. No toca asignaciones ni historial de la aplicación."""
    if input("Esto borra los documentos y el historial del ETL. Escribe SI para continuar: ") != "SI":
        print("Cancelado.")
        return
    Base.metadata.drop_all(engine)
    crear_tablas()
    print("Tablas del ETL reiniciadas (vacías).")


if __name__ == "__main__":
    reiniciar() if "--reiniciar" in sys.argv else revisar()
