"""ETL — Validación (Entregable 4): decide qué documentos son VÁLIDOS, cuáles DUPLICADOS y cuáles RECHAZADOS, y por qué.
Cada decisión sale de reglas con nombre. Cada regla que no se cumple deja un "hallazgo" con su motivo.

Entrada: salida/transformados/*.json
Salida:  salida/validados/*.json (documento + resultado de la validación) y _reporte_validacion.csv
Uso desde la terminal:  python -m pipeline.validar
"""
import json
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

import pandas as pd

from .transformar import CARPETA_TRANSFORMADOS

CARPETA_VALIDADOS = CARPETA_TRANSFORMADOS.parent / "validados"
LONGITUD_MINIMA = 50          # menos caracteres → el documento no tiene contenido útil
CAMPOS_OBLIGATORIOS = ["document_id", "source_key", "filename", "content_hash"]

# Severidades:  error → rechaza el documento | duplicado → no se carga | aviso → solo informa
ERROR, DUPLICADO, AVISO = "error", "duplicado", "aviso"


@dataclass
class Hallazgo:
    """Una regla que no se cumplió."""
    regla: str
    severidad: str
    mensaje: str


@dataclass
class ResultadoValidacion:
    """Veredicto sobre un documento."""
    estado: str                          # valido | duplicado | rechazado
    hallazgos: list = field(default_factory=list)
    duplicado_de: str | None = None      # document_id del original, si es duplicado


# ---------------- Reglas por documento ----------------
# Cada regla recibe el documento transformado (dict) y devuelve un mensaje si NO se cumple, o None si está bien.

def regla_campos_obligatorios(d):
    faltan = [c for c in CAMPOS_OBLIGATORIOS if not d.get(c)]
    return f"Faltan campos obligatorios: {', '.join(faltan)}." if faltan else None


def regla_extraccion_exitosa(d):
    if d.get("extraction_status") == "extracted":
        return None
    return f"La extracción terminó en '{d.get('extraction_status')}': " + "; ".join(d.get("extraction_errors", []))


def regla_contenido_minimo(d):
    n = len(d.get("content") or "")
    return None if n >= LONGITUD_MINIMA else f"Texto demasiado corto ({n} caracteres; mínimo {LONGITUD_MINIMA})."


def regla_tiene_fecha(d):
    return None if d.get("document_date") else "No se encontró ninguna fecha en el texto."


def regla_fecha_razonable(d):
    if not d.get("document_date"):
        return None
    f = date.fromisoformat(d["document_date"])
    hoy = date.today()
    if f.year < 2000 or f > hoy.replace(year=hoy.year + 1):
        return f"La fecha {f} parece incorrecta (antes del 2000 o más de un año en el futuro)."
    return None


def regla_categoria_conocida(d):
    return "No se pudo clasificar en ninguna categoría conocida." if d.get("category") == "otros" else None


# Orden y severidad de las reglas. Para agregar una regla: se escribe la función y se agrega una línea aquí.
REGLAS = [
    ("campos_obligatorios", ERROR, regla_campos_obligatorios),
    ("extraccion_exitosa", ERROR, regla_extraccion_exitosa),
    ("contenido_minimo", ERROR, regla_contenido_minimo),
    ("tiene_fecha", AVISO, regla_tiene_fecha),
    ("fecha_razonable", AVISO, regla_fecha_razonable),
    ("categoria_conocida", AVISO, regla_categoria_conocida),
]


def validar(d: dict) -> ResultadoValidacion:
    """Aplica las reglas a UN documento. Si alguna de severidad 'error' falla, queda rechazado."""
    hallazgos = []
    for nombre, severidad, regla in REGLAS:
        mensaje = regla(d)
        if mensaje:
            hallazgos.append(Hallazgo(nombre, severidad, mensaje))
    estado = "rechazado" if any(h.severidad == ERROR for h in hallazgos) else "valido"
    return ResultadoValidacion(estado, hallazgos)


# ---------------- Reglas del lote (comparan documentos entre sí) ----------------

def marcar_duplicados(docs: list, resultados: list) -> None:
    """Entre los documentos VÁLIDOS del lote aplica dos reglas:
    1. version_mas_reciente: si el mismo archivo (source_key) aparece en varias versiones, se usa la más reciente.
    2. contenido_unico_en_lote: si dos archivos distintos tienen el mismo texto, se queda el que entró primero."""
    validos = sorted([(d, r) for d, r in zip(docs, resultados) if r.estado == "valido"],
                     key=lambda par: (par[0]["ingested_at"], par[0]["filename"]))

    ultima_version = {}
    for d, _ in validos:
        ultima_version[d["source_key"]] = d          # al final queda la más reciente de cada archivo
    for d, r in validos:
        reciente = ultima_version[d["source_key"]]
        if reciente is not d:
            r.estado, r.duplicado_de = "duplicado", reciente["document_id"]
            r.hallazgos.append(Hallazgo("version_mas_reciente", DUPLICADO,
                                        f"Hay una versión más reciente de este archivo en el lote ({reciente['document_id']})."))

    primero_por_texto = {}
    for d, r in validos:
        if r.estado != "valido":
            continue
        original = primero_por_texto.setdefault(d["content_hash"], d)
        if original is not d:
            r.estado, r.duplicado_de = "duplicado", original["document_id"]
            r.hallazgos.append(Hallazgo("contenido_unico_en_lote", DUPLICADO,
                                        f"Mismo contenido que {original['document_id']} ({original['filename']})."))


def validar_lote(carpeta: Path = CARPETA_TRANSFORMADOS) -> list:
    """Valida todos los documentos transformados. Devuelve [(documento, resultado), ...]."""
    docs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(Path(carpeta).glob("DOC-*.json"))]
    resultados = [validar(d) for d in docs]
    marcar_duplicados(docs, resultados)
    return list(zip(docs, resultados))


def guardar(validados: list, carpeta: Path = CARPETA_VALIDADOS) -> Path:
    """Guarda cada documento con su resultado, y un reporte del lote para abrir en Excel."""
    carpeta.mkdir(parents=True, exist_ok=True)
    filas = []
    for d, r in validados:
        (carpeta / f"{d['document_id']}.json").write_text(
            json.dumps({"documento": d, "validacion": asdict(r)}, ensure_ascii=False, indent=2), encoding="utf-8")
        filas.append({"document_id": d["document_id"], "filename": d["filename"], "estado": r.estado,
                      "duplicado_de": r.duplicado_de,
                      "hallazgos": " | ".join(f"[{h.severidad}] {h.regla}: {h.mensaje}" for h in r.hallazgos)})
    ruta = carpeta / "_reporte_validacion.csv"
    pd.DataFrame(filas).to_csv(ruta, index=False, encoding="utf-8-sig")
    return ruta


if __name__ == "__main__":
    validados = validar_lote()
    ruta = guardar(validados)
    for d, r in validados:
        motivo = "; ".join(f"{h.regla}" for h in r.hallazgos) or "—"
        print(f"{r.estado:<10} {d['document_id']}  {d['filename']:<32} {motivo}")
    resumen = pd.Series([r.estado for _, r in validados]).value_counts().to_dict()
    print(f"\nResumen: {resumen}\nReporte: {ruta}")
