"""Revisa lo que el ETL dejó en la base: documentos cargados, ejecuciones y control de duplicados.
Uso:
    python -m pipeline.revisar_bd                (ver resultados)
    python -m pipeline.revisar_bd --reiniciar    (⚠️ borra SOLO las tablas del ETL para empezar de cero)
"""
import sys

import pandas as pd
from sqlalchemy import func, select

from .modelos import Base, Documento, EjecucionETL, Sesion, crear_tablas, engine

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 20)


def revisar():
    """Muestra los documentos, las últimas ejecuciones y verifica que no haya duplicados."""
    crear_tablas()
    with Sesion() as s:
        docs = pd.read_sql(select(Documento.document_id, Documento.filename, Documento.category,
                                  Documento.document_date, Documento.word_count, Documento.loaded_at), s.bind)
        ejec = pd.read_sql(select(EjecucionETL.id, EjecucionETL.inicio, EjecucionETL.estado, EjecucionETL.total,
                                  EjecucionETL.insertados, EjecucionETL.actualizados, EjecucionETL.sin_cambios,
                                  EjecucionETL.omitidos, EjecucionETL.errores).order_by(EjecucionETL.id), s.bind)
        dup_contenido = s.execute(select(Documento.content_hash, func.count())
                                  .group_by(Documento.content_hash).having(func.count() > 1)).all()

    print(f"=== DOCUMENTOS EN LA BASE ({len(docs)}) ===")
    print(docs.to_string(index=False) if len(docs) else "(vacía)")
    print("\nPor categoría:", docs["category"].value_counts().to_dict() if len(docs) else {})

    print(f"\n=== EJECUCIONES DEL ETL ({len(ejec)}) ===")
    print(ejec.tail(10).to_string(index=False) if len(ejec) else "(ninguna)")

    print("\n=== CONTROL DE DUPLICADOS ===")
    print("Mismo document_id repetido:  0  (imposible: es la llave primaria)")
    print(f"Mismo contenido repetido:    {len(dup_contenido)}  "
          + ("✅ sin duplicados" if not dup_contenido else f"❌ revisar: {dup_contenido}"))


def reiniciar():
    """Borra únicamente las tablas del ETL (documentos y ejecuciones_etl). No toca asignaciones ni historial."""
    if input("Esto borra los documentos cargados y la bitácora del ETL. Escribe SI para continuar: ") != "SI":
        print("Cancelado.")
        return
    Base.metadata.drop_all(engine)
    crear_tablas()
    print("Tablas del ETL reiniciadas (vacías).")


if __name__ == "__main__":
    reiniciar() if "--reiniciar" in sys.argv else revisar()
