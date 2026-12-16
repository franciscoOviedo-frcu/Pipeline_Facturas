# Pipeline de Análisis y Registro de Facturas

Este proyecto implementa un pipeline de datos que procesa facturas argentinas (ARCA/AFIP) en formato PDF mediante Python, extrae y estructura sus datos con un modelo LLM local, aplica validaciones de negocio, almacena la información en SQL Server bajo un esquema estrella y la deja lista para su visualización en Power BI.

La especificación completa del proyecto y sus reglas de negocio está documentada en el [Documento de reglas de negocio](https://docs.google.com/document/d/1GPZa_9v1K3mU1cyRSyzvKKnmzSm3MOp942gA1HjPoac/edit?usp=sharing).

## Arquitectura del flujo

`Facturas PDF` → `pdfplumber` → `Limpieza + Detección ARCA` → `Qwen 2.5 7B (Ollama)` → `Pydantic (RN)` → `SQLAlchemy / SQL Server` → `Power BI`

## Componentes del proyecto

### Scripts de Python
- **`main.py`**: orquesta el recorrido de los PDFs en `Facturas/`, la extracción, validación y persistencia en base de datos, aislando errores por archivo.
- **`funciones_texto.py`**: extrae texto con **pdfplumber**, limpia ruido de espaciado, detecta de forma determinística el tipo de comprobante ARCA (con fallback al LLM) y consulta al modelo local mediante **Structured Outputs**.
- **`schemas.py`**: define los contratos de datos y validaciones con **Pydantic** (normalización de CUIT y número de comprobante, parseo de fechas, desglose de IVA Contenido — Ley 27.743 — y control de totales RN01).
- **`database.py`**: define el modelo ORM con **SQLAlchemy**, crea la base de datos y las tablas en SQL Server, y aplica el alta automática de proveedores (RN03) y el control antiduplicados (RN02 y RN06) en transacciones atómicas.

### LLM Local
- Plataforma: **Ollama** (ejecución 100 % local).
- Modelo: **[Qwen 2.5 (7B)](https://ollama.com/library/qwen2.5)** con `temperature = 0` y esquema JSON restringido (`model_json_schema()`). Se eligió por ser un modelo ligero y eficaz para extraer datos estructurados a partir de texto.

### Base de datos
- **Entorno actual (v1):** SQL Server LocalDB (`(localdb)\mssqllocaldb`, base `Facturas`) conectada vía `pyodbc` y `ODBC Driver 17 for SQL Server`.
- **Migración prevista a la nube:** Azure SQL Database. El código está desacoplado de la instancia mediante la variable de entorno `DATABASE_URL`; migrar requiere aprovisionar la base en Azure, configurar firewall/credenciales TLS y actualizar el origen en Power BI.

![Diagrama de Base de Datos](./BDD_Diagrama.jpg)

### Dashboard en Power BI
Reporte orientado al resumen y análisis de gastos por proveedor, período e impuestos a partir del esquema estrella (`Dim_Proveedores`, `Fact_Factura` y `Fact_DetalleFactura`).

## Requisitos previos

- Python 3.11+
- [Ollama](https://ollama.com/) en ejecución con el modelo `qwen2.5:7b` descargado
- SQL Server LocalDB (o una instancia de SQL Server / Azure SQL)
- **ODBC Driver 17 for SQL Server** (o superior)

## Cómo ejecutarlo

1. Crear y activar un entorno virtual e instalar dependencias:
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. Descargar el modelo local en Ollama:
   ```powershell
   ollama pull qwen2.5:7b
   ```
3. Colocar los archivos `.pdf` dentro de la carpeta `Facturas/`.
4. Ejecutar el pipeline:
   ```powershell
   python main.py
   ```
   *(Opcional: definir la variable de entorno `DATABASE_URL` para apuntar a otra instancia de SQL Server o Azure SQL).*

## Historial de versiones

### Versión 1 (Actual)
- Incluye el pipeline completo de extracción, validación de reglas de negocio y persistencia en SQL Server local (`LocalDB`), sin versionar aún el archivo de Power BI ni su modelo semántico.
- Validado inicialmente con comprobantes locales (Facturas B con Ley 27.743); aún restan pruebas exhaustivas sobre todos los tipos de comprobantes y excepciones de reglas de negocio.

### Próximos pasos (Roadmap)
- Ampliar pruebas con Facturas A, C, Notas de Crédito y Débito.
- Migrar la persistencia a Azure SQL Database.
- Publicar el modelo semántico y dashboard final en Power BI.
