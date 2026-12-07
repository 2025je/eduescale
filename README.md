# EduEscale

Repositorio con los proyectos de EduEscale:

- [Aplicación de escritorio](./eduescale-desktop/README.md): aplicación Python
  para consultar el padrón ESCALE y exportar Excel y archivos `.eduescale`.
- [Descargador ESCALE](./eduescale-downloader/README.md): obtiene y normaliza
  los datos sin depender de la interfaz de escritorio.
- [Contratos compartidos](./eduescale-contracts/README.md): modelos y API de
  los intercambios NDJSON y `.eduescale`.
- [Aplicación móvil](./eduescale-mobile/README.md): aplicación Android nativa
  para importar `.eduescale` y explorar los colegios en un mapa OpenStreetMap.

Los tres proyectos Python tienen su propio `pyproject.toml` y `uv.lock`; Desktop
mantiene la resolución de integración con las dependencias locales del monorepositorio.
La raíz tiene un proyecto `uv` independiente que contiene únicamente las
herramientas de orquestación.
Para instalarla y ejecutarla, sigue las instrucciones de su documentación.
El contrato compartido de los archivos `.eduescale` está en
[formato `.eduescale`](./eduescale-contracts/format/README.md).

## Nox

Desde la raíz, lista las sesiones con
`uv run --locked --group nox nox --list`.
La sesión `tests` conserva la suite integrada de los tres proyectos Python con
el lock de Desktop. `tests_desktop`, `tests_downloader` y `tests_contracts`
prueban cada proyecto con su propio lock; `tests_architecture` comprueba los
límites entre proyectos.

```powershell
uv run --locked --group nox nox -s tests_desktop tests_downloader tests_contracts tests_architecture
uv run --locked --group nox nox -s lint_desktop lint_downloader lint_contracts
```

Estas sesiones reinstalan las dependencias locales sin modo editable para
Downloader y Contracts, incorporando los cambios también en rutas Windows con
caracteres no ASCII. La sesión `lint` conserva la comprobación integrada.
`format` y `build` son explícitas: no se ejecutan al invocar Nox sin `-s`.

Las sesiones explícitas `tests_contracts_kotlin`, `tests_mobile` y `build_mobile`
usan el Gradle Wrapper de Mobile; las sesiones Android requieren JDK 21 y el SDK
de Android. Consulta los README de cada proyecto para más detalles.

## Distribución Python local

Para generar los tres wheels, incluyendo los recursos Qt reconstruidos:

```powershell
uv run --locked --group nox nox -s build_wheels
```

Se guardan en `dist/python-wheels`; puede indicarse otro directorio después de
`--`. Estos wheels no se publican en un índice y no incluyen las dependencias
de terceros. Para instalar Desktop y sus paquetes locales en un entorno virtual:

```powershell
uv pip install .\dist\python-wheels\eduescale_contracts-0.1.0-py3-none-any.whl .\dist\python-wheels\eduescale_downloader-0.1.0-py3-none-any.whl .\dist\python-wheels\eduescale-0.1.0-py3-none-any.whl
```

Para instalar solo Downloader, omite el wheel de Desktop; para instalar solo
Contracts, usa únicamente su wheel. Las dependencias de terceros deben estar
disponibles desde un índice o una caché configurada. Usa un directorio de salida
limpio para evitar mezclar versiones anteriores.

Los paquetes Python se versionan por separado. Mientras permanezcan en `0.x`,
los consumidores admiten la serie compatible `0.1.x`; un cambio incompatible
requiere una nueva serie y actualizar los rangos de sus consumidores.
CI construye y comprueba los wheels y los conserva como artefactos.

## Integración continua

En pushes y pull requests, cada workflow se ejecuta cuando cambian archivos de
su proyecto o del contrato compartido. El workflow de paquetes prueba Downloader
y Contracts por separado; Desktop mantiene además sus pruebas integradas.
Mobile también se ejecuta cuando cambian
el generador de fixtures o el código de exportación de Desktop. Las
actualizaciones exclusivas de dependencias Python de Desktop no ejecutan Mobile,
aunque puedan afectar a la generación de archivos para Android; la compatibilidad con
esas dependencias se puede comprobar ejecutando Mobile manualmente. Los
workflows conservan su ejecución manual.

Si se configuran checks obligatorios en GitHub, los workflows omitidos por sus
filtros de rutas pueden quedar pendientes e impedir la fusión; ajusta las
reglas de protección antes de exigirlos.

## Pre-commit

Instala el hook desde la raíz del repositorio:

```powershell
uv tool install pre-commit
pre-commit install
```

Al modificar el Noxfile, archivos Python o JavaScript, o la configuración de
dependencias Python, el hook ejecuta la sesión `lint` de Nox (Ruff, mypy, vulture,
qmllint y ESLint) sobre los proyectos Python. ESLint requiere `npm`; sin él se omite con una advertencia.
Para comprobar todos los archivos manualmente, ejecuta `pre-commit run --all-files`.
