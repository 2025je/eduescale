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
Para instalarla y ejecutarla, sigue las instrucciones de su documentación.
El contrato compartido de los archivos `.eduescale` está en
[formato `.eduescale`](./eduescale-contracts/format/README.md).

## Integración continua

En pushes y pull requests, cada workflow se ejecuta cuando cambian archivos de
su proyecto o del contrato compartido. Mobile también se ejecuta cuando cambian
el generador de fixtures o el código de exportación de Desktop. Las
actualizaciones exclusivas de dependencias Python solo ejecutan Desktop, aunque
puedan afectar a la generación de archivos para Android; la compatibilidad con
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

Al modificar archivos Python o JavaScript, o la configuración de dependencias de
escritorio, el hook ejecuta la sesión `lint` de Nox (Ruff, mypy, vulture y ESLint)
sobre el proyecto completo. ESLint requiere `npm`; sin él se omite con una advertencia.
Para comprobar todos los archivos manualmente, ejecuta `pre-commit run --all-files`.
