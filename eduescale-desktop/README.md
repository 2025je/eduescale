# Buscador de colegios ESCALE

Aplicación de escritorio en Python para extraer los servicios educativos publicados en
el [Padrón de IIEE de ESCALE](https://escale.minedu.gob.pe/padron-de-iiee).
La app usa HTTPX para consultar la API del buscador
oficial y guardar los resultados temporalmente. Desde la interfaz puedes exportar
los datos a Excel, PDF o a un archivo `.eduescale` para la app Android. La
interfaz está hecha con QML, PySide6 Essentials y Qt WebEngine para renderizar el
mapa con MapLibre GL JS. La interfaz usa Roboto, incluida con
la licencia SIL Open Font License, y adapta a Qt Quick Controls los tokens
visuales de [Material Style](https://materialstyle.github.io/).

## Requisitos

- Python 3.10 o posterior
- [uv](https://docs.astral.sh/uv/)

## Instalación y ejecución

```powershell
uv sync
uv run eduescale-gui
```

Se abrirá una ventana con paneles redondeados y superficies adaptadas a los temas
claro y oscuro. Primero se elige el distrito base y se revisan las sugerencias
de distritos alcanzables. Después se configuran las combinaciones de ubicación,
gestión y nivel educativo sin mostrar el mapa: se pueden usar las sugerencias o
los selectores encadenados de departamento, provincia y distrito. El mapa carga
sus geometrías progresivamente para quedar interactivo antes de completar la carga.
La búsqueda usa la
pestaña activa; si no seleccionas una ubicación, cubre todo el país. Cada distrito
seleccionado se consulta por separado y los colegios repetidos se guardan una
sola vez. La extracción se ejecuta en
segundo plano para mantener la interfaz receptiva. Puedes cancelarla desde la
barra inferior; los archivos anteriores se conservan si la extracción se
cancela o falla. El selector «Apariencia» del encabezado permite elegir entre
Sistema, Claro y Oscuro, y recuerda la preferencia.
La ventana se organiza como un panel de control: el encabezado y la franja de
estado y acciones permanecen visibles mientras el área central se desplaza.
En pantallas amplias, los criterios de ubicación y «Mis búsquedas» aparecen
como paneles contiguos; en ventanas estrechas se apilan para conservar espacio.
El botón **Análisis y diagnóstico** del encabezado muestra la CPU y la memoria del
proceso, la memoria utilizada del sistema y el espacio disponible en el disco de
datos. Los valores se actualizan cada dos segundos mientras el panel está abierto;
el porcentaje de CPU usa 100 % por núcleo y puede superar ese valor.
También permite analizar la base offline seleccionada o los resultados actuales
por departamento, gestión y nivel. Los totales cuentan registros u ofertas, no
necesariamente colegios únicos. El análisis se ejecuta en segundo plano, puede
cancelarse y no necesita descargar extensiones ni conectarse a internet.
El panel muestra cuántos registros se han leído y avisa cuando está calculando
los totales; el porcentaje corresponde a la lectura, no al análisis completo.
`--check` incluye un diagnóstico puntual de memoria y disco y comunica los errores
de lectura.
Para activar el icono de la bandeja del sistema, inicia con:

```powershell
uv run eduescale-gui --tray
```

En la versión instalada, usa `eduescale-gui.exe --tray`. Si la bandeja está
disponible, cerrar la ventana la oculta y mantiene las búsquedas en curso.
El icono permite volver a mostrarla o salir completamente; también informa del
progreso y avisa al terminar o fallar una búsqueda mientras la ventana está
oculta o minimizada, si el sistema admite notificaciones. Sin `--tray` o si la
bandeja no está disponible, cerrar la ventana termina la aplicación.

Opciones de inicio (también disponibles con `eduescale-gui.exe`):

| Opción | Función |
| --- | --- |
| `--version` | Muestra la versión y termina sin abrir la aplicación. |
| `--log-level DEBUG` | Configura el nivel de los registros para esta ejecución: `DEBUG`, `INFO`, `WARNING`, `ERROR` o `CRITICAL` (por defecto, `INFO`). Los niveles superiores a `INFO` también excluyen los registros informativos de tiempos. |
| `--start-minimized` | Inicia minimizada; con `--tray`, se oculta en la bandeja si está disponible. Si no está disponible, se minimiza normalmente. |
| `--theme dark` | Inicia con `dark`, `light` o `system`, sin cambiar la preferencia guardada. Un cambio posterior desde la interfaz sí se guarda. |
| `--no-restore-window` | Ignora la posición, tamaño y maximización guardados al iniciar. Los cambios posteriores se guardan normalmente. |
| `--offline` | Usa la base y las ubicaciones locales y bloquea las búsquedas y descargas en línea, las actualizaciones y las solicitudes remotas del mapa. La fuente de datos guardada no cambia. Los estilos de mapa en línea no estarán disponibles; usa un mapa offline descargado previamente. Los enlaces que abras en un navegador externo quedan fuera del control de la aplicación. |

Ejemplo: `uv run eduescale-gui --tray --start-minimized --log-level DEBUG`.

También se pueden configurar los registros mediante variables de entorno:

| Variable | Valores |
| --- | --- |
| `EDUESCALE_LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING`, `ERROR` o `CRITICAL`. |
| `EDUESCALE_LOG_FORMAT` | `text` o `json` para la consola. |
| `EDUESCALE_COLOR` | `auto`, `always` o `never` para la consola. |
| `NO_COLOR` | Si no está vacía, desactiva el color cuando se usa `auto`. |

También se pueden establecer las siguientes opciones de inicio:

| Variable | Función |
| --- | --- |
| `EDUESCALE_DATA_DIR` | Carpeta aislada para datos, caché y configuración (`--data-dir`). |
| `EDUESCALE_LOG_DIR` | Carpeta de registros (`--log-dir`). |
| `EDUESCALE_LOG_FILE` | Archivo de registro (`--log-file`). |
| `EDUESCALE_DATABASE` | Base offline para `--search` y `--check` (`--database`); no cambia la base seleccionada en la interfaz. |
| `EDUESCALE_OFFLINE` | Activa el modo sin conexión (`--offline`). |
| `EDUESCALE_THEME` | Tema inicial: `dark`, `light` o `system` (`--theme`). |
| `EDUESCALE_DEBUG_QML` | Activa registros detallados de QML (`--debug-qml`); no inicia un depurador. |

Para las variables booleanas usa `true` o `false` (también se admiten `1` y
`0`). `--no-offline` y `--no-debug-qml` permiten desactivarlas para una
ejecución. `EDUESCALE_LOG_DIR` y `EDUESCALE_LOG_FILE` no se pueden usar juntos;
una opción explícita `--log-dir` o `--log-file` sustituye la variable opuesta.

Las opciones explícitas de línea de comandos prevalecen sobre sus variables.
Un nivel establecido con `EDUESCALE_LOG_LEVEL` también tiene prioridad sobre
`--verbose`, `--quiet` y `--debug-qml`. Por ejemplo, en PowerShell:

```powershell
$env:EDUESCALE_LOG_LEVEL = "DEBUG"
$env:EDUESCALE_LOG_FORMAT = "json"
uv run eduescale-gui
```

En Windows, la ejecución desde el código usa una identidad propia en la barra
de tareas, separada de la aplicación instalada.
La aplicación guarda automáticamente la posición y maximización de la ventana,
las búsquedas y filtros en curso, la pestaña de ubicación y las opciones de
mapa, viaje y exportación. Al reiniciar los restaura sin reanudar búsquedas ni
abrir diálogos; las contraseñas nunca se guardan. Si un monitor ya no está
disponible, la ventana se abre en una posición visible.

### Ubicación de datos

La aplicación utiliza las ubicaciones estándar de Qt para datos y caché. En
Windows, los datos se guardan en `%LOCALAPPDATA%\2025je\EduEscale` y la caché en
su subcarpeta `cache`. Las exportaciones nuevas proponen la carpeta Documentos;
se conserva cualquier carpeta elegida anteriormente.

Al iniciar por primera vez, se copian los datos de la ubicación anterior
`%LOCALAPPDATA%\EduEscale` a las ubicaciones nuevas, incluidos los mapas y las
bases locales; los originales se conservan. Se actualiza la ruta de la base
seleccionada si estaba en la carpeta anterior. Los archivos externos no se
mueven. Si hay un conflicto con un archivo diferente, la migración se detiene
sin sobrescribirlo y muestra el error.

## Uso como librería

Los modelos compartidos y el cliente de ESCALE se importan de sus proyectos:

```python
from eduescale_contracts.schools import SchoolFilters
from eduescale_downloader.infrastructure.escale.client import (
    build_search_params,
    fetch_regions,
)

regions = fetch_regions()
params = build_search_params(
    SchoolFilters(
        region_code="22",
        management=("publica",),
        level=("primaria",),
    )
)
```

El código sigue Clean Architecture: `domain/` contiene modelos y reglas
independientes de Qt y de la base de datos; `application/` define puertos y
coordina casos de uso; `infrastructure/` implementa SQLite/SQLAlchemy,
exportaciones y acceso al sistema operativo; `gui/` contiene la
presentación Qt/QML, organizada en contratos, adaptadores, servicios, modelos y
ViewModels. Pydantic valida los modelos de dominio y los manifiestos persistidos.
El [descargador](../eduescale-downloader/README.md) consulta ESCALE en un proceso
separado; el [contrato](../eduescale-contracts/README.md) define sus modelos,
eventos y snapshot NDJSON. Desktop valida el snapshot y lo importa a SQLite
antes de publicar los resultados. El formato `.eduescale` para Android es
independiente de este intercambio.

Los casos de uso se agrupan en `application/schools`, `offline`, `geography` y
`exports`. Los de exportación también incluyen el formato EduEscale; las
fachadas existentes coordinan estos casos para mantener los flujos de la interfaz.
`ListSchools` y `GetSchoolDetails` aceptan un catálogo de resultados de búsqueda
o un índice offline, y agrupan ofertas por la misma identidad utilizada en el
mapa, incluso cuando un colegio no tiene coordenadas. La lista se pagina con
`offset` y `limit`; un identificador inexistente devuelve `None`.

Para consultar una base offline fuera de Qt se puede construir un índice temporal:

```python
from eduescale.application.schools.list_schools import ListSchools
from eduescale.infrastructure.persistence.local_database import (
    SqliteOfflineDatabaseRepository,
)
from eduescale.infrastructure.persistence.offline_school_catalog import (
    offline_school_catalog,
)

with offline_school_catalog(
    database_path, SqliteOfflineDatabaseRepository(), lambda: False
) as catalog:
    first_page = ListSchools(catalog).execute(offset=0, limit=100)
```

La construcción recorre la base una vez y elimina el índice temporal al salir del
contexto. El tercer argumento permite cancelar el recorrido; las consultas y la
construcción deben ejecutarse fuera del hilo de la interfaz si la base es grande.
`gui.application.ApplicationContainer` usa `dependency-injector` para construir
y conectar adaptadores, casos de uso y servicios Qt. Se crea un contenedor por
ViewModel; `gui.application.create_view_model` conserva los overrides para
pruebas y usos personalizados. Las vistas QML se agrupan en `pages/`,
`components/`, `dialogs/`, `panels/`, `maps/` y `styles/`; cada grupo se
publica como módulo `EduEscale.Gui.*` y el motor carga estos módulos desde los
recursos Qt.
`SearchConfigurationPage.qml` reúne la configuración de filtros,
`DataSourcePanel.qml` presenta la fuente de datos y
`EduEscaleOptionsDialog.qml` valida las opciones de exportación;
`MapSelectionState.qml` administra la navegación y selección jerárquica;
`DistrictMap.qml` compone los controles, las capas de colegios y viaje, el
selector de estilo y el gestor de preferencias del mapa. El adaptador
`travel_time.py` conserva la interfaz pública y delega la red vial y los
trabajos de cálculo en `road_graph.py` y `travel_jobs.py`;
`SchoolSearchResultsPage.qml` presenta la descarga y sus resultados, y
`OfflineMapViewModel` coordina los puntos y detalles de la base offline.
`LocationSelectionViewModel` gestiona los desplegables de ubicación y
`AppearanceViewModel` la preferencia de tema. `ExportViewModel` coordina las
exportaciones, sus rutas y el historial; `SchoolFinderViewModel` conserva la
interfaz pública para QML. `SearchOperationsViewModel` coordina las búsquedas,
la actualización offline y el progreso común de las operaciones.
`Main.qml` mantiene las propiedades que utiliza la interfaz.
El comando `eduescale-gui` es el entry point instalado para iniciar esa
interfaz. Los tokens visuales compartidos por las vistas se definen en el
singleton QML `eduescale/gui/qml/styles/Style.qml`; todos los desplegables usan
el componente `eduescale/gui/qml/components/StyledComboBox.qml` para mantener
el mismo estilo en su lista emergente. El mapa separa su estructura en
`eduescale/gui/assets/maplibre/map.html`, su lógica fuente TypeScript en
`eduescale/gui/assets/maplibre/src/` y los JavaScript generados para Qt WebEngine.
La fuente incluye
`map-styles.ts`, `map-boundaries.ts`,
`map-layers.ts`, `map-schools.ts`, `map-travel.ts` y `map.ts`;
`map.ts` inicializa y mantiene privada la instancia del mapa. Los scripts se cargan en orden desde
el HTML: los controladores de navegación, colegios y alcance mantienen su
estado por instancia y reciben explícitamente sus dependencias. El puente
público conserva las operaciones que utiliza QML.
El mapa incluye un buscador de departamentos, provincias y distritos (sin
distinguir tildes ni mayúsculas) que acerca la vista y resalta el límite elegido
sin modificar la selección.
Los controles del mapa (estilo, mapa offline y limpiar distritos) están
agrupados en un panel que se muestra u oculta con el botón «Controles». Colegios,
distritos, rutas, origen y áreas alcanzables se configuran como capas en la sección
«Capas» del mismo panel.
Los archivos de MapLibre GL JS, CSS y su licencia se encuentran en
`eduescale/gui/assets/maplibre/vendor/maplibre-gl-js/`.
El botón «Acerca de» muestra la licencia de EduEscale (MIT, ver `LICENSE` en la raíz
del repositorio) y las librerías, fuentes y datos de terceros con su versión y
licencia. La lista incluida en los recursos se genera automáticamente a partir
de las dependencias instaladas al compilar con Nox, tanto para las pruebas como
para el instalador. No es necesario actualizar el JSON del repositorio cuando
Dependabot cambia las dependencias. La generación falla si falta alguna
dependencia requerida. Las dependencias de Python se agrupan por Desktop,
Downloader y Contracts; las compartidas aparecen en cada grupo correspondiente.
Las versiones JavaScript provienen de `package-lock.json`; actualizar los
bundles vendorizados sigue el procedimiento de «Límites del mapa».
La copia de `LICENSE` en `eduescale/gui/assets/legal/LICENSE.txt` debe ser
idéntica a la de la raíz.

Desde **Acerca de > Buscar actualizaciones** se puede consultar manualmente
GitHub. Si hay una versión más reciente, se muestran sus notas y un botón abre
la página oficial de la versión; la descarga y ejecución del instalador quedan
en manos del usuario. No se ejecutan instaladores automáticamente. Como los
instaladores no están firmados, Windows puede mostrar una advertencia y no se
puede verificar criptográficamente su editor.

Para publicar una actualización, crea una GitHub Release pública y estable con
la etiqueta `desktop-vX.Y.Z`, que coincida con la versión de `pyproject.toml`,
y adjunta el instalador `EduEscale-Setup-X.Y.Z.exe` generado para esa versión.
Las releases de otros datos o plataformas no se consideran actualizaciones de
Desktop. Sin una release que cumpla ese formato, la aplicación indicará que no
hay versiones de Desktop publicadas.

La interfaz, el mapa, sus datos, las
imágenes y la fuente se compilan en `eduescale/gui/resources.rcc` a partir del manifiesto
`eduescale/gui/resources.qrc`. Para regenerarlo desde `eduescale-desktop`,
ejecuta:

```shell
npm ci
uv run python -m scripts.maintenance.compile_resources
```

El segundo comando genera los scripts del mapa y de Turf en un directorio
temporal y actualiza los avisos en el recurso compilado, sin modificar el JSON
del repositorio. Comprueba que los QML y archivos `qmldir` estén declarados en
el manifiesto y guarda una huella de las fuentes y del recurso compilado.
La aplicación ejecutada desde el código fuente y los
builds directos de wheel utilizan el `resources.rcc` existente; si cambian las
dependencias, ejecuta el comando anterior primero. Los builds directos advierten
si la huella no coincide o no puede verificarse, pero no bloquean el empaquetado.
El build oficial de Windows
con Nox lo ejecuta automáticamente en su entorno de empaquetado.

Los artefactos generados tienen ciclos distintos:

| Artefacto | Cómo se genera | Política |
| --- | --- | --- |
| `.map-build/` | Scripts npm del mapa y Turf | Intermedio local; está excluido de Git. |
| `eduescale/gui/resources.rcc` y `resources.build.json` | `scripts.maintenance.compile_resources` | Generados conjuntamente y versionados para que los builds directos de wheel usen recursos actualizados. |
| `dist/` e `installer/EduEscale-Setup-<versión>.exe` | PyInstaller e Inno Setup | Salidas de distribución; no son fuentes del proyecto. |
| `installer/EduEscale-Setup-<versión>.exe.sha256` | Nox, después de compilar el instalador | Hash SHA-256 para publicar y verificar junto al instalador. |
| Datos geográficos publicados en `eduescale/gui/assets/` | Scripts de `scripts/geo/`, después de revisión | Datos de runtime versionados; no se regeneran en el build normal. |

Para ejecutar las pruebas Desktop y JavaScript y luego crear la distribución de
Windows, usa una única sesión Nox:

```powershell
uv run --locked --group nox nox -s release_desktop
```

`build` por sí solo empaqueta, pero no ejecuta las suites de pruebas. Nox instala
las dependencias JavaScript desde `package-lock.json` cuando cambian los
manifiestos y reutiliza los scripts compilados solo si sus huellas de entrada y
salida coinciden. En CI, el job de Windows espera a que finalice correctamente
la suite Python; además, instala el instalador generado en un directorio limpio,
verifica su SHA-256 y comprueba que la GUI permanezca activa durante su inicio.

Para crear el paquete fuente y un wheel a partir de él, ejecuta `uv build`
desde `eduescale-desktop`. El wheel incluye el `resources.rcc` existente.

### Registros de diagnóstico

La aplicación guarda eventos de Python y mensajes de Qt/QML en formato JSON,
usando `structlog` y `logging`. El archivo es `logs/eduescale.log` dentro de
la ubicación estándar de datos descrita arriba. Se conservan hasta tres archivos rotados
de 5 MiB, además del archivo activo. Los registros pueden incluir rutas,
detalles de errores y mensajes de Qt; revísalos antes de compartirlos.
También se muestran en la salida de errores de la consola disponible, respetando
`--log-level`. En Windows, el ejecutable gráfico se conecta a la consola del
proceso que lo inició cuando existe; al abrirlo desde el menú Inicio o el
Explorador, los registros quedan únicamente en el archivo. Para esperar a que
termine desde PowerShell, usa `Start-Process -FilePath .\eduescale-gui.exe -ArgumentList '--log-level', 'DEBUG' -NoNewWindow -Wait`.
No se registran las contraseñas de exportación en los eventos de inicio.
El botón **Registros**, disponible en todos los pasos, abre un visor de solo lectura que se
actualiza automáticamente; permite seleccionar el archivo activo o cualquiera
de sus copias rotadas. Los eventos JSON y los registros antiguos se muestran
con fecha, nivel y detalles resaltados por color según el tema. Las fechas con
zona horaria se muestran en la hora local del equipo; las fechas sin zona se
conservan tal como están. Los eventos actuales se almacenan en UTC y el texto
original no se modifica. Los archivos grandes se muestran
en bloques navegables, con acceso directo a cualquier bloque; al llegar al
último bloque se siguen los nuevos registros automáticamente. Los fragmentos
de eventos excepcionalmente largos se muestran como texto original.

El botón **Tiempos** muestra las últimas 500 tareas terminadas con su resultado,
duración en segundos y fecha en la hora local del equipo. Incluye inicio desde `main` hasta el primer cuadro,
búsquedas, exportaciones, consultas de ubicación y actualización de la base,
además de cargas, descargas y cálculos de mapas y rutas. Algunas subtareas
están incluidas dentro del tiempo de una operación mayor, por lo que no deben
sumarse. Las tareas en curso aparecen solo al finalizar; no se pueden reconstruir
los tiempos anteriores a esta función. El historial persiste entre sesiones
en los mismos archivos rotativos: al rotarlos o borrar los registros, sus
tiempos también se pierden. Los eventos de tiempo no incluyen rutas,
contraseñas, coordenadas ni identificadores de colegios.

## Uso

### Fuentes de datos

En la barra de búsqueda puedes elegir entre **ESCALE en línea** y **Base
offline**. Para usar una base local, selecciona un archivo `.sqlite3` creado
por EduEscale; la aplicación recuerda su ruta. Las bases nuevas usan SQLAlchemy
y claves normalizadas e indexadas para aplicar en SQLite los mismos filtros de
ubicación, gestión y nivel. Las bases antiguas siguen siendo compatibles para
los filtros anteriores; para los niveles nuevos, CETPRO completo y los subtipos
de gestión pública se debe descargar una base actualizada. Antes de aceptarla, la aplicación comprueba
`quick_check` y contrasta el número de colegios con sus estadísticas guardadas.
Al abrir la aplicación, la comprobación de la base recordada se realiza en
segundo plano y las estadísticas se actualizan cuando termina.

Usa **Actualizar base** para descargar los datos de ESCALE sin filtros y crear
o reemplazar la base local. La aplicación muestra el progreso y permite
cancelar la actualización sin reemplazar la base anterior. Al terminar, muestra
el total de registros recibidos, los colegios únicos, las páginas consultadas
y la fecha de actualización, además del tiempo de descarga y los reintentos.
El archivo anterior se conserva si la descarga falla o se cancela. Al volver a
intentarlo se descargan todas las páginas desde cero, porque las respuestas
consultadas de ESCALE no incluyen una versión verificable del conjunto de datos.
Esto evita mezclar páginas de
intentos anteriores, pero no garantiza una instantánea coherente si ESCALE
cambia durante una misma descarga. La descarga completa puede tardar hasta
60 minutos. Al crear la base por primera vez, se propone
`%LOCALAPPDATA%\2025je\EduEscale\escale.sqlite3` en Windows; puedes elegir otra ruta
en el diálogo.

Si la base seleccionada tiene una fecha de actualización válida de hace al
menos siete días, Desktop muestra un recordatorio. Se comprueba al cargar la
base y periódicamente mientras la aplicación está abierta. La actualización
solo se inicia tras confirmarla; en modo offline está deshabilitada. Las bases
sin fecha válida no generan el recordatorio.

Selecciona la ubicación desde «Distritos sugeridos» o con los tres combobox de
departamento, provincia y distrito. Luego elige gestión pública directa, pública
de gestión privada o privada, y uno o varios niveles: Inicial, Primaria,
Secundaria, Básica Alternativa, Educación Especial, Superior Pedagógica,
Superior Artística, Superior Tecnológica o CETPRO.
En el mapa de resultados, haz clic en un colegio para ver su ficha.
**Agrupar colegios** permite activar o desactivar los grupos;
está desmarcada por defecto y muestra los puntos individuales.
La ficha de cada colegio con coordenadas válidas incluye dos códigos QR,
para abrir su ubicación en Google Maps y Waze desde otro dispositivo. La sección
está cerrada inicialmente y se despliega al pulsar **Mostrar códigos QR de ubicación**. Los
códigos se generan localmente; las aplicaciones de destino pueden requerir
conexión. Si faltan coordenadas válidas, la ficha lo indica.
La ficha también permite copiar la dirección y, al desplegar los QR, las
coordenadas y los enlaces de Google Maps y Waze.
En el mapa de resultados, **Mostrar colegios** permite ocultar y volver a
mostrar los puntos sin eliminar los datos ni las áreas de alcance.

El **tiempo de viaje** se configura en las capas **Origen** y **Áreas alcanzables**
(sección «Capas»), en el mapa del distrito base y de resultados. El origen siempre es
la Plaza de Armas del distrito elegido: se elige un distrito con el botón de la capa
Origen o con Ctrl/Mayús/Alt + clic sobre el distrito en el mapa. Los datos salen de `district_plazas.json`
(generado con `scripts/geo/build_district_plazas.py`); solo parte de los distritos
tienen una plaza real en OpenStreetMap, por eso el origen se elige con este criterio y
la capa Origen indica cuál se aplicó: (1) una plaza llamada «Plaza de Armas», «Plaza
Principal» o «Plaza Mayor» dentro del distrito (se prefiere «Plaza de Armas» exacta y,
si hay varias, la más cercana a la localidad homónima o al punto interior); (2) si no
hay plaza, la localidad que lleva el nombre del distrito; (3) si tampoco existe, un
punto interior del distrito. La capa Origen permite cambiar color, tamaño y opacidad del
círculo. La capa Rutas permite elegir el trazado: automático, solo carretera o línea
recta.
Al elegir un distrito, se muestra junto con la provincia y el departamento.
Las casillas **Línea recta** y **Por carretera** están activadas por defecto y
permiten mostrar ambas áreas a la vez: línea recta en rojo y carretera en azul.
Si aún no se ha descargado la red vial, se informa que el área por carretera no
está disponible y se muestra la línea recta si está habilitada. Las áreas no
ocultan ni filtran los colegios del mapa.
En el cálculo por carretera, se rellenan los huecos interiores del contorno.
Un círculo morado discontinuo, centrado en el origen, llega hasta el vértice más
lejano del área por carretera y se muestra junto a ella.
La casilla **Mostrar zonas de tiempo y radio** sustituye esa vista vial
por cuatro zonas aproximadas de color, en intervalos iguales hasta el tiempo
máximo, y un círculo en línea recta. Los colores de las zonas y el radio (5 km
por defecto) se configuran en la capa Áreas alcanzables, y la leyenda los refleja.
La casilla comienza desactivada y recuerda su último estado al reiniciar.
La leyenda aparece cuando las zonas están dibujadas y la capa Áreas alcanzables
es visible. Los avisos de cálculo y de red vial se muestran en los ajustes de
esa capa. Esta opción no cambia la selección de colegios.
Al seleccionar un colegio con un origen elegido, su ficha muestra la distancia y
el tiempo estimado de cada método habilitado en las casillas de área, sin
calcularlos para los demás colegios. Si la red vial no está disponible, se informa
en la ficha sin impedir el resultado en línea recta.
Las áreas se calculan automáticamente al elegir o mover el origen y al cambiar
el tiempo, las casillas, el transporte o la velocidad. Al cambiar el origen se
eliminan las áreas anteriores; si falla el cálculo por carretera, solo permanece
el área de línea recta del nuevo origen, si está activada. Usa **Maximizar mapa**
para ocupar la ventana y **Restaurar mapa** o Escape para volver a la vista
anterior.
Al terminar el cálculo, el mapa propone los distritos que intersectan las áreas
activadas. La tabla muestra distancia y tiempo estimados hasta un punto interior
representativo de cada distrito, en línea recta y por carretera. Puedes
desmarcar los que no quieras; al aplicar la selección, vuelve a la configuración
para agregarla como una búsqueda.

La opción **Línea recta** es una estimación con velocidad configurable (40 km/h
en automóvil o 5 km/h a pie por defecto); el área es un círculo aproximado y
no sigue calles ni obstáculos.
**Por carretera** usa una red vial offline de Perú para automóvil o a pie:
descárgala explícitamente desde el panel (aproximadamente 425 MiB, más espacio
temporal durante la descarga). La descarga comprueba el espacio disponible y
reintenta los errores temporales; si el servidor admite rangos, continúa desde
los bytes recibidos. En caso contrario reinicia la descarga. El panel muestra los
bytes descargados y los reintentos. Requiere Python 3.12 o superior. Los tiempos
son estimaciones sin tráfico en tiempo real; los accesos desde el origen y los
colegios a la red vial son aproximados y no se incluyen en el tiempo. El área
por carretera es una isócrona aproximada de hasta 120 minutos; cerca de sus
bordes puede diferir de los tiempos individuales. Si falla el cálculo por
carretera, el panel informa del error y conserva el área en línea recta si ya se
calculó. La barra permanece animada mientras se calculan las áreas. Al mover
repetidamente el marcador se espera una breve pausa antes de recalcular.
El panel muestra un diagnóstico con el tiempo en cola, la preparación del motor,
el cálculo de la isócrona, la serialización JSON y el procesamiento y primer
fotograma del mapa tras cargar el área. La red se puede leer de forma diferida durante el cálculo;
por tanto, la preparación del motor no representa toda la carga de la red.
El dibujo se mide desde que el mapa recibe el área, sin incluir su transferencia
desde la aplicación.
La visualización del mapa base puede necesitar conexión a internet.

Pulsa **Agregar a mis búsquedas** para guardar los filtros y repite el
proceso para agregar otros criterios. Cada combinación debe tener al menos una
opción de Gestión y una de Nivel educativo. Puedes quitar combinaciones antes
de iniciar y editar su nombre. Usa **Compartir** para exportarlas como JSON
portable versionado (`eduescale.saved-searches`, versión 1), o **Importar** para
combinar un archivo recibido; las combinaciones duplicadas se omiten.
Antes de ejecutar una búsqueda o generar una exportación, EduEscale muestra un
resumen de las ubicaciones, gestiones y niveles que se procesarán para que puedas
confirmar o cancelar. Al pulsar **Ejecutar búsqueda**, solo se consultan y
guardan temporalmente los resultados; no se crean archivos de exportación. Al
finalizar, el resumen de calidad indica los colegios sin coordenadas válidas y
los registros idénticos repetidos (descartados durante la descarga o conservados
en la base local). Las coincidencias de la descarga pueden deberse a filtros
superpuestos. Para búsquedas offline también advierte si la base lleva siete días
sin actualizarse o si no se conoce su fecha. Esa fecha corresponde a la base, no
a cada colegio; la fecha individual no está disponible. Las advertencias no
bloquean la exportación.

Usa **Exportar Excel**,
**Exportar PDF** o **Exportar .eduescale** para abrir un diálogo y elegir la
carpeta y el nombre del archivo; se sugiere la última carpeta utilizada y un
nombre predeterminado. Al confirmar, se genera únicamente el formato elegido y
se abre con la aplicación predeterminada del sistema. El nombre sugerido incluye la fecha y hora en que
finalizó la descarga de datos, por ejemplo
`colegios_escale_2026-11-04_16-09-53.xlsx`; ambos formatos usan el mismo nombre
base. Los colegios repetidos se guardan una sola vez. El Excel crea una hoja por
distrito y, dentro de cada hoja, una tabla por cada nivel presente.
Cada tabla indica el nivel y el distrito en su cabecera;
sus columnas incluyen nombre del colegio, dirección, localidad, centro poblado
(CP), turno, alumnos y secciones. La primera columna indica el orden de los
colegios dentro de cada tabla, empezando en 1. En Excel, departamento, provincia
y distrito aparecen en la cabecera de cada tabla. En la confirmación de Excel o PDF se puede
marcar **Añadir ubicación en Google Maps** para agregar un enlace por colegio a
cada tabla; la celda queda vacía si faltan coordenadas válidas. La opción está
desmarcada por defecto. El Excel se prepara en orientación horizontal y ajustado al ancho de página.
El PDF agrupa las tablas bajo títulos jerárquicos de departamento, provincia y
distrito; cada tabla indica únicamente su nivel y gestión. Cuando una tabla
continúa en otra página, repite sus encabezados, pero no los títulos geográficos,
y mantiene cada fila completa. Las tablas y el título de cada distrito comparten
un color, distinto al de otros distritos.

Si los datos exportados contienen colegios con varios niveles, Excel añade la
hoja **Varios niveles** y el PDF incluye un resumen antes del detalle. El resumen
solo muestra los niveles presentes en la exportación y relaciona registros con
código local, ubicación, nombre y gestión coincidentes; no agrupa por nombre
cuando falta el código local.

Al iniciar, pulsa **Elegir distrito base** y selecciona un distrito en el mapa.
Luego pulsa **Siguiente** en la parte inferior para pasar al segundo paso: la aplicación calcula los
distritos dentro del área de alcance y muestra una lista que puedes revisar y
aplicar a los filtros, o posponer antes de continuar.
También puedes pulsar **Siguiente** con el mapa maximizado.
El resumen de búsqueda offline cuenta registros; la tabla y el mapa agrupan
las ofertas que pertenecen a un mismo colegio.
Los distritos sugeridos no se agregan automáticamente como búsqueda: pulsa
**Agregar búsqueda** en la configuración, donde no se muestra el mapa, para
utilizarlos. Puedes volver a las sugerencias y cambiar el distrito base o
cambiarlo en el mapa de resultados.
Se usa su Plaza de Armas
registrada; si no está disponible, se usa una localidad homónima o un punto interior, indicando
el criterio empleado. Excel y PDF incluyen una lista de colegios ordenados por
distancia desde ese origen. Puedes elegir línea recta o carretera; para esta
última se usa el transporte configurado en el mapa y es necesario descargar la
red vial. En el PDF la lista comienza en una página vertical nueva después del
detalle horizontal. Los colegios sin coordenadas o sin ruta aparecen al final de
la lista. El archivo
`.eduescale` conserva el distrito base para que Android pueda usarlo en rutas.

El botón **Historial** muestra las últimas 50 exportaciones y sus metadatos:
fecha, formato, nombre del archivo, estado y resumen de filtros. No conserva
contraseñas ni el contenido de los archivos exportados.

Las exportaciones Excel, PDF y `.eduescale` comparten el mismo nombre base y
solo cambia la extensión.
El `.eduescale` sin opciones de protección es un archivo JSON UTF-8 versionado
con departamento, provincia, distrito, los datos de cada colegio, el código del
local y longitud/latitud, sin la columna de orden del reporte ni el enlace de
Maps. Incluye metadatos con la fecha UTC de generación, cantidad de registros y
sistema de coordenadas (`EPSG:4326`). Los metadatos son aditivos: los lectores
antiguos que ignoran campos desconocidos siguen pudiendo abrir el formato v1.
Los cambios incompatibles requieren una nueva versión; se conservan los
importadores de versiones anteriores. Por ejemplo,
`colegios_escale.xlsx` produce `colegios_escale.eduescale`:

```json
{
  "formato": "eduescale",
  "version": 1,
  "distrito_base": {
    "nombre": "Iquitos · Maynas · Loreto",
    "latitud": -3.749,
    "longitud": -73.253,
    "criterio": "Plaza de Armas registrada en OpenStreetMap dentro del distrito."
  },
  "metadatos": {
    "generado_en": "2026-11-11T17:00:00Z",
    "cantidad_colegios": 1,
    "crs": "EPSG:4326",
    "aplicacion": "EduEscale Desktop",
    "version_aplicacion": "0.1.0"
  },
  "colegios": [
    {
      "departamento": "Loreto",
      "provincia": "Maynas",
      "distrito": "Iquitos",
      "nombre": "Colegio Ejemplo",
      "direccion": "Av. Principal",
      "localidad": "Iquitos",
      "cp": "Centro Poblado",
      "turno": "Mañana",
      "alumnos": 120,
      "secciones": 6,
      "gestion": "publica",
      "nivel": "secundaria",
      "codigo_local": "000123",
      "longitud": -73.253,
      "latitud": -3.749
    }
  ]
}
```

En el diálogo de exportación puedes comprimir el JSON como ZIP o protegerlo con
contraseña. La compresión no cifra el contenido. El archivo protegido usa
AES-256-GCM, una clave derivada con PBKDF2-HMAC-SHA-256 (600.000 iteraciones) y
una contraseña de al menos 8 caracteres; el contenido se comprime antes de
cifrarse. La aplicación no guarda la contraseña. Al importar un archivo
protegido, Android la solicita y conserva una copia descifrada únicamente en el
almacenamiento privado de la app para restaurar la sesión. Comparte la contraseña
por un canal distinto al archivo.

Los tres tipos siguen usando la extensión `.eduescale`: JSON plano, ZIP con
`colegios.json` o el contenedor cifrado EduEscale. Android detecta cada formato,
admite ZIP antiguos y continúa leyendo JSON v1 sin metadatos. Puedes enviar el
archivo como documento por WhatsApp; al tocarlo, Android ofrecerá abrirlo con
EduEscale si la app está instalada.
Las opciones de exportación muestran la versión del formato y la versión de
Desktop que se incluirán en el archivo.

`gestion` identifica colegios públicos o privados, `gestion_dependencia` conserva
el código de gestión de ESCALE y `nivel` identifica la categoría educativa.
`codigo_local` identifica el local educativo.
La app móvil combina los registros con el mismo código de local, nombre,
gestión y ubicación para mostrar un solo marcador con todos sus niveles; los
alumnos y las secciones se suman entre esos niveles. El descargador omite los
registros sin una clasificación admitida.

También puedes ejecutar el extractor directamente desde la terminal:

```powershell
uv run eduescale-download-export --output colegios_escale.xlsx --region-code 22 --management publica,privada --level primaria,cetpro
```

Este comando también genera `colegios_escale.eduescale` en la misma carpeta.

### Límites del mapa

La versión de MapLibre GL JS está fijada en `package.json` para que Dependabot
pueda avisar de nuevos releases. Como el bundle está vendorizado, actualiza
juntos JavaScript, CSS y licencia al atender una actualización. Desde la raíz
del repositorio, ejecuta
`uv run --locked --group nox nox -s update_maplibre` para
descargar y verificar el release fijado, sincronizar esos archivos y regenerar
`resources.rcc`. La prueba `tests/integration/gui/test_vendor_assets.py` comprueba que la
versión fijada coincida con el bundle.
Los scripts TypeScript del mapa se verifican y compilan con Node.js 24 o superior.
Desde `eduescale-desktop`, ejecuta `npm ci`, `npm run typecheck:maplibre` y
`npm run build:maplibre`; este último genera los JavaScript que usan las pruebas.
Los archivos generados se ignoran en Git. Nox genera el mapa y Turf para las
pruebas generales, de integración y JavaScript, además de lint y build; compila
copias temporales en `resources.rcc` para las pruebas de integración y el build.
Las copias utilizadas por las pruebas se guardan en `.map-build/`.
Node se necesita para desarrollo y para crear paquetes; no es requisito para
ejecutar la aplicación instalada.
La geometría (punto en polígono, intersecciones y cajas envolventes) usa Turf.js,
empaquetado con esbuild en `.map-build/eduescale-geo.js` para las pruebas y como
recurso Qt para la aplicación. Se genera automáticamente y se ignora en Git; para generarlo
por separado, ejecuta `npm ci` y `npm run build:geo` desde `eduescale-desktop`.
`nox -s lint` verifica los tipos TypeScript y ejecuta ESLint sobre el JavaScript
generado (`npm run lint:js`); si `npm` no está instalado, omite ambos con una
advertencia, salvo en CI, donde es obligatorio.

Las capas GeoJSON están incluidas localmente. Como fondo, ambos mapas muestran
por defecto el mapa estándar de OpenStreetMap, con
calles y etiquetas, y requieren conexión a Internet. El relleno de los límites
GeoJSON es transparente; los contornos y etiquetas se mantienen para facilitar
la selección.
El selector sobre cada mapa permite cambiar entre OpenStreetMap, Liberty,
Bright, Positron, Dark y Fiord, además del mapa topográfico de OpenTopoMap y el
satelital de Esri World Imagery. Estas capas externas requieren conexión a
Internet y conservan la atribución de cada proveedor en el mapa.
El botón **Mapa offline** junto al selector extrae de Protomaps un único archivo
PMTiles de Perú (zoom máximo 4–14, 10 por defecto; aprox. 5 MB en z8, 25 MB en
z10, 110 MB en z12 y 450 MB en z14), más tipografías y sprites, en la carpeta de
datos de la aplicación. Las descargas de tipografías y sprites reintentan hasta
tres veces ante fallos de conexión y errores HTTP 429 o 5xx, con espera creciente,
`Retry-After` limitado a 30 segundos y cancelación durante la espera.
Durante la extracción se rechazan directorios PMTiles
corruptos o con más de un millón de entradas. Al terminar aparecen los estilos «Offline · Claro /
Oscuro / Grises», que se leen mediante el esquema propio `eduescale-map://` de
Qt WebEngine, sin servidor ni puertos. Por encima del zoom descargado el mapa se
amplía sin más detalle. Los demás estilos siguen requiriendo Internet.
Librerías vendorizadas: `pmtiles` y `@protomaps/basemaps` (BSD-3-Clause).
OpenStreetMap usa una caché persistente y un identificador de aplicación para
respetar la política de uso de sus teselas. En los estilos de OpenFreeMap se
ocultan las etiquetas del mapa base; los fondos raster conservan las etiquetas
integradas por su proveedor. Los nombres de los elementos GeoJSON se muestran
centrados sobre sus límites. La atribución de los datos del mapa permanece
visible. MapLibre se distribuye bajo BSD-3-Clause; su licencia está en
`eduescale/gui/assets/maplibre/vendor/maplibre-gl-js/LICENSE.txt`.

El mapa permite acercarse hasta el nivel 19. En la vista de colegios, los
puedes agrupar los puntos cercanos con un contador para mantener legible el mapa
con miles de resultados; al pulsar un grupo, el mapa se acerca, y al seleccionar
un punto individual se abre la ficha del colegio. Durante la descarga, los
puntos se envían al mapa en lotes de hasta 500 ubicaciones, espaciados para
mantener ágil la interfaz sin reemplazar la capa incremental ni el clustering.

La capa distrital descargable del INEI está actualizada al 2023 y contiene
1.890 UBIGEO únicos. La consulta en vivo de ESCALE usada para esta versión
devolvió 1.892 códigos; la cobertura exacta se conserva en
`tests/data/escale_district_codes.txt` y se valida automáticamente. Los dos
códigos ausentes en la capa del INEI son Alto Trujillo (`130112`) y Santa Rosa
de Loreto (`160405`). Para mostrarlos en el mapa se añadieron geometrías
aproximadas a partir de las leyes [31644](https://leyes.congreso.gob.pe/Documentos/2021_2026/ADLP/Texto_Consolidado/31644-TXM.pdf)
y [32403](https://leyes.congreso.gob.pe/Documentos/2021_2026/ADLP/Texto_Consolidado/32403-TXM.pdf);
aparecen en ocre y no representan límites oficiales ni deben usarse para fines
legales o catastrales.

El mapa se genera desde el GeoPackage distrital oficial extraído de
<https://ide.inei.gob.pe/files/Distrito.rar>:

Los scripts de Desktop están agrupados por propósito: `scripts/geo/` para
datos geográficos, `scripts/fixtures/` para el contrato compartido y
`scripts/maintenance/` para dependencias y recursos externos.

```powershell
uv run --group mapdata python scripts/geo/build_district_map.py .\DISTRITO.gpkg `
  --source-provider INEI --source-url https://ide.inei.gob.pe/files/Distrito.rar `
  --source-version "Actualizado al 2023"
```

Indica esos valores solo si corresponden al GeoPackage utilizado. También se
puede indicar `--source-date AAAA-MM-DD` si se conoce la fecha de la fuente;
los datos omitidos quedan como desconocidos, no se asume la versión de 2023.
La sección **Acerca de → Datos geográficos** muestra la fuente, versión, fecha
de la fuente y fecha de generación de los límites y plazas; los valores no
disponibles aparecen como desconocidos.

El generador no modifica los recursos publicados: escribe los candidatos
`build/geographic-update/districts_map.json` y `districts_map_hierarchy.json`,
además de `districts_changes.json`. El informe enumera por UBIGEO los distritos
añadidos, eliminados y con geometría modificada respecto a los límites publicados.
La comparación es topológica: ignora el orden y orientación de los anillos;
las geometrías inválidas se reparan para compararlas y se enumeran en el informe.
Solo compara los límites simplificados generados, no la geometría original del
GeoPackage. Se puede usar `--baseline`, `--output`, `--hierarchy-output` y
`--report` para elegir la referencia y los archivos candidatos. Los dos
límites aproximados se incorporan mientras la fuente no contenga sus UBIGEO.
El informe incluye las huellas SHA-256 de la referencia y del candidato para
identificar exactamente los archivos comparados.

Revisa el informe y la cobertura frente a ESCALE antes de publicar. Una vez
aprobados los cambios, copia manualmente ambos candidatos a
`eduescale/gui/assets/`, actualiza la cobertura y plazas si corresponde y
revisa las validaciones de recuento actuales. La comparación no actualiza las
teselas, el índice ni las plazas automáticamente. Después, genera las teselas
vectoriales de límites y el
índice liviano que carga el mapa (no requiere servidor ni conexión):

```powershell
uv run --group mapdata python scripts/geo/build_boundary_tiles.py
```

Esto crea `eduescale/gui/assets/limites.pmtiles` (departamentos, provincias y
distritos hasta el zoom 10, unos 5 MB) y `eduescale/gui/assets/boundaries_index.json`
(geometría simplificada, usada para ajustar la cámara, los puntos de origen y las
sugerencias por tiempo de viaje). Los GeoJSON completos se siguen usando solo para
los catálogos en Python.
Tras actualizar los datos geográficos, ejecuta
`uv run --group mapdata python -m scripts.geo.record_provenance` desde
`eduescale-desktop` para registrar las fuentes y las huellas SHA-256 de los
archivos generados. El archivo `geographic_provenance.json` se incluye en los
recursos de la aplicación. La fecha de registro no es la fecha de la fuente;
cuando no se conoce la fecha, versión o huella original, se registra `null`.
Las próximas generaciones guardan la huella del GeoPackage y, para plazas, la
huella de la respuesta Overpass y su fecha OSM cuando está disponible. Si se usa
una caché antigua sin esa fecha, no se inventa.

Después de publicar los datos y registrar su procedencia, valida la actualización
desde la raíz del repositorio:

```powershell
uv run --locked --group nox nox -s validate_geo
```

La sesión reconstruye los scripts del mapa y `resources.rcc`, y verifica la
procedencia, el índice, las plazas y la geometría de las teselas frente a los
límites originales. No descarga datos externos. Para ejecutar además toda la
integración del proyecto, usa `nox -s tests_integration`.

Los filtros `region_code`, `province_code`, `district_code`, `management` y
`level` son opcionales. Los valores para gestión son `publica` (ambas gestiones
públicas), `publica_directa`, `publica_convenio` y `privada`; los valores para
nivel son `inicial`, `primaria`, `secundaria`, `basica_alternativa`,
`educacion_especial`, `superior_pedagogica`, `superior_artistica`,
`superior_tecnologica` y `cetpro`. Para combinar valores en la terminal,
sepáralos con comas.

La app consulta los servicios activos, como en la configuración predeterminada
del buscador de ESCALE. La ubicación corresponde al local donde se brinda el
servicio educativo, según las consideraciones de la fuente oficial. El extractor
HTTPX respeta `robots.txt` y consulta el servicio en páginas de 50 registros,
con hasta cuatro solicitudes concurrentes y reintentos ante errores temporales.
Las respuestas se limitan a 8 MiB y el XML se procesa con `defusedxml`.
Los reintentos respetan `Retry-After` hasta un máximo de 30 segundos; para
controlar el tamaño se limita tanto el contenido recibido como el
descomprimido (gzip o deflate).
La deduplicación entre filtros conserva la comparación de todos los campos del
registro y usa una base SQLite temporal para evitar que el conjunto de claves
crezca en memoria; se elimina al finalizar la extracción.
El formulario se apila en una columna cuando la ventana mide menos de 720 px;
el contenido sigue siendo desplazable en ventanas pequeñas.
Las consultas directas de ubicación también usan HTTPX y reintentan errores
temporales de red y respuestas HTTP recuperables con backoff acotado, respetan
`Retry-After` y limitan las respuestas a 8 MiB.
La aplicación recuerda el tamaño de la ventana y la última carpeta de exportación
en las preferencias locales. En Windows, los logs rotativos se guardan en
`%LOCALAPPDATA%\EduEscale\logs` (5 MiB por archivo y tres respaldos).

## Arquitectura de la interfaz

La interfaz desktop sigue MVVM: QML declara la vista y se enlaza a
`SchoolFinderViewModel`, que expone propiedades y comandos de presentación.
El ViewModel coordina los casos de uso y servicios definidos por interfaces;
el dominio y la capa de aplicación conservan las reglas y modelos. La
composición de dependencias y la creación del ViewModel se realizan en
`eduescale/gui/application.py`. El catálogo jerárquico del mapa, la preparación
de solicitudes de búsqueda, las preferencias y los historiales de búsquedas y
exportaciones son colaboradores independientes inyectados mediante interfaces.
La publicación de la base offline y la preparación de exportaciones también
están separadas del ViewModel. Los formatos se registran en una única política
de presentación, mientras que los puertos de scraping y de finalización de
descargas exponen capacidades distintas.
El runner recibe explícitamente si ejecuta una búsqueda online o actualiza la
base offline; no infiere el modo a partir de la extensión del archivo. Un parser
separado interpreta la salida del extractor y emite métricas estructuradas que el
ViewModel convierte en mensajes localizados para la interfaz.

Los componentes grandes de QML se dividen en archivos propios: `maps/` contiene
`MapStyleState`, `SuggestionsChip`, `TravelBandsLegend`, `PlaceSearchBox` y
`OfflineMapPopup` y `MapStatusBar` (coordenadas, distrito y colegio bajo el
cursor, esquina inferior izquierda del mapa), y `dialogs/TravelDistrictSuggestionsDialog.qml` aloja el
diálogo de distritos sugeridos. Cada componente nuevo se registra en su `qmldir`
y en `gui/resources.qrc`.

### Deshacer, rehacer e historial de capas

El gestor de capas usa `QUndoStack` y un `QUndoCommand` que guarda instantáneas
del árbol antes y después de cada cambio. Los cambios repetidos sobre la misma
capa (opacidad, estilo) se fusionan si ocurren en menos de 0,6 s. El panel de
capas muestra el historial (clic en un paso para volver a él) y un botón para
restablecer la ubicación de grupos y capas a la predeterminada.

### Atajos de teclado

| Atajo | Acción |
|---|---|
| Ctrl+Z / Ctrl+Y (Ctrl+Mayús+Z) | Deshacer / rehacer cambios de capas |
| Ctrl+Mayús+N / Ctrl+Mayús+L | Nuevo grupo / agregar capa |
| Ctrl+H | Mostrar u ocultar el historial |
| Supr / F2 | Eliminar / renombrar la capa o grupo seleccionado |
| Alt+↑ / Alt+↓ | Mover la selección |
| Espacio | Mostrar u ocultar la capa seleccionada |
| Ctrl+F / Ctrl+0 | Buscar lugar en el mapa / restablecer la vista |
| Ctrl+Mayús+A | Marcar o desmarcar todos los distritos sugeridos |
| Esc | Minimizar el listado de distritos sugeridos |
| Ctrl+Enter | Revisar la búsqueda |
| Alt+← | Volver a Configurar desde Revisar o Resultados |
| Ctrl+E | Exportar a Excel (en Resultados) |
| Ctrl+L / F1 | Registros / Acerca de |

Los atajos de capas no actúan mientras se escribe en un campo de texto.

### Accesibilidad

El selector «Tamaño del texto» del encabezado ofrece 100 %, 125 % y 150 %;
la elección se conserva al reiniciar. El texto y los controles principales
se ajustan, pero las etiquetas del mapa base dependen de su proveedor.
La interfaz sigue la preferencia de alto contraste y los colores del sistema
cuando está activada, incluso si se eligió el tema claro u oscuro.

Tab y Mayús+Tab permiten recorrer los controles; el foco se destaca en botones,
campos y selectores. Los botones de navegación del mapa y el aviso de distritos
se pueden activar con el teclado. En la búsqueda del mapa, ↑ y ↓ recorren los
resultados, Enter elige el actual y Esc limpia la búsqueda.

### Herramientas del mapa

- **Navegación:** botones de zoom, brújula y giro; escala métrica abajo a la izquierda; nivel de zoom en la barra de estado.
- **Atajos del mapa:** `+`/`-` zoom, `N` norte, `Mayús+←/→` girar, `M` medir, `Esc` terminar la medición.
- **Medición:** regla de distancias (capa «Medición») con deshacer, limpiar y terminar.
- **Menú contextual (clic derecho):** copiar coordenadas, abrir en Google Maps, centrar, usar como origen de viaje, medir desde aquí y marcar el colegio como visitado o pendiente.
- **Buscador:** lugares, colegios (nombre) y coordenadas `lat, lon`.
- **Búsqueda aproximada:** sugiere distritos, provincias, departamentos y colegios
  cargados en el mapa aunque el nombre tenga errores tipográficos o falten tildes.
  Los colegios offline se limitan a los cargados en la extensión visible.
- **Capas:** carreteras con color y grosor por clase (principal, secundaria, local), mapa de calor de colegios y color de colegios por nivel educativo.
- **Vistas guardadas:** guardan cámara y visibilidad/orden de capas (hasta 20) y se aplican desde el administrador de capas.

## Pruebas

Desde la raíz del repositorio:

```powershell
uv run --locked --group nox nox -s tests
```

Nox crea el entorno de pruebas con `uv`, instala el grupo `test` desde el
`uv.lock` y ejecuta `pytest` con `pytest-cov`. Al finalizar muestra la cobertura
de `eduescale` y las líneas sin cubrir, incluyendo los subprocesos Python.
Las pruebas aisladas están en `tests/unit` y las que usan componentes reales,
archivos, SQLite o QML están en `tests/integration`. Los módulos que combinan
ambos tipos se agrupan en integración. Los benchmarks mantienen su carpeta y
comando propios. Para ejecutar las pruebas Python por separado:

```powershell
uv run --locked --group nox nox -s tests_unit
uv run --locked --group nox nox -s tests_integration
```

La sesión `tests` sigue ejecutando ambos grupos y es la que usa CI.
Para ejecutar solo las pruebas de Desktop con su propio lock:

```powershell
uv run --locked --group nox nox -s tests_desktop
```

La suite QML incluye un recorrido completo breve y
escenarios independientes de registros, diseño y filtros, búsqueda y exportación,
controles offline y mapa offline. Cada escenario se ejecuta en su propio
subproceso pytest con `pytest-qt` y un directorio temporal para aislar Qt
WebEngine y el estado. Los scripts de instrumentación y comprobación del mapa
están en `tests/integration/gui/qml/js` y se
verifican con ESLint. El diseño
se verifica en 560 × 600, 1280 × 720, 1366 × 768, 1600 × 900 y 1920 × 1080.
Para ejecutarlos por separado usa, por ejemplo:

```powershell
uv run --project eduescale-desktop --no-sync pytest eduescale-desktop\tests\integration\gui\qml\test_qml_layout.py -k offline_map
```

Los dobles y parches de prueba usan la fixture `mocker` de `pytest-mock`; el
grupo `test` también incluye Hypothesis para pruebas basadas en propiedades.
Las pruebas Qt usan `pytest-qt` para esperar señales e interacciones; cada
proceso de pruebas comparte una instancia de `QApplication` y prepara Qt
WebEngine antes de crearla. Las pruebas QML nativas con `PySide6.QtQuickTest` en
`tests/integration/gui/qml/quicktest` cubren la ficha de colegio, búsquedas,
resultados, fuente offline, resumen de ubicaciones, sugerencias de distritos,
selección del mapa, acciones de búsqueda, importación de búsquedas,
exportaciones e historial, errores, registros y Acerca de.
Estas pruebas generan casos de normalización de búsquedas, distancias y geometría
de las áreas de alcance, además de los ejemplos concretos de la suite.
Para medir un subconjunto de pruebas con Nox se pueden pasar argumentos a pytest:

```powershell
uv run --locked --group nox nox -s tests -- tests\integration\application
```

`pytest-timeout` y `pytest-xdist` permiten establecer un límite por prueba y
ejecutar pruebas en paralelo de forma opcional:

```powershell
uv run --locked --group nox nox -s tests -- -n 2 --timeout=120
```

El límite está expresado en segundos. Ajusta el número de procesos y el límite
según los recursos del equipo; las pruebas QML usan Qt WebEngine.
El CI de Desktop ejecuta la suite Python en Windows con Python 3.10, 3.11,
3.12 y 3.14, con dos procesos y un límite de 150 segundos por prueba. En 3.10
y 3.11 verifica que las rutas por carretera se rechacen; en 3.12 y 3.14 comprueba
también la importación y configuración de Valhalla, sin descargar el grafo vial.
El lint y la compilación de Windows se ejecutan por separado con Python 3.14.

Las pruebas JavaScript requieren Node.js 24 o superior y usan
[Vitest](https://vitest.dev/) con cobertura V8. Desde la raíz ejecútalas con:

```powershell
uv run --locked --group nox nox -s js_tests
```

Las pruebas de `tests/unit/js` comprueban un controlador del mapa con dobles;
las de
`tests/integration/js` prueban la interacción entre scripts reales con un mapa
simulado. Ambas complementan los escenarios QML con Qt WebEngine. Se pueden
ejecutar por separado con `npm run test:js:unit` y `npm run test:js:integration`.
En PowerShell, usa `npm.cmd` si la política de ejecución bloquea `npm.ps1`.
El helper compartido permanece en `tests/js`. Nox y CI muestran la cobertura
de los scripts JavaScript cargados por Vitest; no incluye la ejecución de Qt
WebEngine ni archivos que no se carguen en las pruebas. La cobertura de
`pytest-cov` solo corresponde a Python.

Los benchmarks (`pytest-benchmark`) miden el procesamiento de lotes de colegios
y la tabla de resultados con 20 000 colegios. Se desactivan en las pruebas
normales; para ejecutarlos:

```powershell
uv run --locked --group nox nox -s benchmarks
```

## Ejecutable para Windows

Instala Inno Setup 6 (por ejemplo, con `choco install innosetup --yes`) y
genera los ejecutables y el instalador con PyInstaller e Inno Setup a través de
Nox:

```powershell
uv run --locked --group nox nox -s build
```

La carpeta `dist` contendrá las carpetas `eduescale-gui` y `eduescale-downloader`
con los ejecutables y sus dependencias, y
`installer\EduEscale-Setup-<versión>.exe` junto con su archivo `.sha256`. Publica
ambos archivos en la GitHub Release; el hash permite comprobar que el instalador
descargado coincide con el generado. El instalador coloca ambos componentes
juntos en `Program Files`, crea accesos directos en el menú Inicio y permite
crear uno en el escritorio. La interfaz usa `QProcess` para iniciar el worker
de extracción como proceso separado y recibir su progreso; por eso el ejecutable
del worker debe permanecer junto a la aplicación. Se distribuye como carpeta
para que, al cancelar una extracción, Windows cierre el proceso que mantiene
abierta la base de datos temporal.
Nox usa `packaging/eduescale-gui.spec` y `packaging/eduescale-downloader.spec`
como configuración de empaquetado. GitHub Actions ejecuta las pruebas, Ruff, mypy, ambos builds de
Windows y una comprobación del comando `--help` del extractor, los recursos QML de Material,
los certificados, MapLibre y Qt WebEngine incluidos en la GUI en cada push y pull request.
También se puede ejecutar manualmente desde GitHub Actions; ese flujo permite
descargar la carpeta portable de la interfaz (con el worker dentro) y el
instalador como artefacto durante siete días.

Para comprobar lint, formato, tipos y código muerto con Ruff, mypy, vulture,
qmllint y ESLint:

```powershell
uv run --locked --group nox nox -s lint
```

La sesión ejecuta `pyside6-qmllint` sobre los archivos QML de la aplicación y
de Qt Quick Test. Reconstruye temporalmente los módulos del archivo de recursos
para resolver sus imports. Las advertencias y errores hacen fallar la sesión.
Las propiedades de contexto `schoolWindow` y `testSetup`, inyectadas por el
entorno de Qt Quick Test, se declaran en su configuración de análisis.
Para limitar lint a Desktop, usa `nox -s lint_desktop` mediante el mismo comando
`uv run --locked --group nox`.

Para aplicar el formato Ruff:

```powershell
uv run --locked --group nox nox -s format
```
