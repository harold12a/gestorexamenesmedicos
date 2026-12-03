"""Configuración común de las pruebas. Todas usan archivos y una base de datos TEMPORALES:
nunca tocan data/emo.db ni tus documentos."""
import os
import tempfile
from pathlib import Path

# Debe definirse ANTES de importar pipeline.modelos, que crea la conexión al importarse.
_CARPETA_TMP = Path(tempfile.mkdtemp(prefix="emo_pruebas_"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_CARPETA_TMP / 'pruebas.db').as_posix()}"

import pymupdf  # noqa: E402
import pytest   # noqa: E402


@pytest.fixture
def crear_pdf(tmp_path):
    """Crea un PDF de prueba en una carpeta temporal y devuelve su ruta."""
    def _crear(nombre, paginas, metadata=None):
        doc = pymupdf.open()
        for texto in paginas:
            pagina = doc.new_page()
            if texto:
                pagina.insert_text((50, 72), texto, fontsize=11)
        if metadata:
            doc.set_metadata(metadata)
        ruta = tmp_path / nombre
        doc.save(ruta)
        return ruta
    return _crear


@pytest.fixture
def bd_limpia():
    """Deja las tablas del ETL vacías antes de cada prueba que las usa."""
    from pipeline.modelos import Base, engine
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
