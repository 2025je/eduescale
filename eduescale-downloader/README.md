# Descargador de ESCALE

Proyecto Python independiente de Desktop y Qt. Consulta ESCALE con HTTPX,
normaliza sus datos y utiliza [eduescale-contracts](../eduescale-contracts/README.md)
para generar un snapshot NDJSON versionado. No produce SQLite ni exportaciones.
Las respuestas XML se analizan con `defusedxml` y sus campos se convierten
mediante modelos de `pydantic-xml`; la clasificación de niveles y gestión sigue
las reglas específicas de ESCALE.
Las redirecciones se limitan al mismo origen. Si `Retry-After` solicita más de
30 segundos se detiene la descarga en vez de reintentar antes de tiempo. Cada
página admite como máximo seis solicitudes HTTP en total, incluidas las
redirecciones y los reintentos de transporte y validación.

El código de acceso a ESCALE está en `eduescale_downloader/infrastructure/escale`,
el HTTP compartido en `infrastructure` y los checkpoints y snapshots en
`infrastructure/persistence`. `worker.py` es el punto de entrada de la CLI,
implementada con Typer.
Las pruebas se agrupan en `tests/unit` y `tests/integration`.

Desde la raíz del repositorio:

```powershell
uv run --project eduescale-downloader eduescale-downloader --output colegios.eduescale-snapshot --region-code 22 --management publica --level primaria
```

El archivo de salida usa la extensión `.eduescale-snapshot` y contiene NDJSON.
La escritura se realiza en un archivo temporal y la salida se reemplaza solo
tras comprobar que todas las páginas se recibieron. El proceso emite eventos
JSON versionados con el prefijo `EDUESCALE_EVENT=` por el registro estándar;
los lotes son provisionales hasta validar el snapshot completo.

Desktop ofrece `eduescale-download-export` para descargar y exportar Excel y
`.eduescale`. El ejecutable empaquetado que utiliza Desktop ejecuta el
descargador y entrega NDJSON para su importación local.

Pruebas desde la raíz: `uv run --project eduescale-downloader --group test pytest eduescale-downloader\tests`.
También pueden ejecutarse en un entorno Nox independiente con su propio lock:
`uv run --locked --group nox nox -s tests_downloader`.
Para lint y tipos independientes:
`uv run --locked --group nox nox -s lint_downloader`.

La API Python pública `eduescale_downloader.api.download_snapshot` recibe un
destino, una lista de `SchoolFilters` y, opcionalmente, el directorio y la
huella del checkpoint. `eduescale_downloader.cli` expone la aplicación Typer
compartida y la conversión de sus filtros.
Las implementaciones en `infrastructure` son internas.
La distribución local de wheels se describe en el [README raíz](../README.md).
