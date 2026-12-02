# 🩺 Gestor de Exámenes Médicos Ocupacionales (EMO)

![Pruebas](https://github.com/harold12a/gestorexamenesmedicos/actions/workflows/pruebas.yml/badge.svg)

Aplicación web para **registrar, programar, buscar y hacer seguimiento** a las asignaciones de exámenes médicos ocupacionales (ingreso, periódicos, egreso, recomendaciones laborales), con un **pipeline ETL** que procesa documentos (PDF) y los deja listos para consultar.

## 🚀 Demo en vivo (datos ficticios)

👉 **[gestor-emo-harold.streamlit.app](https://gestor-emo-harold.streamlit.app)**

## ¿Qué problema resuelve?

| Antes (Excel) | Ahora (Gestor EMO) |
|---|---|
| El estado se sabía por el **color** de la fila | El estado es un campo: se filtra y se cuenta |
| Fechas escritas de muchas formas ("JUEVES 17 SEPT", "21/072026") | Fechas normalizadas, con aviso cuando no se entienden |
| Buscar a alguien = Ctrl+F y revisar a ojo | Búsqueda por nombre, cédula, correo o despacho, sin importar tildes |
| No se sabe quién cambió qué | **Historial** de cada cambio (quién, cuándo, valor anterior y nuevo) |
| Duplicados y errores pasan desapercibidos | Pestaña de **calidad de datos** (duplicados, citas vencidas, faltantes) |
| Hay que recordar qué exámenes lleva cada tipo | Se **autocompletan** según el tipo de examen |
| Reportes hechos a mano | **Tablero** y preguntas en lenguaje natural con IA |
| Los documentos (PDF) quedan sueltos en carpetas | **Pipeline ETL**: se extraen, limpian, clasifican y guardan en la base |

## Funciones de la aplicación

- **🔎 Buscar y editar:** filtros por estado, ciudad, tipo de examen, examen incluido y rango de fechas. Ficha editable con historial.
- **📊 Tablero:** totales, citas de los próximos días, gráficos por estado, ciudad y mes.
- **➕ Nueva asignación:** formulario con autocompletado de exámenes y aviso si la cédula ya tiene registros.
- **🤖 Preguntar:** "¿Quiénes no asistieron en Palmira este mes?" → la IA (Gemini) genera la consulta y se ejecuta en local.
- **🧹 Calidad de datos:** posibles duplicados, estados por revisar, agendados con cita vencida, sin datos de contacto.
- **📥 Importar / ⬇️ Exportar:** importa el Excel actual (leyendo el estado desde el color de la fila) y exporta a Excel.

## 🔒 Privacidad y datos sensibles

Esta aplicación maneja **datos personales y datos relativos a la salud**, que en Colombia son **datos sensibles** (Ley 1581 de 2012). Por diseño:

- Los datos se guardan en un archivo local (`data/emo.db`), **no en la nube**.
- La función de IA **solo envía a Google la pregunta y la estructura de la tabla**, nunca registros de personas. La consulta se ejecuta en local y en **modo solo lectura**, y se bloquea cualquier instrucción que no sea de lectura.
- El `.gitignore` impide subir a GitHub los Excel, la base de datos, los documentos procesados y las claves.
- Acceso con contraseña (`APP_PASSWORD`). La demo pública (`MODO_DEMO`) solo usa datos ficticios y desactiva la importación.

> Antes de usarlo con datos reales en una organización, valida con el responsable de protección de datos dónde se aloja, quién accede y la política de tratamiento.

## ⚙️ Instalación

```bash
git clone https://github.com/harold12a/gestorexamenesmedicos.git
cd gestorexamenesmedicos
python -m venv .venv
.venv\Scripts\activate          # Windows  (en Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
```

Copia `.env.example` como `.env` y llena tus valores.

## ▶️ Ejecutar la aplicación

```bash
streamlit run app.py
```

Desde el panel izquierdo: **Importar desde Excel**, o **Cargar datos de demostración**. También se puede importar desde la terminal:

```bash
python -m src.importar_excel "ruta/al/archivo.xlsx"
python -m src.importar_excel "ruta/al/archivo.xlsx" --hoja JUEGOS
```

## 🔄 Pipeline ETL de documentos

Procesa documentos de forma **independiente de la interfaz**, en tres etapas:

```mermaid
flowchart LR
    DOC[Documentos PDF] -->|E| EXT[extraer.py]
    EXT --> S1[(salida/extraidos)]
    S1 -->|T| TRF[transformar.py]
    TRF --> S2[(salida/transformados)]
    S2 -->|L| CAR[cargar.py]
    CAR --> DB[(Base de datos:<br/>documentos + ejecuciones_etl)]
```

| Etapa | Qué hace |
|---|---|
| **E – Extract** | Lee cada PDF y obtiene id (huella del archivo), nombre, tipo, fecha de ingreso, texto y metadatos. Un archivo dañado no detiene el lote. |
| **T – Transform** | Limpia el texto, normaliza fechas a `AAAA-MM-DD`, unifica nombres de campos, clasifica por categoría y detecta duplicados por contenido. Estados: `processed`, `duplicate`, `rejected`. |
| **L – Load** | Guarda solo los `processed` con SQLAlchemy. Es **idempotente** (ejecutarlo varias veces no duplica nada), detecta duplicados contra cargas anteriores y registra cada ejecución en una bitácora. |

### Cómo ejecutarlo

```bash
# 1. (Opcional) Crear documentos de prueba ficticios en documentos_prueba/
python -m pipeline.crear_documentos_prueba

# 2. Ejecutar las tres etapas
python -m pipeline.extraer documentos_prueba
python -m pipeline.transformar
python -m pipeline.cargar

# 3. Revisar los resultados en la base (documentos, ejecuciones y control de duplicados)
python -m pipeline.revisar_bd
```

Resultados intermedios para revisar:
- `salida/extraidos/` — un JSON por documento con el texto crudo.
- `salida/transformados/` — un JSON por documento en el esquema común, y `_reporte.csv` con el resumen del lote.

Para empezar de cero (borra **solo** las tablas del ETL, no las asignaciones):
```bash
python -m pipeline.revisar_bd --reiniciar
```

### Base de datos

Por defecto usa SQLite (`data/emo.db`). Para usar PostgreSQL o MySQL, define en el `.env`:
```
DATABASE_URL=postgresql+psycopg://usuario:clave@localhost:5432/emo
```

## ✅ Pruebas automatizadas

```bash
pip install -r requirements-dev.txt
pytest
```

Las pruebas usan **archivos y una base de datos temporales**: nunca tocan `data/emo.db` ni tus documentos. Cubren:

- **Extracción:** PDF con texto, sin texto, dañado, tipo no soportado, mismo archivo → mismo id.
- **Transformación:** limpieza, fechas en distintos formatos, clasificación, duplicados por contenido, rechazos y avisos.
- **Carga:** idempotencia, duplicados entre cargas, actualizaciones, errores aislados y bitácora.
- **Importación de Excel:** fechas reales del Excel, horas, cédulas, ciudades y coherencia entre `demo.py` y `config.py`.
- **Seguridad de la IA:** bloqueo de SQL peligroso, conexión de solo lectura y que el prompt no lleve datos personales.

Las pruebas se ejecutan solas en GitHub (**GitHub Actions**) con cada `push`.

## 🗂️ Estructura

```
gestorexamenesmedicos/
├── app.py                     # Interfaz (Streamlit)
├── src/                       # Lógica de la aplicación
│   ├── config.py              # Estados, exámenes, matriz tipo→exámenes, colores del Excel
│   ├── db.py                  # Base de datos SQLite + historial de cambios
│   ├── importar_excel.py      # Limpieza e importación del Excel
│   ├── consulta_ia.py         # Preguntas en lenguaje natural → SQL (Gemini), seguro y local
│   └── demo.py                # Generador de datos ficticios
├── pipeline/                  # ETL de documentos (independiente de Streamlit)
│   ├── extraer.py             # E: lectura de PDF
│   ├── transformar.py         # T: limpieza, fechas, clasificación, duplicados
│   ├── modelos.py             # Tablas con SQLAlchemy
│   ├── cargar.py              # L: carga idempotente + bitácora
│   ├── revisar_bd.py          # Revisión de resultados
│   └── crear_documentos_prueba.py
├── tests/                     # Pruebas automatizadas (pytest)
├── .github/workflows/         # Ejecución automática de pruebas
├── data/                      # Base de datos local (ignorada por git)
├── requirements.txt           # Dependencias de la aplicación
├── requirements-dev.txt       # + dependencias para pruebas
└── .env.example
```

## 🛠️ Tecnologías

| Tecnología | Uso |
|---|---|
| Python 3.12 | Lenguaje de todo el sistema |
| Streamlit | Interfaz web |
| SQLite + SQLAlchemy | Persistencia (portable a PostgreSQL/MySQL) |
| pandas | Filtros, reportes y detección de duplicados |
| openpyxl | Lectura del Excel (incluidos los colores de celda) |
| PyMuPDF | Extracción de texto y metadatos de PDF |
| Google Gemini (`gemini-3.5-flash`) | Preguntas en lenguaje natural → SQL |
| pytest + GitHub Actions | Pruebas automatizadas |

## 🧭 Próximos pasos

- Orquestador: un solo comando para E → T → L, con una carpeta por ejecución.
- API con FastAPI para consultar documentos y ejecuciones.
- Base de conocimiento (embeddings + búsqueda vectorial + RAG) sobre los documentos procesados.
- Capa de agentes con herramientas bien definidas.

## 👤 Autor

Harold Alzate · [GitHub](https://github.com/harold12a)
