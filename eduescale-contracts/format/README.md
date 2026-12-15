# Formato `.eduescale`

La versión 1 es un documento JSON UTF-8 conforme a
[eduescale-v1.schema.json](../python/eduescale_contracts/eduescale/schemas/eduescale-v1.schema.json). Los campos adicionales
son compatibles y los lectores deben ignorarlos. `metadatos` es opcional para
archivos antiguos; si existe, `cantidad_colegios` debe coincidir con el número
de registros de `colegios`. Los registros pueden omitir campos o tener valores
nulos. Las coordenadas no utilizables no impiden importar el archivo; Android
las trata como ausentes. El nivel inicial no está admitido.

La [versión 2](../python/eduescale_contracts/eduescale/schemas/eduescale-v2.schema.json) admite Inicial y los demás niveles
de ESCALE. Desktop la utiliza cuando la exportación contiene niveles nuevos;
Android actualizado lee ambas versiones. Las versiones anteriores de Android
no pueden abrir archivos v2. El campo opcional `gestion_dependencia` conserva
el código de ESCALE para distinguir gestión pública directa y por convenio;
los archivos antiguos pueden no contenerlo.

Ambas versiones admiten opcionalmente `distrito_base`, un objeto con `nombre`,
`latitud`, `longitud` y `criterio`. Identifica el origen elegido en Desktop;
el criterio explica si se utilizó una plaza registrada, una localidad homónima
o un punto interior. Las coordenadas usan EPSG:4326. Los archivos antiguos
pueden omitirlo y los lectores anteriores ignoran este campo adicional.

Las búsquedas guardadas compartidas usan el formato
`eduescale.saved-searches`: la versión 2 admite los niveles y subtipos nuevos.
Desktop y Android siguen leyendo la versión 1; para compartir filtros nuevos
es necesario actualizar ambas aplicaciones.

El documento puede almacenarse directamente, en un ZIP con una única entrada
`colegios.json`, o en un contenedor cifrado. El contenedor v1 consta de:

1. Cabecera de 41 bytes en orden big-endian: `EDUSCENC` (8 bytes), versión
   (1 byte, valor 1), iteraciones PBKDF2 (4 bytes), salt (16 bytes) y nonce
   (12 bytes).
2. JSON comprimido con zlib y cifrado con AES-256-GCM; la cabecera completa es
   el dato autenticado adicional. La etiqueta GCM de 16 bytes sigue al cifrado.
3. La clave se deriva de la contraseña UTF-8 mediante PBKDF2-HMAC-SHA-256;
   Desktop utiliza 600.000 iteraciones y Android acepta entre 100.000 y
   2.000.000. La contraseña de exportación tiene al menos 8 caracteres.

El esquema no expresa la igualdad del conteo ni las reglas del contenedor: las
pruebas deben verificarlas por separado. Los cambios incompatibles requieren
una versión nueva sin eliminar la lectura de las versiones anteriores.

Las pruebas comparten archivos de referencia en `eduescale-contracts/tests/fixtures`. En CI se
regeneran con el exportador actual de Desktop antes de que Android los lea en
sus dos variantes. Para regenerarlos localmente, desde `eduescale-desktop`:

```powershell
uv run --locked python scripts/fixtures/generate_format_contract_fixtures.py
```

Para impedir fusiones incompatibles, configura como comprobaciones obligatorias
los trabajos **Desktop CI / windows** y **Mobile CI / android** en la protección
de la rama principal; el hook local de pre-commit no sustituye esta protección.
