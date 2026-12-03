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
| Los documentos (PDF) quedan sueltos en carpetas | **Pipeline ETL**: se extraen, limpian, validan y guardan en la base, con versiones |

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

Procesa documentos de forma **independiente de la interfaz**, en cuatro pasos:

```mermaid
flowchart LR
    DOC[Documentos PDF] -->|E| EXT[extraer.py]
    EXT --> S1[(salida/extraidos)]
    S1 -->|T| TRF[transformar.py]
    TRF --> S2[(salida/transformados)]
    S2 -->|V| VAL[validar.py]
    VAL --> S3[(salida/validados)]
    S3 -->|L| CAR[cargar.py]
    CAR --> DB[(Base de datos)]
```

| Paso | Qué hace |
|---|---|
| **E – Extract** | Lee cada PDF y obtiene su huella, nombre, tipo, fecha de ingreso, texto y metadatos. Un archivo dañado no detiene el lote. |
| **T – Transform** | Limpia el texto, normaliza fechas a `AAAA-MM-DD`, unifica nombres de campos y clasifica por categoría (esquema común). |
| **V – Validate** | Aplica reglas con nombre y decide si cada documento es **válido**, **duplicado** o **rechazado**, dejando el motivo de cada decisión. |
| **L – Load** | Guarda todo en la base de forma **idempotente**, aplicando la regla de cambios y registrando cada ejecución. |

### Reglas de validación

| Regla | Severidad | Qué revisa |
|---|---|---|
| `campos_obligatorios` | error | Que existan id, clave de origen, nombre y huella del texto |
| `extraccion_exitosa` | error | Que el texto se haya podido extraer |
| `contenido_minimo` | error | Que haya al menos 50 caracteres de texto |
| `tiene_fecha` | aviso | Que el texto tenga alguna fecha |
| `fecha_razonable` | aviso | Que la fecha no sea anterior al 2000 ni más de un año en el futuro |
| `categoria_conocida` | aviso | Que se haya podido clasificar |
| `version_mas_reciente` | duplicado | Si llegan varias versiones del mismo archivo, se usa la más reciente |
| `contenido_unico_en_lote` | duplicado | Si dos archivos tienen el mismo texto, se queda el que entró primero |
| `duplicado_en_base` | duplicado | Si el texto ya está cargado en la base con otro archivo |

Un **error** rechaza el documento, un **duplicado** evita que se cargue y un **aviso** solo informa.

### Regla de cambios (idempotencia)

La **identidad** de un documento es su nombre de archivo; su **versión** es la huella del archivo.

1. Archivo nuevo y válido → se **inserta** como versión 1.
2. Mismo archivo, misma huella → **sin cambios** (ejecutar dos veces no duplica nada).
3. Mismo archivo re-guardado con el mismo texto → **sin cambios**.
4. Mismo archivo con texto nuevo y válido → se **actualiza** y la versión sube (v1 → v2).
5. Nueva versión inválida o duplicada → se **omite** y se conserva la versión vigente.
6. Otro archivo con el mismo texto de uno ya cargado → se **omite** como duplicado.

### Modelo de datos

```mermaid
erDiagram
    EJECUCIONES_ETL ||--o{ PROCESAMIENTOS : "registra"
    DOCUMENTOS |o--o{ PROCESAMIENTOS : "versión cargada"
    PROCESAMIENTOS ||--o{ HALLAZGOS_VALIDACION : "tiene"
    DOCUMENTOS {
        int id PK
        string source_key UK "nombre del archivo"
        int version
        string file_hash "versión vigente"
        string content_hash
        string category
        date document_date
        text content
    }
    EJECUCIONES_ETL {
        int id PK
        string estado
        int validos
        int duplicados
        int rechazados
        int insertados
        int actualizados
        int sin_cambios
    }
    PROCESAMIENTOS {
        int id PK
        int ejecucion_id FK
        int documento_id FK
        string estado_validacion "valido, duplicado, rechazado"
        string accion "insertado, actualizado, sin_cambios, omitido, error"
        string mensaje
    }
    HALLAZGOS_VALIDACION {
        int id PK
        int procesamiento_id FK
        string regla
        string severidad "error, duplicado, aviso"
        string mensaje
    }
```

| Tabla | Guarda |
|---|---|
| `documentos` | La versión vigente de cada documento válido, con sus metadatos |
| `ejecuciones_etl` | Historial: cuándo se ejecutó y cuántos documentos hubo de cada tipo |
| `procesamientos` | Estado del procesamiento: qué pasó con cada archivo en cada ejecución |
| `hallazgos_validacion` | Errores, duplicados y avisos, con la regla y el motivo |

Las tablas viven en la misma base de la aplicación (`data/emo.db`), junto a `asignaciones` e `historial`.

### Cómo ejecutarlo

```bash
# 1. (Opcional) Crear documentos de prueba ficticios
python -m pipeline.crear_documentos_prueba

# 2. Ejecutar los cuatro pasos
python -m pipeline.extraer documentos_prueba
python -m pipeline.transformar
python -m pipeline.validar
python -m pipeline.cargar

# 3. Revisar la base: documentos, ejecuciones, procesamientos, hallazgos y control de duplicados
python -m pipeline.revisar_bd
```

Para probar la regla de cambios, simula una nueva versión y vuelve a ejecutar los cuatro pasos:
```bash
python -m pipeline.crear_documentos_prueba --v2
```

Reportes para revisar en Excel: `salida/validados/_reporte_validacion.csv`.

Para empezar de cero (borra **solo** las tablas del ETL, no las asignaciones):
```bash
python -m pipeline.revisar_bd --reiniciar
```

Por defecto usa SQLite (`data/emo.db`). Para PostgreSQL o MySQL, define en el `.env`:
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
- **Transformación:** limpieza, fechas en distintos formatos, unificación de campos y clasificación.
- **Validación:** válidos, rechazados (con su motivo), avisos que no rechazan, duplicados por contenido y por versión.
- **Persistencia:** idempotencia, nueva versión cuando cambia el texto, archivo re-guardado sin cambios, versión inválida que no reemplaza a la vigente, duplicados entre cargas y errores aislados.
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
│   ├── transformar.py         # T: limpieza, fechas, clasificación (esquema común)
│   ├── validar.py             # V: reglas de validación → válido / duplicado / rechazado
│   ├── modelos.py             # Tablas con SQLAlchemy
│   ├── cargar.py              # L: carga idempotente con regla de versiones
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
