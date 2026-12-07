# Contratos de EduEscale

Este proyecto define dos contratos independientes de Qt, ESCALE y SQLite:

- El snapshot NDJSON y sus eventos conectan el descargador con Desktop. Sus
  modelos y su implementación están en Python.
- El formato `.eduescale` intercambia colegios entre Desktop y Android. Python
  produce el formato y Kotlin lo lee; sus esquemas y casos de referencia se
  comparten entre ambas implementaciones.

El código Python está en `python/eduescale_contracts` y sus pruebas en
`tests/unit`, como en Desktop. Kotlin usa su estructura habitual
`kotlin/src/main/kotlin` y `kotlin/src/test/kotlin`. Los archivos de referencia
comunes están en `tests/fixtures`. El módulo `eduescale` tiene el mismo nombre
en ambas implementaciones; los esquemas se incluyen como recursos Python para
que estén disponibles también al instalar el paquete.

`SchoolRecord` representa una oferta educativa, no necesariamente un local
único. `SchoolFilters` describe los filtros enviados al descargador. Las clases
`SnapshotWriter` y `SnapshotReader` escriben y leen datos progresivamente.

## Snapshot v1

El archivo `.eduescale-snapshot` es NDJSON UTF-8 y contiene una línea JSON por
entrada, terminada en LF. El [esquema JSON v1](./python/eduescale_contracts/schemas/snapshot-v1.schema.json)
describe cada línea canónica producida por el escritor:

1. Cabecera `header` con formato `eduescale-snapshot`, versión 1, fecha con
   zona horaria y filtros.
2. Cero o más entradas `record`, cada una con todos los campos de
   `SchoolRecord`.
3. Un cierre `footer` con los contadores de origen, aceptados, únicos y páginas,
   reintentos, páginas reutilizadas y SHA-256.

El esquema no valida el archivo como un único JSON: debe aplicarse a cada línea.
Tampoco comprueba el orden, la longitud en bytes, los contadores entre líneas
ni el SHA-256. El lector sigue siendo la autoridad para esas reglas y para las
validaciones que JSON Schema no puede expresar; puede aceptar algunas entradas
no canónicas que el escritor no produce. Para comprobar el esquema generado
frente a los modelos, desde la raíz:

```powershell
uv run --project eduescale-contracts python eduescale-contracts\scripts\generate_snapshot_schema.py
```

Los modelos de las líneas v1 están en `snapshot_v1.py`. El esquema v1 está
congelado: una prueba comprueba su huella canónica, además de compararlo con
los modelos actuales. Los fixtures históricos protegen la lectura de valores
de `SchoolRecord` y `SchoolFilters`; no deben regenerarse cuando cambien los
modelos. Un cambio incompatible requiere modelos y esquema para una nueva
versión, manteniendo la lectura de v1. Los fixtures compartidos también
verifican la salida del descargador y la importación de Desktop.

El SHA-256 cubre los bytes exactos de la cabecera y de los registros, incluidos
sus saltos LF, pero no la línea de cierre. Detecta corrupción; no autentica el
origen. Cada línea está limitada a 1 MiB. Se rechazan versiones desconocidas,
datos incompletos, entradas posteriores al cierre y contadores incoherentes.
El lector entrega registros antes de verificar el cierre: el consumidor debe
agotarlo y comprobar `footer` antes de publicar los datos.

Los contadores de origen incluyen registros omitidos por nivel no admitido y
pueden incluir solapamientos entre filtros; los aceptados se cuentan antes de
deduplicar. Una descarga completa verifica todas las páginas esperadas, pero
ESCALE no garantiza una captura transaccional inmutable durante la consulta.

Los eventos de progreso y lotes se serializan con `encode_event` y se validan
con `decode_event`; utilizan una versión propia. El snapshot no reemplaza el
[formato `.eduescale`](./format/README.md).

Pruebas desde la raíz: `uv run --project eduescale-contracts --group test pytest eduescale-contracts\tests`.
También pueden ejecutarse en un entorno Nox independiente con su propio lock:
`uv run --locked --group nox nox -s tests_contracts`.
Esta sesión instala los proyectos sin modo editable.
Para lint y tipos independientes:
`uv run --locked --group nox nox -s lint_contracts`.
En Windows con Python 3.11 y rutas con caracteres no ASCII, usar
`uv run --project eduescale-contracts --python 3.11 --no-editable --reinstall-package eduescale-contracts --group test pytest eduescale-contracts\tests`.
Esta alternativa reinstala una copia al ejecutar el comando, para incluir
los cambios. Evita la interpretación del archivo `.pth` editable con la
codificación local de Python 3.11.
Para probar Kotlin de forma independiente, usando el wrapper de Android:
`eduescale-mobile\gradlew.bat -p eduescale-contracts\kotlin test ktlintCheck`.
La sesión Nox equivalente es
`uv run --locked --group nox nox -s tests_contracts_kotlin`.
Android también incorpora el módulo como `:contracts`.
La distribución local de wheels y los rangos de compatibilidad se describen en
el [README raíz](../README.md).
