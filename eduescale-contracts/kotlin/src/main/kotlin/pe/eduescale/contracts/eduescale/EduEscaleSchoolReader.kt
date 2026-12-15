package pe.eduescale.contracts.eduescale

import com.google.gson.stream.JsonReader
import com.google.gson.stream.JsonToken
import java.io.BufferedInputStream
import java.io.IOException
import java.io.InputStream
import java.io.InputStreamReader
import java.io.Reader
import java.nio.charset.StandardCharsets
import java.time.Instant
import java.time.format.DateTimeParseException
import java.util.zip.ZipInputStream

private data class EduEscaleMetadata(
    val recordCount: Int,
    val applicationVersion: String,
)

object EduEscaleSchoolReader {
    private const val EXPECTED_FORMAT = "eduescale"
    private const val SUPPORTED_VERSION = 2
    private const val ZIP_ENTRY_NAME = "colegios.json"
    private val ZIP_SIGNATURE = byteArrayOf(0x50, 0x4b, 0x03, 0x04)

    @Throws(IOException::class, IllegalArgumentException::class)
    fun read(
        source: InputStream,
        password: String?,
        onSchoolsStart: () -> Unit,
        onSchool: (EduEscaleSchool) -> Unit,
    ): EduEscaleSchoolDocument {
        EduEscaleEncryption.openDecoded(source, password).use { decoded ->
            val input = BufferedInputStream(decoded)
            input.mark(ZIP_SIGNATURE.size)
            val signature = ByteArray(ZIP_SIGNATURE.size)
            var bytesRead = 0
            while (bytesRead < signature.size) {
                val count = input.read(signature, bytesRead, signature.size - bytesRead)
                if (count < 0) break
                bytesRead += count
            }
            input.reset()

            return if (bytesRead == signature.size && signature.contentEquals(ZIP_SIGNATURE)) {
                readZip(input, onSchoolsStart, onSchool)
            } else {
                InputStreamReader(input, StandardCharsets.UTF_8).use { reader ->
                    read(reader, onSchoolsStart, onSchool)
                }
            }
        }
    }

    private fun readZip(
        source: InputStream,
        onSchoolsStart: () -> Unit,
        onSchool: (EduEscaleSchool) -> Unit,
    ): EduEscaleSchoolDocument =
        ZipInputStream(source, StandardCharsets.UTF_8).use { archive ->
            val entry = archive.nextEntry ?: throw IllegalArgumentException("El archivo ZIP está vacío.")
            if (entry.isDirectory || entry.name != ZIP_ENTRY_NAME) {
                throw IllegalArgumentException("El ZIP no contiene el archivo $ZIP_ENTRY_NAME esperado.")
            }
            val parsed = read(InputStreamReader(archive, StandardCharsets.UTF_8), onSchoolsStart, onSchool)
            archive.closeEntry()
            if (archive.nextEntry != null) {
                throw IllegalArgumentException("El ZIP debe contener únicamente $ZIP_ENTRY_NAME.")
            }
            parsed
        }

    // Los colegios son provisionales hasta que se valide el documento completo.
    @Throws(IOException::class, IllegalArgumentException::class)
    fun read(
        source: Reader,
        onSchoolsStart: () -> Unit,
        onSchool: (EduEscaleSchool) -> Unit,
    ): EduEscaleSchoolDocument {
        val reader = JsonReader(source)
        if (reader.peek() != JsonToken.BEGIN_OBJECT) {
            throw IllegalArgumentException("El archivo no contiene un objeto JSON.")
        }

        var format: String? = null
        var version: Int? = null
        var metadata: EduEscaleMetadata? = null
        var baseDistrict: EduEscaleBaseDistrict? = null
        var totalCount: Int? = null
        var containsInitial = false
        reader.beginObject()
        while (reader.hasNext()) {
            when (reader.nextName()) {
                "formato" -> format = readText(reader)
                "version" -> version = readText(reader)?.toIntOrNull()
                "metadatos" -> metadata = readMetadata(reader)
                "distrito_base" -> baseDistrict = readBaseDistrict(reader)
                "colegios" -> {
                    if (reader.peek() != JsonToken.BEGIN_ARRAY) {
                        throw IllegalArgumentException("El campo colegios debe ser una lista.")
                    }
                    onSchoolsStart()
                    containsInitial = false
                    var count = 0
                    reader.beginArray()
                    while (reader.hasNext()) {
                        if (reader.peek() != JsonToken.BEGIN_OBJECT) {
                            throw IllegalArgumentException("Cada colegio debe ser un objeto JSON.")
                        }
                        val school = readSchool(reader)
                        if (school.niveles.any { it.contains("inicial", ignoreCase = true) }) {
                            containsInitial = true
                        }
                        onSchool(school)
                        count += 1
                    }
                    reader.endArray()
                    totalCount = count
                }
                else -> reader.skipValue()
            }
        }
        reader.endObject()

        if (reader.peek() != JsonToken.END_DOCUMENT) {
            throw IllegalArgumentException("El archivo contiene datos después del JSON.")
        }
        if (format != EXPECTED_FORMAT) {
            throw IllegalArgumentException("El archivo no tiene formato EduEscale.")
        }
        if (version == null || version !in 1..SUPPORTED_VERSION) {
            throw IllegalArgumentException("Versión no compatible: ${version ?: "desconocida"}.")
        }
        val count = totalCount ?: throw IllegalArgumentException("El archivo no contiene la lista colegios.")
        if (version == 1 && containsInitial) {
            throw IllegalArgumentException("El archivo contiene un nivel no admitido.")
        }
        if (metadata != null && metadata.recordCount != count) {
            throw IllegalArgumentException("La cantidad de colegios no coincide con los metadatos del archivo.")
        }
        return EduEscaleSchoolDocument(count, version, metadata?.applicationVersion, baseDistrict)
    }

    private fun readBaseDistrict(reader: JsonReader): EduEscaleBaseDistrict {
        require(reader.peek() == JsonToken.BEGIN_OBJECT) { "El distrito base debe ser un objeto." }
        var name: String? = null
        var latitude: Double? = null
        var longitude: Double? = null
        var criterion: String? = null
        reader.beginObject()
        while (reader.hasNext()) {
            when (reader.nextName()) {
                "nombre" -> {
                    require(reader.peek() == JsonToken.STRING) { "El nombre del distrito base no es válido." }
                    name = reader.nextString()
                }
                "latitud" -> {
                    require(reader.peek() == JsonToken.NUMBER) { "La latitud del distrito base no es válida." }
                    latitude = reader.nextDouble()
                }
                "longitud" -> {
                    require(reader.peek() == JsonToken.NUMBER) { "La longitud del distrito base no es válida." }
                    longitude = reader.nextDouble()
                }
                "criterio" -> {
                    require(reader.peek() == JsonToken.STRING) { "El criterio del distrito base no es válido." }
                    criterion = reader.nextString()
                }
                else -> reader.skipValue()
            }
        }
        reader.endObject()
        require(!name.isNullOrBlank() && !criterion.isNullOrBlank()) { "El distrito base no está identificado." }
        require(latitude != null && latitude.isFinite() && latitude in -90.0..90.0) { "La latitud del distrito base no es válida." }
        require(longitude != null && longitude.isFinite() && longitude in -180.0..180.0) { "La longitud del distrito base no es válida." }
        return EduEscaleBaseDistrict(name, latitude, longitude, criterion)
    }

    private fun readMetadata(reader: JsonReader): EduEscaleMetadata {
        if (reader.peek() != JsonToken.BEGIN_OBJECT) {
            throw IllegalArgumentException("El campo metadatos debe ser un objeto.")
        }
        var generatedAt: String? = null
        var recordCount: Int? = null
        var coordinateSystem: String? = null
        var applicationName: String? = null
        var applicationVersion: String? = null
        reader.beginObject()
        while (reader.hasNext()) {
            when (reader.nextName()) {
                "generado_en" -> generatedAt = readText(reader)
                "cantidad_colegios" -> recordCount = readText(reader)?.toIntOrNull()
                "crs" -> coordinateSystem = readText(reader)
                "aplicacion" -> applicationName = readText(reader)
                "version_aplicacion" -> applicationVersion = readText(reader)
                else -> reader.skipValue()
            }
        }
        reader.endObject()

        val timestamp = generatedAt ?: throw IllegalArgumentException("Falta la fecha de generación en los metadatos.")
        try {
            Instant.parse(timestamp)
        } catch (_: DateTimeParseException) {
            throw IllegalArgumentException("La fecha de generación no es válida.")
        }
        val count = recordCount ?: throw IllegalArgumentException("La cantidad de colegios no es válida.")
        if (count < 0) {
            throw IllegalArgumentException("La cantidad de colegios no puede ser negativa.")
        }
        val crs = coordinateSystem ?: throw IllegalArgumentException("Falta el sistema de coordenadas en los metadatos.")
        if (crs != "EPSG:4326") {
            throw IllegalArgumentException("Sistema de coordenadas no compatible: $crs.")
        }
        applicationName?.takeIf(String::isNotBlank)
            ?: throw IllegalArgumentException("Falta el nombre de la aplicación en los metadatos.")
        val appVersion =
            applicationVersion?.takeIf(String::isNotBlank)
                ?: throw IllegalArgumentException("Falta la versión de la aplicación en los metadatos.")
        return EduEscaleMetadata(count, appVersion)
    }

    private fun readSchool(reader: JsonReader): EduEscaleSchool {
        var departamento: String? = null
        var provincia: String? = null
        var distrito: String? = null
        var nombre: String? = null
        var direccion: String? = null
        var localidad: String? = null
        var cp: String? = null
        var turno: String? = null
        var alumnos: String? = null
        var secciones: String? = null
        var gestion: String? = null
        var gestionDependencia: String? = null
        var codigoLocal: String? = null
        val niveles = mutableListOf<String>()
        var longitud: Double? = null
        var latitud: Double? = null
        reader.beginObject()
        while (reader.hasNext()) {
            when (reader.nextName()) {
                "departamento" -> departamento = readText(reader)
                "provincia" -> provincia = readText(reader)
                "distrito" -> distrito = readText(reader)
                "nombre" -> nombre = readText(reader)
                "direccion" -> direccion = readText(reader)
                "localidad" -> localidad = readText(reader)
                "cp" -> cp = readText(reader)
                "turno" -> turno = readText(reader)
                "alumnos" -> alumnos = readText(reader)
                "secciones" -> secciones = readText(reader)
                "gestion" -> gestion = readText(reader)
                "gestion_dependencia" -> gestionDependencia = readText(reader)
                "codigo_local" -> codigoLocal = readText(reader)
                "nivel" -> readText(reader)?.takeIf(String::isNotBlank)?.let(niveles::add)
                "niveles" -> niveles += readLevels(reader)
                "longitud" -> longitud = readDouble(reader)
                "latitud" -> latitud = readDouble(reader)
                else -> reader.skipValue()
            }
        }
        reader.endObject()
        return EduEscaleSchool(
            departamento,
            provincia,
            distrito,
            nombre,
            direccion,
            localidad,
            cp,
            turno,
            alumnos,
            secciones,
            gestion,
            gestionDependencia,
            codigoLocal,
            niveles.distinct(),
            longitud,
            latitud,
        )
    }

    private fun readLevels(reader: JsonReader): List<String> {
        if (reader.peek() != JsonToken.BEGIN_ARRAY) {
            return listOfNotNull(readText(reader)?.takeIf(String::isNotBlank))
        }
        val levels = mutableListOf<String>()
        reader.beginArray()
        while (reader.hasNext()) {
            readText(reader)?.takeIf(String::isNotBlank)?.let(levels::add)
        }
        reader.endArray()
        return levels
    }

    private fun readText(reader: JsonReader): String? =
        when (reader.peek()) {
            JsonToken.STRING, JsonToken.NUMBER -> reader.nextString()
            JsonToken.BOOLEAN -> reader.nextBoolean().toString()
            JsonToken.NULL -> {
                reader.nextNull()
                null
            }
            else -> {
                reader.skipValue()
                null
            }
        }

    private fun readDouble(reader: JsonReader): Double? =
        when (reader.peek()) {
            JsonToken.NUMBER -> reader.nextDouble()
            JsonToken.STRING -> reader.nextString().toDoubleOrNull()
            JsonToken.NULL -> {
                reader.nextNull()
                null
            }
            else -> {
                reader.skipValue()
                null
            }
        }
}
