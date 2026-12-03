"""Tablas del pipeline definidas con SQLAlchemy (ORM): cada clase de Python = una tabla.
Usa la misma base de la aplicación (data/emo.db, SQLite). Para PostgreSQL o MySQL basta con definir en el .env:
    DATABASE_URL=postgresql+psycopg://usuario:clave@localhost:5432/emo

Modelo:
    ejecuciones_etl 1 ──< procesamientos >── 0..1 documentos
                          procesamientos 1 ──< hallazgos_validacion
"""
import os
from datetime import date

from sqlalchemy import JSON, Date, ForeignKey, Integer, String, Text, create_engine, inspect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

from src.db import RUTA_DB

RUTA_DB.parent.mkdir(parents=True, exist_ok=True)
DATABASE_URL = os.environ.get("DATABASE_URL", f"sqlite:///{RUTA_DB.as_posix()}")


class Base(DeclarativeBase):
    """Clase base de la que heredan todas las tablas."""


class Documento(Base):
    """Documentos VÁLIDOS y su versión vigente. Una fila = un documento (no una versión)."""
    __tablename__ = "documentos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_key: Mapped[str] = mapped_column(String(255), unique=True)   # identidad: nombre del archivo
    version: Mapped[int] = mapped_column(Integer, default=1)            # sube cuando el contenido cambia
    file_hash: Mapped[str] = mapped_column(String(20))                  # document_id de la versión vigente
    content_hash: Mapped[str] = mapped_column(String(16), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    document_type: Mapped[str] = mapped_column(String(10))
    category: Mapped[str] = mapped_column(String(50), index=True)
    title: Mapped[str | None] = mapped_column(String(255))
    author: Mapped[str | None] = mapped_column(String(255))
    content: Mapped[str] = mapped_column(Text)
    document_date: Mapped[date | None] = mapped_column(Date)
    dates_found: Mapped[list] = mapped_column(JSON, default=list)
    word_count: Mapped[int] = mapped_column(Integer)
    primera_carga: Mapped[str] = mapped_column(String(32))
    ultima_actualizacion: Mapped[str] = mapped_column(String(32))


class EjecucionETL(Base):
    """Historial de ejecuciones: una fila por cada vez que se corre la carga."""
    __tablename__ = "ejecuciones_etl"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    inicio: Mapped[str] = mapped_column(String(32))
    fin: Mapped[str | None] = mapped_column(String(32))
    estado: Mapped[str] = mapped_column(String(20))          # en_curso | ok | con_errores
    total: Mapped[int] = mapped_column(Integer, default=0)
    validos: Mapped[int] = mapped_column(Integer, default=0)
    duplicados: Mapped[int] = mapped_column(Integer, default=0)
    rechazados: Mapped[int] = mapped_column(Integer, default=0)
    insertados: Mapped[int] = mapped_column(Integer, default=0)
    actualizados: Mapped[int] = mapped_column(Integer, default=0)
    sin_cambios: Mapped[int] = mapped_column(Integer, default=0)
    errores: Mapped[int] = mapped_column(Integer, default=0)

    procesamientos: Mapped[list["Procesamiento"]] = relationship(back_populates="ejecucion")


class Procesamiento(Base):
    """Estado del procesamiento: qué le pasó a CADA archivo en CADA ejecución (válidos, duplicados y rechazados)."""
    __tablename__ = "procesamientos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ejecucion_id: Mapped[int] = mapped_column(ForeignKey("ejecuciones_etl.id"), index=True)
    documento_id: Mapped[int | None] = mapped_column(ForeignKey("documentos.id"), index=True)  # vacío si no se cargó
    file_hash: Mapped[str] = mapped_column(String(64))
    filename: Mapped[str] = mapped_column(String(255))
    estado_validacion: Mapped[str] = mapped_column(String(20))   # valido | duplicado | rechazado
    accion: Mapped[str] = mapped_column(String(20))              # insertado | actualizado | sin_cambios | omitido | error
    version: Mapped[int | None] = mapped_column(Integer)
    mensaje: Mapped[str | None] = mapped_column(Text)

    ejecucion: Mapped[EjecucionETL] = relationship(back_populates="procesamientos")
    hallazgos: Mapped[list["HallazgoValidacion"]] = relationship(back_populates="procesamiento")


class HallazgoValidacion(Base):
    """Errores, duplicados y avisos de la validación: una fila por cada regla que no se cumplió."""
    __tablename__ = "hallazgos_validacion"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    procesamiento_id: Mapped[int] = mapped_column(ForeignKey("procesamientos.id"), index=True)
    regla: Mapped[str] = mapped_column(String(50), index=True)
    severidad: Mapped[str] = mapped_column(String(20))           # error | duplicado | aviso
    mensaje: Mapped[str] = mapped_column(Text)

    procesamiento: Mapped[Procesamiento] = relationship(back_populates="hallazgos")


engine = create_engine(DATABASE_URL)
Sesion = sessionmaker(engine)


def crear_tablas():
    """Crea las tablas si no existen. Si encuentra la versión anterior de 'documentos', pide reiniciar."""
    columnas = {c["name"] for c in inspect(engine).get_columns("documentos")} if inspect(engine).has_table("documentos") else None
    if columnas is not None and "source_key" not in columnas:
        raise RuntimeError("La tabla 'documentos' tiene la estructura anterior del ETL. "
                           "Ejecuta: python -m pipeline.revisar_bd --reiniciar")
    Base.metadata.create_all(engine)
